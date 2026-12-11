# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve a saved control-cage pick and hand its loop-cut recipe to model.prepare."""

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from hard_surface_workflow_addon import bl_info, core, mesh_precision_tools, selection
from protocol import Failure, SCHEMA, atomic_json
import scenes


def _edges(obj, face):
    return [{"direction_vertices": [vert.index for vert in verts],
             "world_endpoints": [list(obj.matrix_world @ vert.co)
                                 for vert in verts]}
            for verts in (sorted(edge.verts, key=lambda vert: vert.index) for edge in face.edges)]


def _ray_pick(obj, mesh, ray):
    origin, direction = Vector(ray["origin"]), Vector(ray["direction"])
    if direction.length_squared == 0:
        raise ValueError("A world-space pick ray needs a nonzero direction")
    visible = [face for face in mesh.faces if not face.hide and
               all(not loop.vert.hide and not loop.edge.hide for loop in face.loops)]
    if not visible:
        raise ValueError("The target has no visible faces")
    points = [obj.matrix_world @ vert.co for vert in mesh.verts]
    tree = BVHTree.FromPolygons(points, [[vert.index for vert in face.verts] for face in visible])
    hit, _, index, _ = tree.ray_cast(origin, direction.normalized())
    if index is None:
        raise ValueError("The ray missed the visible control cage")
    face = visible[index]
    if len(face.verts) != 4:
        raise ValueError(f"Ray hit non-quad face {face.index}")
    ranked = []
    for loop in face.loops:
        start, end = sorted((loop.vert.index, loop.link_loop_next.vert.index))
        edge = points[end] - points[start]
        if edge.length_squared == 0:
            raise ValueError(f"Ray hit face {face.index} with a collapsed edge")
        factor = max(0.0, min(1.0, (hit - points[start]).dot(edge) / edge.length_squared))
        distance = (hit - (points[start] + factor * edge)).length
        ranked.append((distance, start, end, factor))
    ranked.sort()
    nearest, start, end, factor = ranked[0]
    edge_length = (points[end] - points[start]).length
    if ranked[1][0] - nearest <= edge_length * 1e-6:
        raise ValueError(f"Ambiguous edge on face {face.index}. Preview that seed_face to list its four directed edges.")
    return face, [start, end], factor, list(hit)


def loop_cut_report(params, job):
    request = params["loop_cut"]
    obj = scenes.find(bpy.context.view_layer.objects, request["object"])
    source = {"file": params["file"], "expected_sha256": params["expected_sha256"]}
    settings = dict(request.get("params", {}))
    try:
        core._available(obj)
        if obj.mode != "OBJECT":
            raise ValueError("Save the working copy in Object Mode before previewing a CLI cut")
        with selection._mesh_access(obj) as (mesh, _):
            hit = None
            if "ray" in request:
                if "direction_vertices" in settings:
                    raise ValueError("Use seed_face to specify a direction explicitly")
                face, ends, factor, hit = _ray_pick(obj, mesh, request["ray"])
                settings["direction_vertices"] = ends
                if "factor" not in settings:
                    settings["factor"] = 0.5 if settings.get("center") else factor
            else:
                index = request["seed_face"]
                if index >= len(mesh.faces):
                    raise ValueError(f"Seed face {index} is outside this control cage")
                face = mesh.faces[index]
            if len(face.verts) != 4 or face.hide or any(loop.vert.hide or loop.edge.hide for loop in face.loops):
                raise ValueError(f"Choose a visible seed quad. Face {face.index} is unavailable")
            report = {"object": obj.name, "seed_face": face.index, "read_only": True,
                      "source": source, "topology_sha256": selection._topology(mesh),
                      "addon_version": ".".join(map(str, bl_info["version"])),
                      "coordinate_space": "OBJECT_LOCAL", "world_matrix": [list(row) for row in obj.matrix_world],
                      "seed_edges": _edges(obj, face)}
            if hit is not None:
                report["hit_world"] = hit
            if "direction_vertices" not in settings:
                if settings:
                    raise ValueError("To list directions, send only object and seed_face. To preview, include params.direction_vertices")
                report["state"] = "choose_direction"
            else:
                report.update(mesh_precision_tools.preview_loop_cut(obj, mesh, face.index, settings))
                report["segment_count"] = len(report["segments"])
                selector = {"kind": "indices", "domain": "FACE", "indices": [face.index],
                            "topology_sha256": report["topology_sha256"]}
                operation = {"op": "mesh.flow", "object": obj.name, "tool": "native.loop_cut_slide",
                             "selector": selector,
                             "params": {**settings, "expected_preview_sha256": report["preview_sha256"]}}
                context = {"scene": bpy.context.scene.name, "view_layer": bpy.context.view_layer.name,
                           "frame": bpy.context.scene.frame_current, "mode": "OBJECT",
                           "active_object": obj.name, "selected_objects": [obj.name]}
                commit = {"schema_version": SCHEMA, "command": "model.prepare",
                          "params": {**source, "manifest": {"context": context, "operations": [operation]}}}
                report.update(state="ready", commit_request=commit)
                atomic_json(job / "loop-cut-commit.json", commit)
    except (ValueError, RuntimeError, OverflowError) as exc:
        raise Failure("INVALID_REQUEST", str(exc)) from exc
    path = job / "loop-cut-preview.json"
    atomic_json(path, report)
    if report.get("state") == "ready":
        segments = report["segments"]
        if len(segments) > 128:
            # Keep agent responses bounded. The artifact contains the complete plan.
            report["segments"] = segments[:128]
            report["inline_geometry_truncated"] = True
            for cut in report["cut_positions"]:
                cut.pop("stations")
            for key in ("source_faces", "source_edges", "fallbacks"):
                report[key + "_count"] = len(report[key])
                report[key] = report[key][:128]
    return {"loop_cut": report, "loop_cut_report": str(path)}

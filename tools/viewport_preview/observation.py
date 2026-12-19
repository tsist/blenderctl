# SPDX-License-Identifier: GPL-3.0-or-later
"""Orthographic composition using projected object bounds and supplied landmarks only."""
import math
import numpy as np
from mathutils import Vector

import framing
from reshoot import check

PRESETS = ("RIGHT", "FRONT", "TOP", "LEFT", "BACK", "BOTTOM",
           "FRONT_3Q", "FRONT_3Q_L", "REAR_3Q", "REAR_3Q_R", "TOP_3Q")


def targets(task, scene, layer, build):
    check(build == task["build"], "Blender build differs from observation")
    ctx = dict(scene=scene.name, view_layer=layer.name, frame=scene.frame_current,
               subframe=scene.frame_subframe, mm_per_unit=scene.unit_settings.scale_length * 1000)
    for key, value in ctx.items():
        check(task["context"].get(key, value) == value, f"Observation requires matching {key}")
    task["context"] = ctx
    names = list(task["required"])
    unresolved = []
    for name in task["references"]:
        if name in scene.objects:
            names.append(name)
        else:
            unresolved.append(name)
    names = list(dict.fromkeys(names + task.get("extra", [])))
    if task["question"] == "gap":
        task["pair"] = names[:2] if len(names) >= 2 else []
    names.extend(task["candidates"])
    task["unresolved_references"] = unresolved
    task["unknown"] = ["Confirm visible layers and relationships on the original PNG. Framing cannot prove visibility."]
    if unresolved:
        task["unknown"].append("Unmatched labels require visual identification.")
    for name in names:
        obj = layer.objects.get(name)
        check(obj is not None and obj.visible_get(view_layer=layer), f"Missing or hidden reference: {name}")
    check(names, "No named reference in this scene. Provide --objects for context.")
    return list(dict.fromkeys(names))


def _corners(obj, depsgraph):
    ev = obj.evaluated_get(depsgraph)
    box = np.array([list(ev.matrix_world @ Vector(c)) for c in ev.bound_box], dtype=float)
    check(np.isfinite(box).all() and np.ptp(box, axis=0).max() > 1e-8,
          f"Cannot frame bounds for {obj.name}")
    return box


def _axes(name):
    return np.array(framing.rotation_for_direction(framing.DIRECTION_VECTORS[name]))


def _candidate(preset, boxes, task, anchor):
    axes = _axes(preset)
    xy = boxes @ axes[:, :2]
    lo, hi = xy.min(axis=(0, 1)), xy.max(axis=(0, 1))
    width = max(hi - lo)
    centers = xy.mean(axis=1)
    paired = len(boxes) > 1 and task.get("pair") != []
    distance = np.linalg.norm(centers[1] - centers[0]) if paired else 0
    separation = float(distance / max(width, 1e-8))
    sizes = np.ptp(xy, axis=1)
    footprint = float(np.min(sizes) / max(width, 1e-8))
    eye = axes[:, 2]
    prior = task["prior"]
    suggested = [s.upper() for s in task["suggested"]]
    # Opposite sides can separate a different foreground. Prefer cardinal
    # views for a seam to avoid foreshortening a small change.
    cardinal = preset in PRESETS[:6]
    goal = task["question"]
    if goal == "center":
        score = (3 if preset == "FRONT" else 0) + footprint
    elif goal == "gap" and paired:
        score = 2 * separation + 0.2 * footprint + int(cardinal)
    elif anchor is None and paired:
        score = separation + 0.5 * footprint
    else:
        score = 0.45 if preset == "FRONT_3Q" else 0
        if anchor is not None:
            normal_hint = anchor - boxes[0].mean(axis=0)
            score += 0.4 * float(eye @ normal_hint) / max(np.linalg.norm(normal_hint), 1e-8)
    if prior in PRESETS:
        angle = float(eye @ _axes(prior)[:, 2])
        score += 0.12 * (1 - abs(angle))
        if anchor is not None and not paired:
            score += 0.6 * angle
        if preset == prior and goal != "center":
            score -= 0.8 if goal != "gap" else 0.01
        if goal == "layers" and preset in ("LEFT", "RIGHT") and prior.endswith(("3Q", "3Q_L", "3Q_R")):
            score += 0.1
    if preset in suggested:
        score += 0.06
    if preset in ("LEFT", "BACK", "BOTTOM"):
        score -= 0.08
    # A projected union, not a bounding sphere: every corner gets the margin.
    middle = boxes.mean(axis=(0, 1))
    center = middle + axes[:, :2] @ ((lo + hi) / 2 - middle @ axes[:, :2])
    return dict(preset=preset, center=center.tolist(), half=float(width / 2),
                separation_ratio=separation, smallest_span_ratio=footprint, rank=float(score))


def _near_pair(boxes):
    # Crop about the facing bounds. These are not actual contact points.
    a, b = boxes[:2]
    c = np.stack((a.mean(axis=0), b.mean(axis=0)))
    axis = np.argmax(np.abs(c[0] - c[1]))
    lo, hi = np.maximum(a.min(0), b.min(0)), np.minimum(a.max(0), b.max(0))
    near = (lo + hi) * 0.5
    ends = sorted((a, b), key=lambda box: box[:, axis].mean())
    first, last = ends[0][:, axis].max(), ends[1][:, axis].min()
    near[axis] = (first + last) * 0.5
    return near, last - first


def _prior_width(task):
    p = task["prior_projection"]
    if not p or p["is_perspective"]:
        return None
    w, h = p["region_wh"]
    return 2 * min(w, h) / (w * np.linalg.norm(p["world_to_clip"][0][:3]))


def _plan(task, boxes):
    mm = task["context"]["mm_per_unit"]
    anchor = np.array(task["anchor_mm"]) / mm if task["anchor_mm"] is not None else None
    choices = sorted((_candidate(name, boxes, task, anchor) for name in PRESETS),
                     key=lambda v: -v["rank"])
    task["directions"] = choices
    best = choices[0]
    goal = task["question"]
    paired = len(boxes) > 1 and task.get("pair") != []
    if goal == "gap" and not paired:
        task["unknown"].append("No second named object. Check both sides manually.")
    if anchor is None:
        task["unknown"].append("No verified hit. Only object bounds are available.")
    plans = [dict(best, role="context", reason={
        "center": "Front elevation with margins around all references",
        "gap": "Prioritize cardinal separation of the first pair within the reference frame",
        "layers": "Alternate angle considering previous view and suggested directions",
        "detail": "Frame the named objects before inspecting the marked area",
    }[goal])]
    if goal == "center" or (anchor is None and (not paired or goal != "gap")):
        second = next(c for c in choices if abs(_axes(best["preset"])[:, 2] @
                                                  _axes(c["preset"])[:, 2]) < 0.85)
        return (plans + [dict(second, role="alternate", reason="Check the same references from a complementary direction")])[:task["shots"]]
    view = best["preset"]
    margin_factor = 1 - 2 * task["margin"]
    full = 2 * best["half"] / margin_factor
    minimum = 0.0
    if goal == "gap" and paired:
        center, separation = _near_pair(boxes)
        minimum = separation * 1.35 / margin_factor
        reason = "Approximate junction of facing bounds, not a measured gap"
        if separation < 0:
            task["unknown"].append("Overlapping bounds cannot locate the interface. Confirm the landmark.")
            if anchor is None:
                return (plans + [dict(choices[1], role="alternate", reason="No verified point in overlapping bounds")])[:task["shots"]]
            center = anchor
            reason = "Bounds overlap. Zoom about the verified S2 point instead of guessing the contact"
            if task["prior"] in PRESETS and next(c for c in choices if c["preset"] == task["prior"])[
                    "separation_ratio"] >= 0.95 * best["separation_ratio"]:
                view = task["prior"]
        elif anchor is not None:
            # Retain the marked position along the interface, not its surface depth.
            axis = np.argmax(np.abs(boxes[0].mean(0) - boxes[1].mean(0)))
            for k in range(3):
                if axis != k:
                    low = boxes[:2, :, k].min(1).max()
                    high = boxes[:2, :, k].max(1).min()
                    if low <= high:
                        center[k] = np.clip(anchor[k], low, high)
    else:
        center = anchor
        reason = "S2 visible hit, not a back layer"
        if task["prior"] in PRESETS:
            view = task["prior"]
            if not paired and goal == "layers" and _prior_width(task):
                # Preserve the old local neighborhood while changing parallax.
                prior = task["prior_projection"]
                context_width = min(full, _prior_width(task) * 1.55)
                if context_width < full:
                    plans[0].update(role="local_context", center=list(prior["view_location"]),
                                    half=float(context_width * margin_factor / 2),
                                    reason="Reframe previous local neighborhood from a complementary angle")
    width = min(full * 0.36, (_prior_width(task) or full) * 0.66)
    if task["feature_mm"]:
        width = min(width, task["feature_mm"] * min(task["cell_size"], 1009) / (mm * 10.1))
        reason += ". Aim for at least 10 px per requested change, retaining both sides"
    width = min(full, max(width, minimum, 0.0003))
    if goal == "gap" and paired and anchor is None and task["feature_mm"] and separation >= 0:
        # Include an end of the common span so a thin line can be read
        # against the background. Do not infer its size from the bounds.
        axis = np.argmax(np.abs(boxes[0].mean(0) - boxes[1].mean(0)))
        upright = _axes(view)[:, 1]
        if abs(upright[axis]) < 1e-5:
            end = (boxes[:2] @ upright).max(axis=1).min()
            center += upright * max(0, end - center @ upright - width * 0.14)
    plans.append(dict(preset=view, center=center.tolist(), half=float(width * margin_factor / 2),
                      role="detail", reason=reason))
    if task["shots"] == 1:
        return [plans[-1] if anchor is not None and not paired else plans[0]]
    return plans


def compose(spec, objects, depsgraph):
    task = spec["_observation"]
    check([o.name for o in objects] == spec["objects"], "Some references cannot be framed")
    boxes = np.stack([_corners(o, depsgraph) for o in objects])
    task.update({k: spec[k] for k in ("margin", "lens", "cell_size", "solid_color")})
    if "lock" in task:
        task["same_source_bytes"] = task["prior_source"] == spec["expected_sha256"]
        if not task["same_source_bytes"]:
            task["unknown"].append("Different source. View, scale and frame locked. Recheck pose and placement manually.")
        plans = task.pop("lock")
        for p in plans:
            check(p["preset"] in PRESETS and len(p["center"]) == 3 and
                  all(math.isfinite(n) for n in p["center"]) and math.isfinite(p["half"]) and p["half"] > 0,
                  "Invalid saved view parameters")
            p["reason"] = "Repeat the original physical frame. Re-identify features on this version."
    else:
        plans = _plan(task, boxes)
    task["plans"] = plans
    task["visibility"] = "unknown"
    task["edit_authorized"] = False
    return [dict(view=framing.parse_view_token(p["preset"], "ORTHO"), mode="solid", plan=p)
            for p in plans], boxes


def document(task, tiles, boxes, names):
    """Report actual cropped screen extents. A box inside the image may be occluded."""
    mm = task["context"]["mm_per_unit"]
    for tile, plan in zip(tiles, task["plans"]):
        p = tile["projection_record"]
        matrix = np.asarray(p["world_to_clip"])
        wh = np.array(p["region_wh"])
        n = min(wh)
        side = tile["rect"][2]
        if "matrix" in plan:
            check(plan.pop("region") == list(wh) and
                  np.allclose(plan.pop("matrix"), matrix, rtol=1e-6, atol=1e-6),
                  "Locked projection changed. Check viewport size, pose and units")
        plan["center"] = p["view_location"]
        plan["view_distance"] = tile["view_distance"]
        scale = np.linalg.norm(matrix[0, :3]) * wh[0] / 2 * (side - 1) / (n - 1)
        plan["px_per_mm"] = float(scale / mm)
        plan["field_mm"] = float(side / plan["px_per_mm"])
        plan["zoom_vs_first"] = plan["px_per_mm"] / task["plans"][0]["px_per_mm"]
        if task["feature_mm"]:
            plan["feature_px"] = task["feature_mm"] * plan["px_per_mm"]
        clip = boxes @ matrix[:2, :3].T + matrix[:2, 3]
        screen = ((clip * [1, -1] + 1) * wh / 2 - 0.5 - (wh - n) // 2) * ((side - 1) / (n - 1))
        plan["projected_bounds_px"] = {name: [*points.min(0).tolist(), *points.max(0).tolist()]
                                       for name, points in zip(names, screen)}
        plan["cropped"] = [name for name, pts in zip(names, screen) if pts.min() < -0.5 or pts.max() > side - 0.5]
        if plan["cropped"] and plan["role"] in ("context", "alternate"):
            task["unknown"].append("Context crops references: " + ", ".join(plan["cropped"]))
        if not tile["has_content"]:
            task["unknown"].append(f"Low contrast in tile {tile['index']}. No visibility conclusion.")
    if task["feature_mm"] and max(p["feature_px"] for p in task["plans"]) < 10:
        task["unknown"].append("Below 10 px per requested change. Try two shots or re-mark a closer detail.")

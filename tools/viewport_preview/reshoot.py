# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind read-only S2 observations to a fresh preview. No edit or visibility inference."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys

SCHEMA = "blender.reshoot/1"
QUESTIONS = {"center": ("居中", "对中", "中心对齐", "center", "centred"),
             "gap": ("缝", "间隙", "间距", "净空", "配合", "gap", "clearance"),
             "layers": ("遮挡", "前后", "前层", "后层", "邻层", "重叠", "occlu", "layer"),
             "detail": ()}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def _verified(ref, *, document=False):
    path = Path(ref["file"])
    check(path.is_absolute() and path.is_file(), f"Missing local evidence: {path}")
    with path.open("rb") as stream:
        if document:
            raw = stream.read()
            digest = hashlib.sha256(raw).hexdigest()
        else:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    check(digest == ref["expected_sha256"], f"Evidence hash changed: {path}")
    if document:
        return json.loads(raw.decode("utf-8-sig"))


def _board(report):
    check(report["ok"] and report["source_unchanged"] and not report["isolate"]
          and not report.get("overlays"), "Need unchanged, in-place source and clean board")
    out = report["output_png"]
    _verified({"file": out["file"], "expected_sha256": out["sha256"]})
    return out


def _clean(tile):
    p = tile["projection_record"]
    check(p["version"] == 1 and not p.get("sculpt_pose") and
          not any(p[k] for k in ("xray", "local_view", "clip_planes", "backface_culling"))
          and p["crop"] == "center_square_align_corners", "Need ordinary saved-pose view")


def _read_record(payload):
    if isinstance(payload, str):
        payload = json.loads(Path(payload).read_text(encoding="utf-8-sig"))
    receipt = None
    if "data" in payload:
        check(payload["ok"] and payload["command"] == "sculpt.pinpoint", "Need successful pinpoint receipt")
        receipt = payload["data"]
        payload = receipt["report"]
    check(isinstance(payload, dict) and set(payload) == {"file", "expected_sha256"},
          "Provide the CLI receipt or data.report descriptor, not an unsigned record")
    r = _verified(payload, document=True)
    check(r["schema"] == "blender.view-mark/1" and r["version"] == 1 and r["action"] == "pinpoint"
          and r["status"]["edit_authorized"] is False, "Need a read-only view-mark v1")
    if receipt:
        check(all(receipt[k] == r["status"][k] for k in ("stage", "reasons", "edit_authorized")),
              "Receipt disagrees with record")
    # Use the producer's exact set of versioned files.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blenderctl"))
    try:
        from view_mark_contract import implementation
        check(r["implementation_sha256"] == implementation("pinpoint"), "S2 changed. Reissue pinpoint receipt")
    finally:
        sys.path.pop(0)
    q = r["request"]
    check(r["purpose"] != "holdout" and "external" not in q, "No reshoots from holdout or external images")
    if "source" in q:
        _verified(q["source"])
    if "display" in q:
        _verified(q["display"]["image"])
    if "view" in q:
        v = q["view"]
        board = _verified(v["report"], document=True)
        out = _board(board)
        i = v.get("tile", 0)
        tile = board["tiles"][i]
        _clean(tile)
        cam = r["camera"]
        check(Path(board["report_file"]).resolve() == Path(v["report"]["file"]).resolve()
              and Path(board["source_file"]).resolve() == Path(q["source"]["file"]).resolve()
              and board["source_sha256"] == q["source"]["expected_sha256"]
              and board["blender_build"] == r["build"]
              and Path(out["file"]).resolve() == Path(v["image"]["file"]).resolve()
              and out["sha256"] == v["image"]["expected_sha256"]
              and cam and cam["tile_index"] == i == tile["index"]
              and all(cam[k] == val for k, val in tile.items())
              and all(cam[k] == board[k] for k in ("source_sha256", "scene", "view_layer")),
              "Stale view, image or camera")
    else:
        check(not r["camera"] and not r.get("hits"), "Missing view for anchor")
    return payload, r


def _match(spec, key, value):
    check(spec.get(key, value) == value, f"Conflict with recorded {key}")
    spec[key] = value


def _fresh(spec):
    ref, r = _read_record(spec.pop("reshoot"))
    q, status, cam = r["request"], r["status"], r["camera"] or {}
    if "source" in q:
        _match(spec, "expected_sha256", q["source"]["expected_sha256"])
    question = spec.pop("question", "auto")
    if question == "auto":
        question = next((key for key, words in QUESTIONS.items()
                         if any(w in q["intent"].casefold() for w in words)), None)
        if not question:
            question = "gap" if q["scope"] == "between" else "layers" if r["reshoot"] else "detail"
    check(question in QUESTIONS, "Invalid observation goal")
    count = spec.pop("shots", 2)
    feature = spec.pop("feature_mm", None)
    check(type(count) is int and count in (1, 2), "Expected 1 or 2 shots")
    check(feature is None or (type(feature) in (float, int) and math.isfinite(feature) and feature > 0),
          "feature_mm must be a finite positive length")
    context = r["context"] or {}
    for field in ("scene", "view_layer", "frame", "subframe"):
        if field in cam:
            check(context.get(field, cam[field]) == cam[field], "Pose mismatch in S2")
            context[field] = cam[field]
    anchor = None
    if status["stage"] in ("located", "selection_preview") and "review_changed" not in status["reasons"]:
        points = r["hits"]["hits"]
        check(cam and r["original_mark"] and points and context["mm_per_unit"] > 0 and
              status["objects"] == [q["object"]], "Incomplete S2 anchor")
        anchor = [sum(p["world_mm"][i] for p in points) / len(points) for i in range(3)]
    extra = spec.pop("objects", [])
    required = [q["object"]] if q.get("object") else []
    hints = r.get("reshoot") or {}
    return dict(schema=SCHEMA, record=ref, build=r["build"], implementation_sha256=r["implementation_sha256"],
                intent=q["intent"], question=question, feature_mm=feature, shots=count, context=context,
                required=required, extra=extra, references=q.get("references", []),
                candidates=status.get("objects", []), original_mark=r["original_mark"], anchor_mm=anchor,
                prior=cam.get("preset"), prior_rect=cam.get("rect"), prior_projection=cam.get("projection_record"),
                stage=status["stage"], reasons=status["reasons"], suggested=hints.get("views", []))


def _locked(spec, prior):
    _board(prior)
    saved = prior["reshoot"]
    check(saved["schema"] == SCHEMA and saved["build"] == prior["blender_build"]
          and 1 <= len(prior["tiles"]) == len(saved["plans"]) <= 2, "Invalid reshoot lock")
    for tile, plan in zip(prior["tiles"], saved["plans"]):
        _clean(tile)
        check(tile["mode"] == "solid" and tile["projection"] == "ORTHO" and
              tile["preset"] == plan["preset"] and tile["projection_record"]["view_location"] == plan["center"]
              and tile["frame"] == saved["context"]["frame"] and tile["subframe"] == saved["context"]["subframe"],
              "Inconsistent reshoot lock")
    for key in ("cell_size", "margin", "solid_color", "lens"):
        _match(spec, key, saved[key])
    check("objects" not in spec and not any(k in spec for k in ("reshoot", "question", "shots", "feature_mm")),
          "Use --framing-from alone for repeat, without new intent, targets or marks")
    # A different version is allowed ONLY as an explicitly hash-pinned visual comparison.
    # Never reuse its predecessor's hit, region or mark.
    return dict(schema=SCHEMA, build=saved["build"], context=saved["context"],
                required=prior["focus_objects"], references=saved["references"], candidates=[],
                intent=saved["intent"], question=saved["question"], feature_mm=saved["feature_mm"],
                shots=len(saved["plans"]), locked_from=prior["report_file"], prior_source=prior["source_sha256"],
                lock=[dict(preset=p["preset"], center=p["center"], half=p["half"], role=p["role"],
                           matrix=t["projection_record"]["world_to_clip"], region=t["projection_record"]["region_wh"])
                      for p, t in zip(saved["plans"], prior["tiles"])])


def prepare(spec, prior, *, session):
    check(not session, "Use a one-shot saved-pose preview")
    allowed = {"file", "expected_sha256", "output", "question", "shots", "feature_mm", "reshoot",
               "objects", "mode", "solid_color", "cell_size", "margin", "projection"}
    check(not set(spec) - allowed, f"Unsupported reshoot options: {sorted(set(spec) - allowed)}")
    _match(spec, "mode", "solid")
    _match(spec, "projection", "ortho")
    check(prior is not None or "reshoot" in spec, "Missing --reshoot receipt")
    check(isinstance(spec.get("objects", []), list) and all(isinstance(n, str) and n for n in spec.get("objects", [])),
          "Provide a list of additional object names")
    task = _locked(spec, prior) if prior is not None else _fresh(spec)
    check(spec.get("expected_sha256"), "Pin the target copy with --expected-sha256")
    for key in ("scene", "view_layer", "frame"):
        if key in task["context"]:
            _match(spec, key, task["context"][key])
    spec.setdefault("solid_color", "random")
    check(spec["solid_color"] in ("random", "single", "material", "object"), "Use opaque solid colors")
    check(0.03 <= spec.get("margin", 0.10) <= 0.40, "Expected margin 0.03..0.40")
    check(type(spec.get("cell_size", 640)) is int and 256 <= spec.get("cell_size", 640) <= 1024, "Unexpected tile size")
    spec["_observation"] = task

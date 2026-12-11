# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the procedural curved quad strip used by model-loop-cut-preview.json."""

import argparse
import math
from pathlib import Path
import sys

import bpy


def create_fixture(output):
    if output.suffix.lower() != ".blend" or output.exists():
        raise ValueError("Select a new .blend output path")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    angles = tuple(math.radians(angle) for angle in (-60, -30, 0, 30, 60, 90, 120))
    columns = len(angles)
    rows = 5
    positions = [(math.cos(angle), float(row), math.sin(angle))
                 for row in range(rows) for angle in angles]
    faces = [(row * columns + col, row * columns + col + 1,
              (row + 1) * columns + col + 1, (row + 1) * columns + col)
             for row in range(rows - 1) for col in range(columns - 1)]
    mesh = bpy.data.meshes.new("Curved quad control cage")
    mesh.from_pydata(positions, [], faces)
    mesh.update()

    main = mesh.uv_layers.new(name="Layout UV")
    detail = mesh.uv_layers.new(name="Detail UV")
    for face in mesh.polygons:
        face.use_smooth = True
        band = face.index // (columns - 1)
        for corner in face.loop_indices:
            row, col = divmod(mesh.loops[corner].vertex_index, columns)
            main.uv[corner].vector = (col / columns, row / rows)
            detail.uv[corner].vector = (col * 0.06 + (0.4 if band >= 2 else 0), row * 0.13)

    obj = bpy.data.objects.new("CurvedOpen", mesh)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    create_fixture(args.output.resolve())

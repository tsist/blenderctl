"""Read a checked reference pack and stage locked, portable viewport guides."""
import csv
import math
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

from filesystem import FileGuard
from protocol import Failure, read_json


VIEW_AXES = {
    'front': ((1, 0, 0), (0, 0, 1)),
    'back': ((-1, 0, 0), (0, 0, 1)),
    'right': ((0, 1, 0), (0, 0, 1)),
    'left': ((0, -1, 0), (0, 0, 1)),
    'top': ((1, 0, 0), (0, 1, 0)),
    'bottom': ((1, 0, 0), (0, -1, 0)),
    'three_quarter': ((1, 1, 0), (-1, 1, 2)),
}
MM_PER_UNIT = {'mm': 1, 'cm': 10, 'm': 1000, 'in': 25.4}


def _lock_contents(collection, obj):
    collection.objects.link(obj)
    obj.hide_render = obj.hide_select = True
    obj.lock_location = obj.lock_rotation = obj.lock_scale = (True,) * 3


def _relative(root, value):
    if not isinstance(value, str):
        raise Failure('INVALID_REQUEST', 'Reference asset path must be relative to the pack')
    name = PurePosixPath(value.replace('\\', '/'))
    if name.is_absolute() or '..' in name.parts or ':' in value:
        raise Failure('INVALID_REQUEST', 'Reference asset path leaves its pack directory')
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise Failure('INVALID_REQUEST', 'Resolved reference asset path leaves its pack directory')
    return path


def _guard(stack, descriptor, byte_limit):
    if not Path(descriptor['file']).is_absolute():
        raise Failure('INVALID_REQUEST', 'Reference input requires an absolute file')
    handle = stack.enter_context(FileGuard(descriptor['file']))
    if not 0 < handle.size <= byte_limit:
        raise Failure('INVALID_REQUEST', f'Reference file exceeds its byte budget: {handle.path}')
    if handle.sha256() != descriptor['expected_sha256']:
        raise Failure('CONFLICT', f'Reference file changed: {handle.path}')
    return handle.path.resolve()


def _dimensions(path, ids):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != ['id', 'feature', 'value', 'unit', 'basis', 'source', 'status']:
            raise ValueError('Unexpected dimensions CSV columns')
        rows = list(reader)
    dimensions = {}
    for axis, identifier in ids.items():
        matches = [row for row in rows if row['id'] == identifier]
        if len(matches) != 1 or matches[0]['status'] not in ('confirmed', 'nominal'):
            raise ValueError(f'{axis} needs one confirmed or nominal dimension with id {identifier!r}')
        row = matches[0]
        unit = row['unit'].strip().lower()
        if unit not in MM_PER_UNIT:
            raise ValueError(f'{axis} dimension uses unsupported unit {unit!r}')
        value = float(row['value']) * MM_PER_UNIT[unit]
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f'{axis} dimension must be finite and positive')
        dimensions[axis] = value
    return dimensions


def _box(collection, name, dimensions):
    import bpy
    w, d, h = dimensions
    points = [(x * w / 2, y * d / 2, z * h)
              for z in (0, 1) for y in (-1, 1) for x in (-1, 1)]
    edges = [(i, i ^ axis) for i in range(8) for axis in (1, 2, 4) if not i & axis]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, edges, [])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.display_type = 'WIRE'
    obj.show_in_front = True
    _lock_contents(collection, obj)
    return obj.name


def _view(collection, name, image, axes, dimensions):
    import bpy
    from mathutils import Matrix, Vector
    horizontal, vertical = (Vector(axis).normalized() for axis in axes)
    normal = horizontal.cross(vertical).normalized()
    w, d, h = dimensions
    half = Vector((w / 2, d / 2, h / 2))
    span_x = sum(abs(axis) * side for axis, side in zip(horizontal, half)) * 2
    span_y = sum(abs(axis) * side for axis, side in zip(vertical, half)) * 2
    setback = sum(abs(axis) * side for axis, side in zip(normal, half))
    image_w, image_h = image.size

    item = bpy.data.objects.new(name, None)
    item.empty_display_type = 'IMAGE'
    item.data = image
    item.empty_display_size = max(span_x / image_w, span_y / image_h) * max(image_w, image_h)
    item.rotation_euler = Matrix((horizontal, vertical, normal)).transposed().to_euler()
    item.location = Vector((0, 0, h / 2)) - normal * (setback + min(w, d, h) * 0.01)
    item.empty_image_depth = 'BACK'
    item.empty_image_side = 'FRONT'
    item.show_empty_image_orthographic = True
    item.show_empty_image_perspective = False
    item.show_empty_image_only_axis_aligned = True
    item.color = (1, 1, 1, 0.65)
    item.use_empty_image_alpha = True
    _lock_contents(collection, item)
    return item.name


def stage(op):
    import bpy
    try:
        with ExitStack() as stack:
            pack = _guard(stack, op['pack'], 256 * 1024)
            manifest = read_json(pack)
            if manifest['schema_version'] != 1 or manifest['route'] not in ('manual', 'both'):
                raise ValueError('Expected a version 1 pack with manual views')
            prefix = 'REF_' + manifest['asset_id']
            if not prefix.removeprefix('REF_').strip() or len(prefix.encode('utf-8')) > 45:
                raise ValueError('Reference asset id must leave room for Blender object suffixes')
            if bpy.data.collections.get(prefix):
                raise Failure('CONFLICT', f'Reference collection already exists: {prefix}')
            root = pack.parent
            paths = {row['id']: _relative(root, row['path']) for row in manifest['views']['manual']}
            if len(paths) != len(manifest['views']['manual']) or not 4 <= len(paths) <= 8:
                raise ValueError('Expected four to eight uniquely named manual views')
            main_side = 'left' if op.get('main_side_axis') == '-X' else 'right'
            axes = {**VIEW_AXES, 'main_side': VIEW_AXES[main_side]}
            if not {'front', 'back', 'main_side'} <= paths.keys() or not paths.keys() <= axes.keys():
                raise ValueError('Use front, back, main_side and named orthographic views such as top')
            if len({axes[key] for key in paths}) != len(paths):
                raise ValueError('Each reference image needs a distinct view orientation')
            table = _relative(root, manifest['dimensions']['table'])
            resources = {_guard(stack, row, 2 * 1024 * 1024) for row in op['resources']}
            if len(resources) != len(op['resources']) or resources != {table, *paths.values()}:
                raise ValueError('Reference resources must bind the dimension CSV and manual images')
            ids = op.get('dimension_ids', {'width': 'width', 'depth': 'depth', 'height': 'height'})
            dimensions = _dimensions(table, ids)
            images = {}
            for key, path in paths.items():
                if path.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
                    raise ValueError(f'{key} reference must be PNG or JPEG')
                image = bpy.data.images.load(str(path), check_existing=False)
                if min(image.size) <= 0 or max(image.size) > 2048:
                    raise ValueError(f'{key} reference must decode at 2048 px or less')
                image.pack()
                image.filepath = '//' + path.name
                images[key] = image
    except (KeyError, TypeError, OSError, RuntimeError, ValueError, csv.Error) as exc:
        if isinstance(exc, Failure):
            raise
        raise Failure('INVALID_REQUEST', f'Cannot stage reference pack: {exc}') from exc

    settings = bpy.context.scene.unit_settings
    meters_per_unit = 1.0 if settings.system == 'NONE' else settings.scale_length
    blender_dimensions = tuple(dimensions[axis] / (1000 * meters_per_unit) for axis in ('width', 'depth', 'height'))
    collection = bpy.data.collections.new(prefix)
    bpy.context.scene.collection.children.link(collection)
    collection.hide_select = collection.hide_render = True
    collection['reference_dimensions_mm'] = list(dimensions[axis] for axis in ('width', 'depth', 'height'))
    box = _box(collection, prefix + '_Bounds', blender_dimensions)
    views = {key: _view(collection, prefix + '_' + key, images[key], axes[key], blender_dimensions) for key in paths}
    return {'op': op['op'], 'collection': collection.name, 'dimensions_mm': dimensions,
            'bounds': box, 'views': views, 'packed_images': len(images)}

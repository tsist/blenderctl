"""Compile named, affine millimetre dimensions into bounded model.prepare operations.

No Blender imports, scene access, eval, topology payloads or editing of source
models. Only feed changes() two compile_plan() outputs for the same fresh build.
The caller must bind the first plan to the exact reopened, unedited candidate.
"""
import math


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _scalar(x):
    _require(type(x) in (int, float) and -1e6 <= x <= 1e6, 'Expected a finite scalar within ±1000000')
    return x


def _name(x):
    _require(isinstance(x, str) and x.strip() and len(x.encode('utf8')) <= 52
             and x.isprintable(), 'Expected a printable, non-empty name up to 52 UTF-8 bytes')
    return x


def _mm(expr, values):
    if isinstance(expr, str):
        expr = {expr: 1}
    if not isinstance(expr, dict):
        return _scalar(expr)
    _require(1 <= len(expr) <= 32, 'Use 1–32 terms per dimension')
    terms = []
    for key, weight in expr.items():
        _require(key == '$' or key in values, f'Missing parameter {key}')
        terms.append(_scalar(weight) * (1 if key == '$' else values[key]))
    return _scalar(math.fsum(terms))


def _vector(expr, values):
    _require(isinstance(expr, list) and len(expr) == 3, 'Expected three coordinates')
    return [_mm(x, values) / 1000 for x in expr]


def compile_plan(recipe, values):
    """Recipe v1: collection, parts and optional positive affine constraints.

    Each part has a fixed axis and three local dimensions (Z is the primitive
    axis). Values, literals and the additive '$' term are mm. A cut names an
    earlier hidden primitive, never a pre-existing scene object.
    """
    _require(isinstance(recipe, dict) and {'collection', 'parts'} <= recipe.keys()
             <= {'collection', 'parts', 'positive'}, 'Invalid block recipe')
    _require(isinstance(values, dict) and len(values) <= 128, 'Expected a bounded parameter map')
    for key, value in values.items():
        _require(_name(key) != '$', 'Reserved parameter name')
        _scalar(value)
    parts = recipe['parts']
    _require(isinstance(parts, list) and 1 <= len(parts) <= 60, 'Use 1–60 primitives')
    positive = recipe.get('positive', [])
    _require(isinstance(positive, list) and len(positive) <= 128, 'Invalid constraint list')
    for expr in positive:
        _require(_mm(expr, values) > 0, f'Expected positive dimension: {expr}')
    root = _name(recipe['collection'])
    context = dict(scene='Scene', view_layer='ViewLayer', frame=1, mode='OBJECT',
                   selected_objects=[], active_object=None)
    ops = [dict(op='scene.configure', scene='Scene',
                units=dict(system='METRIC', scale_length=1, length_unit='MILLIMETERS')),
           dict(op='collection.create', name=root, parent=dict(scene='Scene'))]
    seen, cutters, used = set(), set(), set()
    rotations = {'X': [0, 90, 0], 'Y': [90, 0, 0], 'Z': [0, 0, 0]}
    required = {'name', 'kind', 'size', 'center'}
    for p in parts:
        _require(isinstance(p, dict) and required <= p.keys()
                 <= required | {'axis', 'bevel', 'cutter', 'cut'}, 'Invalid part fields')
        name = _name(p['name'])
        _require(name not in seen, f'Duplicate part {name}')
        seen.add(name)
        axis = p.get('axis', 'Z')
        _require(isinstance(axis, str) and axis in rotations, 'Use X, Y or Z')
        kind = p['kind']
        _require(kind in ('CUBE', 'CYLINDER'), 'Use CUBE or CYLINDER')
        size = _vector(p['size'], values)
        _require(min(size) >= 1e-5, f'Expected dimensions ≥0.01 mm for {name}')
        bevel = _scalar(p.get('bevel', 0)) / 1000
        _require(0 <= bevel < min(size) / 2, f'Check bevel on {name}')
        cutter = p.get('cutter', False)
        _require(type(cutter) is bool and not (cutter and ('cut' in p or bevel)), 'Use a plain cutter')
        settings = dict(segments=96, radius=.005, depth=.01) if kind == 'CYLINDER' else dict(size=.01)
        ops.extend([
            dict(op='object.create', name=name, collection=root, kind=kind, **settings),
            dict(op='mesh.scale_absolute', object=name, space='local', pivot='bounds_center',
                 data_scope='reject_shared', selection='ALL', dimensions=dict(zip('XYZ', size)), units='meters'),
            dict(op='object.transform', object=name, space='local', location=_vector(p['center'], values),
                 rotation_deg=rotations[axis]),
        ])
        if cutter:
            cutters.add(name)
            ops.append(dict(op='object.visibility', object=name, hide_render=True, hide_viewport=True))
            continue
        if bevel:
            ops.append(dict(op='mesh.normals', object=name, data_scope='reject_shared',
                            recalculate=False, smooth=True))
        if 'cut' in p:
            operand = _name(p['cut'])
            _require(operand in cutters, 'Only an earlier named cutter can be used')
            used.add(operand)
            ops.append(dict(op='modifier.add', object=name, name='Bore', type='BOOLEAN',
                            settings=dict(object=operand, operation='DIFFERENCE', solver='EXACT')))
        if bevel:
            ops.append(dict(op='modifier.add', object=name, name='Edge radius', type='BEVEL',
                            settings=dict(width=bevel, segments=6, angle_limit_deg=28)))
            ops.append(dict(op='hard_surface.stack', object=name, tool='stack_add',
                            params=dict(name='Surface normals', type='WEIGHTED_NORMAL',
                                        settings=dict(keep_sharp=True, weight=50))))
    _require(used == cutters, 'Unused Boolean cutter')
    return dict(initial_scene='Scene', context=context, operations=ops)


def changes(old_manifest, new_manifest):
    """Differ two generated plans. Emit absolute edits on changed channels only."""
    for plan in (old_manifest, new_manifest):
        _require(isinstance(plan, dict) and plan.keys() == {'initial_scene', 'context', 'operations'}
                 and plan['initial_scene'] == 'Scene' and isinstance(plan['operations'], list),
                 'Expected a new scene plan')
    a, b = old_manifest['operations'], new_manifest['operations']
    _require(old_manifest['context'] == new_manifest['context'] and len(a) == len(b), 'Changed scene or count')
    hidden = {op['object'] for op in a if op['op'] == 'object.visibility' and op['hide_viewport']}
    edits, owned = [], set()
    for before, after in zip(a, b):
        if before == after:
            if before['op'] == 'object.create':
                owned.add(before['name'])
            continue
        op, name = before['op'], before.get('object')
        _require(name in owned and op in ('mesh.scale_absolute', 'object.transform'),
                 'Only the dimensions and positions of generated primitives can change')
        field = 'dimensions' if op == 'mesh.scale_absolute' else 'location'
        _require(field in after and {**before, field: after[field]} == after,
                 'Changed primitive, modifier, selection or frame')
        if op == 'object.transform':
            edits.append(dict(op=op, object=name, space='local', location=after[field]))
            continue
        dims = {k: v for k, v in after[field].items() if v != before[field][k]}
        _require(dims and after['data_scope'] == 'reject_shared', 'Invalid local dimension delta')
        if name in hidden:
            edits.append(dict(op='object.visibility', object=name, hide_viewport=False))
        edits.append({**after, field: dims})
        if name in hidden:
            edits.append(dict(op='object.visibility', object=name, hide_viewport=True))
    _require(edits, 'No changed dimensions or positions')
    return dict(context=new_manifest['context'], operations=edits)

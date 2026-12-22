"""Public transport and offline discovery for the embedded hard-surface extension."""

import json
from protocol import Failure, ROOT
from scene_contract import NAME, BOOL, array, integer, obj, enum, number, validate


CATALOG_FILE = ROOT / 'docs' / 'hard-surface-0.3.13-catalog.json'
with CATALOG_FILE.open(encoding='utf-8') as stream:
    CATALOG = json.load(stream)
SELECTOR_SCHEMA = CATALOG['selectors']

FACE_FLOW = {
    **obj({'object': NAME, **CATALOG['face_flow_properties']}, ['object', 'layer']),
    'anyOf': [{'required': ['trace']}, {'required': ['scan']}],
    'dependentRequired': {'trace': ['reference']},
}


def normalize_face_flow(value):
    validate(value, FACE_FLOW, '$.params.face_flow')
    if not value.keys() & {'trace', 'scan'} or 'trace' in value and 'reference' not in value:
        raise Failure('INVALID_REQUEST', 'Face flow needs scan or trace, and trace requires reference')
    # The installed add-on validates semantics including image identity and fills defaults.
    return value


OPEN = {'type':'object', 'additionalProperties':True}
SURFACE_SWEEP = obj({'object': NAME, 'params': OPEN})
CUT_PLACEMENT = {'factor': number(0.0001, 0.9999), 'cuts': integer(1, 32),
                 'center': BOOL, 'even': BOOL, 'flip': BOOL, 'preserve_shape': BOOL}
CUT_DIRECTION = {**array(integer(0, 999999), 2, 2), 'uniqueItems': True}
LOOP_CUT_SUBMIT = obj({**CUT_PLACEMENT, 'direction_vertices': CUT_DIRECTION,
                      'expected_preview_sha256': {'type': 'string', 'pattern': r'^(?:[0-9a-f]{64})?$'}},
                     ['direction_vertices'])
LOOP_CUT = {'oneOf': [
    obj({'object': NAME, 'seed_face': integer(0, 999999), 'params': {'oneOf': [obj({}),
         obj({**CUT_PLACEMENT, 'direction_vertices': CUT_DIRECTION}, ['direction_vertices'])]}},
        ['object', 'seed_face']),
    obj({'object': NAME, 'ray': obj({'origin': array(number(), 3, 3), 'direction': array(number(), 3, 3)}),
         'params': obj(CUT_PLACEMENT, [])}, ['object', 'ray']),
]}
FLOW = obj({'op':{'const':'mesh.flow'}, 'object':NAME, 'tool':NAME, 'selector':SELECTOR_SCHEMA,
            'params':OPEN, 'repeat':integer(1,64), 'protect':array(SELECTOR_SCHEMA,0,128),
            'allow_expansion':BOOL}, ['op','object','tool','selector'])
STACK = obj({'op':{'const':'hard_surface.stack'}, 'object':NAME, 'tool':NAME, 'params':OPEN},
            ['op','object','tool'])
LOOKUP = obj({'object':NAME, 'selector':SELECTOR_SCHEMA})
AUDIT_PROBE = obj({'objects':array(NAME,1,2), 'point_mm':array(number(),3,3),
                   'direction':array(number(),3,3)})
AUDIT_MM_VECTOR = array(number(-1e9, 1e9), 3, 3)
AUDIT_DISTANCE = number(1e-5, 1e9)
AUDIT_BORE = obj({
    'kind': enum('BORE'), 'object': NAME, 'point_mm': AUDIT_MM_VECTOR,
    'direction': AUDIT_MM_VECTOR, 'stations_mm': array(number(-1e9, 1e9), 1, 16),
    'max_radius_mm': AUDIT_DISTANCE, 'axial_window_mm': array(number(-1e9, 1e9), 2, 2),
    'angular_samples': integer(8, 64), 'through_radius_mm': number(0, 1e9),
}, ['kind', 'object', 'point_mm', 'direction', 'stations_mm', 'max_radius_mm', 'axial_window_mm'])
AUDIT_WALL = obj({
    'kind': enum('WALL'), 'object': NAME, 'point_mm': AUDIT_MM_VECTOR,
    'max_search_mm': AUDIT_DISTANCE, 'max_thickness_mm': AUDIT_DISTANCE,
})
GEOMETRY_AUDIT = obj({'objects':array(NAME,1,16), 'representations':array(enum('SOURCE','EVALUATED'),1,2),
                      'self_intersection':BOOL, 'probes':array(AUDIT_PROBE,0,128),
                      'pairs':array(array(NAME,2,2),0,32),
                      'measurements':array({'oneOf':[AUDIT_BORE,AUDIT_WALL]},0,32),
                      'max_triangles':integer(1,300000)}, ['objects'])

# Kept in sync with hard_surface_workflow_addon.review_grid. The add-on module
# imports Blender, so the public CLI validates the same finite vocabulary here
# without loading the add-on outside the worker.
REVIEW_LAYOUTS = {'2x2': 4, '3x3': 9}
REVIEW_SHADINGS = ('CLAY', 'MATERIAL', 'SCENE')
REVIEW_DISPLAYS = ('DEFAULT', 'SOLID', 'CONTROL_CAGE', 'EVALUATED_WIRE')
REVIEW_PROJECTIONS = ('ORTHO', 'PERSP')
REVIEW_DIRECTIONS = ('TOP', 'BOTTOM', 'LEFT', 'RIGHT', 'FRONT', 'REAR',
                     'FRONT_3Q', 'REAR_3Q', 'TOP_3Q', 'WIREFRAME')
REVIEW_ALIASES = {'HERO': 'FRONT_3Q', 'WIRE': 'WIREFRAME'}
REVIEW_VIEW = {'oneOf': [
    {'type': 'string', 'minLength': 1, 'maxLength': 63,
     'pattern': r'^[^\x00-\x1f\x7f]+$'},
    obj({'camera': NAME}),
]}
REVIEW_FRAMING = obj({
    'center': array(number(-1e9, 1e9), 3, 3),
    'ortho_scale': number(1e-5, 1e9),
})
REVIEW_GRID = obj({
    'layout': enum(*REVIEW_LAYOUTS),
    'objects': {**array(NAME, 1, 1000), 'uniqueItems': True},
    'collection': NAME,
    'views': array(REVIEW_VIEW, 1, 9),
    'shading': enum(*REVIEW_SHADINGS),
    'display': enum(*REVIEW_DISPLAYS),
    'subdivision_level': integer(0, 3),
    'projection': enum(*REVIEW_PROJECTIONS),
    'cell_size': integer(128, 1024),
    'margin': number(0.03, 0.5),
    'samples': integer(1, 128),
    'framing': REVIEW_FRAMING,
}, [])


def normalize_review_grid(value):
    """Validate one read-only review-grid request without accepting output paths."""
    validate(value, REVIEW_GRID, '$.params.review_grid')
    params = dict(value)
    if 'objects' in params and 'collection' in params:
        raise Failure('INVALID_REQUEST', 'review_grid accepts objects or collection, not both')
    if 'objects' in params and len(set(params['objects'])) != len(params['objects']):
        raise Failure('INVALID_REQUEST', 'review_grid objects contains a duplicate name')
    layout = params.get('layout', '2x2')
    if 'views' in params:
        expected = REVIEW_LAYOUTS[layout]
        if len(params['views']) != expected:
            raise Failure('INVALID_REQUEST',
                          f'review_grid layout {layout} requires exactly {expected} views')
        for view in params['views']:
            if not isinstance(view, str):
                continue
            preset = REVIEW_ALIASES.get(view.upper(), view.upper())
            if preset not in REVIEW_DIRECTIONS:
                raise Failure('INVALID_REQUEST',
                              f'Unknown review_grid view {view!r}; use a supported direction or {{"camera": name}}')
    if 'framing' in params and params.get('projection', 'ORTHO') != 'ORTHO':
        raise Failure('INVALID_REQUEST', 'review_grid framing requires ORTHO projection')
    if 'subdivision_level' in params and params.get('display') != 'EVALUATED_WIRE':
        raise Failure('INVALID_REQUEST', 'review_grid subdivision_level requires display EVALUATED_WIRE')
    return params


_GUIDE_TOOLS = {'looptools.remove_annotation', 'looptools.remove_gpencil'}
_ONE_PASS = _GUIDE_TOOLS | {'native.split_face', 'patch.quad_grid', 'native.loop_cut_slide'}
_NO_EXPANSION = _GUIDE_TOOLS | {'native.loop_cut_slide'}
_VISUAL_REVIEW_EXCLUSIONS = {
    'align.axis', 'align.plane', 'align.reference', 'mesh.snap_symmetry',
    'array.linear', 'array.radial', 'vertex.connect', 'vertex.merge',
    'native.loop_cut_slide', 'native.inset', 'native.flange', 'patch.quad_grid', 'native.split_face',
    'native.bridge', 'support.edge', 'support.face', 'profile_dimension_create', 'profile_dimension_resize',
    'profile_dimension_inspect', 'profile_work_plane_create', 'profile_work_plane_inspect',
    'profile_work_plane_update', 'surface_path_cutter', 'section_surface', 'shell_panel_seat',
    'shell_panel_seat_resize', 'surface_sweep', 'fillet_strip_refit', 'boolean_seam_cleanup',
}


def preflight_tools(operations):
    """Reject static errors before launching Blender. Selection and ownership
    must still be resolved against the actual evolving scene by the worker.
    """
    for index, op in enumerate(operations):
        if op['op'] not in ('mesh.flow', 'hard_surface.stack'):
            continue
        mesh = op['op'] == 'mesh.flow'
        tool = op['tool']
        spec = CATALOG['mesh_tools' if mesh else 'stack_tools'].get(tool)
        def reject(reason):
            raise Failure('INVALID_REQUEST',
                          f"Operation {index} ({op['op']}, {op['object']!r}, {tool}): {reason}")
        if spec is None:
            reject('Unknown tool for this operation. Check model flow-tools')
        if mesh:
            if tool in _ONE_PASS and op.get('repeat', 1) != 1:
                reject('This tool requires one pass (repeat=1)')
            if tool in _NO_EXPANSION and op.get('allow_expansion'):
                reject('This tool does not permit allow_expansion')
            if tool in _GUIDE_TOOLS and op.get('protect'):
                reject('Named guide maintenance does not accept protect')
        elif 'native_settings' in spec or tool.startswith('stack_') or tool in {
                'boolean_batch', 'boolean_slice', 'boolean_rebind', 'boolean_consumers',
                'array_linear', 'array_radial', 'revolve'}:
            params = op.get('params', {})
            missing = set(spec['required']) - params.keys()
            extra = params.keys() - set(spec['required']) - set(spec['optional'])
            if missing or extra:
                reject(f"Missing fields {sorted(missing)} or unknown fields {sorted(extra)}")
            if tool == 'stack_toggle' and not params.keys() & {'render', 'viewport'}:
                reject('Specify viewport or render, or both')


def describe(tool=None, *, review_grid=False, geometry_audit=False, face_flow=False):
    data = CATALOG
    edition = {'version': data['version'], 'supported_blender': data['supported_blender']}
    if face_flow:
        return {
            **edition,
            'command': 'model inspect FILE --expected-sha256 SHA --face-flow REQUEST.json',
            'schema': FACE_FLOW,
            'example': {'object': 'Object', 'layer': 'CONTROL_CAGE',
                        'reference': {'source': 'Original tutorial URL or file', 'stage': '00:14:28',
                                      'region': 'Front wheel arch', 'landmark': 'Upper support edge'},
                        'trace': {'kind': 'EDGE_LOOP', 'edge': 42}, 'scan': {}},
            'constraints': {
                'trace': 'Requires all four reference fields. FACE_STRIP requires the face and an incident direction edge. An optional still-image landmark uses top-left pixel coordinates and the still SHA-256.',
                'scan': 'Returns geometric and topological candidates for manual review, with budget and hidden coverage. A scan-only request may omit reference.',
                'mesh_sha256': 'Supply a prior identity.mesh_sha256 when reusing its seed. Changing representation, context or mesh invalidates the binding.',
                'evaluation': 'EVALUATED reads the actual saved viewport dependency graph in Object Mode. It does not force a render or diagnostic subdivision level.',
            },
            'output': 'data.face_flow and face-flow-report.json in the job directory',
        }
    if geometry_audit:
        return {
            **edition,
            'command': 'model inspect FILE --expected-sha256 SHA --geometry-audit REQUEST.json',
            'schema': GEOMETRY_AUDIT,
            'example': {'objects': ['Object'], 'representations': ['SOURCE', 'EVALUATED'],
                        'self_intersection': True},
            'fields': {
                'objects': 'Exact mesh object names in the selected scene and view layer.',
                'representations': 'SOURCE reads the mesh datablock. EVALUATED includes evaluated modifiers.',
                'self_intersection': 'Report triangle interior crossings and positive-area coplanar overlaps separately for each object and representation. Inspect coverage and budget status.',
                'probes': 'Each probe identifies one or two objects and a world-space line by point_mm and direction.',
                'pairs': 'Exact distinct object-name pairs for cross-surface crossings and coplanar overlaps. Check containment and swept motion separately.',
                'measurements': 'BORE estimates the local center, sampled minimum chord and clear or blocked lines in a finite axial window. WALL snaps to the nearest unambiguous surface and measures inward along its world normal. Use world millimetres.',
                'max_triangles': 'Upper bound for each audited mesh representation.',
            },
            'output': 'data.geometry_audit and geometry-audit.json in the job directory',
        }
    if review_grid:
        return {**edition, 'command': 'model inspect FILE --expected-sha256 SHA --review-grid REQUEST.json',
                'capture_only': 'Use --review-grid alone to capture images without mesh diagnostics. Review the images visually.',
                'schema': REVIEW_GRID, 'view_presets': list(REVIEW_DIRECTIONS), 'view_aliases': REVIEW_ALIASES,
                'layout_cells': REVIEW_LAYOUTS, 'constraints': {
                    'subdivision_level': 'Requires EVALUATED_WIRE; overrides enabled Subdivision Surface modifiers on temporary geometry.',
                    'framing': 'Requires ORTHO projection. Reuse the same center, ortho_scale and views for matched panels.',
                    'display': 'Read views[].display for each tile. In DEFAULT mode a wire tile may include evaluated solids; wireframe.included and omitted describe its objects.',
                    'edge_budget': 'Explicit CONTROL_CAGE and EVALUATED_WIRE require all target edges within 50000 and 100000 edges respectively. An over-budget request fails before export.'},
                'output': 'review-grid.png and review-grid.json in the job directory'}
    if tool is None:
        return {**edition, 'mesh_tools':list(data['mesh_tools']),
                'stack_tools':list(data['stack_tools']), 'selectors':data['selectors'],
                'mesh_operation':FLOW,'stack_operation':STACK,
                'selection_preview':'model inspect --flow-selection <json>',
                'candidate_selection':'model prepare --manifest <json> --flow-selection <json>',
                'selection_handoff': 'Review flow_selection.affected, then use the complete commit_selector with the current file digest. Reinspect on conflict.',
                'edit_integrity_only': 'Hard-surface edits use data identities on save and reopen. This does not cover checks inside individual tools or explicit QA requests.',
                'visual_review': 'Use --review-grid alone for visual review. Bare model inspect includes mesh diagnostics.',
                'known_geometry_checks': sorted(_VISUAL_REVIEW_EXCLUSIONS |
                                                {k for k in data['mesh_tools'] if k.startswith('form.')}),
                'batch_recovery':'In batches of 8+ operations with hard-surface tools, model-progress.jsonl records completed in-memory operations. Only complete lines count. A progress log is not a saved candidate. If flow-selection-recovery.json exists, verify the saved digest and retry just the corrected lookup.',
                'saved_panel_controls':'model panel-controls --help',
                'review_grid':'model flow-tools --review-grid',
                'geometry_audit':'model flow-tools --geometry-audit',
                'face_flow':'model flow-tools --face-flow',
                'detail':'model flow-tools --tool <tool id>'}
    for group in ('mesh_tools','stack_tools'):
        if tool in data[group]:
            detail = {**data[group][tool], **edition, 'tool': tool,
                      'request_operation': 'mesh.flow' if group == 'mesh_tools' else 'hard_surface.stack'}
            if group == 'mesh_tools':
                detail['operation_limits'] = {
                    'repeat_max': 1 if tool in _ONE_PASS else FLOW['properties']['repeat']['maximum'],
                    'allow_expansion_permitted': tool not in _NO_EXPANSION,
                    'protect_permitted': tool not in _GUIDE_TOOLS,
                }
            if tool in _VISUAL_REVIEW_EXCLUSIONS or tool.startswith('form.'):
                detail['visual_review_warning'] = (
                    'This legacy tool includes automatic geometric checks. Do not run for visual-only work. '
                    'Review the tool parameters and choose a different editing operation.')
            if tool == 'array.radial':
                detail['array_handoff'] = (
                    'Copies the selected mesh elements. Use degrees. A full turn uses angle / count, '
                    'a partial turn uses angle / (count - 1) to include the endpoint. Reinspect the selection.')
            elif tool == 'array_radial':
                detail['array_handoff'] = (
                    'Adds an object modifier and a pivot controller. Use radians. The controller step is '
                    'angle / count even for partial turns. Changing the modifier count alone keeps the old step.')
            if tool == 'native.space_evenly':
                detail['selection_hint'] = 'Try a continuous open chain. For a full ring consider looptools.space.'
            if tool == 'native.loop_cut_slide':
                detail.update(preview_command='model inspect FILE --expected-sha256 SHA --loop-cut REQUEST.json',
                              preview_schema=LOOP_CUT,
                              example={'object': 'Panel', 'seed_face': 1, 'params': {'direction_vertices': [2, 3],
                                       'cuts': 3, 'center': True, 'preserve_shape': True}},
                              output='Submit the preview commit_request with blenderctl request, then use the returned reselect request.')
            return detail
    raise Failure('INVALID_REQUEST',f'Unknown hard surface tool: {tool}')

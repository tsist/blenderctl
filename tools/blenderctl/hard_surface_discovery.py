"""Offline hard-surface discovery in the relocatable public source package."""

from collections import Counter
import sys

from protocol import Failure, ROOT, VERSION, read_json
from production_contract import ANIMATION_RELEASE, HARD_SURFACE, HARD_SURFACE_INVENTORIES, HARD_SURFACE_MODEL_RELEASE, hard_surface_inventory

CURRENT_EDITION = HARD_SURFACE_MODEL_RELEASE
ACTION_EDITIONS = {'0.3.8', CURRENT_EDITION}
CLI_FILE = ROOT / 'tools' / 'blenderctl' / 'cli.py'
REQUEST_SCHEMA = 'docs/cli/schemas/request.schema.json'
MODEL_SCHEMA = 'docs/cli/schemas/model-manifest.schema.json'
CLI_SKILL = 'skills/blender-cli/SKILL.md'
MODELING_SKILL = 'https://github.com/tsist/blender-hard-surface-workflow/blob/v{edition}/skills/blender-hard-surface-modeling/SKILL.md'

STRING = {'type': 'string', 'minLength': 1}
SHA256 = {'type': 'string', 'pattern': '^[0-9a-f]{64}$'}
INDEX = {'type': 'integer', 'minimum': 0, 'maximum': 2**31 - 1}
XYZ = {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3}
DOMAIN = {'enum': ['VERT', 'EDGE', 'FACE']}
PATH_DOMAINS = {'edge_loop': 'EDGE', 'edge_ring': 'EDGE', 'vertex_loop': 'VERT', 'face_loop': 'FACE'}
PANEL_INSPECTIONS = {'inspect-mode', 'inspect-preview', 'inspect-sweep'}
PANEL_MODE_MUTATIONS = {'enter-edit', 'exit-edit', 'preview-selection', 'pick-path-direction'}
PANEL_FROM_INSPECTION = {
    'execute-preview': ('inspect-preview', 'data.execute_request'),
    'clear-preview': ('inspect-preview', 'data.clear_request'),
    'enter-edit': ('inspect-mode', 'data.requests.enter-edit'),
    'exit-edit': ('inspect-mode', 'data.requests.exit-edit'),
    'preview-selection': ('inspect-mode', 'data.mode_sha256'),
    'pick-path-direction': ('inspect-mode', 'data.mode_sha256'),
    'commit-sweep': ('inspect-sweep', 'data.commit_request'),
}


def add_arguments(parser):
    parser.add_argument('--product', choices=(HARD_SURFACE, 'animation', 'observation'))
    parser.add_argument('--edition', choices=(*HARD_SURFACE_INVENTORIES, ANIMATION_RELEASE))
    display = parser.add_mutually_exclusive_group()
    display.add_argument('--actions', action='store_true')
    display.add_argument('--action')
    display.add_argument('--summary', action='store_true')
    parser.add_argument('--query')
    parser.add_argument('--status')
    parser.add_argument('--limit', type=int, default=25)
    parser.add_argument('--offset', type=int, default=0)


def closed_schema(required, optional=None):
    return {'type': 'object', 'properties': {**required, **(optional or {})},
            'required': list(required), 'additionalProperties': False}


def index_list(minimum, maximum=None):
    result = {'type': 'array', 'items': INDEX, 'minItems': minimum, 'uniqueItems': True}
    if maximum is not None:
        result['maxItems'] = maximum
    return result


def panel_selector(kind, sampled, edition):
    required = {'kind': {'const': kind}}
    optional = {'topology_sha256': SHA256}
    edge = {'oneOf': [INDEX, index_list(2, 2)]}
    if kind in PATH_DOMAINS:
        if kind == 'face_loop':
            required.update(seed_face=INDEX, direction_edge=edge)
        else:
            required['seed_edge'] = edge
        if sampled:
            required['sampling'] = closed_schema({'step': {**INDEX, 'minimum': 1}},
                {'phase': INDEX, 'limit': {**INDEX, 'minimum': 1}})
        else:
            optional['domain'] = {'const': PATH_DOMAINS[kind]}
    else:
        required['domain'] = DOMAIN
        if kind == 'indices':
            required['indices'] = index_list(1)
        elif kind == 'box':
            required.update(space={'enum': ['LOCAL', 'WORLD']}, minimum=XYZ, maximum=XYZ)
    schema = closed_schema(required, optional)
    if edition == CURRENT_EDITION and not sampled:
        schema['properties']['region_sha256'] = SHA256
        if PATH_DOMAINS.get(kind, 'EDGE') == 'EDGE':
            schema['properties']['slide_rails_sha256'] = SHA256
            constraint = {'required': ['region_sha256']}
            if kind not in PATH_DOMAINS:
                constraint['properties'] = {'domain': {'const': 'EDGE'}}
            schema['dependentSchemas'] = {'slide_rails_sha256': constraint}
    return schema


def panel_schema(edition, operation, branch=None):
    required = {'edition': {'const': edition}, 'operation': {'const': operation},
                'file': STRING, 'expected_sha256': SHA256}
    optional = {}
    nonempty = {'type': 'object', 'minProperties': 1}
    if operation in ('inspect-sweep', 'commit-sweep'):
        required['object'] = STRING
        optional['station_positions_mm'] = {'type': 'object', 'minProperties': 1,
                                             'maxProperties': 1, 'additionalProperties': XYZ}
        if operation == 'commit-sweep':
            required['expected'] = closed_schema({'preview_sha256': SHA256})
    elif operation in ('choose-tool', 'configure-tool'):
        required['tool_id'] = STRING
        if operation == 'configure-tool':
            required['changes'] = {**closed_schema({}, {'parameters': nonempty, 'controls': nonempty}),
                                   'minProperties': 1}
    elif operation not in PANEL_INSPECTIONS:
        required['object'] = STRING
        if operation in PANEL_MODE_MUTATIONS:
            required['expected'] = closed_schema({'mode_sha256': SHA256})
            if operation in ('preview-selection', 'pick-path-direction'):
                sampled = operation == 'pick-path-direction'
                kinds = list(PATH_DOMAINS) + ([] if sampled else ['current', 'indices', 'box'])
                required['selector'] = (panel_selector(branch, sampled, edition) if branch else
                                        {'oneOf': [panel_selector(kind, sampled, edition) for kind in kinds]})
                if sampled:
                    optional['ordered_indices'] = index_list(1, 2)
        elif operation == 'execute-preview':
            required['expected'] = closed_schema({'tool': STRING, 'preview_sha256': SHA256})
        elif operation == 'clear-preview':
            required['expected'] = closed_schema({'preview_sha256': {'oneOf': [SHA256, {'type': 'null'}]}})
        elif operation == 'reset-params':
            required['expected'] = closed_schema({'tool': STRING, 'params': nonempty})
        elif operation == 'reload-profile':
            saved_name = {'oneOf': [STRING, {'type': 'null'}]}
            required.update(expected=nonempty, plane_object=saved_name, cutter_object=saved_name)
    return closed_schema(required, optional)


def argument(name, flag=None, *, required=True):
    value = SHA256 if name == 'expected_sha256' else {**STRING, 'format': 'path'}
    return {'name': name, 'flag': flag, 'required': required, 'value_schema': value}


def launcher(command, help_args, arguments, output, **details):
    # Use the interpreter already serving discovery. The source package can
    # move, and even help commands must work before a Blender runtime install.
    prefix = [sys.executable, '-B', str(CLI_FILE)]
    return {'runner': 'public', 'file_present': CLI_FILE.is_file(),
            'argv': prefix + help_args, 'command_argv': prefix + command,
            'arguments': arguments, 'output': output, **details}


def prepare_launchers(route):
    tool = route['tool']
    help_args = ['model', 'flow-tools', '--tool', tool]
    parameter = route.get('branch_parameter')
    results = []
    for state in (True, False) if parameter else (None,):
        fields = {'op': route['operation'], 'tool': tool}
        details = {'request_fields': fields}
        if 'branch' in route:
            details['branch'] = route['branch']
        if parameter:
            fields['params'] = {parameter: state}
            details.update(branch_parameter=parameter, branch_value=state)
        results.extend((
            launcher(['model', 'prepare'], help_args,
                     [argument('file', '--file'), argument('expected_sha256', '--expected-sha256'),
                      argument('manifest', '--manifest'), argument('flow_selection', '--flow-selection', required=False)],
                     'working_candidate', request_schema=MODEL_SCHEMA, request_fields_path='operations[]', **details),
            launcher(['request'], help_args, [argument('request')], 'working_candidate',
                     relation='alternative', request_command='model.prepare', request_schema=REQUEST_SCHEMA,
                     request_fields_path='params.manifest.operations[]', **details),
        ))
    return results


def inspect_launchers(route):
    flag = route['flag']
    field = flag.removeprefix('--').replace('-', '_')
    help_args = ['model', 'flow-tools']
    help_args += ['--tool', route['tool']] if 'tool' in route else [flag]
    details = {'request_schema': REQUEST_SCHEMA, 'request_input': f'params.{field}'}
    if flag == '--loop-cut':
        details['commit_request_artifact'] = 'loop-cut-commit.json'
    return [
        launcher(['model', 'inspect'], help_args,
                 [argument('file'), argument('expected_sha256', '--expected-sha256',
                                             required=field in ('loop_cut', 'surface_sweep')),
                  argument('recipe', flag), argument('context', '--context', required=False)],
                 'read_only_report', **details),
        launcher(['request'], help_args, [argument('request')], 'read_only_report',
                 relation='alternative', request_command='model.inspect', **details),
    ]


def panel_launcher(route, edition):
    operation, branch = route['operation'], route.get('branch')
    read_only = operation in PANEL_INSPECTIONS
    fields = {'edition': edition, 'operation': operation}
    details = {'request_fields': fields, 'request_schema': panel_schema(edition, operation, branch),
               'requires_output': not read_only}
    if branch:
        fields['selector'] = {'kind': branch}
        details['branch'] = branch
    if operation in PANEL_FROM_INSPECTION:
        inspect, response_path = PANEL_FROM_INSPECTION[operation]
        details['preflight'] = {'request_fields': {'edition': edition, 'operation': inspect},
                                'request_schema': panel_schema(edition, inspect), 'response_path': response_path}
    command = ['model', 'panel-controls']
    arguments = [argument('params', '--params')]
    if not read_only:
        arguments.append(argument('output', '--output'))
    return launcher(command, command + ['--help'], arguments,
                    'read_only_report' if read_only else 'working_candidate', **details)


def action_launchers(route, edition):
    if route['kind'] == 'prepare':
        return prepare_launchers(route)
    if route['kind'] == 'inspect':
        return inspect_launchers(route)
    if route['kind'] == 'panel':
        return [panel_launcher(route, edition)]
    return [launcher(['request'], ['request', '--help'], [argument('request')],
                     'working_candidate' if route['operation'] == 'execute' else 'read_only_report',
                     request_command='production.run', request_schema=REQUEST_SCHEMA, request_fields_path='params',
                     request_fields={'domain': HARD_SURFACE, 'release': edition,
                                     'request': {'operation': route['operation']}})]


OBSERVATIONS = {
    'sculpt.pinpoint': ('sculpt pinpoint', 'Locate a mark and review a read-only selection', 'view-mark/1'),
    'preview.reshoot': ('preview --reshoot', 'Reframe one or two saved-pose views', 'blender.reshoot/1'),
    'model.reference-fit': ('model reference-fit', 'Freeze training estimates', 'reference.fit/1'),
    'model.reference-check': ('model reference-check', 'Check a separate held-out view', 'reference.check/1'),
    'model.reference-plan': ('model reference-plan', 'Compile an editable model manifest', 'reference.plan/1'),
}


def observation_launchers(route, edition):
    if route['action'] == 'preview.reshoot':
        entry = ROOT / 'tools' / 'viewport_preview' / 'cli.py'
        prefix = [sys.executable, '-B', str(entry)]
        return [dict(runner='public', file_present=entry.is_file(), argv=prefix + ['--help'],
                     command_argv=prefix, arguments=[argument('file'), argument('expected_sha256', '--expected-sha256'),
                                                     argument('reshoot', '--reshoot'), argument('output', '--output')],
                     output='preview_board')]
    cmd = OBSERVATIONS[route['action']][0].split()
    return [launcher(cmd, cmd + ['--help'], [argument('manifest', '--manifest')], 'report_descriptor')]


def observation_page(args):
    if args.edition:
        raise Failure('INVALID_REQUEST', 'Observation uses the source checkout without an edition flag')
    args.edition = 'main'
    product = dict(id='observation', edition=args.edition, platform='Windows x64', build='02f0899d78e3',
                   skill=CLI_SKILL, documentation='examples/view_mark/README.md')
    data = dict(cli_version=VERSION, product=product['id'], edition=args.edition, product_details=product)
    rows = [dict(action_id=key, cli_command=cmd, label=label, contract=contract, status='source',
                 route=dict(action=key)) for key, (cmd, label, contract) in OBSERVATIONS.items()]
    return page(args, product, data, dict(pinpoint='blender-agent-sculpt companion', reference='Python with NumPy'),
                rows, observation_launchers)


def discover(args):
    if not 1 <= args.limit <= 250 or args.offset < 0:
        raise Failure('INVALID_REQUEST', 'offset must be non-negative and limit between 1 and 250')
    if not args.product:
        args.product = 'observation' if args.action in OBSERVATIONS else HARD_SURFACE
    if args.product == 'observation':
        return observation_page(args)
    if args.product == 'animation':
        from animation_production import discover as discover_animation
        return discover_animation(args)
    args.edition = args.edition or CURRENT_EDITION
    if args.edition not in HARD_SURFACE_INVENTORIES:
        raise Failure('INVALID_REQUEST', 'Choose an edition of Hard Surface Workflow')
    pin = hard_surface_inventory(args.edition)
    product = {'id': HARD_SURFACE, 'edition': args.edition, 'build': pin['blender_build'],
               'archive_sha256': pin.get('archive_sha256'), 'releases': list(HARD_SURFACE_INVENTORIES),
               'skill': CLI_SKILL, 'modeling_skill': MODELING_SKILL.format(edition=args.edition),
               'documentation': 'docs/HARD_SURFACE.md'}
    data = {'cli_version': VERSION, 'product': HARD_SURFACE, 'edition': args.edition, 'product_details': product}
    base = {'operation_transport': 'blenderctl request FILE', 'runtime_install': 'python scripts/install_hard_surface.py ZIP'}
    if args.edition in ACTION_EDITIONS:
        rows = read_json(ROOT / 'docs' / f'hard-surface-{args.edition}-actions.json')
        # Archive selection only affects panel controls and production.run.
        product['model_runtime_edition'] = CURRENT_EDITION
        base.update(tool_contract='blenderctl model flow-tools --tool native.loop_cut_slide',
                    loop_cut_preview='blenderctl model inspect FILE --expected-sha256 SHA --loop-cut REQUEST',
                    saved_panel='blenderctl model panel-controls --params REQUEST')
    else:
        rows = [{'action_id': 'hard_surface.sweep/' + op, 'label': op, 'scope': 'production',
                 'cli_command': 'model panel-controls' if op in ('inspect-sweep', 'commit-sweep') else 'production.run',
                 'status': 'released', 'core': 'surface_sweep',
                 'route': {'kind': 'panel' if op in ('inspect-sweep', 'commit-sweep') else 'production', 'operation': op}}
                for op in ('describe', 'preview', 'execute', 'inspect-sweep', 'commit-sweep')]
    return page(args, product, data, base, rows, action_launchers, 'hard_surface.execute/native.loop_cut_slide')


def page(args, product, data, base, rows, launchers, featured=None):
    if args.action:
        rows = [row for row in rows if row['action_id'] == args.action]
        if not rows:
            raise Failure('NOT_FOUND', f'No action {args.action!r} for edition {args.edition}')
    if args.query:
        query = args.query.casefold()
        rows = [row for row in rows if any(query in str(value).casefold() for value in row.values())]
    if args.status:
        rows = [row for row in rows if row['status'] == args.status]
    if args.summary:
        data['summary'] = {'actions': len(rows), 'status_counts': dict(Counter(row['status'] for row in rows)),
                           'evidence_environments': dict(Counter(row['evidence']['environment'] for row in rows
                                                                 if 'evidence' in row)),
                           'launchers_scope': 'public_cli_command_contract'}
    elif args.actions or args.action or args.query:
        selected = rows[args.offset:args.offset + args.limit]
        for row in selected:
            row.update(version=args.edition,
                       launchers=launchers(row['route'], args.edition),
                       entry_points=base if featured is None or row['action_id'] == featured else {})
        after = args.offset + len(selected)
        data['actions'] = {'matched': len(rows), 'offset': args.offset, 'limit': args.limit,
                           'next_offset': after if after < len(rows) else None, 'items': selected}
    else:
        data['products'] = [{**product, 'entry_points': base}]
    return data

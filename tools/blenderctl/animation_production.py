"""Public CLI for protected animation production operations."""

import argparse
import json
from pathlib import Path

import runner
from production_contract import DEFAULT_RELEASE
from protocol import CODES, DEFAULT_BLENDER, DEFAULT_JOBS, DEFAULT_TRANSACTIONS, SCHEMA, Failure, envelope, read_json


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure('INVALID_REQUEST', message)


def add_arguments(actions):
    production = actions.add_parser(
        'production', help='apply protected animation tools to a saved project',
        description='Use --release 0.11.0 for op=workbench (inspect, ease, adjust, selection, trail, route, '
                    'recompute, native, bake, contact, check or restore), easing, fullbody_pose, foot_plant, '
                    'hand_pose and prop_contact. See docs/ANIMATION.md.')
    production.add_argument('--file', required=True, type=Path)
    production.add_argument('--expected-sha256', required=True)
    production.add_argument('--manifest', required=True, type=Path, help='animation operation JSON')
    production.add_argument('--release', default=DEFAULT_RELEASE, help='production release (default %(default)s)')
    production.add_argument('--context', type=Path, help='optional explicit scene and view-layer JSON')
    production.add_argument('--resources', type=Path, help='optional file and SHA-256 descriptor list')


def production_params(args):
    params = {
        'file': str(args.file.resolve()),
        'expected_sha256': args.expected_sha256,
        'domain': 'animation',
        'release': args.release,
        'request': read_json(args.manifest),
    }
    if args.context:
        params['context'] = read_json(args.context)
    if args.resources:
        params['resources'] = read_json(args.resources)
    return params


def discover(args):
    from hard_surface_discovery import argument, launcher, page
    from production_contract import ANIMATION_INVENTORY, ANIMATION_RELEASE
    from protocol import VERSION

    args.edition = args.edition or ANIMATION_RELEASE
    if args.edition != ANIMATION_RELEASE:
        raise Failure('INVALID_REQUEST', 'Choose animation edition ' + ANIMATION_RELEASE)
    product = {'id': 'animation', 'edition': args.edition, 'build': read_json(ANIMATION_INVENTORY)['blender_build'],
               'releases': [ANIMATION_RELEASE], 'documentation': 'docs/ANIMATION.md'}
    data = {'cli_version': VERSION, 'product': 'animation', 'edition': args.edition, 'product_details': product}
    base = {'runtime_install': 'python scripts/install_animation.py ZIP'}
    rows = [{'action_id': 'animation.' + op, 'label': label, 'scope': 'animation', 'status': 'available',
             'cli_command': 'animation live' if op == 'live' else 'animation production', 'route': {'op': op}}
            for op, label in [('workbench', 'Inspect and adjust animation, contact and motion trails'),
                              ('easing', 'Preview, capture, apply and bake easing'),
                              ('live', 'Inspect, snapshot or detach a window')]]

    def launchers(route, edition):
        if route['op'] == 'live':
            return [launcher(['animation', 'live'], ['animation', 'live', '--help'],
                             [{'name': 'operation', 'required': True, 'flag': None,
                               'value_schema': {'enum': ['status', 'capture', 'detach']}},
                              argument('session_dir', '--session-dir'),
                              {'name': 'session_id', 'required': True, 'flag': '--session-id',
                               'value_schema': {'type': 'string'}},
                              {'name': 'expected_context', 'required': False, 'flag': '--expected-context',
                               'value_schema': {'type': 'string'}, 'required_for': ['capture', 'detach']}],
                             'session_receipt')]
        return [launcher(['animation', 'production', '--release', edition], ['animation', 'production', '--help'],
                         [argument(name, '--' + name.replace('_', '-')) for name in ('file', 'expected_sha256', 'manifest')],
                         'report_or_candidate', request_fields=route, request_fields_path='params.request',
                         request_command='production.run')]

    return page(args, product, data, base, rows, launchers)


def main(argv=None):
    parser = Parser(description=__doc__, prog='blenderctl animation')
    parser.add_argument('--blender', type=Path, default=DEFAULT_BLENDER)
    parser.add_argument('--jobs-dir', type=Path, default=DEFAULT_JOBS)
    parser.add_argument('--transactions-dir', type=Path, default=DEFAULT_TRANSACTIONS)
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--compact', action='store_true')
    parser.add_argument('--async', dest='background', action='store_true')
    actions = parser.add_subparsers(dest='operation', required=True)
    add_arguments(actions)

    command = 'production.run'
    args = None
    try:
        args = parser.parse_args(argv)
        params = production_params(args)
        job = runner.prepare({'schema_version': SCHEMA, 'command': command, 'params': params},
                             args.blender, args.jobs_dir, args.timeout, args.transactions_dir)
        if args.background:
            result, code = runner.submit(job), 0
        else:
            result, code = runner.execute(job)
    except (Failure, OSError) as error:
        failure_code = error.code if isinstance(error, Failure) else 'IO_ERROR'
        result = envelope(command, error={'code': failure_code, 'message': str(error)})
        code = CODES[failure_code]
    result.setdefault('schema_version', SCHEMA)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False,
                     separators=(',', ':') if args and args.compact else None))
    return code


if __name__ == '__main__':
    raise SystemExit(main())

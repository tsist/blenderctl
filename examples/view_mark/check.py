# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end test for the supplied synthetic pair of plates only (Windows, PowerShell 7)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def require(condition, label):
    if not condition:
        raise ValueError(label)


def ref(path):
    with path.open('rb') as stream:
        return dict(file=str(path), expected_sha256=hashlib.file_digest(stream, 'sha256').hexdigest())


def verified(desc):
    require(ref(Path(desc['file'])) == desc, 'Stale file')
    return json.loads(Path(desc['file']).read_bytes())


def run(blender, out):
    out.mkdir(parents=True, exist_ok=False)
    jobs = out / 'jobs'
    python = blender.parent / '5.3/python/bin/python.exe'
    env = dict(os.environ, BLENDERCTL_PYTHON=str(python))

    def cli(label, *args, request=None, reject=False):
        print(label, flush=True)
        argv = ['pwsh', '-NoProfile', '-File', str(ROOT / 'blenderctl.ps1'),
                '--blender', str(blender), '--jobs-dir', str(jobs), '--timeout', '240', *args]
        if request is not None:
            path = out / (label + '.json')
            path.write_text(json.dumps(request, indent=2), encoding='utf-8')
            argv.extend(['--manifest', str(path)])
        proc = subprocess.run(argv, env=env, capture_output=True, timeout=300, check=False)
        (out / (label + '.receipt.json')).write_bytes(proc.stdout)
        require(bool(proc.stdout), str(proc.stderr))
        result = json.loads(proc.stdout)
        require(result['ok'] is (not reject) and bool(proc.returncode) == reject, str(result))
        return result['error'] if reject else result['data']

    def mark(label, request, expected):
        data = cli(label, 'sculpt', 'pinpoint', request=request)
        require(data['stage'] == expected and data['edit_authorized'] is False, str(data))
        return data, verified(data['report'])

    built = cli('build', 'model', 'prepare', '--manifest', str(HERE / 'boards.json'))
    source = ref(Path(built['candidate']))
    sha = source['expected_sha256']
    require(built['reopen'] == 'pass' and built['candidate_sha256'] == sha, 'Candidate changed')

    def capture(label, *args, reject=False):
        return cli(label, 'preview', source['file'], '--expected-sha256', sha,
                   '--output', str(out / (label + '.png')), *args, reject=reject)

    board = capture('overview', '--mode', 'solid', '--solid-color', 'random', '--views',
                    'front', 'right', 'front_3q', 'rear_3q', '--cell-size', '512')
    require(len(board['tiles']) == 4 and board['source_unchanged'], 'Expected four views')
    image = ref(out / 'overview.png')
    require(board['output_png']['sha256'] == image['expected_sha256'], 'Board mismatch')
    x, y, w, h = board['tiles'][0]['rect']
    q = dict(source=source, intent='Front plate facing the viewer', scope='point',
             view=dict(image=image, report=ref(out / 'overview.json'), tile=0),
             coordinates='original', object='FrontPlate', references=['RearPanel'],
             point=[x + w // 2 + 12, y + h // 2 - 5], receiver='hard_surface')
    first, record = mark('point', q, 'located')
    require(record['hits']['hits'][0]['source_face'] == 2, 'Wrong front face')
    require(ref(Path(first['echo_image']['file'])) == first['echo_image'], 'Echo changed')
    # Only this known fixture uses an automated replay. Review real echoes before step two.
    reviewed = dict(q, review_sha256=record['status']['review_sha256'])
    _, preview = mark('faces', reviewed, 'selection_preview')
    require(preview['preview']['allowed_faces'] == [2], 'Wrong control faces')
    _, stale = mark('changed', dict(reviewed, intent='Different task'), 'located')
    require('review_changed' in stale['status']['reasons'] and 'preview' not in stale, 'Stale review')
    shot = capture('gap', '--reshoot', str(out / 'point.receipt.json'), '--question', 'gap',
                   '--cell-size', '512', '--feature-mm', '0.4')
    require(len(shot['reshoot']['plans']) == 2 and shot['source_unchanged'], 'Missing context')
    repeat = capture('repeat', '--framing-from', str(out / 'gap.json'))
    require([t['projection_record'] for t in shot['tiles']] ==
            [t['projection_record'] for t in repeat['tiles']], 'Camera lock changed')
    measure = {k: v for k, v in q.items() if k != 'receiver'}
    point, m = mark('measure', dict(measure, purpose='measurement'), 'located')
    camera = dict(type='viewport', mm_per_unit=m['context']['mm_per_unit'], basis='model coordinates',
                  unit='mm', rectified=True, calibration_error_px=0.1)
    view = dict(id='front', roots=['overview'], wh=m['original_wh'], image=image, camera=camera,
                error_px=1, records={'p': point['report']}, tiles=['train'] * 4)
    fit = dict(schema='reference.fit/1', asset='plates', parameters=['px', 'py', 'pz'],
               points={'p': [{'px': 1}, {'py': 1}, {'pz': 1}]}, views=[view], predict=[])
    frozen = verified(cli('fit', 'model', 'reference-fit', request=fit)['report'])
    solution = frozen['result']
    # A saved FRONT matrix can still have a small Y coefficient in its second row.
    # Keep Z unresolved when the available projection cannot separate Z from depth.
    require(frozen['scope'] == 'model only' and 'py' in solution['unresolved']
            and 'px' in solution['estimates'] and solution['rank'] == 2, 'Wrong model constraints')
    for key, index in [('px', 0), ('pz', 2)]:
        if key in solution['unresolved']:
            continue
        lo, hi = solution['estimates'][key]['interval']
        require(lo <= m['hits']['hits'][0]['world_mm'][index] <= hi, 'Projection differs from ray')
    view['records']['p'] = first['report']
    error = cli('reject-review', 'model', 'reference-fit', request=fit, reject=True)
    require('No located S2 measurement' in error['message'], str(error))
    mark('held', dict(measure, purpose='holdout'), 'annotation')
    error = capture('reject-held', '--reshoot', str(out / 'held.receipt.json'), reject=True)
    require('holdout' in error['message'], str(error))
    require(source == ref(Path(source['file'])) and image == ref(out / 'overview.png'), 'Inputs changed')
    print('PASS', out, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blender', type=Path)
    parser.add_argument('output', type=Path, help='New directory')
    args = parser.parse_args()
    run(args.blender.resolve(), args.output.resolve())

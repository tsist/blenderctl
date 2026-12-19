"""Gate external training constraints and the S2 measurement subset before fitting."""
import math
from pathlib import Path
import re
import struct

import numpy as np

from filesystem import FileGuard
from protocol import Failure, read_json
from .estimate import need, scalar, vector

BUILD = '02f0899d78e3'


def fields(obj, required, optional=''):
    must = set(required.split())
    need(type(obj) is dict and must <= obj.keys() <= must.union(optional.split()),
         'Missing or unknown field. Required: '+required+'; optional: '+optional)


def ids(items, max_n=128, min_n=1):
    need(type(items) is list and min_n <= len(items) <= max_n and
         all(type(i) is str and 0 < len(i) <= 128 and i == i.strip() for i in items)
         and len(set(items)) == len(items), 'Expected unique nonempty names')


def resource(ref, kind='json'):
    fields(ref, 'file expected_sha256')
    p = Path(ref['file'])
    need(p.is_absolute() and re.fullmatch(r'[a-f0-9]{64}', ref['expected_sha256']), 'Supply absolute, SHA-256 bound file')
    with FileGuard(p) as guard:
        limit = {'json': 32, 'image': 64, 'source': 4096}[kind]
        need(0 < guard.size <= limit*1024*1024, 'Resource size exceeds budget')
        if kind == 'json':
            return read_json(p, expected_sha256=ref['expected_sha256'])
        if guard.sha256() != ref['expected_sha256']:
            raise Failure('CONFLICT', 'Resource changed: '+str(p))
        if kind == 'image':
            with p.open('rb') as f:
                return image_size(f)


def image_size(f):
    # Read only size metadata. Do not use any image pixels as model inputs.
    h = f.read(24)
    if h.startswith(b'\x89PNG\r\n\x1a\n') and h[12:16] == b'IHDR':
        return list(struct.unpack('>II', h[16:24]))
    if h[:2] == b'\xff\xd8':
        f.seek(2)
        for _ in range(1024):
            if f.read(1) != b'\xff':
                break
            marker = f.read(1)
            while marker == b'\xff':
                marker = f.read(1)
            size = int.from_bytes(f.read(2), 'big')
            if size < 2:
                break
            if marker in (b'\xc0', b'\xc1', b'\xc2'):
                return list(struct.unpack('>HH', f.read(5)[1:]))[::-1]
            f.seek(size-2, 1)
    raise ValueError('Expected a PNG or JPEG raster in original orientation')


def _calibration(c, viewport=False):
    common = 'type basis'
    mode = c['type']
    need(isinstance(c['basis'], str) and c['basis'].strip(), 'Document scale and registration basis')
    if mode == 'image':
        fields(c, common)
        return c
    required = common+' calibration_error_px'
    if viewport:
        fields(c, required+' mm_per_unit unit rectified')
        need(mode == 'viewport' and c['unit'] == 'mm' and c['rectified'] is True,
             'Viewport needs explicit scene scale and coordinate agreement')
        scalar(c['mm_per_unit'], 1e-6)
    else:
        need(mode in ('ortho', 'pinhole'), 'Use an independent camera or image ratios')
        fields(c, required+' yaw_deg center_px', 'unit rectified '+('px_per_mm' if mode == 'ortho' else 'focal_px distance_mm'))
    scalar(c['calibration_error_px'], 0, 1000)
    # Focal length or pose alone cannot supply metric scale.
    if (mode == 'ortho' and 'px_per_mm' not in c or
            mode == 'pinhole' and not {'focal_px','distance_mm'} <= c.keys()):
        return dict(type='image', basis=c['basis'])
    return c


def _measurement(desc, v, seen):
    from view_mark_contract import implementation
    rec = resource(desc)
    req = rec['request']
    need(rec['schema'] == 'blender.view-mark/1' and rec['action'] == 'pinpoint' and
         rec['build'] == BUILD and rec['implementation_sha256'] == implementation('pinpoint'),
         'S2 version changed; regenerate and review same-version receipts')
    m = rec.get('measurement')
    need(rec['purpose'] == req.get('purpose') == 'measurement' and m and
         rec['status']['stage'] == 'located' and rec['alignment']['ok'] and
         rec['origin'] == 'top-left', 'No located S2 measurement')
    fields(m, 'original_mark view camera uncertainty_px')
    fields(m['original_mark'], 'point')
    t, src = m['view'], req['source']
    need(req['view'] == t and m['original_mark'] == rec['original_mark'] and
         m['uncertainty_px'] == rec['alignment']['uncertainty_px'] and m['camera'] == rec['camera'] and
         rec['original_wh'] == v['wh'] and t['image'] == v['image'], 'S2 binding changed')
    if req['coordinates'] == 'original':
        need(req['point'] == m['original_mark']['point'], 'S2 mark mismatch')
    else:
        resource(req['display']['image'], 'image')
    if src['expected_sha256'] not in seen:
        resource(src, 'source')
        seen.add(src['expected_sha256'])
    report = resource(t['report'])
    i = t.get('tile', 0)
    tile = report['tiles'][i]
    cam = m['camera']
    need(report['source_sha256'] == cam['source_sha256'] == src['expected_sha256'] and
         report['output_png']['sha256'] == t['image']['expected_sha256'] and
         report['blender_build'] == BUILD and report['ok'] and report['source_unchanged'] and
         all(cam[k] == val for k, val in tile.items()) and cam['tile_index'] == i and
         not cam['pose'] and not rec['visibility_blockers'], 'Invalid preview provenance')
    need(v['camera']['mm_per_unit'] == rec['context']['mm_per_unit'], 'Scene scale mismatch')
    # Board-level allocation: every tile must be explicitly assigned training.
    need(v['tiles'] == ['train']*len(report['tiles']), 'Reserve the entire mixed board')
    x, y, w, h = cam['rect']
    u, b = m['original_mark']['point']
    need(x <= u < x+w and y <= b < y+h, 'Point outside tile')
    return m


def _viewport(v, seen):
    c = _calibration(v['camera'], True)
    ids(list(v['records']), 64)
    marks, cam, err = {}, None, v['error_px']
    for label, desc in v['records'].items():
        m = _measurement(desc, v, seen)
        need(cam is None or cam == m['camera'], 'Separate camera per tile')
        cam = m['camera']
        marks[label] = m['original_mark']['point']
        err = max(err, scalar(m['uncertainty_px'], 0, 100))
    # S2 center_square_align_corners. Reduce measurement.camera to pixel rows.
    x, y, w, h = cam['rect']
    p = cam['projection_record']
    rw, rh = p['region_wh']
    n = min(rw, rh)
    need(p['crop'] == 'center_square_align_corners' and w == h and n > 1, 'Unsupported S2 crop')
    a = (w-1)/(n-1)
    offset = np.array([x, y])+a*(np.array([rw, rh])*.5-.5-((np.array([rw,rh])-n)//2))
    clip = np.asarray(p['world_to_clip'], dtype=float)[[0,1,3]]
    clip[:, :3] /= c['mm_per_unit']
    clip[:2] = clip[:2]*np.array([[rw],[-rh]])*.5*a + offset[:, None]*clip[2]
    return marks, dict(c, pixel_matrix=clip.tolist()), err


def view_header(v):
    ids([v['id']])
    ids(v['roots'], 32)
    wh = v['wh']
    need(type(wh) is list and len(wh) == 2 and all(type(x) is int and 0 < x <= 16384 for x in wh),
         'Invalid raster dimensions')


def check_marks(wh, marks):
    need(isinstance(marks, dict), 'Named original pixels required')
    ids(list(marks), 256)
    for xy in marks.values():
        a = vector(xy, 2)
        need(np.all(a >= 0) and np.all(a < wh), 'Landmark outside original raster')


def split(doc):
    fields(doc, 'schema asset parameters points views predict', 'derived ratios missing')
    need(doc['schema'] == 'reference.fit/1', 'Expected reference.fit/1')
    ids([doc['asset']])
    ids(doc['parameters'], 32, 0)
    ids(list(doc['points']), 256, 0)
    ids(list(doc.get('derived', {}))+doc['parameters'], 64, 0)
    ids(list(doc.get('ratios', {})), 128, 0)
    for row in doc.get('ratios', {}).values():
        fields(row, 'view numerator denominator')
    missing = doc.get('missing', [])
    need(type(missing) is list and all(isinstance(t, str) for t in missing), 'List missing evidence as text')
    need(1 <= len(doc['views']) <= 32 and len(doc['predict']) <= 16, 'View count exceeds budget')
    ids([v['id'] for v in doc['views']+doc['predict']])
    held, views, forecasts, sources, seen = set(), {}, {}, {}, set()
    for v in doc['predict']:
        fields(v, 'id roots wh camera')
        view_header(v)
        need(not held.intersection(v['roots']), 'Combine same-source validation captures')
        held.update(v['roots'])
        forecasts[v['id']] = dict(camera=_calibration(v['camera']))
    for v in doc['views']:
        s2 = 'records' in v
        fields(v, 'id roots image wh camera error_px '+('records tiles' if s2 else 'marks'))
        view_header(v)
        need(not held.intersection(v['roots']), 'Source group crosses holdout boundary')
        if s2:
            need(not forecasts and all(x == 'train' for x in v['tiles']), 'Reserve the entire mixed board')
        need(resource(v['image'], 'image') == v['wh'], 'Image size changed; recalibrate the actual raster')
        scalar(v['error_px'], .001, 2000)
        sha = v['image']['expected_sha256']
        need(sources.setdefault(sha, set(v['roots'])) == set(v['roots']), 'Same image under different source roots')
        if s2:
            marks, c, err = _viewport(v, seen)
        else:
            marks, c, err = v['marks'], _calibration(v['camera']), v['error_px']
            need(c['type'] == 'image' or len(v['roots']) == 1, 'Use one full calibrated capture per metric view')
        check_marks(v['wh'], marks)
        views[v['id']] = dict(id=v['id'], marks=marks, camera=c, error_px=err)
    need(not seen or (all('records' in v for v in doc['views']) and len(seen) == 1 and not held),
         'Keep model-space checks separate from physical reference and holdout')
    return views, forecasts


def compare(frozen, truth):
    fields(truth, 'schema asset parameters views')
    need(truth['schema'] == 'reference.truth/1' and truth['asset'] == frozen['asset'], 'Wrong truth asset')
    reserve = {v['id']: v for v in frozen['predict']}
    ids([v['id'] for v in truth['views']], 16)
    need(reserve.keys() == {v['id'] for v in truth['views']}, 'Check the exact set of reserved cameras')
    trained = {v['image']['expected_sha256'] for v in frozen['views']}
    scores = {}
    for v in truth['views']:
        fields(v, 'id roots wh image marks')
        view_header(v)
        spec = reserve[v['id']]
        need(v['roots'] == spec['roots'] and v['wh'] == spec['wh'] and
             v['image']['expected_sha256'] not in trained, 'Wrong or reused holdout source')
        need(resource(v['image'], 'image') == v['wh'], 'Holdout raster size mismatch')
        check_marks(v['wh'], v['marks'])
        pred = frozen['result']['predictions'].get(v['id'], {})
        need(pred.keys() <= v['marks'].keys(), 'Missing holdout labels')
        diff = {k: math.dist(xy, v['marks'][k]) for k, xy in pred.items()}
        scores[v['id']] = dict(errors_px=diff, unresolved=sorted(v['marks'].keys()-pred.keys()),
                                rms_px=math.sqrt(sum(d*d for d in diff.values())/len(diff)) if diff else None)
    estimates = frozen['result']['estimates']
    errors = {k: abs(row['value']-scalar(truth['parameters'][k])) for k, row in estimates.items()}
    return dict(absolute_mm=errors, unresolved=frozen['result']['unresolved'], views=scores)

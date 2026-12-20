"""Bounded prototype for exact local quad input; never a transaction or a run hook."""
import hashlib
import json
import math
from pathlib import PurePosixPath
import re
import struct
import sys
from collections import defaultdict

from protocol import Failure

COMMAND = 'model.prepare-quad-linux'
CANDIDATE = 'model-candidate.blend'
PENDING = '.model-candidate.native-pending.blend'
MAX_BYTES = 8 * 1024 * 1024
MAX_VERTS = 256
MAX_FACES = 256
SHA = re.compile(r'[0-9a-f]{64}', re.ASCII)
NAME = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,46}', re.ASCII)


def require(ok, message, code='INVALID_REQUEST'):
    if not ok:
        raise Failure(code, message)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def exact(value, keys, label):
    require(type(value) is dict and set(value) == set(keys), f'{label}: missing or unknown fields')


def sha_value(value, label):
    require(isinstance(value, str) and SHA.fullmatch(value) is not None, f'{label}: expected lowercase SHA-256')
    return value


def name_value(value, label):
    require(isinstance(value, str) and NAME.fullmatch(value) is not None, f'{label}: invalid bounded local ID')
    return value


def read_path(value):
    # Validation must NOT erase symlinks or ".." before the Linux supervisor sees the same path.
    require(type(value) is str and 7 < len(value) <= 1024 and value.startswith('/') and
            not value.startswith('//') and not any(ord(c) < 32 or ord(c) == 127 for c in value) and
            '/' + '/'.join(value.split('/')[1:]) == str(PurePosixPath(value)) and
            '..' not in value.split('/') and value.endswith('.blend'),
            'Input must be an exact absolute .blend pathname, without empty, dot or parent components')
    return value


def f32(n, label, lo, hi):
    require(type(n) in (float, int) and lo <= n <= hi and math.isfinite(n), f'{label}: finite physical bound')
    return struct.unpack('=f', struct.pack('=f', float(n)))[0]


def vec(p, count, label, lo, hi):
    require(type(p) is list and len(p) == count, f'{label}: vector requires {count} coordinates')
    return [f32(x, label, lo, hi) for x in p]


def area(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def det(a, b, c):
    return (a[0] * (b[1]*c[2]-b[2]*c[1]) - a[1]*(b[0]*c[2]-b[2]*c[0])
            + a[2]*(b[0]*c[1]-b[1]*c[0]))


def overlap(a, b):
    # Same-edge touching is legal. Positive intersection area is not.
    p = [tuple(x) for x in a]
    for c, d in zip(b, b[1:] + b[:1]):
        if not p:
            return 0.
        q = []
        for s, t in zip(p, p[1:] + p[:1]):
            ss, tt = area(c,d,s), area(c,d,t)
            if ss >= -1.e-15:
                q.append(s)
            if ss * tt < -1.e-30:
                x = ss / (ss - tt)
                q.append((s[0] + x*(t[0]-s[0]),s[1] + x*(t[1]-s[1])))
        p = q
    if len(p) < 3:
        return 0.
    return .5 * abs(sum(s[0]*t[1]-s[1]*t[0] for s,t in zip(p,p[1:]+p[:1])))


def clamp_semantic(params):
    require(sys.platform == 'linux', 'This distinct candidate-only profile is Linux only', 'UNSUPPORTED')
    exact(params, ('file', 'expected_sha256', 'reference_high', 'part'), 'parameters')
    file = read_path(params['file'])
    digest = sha_value(params['expected_sha256'], 'frozen source bytes')
    h = params['reference_high']
    exact(h, ('name', 'evaluated_signature'), 'original high')
    h = {'name': name_value(h['name'], 'original high name'),
         'evaluated_signature': sha_value(h['evaluated_signature'], 'exact original evaluated high topology/geometry')}
    r = params['part']
    exact(r, ('id', 'anchor_m', 'vertices_m', 'quads', 'uv_per_quad', 'seam_edges'), 'part')
    P0 = r['vertices_m']; F0 = r['quads']; UV0 = r['uv_per_quad']; E0 = r['seam_edges']
    require(type(P0) is list and 8 <= len(P0) <= MAX_VERTS, 'Vertex count outside narrow candidate profile')
    require(type(F0) is list and 6 <= len(F0) <= MAX_FACES, 'Only a bounded complete quad shell is admitted')
    require(type(UV0) is list and len(UV0) == len(F0), 'Need exactly one four-corner UV record for every quad')
    require(type(E0) is list and len(E0) <= 2 * MAX_FACES, 'Invalid declared seam list')
    P = [vec(v, 3, 'local metric position', -1000, 1000) for v in P0]
    require(len(set(map(tuple, P))) == len(P), 'Coincident vertices after float32 serialization')
    Q = []
    UV = []
    links = defaultdict(list)
    for i, (face, uv) in enumerate(zip(F0, UV0)):
        require(type(face) is list and len(face) == 4 and
                all(type(k) is int and 0 <= k < len(P) for k in face) and len(set(face)) == 4,
                f'Face {i} is not four distinct valid vertices')
        require(type(uv) is list and len(uv) == 4, 'UV requires four ordered corners')
        u = [vec(v, 2, 'UV', 0, 1) for v in uv]
        for a, b, c in ((0, 1, 2), (0, 2, 3), (1, 2, 3), (1, 3, 0)):
            require(area(u[a], u[b], u[c]) > 1.e-12, 'Degenerate/flipped/folded UV after float32')
            ax, ay, az = [P[face[b]][j] - P[face[a]][j] for j in range(3)]
            bx, by, bz = [P[face[c]][j] - P[face[a]][j] for j in range(3)]
            require(math.hypot(ay*bz-az*by, az*bx-ax*bz, ax*by-ay*bx) > 1.e-12,
                    'Degenerate quad triangle in the explicitly authored shell')
        Q.append(list(face)); UV.append(u)
        for j, (a,b) in enumerate(zip(face,face[1:]+face[:1])):
            links[tuple(sorted((a, b)))].append((i, a, b, u[j], u[(j+1)%4]))
    for i,a in enumerate(UV):
        for b in UV[i+1:]:
            if any(max(x[k] for x in a) <= min(x[k] for x in b) or
                   max(x[k] for x in b) <= min(x[k] for x in a) for k in (0,1)):
                continue
            require(overlap(a,b) <= 1.e-12, 'Positive UV island overlap')
    require(len({tuple(sorted(k)) for k in Q}) == len(Q), 'Duplicate quad')
    require({i for q in Q for i in q} == set(range(len(P))), 'Orphan vertices are not permitted')
    graph = {i: set() for i in range(len(Q))}
    none = []
    for k, seen in links.items():
        require(len(seen) == 2 and seen[0][1:3] == seen[1][1:3][::-1], 'Open or inconsistent shell edge')
        a, b = seen
        graph[a[0]].add(b[0]); graph[b[0]].add(a[0])
        if (a[3], a[4]) != (b[4], b[3]):
            none.append(k)
    seen = {0}; front = [0]
    while front:
        items = graph[front.pop()] - seen
        seen.update(items); front.extend(items)
    require(len(seen) == len(Q) and len(P)-len(links)+len(Q) == 2, 'Expected one closed genus-zero shell')
    # Edge manifold + Euler is not enough at a pinch. Each vertex must have a single link cycle.
    for i in range(len(P)):
        incident = {j for j, q in enumerate(Q) if i in q}
        fan = {j: set() for j in incident}
        for edge, data in links.items():
            if i in edge:
                a,b = (d[0] for d in data)
                fan[a].add(b); fan[b].add(a)
        require(fan and all(len(v) == 2 for v in fan.values()), 'Non-manifold one-ring')
        front = [next(iter(fan))]; seen = set(front)
        while front:
            items = fan[front.pop()] - seen
            seen.update(items); front.extend(items)
        require(seen == incident, 'Pinched vertex fan is outside this profile')
    p0 = P[0]
    points = [[p[i]-p0[i] for i in range(3)] for p in P]
    volume = sum(det(points[a], points[b], points[c]) for q in Q
                 for a,b,c in ((q[0],q[1],q[2]),(q[0],q[2],q[3]))) / 6
    require(volume > 1.e-14, 'Reversed or empty shell')
    E = []
    for e in E0:
        require(type(e) is list and len(e) == 2 and all(type(i) is int for i in e)
                and 0 <= e[0] < e[1] < len(P), 'Seams must be exact ordered mesh edges')
        E.append(tuple(e))
    require(len(set(E)) == len(E) and set(E) == set(none), 'Declared seams do not match exact UV discontinuities')
    stem = name_value(r['id'], 'new part ID')
    return {'file': file, 'expected_sha256': digest, 'reference_high': h,
            'part': {'id': stem, 'anchor_m': vec(r['anchor_m'], 3, 'mount point', -1000, 1000),
                     'vertices_m': P, 'quads': Q, 'uv_per_quad': UV,
                     'seam_edges': [list(q) for q in sorted(E)]}}

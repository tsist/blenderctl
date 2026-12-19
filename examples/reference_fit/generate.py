"""Synthetic plate with a central bore. Generate files only, never run the solver."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import zlib

WH = [480, 320]
CENTER = [240, 160]
SCALE = 3
ASSET = 'plate-v1'


def write(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def ref(path):
    return dict(file=str(path), expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def drawing(path, marks, rim):
    """Tiny RGB wire drawing. All edges are shown, including rear edges."""
    w, h = WH
    rows = [bytearray(b'\x00' + bytes([246, 248, 250]) * w) for _ in range(h)]

    def dot(x, y, ink, radius):
        x, y = round(x), round(y)
        for j in range(-radius, radius + 1):
            for i in range(-radius, radius + 1):
                if i*i + j*j <= radius*radius:
                    start = 1 + 3*(x+i)
                    rows[y+j][start:start+3] = bytes(ink)

    def line(a, b, ink):
        n = max(1, math.ceil(math.dist(a, b)))
        for i in range(n+1):
            dot(a[0] + i*(b[0]-a[0])/n, a[1] + i*(b[1]-a[1])/n, ink, 1)

    for order, color in [('EFGHE', (142, 157, 169)), ('ABCDA', (25, 57, 80))]:
        for a, b in zip(order, order[1:]):
            line(marks[a], marks[b], color)
    for a, b in zip('ABCD', 'EFGH'):
        line(marks[a], marks[b], (142, 157, 169))
    for a, b in zip(rim, rim[1:]):
        line(a, b, (0, 127, 132))
    for xy in marks.values():
        dot(*xy, (189, 73, 26), 4)

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag+data))

    with path.open('xb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(b''.join(rows))))
        f.write(chunk(b'IEND', b''))


def capture(out, label, yaw):
    angle = math.radians(yaw)

    def project(x, y, z):
        return [CENTER[0] + SCALE*(x*math.cos(angle) + y*math.sin(angle)), CENTER[1] - SCALE*z]

    # Direct specimen coordinates, separate from the named constraints below.
    marks = dict(zip('ABCDEFGH', [project(x, y, z) for y in (0, 20)
                                 for x, z in ((-50, 30), (50, 30), (50, -30), (-50, -30))]))
    marks.update(L=project(-12, 0, 0), R=project(12, 0, 0))
    rim = [project(12*math.cos(t), 0, 12*math.sin(t)) for t in (math.tau*i/96 for i in range(97))]
    path = out / (label+'.png')
    drawing(path, marks, rim)
    header = dict(id=label, roots=['camera-'+label], wh=WH)
    camera = dict(type='ortho', basis='synthetic registered square pixels', unit='mm',
                  rectified=True, calibration_error_px=0, center_px=CENTER, yaw_deg=yaw, px_per_mm=SCALE)
    return header, camera, dict(image=ref(path), marks=marks)


def generate(out):
    out.mkdir(parents=True, exist_ok=False)
    points = {}
    for group, y in [('ABCD', 0), ('EFGH', {'depth': 1})]:
        for key, (x, z) in zip(group, [(-.5, .5), (.5, .5), (.5, -.5), (-.5, -.5)]):
            points[key] = [{'width': x}, y, {'height': z}]
    points.update(L=[{'diameter': -.5}, 0, 0], R=[{'diameter': .5}, 0, 0])
    dimensions = dict(width=100, height=60, depth=20, diameter=24)
    training = []
    for label, yaw in [('front', 0), ('oblique', 45)]:
        header, camera, measured = capture(out, label, yaw)
        training.append(dict(header, camera=camera, error_px=1, **measured))
    header, camera, withheld = capture(out, 'reserved', -60)
    write(out/'fit.json', dict(schema='reference.fit/1', asset=ASSET,
          parameters=list(dimensions), points=points, views=training, predict=[dict(header, camera=camera)],
          ratios=dict(aspect=dict(view='front', numerator=['A', 'B', 'u'], denominator=['B', 'C', 'v']))))
    write(out/'truth.json', dict(schema='reference.truth/1', asset=ASSET,
          parameters=dimensions, views=[dict(header, **withheld)]))
    center = [0, {'depth': .5}, 0]
    recipe = dict(collection='Plate', positive=[{'width': 1, 'diameter': -1}, {'height': 1, 'diameter': -1}],
                  parts=[dict(name='Bore tool', kind='CYLINDER', axis='Y', cutter=True,
                              size=['diameter', 'diameter', {'depth': 1, '$': 2}], center=center),
                         dict(name='Body', kind='CUBE', cut='Bore tool',
                              size=['width', 'depth', 'height'], center=center)])
    write(out/'recipe.json', dict(schema='reference.plan/1', asset=ASSET, recipe=recipe,
          controls={k: {'estimate': k} for k in dimensions}))


def bind(out, frozen):
    # Only bind the frozen file and the separate truth to the check request.
    # The plan never references the truth file or the reserved image.
    write(out/'check.json', dict(schema='reference.check/1', frozen=ref(frozen), truth=ref(out/'truth.json')))
    template = json.loads((out/'recipe.json').read_text(encoding='utf-8'))
    write(out/'plan.json', dict(template, frozen=ref(frozen)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--frozen', type=Path, help='report.json returned by model reference-fit')
    args = parser.parse_args()
    if args.frozen:
        bind(args.directory.resolve(), args.frozen.resolve(strict=True))
    else:
        generate(args.directory.resolve())

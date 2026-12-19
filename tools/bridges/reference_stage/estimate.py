"""Numerical core. Accept only reduced measurements, independent camera data and constraints.

A landmark's three coordinates are linear functions of an explicitly named
parameter vector. Camera rows give homogeneous pixels. No file, image, shape
or scene access here. Keep the observable row space, never fill null directions.
"""
import math

import numpy as np


def need(condition, message):
    if not condition:
        raise ValueError(message)


def scalar(x, lo=-1e6, hi=1e6):
    need(type(x) in (int, float) and lo <= x <= hi, 'Expected finite number in range')
    return float(x)


def vector(a, n):
    need(isinstance(a, list) and len(a) == n, 'Wrong vector length')
    return np.array([scalar(x) for x in a])


def camera(c):
    """World mm, yaw about Z. The supplied principal point projects the origin."""
    mode = c['type']
    if mode == 'image' or c.get('unit') != 'mm' or c.get('rectified') is not True:
        return None
    if mode == 'viewport':
        return np.array([vector(row, 4) for row in c['pixel_matrix']])
    t = math.radians(scalar(c['yaw_deg'], -360, 360))
    x, y = math.cos(t), math.sin(t)
    u, v = vector(c['center_px'], 2)
    if mode == 'ortho':
        s = scalar(c['px_per_mm'], 1e-6)
        return np.array([[s*x, s*y, 0, u], [0, 0, -s, v], [0, 0, 0, 1.]])
    need(mode == 'pinhole', 'Unsupported projection')
    f = scalar(c['focal_px'], .01)
    d = scalar(c['distance_mm'], .01)
    return np.array([[f*x-u*y, f*y+u*x, 0, u*d], [-v*y, v*x, -f, v*d], [-y, x, 0, d]])


def _span(view, segment):
    a, b, axis = segment
    delta = np.abs(np.subtract(view['marks'][a], view['marks'][b]))
    need(axis in ('u', 'v', 'length'), 'Use u, v or length for a projected span')
    err = 2 * view['error_px']
    if axis == 'length':
        return float(np.linalg.norm(delta)), err * math.sqrt(2)
    return float(delta[0 if axis == 'u' else 1]), err


def proportions(views, requests):
    result = {}
    for name, r in requests.items():
        v = views[r['view']]
        a, da = _span(v, r['numerator'])
        b, db = _span(v, r['denominator'])
        row = dict(view=v['id'], unit='image_ratio', spans_px=[a, b],
                   numerator=r['numerator'], denominator=r['denominator'])
        if b <= db:
            row['missing'] = 'longer reference span'
        else:
            row.update(value=a/b, interval=[max(0., a-da)/(b+db), (a+da)/(b-db)])
        result[name] = row
    return result


def _inverse(j):
    u, s, vt = np.linalg.svd(j, full_matrices=False)
    k = int(np.count_nonzero(s > max(s[0]*1e-9, 1e-12)))
    need(k, 'No observable directions')
    v = vt[:k]
    return (v.T/s[:k]) @ u[:, :k].T, np.eye(j.shape[1])-v.T @ v, k, float(s[0]/s[k-1])


def _evaluate(p, h):
    projected = h[:, :, :-1] @ p + h[:, :, -1]
    z = projected[:, 2:3]
    need(np.all(z > 1e-7), 'Point behind camera or degenerate depth')
    pos = projected[:, :2]/z
    jac = (h[:, :2, :-1] - pos[:, :, None]*h[:, 2:3, :-1])/z[:, :, None]
    return pos, jac.reshape(2*len(h), -1)


def _fit(h, uv, budget):
    # Algebraic initializer, then minimize weighted residuals in actual pixels.
    a = (h[:, :2, :] - uv[:, :, None]*h[:, 2:3, :]).reshape(len(h)*2, -1)
    inv, _, _, _ = _inverse(a[:, :-1])
    p = -inv @ a[:, -1]
    for _ in range(24):
        screen, j = _evaluate(p, h)
        residual = (uv-screen).ravel()
        inv, null, rank, condition = _inverse(j/budget[:, None])
        step = inv @ (residual/budget)
        if np.linalg.norm(step) <= 1e-8*(1+np.linalg.norm(p)):
            return p, residual.reshape(-1, 2), inv, null, rank, condition
        p += step
    raise ValueError('Projection did not converge. Check calibration and labels')


def estimate(parameters, points, derived, views, predict, ratios):
    n = len(parameters)
    eye = np.eye(n)
    basis = dict(zip(parameters, eye))
    def form(expr):
        if expr == 0:
            return np.zeros(n)
        need(isinstance(expr, dict) and set(expr) <= basis.keys(), 'Use named linear coordinates')
        return np.array([scalar(expr.get(k, 0), -100, 100) for k in parameters])

    forms = dict(basis)
    for key, expr in derived.items():
        forms[key] = form(expr)
        need(np.linalg.norm(forms[key]) > 1e-8, 'Empty derived expression')
    landmarks = {}
    for key, xyz in points.items():
        need(type(xyz) is list and len(xyz) == 3, 'Expected three expressions per landmark')
        q = np.zeros((4, n+1))
        q[:3, :n] = [form(expr) for expr in xyz]
        q[3, -1] = 1.
        landmarks[key] = q

    out = dict(estimates={}, unresolved={}, predictions={}, ratios=proportions(views, ratios),
               projection_only=[], warnings=[], residuals_px={})
    rows, pixels, errors, origins = [], [], [], []
    for vid, v in views.items():
        mat = camera(v['camera'])
        if mat is None:
            out['projection_only'].append(vid)
            continue
        for label, xy in v['marks'].items():
            need(label in landmarks, 'No constraint for '+label)
            rows.append(mat @ landmarks[label])
            pixels.append(xy)
            errors.append(v['error_px'] + v['camera']['calibration_error_px'])
            origins.append((vid, label))
    if not rows:
        out['unresolved'] = dict.fromkeys(forms, 'need rectified cameras and independent metric scale')
        out['warnings'].append('image spans only; hidden dimensions and foreshortening unknown')
        return out
    budget = np.repeat(errors, 2)
    p, residual, operator, null, rank, condition = _fit(np.array(rows), np.array(pixels), budget)
    norm = np.linalg.norm(residual, axis=1)
    out.update(rank=rank, unknowns=n, condition=condition, train_rms_px=float(np.sqrt(np.mean(norm**2))),
               max_error_px=float(max(norm)), uncertainty='local L1 propagation of coordinate and calibration budgets, fixed correspondence')
    for (vid, label), delta in zip(origins, residual):
        out['residuals_px'].setdefault(vid, {})[label] = delta.tolist()
    conflict = bool(np.max(np.abs(residual.ravel())/budget) > 3)
    if conflict:
        out['warnings'].append('inconsistent pixels or calibration; estimates diagnostic only')
    weak = condition > 25
    if weak:
        out['warnings'].append('weak geometry; add wider baseline')
    if rank < n:
        out['warnings'].append('rank deficient; add independent labelled edges or camera directions')
    def observable(row):
        return np.linalg.norm(row @ null) <= 1e-7*max(np.linalg.norm(row), 1e-10)

    for key, row in forms.items():
        if not observable(row):
            out['unresolved'][key] = 'unobservable independently; constrain a new direction or missing edge'
            continue
        value = float(row @ p)
        gain = row @ operator
        radius = float(np.sum(abs(gain)))
        sources = [list(k) for k, g in zip(origins, gain.reshape(-1, 2)) if np.linalg.norm(g) > 1e-10]
        out['estimates'][key] = dict(value=value, interval=[value-radius, value+radius], unit='mm',
                                     usable=not (conflict or weak), sources=sources)
    for vid, v in predict.items():
        mat = camera(v['camera'])
        if mat is None:
            out['warnings'].append('no calibrated projection for '+vid)
            continue
        forecast = {}
        for name, landmark in landmarks.items():
            q = mat @ landmark
            if all(observable(row) for row in q[:, :-1]):
                forecast[name] = _evaluate(p, q[None])[0][0].tolist()
        out['predictions'][vid] = forecast
    return out

"""Synchronous model reference commands. Estimation, checking and planning are separate calls."""
from pathlib import Path
import sys
import uuid

from protocol import ROOT, Failure, atomic_json, digest, envelope, read_json

sys.path.insert(0, str(ROOT / 'tools'))
from bridges.reference_stage import evidence, estimate
from bridges.reference_stage.evidence import fields, ids, need, resource


def ref(p):
    return dict(file=str(p), expected_sha256=digest(p))


def implementation():
    return {p.name: digest(p) for p in (Path(__file__), Path(evidence.__file__), Path(estimate.__file__))}


def freeze(doc):
    views, predict = evidence.split(doc)
    # Only named numbers, vetted camera metadata and training marks cross this boundary.
    result = estimate.estimate(doc['parameters'], doc['points'], doc.get('derived', {}),
                               views, predict, doc.get('ratios', {}))
    return dict(schema='reference.frozen/1', asset=doc['asset'], implementation=implementation(),
                scope='model only' if any('records' in v for v in doc['views']) else 'external',
                views=doc['views'], predict=doc['predict'], parameters=doc['parameters'],
                points=doc['points'], derived=doc.get('derived', {}), missing=doc.get('missing', []),
                measurements=views, result=result)


def frozen_file(desc):
    report = resource(desc)
    need(report['schema'] == 'reference.frozen/1' and report['implementation'] == implementation(),
         'Use a frozen forecast produced with this implementation')
    return report


def base_source(base, expected):
    fields(base, 'candidate receipt')
    source = base['candidate']
    resource(source, 'source')
    p = Path(source['file'])
    receipt = resource(base['receipt'])
    need(Path(base['receipt']['file']) == p.with_name('result.json') and p.name == 'model-candidate.blend'
         and receipt['ok'] and receipt['command'] == 'model.prepare' and receipt['job_id'] == p.parent.name
         and Path(receipt['data']['candidate']) == p and receipt['data']['candidate_sha256'] == source['expected_sha256']
         and receipt['data']['reopen'] == 'pass', 'Supply the original, unchanged, reopened model candidate')
    request = read_json(p.with_name('request.json'))
    need(request['command'] == 'model.prepare' and request['params'] == {'manifest': expected},
         'Original build differs. Reinspect edits instead of replaying controls')
    return source


def plan(doc):
    from bridges.reference_stage import blocks
    from model_contract import normalize
    fields(doc, 'schema asset frozen recipe controls', 'base change')
    forecast = frozen_file(doc['frozen'])
    need(doc['schema'] == 'reference.plan/1' and forecast['asset'] == doc['asset'], 'Wrong plan or asset')
    controls = doc['controls']
    ids(list(controls), 64)
    values = {}
    for name, rule in controls.items():
        if 'estimate' in rule:
            fields(rule, 'estimate')
            row = forecast['result']['estimates'].get(rule['estimate'])
            need(row and row['unit'] == 'mm' and row['usable'], 'Missing or inconsistent estimate for '+name)
            values[name] = row['value']
        else:
            fields(rule, 'mm basis source', 'ratio')
            need(rule['basis'] in ('known', 'design', 'estimate') and isinstance(rule['source'], str)
                 and rule['source'].strip(), 'Identify dimension source and status')
            if 'ratio' in rule:
                need(rule['basis'] != 'known' and 'value' in forecast['result']['ratios'][rule['ratio']],
                     'Image proportions may only inform design or estimates')
            values[name] = estimate.scalar(rule['mm'])
    recipe = doc['recipe']
    manifest = normalize(blocks.compile_plan(recipe, values))
    source = None
    before = values.copy()
    if 'change' in doc or 'base' in doc:
        ids(list(doc['change']), 64)
        source = base_source(doc['base'], manifest)
        for k, value in doc['change'].items():
            need(k in values, 'Unknown control '+k)
            values[k] = estimate.scalar(value)
        revised = normalize(blocks.compile_plan(recipe, values))
        manifest = normalize(blocks.changes(manifest, revised))
    return dict(schema='reference.blocks/1', request=doc, before_mm=before, after_mm=values,
                source=source, compiler_sha256=digest(blocks.__file__), manifest=manifest)


def run_reference(action, path, jobs):
    import numpy as np
    try:
        need(0 < path.stat().st_size <= 8*1024*1024, 'Expected request up to 8 MiB')
        request = ref(path.resolve())
        doc = resource(request)
        if action == 'reference-fit':
            report = freeze(doc)
        elif action == 'reference-check':
            fields(doc, 'schema frozen truth')
            need(doc['schema'] == 'reference.check/1', 'Expected reference.check/1')
            forecast = frozen_file(doc['frozen'])
            need(forecast['scope'] == 'external' and forecast['predict'], 'No independent holdout')
            report = dict(schema='reference.comparison/1', frozen=doc['frozen'], truth=doc['truth'],
                          scores=evidence.compare(forecast, resource(doc['truth'])))
        elif action == 'reference-plan':
            report = plan(doc)
        else:
            raise ValueError('Unknown reference action')
        job_id = uuid.uuid4().hex
        job = Path(jobs).resolve() / job_id
        job.mkdir(parents=True, exist_ok=False)
        report['request_sha256'] = request['expected_sha256']
        atomic_json(job/'request.json', doc)
        atomic_json(job/'report.json', report)
        data = dict(report=ref(job/'report.json'))
        if 'manifest' in report:
            atomic_json(job/'model.json', report['manifest'])
            data.update(manifest=ref(job/'model.json'), source=report['source'])
        if 'result' in report:
            result = report['result']
            data.update(warnings=result['warnings'], unresolved=result['unresolved'],
                        estimates=list(result['estimates']), ratios=list(result['ratios']))
        result = envelope('model.'+action, job_id, data)
        atomic_json(job/'result.json', result)
        return result
    except (KeyError, IndexError, TypeError, ArithmeticError, AttributeError, np.linalg.LinAlgError, RecursionError) as exc:
        raise Failure('INVALID_REQUEST', 'Invalid reference input: '+str(exc)) from exc

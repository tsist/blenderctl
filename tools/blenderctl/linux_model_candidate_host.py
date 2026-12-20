"""Two separately launched native processes with immutable host-side evidence."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat

from protocol import read_json
from linux_file_guard import LinuxFileGuard
from linux_model_candidate_contract import CANDIDATE,PENDING,fingerprint,require
from linux_model_candidate_scope import PrivateDirectory,admit_candidate
from linux_model_candidate_isolation import guarded_phase,scope_binding,PHASES


def create_binding(scope, name, payload):
    scope.check()
    fd=os.open(name,os.O_WRONLY|os.O_EXCL|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC,0o400,dir_fd=scope.fd)
    exact=json.dumps(payload,sort_keys=True,allow_nan=False).encode('ascii')
    with os.fdopen(fd,'wb') as out:
        out.write(exact)
        out.flush()
        os.fsync(out.fileno())
    scope.check()
    return hashlib.sha256(exact).hexdigest()


def read_phase(area, fileguard, stack, checkpoint):
    path=area/'phase-receipt.json'
    s=os.lstat(path)
    require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and
            1<=s.st_size<=32768,'Invalid native phase receipt file','CONFLICT')
    f=stack.enter_context(fileguard(path))
    d=f.sha256(checkpoint)
    result=read_json(path)
    require(type(result) is dict and set(result)=={'data'} and type(result['data']) is dict and
            f.sha256(checkpoint)==d,'Native phase receipt changed or is malformed','CONFLICT')
    return result['data'],path,d


def phase_metadata(report, phase, receipt):
    q=report.copy()
    require(q.pop('phase',None)==phase and
            type(q.pop('native_pid_in_namespace',None)) is int and
            type(q.get('cpu')) is int and q.pop('cpu')==receipt['cpu'] and
            receipt['phase']==phase and receipt['all_observed_processes_exited'] is True and
            type(receipt['supervisor_launch_pid']) is int and receipt['supervisor_launch_pid']>0,
            'Native phase did not run in its own confirmed single-CPU scope','VALIDATION_FAILED')
    return q


def run_isolated_pair(job,scope,request,launch,fileguard,stack,checkpoint):
    # No supported, dedicated hard domain means no Blender invocation (even with
    # this software watchdog present). Native unit tests substitute fake phases.
    blender=Path(launch['blender'])
    binding=launch['linux_quad_scope']['platform']
    require(binding is not None and scope_binding(job.parent,blender)==binding,
            'Linux candidate release, runtime or dedicated resource identity changed','CONFLICT')
    domain=binding['domain']
    exe=stack.enter_context(fileguard(blender))
    before=exe.sha256(checkpoint)
    reqpath=job/'request.json'
    reqguard=stack.enter_context(fileguard(reqpath))
    reqhash=reqguard.sha256(checkpoint)
    for phase in PHASES:
        os.mkdir(phase,mode=0o700,dir_fd=scope.fd)
    construct=stack.enter_context(PrivateDirectory(job/'construct'))
    verify=stack.enter_context(PrivateDirectory(job/'cold_verify'))
    construct.absent(CANDIDATE);construct.absent(PENDING)
    verify.absent(CANDIDATE);verify.absent(PENDING)
    first=guarded_phase(job,'construct',blender,checkpoint)
    raw,first_file,first_hash=read_phase(construct.path,fileguard,stack,checkpoint)
    author=phase_metadata(raw,'construct',first)
    origin=admit_candidate(construct,author,request,fileguard,stack,checkpoint)
    candidate=construct.path/CANDIDATE
    counterscope=stack.enter_context(fileguard(candidate))
    starting=counterscope.identity()
    expected={'candidate_sha256':author['candidate_sha256'],'request_sha256':reqhash,
              'source_sha256':request['params']['expected_sha256'],'nonce':secrets.token_hex(32)}
    bound_hash=create_binding(scope,'cold-binding.json',expected)
    # A fresh inotify subscription cannot mistake this host O_EXCL creation
    # for a later replacement. The generated exact bytes are checked immediately.
    bindguard=stack.enter_context(LinuxFileGuard(job/'cold-binding.json'))
    require(bindguard.sha256(checkpoint)==bound_hash,'Fresh cold binding bytes changed','CONFLICT')
    # Preflight exclusive native-process domain again AFTER the first process exited.
    require(scope_binding(job.parent,blender)==binding,
            'Linux candidate release, runtime or dedicated resource identity changed between phases','CONFLICT')
    second=guarded_phase(job,'cold_verify',blender,checkpoint)
    require(first['supervisor_launch_pid']!=second['supervisor_launch_pid'],
            'The second operation was not proven to be a separately launched process','CONFLICT')
    raw,cold_file,cold_hash=read_phase(verify.path,fileguard,stack,checkpoint)
    cold=phase_metadata(raw,'cold_verify',second)
    require(cold=={'candidate_sha256':expected['candidate_sha256'],
                   'candidate_bytes':author['candidate_bytes'],
                   'source_sha256':expected['source_sha256'],
                   'source_high_signature':request['params']['reference_high']['evaluated_signature'],
                   'input_part_signature':fingerprint(request['params']['part']),
                   'cold_reopen':'verified_in_fresh_process',
                   'binding_nonce':expected['nonce'],'request_sha256':reqhash},
            'Fresh process receipt differs from the same original, exact authored candidate and binding',
            'CONFLICT')
    require(counterscope.identity()==starting and counterscope.sha256(checkpoint)==expected['candidate_sha256'] and
            reqguard.sha256(checkpoint)==reqhash and bindguard.sha256(checkpoint)==bound_hash and
            exe.sha256(checkpoint)==before,
            'Exact source identities changed during cold candidate validation','CONFLICT')
    require(scope_binding(job.parent,blender)==binding,
            'Linux candidate release, runtime or dedicated resource identity changed before acceptance','CONFLICT')
    construct.check();verify.check();scope.check()
    construct.absent(PENDING);verify.absent(CANDIDATE);verify.absent(PENDING)
    scope.absent(CANDIDATE);scope.absent(PENDING)
    return {**origin, 'process_separated_native_validation':'verified_with_separate_fresh_process',
            'independent_validation':'NONAUTHOR_QA_AND_PLACEMENT_NOT_RUN_NOT_PRODUCTION_READY',
            'isolated_linux_resource_domain':domain,'isolated_linux_disk_quota':binding['disk'],
            'construct_phase':first,'cold_verify_phase':second,
            'construct_receipt_sha256':first_hash,'cold_verify_receipt_sha256':cold_hash}, cold_file

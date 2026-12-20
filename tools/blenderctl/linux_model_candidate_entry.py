"""Fixed native entry; one isolated construct or a separate read-only native open."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from protocol import atomic_json, digest, read_json
from linux_model_candidate_contract import CANDIDATE, COMMAND, require
from linux_model_candidate_scope import PrivateDirectory
from linux_model_candidate_worker import cold_verify, run
from linux_model_candidate_isolation import PHASES

def readonly(path):
    return bool(os.statvfs(path).f_flag & os.ST_RDONLY)

def main():
    job_s,phase = sys.argv[sys.argv.index('--')+1:]
    require(phase in PHASES,'Unknown native candidate phase','INVALID_REQUEST')
    job=Path(job_s); area=job/phase
    require(len(os.sched_getaffinity(0))==1,'Native candidate phase must use exactly one CPU','UNSUPPORTED')
    require(not Path('/sys/fs/cgroup').exists() or readonly('/sys/fs/cgroup'),
            'Native candidate phase cannot have a writable cgroup mount','UNSUPPORTED')
    require(readonly('/') and readonly('/workspace') and readonly('/tmp') and
            readonly(job) and not readonly(area),
            'Native candidate phase did not inherit the required readonly/private mounts','UNSUPPORTED')
    with PrivateDirectory(job), PrivateDirectory(area):
        request_file=job/'request.json'
        req=read_json(request_file)
        require(req['command']==COMMAND and readonly(req['params']['file']),
                'Wrong command or source is writable in native scope','UNSUPPORTED')
        outfile=area/'phase-receipt.json'
        require(not os.path.lexists(outfile), 'Native receipt pathname already exists','CONFLICT')
        if phase=='construct':
            data=run(req['params'],area)
        else:
            candidate=job/'construct'/CANDIDATE
            binding_file=job/'cold-binding.json'
            require(readonly(candidate) and readonly(binding_file),
                    'Native cold reader candidate/binding must be read-only','UNSUPPORTED')
            binding=read_json(binding_file)
            require(set(binding)=={'candidate_sha256','request_sha256','source_sha256','nonce'} and
                    digest(request_file)==binding['request_sha256'] and
                    req['params']['expected_sha256']==binding['source_sha256'],
                    'Cold reader request does not match host binding','CONFLICT')
            data=cold_verify(req['params'],candidate,binding['candidate_sha256'])
            data['binding_nonce']=binding['nonce']
            data['request_sha256']=binding['request_sha256']
        data.update(phase=phase,native_pid_in_namespace=os.getpid(),cpu=next(iter(os.sched_getaffinity(0))))
        atomic_json(outfile,{'data':data})

if __name__=='__main__':main()

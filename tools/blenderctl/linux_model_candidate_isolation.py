"""Candidate-only Linux native process boundary. No fallback without isolation."""
import os
import re
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

from protocol import Failure, VERSION, digest
from linux_model_candidate_contract import require
from linux_file_guard import _filesystem_type, _libc
from linux_model_candidate_scope import PrivateDirectory

PHASES = ('construct', 'cold_verify')
BWRAP = '/usr/bin/bwrap'
TASKSET = '/usr/bin/taskset'
PRLIMIT = '/usr/bin/prlimit'
SOFT_KIB = 496 * 1024
OVER_KIB = 512 * 1024          # observed supervisor stop, NOT a kernel RSS quota
DISK_BYTES = 64 * 1024 * 1024  # sampled per private job; per-file RLIMIT_FSIZE below
MIN_MEMORY_KIB = 6 * 1024**2
MIN_TMP_BYTES = 1024**3
TMPFS_MAGIC = 0x01021994
PHASE_TIMEOUT = 60
PROFILE_NAMES = ('home','temp','cache','config','data','state','run',
                 'bconfig','bscripts','bext','bdata','buser')



def require_kernel_job_domain():
    """Only accept an independently provisioned, exclusive cgroup v2 job.
    A process cannot provision its own unreviewed cgroup policy. Fail closed
    where the computer does not expose a usable dedicated group.
    """
    try:
        base=Path('/sys/fs/cgroup')
        rel=next(x.rstrip().split(':',2)[2] for x in Path('/proc/self/cgroup').read_text().splitlines()
                 if x.startswith('0::'))
        require(rel.startswith('/') and rel!='/' and
                all(x not in ('','.','..') for x in rel[1:].split('/')),
                'Native candidate requires a dedicated, not root, cgroup v2','UNSUPPORTED')
        group=base/rel[1:]
        fd=os.open(group,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            require(_filesystem_type(_libc(),fd)==0x63677270,
                    'Native candidate resource domain is not cgroup v2','UNSUPPORTED')
            def text(name):
                q=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
                with os.fdopen(q,encoding='ascii') as f:return f.read(4096).strip()
            mem=text('memory.max')
            require(text('cgroup.type')=='domain' and text('cgroup.procs').split()==[str(os.getpid())] and
                    mem.isdecimal() and 0<int(mem)<=512*1024**2 and text('memory.swap.max')=='0',
                    'Candidate needs an exclusive enforced <=512 MiB cgroup charge budget, no swap',
                    'UNSUPPORTED')
            identity=os.fstat(fd)
            return dict(kind='dedicated_cgroup_v2', path=rel, device=identity.st_dev, inode=identity.st_ino,
                        memory_max_bytes=int(mem), swap_max_bytes=0,
                        semantics='kernel group memory charges, not a per-process RSS cap')
        finally:
            os.close(fd)
    except (OSError,StopIteration,ValueError) as ex:
        raise Failure('UNSUPPORTED','Candidate kernel resource domain is unavailable; no native fallback') from ex


def require_disk_quota(root, *, empty=False):
    # The job root must itself be a unique tmpfs mount, not a bind alias or a
    # directory in global tmpfs. f_blocks/f_files are kernel filesystem limits.
    root=Path(root)
    require(root.is_relative_to('/tmp') and root != Path('/tmp'),
            'Linux candidate requires a private dedicated mount below /tmp','UNSUPPORTED')
    with PrivateDirectory(root) as scope:
        info=os.fstat(scope.fd); cap=os.fstatvfs(scope.fd)
        require(_filesystem_type(_libc(),scope.fd)==TMPFS_MAGIC and
                info.st_dev not in {os.stat('/tmp').st_dev,os.stat('/workspace').st_dev},
                'Linux candidate needs a separate hard-quota tmpfs mount','UNSUPPORTED')
        device=f'{os.major(info.st_dev)}:{os.minor(info.st_dev)}'
        matching=[]
        for line in Path('/proc/self/mountinfo').read_text(encoding='utf-8').splitlines():
            cols=line.split()
            require('-' in cols,'Unreadable Linux mount identity','UNSUPPORTED')
            matching.append((cols[0], cols[2], cols[3],
                             re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),cols[4]),
                             cols[cols.index('-')+1]))
        match=[i for i in matching if i[1]==device]
        require(len(match)==1 and match[0][2:]==('/',str(root),'tmpfs'),
                'Candidate disk quota must be a unique full tmpfs mount','UNSUPPORTED')
        maximum=cap.f_blocks*cap.f_frsize
        require(24*1024**2 <= maximum <= DISK_BYTES and 64 <= cap.f_files <= 16384,
                'Candidate job tmpfs needs a 24–64 MiB hard size and bounded inode quota','UNSUPPORTED')
        require(not empty or not os.listdir(scope.fd),
                'The dedicated candidate job root must start empty','CONFLICT')
        scope.check()
        return dict(mount_id=match[0][0], device=info.st_dev, inode=info.st_ino,
                    maximum_bytes=maximum, maximum_inodes=cap.f_files)


def require_namespace_tools():
    # No assets, no scratch or credentials, and no fallback. Establish actual
    # namespace support before the first candidate job mkdir.
    try:
        ans=subprocess.run([BWRAP,'--unshare-user','--unshare-pid','--unshare-ipc',
                            '--unshare-net','--unshare-uts','--die-with-parent','--new-session',
                            '--disable-userns','--cap-drop','ALL','--clearenv',
                            '--ro-bind','/','/','--proc','/proc','--','/usr/bin/true'],
                           stdin=subprocess.DEVNULL,capture_output=True,timeout=10,
                           env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},check=False)
    except (OSError,subprocess.TimeoutExpired) as ex:
        raise Failure('UNSUPPORTED','Cannot qualify the required Linux candidate namespaces') from ex
    require(ans.returncode==0,
            'Required Linux candidate namespace preflight refused; no native fallback: '+
            ans.stderr.decode('utf-8','replace').strip()[-256:],'UNSUPPORTED')
    require(all(Path(x).is_file() for x in (TASKSET,PRLIMIT)),
            'Linux candidate requires taskset and prlimit','UNSUPPORTED')


def scope_binding(root, blender, *, empty=False):
    domain=require_kernel_job_domain()
    disk=require_disk_quota(root,empty=empty)
    from linux_model_candidate_contract import fingerprint
    here=Path(__file__).resolve().parent
    names=('cli.py','protocol.py','runner.py','linux_file_guard.py','linux_model_candidate_contract.py',
           'linux_model_candidate_isolation.py','linux_model_candidate_scope.py',
           'linux_model_candidate_worker.py','linux_model_candidate_entry.py','linux_model_candidate_host.py')
    return dict(version=VERSION, code=fingerprint({n:digest(here/n) for n in names}),
                executable=digest(blender), domain=domain, disk=disk)


def qualify_before_writes(root, blender, request):
    from linux_file_guard import LinuxFileGuard
    from linux_model_candidate_contract import fingerprint
    binding=scope_binding(root,blender,empty=True)
    require_namespace_tools()
    params=request['params']
    with LinuxFileGuard(params['file']) as original:
        source={**original.identity(),'sha256':original.sha256()}
        require(source['sha256']==params['expected_sha256'],
                'Linux candidate original differs from the approved request','CONFLICT')
    return dict(platform=binding,request=fingerprint(request),source=source)


def resources(job):
    f = os.statvfs('/tmp')
    with open('/proc/meminfo', encoding='ascii') as inp:
        mem = int(next(x.split()[1] for x in inp if x.startswith('MemAvailable:')))
    with open('/proc/loadavg', encoding='ascii') as inp:
        load = float(inp.read().split()[0])
    usage = 0
    for root, subdirs, files in os.walk(job, followlinks=False):
        for name in subdirs + files:
            s = os.lstat(Path(root)/name)
            require(not stat.S_ISLNK(s.st_mode), 'Symlink appeared in isolated Linux job', 'CONFLICT')
            usage += max(s.st_blocks*512, s.st_size)
    return dict(available_kib=mem, scratch_free_bytes=f.f_frsize*f.f_bavail,
                load=load, observed_job_disk_bytes=usage)


def within(a):
    return (a['available_kib'] >= MIN_MEMORY_KIB and a['scratch_free_bytes'] >= MIN_TMP_BYTES and
            a['load'] < 8.5 and a['observed_job_disk_bytes'] < DISK_BYTES)


def phase_processes(group):
    # starttime makes this evidence immune to reuse of an old PID. A process
    # seen before reparenting remains tracked by the caller as well.
    found = {}
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try:
            rs = (p/'stat').read_text().rsplit(')',1)[1].split()
            found[int(p.name)] = (int(rs[1]), int(rs[2]), int(rs[19]), rs[0])
        except (FileNotFoundError, ProcessLookupError, PermissionError, IndexError, ValueError):
            continue
    subset = {i for i,v in found.items() if i == group or v[1] == group}
    while True:
        extra = {i for i,v in found.items() if v[0] in subset} - subset
        if not extra: break
        subset |= extra
    return {p:found[p] for p in subset}


def rss_snapshot(group, seen):
    active = phase_processes(group)
    total=0; hwm=0
    for pid, (_, _, start, state) in active.items():
        if state == 'Z': continue
        seen[pid] = start
        try:
            lines = (Path('/proc')/str(pid)/'status').read_text().splitlines()
        except (FileNotFoundError, ProcessLookupError):
            continue
        total += int(next((x.split()[1] for x in lines if x.startswith('VmRSS:')),'0'))
        hwm = max(hwm,int(next((x.split()[1] for x in lines if x.startswith('VmHWM:')),'0')))
    return total,hwm


def process_live(pid, start):
    try:
        rs=(Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()
        return int(rs[19])==start and rs[0] not in ('Z','X')
    except (FileNotFoundError, ProcessLookupError):
        return False


def launch_plan(job, area, phase, blender, cpu):
    entry = Path(__file__).with_name('linux_model_candidate_entry.py').absolute()
    cmd = [BWRAP, '--unshare-user','--unshare-pid','--unshare-ipc','--unshare-net','--unshare-uts',
           '--die-with-parent','--new-session','--disable-userns','--cap-drop','ALL','--clearenv','--ro-bind','/','/',
           '--ro-bind','/workspace','/workspace','--ro-bind','/tmp','/tmp',
           '--bind',str(area),str(area),'--dev','/dev','--proc','/proc',
           '--chdir',str(area)]
    clean = dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',LC_ALL='C.UTF-8',
                 HOME=str(area/'home'),TMPDIR=str(area/'temp'),TMP=str(area/'temp'),
                 TEMP=str(area/'temp'),XDG_CACHE_HOME=str(area/'cache'),
                 XDG_CONFIG_HOME=str(area/'config'), XDG_DATA_HOME=str(area/'data'),
                 XDG_STATE_HOME=str(area/'state'), XDG_RUNTIME_DIR=str(area/'run'),
                 BLENDER_USER_CONFIG=str(area/'bconfig'),BLENDER_USER_SCRIPTS=str(area/'bscripts'),
                 BLENDER_USER_EXTENSIONS=str(area/'bext'),BLENDER_USER_DATAFILES=str(area/'bdata'),
                 BLENDER_USER_RESOURCES=str(area/'buser'),PYTHONDONTWRITEBYTECODE='1',
                 PYTHONIOENCODING='utf-8',PYTHONUNBUFFERED='1',OMP_NUM_THREADS='1',
                 OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',MALLOC_ARENA_MAX='2')
    for k,v in clean.items():cmd += ['--setenv',k,v]
    return cmd+['--',TASKSET,'-c',str(cpu),PRLIMIT,'--fsize=16777216:16777216','--',
                str(blender),'--background','--factory-startup','--disable-autoexec',
                '--offline-mode','--threads','1','--python-exit-code','23','--python',
                str(entry),'--',str(job),phase]


def guarded_phase(job, phase, blender, checkpoint):
    require(sys.platform=='linux' and phase in PHASES, 'Unsupported Linux candidate phase', 'UNSUPPORTED')
    require(all(Path(x).is_file() for x in (BWRAP,TASKSET,PRLIMIT)),
            'Linux candidate needs bubblewrap, taskset and prlimit at fixed system paths', 'UNSUPPORTED')
    job=Path(job); area=job/phase
    require(job.is_relative_to('/tmp') and job != Path('/tmp'),
            'Linux guarded candidate is limited to a private /tmp jobs base', 'UNSUPPORTED')
    with PrivateDirectory(job) as parent, PrivateDirectory(area) as scope:
        require(_filesystem_type(_libc(),scope.fd)==TMPFS_MAGIC and
                os.fstat(scope.fd).st_dev != os.stat('/workspace').st_dev,
                'Linux guarded writable area must be an isolated local tmpfs, not the work disk', 'UNSUPPORTED')
        for k in PROFILE_NAMES:os.mkdir(k,mode=0o700,dir_fd=scope.fd)
        cpu=min(os.sched_getaffinity(0))
        initial=resources(job)
        require(within(initial),'Linux candidate resource floor or scratch ceiling is not available','RESOURCE_LIMIT')
        started=time.monotonic()
        seen={}; peak=highest=0; disk=initial['observed_job_disk_bytes']
        proc=None
        with open(job/(phase+'.native.log'),'xb') as log:
            try:
                cmd=launch_plan(job,area,phase,blender,cpu)
                proc=subprocess.Popen(cmd, cwd=job, env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},
                                      stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                      start_new_session=True)
                host_pid=proc.pid
                while proc.poll() is None:
                    parent.check();scope.check();checkpoint()
                    rss,hwm=rss_snapshot(host_pid,seen)
                    peak=max(peak,rss);highest=max(highest,hwm)
                    r=resources(job);disk=max(disk,r['observed_job_disk_bytes'])
                    if max(rss,hwm)>=OVER_KIB:
                        raise Failure('RESOURCE_LIMIT','Linux candidate observed >=512 MiB RSS; hardware cap not implied')
                    if max(rss,hwm)>=SOFT_KIB or not within(r):
                        raise Failure('RESOURCE_LIMIT','Linux candidate exceeded software resource guard')
                    if time.monotonic()-started>=PHASE_TIMEOUT:
                        raise Failure('TIMEOUT','Linux candidate phase timed out')
                    time.sleep(.018)
                require(proc.returncode == 0, f'Guarded isolated {phase} failed; see {phase}.native.log; no fallback',
                        'WORKER_FAILED')
                checkpoint()
                require(within(resources(job)), 'Linux candidate exceeded the sampled limits during cleanup','RESOURCE_LIMIT')
            finally:
                if proc is not None:
                    # Signal only while our owned process is still live/unreaped.
                    # Never send a signal to a remembered, potentially reused PID.
                    if proc.poll() is None:
                        try:
                            os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    proc.wait(timeout=8)
                    deadline=time.monotonic()+3
                    while any(process_live(p,t) for p,t in seen.items()) and time.monotonic()<deadline:
                        time.sleep(.02)
                    require(not any(process_live(p,t) for p,t in seen.items()) and
                            not any(x[3] not in ('Z','X') for x in phase_processes(proc.pid).values()),
                            'Previous isolated candidate phase did not prove all native processes exited','WORKER_FAILED')
        return dict(phase=phase, supervisor_launch_pid=proc.pid, all_observed_processes_exited=True,
                    private_namespace='bwrap_pid_user_ipc_net_uts_no_fallback',
                    cpu=cpu, observed_summed_RSS_KiB=peak, observed_largest_HWM_KiB=highest,
                    rss_semantics='sampled soft 496 MiB / observed stop 512 MiB; no kernel RSS ceiling',
                    observed_job_disk_bytes=disk, filesystem_semantics='read-only source/job except phase tmpfs; '
                    '64 MiB sampled job budget plus 16 MiB hard per-file RLIMIT_FSIZE')

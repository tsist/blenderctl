"""Filesystem checks for a private, new candidate only; no transaction operations."""
import hashlib
import os
from pathlib import Path
import stat
import uuid

from protocol import Failure
from linux_file_guard import _libc, _filesystem_type, _LOCAL_FILESYSTEMS
from linux_model_candidate_contract import CANDIDATE, PENDING, MAX_BYTES, fingerprint, require

DIRFLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class PrivateDirectory:
    def __init__(self, filename):
        self.path = Path(os.path.abspath(filename))
        require(os.fspath(filename) == str(self.path), 'Use an absolute, lexically exact private jobs path')
        require(self.path != Path('/') and not any(c in ('', '.', '..') for c in self.path.parts[1:]),
                'Unsafe private candidate directory')
        self.fd = None
        self.fds = []
        libc = _libc()
        try:
            self.fds.append(os.open('/', DIRFLAGS))
            for name in self.path.parts[1:]:
                self.fds.append(os.open(name, DIRFLAGS, dir_fd=self.fds[-1]))
            for d in self.fds:
                require(_filesystem_type(libc, d) in _LOCAL_FILESYSTEMS,
                        'Unqualified filesystem in Linux candidate path', 'UNSUPPORTED')
            self.fd = self.fds[-1]
            s = os.fstat(self.fd)
            require(s.st_uid == os.geteuid() and stat.S_IMODE(s.st_mode) == 0o700,
                    'Candidate directory must be current-user owned and exactly mode 0700', 'CONFLICT')
            self.identity = self.id(s)
            self.check()
        except OSError as ex:
            self.close()
            raise Failure('CONFLICT', f'Cannot pin private candidate directory: {ex}') from ex
        except BaseException:
            self.close()
            raise

    @staticmethod
    def id(s):
        return (s.st_dev, s.st_ino, stat.S_IFMT(s.st_mode), s.st_uid, stat.S_IMODE(s.st_mode))

    def check(self):
        require(self.fd is not None and bool(self.fds), 'Private directory is closed', 'CONFLICT')
        try:
            require(self.id(os.stat('/', follow_symlinks=False)) == self.id(os.fstat(self.fds[0])),
                    'Changed filesystem root', 'CONFLICT')
            for i, name in enumerate(self.path.parts[1:]):
                observed = os.stat(name, dir_fd=self.fds[i], follow_symlinks=False)
                require(self.id(observed) == self.id(os.fstat(self.fds[i+1])),
                        'Private path or an ancestor was exchanged', 'CONFLICT')
            require(self.id(os.fstat(self.fd)) == self.identity, 'Private job directory changed', 'CONFLICT')
        except OSError as ex:
            raise Failure('CONFLICT', f'Private path changed: {ex}') from ex

    def absent(self, name):
        require(name in (CANDIDATE, PENDING), 'Output path is never caller selectable')
        self.check()
        try:
            os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        raise Failure('CONFLICT', f'Existing candidate or staging pathname is never replaced: {name}')

    def regular(self, name):
        require(name in (CANDIDATE, PENDING), 'Output path is never caller selectable')
        self.check()
        try:
            s = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        except OSError as ex:
            raise Failure('CONFLICT', f'Missing candidate: {ex}') from ex
        require(stat.S_ISREG(s.st_mode) and s.st_uid == os.geteuid() and s.st_nlink == 1 and
                s.st_dev == os.fstat(self.fd).st_dev and 17 <= s.st_size <= MAX_BYTES,
                'Candidate must be a bounded single-link local file owned by this job user', 'CONFLICT')
        return s

    def close(self):
        self.fd = None
        while self.fds:
            os.close(self.fds.pop())

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


def make_new_job(root):
    # A newly selected directory is never normalized through a symlink. The caller
    # must already have a supported private jobs base; global jobs dirs are not reused.
    name = uuid.uuid4().hex
    with PrivateDirectory(root) as where:
        where.check()
        os.mkdir(name, mode=0o700, dir_fd=where.fd)
        job = where.path / name
        where.check()
        with PrivateDirectory(job):
            pass
        return job


def admit_candidate(scope, data, request, fileguard, stack, checkpoint):
    require(isinstance(data, dict) and set(data) ==
            {'candidate_basename', 'candidate_sha256', 'candidate_bytes',
             'worker_reopen', 'source_high_signature', 'input_part_signature'},
            'Incomplete candidate-reopen receipt', 'VALIDATION_FAILED')
    require(data['candidate_basename'] == CANDIDATE and data['worker_reopen'] == 'verified_in_worker',
            'Output path or worker readback is not qualified', 'VALIDATION_FAILED')
    require(data['source_high_signature'] == request['params']['reference_high']['evaluated_signature'] and
            data['input_part_signature'] == fingerprint(request['params']['part']),
            'Receipt not bound to the requested original high and exact authored low', 'CONFLICT')
    scope.absent(PENDING)
    s = scope.regular(CANDIDATE)
    require(type(data['candidate_bytes']) is int and data['candidate_bytes'] == s.st_size,
            'Candidate size does not match receipt', 'CONFLICT')
    path = scope.path/CANDIDATE
    guard = stack.enter_context(fileguard(path))
    identity = guard.identity()
    require((s.st_dev, s.st_ino) == (identity['volume'], identity['file_index']),
            'Candidate inode was exchanged before host acceptance', 'CONFLICT')
    required = data['candidate_sha256']
    require(type(required) is str and guard.sha256(checkpoint) == required,
            'Candidate fingerprint changed before acceptance', 'CONFLICT')
    scope.check()
    s1 = scope.regular(CANDIDATE)
    require((s.st_dev, s.st_ino, s.st_size) == (s1.st_dev, s1.st_ino, s1.st_size),
            'Candidate path changed during acceptance', 'CONFLICT')
    return {**data, 'candidate':str(path), 'publication':'private_working_candidate_only',
            'independent_validation':'NOT_RUN_NOT_PRODUCTION_READY'}

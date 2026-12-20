import sys
import unittest

if sys.platform != "linux":
    raise unittest.SkipTest("Linux-only guarded candidate route")

import contextlib
import hashlib
import os
from pathlib import Path
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/blenderctl'))
from protocol import Failure
from linux_file_guard import LinuxFileGuard
from linux_model_candidate_scope import PrivateDirectory, make_new_job, admit_candidate
from linux_model_candidate_contract import CANDIDATE,PENDING,fingerprint

@unittest.skipUnless(sys.platform == "linux", "Linux-only guarded candidate route")
class CandidateScope(unittest.TestCase):
    def setUp(self):
        self.scratch=tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.scratch.cleanup)
        self.parent=Path(self.scratch.name)
        self.base=self.parent/'jobs';self.base.mkdir(mode=0o700)
        self.dest=make_new_job(self.base)
        self.request={'params':{'part':{'id':'example'},'reference_high':{'evaluated_signature':'a'*64}}}

    def report(self, raw):
        return dict(candidate_basename=CANDIDATE,candidate_sha256=hashlib.sha256(raw).hexdigest(),candidate_bytes=len(raw),
                    worker_reopen='verified_in_worker',source_high_signature='a'*64,
                    input_part_signature=fingerprint(self.request['params']['part']))

    def use(self, receipt):
        with contextlib.ExitStack() as s:
            w=s.enter_context(PrivateDirectory(self.dest))
            return admit_candidate(w,receipt,self.request,LinuxFileGuard,s,lambda:None)

    def test_existing_candidate_and_pending_rejected(self):
        for n in (CANDIDATE,PENDING):
            path=self.dest/n;path.write_bytes(b'locked input left untouched')
            with PrivateDirectory(self.dest) as g:
                with self.assertRaises(Failure):g.absent(n)
            self.assertEqual(path.read_bytes(),b'locked input left untouched')

    def test_permission_and_directory_alias_rejected(self):
        ali=self.parent/'alias';ali.symlink_to(self.base)
        with self.assertRaises(Failure):make_new_job(ali)
        pub=self.parent/'public';pub.mkdir(mode=0o755);pub.chmod(0o755)
        with self.assertRaises(Failure):make_new_job(pub)
        with self.assertRaises(Failure):make_new_job(str(self.base)+'/../jobs')

    def test_pinned_path_exchange_detected(self):
        with PrivateDirectory(self.dest) as x:
            self.dest.rename(self.dest.with_name('preserve'))
            self.dest.mkdir(mode=0o700)
            with self.assertRaises(Failure):x.check()

    def test_existing_link_and_hardlink_are_not_valid_output(self):
        raw=b'bytes with a fully valid expected digest'
        external=self.parent/'source.blend';external.write_bytes(raw)
        p=self.dest/CANDIDATE
        p.symlink_to(external)
        with self.assertRaises(Failure):self.use(self.report(raw))
        p.unlink();os.link(external,p)
        with self.assertRaises(Failure):self.use(self.report(raw))
        self.assertEqual(raw,external.read_bytes())

    def test_false_receipt_and_wrong_candidate_digest(self):
        raw=b'bounded mock candidate bytes; not a Blender validation'
        (self.dest/CANDIDATE).write_bytes(raw)
        for issue in ({'worker_reopen':'not_run'},{'candidate_basename':'../other.blend'},
                      {'candidate_sha256':'b'*64},{'input_part_signature':'a'*64}, {'candidate_bytes':True}):
            with self.assertRaises(Failure): self.use({**self.report(raw),**issue})
        self.assertEqual('NOT_RUN_NOT_PRODUCTION_READY',self.use(self.report(raw))['independent_validation'])

    def test_live_read_guard_still_rejects_writer_on_source(self):
        path=self.parent/'source.blend';path.write_bytes(b'not an actual blend fixture')
        with path.open('r+b'):
            with self.assertRaises(Failure):LinuxFileGuard(path)
if __name__=='__main__':unittest.main()

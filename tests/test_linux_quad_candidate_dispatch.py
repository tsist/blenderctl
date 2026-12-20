import sys
import unittest

if sys.platform != "linux":
    raise unittest.SkipTest("Linux-only guarded candidate route")

import hashlib,json
import tempfile
from pathlib import Path
from unittest import mock, TestCase, main, skipUnless
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/blenderctl'))
from test_linux_quad_candidate_contract import subject
from protocol import Failure, validate
from linux_model_candidate_contract import COMMAND,fingerprint
import runner
import linux_model_candidate_isolation as isolation

FAKE_SCOPE = {'version':'fixture','code':'fixture-not-an-approval','executable':'fixture',
              'domain': {'kind':'fixture_not_real_cgroup','memory_max_bytes':536870912,
                         'path':'/fixture','device':91,'inode':1234},
              'disk': {'mount_id':'fixture','maximum_bytes':67108864}}

def fake_preflight(root,blender,request):
    p=Path(request['params']['file'])
    st=p.stat()
    source=dict(volume=st.st_dev,file_index=st.st_ino,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    return dict(platform=FAKE_SCOPE,request=fingerprint(request),source=source)


@skipUnless(sys.platform == "linux", "Linux-only guarded candidate route")
class NoWorkerUnauthenticated(TestCase):
    def setUp(self):
        self.scratch=tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.scratch.cleanup)
        self.base=Path(self.scratch.name)
        self.jobs=self.base/'jobs';self.jobs.mkdir(mode=0o700)
        self.src=self.base/'trusted_source.blend'
        self.src.write_bytes(b'exact read input mock not a Blender file')
        self.request={'schema_version':'1.0','command':COMMAND,'params':subject()}
        self.request['params']['file']=str(self.src)
        self.original=self.src.read_bytes()

    def prepare(self):
        # Path exists for the normal launcher contract, but no command may run it.
        with mock.patch.object(isolation,'qualify_before_writes',side_effect=fake_preflight):
            return runner.prepare(self.request, blender='/bin/false',root=self.jobs)

    def rejects_before_native(self, request, expected):
        self.request['params']=request
        job=self.prepare()
        with mock.patch.object(runner,'ProcessTree',side_effect=AssertionError('must not launch fixture binary')):
            result,code=runner.execute_worker(job)
        self.assertNotEqual(code,0)
        self.assertEqual(result['error']['code'],expected,result)
        self.assertFalse((job/'worker.gate').exists())
        self.assertFalse((job/'model-candidate.blend').exists())
        self.assertEqual(self.src.read_bytes(),self.original)

    def test_wrong_hash_has_no_native_process(self):
        self.rejects_before_native(self.request['params'],'CONFLICT')

    def test_unsanitized_alias_reaches_read_guard_and_fails_closed(self):
        a=self.base/'alias.blend';a.symlink_to(self.src)
        params=dict(self.request['params'],file=str(a),expected_sha256=hashlib.sha256(self.original).hexdigest())
        cleaned=validate({'schema_version':'1.0','command':COMMAND,'params':params})
        self.assertEqual(cleaned['params']['file'],str(a))
        self.rejects_before_native(params,'CONFLICT')

    def test_missing_cgroup_disk_or_namespace_rejects_before_any_job_write(self):
        self.request['params']['expected_sha256']=hashlib.sha256(self.original).hexdigest()
        for label, patch in (
            ('cgroup', mock.patch.object(isolation,'require_kernel_job_domain',
                       side_effect=Failure('UNSUPPORTED','missing cgroup provision'))),
            ('disk', mock.patch.object(isolation,'require_disk_quota',
                       side_effect=Failure('UNSUPPORTED','missing hard quota'))),
            ('namespace', mock.patch.object(isolation,'require_namespace_tools',
                            side_effect=Failure('UNSUPPORTED','namespace refused'))),
        ):
            with self.subTest(label=label), mock.patch.object(isolation,'require_kernel_job_domain',
                      return_value=FAKE_SCOPE['domain']), mock.patch.object(isolation,'require_disk_quota',
                      return_value=FAKE_SCOPE['disk']), patch, mock.patch.object(
                      runner,'ProcessTree',side_effect=AssertionError('Blender not allowed')):
                with self.assertRaises(Failure) as caught:
                    runner.prepare(self.request,blender='/bin/false',root=self.jobs)
                self.assertEqual(caught.exception.code,'UNSUPPORTED')
                self.assertEqual(list(self.jobs.iterdir()),[])
                self.assertEqual(self.src.read_bytes(),self.original)

    def test_preflight_binds_normalized_request_and_original_inode(self):
        self.request['params']['expected_sha256']=hashlib.sha256(self.original).hexdigest()
        for target in ('request','source'):
            job=self.prepare()
            path=job/'request.json'
            if target=='request':
                doc=json.loads(path.read_text())
                doc['params']['part']['anchor_m'][0]=0.125
                path.write_text(json.dumps(doc))
            else:
                held=self.base/'prior-fixture.blend'
                self.src.rename(held)
                self.src.write_bytes(self.original)
            with mock.patch.object(runner,'ProcessTree',side_effect=AssertionError('no execution after preflight conflict')):
                result,code=runner.execute_worker(job)
            self.assertNotEqual(code,0)
            self.assertEqual(result['error']['code'],'CONFLICT',result)
            self.assertFalse((job/'construct').exists())

    def test_plain_tmp_subdirectory_is_not_a_hard_volume_quota(self):
        with self.assertRaises(Failure) as caught:
            isolation.require_disk_quota(self.jobs)
        self.assertEqual(caught.exception.code,'UNSUPPORTED')

    def test_no_windows_manifest_reuse_no_output_path(self):
        params=dict(self.request['params'],output='/tmp/publish.blend')
        with self.assertRaises(Failure):
            validate({'schema_version':'1.0','command':COMMAND,'params':params})

    def test_existing_candidate_but_not_touched(self):
        job=self.prepare(); result_file=job/'model-candidate.blend'
        o=b'previous private bytes untouched'
        result_file.write_bytes(o)
        with mock.patch.object(runner,'ProcessTree',side_effect=AssertionError('must never launch')):
            result,code=runner.execute_worker(job)
        self.assertEqual(result['error']['code'],'CONFLICT',result)
        self.assertEqual(result_file.read_bytes(),o)
        self.assertNotIn('model-candidate.blend',result['artifacts'])

    def test_legacy_model_prepare_still_transaction_gated_on_linux(self):
        old={'schema_version':'1.0','command':'model.prepare','params':{
            'file':str(self.src),'expected_sha256':hashlib.sha256(self.original).hexdigest(),
            'manifest':{'context':{'scene':'Scene','view_layer':'ViewLayer','frame':1,'mode':'OBJECT',
                                   'active_object':None,'selected_objects':[]},
                        'operations':[{'op':'collection.create','name':'Test','parent':{'scene':'Scene'}}]}}}
        j=runner.prepare(old,blender='/bin/false',root=self.jobs)
        with mock.patch.object(runner,'ProcessTree',side_effect=AssertionError('must not launch')):
            result,code=runner.execute_worker(j)
        self.assertEqual(result['error'],{'code':'UNSUPPORTED','message':'Transactions currently require Windows'},result)
        self.assertFalse((j/'worker.gate').exists())

    def test_existing_linux_model_inspect_input_rules_not_replaced(self):
        legacy=validate({'schema_version':'1.0','command':'model.inspect',
                         'params':{'file':str(self.src),'expected_sha256':'a'*64}})
        self.assertEqual(legacy['command'],'model.inspect')
        with mock.patch.object(sys,'platform','win32'):
            with self.assertRaises(Failure):validate(self.request)

if __name__=='__main__':main()

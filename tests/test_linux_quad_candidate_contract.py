import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/blenderctl'))
from protocol import Failure
from linux_model_candidate_contract import clamp_semantic

def subject():
    p=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]]
    faces=[[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]]
    e=sorted({tuple(sorted((a,b))) for f in faces for a,b in zip(f,f[1:]+f[:1])})
    uv=[[[i/8,0],[i/8+.10,0],[i/8+.10,.10],[i/8,.10]] for i in range(6)]
    return {'file':'/tmp/trusted_source.blend','expected_sha256':'a'*64,
            'reference_high':{'name':'OriginalHigh','evaluated_signature':'b'*64},
            'part':{'id':'ExactPart','anchor_m':[0.,0.,0.], 'vertices_m':p,'quads':faces,
                    'uv_per_quad':uv,'seam_edges':[list(x) for x in e]}}
@unittest.skipUnless(sys.platform == "linux", "Linux-only guarded candidate route")
class ExactQuadContract(unittest.TestCase):
    def bad(self,new):
        with self.assertRaises(Failure):clamp_semantic(new)
    def test_one_valid_explicit_cube(self):
        clean=clamp_semantic(subject()); self.assertEqual(12,len(clean['part']['seam_edges']))
        self.assertEqual(clean,clamp_semantic(clean))
    def test_paths_no_normalize_away(self):
        for n in ('relative.blend','/tmp/../test.blend','/tmp/./test.blend','//tmp/test.blend','/tmp//test.blend','/tmp/test.abc'):
            s=subject();s['file']=n;self.bad(s)
    def test_no_publication_no_hooks(self):
        for key in ('output','preview','transaction','script','resources','hooks'):
            u=subject();u[key]='anything';self.bad(u)
    def test_mandatory_digests(self):
        u=subject();u['expected_sha256']='-';self.bad(u)
        u=subject();u['reference_high']['evaluated_signature']='-';self.bad(u)
    def test_ngon_open_reverse_seam_and_nan(self):
        s=subject();s['part']['quads'][0].append(4);self.bad(s)
        s=subject();s['part']['quads'][-1]=[2,0,5,7];self.bad(s)
        s=subject();s['part']['quads'][0].reverse();self.bad(s)
        s=subject();s['part']['seam_edges'].pop();self.bad(s)
        s=subject();s['part']['vertices_m'][0][0]=float('nan');self.bad(s)
        s=subject();s['part']['uv_per_quad'][0]=[[.1,.1]]*4;self.bad(s)
        s=subject();s['part']['uv_per_quad'][0]=[[.1,.1],[.1,.2],[.2,.2],[.2,.1]];self.bad(s)
    def test_overlap_and_control_characters_rejected(self):
        s=subject();s['part']['uv_per_quad'][1]=copy.deepcopy(s['part']['uv_per_quad'][0]);self.bad(s)
        s=subject();s['file']='/tmp/unsafe\nname.blend';self.bad(s)
    def test_wrong_types_arrays(self):
        s=subject();s['part']['quads'][0][1]=True;self.bad(s)
        s=subject();s['part']['vertices_m'][0][0]=True;self.bad(s)
        s=subject();s['part']['vertices_m'][0]=copy.deepcopy(s['part']['vertices_m'][1]);self.bad(s)
if __name__=='__main__':unittest.main()

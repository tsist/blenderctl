"""Host-only admission tests for the narrowly scoped packed shader binding."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/blenderctl'))
from material_group_binding import OP
from node_contract import normalize
from protocol import Failure

TREE = {'kind':'MATERIAL','name':'Added','scope':'reject_shared'}
CREATE = {'op':'material.create','name':'Added','preset':'EMPTY'}
ADD = {'op':'node.add','tree':TREE,'name':'Group','type':'ShaderNodeGroup'}
BIND = {'op':OP,'tree':TREE,'node':'Group','group':'Existing Packed Group'}


def manifest(*operations):
    return {'snapshot_mode':'material_only_v1','context':{
        'scene':'Scene','view_layer':'ViewLayer','frame':1,'mode':'OBJECT',
        'active_object':None,'selected_objects':[]},'operations':copy.deepcopy(list(operations))}


class PackedBindingTests(unittest.TestCase):
    def test_new_unbound_group_on_new_material(self):
        self.assertEqual(normalize(manifest(CREATE, ADD, BIND))['operations'][-1], BIND)

    def test_narrow_route_does_not_widen_generic_resource(self):
        other = dict(op='node.resource', tree=TREE,node='Group',property='node_tree',name=BIND['group'])
        with self.assertRaisesRegex(Failure, 'outside static material'):
            normalize(manifest(CREATE, ADD, other))
        with self.assertRaisesRegex(Failure, 'requires material_only_v1'):
            normalize({**manifest(CREATE, ADD, BIND), 'snapshot_mode':'full'})

    def test_prior_new_group_and_exclusive_material_scope_are_required(self):
        cases=[(CREATE,BIND), (CREATE,{**ADD,'type':'ShaderNodeRGB'},BIND),
               (CREATE,ADD,{**BIND,'tree':{**TREE,'scope':'shared'}}),
               (CREATE,ADD,{**BIND,'tree':{**TREE,'kind':'GROUP'}}),
               (CREATE,ADD,{**BIND,'tree':{**TREE,'name':'Old Material'}})]
        for ops in cases:
            with self.subTest(ops=ops),self.assertRaises(Failure):
                normalize(manifest(*ops))

    def test_cannot_rebind_or_remove_a_bound_node(self):
        with self.assertRaisesRegex(Failure,'Cannot rebind'):
            normalize(manifest(CREATE, ADD, BIND, {**BIND,'group':'Alternate'}))
        with self.assertRaisesRegex(Failure,'Cannot remove'):
            normalize(manifest(CREATE, ADD, BIND, {'op':'node.remove','tree':TREE,'node':'Group'}))
        normalize(manifest(CREATE,ADD,{'op':'node.remove','tree':TREE,'node':'Group'},ADD,BIND))

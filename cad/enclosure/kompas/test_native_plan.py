"""Portable checks: operation topology and honest handling of solver states.

These tests do not start KOMPAS and do not validate COM runtime compatibility.
"""
import unittest
from types import SimpleNamespace

from build_kompas_parts import operation_plan,DEFAULTS
from kompas_constraints import get_sketch_state,_constraint7


class PlanChecks(unittest.TestCase):
    def test_nominal_history_has_five_parts_seventeen_sketches(self):
        plan=operation_plan({})
        self.assertEqual([p['name'] for p in plan['parts']],['Bottom','Front','Rear','Left','Right'])
        stages=[s for p in plan['parts'] for s in p['stages']]
        self.assertEqual(len(stages),17)
        self.assertEqual(sum(s['kind']=='pad' for s in stages),5)
        self.assertEqual(sum(s['kind']=='pocket' for s in stages),12)
        self.assertFalse(plan['native_parts_generated'])
        self.assertEqual(plan['native_execution'],'NOT_RUN')

    def test_outer_corner_floor_notches_are_extended(self):
        cuts=operation_plan({})['parts'][0]['stages'][2]['rectangles']
        self.assertEqual(cuts[0][1],-1.)
        self.assertEqual(cuts[0][3],20.)
        self.assertEqual(cuts[-1][1]+cuts[-1][3],151.)

    def test_corner_phase_is_complementary(self):
        p=operation_plan({})['parts']
        long_y=sorted(set(round(r[1],8) for r in p[1]['stages'][2]['rectangles']))
        short_y=sorted(set(round(r[1],8) for r in p[3]['stages'][2]['rectangles']))
        self.assertEqual(len(long_y),4)
        self.assertEqual(len(short_y),3)
        self.assertFalse(set(long_y)&set(short_y))

    def test_invalid_joints_and_overlapping_vents_rejected(self):
        for values in ({'long_segments':18},{'thickness':float('nan')},
                       {'vent_pitch':4.},{'vent_count':0}):
            with self.subTest(values=values),self.assertRaises(ValueError):
                operation_plan(values)


class SolverGateChecks(unittest.TestCase):
    def fake_api(self,state):
        constants=dict(ksAPI7Dual=2,o3d_sketch=5,ksStateUnknown=0,
                       ksStateWellConstrained=1,ksStateUnderConstrained=2,
                       ksStateUnresolvedRedundancy=3)
        return SimpleNamespace(c=constants.__getitem__,
            app=SimpleNamespace(TransferInterface=lambda *args: object()),
            as7=lambda name,obj: SimpleNamespace(ConstraintsState=state))

    def test_only_whole_sketch_well_constrained_is_accepted(self):
        for state in (0,1,2,3,99):
            result=get_sketch_state(self.fake_api(state),object())
            self.assertEqual(result['fully_constrained'],state==1)

    def test_missing_state_is_an_error(self):
        api=self.fake_api(1)
        api.as7=lambda *args: SimpleNamespace()
        with self.assertRaises(RuntimeError):
            get_sketch_state(api,object())

    def test_failed_constraint_creation_is_not_success(self):
        constraint=SimpleNamespace(Create=lambda:False,Valid=True)
        api=SimpleNamespace(c=lambda name:14,as7=lambda *args:constraint)
        obj=SimpleNamespace(NewConstraint=lambda:constraint)
        with self.assertRaises(RuntimeError):
            _constraint7(api,obj,'ksCFixedDim')


if __name__=='__main__':
    unittest.main()

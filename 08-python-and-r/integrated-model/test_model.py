"""Verification tests; not predictive/empirical validation."""
import unittest
from pathlib import Path
from dataclasses import replace
import numpy as np
import pandas as pd
from model import InputData, ForecastAgents, SupportPool, manager_schedule, readiness, simulate, Arm

ROOT=Path(__file__).resolve().parent

class TestMechanisms(unittest.TestCase):
    def test_queue_capacity_and_weekend(self):
        # Friday=day 0, Monday=day 3. One 60-min specialist on duty.
        q=SupportPool(1,60,[0,3,4])
        self.assertEqual(q.assign(0,40),(0,40))
        self.assertEqual(q.assign(0,40),(40,3*1440+20))
        self.assertEqual(q.concurrent_at_arrival,1)
        self.assertEqual(q.assign(10,20),(3*1440+20,3*1440+40))
        self.assertEqual(q.concurrent_at_arrival,2)
        q=SupportPool(2,60,[0,3,4])
        self.assertEqual(q.assign(0,40),(0,40))
        self.assertEqual(q.assign(0,40),(0,40))
    def test_manager_no_capacity_and_tradeoff(self):
        m=np.array([1,1,0,2]); a=np.array([30,30,30,5]); op=np.array([25,25,25,0])
        r,done,unserved,budget=manager_schedule(m,a,op,10,60,np.array([False,True,True,True]),np.ones(4,bool))
        self.assertEqual(r.tolist(),[False,True,False,False])
        self.assertEqual(unserved.tolist(),[0,5,25,0])
        self.assertTrue(np.all(done+r*10<=budget))
    def test_gate(self):
        p=InputData(ROOT).params
        record=dict(active=10,governed=10,support_requests=4,support_timely=4,active_served=99,active_demand=100,severe_unresolved=0,severe_unreviewed_executed=0)
        self.assertFalse(readiness([record]*13,p)[0])
        self.assertTrue(readiness([record]*14,p)[0])
        self.assertFalse(readiness([dict(record,support_timely=0)]*14,p)[0])
        self.assertFalse(readiness([dict(record,severe_unreviewed_executed=1)]*14,p)[0])
        self.assertFalse(readiness([dict(record,support_requests=0,support_timely=0)]*14,p)[0])

class TestIntegrated(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.data=InputData(ROOT)
    def test_step1_history(self):
        from step1_store_agents import run_pilot
        x=run_pilot(ROOT)
        a=ForecastAgents(self.data); i=self.data.open_indices[0]; w=int(self.data.c.day_of_week.iloc[i])
        forecast,_=a.predict(w)
        first=x[x.date==self.data.c.date.iloc[i]].set_index("store_id")
        self.assertEqual(np.rint(forecast[:5]).astype(int).tolist(),first.loc[self.data.s.store_id.iloc[:5],"forecast_meals"].tolist())
    def test_direct_and_baseline_matched(self):
        a,_,z,t=simulate(self.data,Arm("direct","compound_stress"),17,detail=True)
        b,_,zz,_=simulate(self.data,Arm("none","compound_stress"),17,detail=True)
        self.assertEqual(a.active.iloc[0],5); self.assertEqual(a.active.iloc[-1],500)
        self.assertEqual(b.active.sum(),0)
        for col in ("actual_demand","staff","managers","fallback"):
            np.testing.assert_array_equal(z[col],zz[col])
        self.assertTrue((a.severe_unreviewed_executed==0).all())
        self.assertTrue((a.delivered==a.served+a.recovered+a.discarded).all())
        self.assertTrue((a.demand==a.served+a.shortage).all())
        self.assertTrue((t.end_min>=t.start_min).all())
        self.assertTrue((t.start_min>=t.arrival_min).all())
        self.assertTrue((a.support_cost==b.support_cost).all())
        pd.testing.assert_frame_equal(a,simulate(self.data,Arm("direct","compound_stress"),17)[0])
        # Changing current realised demand cannot alter same-day recommendations or orders.
        i=self.data.open_indices[0]; original=self.data.arr["potential_meal_demand"][i].copy()
        try:
            self.data.arr["potential_meal_demand"][i]=original+1000
            _,_,changed,_=simulate(self.data,Arm("direct","compound_stress"),17,detail=True)
            first=z.day==z.day.min()
            for col in ("forecast","fallback","order","local_review","flagged"):
                np.testing.assert_array_equal(z.loc[first,col],changed.loc[first,col])
        finally: self.data.arr["potential_meal_demand"][i]=original

if __name__=="__main__": unittest.main(verbosity=2)

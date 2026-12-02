"""Focused checks of the declared model; no hash or smoke-test experiment."""
from dataclasses import replace
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

import simulate_integrated_elevator_benchmark as sim
import rerun_unified_framework_60 as experiment


class FrameworkAlignmentTests(unittest.TestCase):
    def test_shortest_path_blocks_occupied_cells(self):
        rows=sim.station_candidate_terms(3,3,{2},sim.SimulationConfig(station_access_mode="entry_shortest_path"))
        lookup={row['candidate']:row for row in rows}
        self.assertNotIn(2,lookup)
        self.assertAlmostEqual(lookup[8]['path_distance'],np.hypot(1,.5)+3)

    def test_unreachable_cells_are_not_fabricated(self):
        self.assertEqual(sim.station_candidate_terms(3,3,{1,2,3},sim.SimulationConfig()),[])

    def test_engine_uses_all_three_costs(self):
        config=replace(sim.SimulationConfig(),station_formula_weights=(.3,.4,.3))
        result=sim.choose_station_position(['H0','H1'],10.,config)
        total=sum(w*result[key] for w,key in zip(config.station_formula_weights,
            ['station_move_cost','station_social_cost','station_future_cost']))
        self.assertAlmostEqual(result['station_total_cost'],total)

    def test_future_horizon_does_not_change_decision(self):
        config=sim.SimulationConfig()
        self.assertEqual(sim.choose_station_position(['H0'],1.,config)['station_position'],
                         sim.choose_station_position(['H0'],1000.,config)['station_position'])

    def test_queue_ties_use_access_then_id(self):
        frame=pd.DataFrame(dict(candidate_elevator=[0,1,2],move_cost=[1.,.6,.6]))
        chosen=experiment.select_queue(frame,np.zeros(3))
        self.assertEqual(chosen.candidate_elevator.iloc[0],1)

    def test_live_queue_selector_matches_framework_ties(self):
        features=[SimpleNamespace(elevator_id=i,formula_cost=.5,move_cost=distance)
                  for i,distance in enumerate([1.,.6,.6])]
        choice=sim.select_elevator('ours_three_term',features,SimpleNamespace(seed=1))
        self.assertEqual(choice,1)

    def test_questionnaire_and_simulator_share_terms(self):
        frame=experiment.station_frame()
        group=frame[frame.scenario_id.eq('Q1')]
        terms=sim.station_candidate_terms(2,2,{2},sim.SimulationConfig(station_access_mode="entry_shortest_path"),group.option_pos.astype(int))
        by_id={row['candidate']:row for row in terms}
        for row in group.itertuples():
            np.testing.assert_allclose([row.move_cost,row.social_cost,row.context_cost],
                [by_id[row.option_pos][key] for key in experiment.TERMS],atol=1e-12)


if __name__=='__main__':unittest.main()

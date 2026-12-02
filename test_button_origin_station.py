"""Small formula checks for the button-origin experiment, not an audit suite."""
import math
import ast
import unittest

import numpy as np
import pandas as pd

import evaluate_button_origin_station as experiment


class ButtonOriginTests(unittest.TestCase):
    def test_live_engine_defaults_to_button_euclidean_distance(self):
        config = experiment.sim.SimulationConfig()
        records = experiment.sim.station_candidate_terms(2, 2, set(), config)
        lookup = {row["candidate"]: row for row in records}
        self.assertAlmostEqual(lookup[2]["access_distance"], .5)
        self.assertAlmostEqual(lookup[1]["access_distance"], math.hypot(1, .5))
        self.assertAlmostEqual(lookup[1]["move_cost"], math.hypot(1, .5) / math.hypot(1, 1.5))

    def test_live_engine_matches_all_euclidean_questionnaire_terms(self):
        frame = pd.read_csv(experiment.ROOT / "station_button_euclidean_results_v1/station_terms.csv")
        for _, group in frame.groupby("scenario_id", sort=False):
            occupied = set(ast.literal_eval(group.occupied_pos.iloc[0]))
            records = experiment.sim.station_candidate_terms(int(group.rows.iloc[0]), int(group.cols.iloc[0]),
                occupied, experiment.sim.SimulationConfig(), group.option_pos.astype(int))
            lookup = {row["candidate"]: row for row in records}
            self.assertEqual(len(lookup), len(group))
            for row in group.itertuples():
                np.testing.assert_allclose([row.move_cost, row.social_cost, row.context_cost],
                    [lookup[row.option_pos][key] for key in experiment.TERMS], atol=1e-12)

    def test_panel_origin_matches_survey_numbering(self):
        distance = experiment.button_shortest_paths(3, 3, set())
        self.assertAlmostEqual(distance[3], .5)
        self.assertAlmostEqual(distance[1], 2.5)
        self.assertAlmostEqual(distance[9], 2.5)

    def test_occupied_cells_are_blocked(self):
        distance = experiment.button_shortest_paths(3, 3, {6})
        self.assertNotIn(6, distance)
        self.assertAlmostEqual(distance[9], 4.5)

    def test_no_front_connection_is_not_fabricated(self):
        distance = experiment.button_shortest_paths(3, 3, {1, 2, 3})
        self.assertFalse(any(math.isfinite(value) for value in distance.values()))

    def test_vector_search_matches_scalar_metric_objective(self):
        frame = pd.DataFrame([
            dict(scenario_id="A", geometry_group=0, grid_size="2x2", option_pos=i,
                 move_cost=m, social_cost=s, context_cost=c, survey_share=y,
                 original_questionnaire_optimum=int(i == 2))
            for i, m, s, c, y in [(1, .6, .1, .5, .2), (2, .2, .5, .5, .6), (3, 1., .2, .3, .2)]])
        candidates = experiment.weight_grid()
        def key(weight):
            metrics = experiment.station_metrics(frame, -frame[experiment.TERMS].to_numpy() @ weight)
            return (-metrics.ndcg_at_3.mean(), metrics.choice_regret.mean(),
                    -metrics.weighted_pairwise_accuracy.mean(), ((weight - 1 / 3) ** 2).sum(), tuple(weight))
        expected = min(candidates, key=key)
        np.testing.assert_array_equal(experiment.station_search(frame, candidates), expected)

    def test_strict_ablation_does_not_use_accessibility_for_ties(self):
        frame = pd.DataFrame([
            dict(scenario_id="A", geometry_group=0, grid_size="2x2", option_pos=i,
                 move_cost=movement, social_cost=.2, context_cost=.5, survey_share=share,
                 original_questionnaire_optimum=int(i == 1))
            for i, movement, share in [(1, 1., .8), (2, .1, .2)]])
        default = experiment.station_metrics(frame, np.zeros(2))
        strict = experiment.station_metrics(frame, np.zeros(2), accessibility_tie=False)
        self.assertEqual(default.top1_accuracy.iloc[0], 0.)
        self.assertEqual(strict.top1_accuracy.iloc[0], 1.)


if __name__ == "__main__":
    unittest.main()

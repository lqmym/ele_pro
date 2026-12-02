#!/usr/bin/env python3
"""Focused regression tests for the standalone elevator simulator."""

import math
import unittest

import pandas as pd

import simulate_integrated_elevator_benchmark as sim
import train_evaluate_unified_two_term as unified


class ElevatorMechanicsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = sim.SimulationConfig()

    def test_boarding_is_sequential_and_extends_door_time(self) -> None:
        state = sim.ElevatorState(0, 6, 1)
        queues = {
            (0, 6): [
                sim.Passenger(f"H{index}", 0, 6, 10, -1.0, "waiting")
                for index in range(4)
            ]
        }
        sim.process_stop(state, queues, 0.0, self.config)
        robot = sim.Passenger("R", 0, 6, 10, 2.5, "future", is_robot=True)
        queues[(0, 6)].append(robot)
        sim.board_arrivals_during_open_doors(state, queues, 2.5, self.config)
        self.assertAlmostEqual(robot.board_time, 11.9)
        self.assertGreaterEqual(state.door_close_start_time, robot.board_time)
        self.assertAlmostEqual(state.door_service_end_time, 14.5)
        self.assertEqual(queues[(0, 6)], [])

    def test_capacity_is_nine_including_robot(self) -> None:
        state = sim.ElevatorState(0, 6, 1)
        state.onboard = [
            sim.Passenger(f"O{index}", 0, 1, 12, -1.0, "onboard")
            for index in range(8)
        ]
        first = sim.Passenger("H", 0, 6, 10, -1.0, "waiting")
        robot = sim.Passenger("R", 0, 6, 10, 0.0, "waiting", is_robot=True)
        queues = {(0, 6): [first, robot]}
        _, _, denied = sim.process_stop(state, queues, 0.0, self.config)
        self.assertEqual(len(state.onboard), 9)
        self.assertIn("R", denied)
        self.assertIsNone(robot.board_time)

    def test_open_upward_car_only_boards_upward_agents(self) -> None:
        state = sim.ElevatorState(0, 6, 1)
        upward = sim.Passenger("UP", 0, 6, 10, -1.0, "waiting")
        downward = sim.Passenger("DOWN", 0, 6, 2, -1.0, "waiting")
        queues = {(0, 6): [downward, upward]}

        sim.process_stop(state, queues, 0.0, self.config)

        self.assertEqual([passenger.passenger_id for passenger in state.onboard], ["UP"])
        self.assertEqual(
            [passenger.passenger_id for passenger in queues[(0, 6)]],
            ["DOWN"],
        )
        self.assertIsNotNone(upward.board_time)
        self.assertIsNone(downward.board_time)

        late_down = sim.Passenger("LATE_DOWN", 0, 6, 1, 2.5, "future")
        late_up = sim.Passenger("LATE_UP", 0, 6, 12, 2.5, "future")
        queues[(0, 6)].extend([late_down, late_up])
        sim.board_arrivals_during_open_doors(state, queues, 2.5, self.config)
        self.assertIn("LATE_UP", [p.passenger_id for p in state.onboard])
        self.assertEqual(
            [passenger.passenger_id for passenger in queues[(0, 6)]],
            ["DOWN", "LATE_DOWN"],
        )
        self.assertIsNone(late_down.board_time)

    def test_stratified_scenarios_are_independent_and_balanced(self) -> None:
        scenarios = sim.generate_stratified_scenarios(
            1, 201, 12345, self.config
        )
        self.assertEqual(len({scenario.seed for scenario in scenarios}), 201)
        self.assertEqual(
            len({sim.scenario_hash(scenario) for scenario in scenarios}), 201
        )
        self.assertEqual(
            {level: sum(s.load_level == level for s in scenarios) for level in sim.LOAD_LEVELS},
            {"low": 81, "medium": 80, "high": 40},
        )
        self.assertEqual(
            {
                regime: sum(s.traffic_regime == regime for s in scenarios)
                for regime in sim.TRAFFIC_REGIMES
            },
            {"up_peak": 50, "balanced": 101, "down_peak": 50},
        )
        first_up = sum(s.robots[0].direction == 1 for s in scenarios)
        first_down = sum(s.robots[0].direction == -1 for s in scenarios)
        self.assertLessEqual(abs(first_up - first_down), 1)
        all_up = sum(
            robot.direction == 1 for s in scenarios for robot in s.robots
        )
        all_down = sum(
            robot.direction == -1 for s in scenarios for robot in s.robots
        )
        self.assertLessEqual(abs(all_up - all_down), 1)
        self.assertTrue(all("M" in scenario.phase_pattern for scenario in scenarios))
        self.assertGreater(len({s.direction_pattern for s in scenarios}), 2)
        self.assertTrue(
            all(
                len({robot.destination for robot in scenario.robots})
                == self.config.robots_per_scenario
                for scenario in scenarios
            )
        )

    def test_normal_traffic_is_sparse_and_no_car_starts_full(self) -> None:
        scenarios = sim.generate_stratified_scenarios(
            1, 600, 24681357, self.config
        )
        queue_counts: dict[str, list[int]] = {
            regime: [] for regime in sim.TRAFFIC_REGIMES
        }
        onboard_counts: dict[str, list[int]] = {
            regime: [] for regime in sim.TRAFFIC_REGIMES
        }
        for scenario in scenarios:
            for elevator_id in range(self.config.elevator_count):
                queue_counts[scenario.traffic_regime].append(
                    sum(
                        passenger.initial_status == "waiting"
                        and passenger.origin == self.config.robot_origin_floor
                        and passenger.elevator_id == elevator_id
                        for passenger in scenario.passengers
                    )
                )
                onboard = sum(
                    passenger.initial_status == "onboard"
                    and passenger.elevator_id == elevator_id
                    for passenger in scenario.passengers
                )
                onboard_counts[scenario.traffic_regime].append(onboard)
                self.assertLess(onboard, self.config.elevator_capacity)
        self.assertTrue(all(0 <= value <= 3 for value in queue_counts["balanced"]))
        self.assertTrue(
            all(
                1 <= value <= 5
                for regime in ("up_peak", "down_peak")
                for value in queue_counts[regime]
            )
        )
        normal_mean = sum(queue_counts["balanced"]) / len(queue_counts["balanced"])
        peak_values = queue_counts["up_peak"] + queue_counts["down_peak"]
        peak_mean = sum(peak_values) / len(peak_values)
        self.assertLess(normal_mean, 2.0)
        self.assertGreater(peak_mean, normal_mean)
        self.assertLess(
            sum(onboard_counts["balanced"]) / len(onboard_counts["balanced"]),
            sum(onboard_counts["up_peak"] + onboard_counts["down_peak"])
            / len(onboard_counts["up_peak"] + onboard_counts["down_peak"]),
        )

    def test_next_robot_is_released_only_after_previous_destination_arrival(self) -> None:
        config = sim.SimulationConfig(
            robots_per_scenario=3,
            future_arrival_horizon=600.0,
            future_arrival_rate=0.01,
            max_time=1200.0,
        )
        scenario = sim.generate_stratified_scenarios(1, 1, 314159, config)[0]
        episodes, _, _, _ = sim.run_multi_robot_strategy(
            scenario, "eta_only", config
        )
        ordered = sorted(episodes, key=lambda row: row["robot_release_order"])
        self.assertEqual(len(ordered), config.robots_per_scenario)
        for previous, current in zip(ordered, ordered[1:]):
            self.assertGreaterEqual(
                float(current["robot_release_time"]) + sim.EPS,
                float(previous["exit_time"])
                + config.robot_post_destination_delay,
            )

    def test_primary_design_resets_one_robot_from_identical_state(self) -> None:
        config = sim.SimulationConfig()
        scenarios = sim.generate_stratified_scenarios(1, 31, 271828, config)
        self.assertEqual(config.robots_per_scenario, 1)
        self.assertTrue(all(len(scenario.robots) == 1 for scenario in scenarios))
        self.assertGreater(
            len({scenario.robot_destination for scenario in scenarios}), 1
        )
        scenario = scenarios[0]
        ours, ours_candidates, _, _ = sim.run_multi_robot_strategy(
            scenario, "ours_three_term", config
        )
        random, random_candidates, _, _ = sim.run_multi_robot_strategy(
            scenario, "random_choice", config, random_replicate=3
        )
        self.assertEqual(len(ours), 1)
        self.assertEqual(len(random), 1)
        comparable = [
            "elevator_id",
            "move_cost",
            "social_cost",
            "future_cost",
            "queue_length",
            "initial_car_floor",
            "initial_car_direction",
        ]
        ours_frame = pd.DataFrame(ours_candidates).sort_values("elevator_id")
        random_frame = pd.DataFrame(random_candidates).sort_values("elevator_id")
        pd.testing.assert_frame_equal(
            ours_frame[comparable].reset_index(drop=True),
            random_frame[comparable].reset_index(drop=True),
        )

    def test_traffic_regimes_reverse_floor_six_queue_direction(self) -> None:
        scenarios = sim.generate_stratified_scenarios(
            1, 600, 67890, self.config
        )
        shares: dict[str, float] = {}
        for regime in sim.TRAFFIC_REGIMES:
            passengers = [
                passenger
                for scenario in scenarios
                if scenario.traffic_regime == regime
                for passenger in scenario.passengers
                if passenger.initial_status == "waiting"
                and passenger.origin == self.config.robot_origin_floor
            ]
            shares[regime] = sum(p.direction == 1 for p in passengers) / len(passengers)
        self.assertGreater(shares["up_peak"], shares["balanced"])
        self.assertGreater(shares["balanced"], shares["down_peak"])
        self.assertGreater(shares["up_peak"], 0.70)
        self.assertLess(shares["down_peak"], 0.30)

    def test_arrival_term_excludes_queue_but_boarding_baseline_includes_it(self) -> None:
        arrival = sim.estimate_compatible_arrival_time(
            5, 1, 6, 1, self.config
        )
        no_queue = sim.estimate_boarding_wait_after_join(
            arrival, 0.0, 0, self.config
        )
        five_ahead = sim.estimate_boarding_wait_after_join(
            arrival, 0.0, 5, self.config
        )
        self.assertAlmostEqual(
            five_ahead - no_queue,
            self.config.passenger_boarding_reaction_time
            + 5 * self.config.passenger_boarding_time,
        )

    def test_full_human_batch_takes_nineteen_seconds_including_doors(self) -> None:
        self.assertAlmostEqual(self.config.full_batch_boarding_time, 19.0)
        state = sim.ElevatorState(0, 6, 1)
        queues = {
            (0, 6): [
                sim.Passenger(f"H{index}", 0, 6, 10, -1.0, "waiting")
                for index in range(self.config.elevator_capacity)
            ]
        }
        sim.process_stop(state, queues, 0.0, self.config)
        self.assertAlmostEqual(state.door_service_end_time, 19.0)

    def test_continuous_travel_does_not_repeat_start_stop_each_floor(self) -> None:
        one = sim.travel_time_for_floor_span(1, self.config)
        two = sim.travel_time_for_floor_span(2, self.config)
        four = sim.travel_time_for_floor_span(4, self.config)
        self.assertAlmostEqual(one, 3.6357142857142857)
        self.assertAlmostEqual(two, 5.521428571428571)
        self.assertAlmostEqual(four, 9.292857142857143)
        self.assertLess(two, 2 * one)
        self.assertLess(four, 4 * one)
        increments = [
            sim.next_continuous_floor_step_time(index, self.config)
            for index in range(4)
        ]
        self.assertAlmostEqual(sum(increments), four)

    def test_queue_formula_terms_are_dimensionless_and_match_latest_model(self) -> None:
        scenario = sim.generate_matched_scenarios(1, 1, 54321, self.config)[0]
        features = sim.candidate_features(scenario, self.config)
        _, states = sim.current_queue_snapshot(scenario, self.config)
        maximum_door_distance = max(
            math.hypot(
                scenario.robot_start_x - door_x,
                self.config.robot_start_y,
            )
            for door_x in self.config.door_x
        )
        for feature in features:
            self.assertAlmostEqual(
                feature.move_cost,
                feature.door_distance / maximum_door_distance,
            )
            self.assertAlmostEqual(
                feature.social_cost,
                sim.perceived_queue_crowding_cost(
                    feature.queue_length,
                    self.config.elevator_capacity,
                    self.config.queue_crowding_half_capacity_fraction,
                ),
            )
            self.assertAlmostEqual(
                feature.legacy_social_cost,
                sim.perceived_queue_crowding_cost(
                    feature.queue_length,
                    self.config.elevator_capacity,
                    1.0,
                ),
            )
            self.assertAlmostEqual(
                feature.future_cost,
                sim.queue_context_conflict_cost(
                    states[feature.elevator_id].floor,
                    states[feature.elevator_id].direction,
                    scenario.robot_origin,
                    scenario.robot_destination,
                    self.config,
                )[0],
            )
            self.assertGreaterEqual(feature.move_cost, 0.0)
            self.assertLessEqual(feature.move_cost, 1.0)
            self.assertGreaterEqual(feature.future_cost, 0.0)
            self.assertLessEqual(feature.future_cost, 1.0)

    def test_deployment_robot_speed_is_point_nine_meters_per_second(self) -> None:
        self.assertAlmostEqual(self.config.robot_speed, 0.9)

    def test_new_queue_two_term_score_uses_context_and_interaction_only(self) -> None:
        scenario = sim.generate_matched_scenarios(1, 1, 97531, self.config)[0]
        features = sim.candidate_features(scenario, self.config)
        for feature in features:
            self.assertAlmostEqual(
                feature.execution_cost,
                feature.predicted_compatible_arrival,
            )
            self.assertAlmostEqual(
                feature.two_term_cost,
                self.config.two_term_queue_context_weight * feature.future_cost
                + (1.0 - self.config.two_term_queue_context_weight)
                * feature.social_cost,
            )

    def test_new_queue_single_term_ablations_keep_exactly_one_term(self) -> None:
        scenario = sim.generate_matched_scenarios(1, 1, 86420, self.config)[0]
        features = sim.candidate_features(scenario, self.config)
        context_choice = sim.select_elevator(
            "two_term_execution_only", features, scenario, config=self.config
        )
        social_choice = sim.select_elevator(
            "two_term_social_only", features, scenario, config=self.config
        )
        by_id = {feature.elevator_id: feature for feature in features}
        self.assertAlmostEqual(
            by_id[context_choice].future_cost,
            min(feature.future_cost for feature in features),
        )
        self.assertAlmostEqual(
            by_id[social_choice].social_cost,
            min(feature.social_cost for feature in features),
        )

    def test_station_formula_generalizes_beyond_three_by_three(self) -> None:
        config = sim.SimulationConfig(cabin_rows=4, cabin_cols=5)
        result = sim.choose_station_position(["H1", "H2", "H3"], 30.0, config)
        self.assertIn(result["station_position"], range(1, 21))
        for term in (
            "station_move_cost",
            "station_social_cost",
            "station_future_cost",
        ):
            self.assertGreaterEqual(result[term], 0.0)
        self.assertLessEqual(result["station_social_cost"], 1.0)
        self.assertLessEqual(result["station_future_cost"], 1.0)

    def test_station_score_uses_current_three_terms(self) -> None:
        config = sim.SimulationConfig()
        result = sim.choose_station_position(["H1", "H2"], 45.0, config)
        self.assertAlmostEqual(
            result["station_social_cost"],
            result["station_current_social_cost"],
        )
        self.assertAlmostEqual(
            result["station_total_cost"],
            sum(weight * result[key] for weight, key in zip(config.station_formula_weights,
                ["station_move_cost", "station_social_cost", "station_future_cost"])),
        )

    def test_station_context_uses_nearest_corner_without_one_minus(self) -> None:
        config = sim.SimulationConfig(station_context_conflict_strength=0.0)
        corner = sim.station_context_conflict_cost(1, 3, 3, config)
        edge = sim.station_context_conflict_cost(2, 3, 3, config)
        center = sim.station_context_conflict_cost(5, 3, 3, config)
        self.assertAlmostEqual(corner[1], 0.0)
        self.assertGreater(edge[1], corner[1])
        self.assertGreater(center[1], edge[1])
        self.assertAlmostEqual(center[1], 1.0)

    def test_one_frame_queue_context_direction_penalty(self) -> None:
        # Robot waits at floor 6 and wants to travel upward.
        favorable = sim.queue_context_conflict_cost(3, 1, 6, 10, self.config)
        wrong_direction = sim.queue_context_conflict_cost(3, -1, 6, 10, self.config)
        wrong_side = sim.queue_context_conflict_cost(9, 1, 6, 10, self.config)
        self.assertEqual(favorable[2], 0)
        self.assertEqual(wrong_direction[2], 1)
        self.assertEqual(wrong_side[2], 1)
        self.assertLess(favorable[0], wrong_direction[0])
        self.assertLess(favorable[0], wrong_side[0])

    def test_queue_crowding_has_diminishing_marginal_increments(self) -> None:
        values = [
            sim.perceived_queue_crowding_cost(n, self.config.elevator_capacity)
            for n in range(20)
        ]
        increments = [right - left for left, right in zip(values, values[1:])]
        self.assertTrue(all(value > 0 for value in increments))
        self.assertTrue(
            all(
                later < earlier
                for earlier, later in zip(increments, increments[1:])
            )
        )
        self.assertAlmostEqual(
            sim.perceived_queue_crowding_cost(
                self.config.elevator_capacity,
                self.config.elevator_capacity,
            ),
            0.5,
        )
        self.assertAlmostEqual(
            sim.perceived_queue_crowding_cost(
                2 * self.config.elevator_capacity,
                self.config.elevator_capacity,
            ),
            2 / 3,
        )
        self.assertAlmostEqual(
            sim.perceived_queue_crowding_cost(
                self.config.elevator_capacity // 2,
                self.config.elevator_capacity,
            ),
            4 / 13,
        )

    def test_new_development_mixture_covers_declared_queue_boundaries(self) -> None:
        scenarios, representative_count = (
            unified.generate_queue_development_scenarios(
                180, 20261914, self.config
            )
        )
        _, coverage = unified.queue_development_coverage(
            scenarios, representative_count, self.config
        )
        self.assertEqual(coverage["representative_scenarios"], 120)
        self.assertEqual(coverage["stress_scenarios"], 60)
        self.assertEqual(coverage["independent_matched_groups"], 180)
        for key in (
            "both_robot_directions",
            "all_load_levels",
            "empty_queue_present",
            "capacity_boundary_present",
            "over_capacity_queue_present",
            "door_phase_present",
            "moving_phase_present",
            "idle_phase_present",
            "all_building_floors_present",
        ):
            self.assertTrue(coverage[key], key)
        self.assertFalse(coverage["exhaustive_all_states"])

    def test_station_proximity_cost_is_nonlinear_and_decreases_with_distance(self) -> None:
        distances = [0.5, 1.0, 2.0, 3.0]
        values = [
            sim.perceived_station_proximity_cost(distance, self.config)
            for distance in distances
        ]
        self.assertTrue(
            all(left > right for left, right in zip(values, values[1:]))
        )
        self.assertNotAlmostEqual(values[0] - values[1], values[1] - values[2])
        self.assertAlmostEqual(
            sim.perceived_station_proximity_cost(
                self.config.station_personal_distance
                / self.config.cabin_cell_size,
                self.config,
            ),
            0.5,
        )

    def test_car_leaving_waiting_floor_is_not_zero_second_arrival(self) -> None:
        state = sim.ElevatorState(
            elevator_id=0,
            floor=6,
            direction=-1,
            phase="moving",
            remaining=0.25,
        )
        estimate = sim.estimate_state_compatible_arrival_time(
            state, 6, -1, self.config
        )
        self.assertGreater(estimate, 0.0)
        self.assertAlmostEqual(
            estimate, self.config.observable_repeat_service_time
        )

    def test_two_term_ablations_drop_one_term_and_renormalize(self) -> None:
        scenario = sim.generate_matched_scenarios(
            1, 1, 24680, self.config
        )[0]
        features = sim.candidate_features(scenario, self.config)
        weights = self.config.queue_formula_weights
        definitions = {
            "ours_without_move": (1, 2),
            "ours_without_social": (0, 2),
            "ours_without_future": (0, 1),
        }
        for strategy, retained in definitions.items():
            chosen = sim.select_elevator(
                strategy, features, scenario, config=self.config
            )
            scores = {}
            for feature in features:
                values = (
                    feature.move_cost,
                    feature.social_cost,
                    feature.future_cost,
                )
                scores[feature.elevator_id] = sum(
                    weights[index] * values[index] for index in retained
                ) / sum(weights[index] for index in retained)
            self.assertAlmostEqual(scores[chosen], min(scores.values()))

    def test_oracle_selects_minimum_clairvoyant_counterfactual(self) -> None:
        config = sim.SimulationConfig(
            robots_per_scenario=2,
            future_arrival_horizon=30.0,
            future_arrival_rate=0.03,
            max_time=400.0,
        )
        scenario = sim.generate_matched_scenarios(1, 1, 13579, config)[0]
        episodes, candidates, _, _ = sim.run_multi_robot_strategy(
            scenario, "hindsight_oracle", config
        )
        self.assertEqual(len(episodes), config.robots_per_scenario)
        by_robot = {}
        for row in candidates:
            by_robot.setdefault(row["robot_id"], []).append(row)
        for rows in by_robot.values():
            selected = next(row for row in rows if row["selected"])
            minimum = min(
                float(row["oracle_counterfactual_trip_time"])
                for row in rows
            )
            self.assertAlmostEqual(
                float(selected["oracle_counterfactual_trip_time"]),
                minimum,
            )

    def test_controlled_conflict_preserves_fractional_motion_phase(self) -> None:
        spec = sim.controlled_conflict_specs()[0]
        scenario, config, metadata = sim.build_controlled_conflict_scenario(
            1, spec, self.config
        )
        states, _, _ = sim.initial_runtime_state(
            scenario, config, include_future=True
        )
        far = states[int(metadata["far_elevator"])]
        near = states[int(metadata["near_elevator"])]
        self.assertEqual(far.phase, "moving")
        self.assertEqual(near.phase, "moving")
        self.assertAlmostEqual(near.remaining - far.remaining, float(spec["eta_gap"]))
        features = {
            feature.elevator_id: feature
            for feature in sim.candidate_features(scenario, config)
        }
        self.assertLess(
            features[far.elevator_id].predicted_compatible_arrival,
            features[near.elevator_id].predicted_compatible_arrival,
        )
        self.assertGreater(
            features[far.elevator_id].door_distance,
            features[near.elevator_id].door_distance,
        )
        self.assertAlmostEqual(
            features[far.elevator_id].social_cost,
            features[near.elevator_id].social_cost,
        )

    def test_movement_term_corrects_a_controlled_missed_car_case(self) -> None:
        spec = {
            "direction": -1,
            "near_elevator": 1,
            "eta_gap": 0.25,
            "robot_speed": 0.35,
            "queue_count": 8,
            "onboard_count": 0,
            "target_span": 4,
            "background": "none",
            "door_spacing": 2.5,
            "observation_depth": 3.0,
            "observation_mode": "configured_midpoint",
            "factor_block": "unit_test",
            "sweep_factor": "unit_test",
            "sweep_value": "unit_test",
        }
        scenario, config, metadata = sim.build_controlled_conflict_scenario(
            1, spec, self.config
        )
        features = sim.candidate_features(scenario, config)
        ours = sim.select_elevator(
            "ours_three_term", features, scenario, config=config
        )
        without_move = sim.select_elevator(
            "ours_without_move", features, scenario, config=config
        )
        self.assertEqual(ours, int(metadata["near_elevator"]))
        # Without movement the near and far doors are exactly tied under the
        # latest one-frame context score; movement makes the near door unique.
        weights = config.queue_formula_weights
        by_id = {feature.elevator_id: feature for feature in features}
        far = by_id[int(metadata["far_elevator"])]
        near = by_id[int(metadata["near_elevator"])]
        self.assertAlmostEqual(
            weights[1] * far.social_cost + weights[2] * far.future_cost,
            weights[1] * near.social_cost + weights[2] * near.future_cost,
        )
        self.assertLess(near.move_cost, far.move_cost)
        self.assertIn(without_move, (int(metadata["far_elevator"]), int(metadata["near_elevator"])))
        self.assertLess(near.formula_cost, far.formula_cost)


if __name__ == "__main__":
    unittest.main()

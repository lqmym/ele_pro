#!/usr/bin/env python3
"""Render only four representative cases from the 350-scene queue study.

The script reconstructs the exact fixed-layout scenarios used by
``evaluate_queue_canonical_generalization.py`` and verifies their physical
content hashes before rendering.  It intentionally does not render the full
350-scene bank.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

import evaluate_queue_canonical_generalization as benchmark
import simulate_integrated_elevator_benchmark as sim


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = (
    ROOT
    / "queue_canonical_generalization_350_v1"
    / "representative_replays"
)
BANK_PATH = (
    ROOT
    / "queue_canonical_generalization_350_v1"
    / "queue_350_scene_counterfactuals.csv"
)

# A representative full-data weight vector: eight of the ten fixed-layout
# resampling repeats selected exactly this vector.  Videos are qualitative
# replays and are not used to recompute the reported aggregate statistics.
DISPLAY_WEIGHTS = (0.15, 0.40, 0.45)

CASES = {
    250: {
        "slug": "low_load_nearest_door_conflict",
        "title": "Low load: nearest-door conflict",
        "reason": (
            "The nearest door is not the fastest realized choice; the example "
            "shows why visible car state and direction cannot be replaced by "
            "walking distance alone."
        ),
    },
    184: {
        "slug": "shortest_queue_conflict",
        "title": "Low load: shortest-queue conflict",
        "reason": (
            "The selected queue contains one more visible person, but reaches "
            "the destination much earlier than either tied shortest queue."
        ),
    },
    230: {
        "slug": "direction_context_conflict",
        "title": "Medium load: direction-context conflict",
        "reason": (
            "A direction/context-sensitive choice avoids the closest door and "
            "illustrates the role of the third interpretable term."
        ),
    },
    214: {
        "slug": "high_load_long_tail",
        "title": "High load: long-tail case",
        "reason": (
            "All three candidates are direction compatible, yet queues and "
            "capacity dynamics produce a difficult long-duration decision."
        ),
    },
    120: {
        "slug": "hidden_future_failure",
        "title": "High load: hidden-future failure",
        "reason": (
            "E1 and E2 have identical visible queue and context costs, so the "
            "formula prefers the closer E2; unobservable future stops make E1 "
            "much faster in hindsight. This case exposes the single-view limit."
        ),
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def reconstruct_350_tasks() -> dict[int, tuple[sim.Scenario, sim.SimulationConfig]]:
    benchmark.CANONICAL_SCENES = 150
    benchmark.GENERALIZATION_SCENES_PER_LAYOUT = 25
    benchmark.CANONICAL_TRAIN_POOL = 120
    benchmark.CANONICAL_TEST_SIZE = 30
    benchmark.GENERALIZATION_TEST_SIZE = 200
    tasks = benchmark.generate_tasks()
    if len(tasks) != 350:
        raise RuntimeError(f"Expected 350 reconstructed scenes, got {len(tasks)}")
    return {scenario.scenario_id: (scenario, config) for scenario, config in tasks}


def fmt_time(value: float) -> str:
    return f"{value:.2f} s"


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    bank = pd.read_csv(BANK_PATH)
    tasks = reconstruct_350_tasks()
    manifest_rows: list[dict[str, object]] = []

    for scenario_id, case in CASES.items():
        scenario, config = tasks[scenario_id]
        rows = bank.loc[bank.scenario_id == scenario_id].copy()
        if len(rows) != 3:
            raise RuntimeError(f"Scenario {scenario_id} does not have three candidates")
        expected_hash = str(rows.scenario_content_hash.iloc[0])
        actual_hash = sim.scenario_content_hash(scenario)
        if actual_hash != expected_hash:
            raise RuntimeError(
                f"Scenario {scenario_id} hash mismatch: {actual_hash} != {expected_hash}"
            )

        rows["display_formula_cost"] = (
            DISPLAY_WEIGHTS[0] * rows.formula_movement_cost
            + DISPLAY_WEIGHTS[1] * rows.formula_occupancy_cost
            + DISPLAY_WEIGHTS[2] * rows.formula_context_cost
        )
        selected = rows.loc[rows.display_formula_cost.idxmin()]
        best = rows.loc[rows.realized_total_trip_time.idxmin()]
        prefix = f"scenario_{scenario_id:04d}_ours_three_term"
        video_path = args.output_dir / f"{prefix}.mp4"
        snapshot_path = args.output_dir / f"{prefix}_snapshot.png"
        html_path = args.output_dir / f"{prefix}.html"
        if args.force or not (video_path.exists() and snapshot_path.exists() and html_path.exists()):
            render_config = replace(
                config,
                queue_formula_weights=DISPLAY_WEIGHTS,
                robots_per_scenario=1,
            )
            sim.create_multi_replay_video(
                scenario,
                "ours_three_term",
                render_config,
                args.output_dir,
            )

        metadata_path = args.output_dir / f"{prefix}.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata.update(
            {
                "case_slug": case["slug"],
                "case_title": case["title"],
                "selection_reason": case["reason"],
                "scenario_content_hash": actual_hash,
                "qualitative_display_weights": list(DISPLAY_WEIGHTS),
                "aggregate_metrics_recomputed_from_video": False,
            }
        )
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        manifest_rows.append(
            {
                "scenario_id": scenario_id,
                "case": case["title"],
                "load": selected.load_level,
                "traffic": selected.traffic_regime,
                "origin": int(selected.origin_floor),
                "destination": int(selected.destination_floor),
                "selected_elevator": f"E{int(selected.candidate_elevator) + 1}",
                "selected_realized_time_s": float(selected.realized_total_trip_time),
                "hindsight_best_elevator": f"E{int(best.candidate_elevator) + 1}",
                "hindsight_best_time_s": float(best.realized_total_trip_time),
                "content_hash": actual_hash,
                "video": video_path.name,
                "snapshot": snapshot_path.name,
            }
        )

    manifest = pd.DataFrame(manifest_rows)
    manifest.to_csv(args.output_dir / "MANIFEST.csv", index=False)
    table_lines = [
        "| Scene | Representative case | Trip | Ours | Realized time | Hindsight best |",
        "|---:|---|---|---:|---:|---:|",
    ]
    for row in manifest_rows:
        table_lines.append(
            "| {scenario_id} | {case} | F{origin}→F{destination} | "
            "{selected_elevator} | {selected_time} | {best_elevator}, {best_time} |".format(
                **row,
                selected_time=fmt_time(float(row["selected_realized_time_s"])),
                best_elevator=row["hindsight_best_elevator"],
                best_time=fmt_time(float(row["hindsight_best_time_s"])),
            )
        )
    readme = "\n".join(
        [
            "# Representative replays from the 350-scene experiment",
            "",
            "Only five representative fixed-layout cases are rendered; this folder "
            "is not a video dump of all 350 scenes. Each physical scene is reconstructed "
            "from the original deterministic generator and checked against the stored "
            "content hash before rendering.",
            "",
            "The qualitative replay uses the representative full-data weight vector "
            "`(0.15, 0.40, 0.45)`, selected in 8/10 resampling repeats. Published "
            "aggregate values remain those calculated over all repeated held-out tests.",
            "",
            *table_lines,
            "",
            "Each case contains an MP4 replay, a boarding-time PNG snapshot, a small "
            "HTML player, and JSON metadata. `MANIFEST.csv` provides a machine-readable "
            "index.",
            "",
        ]
    )
    (args.output_dir / "README.md").write_text(readme, encoding="utf-8")
    print(manifest.to_string(index=False))
    print(f"Wrote representative replays to {args.output_dir}")


if __name__ == "__main__":
    main()

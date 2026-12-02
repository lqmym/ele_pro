#!/usr/bin/env python3
"""Compose two representative simulator snapshots for the paper."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent
REPLAY_DIR = (
    ROOT
    / "queue_canonical_generalization_350_v1"
    / "representative_replays"
)
OUTPUTS = (
    ROOT / "paper_figures",
    ROOT / "iros_latex_template_2026" / "overleaf_ready" / "figures",
)
CASES = (
    (
        "scenario_0230_ours_three_term_snapshot.png",
        "(a) Direction-context success\n"
        "E3: 58.15 s; nearest-door E2: 219.65 s",
    ),
    (
        "scenario_0120_ours_three_term_snapshot.png",
        "(b) Hidden-future failure\n"
        "E2: 203.40 s; hindsight E1: 30.40 s",
    ),
)


def main() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "mathtext.fontset": "dejavusans",
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )
    figure, axes = plt.subplots(1, 2, figsize=(7.16, 2.35))
    for axis, (filename, title) in zip(axes, CASES):
        image = plt.imread(REPLAY_DIR / filename)
        # The manuscript comparison concerns lobby-door selection.  Keep the
        # lobby and shaft panels, while the full three-panel trajectory
        # (including the cabin) remains available in the MP4 supplement.
        height, width = image.shape[:2]
        cropped = image[int(0.065 * height) :, : int(0.690 * width)]
        axis.imshow(cropped)
        axis.set_title(title, fontsize=7.0, fontweight="bold", loc="left", pad=3)
        axis.axis("off")
    figure.subplots_adjust(left=0.008, right=0.992, top=0.86, bottom=0.01, wspace=0.035)
    for output_dir in OUTPUTS:
        output_dir.mkdir(parents=True, exist_ok=True)
        for extension in ("png", "pdf"):
            kwargs = {"dpi": 400} if extension == "png" else {}
            figure.savefig(
                output_dir / f"qualitative_case_studies.{extension}",
                bbox_inches="tight",
                **kwargs,
            )
    plt.close(figure)


if __name__ == "__main__":
    main()

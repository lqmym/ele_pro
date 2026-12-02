#!/usr/bin/env python3
"""Validate the M3 manuscript/assets and package only referenced figures."""
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

import pandas as pd

ROOT = Path(__file__).resolve().parent
PAPER = ROOT / "iros_latex_template_2026" / "overleaf_ready"
SOURCE = ROOT / "manufacturer_all_source_model_comparison_v1"
EFFICIENCY = ROOT / "manufacturer_m3_data_efficiency_results_v1"


def decimal3(value):
    return str(Decimal(str(value)).quantize(Decimal(".001"), rounding=ROUND_HALF_UP))


def main():
    text = (PAPER / "root.tex").read_text()
    bibliography = (PAPER / "references.bib").read_text()
    figures = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", text)
    labels = re.findall(r"\\label\{([^}]+)\}", text)
    references = re.findall(r"\\(?:eqref|ref)\{([^}]+)\}", text)
    keys = set(re.findall(r"@\w+\s*\{\s*([^,]+),", bibliography))
    citations = {key for block in re.findall(r"\\cite\{([^}]+)\}", text) for key in block.split(",")}
    assert len(labels) == len(set(labels))
    assert set(references) <= set(labels)
    assert citations <= keys
    assert all((PAPER / figure).is_file() for figure in figures)
    stale = ["76.913", "77.223", "76.912", "4.741", "4.955", "5.008", "23.264", "25.377",
             "figures/lobby_policy_comparison.pdf", "figures/lobby_term_ablation.pdf",
             "figures/qualitative_case_studies.pdf", "figures/data_efficiency.pdf"]
    assert all(value not in text for value in stale)
    assert "3.0226" in text and "post-hoc" in text
    assert "150 independent physical conditions" in text
    assert "60 new physical conditions" in text
    assert "modal $(0.20,0.10,0.70)$" in text
    summary = pd.read_csv(SOURCE / "summary.csv")
    effect = pd.read_csv(SOURCE / "paired_comparisons.csv")
    tested = []
    core = ["ours_three_term", "rf_terms", "rf_observable", "ridge_observable",
            "gradient_boosting_observable", "mlp_observable", "pairwise_ltr_observable"]
    policies = core + ["context_only", "occupancy_only", "movement_only",
                       "nearest_car", "minimax", "random_50", "oracle"]
    ablations = ["ours_three_term", "without_movement", "without_occupancy",
                 "without_context", "movement_only", "occupancy_only", "context_only"]
    for scope, figure, methods in [("same_layout", "lobby_policy_m3", policies),
                          ("same_count_unseen_spacing", "lobby_transfer_m3", policies),
                          ("same_layout", "lobby_ablation_m3", ablations)]:
        figure_text = subprocess.check_output(["pdftotext", str(PAPER/"figures"/f"{figure}.pdf"), "-"], text=True)
        for key in methods:
            for metric in ["trip_time", "social_exposure"]:
                row = summary[(summary.source == "M3") & (summary.scope == scope) &
                              (summary.method_key == key) & (summary.metric == metric)].iloc[0]
                printed = decimal3(row["mean"])
                assert printed in figure_text, (scope, key, metric, printed)
                tested.append(dict(scope=scope, method=key, metric=metric, mean=float(row["mean"]), printed=printed))
    for key in ["without_movement", "without_occupancy", "without_context", "random_50"]:
        row = effect[(effect.source == "M3") & (effect.scope == "same_layout") &
                     (effect.method_key == key) & (effect.metric == "trip_time")].iloc[0]
        assert decimal3(row.comparator_minus_ours) in text
    curve = pd.read_csv(EFFICIENCY/"summary.csv")
    for value in curve[(curve.scope == "same_layout") & (curve.metric == "trip_time") &
                       (curve.method_key == "ours_three_term")]["mean"]:
        assert decimal3(value) in text
    filenames = ["root.tex", "references.bib", "ieeeconf.cls", "IEEEtran.bst", "README.md"]
    for figure in figures:
        path = Path(figure)
        for extension in (".pdf", ".png", ".svg"):
            filename = str(path.with_suffix(extension))
            if (PAPER / filename).is_file():
                filenames.append(filename)
    filenames.extend(str(path.relative_to(PAPER)) for path in (PAPER/"figures").glob("m3_*"))
    archive = PAPER.parent / "IROS_PaperPlaza_Overleaf_M3.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as writer:
        for filename in sorted(set(filenames)):
            writer.write(PAPER/filename, filename)
    with zipfile.ZipFile(archive) as reader:
        assert reader.testzip() is None
        assert reader.read("root.tex").decode() == text
        assert all(figure in reader.namelist() for figure in figures)
    audit = dict(source="M3", door_pitch_m=3.0226, primary_source_training_pool=150,
        train_per_repeat=120, repeats=10, independent_same_layout_test_conditions=60,
        spacing_transfer_targets=[1.8,1.95,2.25,2.3876,2.6924],
        post_hoc_source_qualification=True, stale_lobby_values_and_figures_removed_from_tex=True,
        old_figures_not_deleted=True, station_results_unchanged=True,
        figure_count=len(figures), bibliography_citations=len(citations), checked_plot_means=tested,
        missing_references=[], missing_figures=[], missing_citations=[],
        root_sha256=hashlib.sha256((PAPER/"root.tex").read_bytes()).hexdigest(),
        archive=str(archive.relative_to(ROOT)))
    (PAPER.parent/"m3_manuscript_audit.json").write_text(json.dumps(audit,indent=2), encoding="utf-8")
    print(f"Validated {len(tested)} plotted means, references, source counts, ablation deltas and curve values.")
    print(f"Packaged {len(set(filenames))} files: {archive}")


if __name__ == "__main__":
    main()

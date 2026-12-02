# Overleaf upload instructions

1. In Overleaf, select **New Project → Upload Project**.
2. Upload `IROS_PaperPlaza_Overleaf_Observable60.zip` from the parent folder for
   the updated six-input lobby comparison. All older archives are retained.
3. Confirm that `root.tex` is the main document.
4. Select pdfLaTeX as the compiler.
5. Replace the starter title and anonymous author block before submission.
   Complete the planned real-robot study before reporting any hardware outcome.
6. Keep the `letterpaper`, `10 pt`, `conference`, and `\overrideIEEEmargins` settings unless the target IROS author instructions explicitly say otherwise.

`root.tex` is the single manuscript source built on the official PaperPlaza
class. Introduction, Related Work, Method, Experimental Setup, Results,
Discussion, and Conclusion are written directly in this file rather than
included from separate section files. `references.bib` contains the cited
records.

The current lobby results use the manufacturer-derived 3.0226 m M3 source
layout. Its 150-condition training pool supplies ten stratified 120-condition
subsets, evaluated on the original 60 fixed independent test conditions. The
six learning baselines are refitted using only current floor, target floor,
candidate-door distance, visible queue count, car floor, and car direction.
Ours is unchanged and the counterfactual physical outcomes are reused, not
newly simulated. M3 and the input protocol were chosen retrospectively and
the comparison is exploratory. The additional 120-condition result is
disclosed in the limitations, not silently replaced by the favorable set.

The figures referenced by `root.tex` are:
`system_framework`, `lobby_geometry_m3`, `lobby_policy_observables`,
`lobby_ablation_observables`, `cabin_model_comparison`,
and `cabin_term_ablation`. Model/policy comparisons and
formula ablations are deliberately shown in separate figures. The earlier
complete, paired-effect, and all-strategy social-exposure figures remain in
`figures/` as archived assets and have not been overwritten or deleted. PDF
files are used by LaTeX; PNG copies are included for quick inspection.

Five older-layout representative MP4 replays remain outside the Overleaf
archive in
`queue_canonical_generalization_350_v1/representative_replays/`. They are
archived qualitative artifacts, not M3 evidence or inputs to the new statistics.
The old qualitative-case figure is retained locally but no longer cited in
the M3 manuscript. Cabin evaluation text and figures are unchanged by this
lobby-results replacement.

New lobby figures and resident-model timings can be regenerated with
`prepare_queue_observables_paper.py` from the project root. The numerical
source is `formula_observation_baseline_results_v1/queue_historical_60_*`;
the manuscript asset snapshot, timings, and hardware/software metadata are
in `paper_queue_observables_results_v1`. Figure whiskers use 20,000
matched-condition bootstrap draws and plot comparator minus Ours; each numeric
column gives absolute means. Paired Wilcoxon p-values use per-metric Holm
correction. The old spacing-transfer and data-efficiency figures remain on
disk but are no longer cited as results of the current six-input models.
Cabin text, data, and figures are unchanged by this update, as requested.

After editing, run `python prepare_queue_observables_paper.py --package-only`
to check cross-references and package the current root plus referenced assets.
`official_root.tex` and `official_example.pdf` are the untouched official example source and output.

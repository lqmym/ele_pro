# Representative replays from the 350-scene experiment

Only five representative fixed-layout cases are rendered; this folder is not a video dump of all 350 scenes. Each physical scene is reconstructed from the original deterministic generator and checked against the stored content hash before rendering.

The qualitative replay uses the representative full-data weight vector `(0.15, 0.40, 0.45)`, selected in 8/10 resampling repeats. Published aggregate values remain those calculated over all repeated held-out tests.

| Scene | Representative case | Trip | Ours | Realized time | Hindsight best |
|---:|---|---|---:|---:|---:|
| 250 | Low load: nearest-door conflict | F6→F1 | E3 | 85.15 s | E3, 85.15 s |
| 184 | Low load: shortest-queue conflict | F3→F8 | E2 | 38.65 s | E2, 38.65 s |
| 230 | Medium load: direction-context conflict | F7→F11 | E3 | 58.15 s | E3, 58.15 s |
| 214 | High load: long-tail case | F8→F4 | E2 | 204.65 s | E2, 204.65 s |
| 120 | High load: hidden-future failure | F2→F4 | E2 | 203.40 s | E1, 30.40 s |

Each case contains an MP4 replay, a boarding-time PNG snapshot, a small HTML player, and JSON metadata. `MANIFEST.csv` provides a machine-readable index.

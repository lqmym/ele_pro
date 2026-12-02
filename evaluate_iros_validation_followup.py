#!/usr/bin/env python3
"""Retuned ablations, one standard ranker, and new frozen-policy confirmation.

Earlier outcomes and model files are read-only. All extra fits use the archived
training folds. New queue labels are generated only after models are saved.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import sys
import warnings

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "iros_validation_followup_v1"
sys.path.insert(0, str(OUTPUT / "dependencies"))

import joblib
import lightgbm
from lightgbm import LGBMRanker
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import rankdata, wilcoxon
from sklearn.model_selection import StratifiedKFold
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import TTestPower

import evaluate_station_repeated_group_cv as station
import compare_all_training_layout_models as comparison

search = comparison.search
canonical, sim, learning = search.canonical, search.sim, station.learning
SEED = 20261104
QUEUE_CASES = 120
REPEATS = 10
LABELS = {
    **comparison.LABELS, **station.LABELS,
    "lambdamart": "LambdaMART",
    "ours_three_term": "Ours",
    "pairwise_ltr_observable": "Linear pairwise ranker",
    "pairwise_ltr": "Linear pairwise ranker",
    "rf_terms": "RF (three terms)", "rf_observable": "RF (observables)",
    "ridge_observable": "Ridge", "gradient_boosting_observable": "GBDT",
    "mlp_observable": "MLP", "random_50": "Random (50 seeds)",
    "oracle": "Oracle", "nearest_car": "Nearest car", "minimax": "Minimax",
}
for i in range(3):
    LABELS[f"retuned_without_t{i+1}"] = f"w/o T{i+1} (retuned)"
    LABELS[f"free_without_t{i+1}"] = f"w/o T{i+1} (free boundary)"

RANKER_GRID = [dict(num_leaves=3, min_child_samples=5),
               dict(num_leaves=7, min_child_samples=5),
               dict(num_leaves=7, min_child_samples=10)]


def dump_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                               default=lambda x: x.item() if isinstance(x, np.generic) else str(x)),
                    encoding="utf-8")


def pair_weights(missing, steps, free=False):
    active = [i for i in range(3) if i != missing]
    start = 0 if free else round(.10*steps)
    values = []
    for first in range(start, steps-start+1):
        w = np.zeros(3)
        w[active] = [first/steps, 1-first/steps]
        values.append(w)
    return np.asarray(values)


def fit_ranker(train, features, target, params, seed, queue=False):
    ordered = train.sort_values(["scenario_id"]).copy()
    # Ordinal relevance grades: higher means preferred / faster. Equal labels
    # receive equal grades. Linear gains avoid an exponential grade assumption.
    ordered["_grade"] = ordered.groupby("scenario_id")[target].transform(
        lambda y: rankdata(-y if queue else y, method="dense")-1).astype(int)
    maximum = max(1, int(ordered._grade.max()))
    model = LGBMRanker(objective="lambdarank", n_estimators=100,
        learning_rate=.05, reg_lambda=1., label_gain=list(range(maximum+1)),
        n_jobs=1, verbosity=-1, random_state=int(seed % (2**32-1)), **params)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        model.fit(ordered[features], ordered._grade,
                  group=ordered.groupby("scenario_id", sort=False).size().to_numpy())
    return model


def search_station_pair(train, missing, free):
    candidates = pair_weights(missing, 40, free)
    ndcg = np.zeros(len(candidates)); regret = np.zeros(len(candidates))
    for _, group in train.groupby("scenario_id", sort=False):
        rel = group.survey_share.to_numpy(float)
        values = group[station.TERMS].to_numpy(float) @ candidates.T
        cutoff = min(3, len(group))
        ideal = (np.sort(rel)[::-1][:cutoff]/np.log2(np.arange(2, cutoff+2))).sum()
        for index in range(len(candidates)):
            ndcg[index] += learning.expected_dcg_with_ties(rel, values[:, index], cutoff)/ideal
            tied = np.isclose(values[:, index], values[:, index].max(), atol=1e-10, rtol=1e-10)
            regret[index] += rel.max()-rel[tied].mean()
    neutral = np.ones(3)/2; neutral[missing] = 0
    best = min(range(len(candidates)), key=lambda i: (
        -ndcg[i], regret[i], ((candidates[i]-neutral)**2).sum(), tuple(candidates[i])))
    return candidates[best]


def station_job(task):
    repeat, fold = task
    path = OUTPUT/"station_folds"/f"repeat_{repeat:02d}_fold_{fold}.csv"
    if path.exists():
        return repeat, fold
    settings = json.loads((station.OUTPUT/"folds"/f"repeat_{repeat:02d}_fold_{fold}.json").read_text())
    frame = pd.read_csv(station.SOURCE)
    train = frame[frame.geometry_group.isin(settings["train_groups"])].copy()
    test = frame[frame.geometry_group.isin(settings["test_groups"])].copy()
    assert set(train.geometry_group).isdisjoint(test.geometry_group)
    records, fitted = [], {}
    for free in (False, True):
        for missing in range(3):
            key = f"{'free' if free else 'retuned'}_without_t{missing+1}"
            weights = search_station_pair(train, missing, free)
            fitted[key] = weights.tolist()
            metrics = learning.station_scenario_metrics(test, test[station.TERMS].to_numpy(float)@weights)
            metrics["method_key"] = key
            records.append(metrics)
    seed = station.SEED+repeat*1000+fold*100
    splits = list(station.geometry_splits(train, 3, seed+1))
    trials = []
    for index, params in enumerate(RANKER_GRID):
        evaluations = []
        for inner, (train_groups, val_groups) in enumerate(splits):
            fit = train[train.geometry_group.isin(train_groups)]
            val = train[train.geometry_group.isin(val_groups)]
            model = fit_ranker(fit, learning.STATION_FEATURES, "survey_share", params, seed+inner)
            evaluations.append(learning.station_scenario_metrics(val, model.predict(val[learning.STATION_FEATURES])))
        score = pd.concat(evaluations)
        trials.append(dict(index=index, ndcg=float(score.ndcg_at_3.mean()), regret=float(score.choice_regret.mean())))
    best = min(trials, key=lambda row: (-row["ndcg"], row["regret"], row["index"]))
    model = fit_ranker(train, learning.STATION_FEATURES, "survey_share", RANKER_GRID[best["index"]], seed+50)
    metrics = learning.station_scenario_metrics(test, model.predict(test[learning.STATION_FEATURES]))
    metrics["method_key"] = "lambdamart"
    records.append(metrics)
    result = pd.concat(records, ignore_index=True)
    result["repeat"], result["outer_fold"] = repeat, fold
    result.to_csv(path, index=False)
    dump_json(path.with_suffix(".json"), dict(weights=fitted, ranker_trials=trials,
        selected_ranker_params=RANKER_GRID[best["index"]], train_groups=settings["train_groups"],
        test_groups=settings["test_groups"]))
    return repeat, fold


def search_queue_pair(train, missing, free):
    candidates = pair_weights(missing, 20, free)
    terms = train[search.TERM_COLUMNS].to_numpy(float).reshape(-1, 3, 3)
    scores = np.einsum("nck,gk->ngc", terms, candidates)
    tied = np.isclose(scores, scores.min(axis=2, keepdims=True), atol=1e-10, rtol=1e-10)
    priorities = search.tie_priorities(train.matched_case.to_numpy()[::3], 3, "ours_three_term")
    chosen = np.where(tied, priorities[:, None, :], 100).argmin(axis=2)
    index = np.arange(len(terms))[:, None]
    times = train.realized_total_trip_time.to_numpy(float).reshape(-1, 3)[index, chosen].mean(axis=0)
    exposure = train.realized_social_exposure.to_numpy(float).reshape(-1, 3)[index, chosen].mean(axis=0)
    neutral = np.ones(3)/2; neutral[missing] = 0
    best = min(range(len(candidates)), key=lambda i: (
        times[i], exposure[i], ((candidates[i]-neutral)**2).sum(), tuple(candidates[i])))
    return candidates[best]


def queue_fit_job(repeat):
    path = OUTPUT/"queue_models"/f"repeat_{repeat:02d}.joblib"
    if path.exists():
        return repeat
    original = joblib.load(comparison.OUTPUT/"models"/f"M3_repeat_{repeat:02d}.joblib")
    bank = pd.read_csv(search.OUTPUT/"counterfactual_bank.csv")
    train = bank[(bank.split=="training_pool") & (bank.profile=="M3") &
                 bank.matched_case.isin(original["training_matched_cases"])].copy()
    train = train.sort_values(["scenario_id", "candidate_elevator"]).reset_index(drop=True)
    weights = {}
    for free in (False, True):
        for missing in range(3):
            key = f"{'free' if free else 'retuned'}_without_t{missing+1}"
            weights[key] = search_queue_pair(train, missing, free)
    meta = train.drop_duplicates("scenario_id")
    strata = meta.load_level+"_"+meta.robot_direction.astype(str)
    splits = list(StratifiedKFold(n_splits=3, shuffle=True, random_state=SEED+repeat).split(meta, strata))
    trials = []
    for index, params in enumerate(RANKER_GRID):
        selected = []
        for inner, (tr, va) in enumerate(splits):
            fit = train[train.scenario_id.isin(meta.iloc[tr].scenario_id)]
            val = train[train.scenario_id.isin(meta.iloc[va].scenario_id)].reset_index(drop=True)
            model = fit_ranker(fit, canonical.OBSERVABLE_FEATURES, "realized_total_trip_time", params,
                               SEED+repeat*100+inner, queue=True)
            chosen = search.select(val, model.predict(val[canonical.OBSERVABLE_FEATURES]), "lambdamart", False)
            selected.append(chosen)
        evaluations = pd.concat(selected)
        trials.append(dict(index=index, time=float(evaluations.realized_total_trip_time.mean()),
                           exposure=float(evaluations.realized_social_exposure.mean())))
    best = min(trials, key=lambda row: (row["time"], row["exposure"], row["index"]))
    model = fit_ranker(train, canonical.OBSERVABLE_FEATURES, "realized_total_trip_time",
                       RANKER_GRID[best["index"]], SEED+repeat*100+50, queue=True)
    joblib.dump(dict(original=original, ablation_weights=weights, lambdamart=model), path)
    dump_json(path.with_suffix(".json"), dict(original_weights=original["weights"].tolist(),
        training_matched_cases=original["training_matched_cases"], ablation_weights={k:v.tolist() for k,v in weights.items()},
        ranker_trials=trials, selected_ranker_params=RANKER_GRID[best["index"]]))
    return repeat


def new_queue_tasks():
    rng = np.random.default_rng(SEED)
    origins = canonical.balanced_cycles(list(range(2, 12)), QUEUE_CASES, rng)
    middle = iter(canonical.balanced_cycles([-1, 1], sum(o not in (2, 11) for o in origins), rng))
    directions = [1 if o==2 else -1 if o==11 else next(middle) for o in origins]
    # Exactly 40/40/20 percent load and 50/50 direction within every load.
    loads = [None]*QUEUE_CASES
    for direction in (-1, 1):
        indices = [i for i,d in enumerate(directions) if d==direction]
        local = ["low"]*24+["medium"]*24+["high"]*12
        rng.shuffle(local)
        for i, load in zip(indices, local):
            loads[i] = load
    traffic = canonical.balanced_cycles(["balanced", "balanced", "up_peak", "down_peak"], QUEUE_CASES, rng)
    compatible = canonical.balanced_cycles(list(range(8)), QUEUE_CASES, rng)
    moving = canonical.balanced_cycles(list(range(1, 8)), QUEUE_CASES, rng)
    tasks, design_rows = [], []
    for case in range(QUEUE_CASES):
        config = replace(sim.SimulationConfig(), floors=12, elevator_count=3,
                         door_center_spacing=3.0226, robot_origin_floor=int(origins[case]), robots_per_scenario=1)
        design = sim.ScenarioDesign(loads[case], directions[case], traffic[case], compatible[case], moving[case])
        # A new, fixed seed namespace; no selection or retries based on outcomes.
        scene = sim.generate_scenario(9100000+case, SEED*100000+case, config, design)
        tasks.append((scene, config))
        design_rows.append(dict(scenario_id=scene.scenario_id, seed=scene.seed, origin=scene.robot_origin,
            destination=scene.robot_destination, load_level=loads[case], robot_direction=directions[case],
            traffic_regime=traffic[case], compatibility_mask=compatible[case], moving_mask=moving[case]))
    return tasks, pd.DataFrame(design_rows)


def queue_scene_job(task):
    scene, config = task
    path = OUTPUT/"queue_scenes"/f"scene_{scene.scenario_id}.csv"
    if not path.exists():
        rows = canonical.candidate_rows(task)
        for row in rows:
            row.update(matched_case=scene.scenario_id, layout_key="M3_3cars", profile="M3", split="confirmation")
        pd.DataFrame(rows).drop(columns=["scenario_content_hash"], errors="ignore").to_csv(path, index=False)
    return scene.scenario_id


def queue_inference(bank):
    records = []
    for repeat in range(REPEATS):
        bundle = joblib.load(OUTPUT/"queue_models"/f"repeat_{repeat:02d}.joblib")
        old = bundle["original"]; w = np.asarray(old["weights"])
        terms = bank[canonical.TERM_FEATURES].to_numpy(float)
        scores = dict(ours_three_term=terms@w, without_movement=terms@(w*[0,1,1]),
            without_occupancy=terms@(w*[1,0,1]), without_context=terms@(w*[1,1,0]),
            movement_only=terms[:,0], occupancy_only=terms[:,1], context_only=terms[:,2],
            minimax=terms.max(axis=1), nearest_car=bank.car_floor_distance_norm.to_numpy(float),
            oracle=bank.realized_total_trip_time.to_numpy(float))
        scores.update({key:terms@weight for key,weight in bundle["ablation_weights"].items()})
        scores.update({key:search.model_prediction(model, key, bank) for key,model in old["models"].items()})
        scores["lambdamart"] = bundle["lambdamart"].predict(bank[canonical.OBSERVABLE_FEATURES])
        for key,score in scores.items():
            minimize = key not in ("pairwise_ltr_observable", "lambdamart")
            tie_key = "ours_three_term" if key.startswith(("retuned_", "free_")) else key
            chosen = search.select(bank, score, tie_key, minimize)
            record = search.record("M3", repeat, key, chosen)
            record["completed"] = chosen.completed.to_numpy()
            records.append(record)
    # Keep the previously requested 50-seed random baseline, not a lucky run.
    random_parts = []
    for _, group in bank.groupby("scenario_id", sort=False):
        group = group.sort_values("candidate_elevator")
        picks = [np.random.default_rng(SEED+seed*100000+int(group.scenario_id.iloc[0])).integers(0,3)
                 for seed in range(50)]
        selected = group.iloc[picks]
        random_parts.append(dict(scenario_id=group.scenario_id.iloc[0], matched_case=group.matched_case.iloc[0],
            layout_key="M3_3cars", profile="M3", elevator_count=3, split="confirmation", source="M3",
            trip_time=selected.realized_total_trip_time.mean(), social_exposure=selected.realized_social_exposure.mean(),
            completed=selected.completed.mean(), method_key="random_50"))
    for repeat in range(REPEATS):
        part = pd.DataFrame(random_parts); part["repeat"] = repeat; records.append(part)
    return pd.concat(records, ignore_index=True)


def summarize(rows, metrics, cluster):
    by_cluster = rows.groupby(["method_key", cluster])[metrics].mean()
    ours_key = "ours" if "ours" in rows.method_key.unique() else "ours_three_term"
    ours = by_cluster.loc[ours_key].sort_index()
    rng = np.random.default_rng(SEED)
    draws = rng.integers(0, len(ours), size=(20000, len(ours)))
    summary, pairs = [], []
    for key in rows.method_key.unique():
        local = by_cluster.loc[key].reindex(ours.index)
        for metric in metrics:
            values = local[metric].to_numpy(float)
            low, high = np.quantile(values[draws].mean(axis=1), [.025,.975])
            summary.append(dict(method_key=key, method=LABELS.get(key,key), metric=metric,
                mean=values.mean(), ci_low=low, ci_high=high, independent_clusters=len(values)))
            if key != ours_key:
                difference = ours[metric].to_numpy(float)-values
                low, high = np.quantile(difference[draws].mean(axis=1), [.025,.975])
                if np.allclose(difference,0): p=1.
                else:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", UserWarning)
                        p=float(wilcoxon(difference, method="approx").pvalue)
                pairs.append(dict(method_key=key, method=LABELS.get(key,key), metric=metric,
                    ours_minus_comparator=difference.mean(), ci_low=low, ci_high=high, wilcoxon_p=p))
    paired = pd.DataFrame(pairs)
    paired["holm_p_all_comparators"] = paired.groupby("metric").wilcoxon_p.transform(
        lambda p: multipletests(p.to_numpy(), method="holm")[1])
    return pd.DataFrame(summary), paired


def draw_plot(summary, keys, metrics, axis_labels, name):
    plt.rcParams.update({"font.size":8,"axes.spines.top":False,"axes.spines.right":False,
                         "pdf.fonttype":42,"ps.fonttype":42})
    ours_key = "ours" if "ours" in keys else "ours_three_term"
    fig, axes = plt.subplots(1,2,figsize=(7.16,max(2.65,len(keys)*.23+.8)),sharey=True)
    for ax,metric,label in zip(axes,metrics,axis_labels):
        indexed=summary[summary.metric==metric].set_index("method_key")
        for y,key in enumerate(keys):
            row=indexed.loc[key]
            color="#B77C77" if key==ours_key else "#87A6B7"
            ax.errorbar(row["mean"],y,xerr=[[max(0,row["mean"]-row.ci_low)],[max(0,row.ci_high-row["mean"])]],
                        fmt="o",color=color,markersize=3.4,elinewidth=.85,capsize=2)
            ax.text(1.02,y,f'{row["mean"]:.3f}' if metric!="trip_time" else f'{row["mean"]:.2f}',
                    transform=ax.get_yaxis_transform(),va="center",fontsize=7)
        ax.set_xlabel(label);ax.grid(axis="x",alpha=.18);ax.margins(x=.08)
    axes[0].set_yticks(range(len(keys)),[LABELS.get(k,k) for k in keys]);axes[0].invert_yaxis()
    fig.tight_layout(w_pad=3.)
    for extension in ("pdf","png"):
        fig.savefig(OUTPUT/"figures"/f"{name}.{extension}",dpi=350,bbox_inches="tight")
    plt.close(fig)


def audit_questionnaire():
    records=[]
    for path in (ROOT/"data_process/process_surver.py",ROOT/"data_process/process_survey_high.py"):
        tree=ast.parse(path.read_text())
        node=next(n for n in tree.body if isinstance(n,ast.Assign) and
            any(isinstance(t,ast.Name) and t.id=="VOTE_RESULTS" for t in n.targets))
        votes=ast.literal_eval(node.value)
        records.extend(dict(source=path.name,question=question,votes=sum(counts.values()))
                       for question,counts in votes.items())
    pd.DataFrame(records).to_csv(OUTPUT/"questionnaire_vote_counts.csv",index=False)
    power=[]
    for effect in (.5,.3):
        power.append(dict(standardized_paired_effect=effect,alpha=.05,power=.8,
                          required_participants=int(np.ceil(TTestPower().solve_power(effect_size=effect,
                          alpha=.05,power=.8,alternative="two-sided")))))
    pd.DataFrame(power).to_csv(OUTPUT/"sample_size_illustration.csv",index=False)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    for name in ("station_folds","queue_models","queue_scenes","figures"):
        (OUTPUT/name).mkdir(parents=True,exist_ok=True)
    protocol=OUTPUT/"protocol.json"
    if not protocol.exists():
        dump_json(protocol,dict(seed=SEED,queue_cases=QUEUE_CASES,source="M3",pitch=3.0226,
            queue_model_repeats=10,queue_original_models="manufacturer_all_source_model_comparison_v1/models",
            queue_case_mix=dict(low=48,medium=48,high=24,up=60,down=60),
            station_outer_repeats=10,station_outer_folds=5,station_group="geometry_group",
            pair_grid_steps=dict(station=.025,queue=.05),retained_weight_minimum=.10,
            free_boundary_pairs=True,lambdamart_grid=RANKER_GRID,lightgbm_version=lightgbm.__version__,
            new_queue_labels_used_for_training=False,primary_metrics=dict(queue="trip_time",station="ndcg_at_3"),
            hashes_or_smoke_tests=False))
    audit_questionnaire()
    # Fit all extra models before generating or opening any confirmation labels.
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        jobs={executor.submit(station_job,(r,f)):f"station {r}/{f}" for r in range(REPEATS) for f in range(5)}
        jobs.update({executor.submit(queue_fit_job,r):f"queue training {r}" for r in range(REPEATS)})
        for index,future in enumerate(as_completed(jobs),1):
            future.result();print(f"Fits {index}/{len(jobs)}: {jobs[future]}",flush=True)
    old=pd.read_csv(station.OUTPUT/"out_of_fold_metrics.csv")
    new=pd.concat([pd.read_csv(path) for path in sorted((OUTPUT/"station_folds").glob("*.csv"))],ignore_index=True)
    station_rows=pd.concat([old,new],ignore_index=True)
    station_rows.to_csv(OUTPUT/"station_out_of_fold_metrics.csv",index=False)
    station_summary,station_pairs=summarize(station_rows,station.METRICS,"geometry_group")
    station_summary.to_csv(OUTPUT/"station_summary.csv",index=False)
    station_pairs.to_csv(OUTPUT/"station_paired_comparisons.csv",index=False)
    print("Station summary saved; all queue models frozen. Generating confirmation scenes.",flush=True)
    tasks,design=new_queue_tasks();design.to_csv(OUTPUT/"queue_scenario_design.csv",index=False)
    dump_json(OUTPUT/"simulation_parameters.json",asdict(tasks[0][1]))
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for index,_ in enumerate(executor.map(queue_scene_job,tasks,chunksize=1),1):
            if index%10==0:print(f"Confirmation scenes {index}/{QUEUE_CASES}",flush=True)
    bank=pd.concat([pd.read_csv(OUTPUT/"queue_scenes"/f"scene_{task[0].scenario_id}.csv") for task in tasks],ignore_index=True)
    bank=bank.sort_values(["scenario_id","candidate_elevator"]).reset_index(drop=True)
    bank.to_csv(OUTPUT/"queue_confirmation_bank.csv",index=False)
    rows=queue_inference(bank);rows.to_csv(OUTPUT/"queue_outcomes.csv",index=False)
    summary,paired=summarize(rows,["trip_time","social_exposure","completed"],"matched_case")
    summary.to_csv(OUTPUT/"queue_summary.csv",index=False)
    paired.to_csv(OUTPUT/"queue_paired_comparisons.csv",index=False)
    station_policy=["ours","pairwise_ltr","lambdamart","hist_gradient_boosting","random_forest","mlp","ridge","equal_weights","random_expected"]
    station_ablation=["ours",*[f"retuned_without_t{i}" for i in range(1,4)],*[f"free_without_t{i}" for i in range(1,4)],"movement_only","occupancy_only","context_only"]
    queue_policy=["ours_three_term",*search.geometry.LEARNED,"lambdamart","movement_only","occupancy_only","context_only","minimax","nearest_car","random_50","oracle"]
    queue_ablation=["ours_three_term",*[f"retuned_without_t{i}" for i in range(1,4)],*[f"free_without_t{i}" for i in range(1,4)],"movement_only","occupancy_only","context_only"]
    draw_plot(station_summary,station_policy,["ndcg_at_3","top1_accuracy"],["NDCG@3","Top-1 accuracy"],"station_policy_comparison")
    draw_plot(station_summary,station_ablation,["ndcg_at_3","top1_accuracy"],["NDCG@3","Top-1 accuracy"],"station_retuned_ablation")
    draw_plot(summary,queue_policy,["trip_time","social_exposure"],["Trip time (s)","Social exposure"],"queue_policy_comparison")
    draw_plot(summary,queue_ablation,["trip_time","social_exposure"],["Trip time (s)","Social exposure"],"queue_retuned_ablation")
    print("Complete. Original results, figures, and paper files were not modified.",flush=True)


if __name__=="__main__":
    main()

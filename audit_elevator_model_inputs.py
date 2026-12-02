#!/usr/bin/env python3
"""Inventory archived fitted models without fitting or changing them."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd

import evaluate_learning_baselines as learning
import evaluate_queue_canonical_generalization as canonical

ROOT=Path(__file__).resolve().parent
OUTPUT=ROOT/"iros_validation_followup_v1"
sys.path.insert(0,str(OUTPUT/"dependencies"))


def scalar(value):
    if isinstance(value,np.generic):return value.item()
    if isinstance(value,np.ndarray):return value.tolist()
    raise TypeError(type(value).__name__)


def main():
    OUTPUT.mkdir(exist_ok=True)
    records=[]
    for repeat in range(10):
        bundle=joblib.load(ROOT/"manufacturer_all_source_model_comparison_v1/models"/f"M3_repeat_{repeat:02d}.joblib")
        records.append(dict(scene="queue",method="ours_three_term",repeat=repeat,input_features=3,
                            stored_coefficients=3,independent_weight_degrees=2))
        for key,model in bundle["models"].items():
            estimator=model.regressor_ if hasattr(model,"regressor_") else model
            if hasattr(estimator,"named_steps"):estimator=estimator.named_steps["model"]
            row=dict(scene="queue",method=key,repeat=repeat,estimator=type(estimator).__name__,
                     input_features=estimator.n_features_in_)
            if hasattr(estimator,"coefs_"):
                row["stored_coefficients"]=sum(a.size for a in estimator.coefs_+estimator.intercepts_)
            elif hasattr(estimator,"coef_"):
                row["stored_coefficients"]=estimator.coef_.size+np.asarray(estimator.intercept_).size
            if hasattr(estimator,"estimators_"):
                trees=estimator.estimators_
                row.update(trees=len(trees),nodes=sum(t.tree_.node_count for t in trees),
                           leaves=sum(t.tree_.n_leaves for t in trees))
            if hasattr(estimator,"_predictors"):
                nodes=[t.nodes for group in estimator._predictors for t in group]
                row.update(trees=len(nodes),nodes=sum(len(n) for n in nodes),
                           leaves=sum(int(n["is_leaf"].sum()) for n in nodes))
            row["selected_hyperparameters"]=json.dumps(estimator.get_params(deep=False),default=scalar,ensure_ascii=False)
            records.append(row)
        added_path=OUTPUT/"queue_models"/f"repeat_{repeat:02d}.joblib"
        if added_path.exists():
            added=joblib.load(added_path)["lambdamart"]
            trees=added.booster_.dump_model()["tree_info"]
            leaves=sum(t["num_leaves"] for t in trees)
            records.append(dict(scene="queue",method="lambdamart",repeat=repeat,
                estimator="LGBMRanker",input_features=18,trees=len(trees),leaves=leaves,
                nodes=2*leaves-len(trees),selected_hyperparameters=json.dumps(added.get_params(),default=scalar)))
    station_parameters=[]
    for path in sorted((ROOT/"station_repeated_group_cv_results_v1/folds").glob("*.json")):
        fold=json.loads(path.read_text())
        for selected in fold["selection"]:
            key=selected["method_key"]
            row=dict(scene="station",method=key,repeat=fold["repeat"],outer_fold=fold["outer_fold"])
            if key=="ours":
                row.update(input_features=3,stored_coefficients=3,independent_weight_degrees=2)
                params=dict(weights=selected["weights"])
            else:
                params=selected["selected"]["params"]
                row["input_features"]=len(learning.STATION_FEATURES)
                if key in ("ridge","pairwise_ltr"):row["stored_coefficients"]=len(learning.STATION_FEATURES)+1
                elif key=="mlp":
                    layers=[len(learning.STATION_FEATURES),*params["hidden_layer_sizes"],1]
                    row["stored_coefficients"]=sum((a+1)*b for a,b in zip(layers[:-1],layers[1:]))
                elif key=="random_forest":row["trees"]=400
                elif key=="hist_gradient_boosting":row["maximum_trees"]=300
                # Earlier station fits were not persisted, so their actual tree
                # node/leaf counts cannot be recovered from predictions alone.
            row["selected_hyperparameters"]=json.dumps(params,ensure_ascii=False)
            station_parameters.append(row)
    frame=pd.DataFrame([*records,*station_parameters])
    frame.to_csv(OUTPUT/"model_parameter_inventory.csv",index=False)
    features=dict(queue_term_features=canonical.TERM_FEATURES,
                  queue_full_features=canonical.OBSERVABLE_FEATURES,
                  station_full_features=learning.STATION_FEATURES,
                  parameter_count_exclusions=["input/target standardization statistics", "fixed physical constants"],
                  tree_count_interpretation="Trees, nodes, leaves, thresholds and split-feature indices are structure, not one scalar count comparable to neural weights.",
                  station_tree_size_availability="Original fitted trees were not saved; no actual node count is inferred.")
    (OUTPUT/"model_input_features.json").write_text(json.dumps(features,ensure_ascii=False,indent=2),encoding="utf-8")
    print(frame.groupby(["scene","method"])[["input_features","stored_coefficients","trees","nodes","leaves"]].agg(["min","max"]).to_string())


if __name__=="__main__":main()

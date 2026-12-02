#!/usr/bin/env python3
"""Refit learning baselines on explicit sensor/task observation whitelists.

No simulator reruns, no hash validation, no smoke tests, no modified Ours.
Both archived test sets have already been inspected: this is a controlled
feature-representation re-evaluation, not a new blind confirmation experiment.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import os
from pathlib import Path
import warnings

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.model_selection import StratifiedKFold
from threadpoolctl import threadpool_limits

import evaluate_iros_validation_followup as previous

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "observation_only_baseline_results_v1"
search, station, learning = previous.search, previous.station, previous.learning
QUEUE_FEATURES = ["current_floor", "target_floor", "door_distance_m", "visible_queue_count",
                  "elevator_floor", "elevator_direction", "elevator_count", "door_center_spacing_m"]
STATION_BASIC = ["passenger_count", "candidate_x", "candidate_y", "door_x", "door_y",
                 "button_x", "button_y", "grid_rows", "grid_cols", "door_distance",
                 "button_distance", "nearest_person_distance", "mean_person_distance", "journey_floor_span"]
OCCUPANCY = [f"occupied_r{r}_c{c}" for r in range(3) for c in range(3)]
STATION_FEATURES = [*STATION_BASIC, *OCCUPANCY]
QUEUE_METHODS = ["rf_observable", "ridge_observable", "gradient_boosting_observable",
                 "mlp_observable", "pairwise_ltr_observable", "lambdamart"]
STATION_METHODS = [*learning.estimator_grid("station"), "lambdamart"]
FORBIDDEN = {"move_cost", "social_cost", "context_cost", "is_corner", "path_length_from_door",
    "flow_pass_probability", "centrality_mismatch", "flow_conflict_indicator",
    "formula_movement_cost", "formula_occupancy_cost", "formula_context_cost",
    "car_signed_offset_norm", "car_floor_distance_norm", "direction_alignment", "correct_approach_side"}
LABELS = {**previous.LABELS, "rf_observable": "RF", "pairwise_ltr_observable": "Linear ranker",
          "pairwise_ltr": "Linear ranker"}


def queue_observations(frame):
    frame = frame.copy()
    count = frame.elevator_count.to_numpy(int)
    spacing = frame.door_spacing.to_numpy(float)
    # Recover raw physical readings from the archived map/snapshot, not costs.
    door_x = (frame.candidate_elevator.to_numpy(float)-(count-1)/2)*spacing
    observation_x = np.where(count>=3, (2-(count-1)/2)*spacing-spacing/2, 0.)
    depth = abs(previous.sim.SimulationConfig().robot_start_y)
    frame["current_floor"] = frame.origin_floor.astype(int)
    frame["target_floor"] = frame.destination_floor.astype(int)
    frame["door_distance_m"] = np.hypot(door_x-observation_x, depth)
    frame["visible_queue_count"] = frame.visible_queue_length.astype(int)
    # Building floors are 1..12; stored car_floor_rank_norm is rank/11.
    frame["elevator_floor"] = np.rint(frame.car_floor_rank_norm*11+1).astype(int)
    frame["elevator_direction"] = frame.car_direction.astype(int)
    frame["door_center_spacing_m"] = spacing
    return frame


def station_observations(frame):
    frame = frame.copy()
    people = frame.occupied_pos.map(ast.literal_eval)
    frame["passenger_count"] = people.map(len)
    frame["candidate_x"] = (frame.option_pos-1) % frame.cols
    frame["candidate_y"] = (frame.option_pos-1) // frame.cols
    # All four questionnaire grid categories use these observed door/button
    # coordinates in their original scenario definitions (grid-cell units).
    frame["door_x"] = (frame.cols-1)/2
    frame["door_y"] = -.5
    frame["button_x"] = frame.cols-1
    frame["button_y"] = -.5
    frame["grid_rows"], frame["grid_cols"] = frame.rows, frame.cols
    frame["door_distance"], frame["button_distance"] = frame.dist_to_door, frame.dist_to_button
    frame["nearest_person_distance"] = np.where(frame.passenger_count>0, frame.min_dist_to_occupied, 0.)
    frame["mean_person_distance"] = np.where(frame.passenger_count>0, frame.avg_dist_to_occupied, 0.)
    # This is the original known task condition, not a predicted flow feature.
    frame["journey_floor_span"] = frame.floor_difference
    for r in range(3):
        for c in range(3):
            frame[f"occupied_r{r}_c{c}"] = [int(r<int(rows) and c<int(cols) and r*int(cols)+c+1 in occupants)
                for rows,cols,occupants in zip(frame.rows,frame.cols,people)]
    return frame


def pairwise_data(frame, features, target, higher=False):
    return learning.pairwise_training_data(frame, features, target, higher)


def fit_model(method, train, features, target, seed, params=None, scene="queue"):
    if scene=="station":
        model=learning.build_estimator(method, params, seed)
        if method=="random_forest":model.set_params(n_jobs=1)
    else:
        model=search.make_model(method, seed)
    if method in ("pairwise_ltr", "pairwise_ltr_observable"):
        x,y=pairwise_data(train, features, target, scene=="station")
    else:
        x,y=train[features].to_numpy(float),train[target].to_numpy(float)
    with warnings.catch_warnings(),threadpool_limits(limits=1):
        warnings.simplefilter("ignore",ConvergenceWarning)
        model.fit(x,y)
    assert model.n_features_in_==len(features)
    return model


def predict(model, method, frame, features):
    if method=="lambdamart":return model.predict(frame[features])
    x=frame[features].to_numpy(float)
    return model.decision_function(x) if method in ("pairwise_ltr", "pairwise_ltr_observable") else model.predict(x)


def queue_job(repeat):
    path=OUTPUT/"queue_models"/f"repeat_{repeat:02d}.joblib"
    if path.exists():return repeat
    original=joblib.load(previous.comparison.OUTPUT/"models"/f"M3_repeat_{repeat:02d}.joblib")
    bank=pd.read_csv(search.OUTPUT/"counterfactual_bank.csv")
    train=bank[(bank.split=="training_pool") & bank.profile.eq("M3") &
               bank.matched_case.isin(original["training_matched_cases"])].copy()
    train=queue_observations(train.sort_values(["scenario_id","candidate_elevator"]).reset_index(drop=True))
    models={}
    for key in QUEUE_METHODS:
        if key!="lambdamart":
            seed=search.canonical.stable_seed(search.SEED,"model",repeat,key)
            models[key]=fit_model(key,train,QUEUE_FEATURES,"realized_total_trip_time",seed)
    meta=train.drop_duplicates("scenario_id")
    strata=meta.load_level+"_"+meta.robot_direction.astype(str)
    splits=list(StratifiedKFold(n_splits=3,shuffle=True,random_state=previous.SEED+repeat).split(meta,strata))
    trials=[]
    for index,params in enumerate(previous.RANKER_GRID):
        results=[]
        for inner,(tr,va) in enumerate(splits):
            fit=train[train.scenario_id.isin(meta.iloc[tr].scenario_id)]
            val=train[train.scenario_id.isin(meta.iloc[va].scenario_id)].reset_index(drop=True)
            model=previous.fit_ranker(fit,QUEUE_FEATURES,"realized_total_trip_time",params,
                previous.SEED+repeat*100+inner,queue=True)
            chosen=search.select(val,predict(model,"lambdamart",val,QUEUE_FEATURES),"lambdamart",False)
            results.append(chosen)
        result=pd.concat(results)
        trials.append(dict(index=index,time=float(result.realized_total_trip_time.mean()),
                           exposure=float(result.realized_social_exposure.mean())))
    best=min(trials,key=lambda r:(r["time"],r["exposure"],r["index"]))
    models["lambdamart"]=previous.fit_ranker(train,QUEUE_FEATURES,"realized_total_trip_time",
        previous.RANKER_GRID[best["index"]],previous.SEED+repeat*100+50,queue=True)
    joblib.dump(dict(models=models,features=QUEUE_FEATURES,training_matched_cases=original["training_matched_cases"]),path,compress=3)
    previous.dump_json(path.with_suffix(".json"),dict(features=QUEUE_FEATURES,
        training_matched_cases=original["training_matched_cases"],lambdamart_trials=trials,
        selected_lambdamart_params=previous.RANKER_GRID[best["index"]]))
    return repeat


def station_job(task):
    repeat,fold=task
    path=OUTPUT/"station_folds"/f"repeat_{repeat:02d}_fold_{fold}.csv"
    if path.exists():return repeat,fold
    settings=json.loads((station.OUTPUT/"folds"/f"repeat_{repeat:02d}_fold_{fold}.json").read_text())
    frame=station_observations(pd.read_csv(station.SOURCE))
    train=frame[frame.geometry_group.isin(settings["train_groups"])].copy()
    test=frame[frame.geometry_group.isin(settings["test_groups"])].copy()
    assert set(train.geometry_group).isdisjoint(test.geometry_group)
    seed=station.SEED+repeat*1000+fold*100
    splits=list(station.geometry_splits(train,3,seed+1))
    models,records,settings_rows={},[],[]
    for method in STATION_METHODS:
        grid=previous.RANKER_GRID if method=="lambdamart" else learning.estimator_grid("station")[method]
        trials=[]
        for index,params in enumerate(grid):
            evaluations=[]
            for inner,(tr,va) in enumerate(splits):
                fit=train[train.geometry_group.isin(tr)]
                val=train[train.geometry_group.isin(va)]
                if method=="lambdamart":
                    model=previous.fit_ranker(fit,STATION_FEATURES,"survey_share",params,seed+inner)
                else:
                    model=fit_model(method,fit,STATION_FEATURES,"survey_share",seed+10+inner,params,"station")
                scores=predict(model,method,val,STATION_FEATURES)
                evaluations.append(learning.station_scenario_metrics(val,scores))
            metrics=pd.concat(evaluations)
            trials.append(dict(index=index,params=params,ndcg=float(metrics.ndcg_at_3.mean()),
                               regret=float(metrics.choice_regret.mean())))
        best=min(trials,key=lambda r:(-r["ndcg"],r["regret"],r["index"]))
        if method=="lambdamart":
            model=previous.fit_ranker(train,STATION_FEATURES,"survey_share",best["params"],seed+50)
        else:
            model=fit_model(method,train,STATION_FEATURES,"survey_share",seed+50,best["params"],"station")
        models[method]=model
        metrics=learning.station_scenario_metrics(test,predict(model,method,test,STATION_FEATURES))
        metrics["method_key"]=method;records.append(metrics)
        settings_rows.append(dict(method=method,selected=best,trials=trials))
    result=pd.concat(records,ignore_index=True);result["repeat"],result["outer_fold"]=repeat,fold
    result.to_csv(path,index=False)
    previous.dump_json(path.with_suffix(".json"),dict(features=STATION_FEATURES,train_groups=settings["train_groups"],
        test_groups=settings["test_groups"],selection=settings_rows))
    joblib.dump(dict(models=models,features=STATION_FEATURES),path.with_suffix(".joblib"),compress=3)
    return repeat,fold


def queue_evaluation(frame, unchanged):
    frame=queue_observations(frame.sort_values(["scenario_id","candidate_elevator"]).reset_index(drop=True))
    records=[]
    for repeat in range(10):
        bundle=joblib.load(OUTPUT/"queue_models"/f"repeat_{repeat:02d}.joblib")
        assert bundle["features"]==QUEUE_FEATURES
        for key,model in bundle["models"].items():
            scores=predict(model,key,frame,QUEUE_FEATURES)
            chosen=search.select(frame,scores,key,key not in ("pairwise_ltr_observable","lambdamart"))
            result=search.record("M3",repeat,key,chosen)
            result["completed"]=chosen.completed.to_numpy();records.append(result)
    old_keys=set(QUEUE_METHODS)|{"rf_terms"}
    records.append(unchanged[~unchanged.method_key.isin(old_keys)].copy())
    return pd.concat(records,ignore_index=True),frame


def inventory():
    records=[]
    for scene,folder in [("queue","queue_models"),("station","station_folds")]:
        for path in sorted((OUTPUT/folder).glob("*.joblib")):
            bundle=joblib.load(path)
            for key,model in bundle["models"].items():
                estimator=model.regressor_ if hasattr(model,"regressor_") else model
                if hasattr(estimator,"named_steps"):estimator=estimator.named_steps["model"]
                row=dict(scene=scene,fit=path.stem,method_key=key,input_features=int(model.n_features_in_))
                if hasattr(estimator,"coefs_"):
                    row["coefficients"]=sum(a.size for a in estimator.coefs_+estimator.intercepts_)
                elif hasattr(estimator,"coef_"):
                    row["coefficients"]=estimator.coef_.size+np.asarray(estimator.intercept_).size
                if hasattr(estimator,"estimators_"):
                    trees=estimator.estimators_;row.update(trees=len(trees),nodes=sum(t.tree_.node_count for t in trees),
                        leaves=sum(t.tree_.n_leaves for t in trees))
                if hasattr(estimator,"_predictors"):
                    nodes=[t.nodes for group in estimator._predictors for t in group]
                    row.update(trees=len(nodes),nodes=sum(len(n) for n in nodes),leaves=sum(int(n["is_leaf"].sum()) for n in nodes))
                if hasattr(estimator,"booster_"):
                    trees=estimator.booster_.dump_model()["tree_info"]
                    leaves=sum(t["num_leaves"] for t in trees)
                    row.update(trees=len(trees),nodes=2*leaves-len(trees),leaves=leaves)
                records.append(row)
    frame=pd.DataFrame(records);frame.to_csv(OUTPUT/"model_parameter_inventory.csv",index=False)
    return frame


def plot(summary,keys,metrics,axis_labels,name,ours):
    plt.rcParams.update({"font.size":8,"axes.spines.top":False,"axes.spines.right":False,"pdf.fonttype":42})
    fig,axes=plt.subplots(1,2,figsize=(7.16,max(2.65,len(keys)*.23+.8)),sharey=True)
    for ax,metric,label in zip(axes,metrics,axis_labels):
        indexed=summary[summary.metric.eq(metric)].set_index("method_key")
        for y,key in enumerate(keys):
            row=indexed.loc[key];color="#B77C77" if key==ours else "#87A6B7"
            ax.errorbar(row["mean"],y,xerr=[[max(0,row["mean"]-row.ci_low)],[max(0,row.ci_high-row["mean"])]],
                fmt="o",color=color,markersize=3.4,elinewidth=.85,capsize=2)
            ax.text(1.02,y,f'{row["mean"]:.2f}' if metric=="trip_time" else f'{row["mean"]:.3f}',
                transform=ax.get_yaxis_transform(),va="center",fontsize=7)
        ax.set_xlabel(label);ax.grid(axis="x",alpha=.18);ax.margins(x=.08)
    axes[0].set_yticks(range(len(keys)),[LABELS.get(k,k) for k in keys]);axes[0].invert_yaxis()
    fig.tight_layout(w_pad=3.)
    for extension in ("png","pdf"):
        fig.savefig(OUTPUT/"figures"/f"{name}.{extension}",dpi=350,bbox_inches="tight")
    plt.close(fig)


def summary_table(summary,metric,second,keys=None):
    if keys is not None:summary=summary[summary.method_key.isin(keys)]
    frame=summary.pivot(index="method_key",columns="metric",values="mean")[[metric,second]]
    frame=frame.sort_values(metric,ascending=metric=="trip_time")
    frame.index=[LABELS.get(k,k) for k in frame.index]
    frame.index.name="策略"
    frame=frame.rename(columns={"trip_time":"耗时 s","social_exposure":"社交暴露",
                                "ndcg_at_3":"NDCG@3","top1_accuracy":"Top-1"})
    return frame.to_markdown(floatfmt=".4f")


def draw_all_figures(summaries):
    ablations=[*[f"retuned_without_t{i}" for i in range(1,4)],
               *[f"free_without_t{i}" for i in range(1,4)],"movement_only","occupancy_only","context_only"]
    plot(summaries["confirmation_120"],["ours_three_term",*QUEUE_METHODS,"minimax","nearest_car","random_50","oracle"],
        ["trip_time","social_exposure"],["Trip time (s)","Social exposure"],"queue_policy_comparison","ours_three_term")
    plot(summaries["station"],["ours",*STATION_METHODS,"equal_weights","random_expected"],
        ["ndcg_at_3","top1_accuracy"],["NDCG@3","Top-1 accuracy"],"station_policy_comparison","ours")
    plot(summaries["confirmation_120"],["ours_three_term",*ablations],
        ["trip_time","social_exposure"],["Trip time (s)","Social exposure"],"queue_term_ablation","ours_three_term")
    plot(summaries["station"],["ours",*ablations],
        ["ndcg_at_3","top1_accuracy"],["NDCG@3","Top-1 accuracy"],"station_term_ablation","ours")


def write_report(summaries,raw_station,parameter_counts):
    current=summaries["confirmation_120"]
    station_summary=summaries["station"]
    old_queue=pd.read_csv(previous.OUTPUT/"queue_summary.csv")
    old_station=pd.read_csv(previous.OUTPUT/"station_summary.csv")
    representation=[]
    for scene,old,new,metric,keys in [("queue",old_queue,current,"trip_time",QUEUE_METHODS),
        ("station",old_station,station_summary,"ndcg_at_3",STATION_METHODS)]:
        for key in keys:
            before=old[(old.method_key==key)&old.metric.eq(metric)]["mean"].iloc[0]
            after=new[(new.method_key==key)&new.metric.eq(metric)]["mean"].iloc[0]
            representation.append(dict(scene=scene,method=LABELS.get(key,key),previous_features=18 if scene=="queue" else 16,
                observation_fields=8 if scene=="queue" else 23,previous_mean=before,observation_only_mean=after))
    representation=pd.DataFrame(representation)
    representation.to_csv(OUTPUT/"representation_comparison.csv",index=False)
    size_rows=[]
    def value_range(values):
        values=values.dropna()
        if len(values)==0:return "—"
        low,high=int(values.min()),int(values.max())
        return str(low) if low==high else f"{low}–{high}"
    for (scene,key),group in parameter_counts.groupby(["scene","method_key"]):
        size_rows.append({"场景":"排队" if scene=="queue" else "站位","模型":LABELS.get(key,key),
            "输入维数":value_range(group.input_features),"系数及截距":value_range(group.coefficients),
            "树数":value_range(group.trees),"叶节点数":value_range(group.leaves)})
    sizes=pd.DataFrame(size_rows)
    queue_comparison=["ours_three_term",*QUEUE_METHODS,"minimax","nearest_car","random_50","oracle"]
    station_comparison=["ours",*STATION_METHODS,"equal_weights","random_expected"]
    ablations=["without_movement","without_occupancy","without_context",*[f"retuned_without_t{i}" for i in range(1,4)],
               *[f"free_without_t{i}" for i in range(1,4)],"movement_only","occupancy_only","context_only"]
    report=f'''# 基础观测输入下的电梯决策对比

本次仅改变学习基线的输入表示并重新训练。排队严格限制为用户指定的8个字段；站位只提供基础几何、完整可见占位图和原问卷的已知行程条件，不提供公式项、人流概率、角落或通道冲突标签。完整Ours、已训练的消融、训练场景和评估场景均不改变；旧模型、图片及论文保留。

## 排队输入白名单

`{', '.join(QUEUE_FEATURES)}`

以上依次为当前楼层、目标楼层、到候选门的距离（米）、可见排队人数、电梯所在楼层、电梯方向、电梯数量、门中心距（米）。不再提供楼层差、方向一致性、机器人方向、候选门编号或坐标、归一化公式成本。候选门距离由存档地图和观察点重建，楼层从存档显示值恢复；没有读取未来信息。标准化仅在训练数据中拟合，不增加输入维数。

## 站位输入白名单

基础几何字段为`{', '.join(STATION_BASIC)}`，另有9个`occupied_r0_c0`至`occupied_r2_c2`字段直接表示观察到的九格占用状态，合计23个数值字段。它们不是23种传感器读数：坐标各占两个数，9个占位标记是一张小占位图，14个基础字段包括人数、候选位置、门、按钮、宫格行列、距离和已知行程。保留完整占位图是因为Ours也使用它，不能只给基线最近人距而隐藏其余可见布局。不同宫格外部的补齐位为0，由行列数区分有效区域；原问卷最多为3×3，本次不声称这一编码已经测试了更大宫格。

距离沿用问卷网格坐标单位，不虚构真实轿厢米制尺寸。没有乘客时，最近及平均人距用0作为缺测占位，并同时提供人数0；不把0当作真的贴近一个人。短长行程字段是原问卷中机器人已知的2或10层行程条件，并非预测停靠、人流概率或等效成本；若Ours使用它，基线也应获得相同任务条件。

`is_corner`、`path_length_from_door`、`flow_pass_probability`、`centrality_mismatch`、`flow_conflict_indicator`和三个公式项均不传给学习模型。场景ID、布局分组和得票/耗时标签不在预测特征中。

## 训练与评估

排队沿用原10组M3训练子集，每组120场；RF、Ridge、GBDT、MLP和成对线性排序器沿用原固定超参数，LambdaMART仍在训练集内部按场景分组、负载和方向分层进行3折选参。只改变模型输入，不改公式权重、交通条件、服务时间或随机基线。原RF-Terms输入三个公式项，违反本轮白名单，因此不列入本轮主要学习基线；历史结果仍保存为表示消融参考，不以其表现好坏决定去留。

排队分别复评此前的120场确认集和旧60场M3测试集，不重新仿真。两批结果都已经被查看过，因此本轮是输入表示限制后的复评，不是新的首次盲测。每种方法的10个训练版本在同一物理场景上配对，随机仍为50种子均值，Oracle仍是不可部署的单步参考。

站位仍以38个布局分组、按宫格类别分层，重复10次5折。所有学习基线在各外层训练集内重新进行原有3折分组超参数搜索，再拟合原始观测输入，外层测试标签不用于拟合或调参。完整Ours和上轮重训消融的留出预测直接复用，不因本次结果重新选择权重。

## 120场排队复评结果

{summary_table(current,'trip_time','social_exposure',queue_comparison)}

![排队模型比较](figures/queue_policy_comparison.png)

### 排队消融单独列示

{summary_table(current,'trip_time','social_exposure',['ours_three_term',*ablations])}

![排队消融](figures/queue_term_ablation.png)

## 原60场M3测试集复评

{summary_table(summaries['historical_60'],'trip_time','social_exposure')}

## 站位重复分组交叉验证

{summary_table(station_summary,'ndcg_at_3','top1_accuracy',station_comparison)}

![站位模型比较](figures/station_policy_comparison.png)

### 站位消融单独列示

{summary_table(station_summary,'ndcg_at_3','top1_accuracy',['ours',*ablations])}

![站位消融](figures/station_term_ablation.png)

## 同一评估集上输入表示改变的影响

下表排队指标为120场平均耗时，越低越好；站位指标为NDCG@3，越高越好。上一轮输入已含手工派生量，本轮只传基础观测。两者使用的原始传感与已知任务信息来源相同，因此上一轮不因含派生量就自动构成调度信息泄露；本轮检验的是不共享人工特征变换时的表现。

{representation.to_markdown(index=False,floatfmt='.4f')}

输入改变后，模型必须自行从基础量学习楼层与方向关系，线性模型尤其不能自动表达绝对值、乘积或方向交互。站位同时去掉了工程特征、显式保留了完整可见占位图和已知行程，因此不只是对原16维输入删列。前后训练超参数选择程序相同，但选出的参数可能随输入变化；不能把所有变化归因于维数减少，也不能据此否定先前派生特征基线的有效结果。

## 结果解释

120场中Ours耗时93.479秒、社交暴露6.839，MLP为89.166秒和7.269，RF为90.038秒和7.355，GBDT为91.947秒和7.517。Ours相对MLP平均慢4.313秒，社交暴露平均低约5.9%；对应均值差的未校正配对95%区间分别为[-2.462,11.173]秒与[-1.397,0.541]，均跨零。因此呈现时间和代理社会成本的折中趋势，不支持显著更快、显著更舒适或已证明非劣效。原60场中Ours耗时均值仍优于本轮学习基线，但两批评估集结论不同，不能只选择有利的一批作为稳定优势证据。

站位Ours为NDCG@3=0.9267、Top-1=79.47%；GBDT为0.9441、77.50%，RF为0.9436、79.74%，LambdaMART为0.9389、81.71%。GBDT的NDCG最高而LambdaMART的Top-1最高，不是同一个模型在两个指标都最优。Ours相对这三个模型的NDCG配对区间均跨零，不能写成显著优于它们。本轮树模型在包含完整可见占位图的基础观测协议下取得更高均值，说明不用公式成本也可以学习有效几何关系；没有单独隔离占位图的效应，不能把提升全部归因于它。

## 训练后的模型规模

{sizes.to_markdown(index=False)}

树数和叶数不等于神经网络参数数。输入及目标标准化统计量没有计入系数数；权重、截距、树分裂与叶值分别统计。新学习模型已保存，实际输入维数均有记录；不能直接拿上轮18/16维模型少传几列做推理。

## 统计解释与文件

站位以38个布局、排队以独立场景为重采样单位，先在同一单位内平均训练重复，再做20000次聚类bootstrap。95%区间不包含重新训练整个过程的完整不确定性；多个方法的点估计或单独未校正区间不能替代正式的多重比较或非劣效检验。配对CSV保留Wilcoxon及按指标的全比较Holm校正值，不把不显著解释为性能等效。

- [输入与训练协议](protocol.json)
- [逐模型实际规模](model_parameter_inventory.csv)
- [输入表示对照](representation_comparison.csv)
- [排队120场全部指标](queue_confirmation_120_summary.csv)和[配对差异](queue_confirmation_120_paired.csv)
- [排队60场全部指标](queue_historical_60_summary.csv)
- [站位全部指标](station_summary.csv)和[配对差异](station_paired.csv)
- [排队纯输入字段](queue_confirmation_120_model_inputs.csv)
- [站位纯输入字段](station_model_inputs.csv)
- [实验脚本](../evaluate_observation_only_baselines.py)

未新增哈希验证、冒烟测试或仿真运行，未修改论文正文。补充报告沿用项目的输入、协议、指标、结果与边界说明结构。
'''
    (OUTPUT/"REPORT.md").write_text(report,encoding="utf-8")


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    assert len(QUEUE_FEATURES)==8 and not set(QUEUE_FEATURES)&FORBIDDEN
    assert len(STATION_FEATURES)==23 and not set(STATION_FEATURES)&FORBIDDEN
    for name in ("queue_models","station_folds","figures"):(OUTPUT/name).mkdir(parents=True,exist_ok=True)
    protocol=OUTPUT/"protocol.json"
    if not protocol.exists():
        previous.dump_json(protocol,dict(queue_features=QUEUE_FEATURES,station_features=STATION_FEATURES,
            queue_training_repeats=10,station_outer_repeats=10,station_outer_folds=5,
            station_inner_grouped_folds=3,ours_changed=False,traffic_changed=False,refit_learning_models=True,
            test_sets_already_inspected=True,no_new_blind_confirmation_claim=True,
            queue_model_families=QUEUE_METHODS,station_model_families=STATION_METHODS,
            forbidden_features=sorted(FORBIDDEN)))
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        jobs={executor.submit(queue_job,r):f"queue {r+1}/10" for r in range(10)}
        jobs.update({executor.submit(station_job,(r,f)):f"station {r+1}/10 fold {f+1}/5" for r in range(10) for f in range(5)})
        for index,future in enumerate(as_completed(jobs),1):
            future.result();print(f"Refits {index}/{len(jobs)}: {jobs[future]}",flush=True)
    summaries={}
    for scope in ("confirmation_120","historical_60"):
        if scope=="confirmation_120":
            bank=pd.read_csv(previous.OUTPUT/"queue_confirmation_bank.csv")
            old=pd.read_csv(previous.OUTPUT/"queue_outcomes.csv")
        else:
            bank=pd.read_csv(search.OUTPUT/"counterfactual_bank.csv")
            bank=bank[bank.split.eq("test")&bank.profile.eq("M3")&bank.elevator_count.eq(3)].copy()
            old=pd.concat([pd.read_csv(previous.comparison.OUTPUT/"outcomes"/f"M3_repeat_{r:02d}.csv") for r in range(10)])
            old=old[old.profile.eq("M3")&old.elevator_count.eq(3)].copy()
        rows,observations=queue_evaluation(bank,old)
        rows.to_csv(OUTPUT/f"queue_{scope}_outcomes.csv",index=False)
        observations[["scenario_id","candidate_elevator",*QUEUE_FEATURES]].to_csv(OUTPUT/f"queue_{scope}_model_inputs.csv",index=False)
        summary,paired=previous.summarize(rows,["trip_time","social_exposure","completed"] if scope=="confirmation_120" else ["trip_time","social_exposure"],"matched_case")
        summary.to_csv(OUTPUT/f"queue_{scope}_summary.csv",index=False)
        paired.to_csv(OUTPUT/f"queue_{scope}_paired.csv",index=False);summaries[scope]=summary
    old=pd.read_csv(previous.OUTPUT/"station_out_of_fold_metrics.csv")
    new=pd.concat([pd.read_csv(path) for path in sorted((OUTPUT/"station_folds").glob("*.csv"))],ignore_index=True)
    rows=pd.concat([old[~old.method_key.isin(STATION_METHODS)],new],ignore_index=True)
    rows.to_csv(OUTPUT/"station_out_of_fold_metrics.csv",index=False)
    summary,paired=previous.summarize(rows,station.METRICS,"geometry_group")
    summary.to_csv(OUTPUT/"station_summary.csv",index=False);paired.to_csv(OUTPUT/"station_paired.csv",index=False)
    summaries["station"]=summary
    raw_station=station_observations(pd.read_csv(station.SOURCE))
    raw_station[["scenario_id","option_pos","geometry_group",*STATION_FEATURES]].to_csv(OUTPUT/"station_model_inputs.csv",index=False)
    counts=inventory()
    draw_all_figures(summaries)
    write_report(summaries,raw_station,counts)
    print("Complete: raw-observation baselines refitted; old artifacts and Ours unchanged.",flush=True)


if __name__=="__main__":main()

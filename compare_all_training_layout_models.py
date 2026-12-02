#!/usr/bin/env python3
"""Complete every baseline for every single-source training spacing.

Reuses the locked source-search splits and weights, fills missing baselines
using source training data only, and preserves all earlier experiment files.
"""
from __future__ import annotations

import os
for variable in ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[variable]="1"
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import combinations
import json
import multiprocessing
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import search_manufacturer_training_layout as search

ROOT=Path(__file__).resolve().parent
INPUT=search.OUTPUT
OUTPUT=ROOT/"manufacturer_all_source_model_comparison_v1"
PROFILES=search.PROFILES
SOURCES=[p["profile"] for p in PROFILES]
PITCH={p["profile"]:p["pitch"] for p in PROFILES}
TABLE_SOURCES=sorted(SOURCES,key=PITCH.get)
LEARNED=search.geometry.LEARNED
KEYS=["ours_three_term",*LEARNED,"movement_only","occupancy_only","context_only",
      "minimax","nearest_car","random_50","oracle","without_movement","without_occupancy","without_context"]
LABELS={**search.comparison.SHORT_LABELS,"movement_only":"Nearest door / T1",
        "occupancy_only":"Shortest queue / T2","context_only":"Min. context / T3"}
SCOPES={"same_count_unseen_spacing":"三梯、其他门距",
        "different_count":"二/四梯共同目标集",
        "all_unseen_balanced":"全部其他布局（梯数等权）",
        "same_layout":"同训练布局的新客流"}


def evaluate_job(task):
    source,repeat=task
    checkpoint=OUTPUT/"outcomes"/f"{source}_repeat_{repeat:02d}.csv"
    if checkpoint.exists():return source,repeat,"cached"
    bank=pd.read_csv(INPUT/"counterfactual_bank.csv")
    test=bank[bank.split=="test"].copy().reset_index(drop=True)
    frozen=joblib.load(INPUT/"models"/f"{source}_repeat_{repeat:02d}.joblib")
    train=bank[(bank.split=="training_pool")&(bank.profile==source)&
               bank.matched_case.isin(frozen["training_matched_cases"])].copy()
    train=train.sort_values(["scenario_id","candidate_elevator"]).reset_index(drop=True)
    assert train.profile.nunique()==1 and train.elevator_count.eq(3).all()
    assert train.scenario_id.nunique()==120
    assert set(train.matched_case).isdisjoint(test.matched_case)
    for key in LEARNED:
        if key not in frozen["models"]:
            frozen["models"][key]=search.fit_model(key,train,search.canonical.stable_seed(search.SEED,"model",repeat,key))
    # Write expanded copies to this experiment, leaving earlier models intact.
    joblib.dump(frozen,OUTPUT/"models"/f"{source}_repeat_{repeat:02d}.joblib")
    terms=test[search.TERM_COLUMNS].to_numpy(float);w=np.asarray(frozen["weights"])
    scores=dict(ours_three_term=terms@w,
        without_movement=terms@(w*[0,1,1]),without_occupancy=terms@(w*[1,0,1]),
        without_context=terms@(w*[1,1,0]),movement_only=terms[:,0],
        occupancy_only=terms[:,1],context_only=terms[:,2],minimax=terms.max(axis=1),
        nearest_car=test.car_floor_distance_norm.to_numpy(float),
        oracle=test.realized_total_trip_time.to_numpy(float))
    for key,model in frozen["models"].items():scores[key]=search.model_prediction(model,key,test)
    results=[]
    for key,score in scores.items():
        selected=search.select(test,score,key,key!="pairwise_ltr_observable")
        results.append(search.record(source,repeat,key,selected))
    # Random is source-independent; reuse the identical frozen 50-seed results.
    random=pd.read_csv(INPUT/"selected_source_full_test_outcomes.csv")
    random=random[(random.repeat==repeat)&(random.method_key=="random_50")].copy()
    random["source"]=source
    results.append(random)
    frame=pd.concat(results,ignore_index=True)
    assert frame.method_key.nunique()==17
    assert frame.groupby("method_key").scenario_id.nunique().eq(1080).all()
    frame.to_csv(checkpoint,index=False)
    return source,repeat,"complete"


def subsets(rows,source):
    manufacturer=rows[rows.profile!="R"]
    return {
        "same_count_unseen_spacing":manufacturer[(manufacturer.elevator_count==3)&(manufacturer.profile!=source)],
        "different_count":search.common(rows),
        "all_unseen_balanced":manufacturer[~((manufacturer.elevator_count==3)&(manufacturer.profile==source))],
        "same_layout":rows[(rows.elevator_count==3)&(rows.profile==source)],
    }


def analyze():
    summaries,pairs,layouts,assessment=[],[],[],[]
    for source in SOURCES:
        rows=pd.concat([pd.read_csv(OUTPUT/"outcomes"/f"{source}_repeat_{r:02d}.csv") for r in range(10)],ignore_index=True)
        assert rows.groupby(["repeat","method_key"]).scenario_id.nunique().eq(1080).all()
        for (key,layout),group in rows.groupby(["method_key","layout_key"],sort=False):
            layouts.append(dict(source=source,pitch=PITCH[source],method_key=key,layout_key=layout,
                                mean_trip_time=group.trip_time.mean(),mean_social_exposure=group.social_exposure.mean()))
        for scope,data in subsets(rows,source).items():
            ours=data[data.method_key=="ours_three_term"]
            for key,group in data.groupby("method_key",sort=False):
                repeated=group.groupby("repeat").apply(lambda g:search.balanced_mean(g,"trip_time"),include_groups=False)
                for metric in ["trip_time","social_exposure"]:
                    mean,low,high=search.bootstrap_interval(group,metric)
                    summaries.append(dict(source=source,pitch=PITCH[source],scope=scope,method_key=key,
                        metric=metric,mean=mean,ci_low=low,ci_high=high,
                        trip_time_repeat_std=repeated.std(ddof=1),independent_conditions=group.matched_case.nunique(),
                        target_layouts=group.layout_key.nunique()))
                    if key!="ours_three_term":
                        delta,low,high=search.bootstrap_interval(group,metric,ours)
                        pairs.append(dict(source=source,pitch=PITCH[source],scope=scope,method_key=key,
                            metric=metric,comparator_minus_ours=delta,ci_low=low,ci_high=high))
            # Descriptive post-test comparison, not a new source-selection rule.
            means={key:search.balanced_mean(group,"trip_time") for key,group in data.groupby("method_key")}
            best_ml=min(LEARNED,key=means.get)
            policies=[key for key in KEYS if key not in {"oracle","without_movement","without_occupancy","without_context"}]
            cell=data.groupby(["method_key","layout_key"]).trip_time.mean().unstack("method_key")
            wins=int((cell.ours_three_term<=cell[LEARNED].min(axis=1)+1e-10).sum())
            assessment.append(dict(source=source,pitch=PITCH[source],scope=scope,ours_time=means["ours_three_term"],
                best_learning_model=best_ml,best_learning_time=means[best_ml],
                ours_minus_best_learning=means["ours_three_term"]-means[best_ml],
                ours_rank_among_13_policies=1+sum(means[k]<means["ours_three_term"]-1e-10 for k in policies if k!="ours_three_term"),
                target_layouts_beating_all_learning=wins,target_layouts=len(cell),
                worst_layout_oracle_regret=float((cell.ours_three_term-cell.oracle).max())))
        print(f"Summary and paired intervals: {source}",flush=True)
    return pd.DataFrame(summaries),pd.DataFrame(pairs),pd.DataFrame(layouts),pd.DataFrame(assessment)


def wide_table(summary,scope,keys=KEYS):
    frame=summary[(summary.scope==scope)&(summary.metric=="trip_time")]
    table=frame.pivot(index="method_key",columns="source",values="mean").reindex(index=keys,columns=TABLE_SOURCES)
    table.index=[LABELS[k] for k in table.index]
    table.columns=[f"{PITCH[k]:.4f} m" for k in TABLE_SOURCES]
    return table


def paired_source_audit():
    parts=[]
    for source in SOURCES:
        for r in range(10):
            frame=pd.read_csv(OUTPUT/"outcomes"/f"{source}_repeat_{r:02d}.csv")
            parts.append(frame[frame.method_key=="ours_three_term"])
    ours=pd.concat(parts,ignore_index=True)
    records=[]
    for first,second in combinations(SOURCES,2):
        for scope in ["same_count_unseen_spacing","different_count"]:
            a=subsets(ours[ours.source==first],first)[scope]
            b=subsets(ours[ours.source==second],second)[scope]
            shared=set(a.layout_key)&set(b.layout_key)
            a=a[a.layout_key.isin(shared)]
            b=b[b.layout_key.isin(shared)]
            mean,low,high=search.bootstrap_interval(a,"trip_time",b)
            records.append(dict(first_source=first,second_source=second,scope=scope,
                shared_target_layouts=len(shared),first_minus_second=mean,ci_low=low,ci_high=high))
    result=pd.DataFrame(records)
    result.to_csv(OUTPUT/"paired_source_shared_targets.csv",index=False)
    return result


def plots(summary):
    plt.rcParams.update({"font.size":8,"axes.spines.top":False,"axes.spines.right":False})
    for scope,stem,title in [
        ("same_count_unseen_spacing","same_count_comparison","Three cars: unseen door spacings"),
        ("different_count","different_count_comparison","Unseen two- and four-car layouts"),
        ("all_unseen_balanced","all_unseen_comparison","All unseen layouts: balanced car counts")]:
        frame=summary[(summary.scope==scope)&(summary.metric=="trip_time")]
        for ablation,kind in [(False,"policies"),(True,"ablation")]:
            keys=(["ours_three_term","without_movement","without_occupancy","without_context","movement_only","occupancy_only","context_only"]
                  if ablation else [k for k in KEYS if k not in {"without_movement","without_occupancy","without_context"}])
            values=frame.pivot(index="method_key",columns="source",values="mean").reindex(index=keys,columns=TABLE_SOURCES)
            # Color uses per-source differences to Ours; every cell retains its
            # absolute mean, exposing relative competition without hiding time.
            delta=values.subtract(values.loc["ours_three_term"],axis=1)
            bound=max(abs(delta.to_numpy()).max(),1.)
            fig,ax=plt.subplots(figsize=(7.16,4.25 if not ablation else 2.75))
            im=ax.imshow(delta.to_numpy(),cmap="RdBu_r",vmin=-bound,vmax=bound,aspect="auto")
            for i,key in enumerate(keys):
                for j in range(len(SOURCES)):
                    ax.text(j,i,f"{values.iloc[i,j]:.2f}",ha="center",va="center",fontsize=6.1,
                            color="white" if abs(delta.iloc[i,j])>bound*.65 else "#333333",
                            fontweight="bold" if key=="ours_three_term" else "normal")
            ax.set_xticks(range(len(SOURCES)),[f"{PITCH[s]:.3f}" for s in TABLE_SOURCES],fontsize=7)
            ax.set_yticks(range(len(keys)),[LABELS[k] for k in keys],fontsize=6.7)
            ax.set_xlabel("Training door-center spacing (m); all sources have three cars")
            ax.set_title(title,fontsize=9,pad=7)
            fig.colorbar(im,ax=ax,label="Comparator minus Ours (s)",pad=.02)
            fig.tight_layout()
            for ext in ["png","pdf"]:fig.savefig(OUTPUT/"figures"/f"{stem}_{kind}.{ext}",dpi=350,bbox_inches="tight")
            plt.close(fig)


def write_report(summary,pairs,assessment):
    learning_keys=["ours_three_term",*LEARNED]
    text="""# 不同训练门距：全部策略耗时与冻结泛化对照

## 协议

使用前一轮已锁定的数据与划分：7种源门距均只训练三梯，每源150组客流池中分层抽120组、重复10次。各源同一次重复的训练客流完全一致。保留原Ours权重与两种RF，补齐缺失的Ridge、GBDT、MLP、LTR；新增拟合只用对应源布局的训练数据，固定超参数，不使用验证或测试标签。

每源均比较17种非重复策略：完整模型、6个删项/单项、6个学习模型、Minimax、最近轿厢、随机50种子均值、Oracle。单项T1/T2/T3同时对应最近门/最短队列/最小情境成本，不重复计数。Oracle只作不可部署参考。

所有测试沿用原每梯数60组独立客流；同梯数不同几何复用客流，统计区间按客流聚类。三种汇总分开：同三梯跨门距、二/四梯共同目标、全部未见布局按梯数等权。剔除同源同门距三梯格，R(2.5 m)仅为原合成训练参考，厂家目标集不包含R。

本轮是在已经查看过测试结果后，应请求补齐模型的探索性对照，不用它宣称新选出的训练布局已通过一个全新盲测。原验证阶段选中的M2不变。每种源的最佳学习模型是按表内均值描述的参考，不是预先固定的唯一显著性比较对象。

不同源在“同三梯跨门距”中排除的自身目标尺寸不同，因此每行内模型对比严格配对，但不同列的目标集不完全一致。二/四梯表使用所有源完全相同的9个目标布局，是跨训练源最公平的对照。全部未见布局表也有该排除差异。

容量仍为9、厂家宽配置仅迁移厅外几何，K/O窄配置仍含0.20 m隔墙假设，未模拟门净宽导致的吞吐差异。不是建筑实测复现。
"""
    for scope,title in SCOPES.items():
        text+=f"\n## {title}\n\n单位：秒，越低越好。\n\n"
        text+="### Ours与全部学习模型\n\n"+wide_table(summary,scope,learning_keys).to_markdown(floatfmt='.3f')+"\n\n"
        other=["movement_only","occupancy_only","context_only","minimax","nearest_car","random_50","oracle"]
        text+="### 启发式及参考\n\n"+wide_table(summary,scope,other).to_markdown(floatfmt='.3f')+"\n\n"
        ablations=["ours_three_term","without_movement","without_occupancy","without_context","movement_only","occupancy_only","context_only"]
        text+="### 完整消融\n\n"+wide_table(summary,scope,ablations).to_markdown(floatfmt='.3f')+"\n\n"
        scores=assessment[assessment.scope==scope].sort_values("ours_minus_best_learning")
        text+="### 相对竞争力（探索性）\n\n"+scores.drop(columns="scope").to_markdown(index=False,floatfmt='.3f')+"\n\n"
        table=wide_table(summary,scope)
        table.to_csv(OUTPUT/f"trip_time_table_{scope}.csv")
    text+="""
## 哪个训练间距更有竞争力

仅按本轮测试均值，M3（3.0226 m）是“同三梯跨门距”中Ours绝对耗时最低、相对最佳学习模型差距最小的一列：Ours 71.647 s，LTR 71.008 s，其余五个学习模型均更慢。这里是事后探索性比较，不替代上一轮验证选出的M2。M3与LTR的差异是否得到支持，见paired_comparisons.csv的M3、same_count_unseen_spacing行。

跨梯数时，K2（1.950 m）的Ours绝对均值最低，为92.814 s；M3的Ours相对各自最佳学习模型的差距最小，但仍慢约12.275 s。所有源的Ours在13种可部署策略中均排第8。没有一个训练间距使Ours同时获得最佳耗时与最佳跨梯数泛化。

对M3与其他训练源的判断另提供paired_source_shared_targets.csv：每一对训练源只比较双方都未训练过、完全相同的目标布局，避免因各列排除的自身尺寸不同而造成偏差。测试均值排名和配对区间应一起阅读。

这一共同目标配对核对中，其他源相对M3平均慢约0.745–2.280 s，六组未校正的95%配对区间均未跨零。因此M3是当前已观测测试集上，同梯数跨尺寸最值得继续独立验证的候选。它不等于已经通过新盲测选出的最优布局：前一轮验证锁定源依然是M2，本轮不能悄悄将M3当作预先选择的源。该结论也不扩展到跨二/四梯的性能。

## 区间与排序的解释

summary.csv保存绝对均值、重复间标准差和95%区间；paired_comparisons.csv保存同场景的对比模型减Ours差异，正值表示Ours更快。区间沿用按梯数分层、以独立客流为聚类单位的10,000次bootstrap，先平均重复训练与几何版本，没有在每次bootstrap内重新训练，多个比较未校正。不要依据均值最低或区间跨零就宣称显著最优或等效。

ours_minus_best_learning为Ours减均值最低学习模型，负值表示Ours更快。该数值主要用于横向记录，不是经过选择校正的统计检验。策略排名包含13种可部署策略，不含Oracle和三个双项消融；最坏布局指标为该布局相对其自身Oracle的额外耗时，避免把路程较长的目标直接当作泛化失败。

## 图

每格数字为绝对耗时，颜色为对比模型减该列Ours；蓝色表示对比模型更快，红色表示Ours更快。模型对比与完整消融分图。

![同三梯跨门距比较](figures/same_count_comparison_policies.png)

![同三梯跨门距消融](figures/same_count_comparison_ablation.png)

![跨梯数比较](figures/different_count_comparison_policies.png)

![跨梯数消融](figures/different_count_comparison_ablation.png)

![全部未见布局比较](figures/all_unseen_comparison_policies.png)
"""
    (OUTPUT/"REPORT.md").write_text(text,encoding="utf-8")


def export_workbook(summary,pairs,assessment):
    names={"same_count_unseen_spacing":"三梯跨门距","different_count":"跨梯数",
           "all_unseen_balanced":"全部其他布局","same_layout":"同布局新客流"}
    with pd.ExcelWriter(OUTPUT/"all_training_spacings_comparison.xlsx",engine="openpyxl") as writer:
        for scope,name in names.items():
            wide_table(summary,scope).to_excel(writer,sheet_name=name)
        assessment.to_excel(writer,sheet_name="相对竞争力",index=False)
        pairs.to_excel(writer,sheet_name="配对差异及区间",index=False)
        summary.to_excel(writer,sheet_name="完整均值标准差区间",index=False)
        pd.DataFrame({"说明":[
            "单位为秒；每列是单一三梯训练源的门中心距，所有方法使用相同训练子集。",
            "三梯跨门距表排除各列自身尺寸，列间目标尺寸集合不同；行内方法比较严格配对。",
            "跨梯数表对所有训练源使用相同9个二/四梯目标，梯数各占50%。",
            "全部其他布局按梯数等权，不含同源同门距三梯及原R目标。",
            "本轮源排名是已查看测试集后的探索性补充；原验证选中的M2不改变。",
            "Oracle不可部署；T1/T2/T3分别对应最近门、最短队列、最小情境成本。",
            "未在目标布局再训练或调参；区间按配对客流聚类，多个比较未经校正。",
        ]}).to_excel(writer,sheet_name="阅读说明",index=False)
        for sheet in writer.book.worksheets:
            sheet.freeze_panes="B2"
            sheet.column_dimensions["A"].width=32
            for column in list(sheet.columns)[1:]:
                sheet.column_dimensions[column[0].column_letter].width=18


def main():
    for name in ["models","outcomes","figures"]:(OUTPUT/name).mkdir(parents=True,exist_ok=True)
    jobs=[(source,r) for source in SOURCES for r in range(10)]
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context("spawn")) as executor:
        futures=[executor.submit(evaluate_job,job) for job in jobs]
        for i,future in enumerate(as_completed(futures),1):print(f"All-model source experiment {i}/70: {future.result()}",flush=True)
    summary,pairs,layouts,assessment=analyze()
    summary.to_csv(OUTPUT/"summary.csv",index=False)
    pairs.to_csv(OUTPUT/"paired_comparisons.csv",index=False)
    layouts.to_csv(OUTPUT/"per_target_layout.csv",index=False)
    assessment.to_csv(OUTPUT/"source_competitiveness.csv",index=False)
    paired_source_audit()
    plots(summary)
    write_report(summary,pairs,assessment)
    export_workbook(summary,pairs,assessment)
    (OUTPUT/"protocol.json").write_text(json.dumps(dict(source_layouts=7,
        training_elevator_count=3,training_scenes_per_repeat=120,repeats=10,
        methods_per_source=17,test_geometric_scenes_per_repeat=1080,
        test_conditions_per_car_count=60,common_cross_count_targets=9,
        new_test_based_source_selection=False,all_original_results_preserved=True),indent=2))


if __name__=="__main__":main()

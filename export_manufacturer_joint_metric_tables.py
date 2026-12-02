#!/usr/bin/env python3
"""Join archived task-time and social-exposure results without refitting."""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
import json

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "manufacturer_all_source_model_comparison_v1"
OUTPUT = ROOT / "manufacturer_joint_metric_tables_v1"
METHODS = {
    "ours_three_term": "Ours",
    "rf_terms": "RF：三个公式项",
    "rf_observable": "RF：全部可观察特征",
    "ridge_observable": "Ridge",
    "gradient_boosting_observable": "GBDT",
    "mlp_observable": "MLP",
    "pairwise_ltr_observable": "LTR",
    "movement_only": "最近门／仅第一项",
    "occupancy_only": "最短队列／仅第二项",
    "context_only": "最小情境成本／仅第三项",
    "minimax": "Minimax",
    "nearest_car": "最近轿厢楼层",
    "random_50": "随机：50种子平均",
    "oracle": "全知参考（不可部署）",
    "without_movement": "消融：删除第一项",
    "without_occupancy": "消融：删除第二项",
    "without_context": "消融：删除第三项",
}


def readable_table(table):
    shown = table.copy()
    for column in shown.columns:
        if pd.api.types.is_numeric_dtype(shown[column]):
            places = 4 if column == "训练门中心距/m" else 3
            quantum = Decimal(1).scaleb(-places)
            shown[column] = shown[column].map(
                lambda value: f"{Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP):.{places}f}")
    return shown.to_markdown(index=False, disable_numparse=True,
                            colalign=("right", "left", "right", "right", "right", "right"))


def format_workbook(writer):
    for sheet in writer.book.worksheets:
        sheet.freeze_panes = "C2" if sheet.title != "阅读说明" else "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_view.zoomScale = 85
        sheet.row_dimensions[1].height = 46
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="334F67")
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for column in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(column)].width = 21 if column > 2 else (16 if column == 1 else 27)
        for cells in sheet.iter_rows(min_row=2):
            ours = any(cell.value == "Ours" for cell in cells[:3])
            oracle = any(cell.value == METHODS["oracle"] for cell in cells[:3])
            for cell in cells:
                if isinstance(cell.value, (int, float)):
                    cell.number_format = "0.000" if cell.column != 1 else "0.0000"
                cell.alignment = Alignment(vertical="center")
                if ours:
                    cell.fill = PatternFill("solid", fgColor="E4EFE9")
                    cell.font = Font(bold=True)
                elif oracle:
                    cell.fill = PatternFill("solid", fgColor="EEF0F2")
        if sheet.title == "阅读说明":
            sheet.column_dimensions["A"].width = 26
            sheet.column_dimensions["B"].width = 120
            for row in sheet.iter_rows(min_row=2):
                sheet.row_dimensions[row[0].row].height = 42
                for cell in row:
                    cell.alignment = Alignment(wrap_text=True, vertical="center")
        if sheet.title == "M3四档数据量双指标":
            for row in sheet.iter_rows(min_row=2):
                row[1].number_format = "0%"


def main():
    OUTPUT.mkdir(exist_ok=True)
    profiles = json.loads((ROOT / "manufacturer_layout_transfer_results_v1" / "layout_sources.json").read_text())
    pitch = {profile["profile"]: profile["pitch"] for profile in profiles}
    sources = sorted(pitch, key=pitch.get)
    summary = pd.read_csv(INPUT / "summary.csv")
    detail = pd.read_csv(INPUT / "per_target_layout.csv")
    lookup = summary.set_index(["source", "method_key", "scope", "metric"])["mean"]
    cells = detail.set_index(["source", "method_key", "layout_key"])
    main_rows, wide_rows, detail_rows = [], [], []
    for source in sources:
        for method, label in METHODS.items():
            row = {"训练门中心距/m": pitch[source], "模型/策略": label}
            for scope, prefix in (("same_layout", "同布局"), ("same_count_unseen_spacing", "其他三梯门距")):
                row[f"{prefix}耗时/s"] = lookup.loc[(source, method, scope, "trip_time")]
                row[f"{prefix}社交暴露/s"] = lookup.loc[(source, method, scope, "social_exposure")]
            main_rows.append(row)
            wide = dict(row)
            for target in sources:
                selected = cells.loc[(source, method, f"{target}_3cars")]
                tag = f"目标{pitch[target]:.4f}m"
                wide[f"{tag}耗时/s"] = selected.mean_trip_time
                wide[f"{tag}社交暴露/s"] = selected.mean_social_exposure
                detail_rows.append({"训练门中心距/m": pitch[source], "模型/策略": label,
                    "测试门中心距/m": pitch[target], "关系": "同布局" if source == target else "冻结跨门距",
                    "平均耗时/s": selected.mean_trip_time, "平均社交暴露/s": selected.mean_social_exposure,
                    "目标尺寸来源": "原合成参考" if target == "R" else "厂家图纸推导",
                    "纳入其他门距汇总": target != "R" and source != target})
            # Independent recomputation of the published aggregate from the
            # explicitly displayed target cells; R is not a manufacturer target.
            targets = [target for target in sources if target != "R" and target != source]
            for metric, original in (("mean_trip_time", "其他三梯门距耗时/s"),
                                     ("mean_social_exposure", "其他三梯门距社交暴露/s")):
                expected = np.mean([cells.loc[(source, method, f"{target}_3cars"), metric] for target in targets])
                np.testing.assert_allclose(row[original], expected, rtol=0, atol=1e-10)
            wide_rows.append(wide)
    main_table = pd.DataFrame(main_rows)
    wide_table = pd.DataFrame(wide_rows)
    detail_table = pd.DataFrame(detail_rows)
    assert len(main_table) == 119 and len(detail_table) == 833
    assert not main_table.isna().any().any() and not wide_table.isna().any().any()
    main_table.to_csv(OUTPUT / "joint_metric_summary.csv", index=False)
    wide_table.to_csv(OUTPUT / "joint_metric_all_target_spacings.csv", index=False)
    detail_table.to_csv(OUTPUT / "joint_metric_target_details.csv", index=False)
    notes = [
        ("范围", "全部7个训练源、17种策略；每源只用三部电梯训练。两个指标均为独立测试均值，不是训练集内拟合成绩。"),
        ("训练与测试", "100%训练档：每次120场，重复10次；同布局60个独立客流，不同三梯门距复用相同60个测试客流。不将10次重复或几何版本当作新的独立测试场景。"),
        ("同布局", "训练与测试的电梯数、门中心距相同，只更换为独立测试客流。"),
        ("其他三梯门距", "冻结每次训练出的模型与权重，平均其余厂家三梯目标尺寸。厂家训练源排除自身，平均5种；2.5m原参考源平均全部6种厂家尺寸。"),
        ("2.5m目标", "原2.5m合成参考在逐门距明细中完整保留，但不计入厂家其他门距平均。不要把平均5/6种目标误写成所有列使用同一目标集合。"),
        ("两个指标", "耗时为释放到目标楼层的总时间；社交暴露为登梯前个人空间侵入强度的时间积分（秒），不是主观问卷舒适度。两者均越小越好。"),
        ("基线与消融", "包含Ours、6学习基线、3单项/对应启发式、Minimax、最近轿厢、随机50种子均值、Oracle、3双项消融；单项策略不重复计数。Oracle不可部署。"),
        ("宽表读法", "一张表内前六列同时列出同布局/其他门距两个指标；后十四列是7个具体目标间距的耗时和社交暴露。训练间距等于目标间距的格是同布局，不是泛化。"),
        ("跨梯数", "二梯/四梯共同目标指标另列附表，避免和只改变门距的三梯实验混淆；该汇总按梯数等权。"),
        ("数据量附表", "10%/20%/50%/100%仅M3源已完整补跑，附表按训练比例、模型、目标范围同时列出两指标，不能当作七种源均已补跑。"),
        ("统计与选源", "这是已有测试结果的汇总，不做重新拟合或选优。M3是事后探索性候选；原验证选源仍为M2。表中均值最低不代表显著最优或统计等效。"),
    ]
    extra = []
    for source in sources:
        for method, label in METHODS.items():
            extra.append({"训练门中心距/m": pitch[source], "模型/策略": label,
                "二四梯耗时/s": lookup.loc[(source, method, "different_count", "trip_time")],
                "二四梯社交暴露/s": lookup.loc[(source, method, "different_count", "social_exposure")]})
    with pd.ExcelWriter(OUTPUT / "全部模型_训练门距与测试门距_双指标.xlsx", engine="openpyxl") as writer:
        wide_table.to_excel(writer, sheet_name="全部模型同表含逐门距", index=False)
        main_table.to_excel(writer, sheet_name="六列简明总表", index=False)
        detail_table.to_excel(writer, sheet_name="逐目标长表", index=False)
        pd.DataFrame(extra).to_excel(writer, sheet_name="跨二四梯双指标", index=False)
        fraction_path = ROOT / "manufacturer_m3_data_efficiency_results_v1" / "summary.csv"
        if fraction_path.exists():
            fraction = pd.read_csv(fraction_path)
            joined = fraction.pivot(index=["scope", "fraction", "training_scenes", "method_key"], columns="metric", values="mean").reset_index()
            joined["method_key"] = joined.method_key.map(METHODS)
            joined = joined.rename(columns={"scope":"测试范围", "fraction":"训练比例", "training_scenes":"训练场景数", "method_key":"模型/策略", "trip_time":"平均耗时/s", "social_exposure":"平均社交暴露/s"})
            joined.to_excel(writer, sheet_name="M3四档数据量双指标", index=False)
        pd.DataFrame(notes, columns=["项目", "说明"]).to_excel(writer, sheet_name="阅读说明", index=False)
        format_workbook(writer)
    heading = ["# 全部模型：训练门距、同布局与跨门距双指标总表", "",
        "所有结果为100%训练档（120场）、10次重复训练后的独立测试均值。这里的“同布局”不是训练集内成绩。耗时和社交暴露的单位均为秒，越小越好。", "",
        "前两项是同布局新客流测试，后两项是冻结后的其他厂家三梯门距测试；没有混入二梯/四梯。七个训练源、十七种策略共119行，放在下面同一张表中。", "",
        "厂家源跨门距平均5个其他厂家尺寸，2.5m源平均全部6个厂家尺寸，因此跨源目标集合不完全相同；各源内所有策略仍严格配对。具体目标包括1.8000、1.9500、2.2500、2.3876、2.6924、3.0226m，排除各自训练尺寸；原2.5m目标另外保留在Excel逐门距列，不混入上述平均。", "",
        "[Excel：同一张表同时包含汇总和7个具体目标门距的两个指标](全部模型_训练门距与测试门距_双指标.xlsx)", "",
        readable_table(main_table), "",
        "## 说明", "",
        *[f"- {title}：{description}" for title, description in notes], "",
        "原始来源为manufacturer_all_source_model_comparison_v1/summary.csv和per_target_layout.csv；本次只整理，不重新训练，不修改论文或旧结果。", ""]
    (OUTPUT / "REPORT.md").write_text("\n".join(heading), encoding="utf-8")
    (OUTPUT / "validation_checks.json").write_text(json.dumps(dict(training_sources=7, unique_methods=17,
        joint_summary_rows=len(main_table), per_target_detail_rows=len(detail_table),
        displayed_test_spacings=7, aggregate_recomputed_from_target_details=True,
        maximum_allowed_roundtrip_error=1e-10, no_missing_values=True,
        previous_results_unchanged=True), indent=2), encoding="utf-8")
    print(readable_table(main_table))
    print(f"\nSaved {OUTPUT}")


if __name__ == "__main__":
    main()

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np


# 绘制两组指标的直方图
'''
读取模型评估结果的 CSV 文件，绘制两组性能指标的直方图，比较不同模型在不同数据比例下的表现。
第一组指标包括：准确率、精确率、召回率、F1指标
第二组指标包括：平衡准确率、F2分数、MCC、G-Mean
每组指标绘制成 2x2 的子图，横轴为模型名称，不同数据比例用不同颜色表示。
'''

# 读取 CSV 文件
df = pd.read_csv('selected_models_evaluation_results.csv', encoding='gbk')

# 设置图片清晰度
plt.rcParams['figure.dpi'] = 300

# Set style
plt.rcParams.update({'font.size': 10})
sns.set_style("whitegrid")

# --- Model name mapping to English ---
model_name_mapping = {
    "公式模型": "Formula Model",
    "Logistic Regression": "Logistic Regression",
    # "Random Forest": "Random Forest",
    "XGBoost": "XGBoost",
    # "LightGBM": "LightGBM",
    # "CatBoost": "CatBoost",
    # "MLP二分类 (加权交叉熵)": "MLP Classifier",
    # "CNN二分类 (加权交叉熵)": "CNN Classifier"
    "FT-Transformer": "FT-Transformer",
    "NeuroGBM 2.0": "NeuroGBM 2.0",
    "ConTextTab": "ConTextTab"
    
}

# 筛选出 model_name_mapping 中指定的模型数据
df = df[df['模型名称'].isin(model_name_mapping.keys())]

# Prepare plot dataframe
plot_df = df.copy()
plot_df['Model'] = plot_df['模型名称'].map(model_name_mapping).fillna(plot_df['模型名称'])

# --- 第一组指标（准确率、精确率、召回率、f1指标）的映射 ---
metric_mapping_1 = {
    '测试准确率': 'Accuracy',
    '测试精确率': 'Precision',
    '测试召回率': 'Recall',
    '测试F1': 'F1-Score'
}
metrics_ch_1 = list(metric_mapping_1.keys())
metrics_eng_1 = [metric_mapping_1[m] for m in metrics_ch_1]

# --- 第二组指标（平衡准确率、F2分数、MCC、G-Mean）的映射 ---
metric_mapping_2 = {
    '平衡准确率': 'Balanced Accuracy',
    'F2分数': 'F2-Score',
    'MCC': 'MCC',
    'G-Mean': 'G-Mean'
}
metrics_ch_2 = list(metric_mapping_2.keys())
metrics_eng_2 = [metric_mapping_2[m] for m in metrics_ch_2]

# Convert to percentage (除了MCC)
for m in metrics_ch_1 + metrics_ch_2:
    if m != 'MCC':  # MCC的范围是-1到1，不转换为百分比
        plot_df[m] = plot_df[m] * 100

# Data size for hue
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())

# --- 绘制第一组指标的 2x2 子图 ---
plt.figure(figsize=(20, 12))
for i, (metric_ch, metric_eng) in enumerate(zip(metrics_ch_1, metrics_eng_1), 1):
    plt.subplot(2, 2, i)

    # Drop NaN 
    data = plot_df.dropna(subset=[metric_ch]).copy()

    ax = sns.barplot(
        data=data,
        x='Model',
        y=metric_ch,
        hue='Data Size (%)',
        palette='Set2',
        edgecolor='black',
        linewidth=0.6,
        hue_order=hue_order
    )

    # Annotate bars with values
    for patch in ax.patches:
        height = patch.get_height()
        if not np.isnan(height):
            if metric_ch == 'MCC':
                # 对于MCC指标，将数值往上调整一点，这里设置为0.01
                ax.text(
                    patch.get_x() + patch.get_width() / 2,
                    height + 0.01,
                    f'{height:.3f}',
                    ha='center', va='bottom',
                    fontsize=8, fontweight='bold'
                )
            else:
                ax.text(
                    patch.get_x() + patch.get_width() / 2,
                    height + 0.5,
                    f'{height:.1f}',
                    ha='center', va='bottom',
                    fontsize=8, fontweight='bold'
                )

    plt.title(f'{metric_eng} vs Data Size', fontsize=12, fontweight='bold')
    plt.ylabel(f'{metric_eng} (%)' if metric_ch != 'MCC' else metric_eng, fontsize=10)
    plt.xlabel('Model', fontsize=10)
    plt.xticks(rotation=30, ha='right', fontsize=8)

    # 设置Y轴范围
    if metric_ch != 'MCC':
        plt.ylim(0, 100)
    else:
        plt.ylim(-1, 1)

    if i == 1:  # Only show legend once
        plt.legend(title='Data Size (%)', title_fontsize=8, fontsize=7,
                   bbox_to_anchor=(0, 1.02, 1, 0.2), loc='lower left', ncol=4)
    else:
        ax.legend_.remove()  # Remove duplicate legends

    plt.grid(axis='y', linestyle='--', alpha=0.7)

plt.tight_layout(rect=[0, 0, 1, 0.95])  # Make room for legend if needed
plt.savefig('model_performance_metrics_histogram_1.png', dpi=300, bbox_inches='tight')

# --- 绘制第二组指标的 2x2 子图 ---
plt.figure(figsize=(20, 12))
for i, (metric_ch, metric_eng) in enumerate(zip(metrics_ch_2, metrics_eng_2), 1):
    plt.subplot(2, 2, i)

    # Drop NaN 
    data = plot_df.dropna(subset=[metric_ch]).copy()

    ax = sns.barplot(
        data=data,
        x='Model',
        y=metric_ch,
        hue='Data Size (%)',
        palette='Set2',
        edgecolor='black',
        linewidth=0.6,
        hue_order=hue_order
    )

    # Annotate bars with values
    for patch in ax.patches:
        height = patch.get_height()
        if not np.isnan(height):
            if metric_ch == 'MCC':
                # 对于MCC指标，将数值往上调整一点，这里设置为0.01
                ax.text(
                    patch.get_x() + patch.get_width() / 2,
                    height + 0.01,
                    f'{height:.3f}',
                    ha='center', va='bottom',
                    fontsize=8, fontweight='bold'
                )
            else:
                ax.text(
                    patch.get_x() + patch.get_width() / 2,
                    height + 0.5,
                    f'{height:.1f}',
                    ha='center', va='bottom',
                    fontsize=8, fontweight='bold'
                )

    plt.title(f'{metric_eng} vs Data Size', fontsize=12, fontweight='bold')
    plt.ylabel(f'{metric_eng} (%)' if metric_ch != 'MCC' else metric_eng, fontsize=10)
    plt.xlabel('Model', fontsize=10)
    plt.xticks(rotation=30, ha='right', fontsize=8)

    # 设置Y轴范围
    if metric_ch != 'MCC':
        plt.ylim(0, 100)
    else:
        plt.ylim(-1, 1)

    if i == 1:  # Only show legend once
        plt.legend(title='Data Size (%)', title_fontsize=8, fontsize=7,
                   bbox_to_anchor=(0, 1.02, 1, 0.2), loc='lower left', ncol=4)
    else:
        ax.legend_.remove()  # Remove duplicate legends

    plt.grid(axis='y', linestyle='--', alpha=0.7)

plt.tight_layout(rect=[0, 0, 1, 0.95])  # Make room for legend if needed
plt.savefig('model_performance_metrics_histogram_2.png', dpi=300, bbox_inches='tight')

plt.show()
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

# 读取 CSV 文件
df = pd.read_csv('selected_models_evaluation_results_new_1208.csv')

# 设置图片清晰度
plt.rcParams['figure.dpi'] = 300

# Set style
plt.rcParams.update({'font.size': 10})
sns.set_style("whitegrid")

# --- Model name mapping to English ---
model_name_mapping = {
    "公式模型": "Formula Model",
    "Logistic Regression": "Logistic Regression",
    "XGBoost": "XGBoost",
    # "FT-Transformer": "FT-Transformer",
    "TabTransformer V2": "TabTransformer",
    "NeuroGBM 2.0": "NeuroGBM 2.0",
    "ConTextTab": "ConTextTab"
}

# 筛选出 model_name_mapping 中指定的模型数据
df = df[df['模型名称'].isin(model_name_mapping.keys())]

# Prepare plot dataframe
plot_df = df.copy()
plot_df['Model'] = plot_df['模型名称'].map(model_name_mapping).fillna(plot_df['模型名称'])

# --- 六个核心指标的映射 ---
metric_mapping = {
    "测试准确率": "Accuracy",
    '平衡准确率': 'Balanced Accuracy',
    '测试召回率': 'Recall', 
    '测试F1': 'F1-Score',
    'MCC': 'MCC',
    # 'G-Mean': 'G-Mean'
    "测试AUC": "AUC-ROC"
}
metrics_ch = list(metric_mapping.keys())
metrics_eng = [metric_mapping[m] for m in metrics_ch]

# Convert to percentage (除了MCC和AUC)
for m in metrics_ch:
    if m not in ['MCC', '测试AUC']:  # MCC和AUC的范围是-1到1和0-1，不转换为百分比
        plot_df[m] = plot_df[m] * 100

# Data size for hue
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())

# --- 绘制六个指标的 2x3 子图 ---
plt.figure(figsize=(24, 12))  # 调整图形大小以适应2x3布局

for i, (metric_ch, metric_eng) in enumerate(zip(metrics_ch, metrics_eng), 1):
    plt.subplot(2, 3, i)  # 2行3列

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
            if metric_ch in ['MCC', '测试AUC']:
                # 对于MCC和AUC指标，将数值往上调整一点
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

    plt.title(f'{metric_eng}', fontsize=12, fontweight='bold')
    
    # 设置Y轴标签
    if metric_ch in ['MCC', '测试AUC']:
        plt.ylabel(metric_eng, fontsize=10)
    else:
        plt.ylabel(f'{metric_eng} (%)', fontsize=10)
        
    plt.xlabel('Model', fontsize=10)
    plt.xticks(rotation=30, ha='right', fontsize=8)

    # 设置Y轴范围
    if metric_ch == 'MCC':
        plt.ylim(-1, 1)
    elif metric_ch == '测试AUC':
        plt.ylim(0, 1)
    else:
        plt.ylim(0, 100)

    # 只在第一个子图显示图例
    if i == 1:
        plt.legend(title='Data Size (%)', title_fontsize=8, fontsize=7,
                   bbox_to_anchor=(0, 1.02, 1, 0.2), loc='lower left', ncol=4)
    else:
        if ax.legend_:
            ax.legend_.remove()  # 移除重复的图例

    plt.grid(axis='y', linestyle='--', alpha=0.7)

plt.tight_layout(rect=[0, 0, 1, 0.95])  # 为图例留出空间
plt.savefig('six_metrics_comparison_1208.png', dpi=300, bbox_inches='tight')
plt.show()
import pandas as pd
import numpy as np
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, brier_score_loss
)
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
import warnings
import math
from functools import lru_cache
import random
import matplotlib.pyplot as plt
import seaborn as sns
import time
warnings.filterwarnings('ignore')

# 神经网络相关导入
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, BatchNormalization, Input, Conv1D, Flatten
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2
import joblib




# 全部模型评估--5折交叉验证--旧的训练方法（没有加上不平衡数据的策略）--新的评估指标（76个数据集）
# 新增指标：Top-3准确率，MRR，Brier分数，推理时间




# 固定随机种子
np.random.seed(42)
random.seed(42)
tf.random.set_seed(42)

# ==========================================================
# --- 0. 公式模型配置 ---
# ==========================================================
FIXED_FORMULA_WEIGHTS = {
    'op': np.float64(0.18),
    'ac': np.float64(0.51),
    'ps': np.float64(0.26),
    'sec': np.float64(0.05)
}

@lru_cache(maxsize=None)
def get_elevator_config(rows, cols):
    rows, cols = int(rows), int(cols)
    coords = {i * cols + j + 1: (j, i) for i in range(rows) for j in range(cols)}
    return coords

def is_wall(pos, rows, cols):
    rows, cols = int(rows), int(cols)
    pos = int(pos)
    config = get_elevator_config(rows, cols)
    if pos not in config: return 0.0
    x, y = config[pos]
    is_corner_flag = (x == 0 or x == cols - 1) and (y == 0 or y == rows - 1)
    on_wall_flag = (x == 0 or x == cols - 1 or y == 0 or y == rows - 1)
    return 1.0 if on_wall_flag and not is_corner_flag else 0.0

def u_op(is_button_pos, dist_to_button):
    return (0.5 * is_button_pos) + (1.0 / (0.1 + dist_to_button))

def u_ac(path_length_from_door, cols):
    center = 0.5 * cols
    return 1.0 / (1.0 + math.exp(-2 * (path_length_from_door - center)))

def u_ps(min_dist_to_occupied, rows, cols):
    if min_dist_to_occupied is None or np.isnan(min_dist_to_occupied):
        min_dist_to_occupied = int(rows) * int(cols)
    diagonal = math.sqrt(int(rows)**2 + int(cols)**2)
    return min_dist_to_occupied / diagonal if diagonal > 0 else 0

def u_sec(is_corner, pos, rows, cols):
    return (0.5 * is_corner) + (0.2 * is_wall(pos, rows, cols))

def calculate_total_score(row, weights):
    pos = row['option_pos']
    score = (
        weights['op'] * u_op(row['is_button_pos'], row['dist_to_button']) +
        weights['ac'] * u_ac(row['path_length_from_door'], row['cols']) +
        weights['ps'] * u_ps(row['min_dist_to_occupied'], row['rows'], row['cols']) +
        weights['sec'] * u_sec(row['is_corner'], pos, row['rows'], row['cols'])
    )
    return score

# ==========================================================
# --- 1. 数据准备 ---
# ==========================================================
print("加载数据...")
try:
    df_full = pd.read_csv('training_dataset_merge_new.csv')
    df_full['rows'] = df_full['rows'].astype(int)
    df_full['cols'] = df_full['cols'].astype(int)
except FileNotFoundError:
    print("错误: 'training_dataset_merge_new.csv' 未找到。")
    exit()

def create_ranking_targets(df):
    df_rank = df.copy()
    df_rank['is_best_position'] = 0
    best_positions = df_rank.groupby('scenario_id')['popularity_score'].idxmax()
    df_rank.loc[best_positions, 'is_best_position'] = 1
    df_rank['in_reasonable_set'] = 0
    for scenario in df_rank['scenario_id'].unique():
        scenario_mask = df_rank['scenario_id'] == scenario
        scenario_data = df_rank[scenario_mask]
        max_score = scenario_data['popularity_score'].max()
        if max_score >= 0.8:
            best_pos = scenario_data['popularity_score'].idxmax()
            df_rank.loc[best_pos, 'in_reasonable_set'] = 1
        else:
            threshold = max_score * 0.76
            reasonable_positions = scenario_data[scenario_data['popularity_score'] >= threshold].index
            df_rank.loc[reasonable_positions, 'in_reasonable_set'] = 1
    return df_rank

df_full = create_ranking_targets(df_full)
all_scenario_ids = df_full['scenario_id'].unique()
np.random.shuffle(all_scenario_ids)  # 随机打乱

# 数据比例
data_ratios = [0.10, 0.20, 0.50, 1.0]
selected_features = [
    'layout_category', 'dist_to_door', 'dist_to_button',
    'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
    'is_button_pos', 'rows', 'cols', 'option_pos'
]
X_ml_features = [f for f in selected_features if f != 'option_pos']

# 存储所有结果
all_results_list = []

# ==========================================================
# --- 2. 评估函数（增强版）---
# ==========================================================

def compute_ranking_metrics(groups, y_true, scores, y_reasonable, X_with_pos):
    # === 安全处理 groups 类型 ===
    if isinstance(groups, pd.DataFrame):
        if 'scenario_id' in groups.columns:
            groups = groups['scenario_id']
        else:
            raise ValueError("groups is DataFrame but missing 'scenario_id'")
    elif not isinstance(groups, pd.Series):
        groups = pd.Series(groups, index=y_true.index)
    
    # 确保长度一致
    assert len(groups) == len(y_true), f"Length mismatch: groups={len(groups)}, y_true={len(y_true)}"
    
    scenario_predictions = []
    top3_correct = []
    mrr_list = []
    reasonable_truth_list = []
    
    for scenario in groups.unique():
        mask = (groups == scenario)
        sub_y_true = y_true[mask]
        sub_scores = scores[mask]
        sub_reasonable = y_reasonable[mask]
        sub_X = X_with_pos[mask]
        
        if sub_y_true.empty:
            continue
            
        # 真实最佳位置
        true_best_idx = sub_y_true[sub_y_true == 1].index
        if len(true_best_idx) == 0:
            continue
        true_best_pos = X_with_pos.loc[true_best_idx[0], 'option_pos']
        
        # 排序
        positions = sub_X['option_pos'].values
        sorted_idx = np.argsort(-sub_scores)
        ranked_positions = positions[sorted_idx]
        
        # Top-1
        pred_best = ranked_positions[0]
        scenario_predictions.append(1 if pred_best == true_best_pos else 0)
        
        # Top-3
        top3_correct.append(1 if true_best_pos in ranked_positions[:3] else 0)
        
        # MRR
        rank = np.where(ranked_positions == true_best_pos)[0]
        mrr_list.append(1.0 / (rank[0] + 1) if len(rank) > 0 else 0.0)
        
        # Reasonable
        pred_best_global_idx = sub_X.index[sorted_idx[0]]
        reasonable_truth_list.append(y_reasonable.loc[pred_best_global_idx])
    
    n = len(scenario_predictions)
    if n == 0:
        return {'acc': 0, 'top3_acc': 0, 'mrr': 0, 'reasonable_acc': 0, 'n_scenarios': 0}
    
    return {
        'acc': np.mean(scenario_predictions),
        'top3_acc': np.mean(top3_correct),
        'mrr': np.mean(mrr_list),
        'reasonable_acc': np.mean(reasonable_truth_list),
        'n_scenarios': n
    }


def evaluate_fixed_formula_model_local(X_data, y_best, y_reasonable, groups, fixed_weights):
    start_time = time.time()
    n_scenarios_total = len(groups.unique())
    
    # 计算公式得分
    test_scores = X_data.apply(lambda row: calculate_total_score(row, fixed_weights), axis=1).values
    
    # 使用统一指标计算函数
    metrics = compute_ranking_metrics(
        X_data.copy(), y_best, test_scores, y_reasonable, X_data
    )
    
    inference_time = (time.time() - start_time) * 1000 / n_scenarios_total if n_scenarios_total > 0 else 0
    
    return {
        "模型类型": "公式模型",
        "模型名称": "公式模型 (固定权重)",
        "测试准确率": metrics['acc'],
        "测试Top3准确率": metrics['top3_acc'],
        "测试MRR": metrics['mrr'],
        "测试合理集准确率": metrics['reasonable_acc'],
        "测试AUC": np.nan,
        "测试Brier Score": np.nan,
        "平均推理时间(ms/场景)": inference_time,
        "评估场景数": metrics['n_scenarios']
    }

def evaluate_traditional_models_local(X_ml, X_with_pos, y_best, y_reasonable, models_dict, groups):
    results = []
    for name, model in models_dict.items():
        if '是否最佳' not in name: 
            continue
        
        # 设置类别权重
        if hasattr(model, 'scale_pos_weight'):
            pos_ratio = (y_best == 1).mean()
            if pos_ratio > 0: 
                model.set_params(scale_pos_weight=(1 - pos_ratio) / pos_ratio)

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_ml)
        
        # 动态设置 n_splits
        n_groups = len(groups.unique())
        n_splits = min(5, n_groups) if n_groups > 1 else 2
        
        group_kfold = GroupKFold(n_splits=n_splits)
        fold_metrics = {'acc': [], 'top3_acc': [], 'mrr': [], 'reasonable_acc': [], 'auc': [], 'brier': [], 'time': []}

        for train_idx, test_idx in group_kfold.split(X_scaled, y_best, groups):
            X_train, X_test = X_scaled[train_idx], X_scaled[test_idx]
            y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
            y_test_reasonable = y_reasonable.iloc[test_idx]
            groups_test = groups.iloc[test_idx]
            X_test_with_pos = X_with_pos.iloc[test_idx]

            # 训练
            model.fit(X_train, y_train)
            
            # 预测
            start_infer = time.time()
            if hasattr(model, 'predict_proba'):
                y_pred_proba = model.predict_proba(X_test)[:, 1]
                y_pred = (y_pred_proba > 0.5).astype(int)
            else:
                y_pred = model.predict(X_test)
                y_pred_proba = y_pred  # 无概率时用预测值代替（Brier会不准）
            infer_time = time.time() - start_infer

            # 排序指标
            ranking_res = compute_ranking_metrics(
                X_test_with_pos.copy(), y_test, y_pred_proba, y_test_reasonable, X_with_pos
            )
            
            # AUC 和 Brier（仅当有概率时）
            if hasattr(model, 'predict_proba'):
                try:
                    auc_val = roc_auc_score(y_test, y_pred_proba)
                    brier_val = brier_score_loss(y_test, y_pred_proba)
                except:
                    auc_val = np.nan
                    brier_val = np.nan
            else:
                auc_val = np.nan
                brier_val = np.nan

            # 记录
            fold_metrics['acc'].append(ranking_res['acc'])
            fold_metrics['top3_acc'].append(ranking_res['top3_acc'])
            fold_metrics['mrr'].append(ranking_res['mrr'])
            fold_metrics['reasonable_acc'].append(ranking_res['reasonable_acc'])
            fold_metrics['auc'].append(auc_val)
            fold_metrics['brier'].append(brier_val)
            fold_metrics['time'].append(infer_time * 1000 / len(groups_test.unique()) if len(groups_test.unique()) > 0 else 0)

        # 平均
        avg_time = np.mean(fold_metrics['time']) if fold_metrics['time'] else 0
        results.append({
            "模型类型": "传统模型",
            "模型名称": name,
            "测试准确率": np.mean(fold_metrics['acc']),
            "测试Top3准确率": np.mean(fold_metrics['top3_acc']),
            "测试MRR": np.mean(fold_metrics['mrr']),
            "测试合理集准确率": np.mean(fold_metrics['reasonable_acc']),
            "测试AUC": np.nanmean(fold_metrics['auc']),
            "测试Brier Score": np.nanmean(fold_metrics['brier']),
            "平均推理时间(ms/场景)": avg_time,
            "评估场景数": ranking_res['n_scenarios']
        })
    return results

def evaluate_nn_model_local(model_creator, X_ml, X_with_pos, y_best, y_reasonable, groups, epochs=100, batch_size=32):
    n_groups = len(groups.unique())
    n_splits = min(5, n_groups) if n_groups > 1 else 2
    group_kfold = GroupKFold(n_splits=n_splits)
    fold_metrics = {'acc': [], 'top3_acc': [], 'mrr': [], 'reasonable_acc': [], 'auc': [], 'brier': [], 'time': []}
    is_cnn = 'cnn' in model_creator.__name__.lower()

    for train_idx, test_idx in group_kfold.split(X_ml, y_best, groups):
        X_train, X_test = X_ml.iloc[train_idx], X_ml.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]
        X_test_with_pos = X_with_pos.iloc[test_idx]

        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        if is_cnn:
            X_train_scaled = np.expand_dims(X_train_scaled, axis=2)
            X_test_scaled = np.expand_dims(X_test_scaled, axis=2)

        model = model_creator(X_train.shape[1])
        early_stop = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True, verbose=0)
        reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=5, min_lr=1e-6, verbose=0)
        model.fit(X_train_scaled, y_train, validation_data=(X_test_scaled, y_test),
                  epochs=epochs, batch_size=batch_size, callbacks=[early_stop, reduce_lr], verbose=0)

        start_infer = time.time()
        y_pred_proba = model.predict(X_test_scaled, verbose=0).flatten()
        infer_time = time.time() - start_infer

        # 排序指标
        ranking_res = compute_ranking_metrics(
            X_test_with_pos.copy(), y_test, y_pred_proba, y_test_reasonable, X_with_pos
        )
        
        # AUC 和 Brier
        try:
            auc_val = roc_auc_score(y_test, y_pred_proba)
            brier_val = brier_score_loss(y_test, y_pred_proba)
        except:
            auc_val = np.nan
            brier_val = np.nan

        fold_metrics['acc'].append(ranking_res['acc'])
        fold_metrics['top3_acc'].append(ranking_res['top3_acc'])
        fold_metrics['mrr'].append(ranking_res['mrr'])
        fold_metrics['reasonable_acc'].append(ranking_res['reasonable_acc'])
        fold_metrics['auc'].append(auc_val)
        fold_metrics['brier'].append(brier_val)
        fold_metrics['time'].append(infer_time * 1000 / len(groups_test.unique()) if len(groups_test.unique()) > 0 else 0)

    avg_time = np.mean(fold_metrics['time']) if fold_metrics['time'] else 0
    return {
        "模型类型": "神经网络",
        "测试准确率": np.mean(fold_metrics['acc']),
        "测试Top3准确率": np.mean(fold_metrics['top3_acc']),
        "测试MRR": np.mean(fold_metrics['mrr']),
        "测试合理集准确率": np.mean(fold_metrics['reasonable_acc']),
        "测试AUC": np.mean(fold_metrics['auc']),
        "测试Brier Score": np.mean(fold_metrics['brier']),
        "平均推理时间(ms/场景)": avg_time,
        "评估场景数": ranking_res['n_scenarios']
    }

# 神经网络创建函数
def create_mlp_binary(input_dim):
    model = Sequential([
        Input(shape=(input_dim,)),
        Dense(64, activation='relu', kernel_regularizer=l2(0.001)), BatchNormalization(), Dropout(0.3),
        Dense(32, activation='relu', kernel_regularizer=l2(0.001)), BatchNormalization(), Dropout(0.25),
        Dense(16, activation='relu'), Dropout(0.2),
        Dense(1, activation='sigmoid')
    ])
    model.compile(optimizer=Adam(learning_rate=0.0005), loss='binary_crossentropy', metrics=['accuracy'])
    return model

def create_cnn_binary(input_dim):
    model = Sequential([
        Input(shape=(input_dim, 1)),
        Conv1D(filters=16, kernel_size=2, activation='relu', padding='same'), BatchNormalization(), Dropout(0.3),
        Conv1D(filters=8, kernel_size=2, activation='relu', padding='same'), BatchNormalization(), Dropout(0.25),
        Flatten(),
        Dense(16, activation='relu'), Dropout(0.2),
        Dense(1, activation='sigmoid')
    ])
    model.compile(optimizer=Adam(learning_rate=0.0005), loss='binary_crossentropy', metrics=['accuracy'])
    return model

# 传统模型字典
traditional_models = {
    "逻辑回归 (是否最佳)": LogisticRegression(random_state=42, max_iter=1000, C=0.5),
    "随机森林分类 (是否最佳)": RandomForestClassifier(random_state=42, n_estimators=100, max_depth=6, min_samples_split=10, min_samples_leaf=5, class_weight='balanced'),
    "XGBoost分类 (是否最佳)": XGBClassifier(random_state=42, n_estimators=100, max_depth=4, learning_rate=0.1, n_jobs=-1, use_label_encoder=False, eval_metric='logloss'),
    "LightGBM分类 (是否最佳)": LGBMClassifier(random_state=42, n_estimators=100, max_depth=4, learning_rate=0.1, n_jobs=-1, verbose=-1),
}

# ==========================================================
# --- 3. 主循环：不同数据量 ---
# ==========================================================
print(f"\n📊 总场景ID数量: {len(all_scenario_ids)}")

for ratio in data_ratios:
    n_scenarios = int(len(all_scenario_ids) * ratio)
    selected_scenarios = all_scenario_ids[:n_scenarios]
    df_sub = df_full[df_full['scenario_id'].isin(selected_scenarios)].copy()
    print(f"\n{'='*60}")
    print(f"📊 评估数据比例: {ratio*100:.0f}% ({len(selected_scenarios)} 个场景, {len(df_sub)} 行)")

    y_best = df_sub['is_best_position']
    y_reasonable = df_sub['in_reasonable_set']
    X = df_sub[selected_features]  # 不含 scenario_id
    X_ml = df_sub[X_ml_features]
    groups = df_sub['scenario_id']  # ← 单括号！Series！

    # 公式模型
    formula_res = evaluate_fixed_formula_model_local(X, y_best, y_reasonable, groups, FIXED_FORMULA_WEIGHTS)
    formula_res['数据比例'] = ratio
    all_results_list.append(formula_res)

    # 传统模型
    trad_results = evaluate_traditional_models_local(X_ml, X, y_best, y_reasonable, traditional_models, groups)
    for res in trad_results:
        res['数据比例'] = ratio
        all_results_list.append(res)

    # 神经网络
    try:
        mlp_res = evaluate_nn_model_local(create_mlp_binary, X_ml, X, y_best, y_reasonable, groups, epochs=50, batch_size=32)
        mlp_res['模型名称'] = 'MLP二分类 (是否最佳)'
        mlp_res['数据比例'] = ratio
        all_results_list.append(mlp_res)

        cnn_res = evaluate_nn_model_local(create_cnn_binary, X_ml, X, y_best, y_reasonable, groups, epochs=40, batch_size=32)
        cnn_res['模型名称'] = 'CNN二分类 (是否最佳)'
        cnn_res['数据比例'] = ratio
        all_results_list.append(cnn_res)
    except Exception as e:
        print(f"NN 评估失败: {e}")

# 构建结果 DataFrame
results_df = pd.DataFrame(all_results_list)
print("\n✅ 所有评估完成！")

# 强制 AUC 和 Brier 为 numeric
results_df['测试AUC'] = pd.to_numeric(results_df['测试AUC'], errors='coerce')
results_df['测试Brier Score'] = pd.to_numeric(results_df['测试Brier Score'], errors='coerce')
results_df.loc[results_df['模型名称'] == "公式模型 (固定权重)", ['测试AUC', '测试Brier Score']] = np.nan

# ==========================================================
# --- 4. 可视化（6个核心指标）---
# ==========================================================
plt.rcParams.update({'font.size': 10})
sns.set_style("whitegrid")

model_name_mapping = {
    "公式模型 (固定权重)": "Formula Model",
    "逻辑回归 (是否最佳)": "Logistic Regression",
    "随机森林分类 (是否最佳)": "Random Forest",
    "XGBoost分类 (是否最佳)": "XGBoost",
    "LightGBM分类 (是否最佳)": "LightGBM",
    "MLP二分类 (是否最佳)": "MLP Classifier",
    "CNN二分类 (是否最佳)": "CNN Classifier"
}

plot_df = results_df.copy()
plot_df['Model'] = plot_df['模型名称'].map(model_name_mapping).fillna(plot_df['模型名称'])
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())

# 新指标列表（6个）
metric_mapping = {
    '测试准确率': 'Top-1 Accuracy',
    '测试Top3准确率': 'Top-3 Accuracy',
    '测试MRR': 'MRR',
    '测试合理集准确率': 'Best-in-Reasonable Rate',
    '测试AUC': 'AUC-ROC',
    '平均推理时间(ms/场景)': 'Inference Time (ms)'
}
metrics_ch = list(metric_mapping.keys())
metrics_eng = [metric_mapping[m] for m in metrics_ch]

# 转换为百分比（除时间外）
for m in metrics_ch:
    if m != '平均推理时间(ms/场景)':
        plot_df[m] = plot_df[m] * 100

plt.figure(figsize=(24, 12))
for i, (metric_ch, metric_eng) in enumerate(zip(metrics_ch, metrics_eng), 1):
    plt.subplot(2, 3, i)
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
    
    # 标注数值
    for patch in ax.patches:
        height = patch.get_height()
        if not np.isnan(height) and height > 0:
            txt = f'{height:.1f}' if metric_eng != 'Inference Time (ms)' else f'{height:.0f}'
            ax.text(
                patch.get_x() + patch.get_width() / 2,
                height + (0.5 if metric_eng != 'Inference Time (ms)' else 1),
                txt,
                ha='center', va='bottom',
                fontsize=8.5, fontweight='bold'
            )
    
    plt.title(f'{metric_eng} vs Data Size', fontsize=14, fontweight='bold')
    plt.ylabel(metric_eng, fontsize=12)
    plt.xlabel('Model', fontsize=12)
    plt.xticks(rotation=30, ha='right', fontsize=10)
    if metric_eng == 'Inference Time (ms)':
        plt.ylim(0, min(100, data[metric_ch].max() * 1.2))
    else:
        plt.ylim(0, 100)
    if i == 1:
        plt.legend(title='Data Size (%)', title_fontsize=8, fontsize=7,
                   bbox_to_anchor=(0, 1.02, 1, 0.2), loc='lower left', ncol=4)
    else:
        if ax.legend_:
            ax.legend_.remove()
    plt.grid(axis='y', linestyle='--', alpha=0.7)

plt.tight_layout(rect=[0, 0, 1, 0.95])
plt.savefig('model_performance_6_metrics.png', dpi=300, bbox_inches='tight')
plt.show()

# 保存结果
results_df.to_csv('model_evaluation_results_by_data_size.csv', index=False)
print("\n📊 Results saved to 'model_evaluation_results_by_data_size.csv'")
print("📈 Plot saved to 'model_performance_6_metrics.png'")
print("🎯 所有模型评估完成！")
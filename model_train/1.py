import pandas as pd
import numpy as np
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score, roc_auc_score,
    matthews_corrcoef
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
warnings.filterwarnings('ignore')

# 神经网络相关导入
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, BatchNormalization, Input, Conv1D, Flatten
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2
import joblib


# 全部模型评估--5折交叉验证旧的训练方法(没有加上不平衡数据的策略）--多了可视化4个不平衡感知指标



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
# --- 2. 不平衡感知评估指标 ---
# ==========================================================

def specificity_score(y_true, y_pred):
    """计算特异度"""
    tn = np.sum((y_true == 0) & (y_pred == 0))
    fp = np.sum((y_true == 0) & (y_pred == 1))
    return tn / (tn + fp) if (tn + fp) > 0 else 0

def fbeta_score_custom(y_true, y_pred, beta, zero_division=0):
    """计算F-beta分数"""
    prec = precision_score(y_true, y_pred, zero_division=zero_division)
    rec = recall_score(y_true, y_pred, zero_division=zero_division)
    if prec + rec == 0:
        return zero_division
    return (1 + beta**2) * (prec * rec) / (beta**2 * prec + rec)

def geometric_mean_score(y_true, y_pred):
    """计算几何平均数"""
    sensitivity = recall_score(y_true, y_pred, zero_division=0)
    specificity_val = specificity_score(y_true, y_pred)
    return np.sqrt(sensitivity * specificity_val)

def balanced_accuracy_score(y_true, y_pred):
    """计算平衡准确率"""
    sensitivity = recall_score(y_true, y_pred, zero_division=0)
    specificity_val = specificity_score(y_true, y_pred)
    return (sensitivity + specificity_val) / 2

def analyze_class_imbalance(df):
    """分析类别不平衡情况"""
    total_positions = len(df)
    best_positions = df['is_best_position'].sum()
    reasonable_positions = df['in_reasonable_set'].sum()
    
    print(f"📊 类别不平衡分析:")
    print(f"  总位置数: {total_positions}")
    print(f"  最佳位置数: {best_positions} ({best_positions/total_positions*100:.2f}%)")
    print(f"  合理集位置数: {reasonable_positions} ({reasonable_positions/total_positions*100:.2f}%)")
    
    # 按场景分析
    scenario_stats = df.groupby('scenario_id').agg({
        'is_best_position': 'sum',
        'in_reasonable_set': 'sum'
    }).reset_index()
    
    print(f"  平均每个场景的位置数: {total_positions/len(df['scenario_id'].unique()):.2f}")
    print(f"  每个场景的最佳位置数: 总是1")
    print(f"  平均每个场景的合理集位置数: {reasonable_positions/len(df['scenario_id'].unique()):.2f}")

# ==========================================================
# --- 3. 评估函数（添加不平衡感知指标）---
# ==========================================================

def evaluate_fixed_formula_model_local(X_data, y_best, y_reasonable, groups, fixed_weights):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'reasonable_acc', 
                              'balanced_acc', 'f2', 'mcc', 'gmean']}
    for train_idx, test_idx in group_kfold.split(X_data, y_best, groups):
        X_test = X_data.iloc[test_idx]
        y_test = y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]

        test_scores = X_test.apply(lambda row: calculate_total_score(row, fixed_weights), axis=1)
        y_pred = pd.Series(0, index=y_test.index)
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            if mask.any():
                best_idx = test_scores[mask].idxmax()
                y_pred.loc[best_idx] = 1

        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        reasonable_correct = (y_test_reasonable.loc[y_pred == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        # 不平衡感知指标
        balanced_acc = balanced_accuracy_score(y_test, y_pred)
        f2 = fbeta_score_custom(y_test, y_pred, beta=2, zero_division=0)
        mcc = matthews_corrcoef(y_test, y_pred)
        gmean = geometric_mean_score(y_test, y_pred)

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'reasonable_acc', 
                        'balanced_acc', 'f2', 'mcc', 'gmean'], 
                       [acc, prec, rec, f1, reasonable_acc, 
                        balanced_acc, f2, mcc, gmean]):
            metrics[k].append(v)
            
    return {
        "模型类型": "公式模型",
        "模型名称": "公式模型 (固定权重)",
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.nan,
        "测试合理集准确率": np.mean(metrics['reasonable_acc']),
        # 不平衡感知指标
        "平衡准确率": np.mean(metrics['balanced_acc']),
        "F2分数": np.mean(metrics['f2']),
        "MCC": np.mean(metrics['mcc']),
        "G-Mean": np.mean(metrics['gmean'])
    }

def evaluate_traditional_models_local(X_data, y_best, y_reasonable, models_dict, groups):
    results = []
    for name, model in models_dict.items():
        if '是否最佳' not in name: continue
        
        # 处理类别不平衡
        pos_ratio = (y_best == 1).mean()
        if pos_ratio > 0:
            if hasattr(model, 'scale_pos_weight'):
                model.set_params(scale_pos_weight=(1 - pos_ratio) / pos_ratio)
            elif hasattr(model, 'class_weight'):
                model.set_params(class_weight='balanced')

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_data)
        group_kfold = GroupKFold(n_splits=5)
        metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                                  'balanced_acc', 'f2', 'mcc', 'gmean']}

        for train_idx, test_idx in group_kfold.split(X_scaled, y_best, groups):
            X_train, X_test = X_scaled[train_idx], X_scaled[test_idx]
            y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
            y_test_reasonable = y_reasonable.iloc[test_idx]
            groups_test = groups.iloc[test_idx]

            model.fit(X_train, y_train)
            y_pred = model.predict(X_test)
            if hasattr(model, 'predict_proba'):
                y_proba = model.predict_proba(X_test)[:, 1]
                auc = roc_auc_score(y_test, y_proba)
            else:
                auc = np.nan

            acc = accuracy_score(y_test, y_pred)
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)

            y_pred_best = pd.Series(y_pred, index=y_test.index)
            reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
            total_scenarios = len(groups_test.unique())
            reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
            
            # 不平衡感知指标
            balanced_acc = balanced_accuracy_score(y_test, y_pred)
            f2 = fbeta_score_custom(y_test, y_pred, beta=2, zero_division=0)
            mcc = matthews_corrcoef(y_test, y_pred)
            gmean = geometric_mean_score(y_test, y_pred)

            for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                            'balanced_acc', 'f2', 'mcc', 'gmean'], 
                           [acc, prec, rec, f1, auc, reasonable_acc,
                            balanced_acc, f2, mcc, gmean]):
                metrics[k].append(v)

        results.append({
            "模型类型": "传统模型",
            "模型名称": name,
            "测试准确率": np.mean(metrics['acc']),
            "测试精确率": np.mean(metrics['prec']),
            "测试召回率": np.mean(metrics['rec']),
            "测试F1": np.mean(metrics['f1']),
            "测试AUC": np.nanmean(metrics['auc']),
            "测试合理集准确率": np.mean(metrics['reasonable_acc']),
            # 不平衡感知指标
            "平衡准确率": np.mean(metrics['balanced_acc']),
            "F2分数": np.mean(metrics['f2']),
            "MCC": np.mean(metrics['mcc']),
            "G-Mean": np.mean(metrics['gmean'])
        })
    return results

def evaluate_nn_model_local(model_creator, X_data, y_best, y_reasonable, groups, epochs=100, batch_size=32):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                              'balanced_acc', 'f2', 'mcc', 'gmean']}
    is_cnn = 'cnn' in model_creator.__name__.lower()

    for train_idx, test_idx in group_kfold.split(X_data, y_best, groups):
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]

        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        if is_cnn:
            X_train_scaled = np.expand_dims(X_train_scaled, axis=2)
            X_test_scaled = np.expand_dims(X_test_scaled, axis=2)

        model = model_creator(X_train.shape[1])
        
        # 处理类别不平衡 - 使用class_weight
        pos_ratio = (y_train == 1).mean()
        if pos_ratio > 0:
            class_weight = {0: 1, 1: (1 - pos_ratio) / pos_ratio}
        else:
            class_weight = {0: 1, 1: 1}
            
        early_stop = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True, verbose=0)
        reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=5, min_lr=1e-6, verbose=0)
        model.fit(X_train_scaled, y_train, validation_data=(X_test_scaled, y_test),
                  epochs=epochs, batch_size=batch_size, callbacks=[early_stop, reduce_lr], 
                  class_weight=class_weight, verbose=0)

        y_pred_proba = model.predict(X_test_scaled, verbose=0).flatten()
        y_pred = (y_pred_proba > 0.5).astype(int)

        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        auc = roc_auc_score(y_test, y_pred_proba)

        y_pred_best = pd.Series(y_pred, index=y_test.index)
        reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        # 不平衡感知指标
        balanced_acc = balanced_accuracy_score(y_test, y_pred)
        f2 = fbeta_score_custom(y_test, y_pred, beta=2, zero_division=0)
        mcc = matthews_corrcoef(y_test, y_pred)
        gmean = geometric_mean_score(y_test, y_pred)

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                        'balanced_acc', 'f2', 'mcc', 'gmean'], 
                       [acc, prec, rec, f1, auc, reasonable_acc,
                        balanced_acc, f2, mcc, gmean]):
            metrics[k].append(v)

    return {
        "模型类型": "神经网络",
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.mean(metrics['auc']),
        "测试合理集准确率": np.mean(metrics['reasonable_acc']),
        # 不平衡感知指标
        "平衡准确率": np.mean(metrics['balanced_acc']),
        "F2分数": np.mean(metrics['f2']),
        "MCC": np.mean(metrics['mcc']),
        "G-Mean": np.mean(metrics['gmean'])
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
# --- 4. 主循环：不同数据量 ---
# ==========================================================
for ratio in data_ratios:
    n_scenarios = int(len(all_scenario_ids) * ratio)
    selected_scenarios = all_scenario_ids[:n_scenarios]  # 已打乱，取前 n 个
    df_sub = df_full[df_full['scenario_id'].isin(selected_scenarios)].copy()
    print(f"\n{'='*60}")
    print(f"📊 评估数据比例: {ratio*100:.0f}% ({len(selected_scenarios)} 个场景, {len(df_sub)} 行)")
    
    # 分析类别不平衡
    analyze_class_imbalance(df_sub)

    y_best = df_sub['is_best_position']
    y_reasonable = df_sub['in_reasonable_set']
    X = df_sub[selected_features]
    X_ml = df_sub[X_ml_features]
    groups = df_sub['scenario_id']

    # 公式模型
    formula_res = evaluate_fixed_formula_model_local(X, y_best, y_reasonable, groups, FIXED_FORMULA_WEIGHTS)
    formula_res['数据比例'] = ratio
    all_results_list.append(formula_res)

    # 传统模型
    trad_results = evaluate_traditional_models_local(X_ml, y_best, y_reasonable, traditional_models, groups)
    for res in trad_results:
        res['数据比例'] = ratio
        all_results_list.append(res)

    # 神经网络
    try:
        # MLP
        mlp_res = evaluate_nn_model_local(create_mlp_binary, X_ml, y_best, y_reasonable, groups, epochs=50, batch_size=32)
        mlp_res['模型名称'] = 'MLP二分类 (是否最佳)'
        mlp_res['数据比例'] = ratio
        all_results_list.append(mlp_res)

        # CNN
        cnn_res = evaluate_nn_model_local(create_cnn_binary, X_ml, y_best, y_reasonable, groups, epochs=40, batch_size=32)
        cnn_res['模型名称'] = 'CNN二分类 (是否最佳)'
        cnn_res['数据比例'] = ratio
        all_results_list.append(cnn_res)
    except Exception as e:
        print(f"NN 评估失败: {e}")

# 构建结果 DataFrame
results_df = pd.DataFrame(all_results_list)
print("\n✅ 所有评估完成！")

# === DEBUG & FIX AUC COLUMN ===
print("\n🔍 Debug: Formula Model AUC values")
formula_auc = results_df[results_df['模型名称'] == "公式模型 (固定权重)"]['测试AUC']
print(formula_auc.values)
print("All NaN?", formula_auc.isna().all())

# Force AUC to numeric (handles object dtype issue)
results_df['测试AUC'] = pd.to_numeric(results_df['测试AUC'], errors='coerce')
# Safety: ensure Formula Model AUC is NaN
results_df.loc[results_df['模型名称'] == "公式模型 (固定权重)", '测试AUC'] = np.nan
# =================================

# ==========================================================
# --- 5. 可视化（添加不平衡感知指标）---
# ==========================================================

# Set style
plt.rcParams.update({'font.size': 10})
sns.set_style("whitegrid")

# --- Model name mapping to English ---
model_name_mapping = {
    "公式模型 (固定权重)": "Formula Model",
    "逻辑回归 (是否最佳)": "Logistic Regression",
    "随机森林分类 (是否最佳)": "Random Forest",
    "XGBoost分类 (是否最佳)": "XGBoost",
    "LightGBM分类 (是否最佳)": "LightGBM",
    "MLP二分类 (是否最佳)": "MLP Classifier",
    "CNN二分类 (是否最佳)": "CNN Classifier"
}

# Prepare plot dataframe
plot_df = results_df.copy()
plot_df['Model'] = plot_df['模型名称'].map(model_name_mapping).fillna(plot_df['模型名称'])

# --- Metric mapping ---
metric_mapping = {
    '测试准确率': 'Accuracy',
    '测试精确率': 'Precision',
    '测试召回率': 'Recall',
    '测试F1': 'F1-Score',
    '测试AUC': 'AUC-ROC',
    '测试合理集准确率': 'Reasonable Set Accuracy',
    '平衡准确率': 'Balanced Accuracy',
    'F2分数': 'F2-Score',
    'MCC': 'MCC',
    'G-Mean': 'G-Mean'
}
metrics_ch = list(metric_mapping.keys())
metrics_eng = [metric_mapping[m] for m in metrics_ch]

# Convert to percentage (除了MCC)
for m in metrics_ch:
    if m != 'MCC':  # MCC的范围是-1到1，不转换为百分比
        plot_df[m] = plot_df[m] * 100

# Data size for hue
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())

# --- Create 3x4 subplot for all metrics ---
plt.figure(figsize=(28, 18))  # 更大的图形以容纳所有指标

for i, (metric_ch, metric_eng) in enumerate(zip(metrics_ch, metrics_eng), 1):
    plt.subplot(3, 4, i)
    
    # Drop NaN (e.g., AUC for Formula Model)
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
        if not np.isnan(height) and height > 0:
            ax.text(
                patch.get_x() + patch.get_width() / 2,
                height + 0.5,
                f'{height:.1f}' if metric_ch != 'MCC' else f'{height:.3f}',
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
plt.savefig('model_performance_all_metrics_with_imbalance.png', dpi=300, bbox_inches='tight')
plt.show()

# Save results
results_df.to_csv('model_evaluation_results_by_data_size_with_imbalance.csv', index=False)
print("\n📊 Results saved to 'model_evaluation_results_by_data_size_with_imbalance.csv'")
print("📈 Plot saved to 'model_performance_all_metrics_with_imbalance.png'")

# 打印不平衡感知指标的说明
print("\n📋 不平衡感知指标说明:")
print("  - 平衡准确率 (Balanced Accuracy): 敏感度和特异度的平均值")
print("  - F2分数 (F2-Score): 更重视召回率的F分数")
print("  - MCC (Matthews Correlation Coefficient): 适用于不平衡数据的相关系数")
print("  - G-Mean: 敏感度和特异度的几何平均数")
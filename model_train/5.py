import pandas as pd
import numpy as np
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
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


# 全部模型评估--5折交叉验证--新的评估指标（76个数据集）



# 神经网络相关导入
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, BatchNormalization, Input, Conv1D, Flatten
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2
import joblib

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
# --- 2. 评估函数（修复option_pos访问问题）---
# ==========================================================

def evaluate_fixed_formula_model_local(X_data, y_best, y_reasonable, groups, fixed_weights):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'reasonable_acc']}
    
    for train_idx, test_idx in group_kfold.split(X_data, y_best, groups):
        X_test = X_data.iloc[test_idx]
        y_test = y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]

        test_scores = X_test.apply(lambda row: calculate_total_score(row, fixed_weights), axis=1)
        
        # 按场景ID计算预测结果
        scenario_predictions = []
        scenario_truth = []
        scenario_reasonable_truth = []
        
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            scenario_data = X_test[mask]
            scenario_y_true = y_test[mask]
            scenario_y_reasonable = y_test_reasonable[mask]
            
            if mask.any():
                # 预测最佳位置
                best_idx = test_scores[mask].idxmax()
                predicted_best = scenario_data.loc[best_idx, 'option_pos']
                
                # 真实最佳位置
                true_best_idx = scenario_y_true[scenario_y_true == 1].index
                if len(true_best_idx) > 0:
                    true_best = scenario_data.loc[true_best_idx[0], 'option_pos']
                    is_correct = 1 if predicted_best == true_best else 0
                    
                    scenario_predictions.append(is_correct)
                    scenario_truth.append(1)  # 每个场景都有一个真实最佳位置
                    
                    # 合理集预测
                    reasonable_truth = scenario_y_reasonable.loc[best_idx]
                    scenario_reasonable_truth.append(reasonable_truth)
        
        # 转换为数组
        scenario_predictions = np.array(scenario_predictions)
        scenario_truth = np.array(scenario_truth)
        scenario_reasonable_truth = np.array(scenario_reasonable_truth)
        
        if len(scenario_predictions) > 0:
            # 计算指标（按场景ID）
            acc = accuracy_score(scenario_truth, scenario_predictions)
            prec = precision_score(scenario_truth, scenario_predictions, zero_division=0)
            rec = recall_score(scenario_truth, scenario_predictions, zero_division=0)
            f1 = f1_score(scenario_truth, scenario_predictions, zero_division=0)
            reasonable_acc = scenario_reasonable_truth.mean()
        else:
            acc = prec = rec = f1 = reasonable_acc = 0

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'reasonable_acc'], [acc, prec, rec, f1, reasonable_acc]):
            metrics[k].append(v)
            
    return {
        "模型类型": "公式模型",
        "模型名称": "公式模型 (固定权重)",
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.nan,
        "测试合理集准确率": np.mean(metrics['reasonable_acc'])
    }

def evaluate_traditional_models_local(X_ml, X_with_pos, y_best, y_reasonable, models_dict, groups):
    results = []
    for name, model in models_dict.items():
        if '是否最佳' not in name: continue
        if '是否最佳' in name and hasattr(model, 'scale_pos_weight'):
            pos_ratio = (y_best == 1).mean()
            if pos_ratio > 0: model.set_params(scale_pos_weight=(1 - pos_ratio) / pos_ratio)

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_ml)
        group_kfold = GroupKFold(n_splits=5)
        metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc']}

        for train_idx, test_idx in group_kfold.split(X_scaled, y_best, groups):
            X_train, X_test = X_scaled[train_idx], X_scaled[test_idx]
            y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
            y_test_reasonable = y_reasonable.iloc[test_idx]
            groups_test = groups.iloc[test_idx]
            X_test_with_pos = X_with_pos.iloc[test_idx]

            model.fit(X_train, y_train)
            y_pred_proba = model.predict_proba(X_test)[:, 1] if hasattr(model, 'predict_proba') else model.predict(X_test)
            
            # 按场景ID计算预测结果
            scenario_predictions = []
            scenario_truth = []
            scenario_reasonable_truth = []
            
            for scenario in groups_test.unique():
                mask = (groups_test == scenario)
                scenario_data = X_test_with_pos[mask]
                scenario_y_true = y_test[mask]
                scenario_y_reasonable = y_test_reasonable[mask]
                scenario_proba = y_pred_proba[mask] if hasattr(model, 'predict_proba') else None
                
                if mask.any():
                    # 预测最佳位置
                    if scenario_proba is not None:
                        best_idx_in_scenario = scenario_proba.argmax()
                    else:
                        # 对于没有概率的模型，使用预测值
                        scenario_preds = y_pred_proba[mask] if hasattr(model, 'predict_proba') else model.predict(X_test[mask])
                        best_idx_in_scenario = scenario_preds.argmax()
                    
                    # 获取预测的最佳位置的option_pos
                    predicted_best = scenario_data.iloc[best_idx_in_scenario]['option_pos']
                    
                    # 真实最佳位置
                    true_best_idx = scenario_y_true[scenario_y_true == 1].index
                    if len(true_best_idx) > 0:
                        true_best = X_with_pos.loc[true_best_idx[0], 'option_pos']
                        is_correct = 1 if predicted_best == true_best else 0
                        
                        scenario_predictions.append(is_correct)
                        scenario_truth.append(1)
                        
                        # 合理集预测
                        reasonable_truth = scenario_y_reasonable.iloc[best_idx_in_scenario]
                        scenario_reasonable_truth.append(reasonable_truth)
            
            # 转换为数组
            scenario_predictions = np.array(scenario_predictions)
            scenario_truth = np.array(scenario_truth)
            scenario_reasonable_truth = np.array(scenario_reasonable_truth)
            
            if len(scenario_predictions) > 0:
                # 计算指标（按场景ID）
                acc = accuracy_score(scenario_truth, scenario_predictions)
                prec = precision_score(scenario_truth, scenario_predictions, zero_division=0)
                rec = recall_score(scenario_truth, scenario_predictions, zero_division=0)
                f1 = f1_score(scenario_truth, scenario_predictions, zero_division=0)
                reasonable_acc = scenario_reasonable_truth.mean()
                
                # AUC计算（仍然使用原始的概率）
                if hasattr(model, 'predict_proba'):
                    auc = roc_auc_score(y_test, y_pred_proba)
                else:
                    auc = np.nan
            else:
                acc = prec = rec = f1 = reasonable_acc = auc = 0

            for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc'], [acc, prec, rec, f1, auc, reasonable_acc]):
                metrics[k].append(v)

        results.append({
            "模型类型": "传统模型",
            "模型名称": name,
            "测试准确率": np.mean(metrics['acc']),
            "测试精确率": np.mean(metrics['prec']),
            "测试召回率": np.mean(metrics['rec']),
            "测试F1": np.mean(metrics['f1']),
            "测试AUC": np.nanmean(metrics['auc']),
            "测试合理集准确率": np.mean(metrics['reasonable_acc'])
        })
    return results

def evaluate_nn_model_local(model_creator, X_ml, X_with_pos, y_best, y_reasonable, groups, epochs=100, batch_size=32):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc']}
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

        y_pred_proba = model.predict(X_test_scaled, verbose=0).flatten()
        
        # 按场景ID计算预测结果
        scenario_predictions = []
        scenario_truth = []
        scenario_reasonable_truth = []
        
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            scenario_data = X_test_with_pos[mask]
            scenario_y_true = y_test[mask]
            scenario_y_reasonable = y_test_reasonable[mask]
            scenario_proba = y_pred_proba[mask]
            
            if mask.any():
                # 预测最佳位置
                best_idx_in_scenario = scenario_proba.argmax()
                predicted_best = scenario_data.iloc[best_idx_in_scenario]['option_pos']
                
                # 真实最佳位置
                true_best_idx = scenario_y_true[scenario_y_true == 1].index
                if len(true_best_idx) > 0:
                    true_best = X_with_pos.loc[true_best_idx[0], 'option_pos']
                    is_correct = 1 if predicted_best == true_best else 0
                    
                    scenario_predictions.append(is_correct)
                    scenario_truth.append(1)
                    
                    # 合理集预测
                    reasonable_truth = scenario_y_reasonable.iloc[best_idx_in_scenario]
                    scenario_reasonable_truth.append(reasonable_truth)
        
        # 转换为数组
        scenario_predictions = np.array(scenario_predictions)
        scenario_truth = np.array(scenario_truth)
        scenario_reasonable_truth = np.array(scenario_reasonable_truth)
        
        if len(scenario_predictions) > 0:
            # 计算指标（按场景ID）
            acc = accuracy_score(scenario_truth, scenario_predictions)
            prec = precision_score(scenario_truth, scenario_predictions, zero_division=0)
            rec = recall_score(scenario_truth, scenario_predictions, zero_division=0)
            f1 = f1_score(scenario_truth, scenario_predictions, zero_division=0)
            reasonable_acc = scenario_reasonable_truth.mean()
            
            # AUC计算（仍然使用原始的概率）
            auc = roc_auc_score(y_test, y_pred_proba)
        else:
            acc = prec = rec = f1 = reasonable_acc = auc = 0

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc'], [acc, prec, rec, f1, auc, reasonable_acc]):
            metrics[k].append(v)

    return {
        "模型类型": "神经网络",
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.mean(metrics['auc']),
        "测试合理集准确率": np.mean(metrics['reasonable_acc'])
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
for ratio in data_ratios:
    n_scenarios = int(len(all_scenario_ids) * ratio)
    selected_scenarios = all_scenario_ids[:n_scenarios]  # 已打乱，取前 n 个
    df_sub = df_full[df_full['scenario_id'].isin(selected_scenarios)].copy()
    print(f"\n{'='*60}")
    print(f"📊 评估数据比例: {ratio*100:.0f}% ({len(selected_scenarios)} 个场景, {len(df_sub)} 行)")

    y_best = df_sub['is_best_position']
    y_reasonable = df_sub['in_reasonable_set']
    X = df_sub[selected_features]  # 包含option_pos
    X_ml = df_sub[X_ml_features]   # 不包含option_pos
    groups = df_sub['scenario_id']

    # 公式模型
    formula_res = evaluate_fixed_formula_model_local(X, y_best, y_reasonable, groups, FIXED_FORMULA_WEIGHTS)
    formula_res['数据比例'] = ratio
    all_results_list.append(formula_res)

    # 传统模型 - 现在传入X和X_ml
    trad_results = evaluate_traditional_models_local(X_ml, X, y_best, y_reasonable, traditional_models, groups)
    for res in trad_results:
        res['数据比例'] = ratio
        all_results_list.append(res)

    # 神经网络 - 现在传入X和X_ml
    try:
        # MLP
        mlp_res = evaluate_nn_model_local(create_mlp_binary, X_ml, X, y_best, y_reasonable, groups, epochs=50, batch_size=32)
        mlp_res['模型名称'] = 'MLP二分类 (是否最佳)'
        mlp_res['数据比例'] = ratio
        all_results_list.append(mlp_res)

        # CNN
        cnn_res = evaluate_nn_model_local(create_cnn_binary, X_ml, X, y_best, y_reasonable, groups, epochs=40, batch_size=32)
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
# --- 4. 可视化（修复中文 + 显示数值）---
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
    '测试合理集准确率': 'Reasonable Set Accuracy'
}
metrics_ch = list(metric_mapping.keys())
metrics_eng = [metric_mapping[m] for m in metrics_ch]

# Convert to percentage
for m in metrics_ch:
    plot_df[m] = plot_df[m] * 100

# Data size for hue
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())  # [10, 20, 50, 100]

# --- Create 2x3 subplot ---
plt.figure(figsize=(24, 12))  # Wider to accommodate 6 plots

for i, (metric_ch, metric_eng) in enumerate(zip(metrics_ch, metrics_eng), 1):
    plt.subplot(2, 3, i)
    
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
                f'{height:.1f}',
                ha='center', va='bottom',
                fontsize=8.5, fontweight='bold'
            )
    
    plt.title(f'{metric_eng} vs Data Size', fontsize=14, fontweight='bold')
    plt.ylabel(f'{metric_eng} (%)', fontsize=12)
    plt.xlabel('Model', fontsize=12)
    plt.xticks(rotation=30, ha='right', fontsize=10)
    plt.ylim(0, 100)
    if i == 1:  # Only show legend once (top-left)
        plt.legend(title='Data Size (%)', title_fontsize=8, fontsize=7,
                   bbox_to_anchor=(0, 1.02, 1, 0.2), loc='lower left', ncol=4)
    else:
        ax.legend_.remove()  # Remove duplicate legends
    
    plt.grid(axis='y', linestyle='--', alpha=0.7)

plt.tight_layout(rect=[0, 0, 1, 0.95])  # Make room for legend if needed
plt.savefig('model_performance_6_metrics.png', dpi=300, bbox_inches='tight')
plt.show()

# Save results
results_df.to_csv('model_evaluation_results_by_data_size.csv', index=False)
print("\n📊 Results saved to 'model_evaluation_results_by_data_size.csv'")
print("📈 Plot saved to 'model_performance_6_metrics.png'")

# 打印场景ID总数
print(f"\n📊 总场景ID数量: {len(all_scenario_ids)}")
print("🎯 所有模型评估完成！")
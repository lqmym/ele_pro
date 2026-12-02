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
warnings.filterwarnings('ignore')

# 神经网络相关导入
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, BatchNormalization, Input, Conv1D, Flatten
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2
import joblib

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
print("加载数据并重新定义问题...")
try:
    df = pd.read_csv('training_dataset_merge_new.csv')
    df['rows'] = df['rows'].astype(int)
    df['cols'] = df['cols'].astype(int)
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

df = create_ranking_targets(df)
y_best = df['is_best_position']
y_reasonable = df['in_reasonable_set']
selected_features = [
    'layout_category', 'dist_to_door', 'dist_to_button',
    'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
    'is_button_pos', 'rows', 'cols', 'option_pos'
]
X_ml_features = [f for f in selected_features if f != 'option_pos']
X = df[selected_features]
X_ml = df[X_ml_features]
groups = df['scenario_id']

# ==========================================================
# --- 2. 神经网络模型定义 ---
# ==========================================================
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

# ==========================================================
# --- 3. 公式模型评估（无概率，无AUC）---
# ==========================================================
def evaluate_fixed_formula_model(X_data, y_best, y_reasonable, groups, target_name, fixed_weights):
    print(f"=== 评估固定权重公式模型: {target_name} ===")
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'reasonable_acc']}

    for fold, (train_idx, test_idx) in enumerate(group_kfold.split(X_data, y_best, groups)):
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

        # 基础指标
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)

        # 合理集准确率
        reasonable_correct = (y_test_reasonable.loc[y_pred == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'reasonable_acc'], [acc, prec, rec, f1, reasonable_acc]):
            metrics[k].append(v)

        print(f"  Fold {fold+1}: Acc={acc:.4f}, Prec={prec:.4f}, Rec={rec:.4f}, F1={f1:.4f}, Reasonable={reasonable_acc:.4f}")

    result = {
        "模型类型": "公式模型",
        "模型名称": "公式模型 (固定权重)",
        "目标变量": target_name,
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.nan,  # 无概率输出
        "测试合理集准确率": np.mean(metrics['reasonable_acc'])
    }
    return pd.DataFrame([result])

# ==========================================================
# --- 4. 传统模型评估（支持概率）---
# ==========================================================
def evaluate_traditional_binary_models(X_data, y_best, y_reasonable, models_dict, groups, target_name):
    print(f"=== 评估传统模型: {target_name} ===")
    results = []
    for name, model in models_dict.items():
        if target_name not in name: continue
        print(f"--- 交叉验证: {name} ---")
        if '是否最佳' in name and hasattr(model, 'scale_pos_weight'):
            pos_ratio = (y_best == 1).mean()
            if pos_ratio > 0: model.set_params(scale_pos_weight=(1 - pos_ratio) / pos_ratio)

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_data)
        group_kfold = GroupKFold(n_splits=5)
        metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc']}

        for train_idx, test_idx in group_kfold.split(X_scaled, y_best, groups):
            X_train, X_test = X_scaled[train_idx], X_scaled[test_idx]
            y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
            y_test_reasonable = y_reasonable.iloc[test_idx]
            groups_test = groups.iloc[test_idx]

            model.fit(X_train, y_train)

            # 预测
            y_pred = model.predict(X_test)
            if hasattr(model, 'predict_proba'):
                y_proba = model.predict_proba(X_test)[:, 1]
                auc = roc_auc_score(y_test, y_proba)
            else:
                y_proba = None
                auc = np.nan

            # 基础指标
            acc = accuracy_score(y_test, y_pred)
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)

            # 合理集准确率（使用原始预测，非概率）
            y_pred_best = pd.Series(y_pred, index=y_test.index)
            reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
            total_scenarios = len(groups_test.unique())
            reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0

            for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc'], [acc, prec, rec, f1, auc, reasonable_acc]):
                metrics[k].append(v)

        result_entry = {
            "模型类型": "传统模型",
            "模型名称": name,
            "目标变量": target_name,
            "测试准确率": np.mean(metrics['acc']),
            "测试精确率": np.mean(metrics['prec']),
            "测试召回率": np.mean(metrics['rec']),
            "测试F1": np.mean(metrics['f1']),
            "测试AUC": np.nanmean(metrics['auc']),  # nanmean 忽略 NaN
            "测试合理集准确率": np.mean(metrics['reasonable_acc'])
        }
        print(f"  Avg: Acc={result_entry['测试准确率']:.4f}, F1={result_entry['测试F1']:.4f}, AUC={result_entry['测试AUC']:.4f}, Reasonable={result_entry['测试合理集准确率']:.4f}")
        results.append(result_entry)
    return pd.DataFrame(results)

# ==========================================================
# --- 5. 神经网络评估（支持概率）---
# ==========================================================
def evaluate_neural_network_binary(model_creator, X_data, y_best, y_reasonable, groups, n_splits=5, epochs=100, batch_size=32):
    group_kfold = GroupKFold(n_splits=n_splits)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc']}

    for fold, (train_idx, test_idx) in enumerate(group_kfold.split(X_data, y_best, groups)):
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]

        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        is_cnn = 'cnn' in model_creator.__name__.lower()
        if is_cnn:
            X_train_scaled = np.expand_dims(X_train_scaled, axis=2)
            X_test_scaled = np.expand_dims(X_test_scaled, axis=2)
        
        model = model_creator(X_train.shape[1])
        early_stop = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True, verbose=0)
        reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=8, min_lr=1e-6, verbose=0)
        model.fit(X_train_scaled, y_train, validation_data=(X_test_scaled, y_test),
                  epochs=epochs, batch_size=batch_size, callbacks=[early_stop, reduce_lr], verbose=0)
        
        y_pred_proba = model.predict(X_test_scaled, verbose=0).flatten()
        y_pred = (y_pred_proba > 0.5).astype(int)

        # 基础指标
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        auc = roc_auc_score(y_test, y_pred_proba)

        # 合理集准确率
        y_pred_best = pd.Series(y_pred, index=y_test.index)
        reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc'], [acc, prec, rec, f1, auc, reasonable_acc]):
            metrics[k].append(v)

        print(f"  Fold {fold+1}: Acc={acc:.4f}, Prec={prec:.4f}, Rec={rec:.4f}, F1={f1:.4f}, AUC={auc:.4f}, Reasonable={reasonable_acc:.4f}")

    return {
        'test_accuracy': np.mean(metrics['acc']),
        'test_precision': np.mean(metrics['prec']),
        'test_recall': np.mean(metrics['rec']),
        'test_f1': np.mean(metrics['f1']),
        'test_auc': np.mean(metrics['auc']),
        'test_reasonable_accuracy': np.mean(metrics['reasonable_acc'])
    }

# ==========================================================
# --- 6. 主流程 ---
# ==========================================================
traditional_models = {
    "逻辑回归 (是否最佳)": LogisticRegression(random_state=42, max_iter=1000, C=0.5),
    "随机森林分类 (是否最佳)": RandomForestClassifier(random_state=42, n_estimators=100, max_depth=6, min_samples_split=10, min_samples_leaf=5, class_weight='balanced'),
    "XGBoost分类 (是否最佳)": XGBClassifier(random_state=42, n_estimators=100, max_depth=4, learning_rate=0.1, n_jobs=-1, use_label_encoder=False, eval_metric='logloss'),
    "LightGBM分类 (是否最佳)": LGBMClassifier(random_state=42, n_estimators=100, max_depth=4, learning_rate=0.1, n_jobs=-1, verbose=-1),
}

all_results = []
print("开始全面评估（5折GroupKFold）...")
print("="*60)

# 公式模型
formula_res = evaluate_fixed_formula_model(X, y_best, y_reasonable, groups, "是否最佳", FIXED_FORMULA_WEIGHTS)
all_results.append(formula_res)

# 传统模型
trad_res = evaluate_traditional_binary_models(X_ml, y_best, y_reasonable, traditional_models, groups, "是否最佳")
all_results.append(trad_res)

# 神经网络
try:
    print("--- 评估: MLP二分类 (是否最佳) ---")
    mlp_metrics = evaluate_neural_network_binary(create_mlp_binary, X_ml, y_best, y_reasonable, groups, epochs=100, batch_size=32)
    mlp_df = pd.DataFrame([{
        "模型类型": "神经网络", "模型名称": "MLP二分类 (是否最佳)", "目标变量": "是否最佳",
        "测试准确率": mlp_metrics['test_accuracy'],
        "测试精确率": mlp_metrics['test_precision'],
        "测试召回率": mlp_metrics['test_recall'],
        "测试F1": mlp_metrics['test_f1'],
        "测试AUC": mlp_metrics['test_auc'],
        "测试合理集准确率": mlp_metrics['test_reasonable_accuracy']
    }])
    all_results.append(mlp_df)

    print("--- 评估: CNN二分类 (是否最佳) ---")
    cnn_metrics = evaluate_neural_network_binary(create_cnn_binary, X_ml, y_best, y_reasonable, groups, epochs=80, batch_size=32)
    cnn_df = pd.DataFrame([{
        "模型类型": "神经网络", "模型名称": "CNN二分类 (是否最佳)", "目标变量": "是否最佳",
        "测试准确率": cnn_metrics['test_accuracy'],
        "测试精确率": cnn_metrics['test_precision'],
        "测试召回率": cnn_metrics['test_recall'],
        "测试F1": cnn_metrics['test_f1'],
        "测试AUC": cnn_metrics['test_auc'],
        "测试合理集准确率": cnn_metrics['test_reasonable_accuracy']
    }])
    all_results.append(cnn_df)
except Exception as e:
    print(f"神经网络评估失败: {e}")

# 合并结果
final_results = pd.concat(all_results, ignore_index=True)

# ==========================================================
# --- 7. 结果展示 ---
# ==========================================================
print("\n" + "="*100)
print("📊 最终评估结果（5折GroupKFold平均）")
print("="*100)

# 列顺序
cols = [
    '模型类型', '模型名称',
    '测试准确率', '测试精确率', '测试召回率', '测试F1', '测试AUC', '测试合理集准确率'
]
print(final_results[cols].round(4).to_string(index=False))

# 分析
print(f"\n🏆 最佳模型（按测试F1）:")
best_f1 = final_results.loc[final_results['测试F1'].idxmax()]
print(f"  {best_f1['模型名称']} | F1: {best_f1['测试F1']:.4f}, AUC: {best_f1['测试AUC']:.4f}, Reasonable: {best_f1['测试合理集准确率']:.4f}")

print(f"\n🎯 最佳合理集表现:")
best_reasonable = final_results.loc[final_results['测试合理集准确率'].idxmax()]
print(f"  {best_reasonable['模型名称']} | Reasonable: {best_reasonable['测试合理集准确率']:.4f}, F1: {best_reasonable['测试F1']:.4f}")

# 保存最佳模型（按F1）
print(f"\n💾 保存最佳模型（按F1）...")
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X_ml)
best_model_name = best_f1['模型名称']

if '公式模型' in best_model_name:
    joblib.dump({'weights': FIXED_FORMULA_WEIGHTS, 'features': selected_features, 'type': 'formula'}, 'best_model.pkl')
    print("公式模型已保存")
else:
    if 'MLP' in best_model_name:
        model = create_mlp_binary(X_scaled.shape[1])
        model.fit(X_scaled, y_best, epochs=100, batch_size=32, verbose=0)
    elif 'CNN' in best_model_name:
        X_reshaped = np.expand_dims(X_scaled, axis=2)
        model = create_cnn_binary(X_reshaped.shape[1])
        model.fit(X_reshaped, y_best, epochs=80, batch_size=32, verbose=0)
    else:
        model = traditional_models[best_model_name]
        if '是否最佳' in best_model_name and hasattr(model, 'scale_pos_weight'):
            pos_ratio = (y_best == 1).mean()
            if pos_ratio > 0: model.set_params(scale_pos_weight=(1 - pos_ratio) / pos_ratio)
        model.fit(X_scaled, y_best)
    joblib.dump({'model': model, 'scaler': scaler, 'features': X_ml_features}, 'best_model.pkl')
    print("最佳模型已保存为 'best_model.pkl'")

print("\n✅ 评估完成！")
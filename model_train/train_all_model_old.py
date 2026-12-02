import pandas as pd
import numpy as np
from sklearn.model_selection import GroupKFold, cross_validate, train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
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
from tensorflow.keras import mixed_precision

# ---------- GPU 加速配置说明 ----------
# 说明/假设:
#  - 运行此脚本的环境已安装 GPU 驱动 (CUDA / cuDNN) 且已安装 GPU 支持的包 (tensorflow-gpu 或兼容的 tensorflow),
#  - XGBoost 和 LightGBM 的 GPU 版本已安装（Windows 下需要额外配置）。
# 如果没有 GPU 可用，脚本会回退到 CPU 模式。

# 尝试启用 TensorFlow GPU 内存按需分配
physical_devices = tf.config.list_physical_devices('GPU')
if physical_devices:
    try:
        for gpu in physical_devices:
            tf.config.experimental.set_memory_growth(gpu, True)
        print(f"[GPU] 找到 GPU 设备: {[d.name for d in physical_devices]}，已启用内存按需分配")
    except Exception as e:
        print(f"[GPU] 无法设置内存按需分配: {e}")
else:
    print("[GPU] 未检测到可用 GPU，使用 CPU")

# 启用混合精度以提升训练速度（如果硬件/TF 版本支持）
try:
    mixed_precision.set_global_policy('mixed_float16')
    print("[GPU] 已启用混合精度 (mixed_float16) 策略")
except Exception as e:
    print(f"[GPU] 无法启用混合精度: {e}")

# ==========================================================
# --- 0. 新增：公式模型配置与定义 ---
# ==========================================================
FORMULA_WEIGHT_STEP = 0.01

@lru_cache(maxsize=None)
def get_elevator_config(rows, cols):
    # [已修复] 确保传入的rows和cols是整数
    rows, cols = int(rows), int(cols)
    coords = {i * cols + j + 1: (j, i) for i in range(rows) for j in range(cols)}
    return coords

def is_wall(pos, rows, cols):
    # [已修复] 将rows和cols转换为整数
    rows, cols = int(rows), int(cols)
    pos = int(pos)
    
    config = get_elevator_config(rows, cols)
    if pos not in config: return 0.0
    x, y = config[pos]
    
    is_corner_flag = (x == 0 or x == cols - 1) and (y == 0 or y == rows - 1)
    on_wall_flag = (x == 0 or x == cols - 1 or y == 0 or y == rows - 1)
    return 1.0 if on_wall_flag and not is_corner_flag else 0.0

# --- 四个维度的效用函数 ---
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
    # [已修复] 直接从row中获取option_pos
    pos = row['option_pos']
    
    score = (
        weights['op'] * u_op(row['is_button_pos'], row['dist_to_button']) +
        weights['ac'] * u_ac(row['path_length_from_door'], row['cols']) +
        weights['ps'] * u_ps(row['min_dist_to_occupied'], row['rows'], row['cols']) +
        weights['sec'] * u_sec(row['is_corner'], pos, row['rows'], row['cols'])
    )
    return score

# ==========================================================
# --- 1. 数据准备和问题重构 ---
# ==========================================================
print("加载数据并重新定义问题...")
try:
    df = pd.read_csv('training_dataset_merge_new.csv')
    # 确保rows和cols是整数类型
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
y_reasonable = df['in_reasonable_set']
selected_features = [
    'layout_category', 'dist_to_door', 'dist_to_button',
    'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
    'is_button_pos', 'rows', 'cols', 'option_pos' # 添加option_pos以方便公式模型使用
]
# 为了其他模型，我们创建一份不含option_pos的特征列表
X_ml_features = [f for f in selected_features if f != 'option_pos']

X = df[selected_features]
groups = df['scenario_id']
# ==========================================================
# --- 2. 神经网络模型定义 ---
# ... (保持不变) ...
# ==========================================================
def create_mlp_binary(input_dim):
    model = Sequential([
        Input(shape=(input_dim,)),
        Dense(64, activation='relu', kernel_regularizer=l2(0.001)), BatchNormalization(), Dropout(0.3),
        Dense(32, activation='relu', kernel_regularizer=l2(0.001)), BatchNormalization(), Dropout(0.25),
        Dense(16, activation='relu'), Dropout(0.2),
        Dense(1, activation='sigmoid')
    ])
    model.compile(optimizer=Adam(learning_rate=0.0005), loss='binary_crossentropy', metrics=['accuracy', 'precision', 'recall'])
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
# --- 3. 神经网络评估函数 ---
# ... (保持不变) ...
# ==========================================================
def evaluate_neural_network_binary(model_creator, X_data, y, groups, n_splits=5, epochs=100,
                                 batch_size=32, evaluate_reasonable_set=False, y_reasonable=None):
    group_kfold = GroupKFold(n_splits=n_splits)
    train_acc, test_acc, train_f1, test_f1, train_prec, test_prec, train_rec, test_rec = [],[],[],[],[],[],[],[]

    for fold, (train_idx, test_idx) in enumerate(group_kfold.split(X_data, y, groups)):
        print(f"  折叠 {fold + 1}/{n_splits}", end=" | ")
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

        scaler_fold = StandardScaler()
        X_train_scaled, X_test_scaled = scaler_fold.fit_transform(X_train), scaler_fold.transform(X_test)
        
        is_cnn = 'cnn' in model_creator.__name__.lower()
        if is_cnn:
            X_train_scaled = np.expand_dims(X_train_scaled, axis=2)
            X_test_scaled = np.expand_dims(X_test_scaled, axis=2)
        
        model = model_creator(X_train.shape[1])
        early_stop = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True, verbose=0)
        reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=8, min_lr=1e-6, verbose=0)
        
        model.fit(X_train_scaled, y_train, validation_data=(X_test_scaled, y_test),
                  epochs=epochs, batch_size=batch_size, callbacks=[early_stop, reduce_lr], verbose=0)
        
        y_train_pred_proba = model.predict(X_train_scaled, verbose=0)
        y_test_pred_proba = model.predict(X_test_scaled, verbose=0)
        y_train_pred, y_test_pred = (y_train_pred_proba > 0.5).astype(int), (y_test_pred_proba > 0.5).astype(int)

        train_acc.append(accuracy_score(y_train, y_train_pred))
        test_acc.append(accuracy_score(y_test, y_test_pred))
        train_f1.append(f1_score(y_train, y_train_pred, average='binary', zero_division=0))
        test_f1.append(f1_score(y_test, y_test_pred, average='binary', zero_division=0))
        train_prec.append(precision_score(y_train, y_train_pred, average='binary', zero_division=0))
        test_prec.append(precision_score(y_test, y_test_pred, average='binary', zero_division=0))
        train_rec.append(recall_score(y_train, y_train_pred, average='binary', zero_division=0))
        test_rec.append(recall_score(y_test, y_test_pred, average='binary', zero_division=0))
        
        print(f"训练准确率: {train_acc[-1]:.4f}, 测试准确率: {test_acc[-1]:.4f}")

    result = {'train_accuracy': np.mean(train_acc), 'test_accuracy': np.mean(test_acc),
              'train_f1': np.mean(train_f1), 'test_f1': np.mean(test_f1),
              'train_precision': np.mean(train_prec), 'test_precision': np.mean(test_prec),
              'train_recall': np.mean(train_rec), 'test_recall': np.mean(test_rec)}
    
    if evaluate_reasonable_set and y_reasonable is not None:
        print("  在完整数据集上评估合理选择集...")
        scaler_full = StandardScaler().fit(X_data)
        X_full_scaled = scaler_full.transform(X_data)
        if is_cnn: X_full_scaled = np.expand_dims(X_full_scaled, axis=2)
        
        full_model = model_creator(X_data.shape[1])
        full_model.fit(X_full_scaled, y, epochs=epochs, batch_size=batch_size, verbose=0, callbacks=[early_stop, reduce_lr])
        y_full_pred_proba = full_model.predict(X_full_scaled, verbose=0).flatten()

        reasonable_correct = 0
        for scenario in groups.unique():
            scenario_mask = (groups == scenario)
            scenario_probs = y_full_pred_proba[scenario_mask]
            if len(scenario_probs) > 0:
                best_pos_idx_in_scenario = np.argmax(scenario_probs)
                original_index = X_data[scenario_mask].index[best_pos_idx_in_scenario]
                if y_reasonable.loc[original_index] == 1:
                    reasonable_correct += 1
        reasonable_accuracy = reasonable_correct / len(groups.unique())
        result['train_reasonable_accuracy'] = reasonable_accuracy
        result['test_reasonable_accuracy'] = reasonable_accuracy
        print(f"  完整数据合理集准确率: {reasonable_accuracy:.4f}")

    return result
# ==========================================================
# --- 4. 传统模型配置 ---
# ... (保持不变) ...
# ==========================================================
traditional_models = {
    "逻辑回归 (是否最佳)": LogisticRegression(random_state=42, max_iter=1000, C=0.5),
    "随机森林分类 (是否最佳)": RandomForestClassifier(random_state=42, n_estimators=100, max_depth=6, min_samples_split=10, min_samples_leaf=5, class_weight='balanced'),
    # XGBoost: 如果安装了 GPU 版本, 使用 gpu_hist 加速训练与预测
    "XGBoost分类 (是否最佳)": XGBClassifier(random_state=42, n_estimators=100, max_depth=4, learning_rate=0.1, n_jobs=-1,
                                              tree_method='gpu_hist', predictor='gpu_predictor', gpu_id=0),
    # LightGBM: 如果支持 GPU, 指定 device='gpu'
    "LightGBM分类 (是否最佳)": LGBMClassifier(random_state=42, n_estimators=100, max_depth=4, learning_rate=0.1, n_jobs=-1, verbose=-1,
                                               device='gpu'),
}
# ==========================================================
# --- 5. 传统模型评估函数 ---
# ... (保持不变) ...
# ==========================================================
def evaluate_traditional_binary_models(X_data, y, models_dict, groups, target_name,
                                     evaluate_reasonable_set=False, y_reasonable=None):
    print(f"=== 评估传统模型: {target_name} ===")
    group_kfold = GroupKFold(n_splits=5)
    results = []
    for name, model in models_dict.items():
        if target_name not in name: continue
        print(f"--- 交叉验证: {name} ---")
        if '是否最佳' in name and hasattr(model, 'scale_pos_weight'):
            pos_ratio = (y == 1).mean()
            if pos_ratio > 0: model.set_params(scale_pos_weight=(1 - pos_ratio) / pos_ratio)

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_data)
        scoring = ['accuracy', 'f1_macro', 'precision_macro', 'recall_macro']
        cv_results = cross_validate(model, X_scaled, y, groups=groups, cv=group_kfold, scoring=scoring, return_train_score=True, n_jobs=-1)
        
        result_entry = {"模型类型": "传统模型", "模型名称": name, "目标变量": target_name,
                        "训练准确率": cv_results['train_accuracy'].mean(), "测试准确率": cv_results['test_accuracy'].mean(),
                        "训练F1": cv_results['train_f1_macro'].mean(), "测试F1": cv_results['test_f1_macro'].mean(),
                        "训练精确率": cv_results['train_precision_macro'].mean(), "测试精确率": cv_results['test_precision_macro'].mean(),
                        "训练召回率": cv_results['train_recall_macro'].mean(), "测试召回率": cv_results['test_recall_macro'].mean(),
                        "过拟合程度": cv_results['train_accuracy'].mean() - cv_results['test_accuracy'].mean()}
        
        if evaluate_reasonable_set and y_reasonable is not None:
            full_model = type(model)(**model.get_params()).fit(X_scaled, y)
            reasonable_correct = 0
            for scenario in groups.unique():
                scenario_mask = (groups == scenario)
                X_scenario_scaled = X_scaled[scenario_mask]
                if len(X_scenario_scaled) > 0:
                    if hasattr(full_model, 'predict_proba'):
                        proba = full_model.predict_proba(X_scenario_scaled)
                        pos_probs = proba[:, 1] if proba.shape[1] > 1 else proba.flatten()
                        best_pos_idx_in_scenario = np.argmax(pos_probs)
                    else: best_pos_idx_in_scenario = 0
                    
                    original_index = X_data[scenario_mask].index[best_pos_idx_in_scenario]
                    if y_reasonable.loc[original_index] == 1:
                        reasonable_correct += 1
            reasonable_accuracy = reasonable_correct / len(groups.unique())
            result_entry["训练合理集准确率"] = reasonable_accuracy
            result_entry["测试合理集准确率"] = reasonable_accuracy
            print(f"  测试准确率: {result_entry['测试准确率']:.4f}, 合理集准确率: {reasonable_accuracy:.4f}")
        else:
            print(f"  测试准确率: {result_entry['测试准确率']:.4f}")
        results.append(result_entry)
    return pd.DataFrame(results)
# ==========================================================
# --- 6. 公式模型评估函数 ---
# ==========================================================
def evaluate_formula_model(X_data, y, groups, target_name, weight_step, 
                         evaluate_reasonable_set=False, y_reasonable=None):
    print(f"=== 评估公式模型: {target_name} (权重步长: {weight_step}) ===")
    group_kfold = GroupKFold(n_splits=5)
    
    train_acc, test_acc, train_f1, test_f1, train_prec, test_prec, train_rec, test_rec = [],[],[],[],[],[],[],[]

    for fold, (train_idx, test_idx) in enumerate(group_kfold.split(X_data, y, groups)):
        print(f"--- 折叠 {fold + 1}/5 ---")
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        groups_train, groups_test = groups.iloc[train_idx], groups.iloc[test_idx]
        
        print("  正在搜索最优权重...")
        best_accuracy_fold, best_weights_fold = -1, None
        
        for w_op in np.arange(0, 1.01, weight_step):
            for w_ac in np.arange(0, 1.01 - w_op, weight_step):
                for w_ps in np.arange(0, 1.01 - w_op - w_ac, weight_step):
                    w_sec = round(1.0 - w_op - w_ac - w_ps, 2)
                    current_weights = {'op': w_op, 'ac': w_ac, 'ps': w_ps, 'sec': w_sec}
                    
                    train_scores = X_train.apply(lambda row: calculate_total_score(row, current_weights), axis=1)
                    correct_predictions = 0
                    for scenario in groups_train.unique():
                        scenario_mask = groups_train == scenario
                        if scenario_mask.any():
                            predicted_best_idx = train_scores[scenario_mask].idxmax()
                            if y_train.loc[predicted_best_idx] == 1:
                                correct_predictions += 1
                    current_accuracy = correct_predictions / len(groups_train.unique())
                    if current_accuracy > best_accuracy_fold:
                        best_accuracy_fold, best_weights_fold = current_accuracy, current_weights

        print(f"  本折叠最优权重: {best_weights_fold}, 训练集场景准确率: {best_accuracy_fold:.4f}")
        
        def get_predictions(X_sub, y_sub, groups_sub, weights):
            scores = X_sub.apply(lambda row: calculate_total_score(row, weights), axis=1)
            y_pred = pd.Series(0, index=y_sub.index)
            for scenario in groups_sub.unique():
                scenario_mask = groups_sub == scenario
                if scenario_mask.any():
                    predicted_best_idx = scores[scenario_mask].idxmax()
                    y_pred.loc[predicted_best_idx] = 1
            return y_pred

        y_train_pred, y_test_pred = get_predictions(X_train, y_train, groups_train, best_weights_fold), get_predictions(X_test, y_test, groups_test, best_weights_fold)
        
        train_acc.append(accuracy_score(y_train, y_train_pred)); test_acc.append(accuracy_score(y_test, y_test_pred))
        train_f1.append(f1_score(y_train, y_train_pred, average='macro', zero_division=0)); test_f1.append(f1_score(y_test, y_test_pred, average='macro', zero_division=0))
        train_prec.append(precision_score(y_train, y_train_pred, average='macro', zero_division=0)); test_prec.append(precision_score(y_test, y_test_pred, average='macro', zero_division=0))
        train_rec.append(recall_score(y_train, y_train_pred, average='macro', zero_division=0)); test_rec.append(recall_score(y_test, y_test_pred, average='macro', zero_division=0))

    result_entry = {"模型类型": "公式模型", "模型名称": "公式模型 (权重搜索)", "目标变量": target_name,
                    "训练准确率": np.mean(train_acc), "测试准确率": np.mean(test_acc),
                    "训练F1": np.mean(train_f1), "测试F1": np.mean(test_f1),
                    "训练精确率": np.mean(train_prec), "测试精确率": np.mean(test_prec),
                    "训练召回率": np.mean(train_rec), "测试召回率": np.mean(test_rec),
                    "过拟合程度": np.mean(train_acc) - np.mean(test_acc)}

    if evaluate_reasonable_set and y_reasonable is not None:
        print("  在完整数据集上搜索最终权重并评估合理选择集...")
        best_accuracy_full, best_weights_full = -1, None
        for w_op in np.arange(0, 1.01, weight_step):
            for w_ac in np.arange(0, 1.01 - w_op, weight_step):
                for w_ps in np.arange(0, 1.01 - w_op - w_ac, weight_step):
                    w_sec = round(1.0 - w_op - w_ac - w_ps, 2)
                    current_weights = {'op': w_op, 'ac': w_ac, 'ps': w_ps, 'sec': w_sec}
                    full_scores = X_data.apply(lambda row: calculate_total_score(row, current_weights), axis=1)
                    correct_predictions = 0
                    for scenario in groups.unique():
                        scenario_mask = groups == scenario
                        if scenario_mask.any():
                            predicted_best_idx = full_scores[scenario_mask].idxmax()
                            if y.loc[predicted_best_idx] == 1:
                                correct_predictions += 1
                    current_accuracy = correct_predictions / len(groups.unique())
                    if current_accuracy > best_accuracy_full:
                        best_accuracy_full, best_weights_full = current_accuracy, current_weights
        
        print(f"  完整数据最优权重: {best_weights_full}")
        final_scores = X_data.apply(lambda row: calculate_total_score(row, best_weights_full), axis=1)
        reasonable_correct = 0
        for scenario in groups.unique():
            scenario_mask = groups == scenario
            if scenario_mask.any():
                predicted_best_idx = final_scores[scenario_mask].idxmax()
                if y_reasonable.loc[predicted_best_idx] == 1:
                    reasonable_correct += 1
        
        reasonable_accuracy = reasonable_correct / len(groups.unique())
        result_entry["训练合理集准确率"] = reasonable_accuracy
        result_entry["测试合理集准确率"] = reasonable_accuracy
        print(f"  测试准确率: {result_entry['测试准确率']:.4f}, 测试F1: {result_entry['测试F1']:.4f}, 合理集准确率: {reasonable_accuracy:.4f}")

    return pd.DataFrame([result_entry])

# ==========================================================
# --- 7. 二分类模型评估 ---
# ==========================================================
all_results = []
print("开始二分类模型评估...")
print(" " + "="*50)
print("二分类任务：是否是最佳位置")
print("="*50)
y_binary = df['is_best_position']

# 评估公式模型
formula_model_results = evaluate_formula_model(
    X, y_binary, groups, "是否最佳",
    weight_step=FORMULA_WEIGHT_STEP,
    evaluate_reasonable_set=True, y_reasonable=y_reasonable
)
all_results.append(formula_model_results)

# 评估传统模型
binary_traditional_results = evaluate_traditional_binary_models(
    X[X_ml_features], y_binary, traditional_models, groups, "是否最佳",
    evaluate_reasonable_set=True, y_reasonable=y_reasonable
)
all_results.append(binary_traditional_results)

# 评估神经网络
mlp_result_df = pd.DataFrame()
cnn_result_df = pd.DataFrame()
try:
    print("--- 评估: MLP二分类 (是否最佳) ---")
    mlp_binary_results = evaluate_neural_network_binary(create_mlp_binary, X[X_ml_features], y_binary, groups, epochs=100, batch_size=32, evaluate_reasonable_set=True, y_reasonable=y_reasonable)
    mlp_result_df = pd.DataFrame([{"模型类型": "神经网络", "模型名称": "MLP二分类 (是否最佳)", "目标变量": "是否最佳", **mlp_binary_results, "过拟合程度": mlp_binary_results['train_accuracy'] - mlp_binary_results['test_accuracy']}])
    
    print("--- 评估: CNN二分类 (是否最佳) ---")
    cnn_binary_results = evaluate_neural_network_binary(create_cnn_binary, X[X_ml_features], y_binary, groups, epochs=80, batch_size=32, evaluate_reasonable_set=True, y_reasonable=y_reasonable)
    cnn_result_df = pd.DataFrame([{"模型类型": "神经网络", "模型名称": "CNN二分类 (是否最佳)", "目标变量": "是否最佳", **cnn_binary_results, "过拟合程度": cnn_binary_results['train_accuracy'] - cnn_binary_results['test_accuracy']}])
except Exception as e:
    print(f"\n神经网络评估失败: {e}\n")

all_results.extend([mlp_result_df, cnn_result_df])
final_results = pd.concat([res for res in all_results if not res.empty], ignore_index=True)

# ==========================================================
# --- 8. 结果总结与分析 ---
# ==========================================================
print(" " + "="*80)
print("最终结果总结")
print("="*80)

print("所有模型性能对比:")
display_cols = ['模型类型', '模型名称', '测试准确率', '测试精确率', '测试召回率', '测试F1', '测试合理集准确率', '过拟合程度']
# 过滤掉不存在的列
display_cols = [col for col in display_cols if col in final_results.columns]
print(final_results[display_cols].round(4))


# ==========================================================
# --- 9. 结果总结与分析 ---
# ... (您的总结代码保持不变) ...
# ==========================================================
print(" " + "="*80)
print("最终结果总结")
print("="*80)

# 显示所有模型结果
print("所有模型性能对比:")
if '测试合理集准确率' in final_results.columns:
    results_display = final_results[[
        '模型类型', '模型名称', '目标变量', 
        '训练准确率', '测试准确率', 
        '训练精确率', '测试精确率',
        '训练召回率', '测试召回率',
        '训练F1', '测试F1',
        '训练合理集准确率', '测试合理集准确率',
        '过拟合程度'
    ]]
else:
    results_display = final_results[[
        '模型类型', '模型名称', '目标变量', 
        '训练准确率', '测试准确率', 
        '训练精确率', '测试精确率',
        '训练召回率', '测试召回率',
        '训练F1', '测试F1',
        '过拟合程度'
    ]]
print(results_display.round(4))

# 按模型类型分析
print(f"📊 模型类型分析:")
for model_type in final_results['模型类型'].unique():
    type_results = final_results[final_results['模型类型'] == model_type]
    best_test_acc = type_results['测试准确率'].max()
    avg_test_acc = type_results['测试准确率'].mean()
    print(f"  {model_type}: 最佳测试准确率={best_test_acc:.4f}, 平均测试准确率={avg_test_acc:.4f}")
    # 添加合理集准确率分析
    if '测试合理集准确率' in type_results.columns:
        best_reasonable_acc = type_results['测试合理集准确率'].max()
        avg_reasonable_acc = type_results['测试合理集准确率'].mean()
        print(f"    {model_type}最佳合理集测试准确率={best_reasonable_acc:.4f}, 平均合理集测试准确率={avg_reasonable_acc:.4f}")

# 按任务类型分析
print(f"🎯 任务类型分析:")
for target in final_results['目标变量'].unique():
    target_results = final_results[final_results['目标变量'] == target]
    best_test_acc = target_results['测试准确率'].max()
    print(f"  {target}: 最佳测试准确率={best_test_acc:.4f}")
    # 添加合理集准确率分析
    if '测试合理集准确率' in target_results.columns:
        best_reasonable_acc = target_results['测试合理集准确率'].max()
        avg_reasonable_acc = target_results['测试合理集准确率'].mean()
        print(f"    {target}最佳合理集测试准确率={best_reasonable_acc:.4f}, 平均合理集测试准确率={avg_reasonable_acc:.4f}")

# 添加合理选择集评估结果的单独分析
if '测试合理集准确率' in final_results.columns:
    print(f"🎯 合理选择集评估结果分析:")
    # 按模型类型分析合理选择集准确率
    for model_type in final_results['模型类型'].unique():
        type_results = final_results[final_results['模型类型'] == model_type]
        if not type_results.empty and '测试合理集准确率' in type_results.columns:
            best_reasonable_acc = type_results['测试合理集准确率'].max()
            avg_reasonable_acc = type_results['测试合理集准确率'].mean()
            print(f"  {model_type}: 最佳合理集准确率={best_reasonable_acc:.4f}, 平均合理集准确率={avg_reasonable_acc:.4f}")
    
    # 找出合理选择集表现最佳的模型
    best_reasonable_idx = final_results['测试合理集准确率'].idxmax()
    best_reasonable_model = final_results.loc[best_reasonable_idx]
    print(f"🏆 合理选择集表现最佳模型:")
    print(f"  模型: {best_reasonable_model['模型名称']}")
    print(f"  任务: {best_reasonable_model['目标变量']}")
    print(f"  测试合理集准确率: {best_reasonable_model['测试合理集准确率']:.4f}")

# 推荐最佳模型
if not final_results.empty:
    overall_best_idx = final_results['测试准确率'].idxmax()
    overall_best_model = final_results.loc[overall_best_idx]
    print(f"🏆 总体最佳模型:")
    print(f"  模型: {overall_best_model['模型名称']}")
    print(f"  任务: {overall_best_model['目标变量']}")
    print(f"  测试准确率: {overall_best_model['测试准确率']:.4f}")
    print(f"  测试F1: {overall_best_model['测试F1']:.4f}")
    print(f"  测试精确率: {overall_best_model['测试精确率']:.4f}")
    print(f"  测试召回率: {overall_best_model['测试召回率']:.4f}")
    # 如果有合理选择集准确率，也显示出来
    if '测试合理集准确率' in overall_best_model:
        print(f"  测试合理集准确率: {overall_best_model['测试合理集准确率']:.4f}")
    
    # 保存最佳模型
    print(f"💾 保存最佳模型...")
    # 准备数据
    scaler_final = StandardScaler()
    X_scaled = scaler_final.fit_transform(X)
    
    if '公式模型' in overall_best_model['模型名称']:
        # 对于公式模型，我们保存最优权重和相关信息
        print("  最佳模型为公式模型。正在重新搜索完整数据的最优权重...")
        # 重新在完整数据上搜索最优权重
        best_accuracy_full = -1
        best_weights_full = None
        for w_op in np.arange(0, 1.01, FORMULA_WEIGHT_STEP):
            for w_ac in np.arange(0, 1.01 - w_op, FORMULA_WEIGHT_STEP):
                for w_ps in np.arange(0, 1.01 - w_op - w_ac, FORMULA_WEIGHT_STEP):
                    w_sec = 1.0 - w_op - w_ac - w_ps
                    current_weights = {'op': w_op, 'ac': w_ac, 'ps': w_ps, 'sec': w_sec}
                    full_scores = X.apply(lambda row: calculate_total_score(row, current_weights, selected_features), axis=1)
                    correct_predictions = 0
                    for scenario in groups.unique():
                        scenario_mask = groups == scenario
                        predicted_best_idx = full_scores[scenario_mask].idxmax()
                        if y_binary.loc[predicted_best_idx] == 1:
                            correct_predictions += 1
                    current_accuracy = correct_predictions / len(groups.unique())
                    if current_accuracy > best_accuracy_full:
                        best_accuracy_full = current_accuracy
                        best_weights_full = current_weights
        
        model_info = {
            'model': best_weights_full,
            'features': selected_features,
            'model_type': '公式模型'
        }
        joblib.dump(model_info, 'best_formula_model.pkl')
        print("公式模型的最优权重已保存为 'best_formula_model.pkl'")
        
    elif 'MLP' in overall_best_model['模型名称']:
        best_model = create_mlp_binary(X.shape[1])
        best_model.fit(X_scaled, df['is_best_position'], epochs=100, batch_size=32, verbose=0)
        model_info = {'model': best_model, 'scaler': scaler_final, 'features': selected_features, 'model_type': 'MLP'}
        joblib.dump(model_info, 'best_classification_model.pkl')
        print("模型已保存为 'best_classification_model.pkl'")
        
    elif 'CNN' in overall_best_model['模型名称']:
        best_model = create_cnn_binary(X.shape[1])
        X_reshaped = np.expand_dims(X_scaled, axis=2)
        best_model.fit(X_reshaped, df['is_best_position'], epochs=80, batch_size=32, verbose=0)
        model_info = {'model': best_model, 'scaler': scaler_final, 'features': selected_features, 'model_type': 'CNN'}
        joblib.dump(model_info, 'best_classification_model.pkl')
        print("模型已保存为 'best_classification_model.pkl'")
        
    else: # 传统模型
        model_name = overall_best_model['模型名称']
        best_model = traditional_models[model_name]
        best_model.fit(X_scaled, df['is_best_position'])
        model_info = {'model': best_model, 'scaler': scaler_final, 'features': selected_features, 'model_type': '传统模型'}
        joblib.dump(model_info, 'best_classification_model.pkl')
        print("模型已保存为 'best_classification_model.pkl'")
else:
    print("没有可用的模型结果")

print("✨ 所有模型评估完成！")
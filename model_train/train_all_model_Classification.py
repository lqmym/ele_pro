import pandas as pd
import numpy as np
from sklearn.model_selection import GroupKFold, cross_validate, train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, mean_absolute_error
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
import warnings
warnings.filterwarnings('ignore')
# 神经网络相关导入
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, BatchNormalization, Input, Conv1D, Flatten
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2
from tensorflow.keras.utils import to_categorical
import joblib
import traceback
# ==========================================================
# --- 1. 数据准备和问题重构 ---
# ==========================================================
print("加载数据并重新定义问题...")
try:
    df = pd.read_csv('training_dataset_merge_new.csv')
except FileNotFoundError:
    print("错误: 'training_dataset_merge_new.csv' 未找到。")
    exit()
print(f"原始数据集: {df.shape[0]} 样本, {df.shape[1]} 特征")
# 创建新的目标变量
def create_ranking_targets(df):
    """创建排名目标变量"""
    df_rank = df.copy()
    # 方法1: 二分类 - 是否是最佳位置
    df_rank['is_best_position'] = 0
    best_positions = df_rank.groupby('scenario_id')['popularity_score'].idxmax()
    df_rank.loc[best_positions, 'is_best_position'] = 1
    # 方法4: 合理选择集 (两阶段混合算法) - 保留用于评估
    df_rank['in_reasonable_set'] = 0
    for scenario in df_rank['scenario_id'].unique():
        scenario_mask = df_rank['scenario_id'] == scenario
        scenario_data = df_rank[scenario_mask]
        # 找出当前场景中的最高分数
        max_score = scenario_data['popularity_score'].max()
        if max_score >= 0.8:  # 绝对优势阈值 (80%)
            # 如果最高分数超过80%，只有最高分数的位置被认为是合理的
            best_pos = scenario_data['popularity_score'].idxmax()
            df_rank.loc[best_pos, 'in_reasonable_set'] = 1
        else:  # 相对显著性因子 (0.76)
            # 使用相对比例判断，分数超过最高分数76%的都被认为是合理的
            threshold = max_score * 0.76
            reasonable_positions = scenario_data[scenario_data['popularity_score'] >= threshold].index
            df_rank.loc[reasonable_positions, 'in_reasonable_set'] = 1
    return df_rank

# 应用新的目标变量
df = create_ranking_targets(df)
print("新的目标变量已创建。")
y_reasonable = df['in_reasonable_set']

# 特征选择
selected_features = [
    'layout_category', 'dist_to_door', 'dist_to_button', 
    'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
    # 'floor_difference', 
    'is_button_pos', 
    'rows', 'cols'
]
print(f"使用特征数量: {len(selected_features)}")
X = df[selected_features]
groups = df['scenario_id']

# ==========================================================
# --- 2. 神经网络模型定义 (仅二分类) ---
# ==========================================================
def create_mlp_binary(input_dim):
    """创建二分类MLP模型"""
    model = Sequential([
        Input(shape=(input_dim,)),
        Dense(64, activation='relu', kernel_regularizer=l2(0.001)),
        BatchNormalization(),
        Dropout(0.3),
        Dense(32, activation='relu', kernel_regularizer=l2(0.001)),
        BatchNormalization(),
        Dropout(0.25),
        Dense(16, activation='relu'),
        Dropout(0.2),
        Dense(1, activation='sigmoid')  # 二分类输出
    ])
    model.compile(
        optimizer=Adam(learning_rate=0.0005),
        loss='binary_crossentropy',
        metrics=['accuracy', 'precision', 'recall']
    )
    return model

def create_cnn_binary(input_dim):
    """创建二分类CNN模型"""
    model = Sequential([
        Input(shape=(input_dim, 1)),  # 为CNN添加通道维度
        Conv1D(filters=16, kernel_size=2, activation='relu', padding='same'),
        BatchNormalization(),
        Dropout(0.3),
        Conv1D(filters=8, kernel_size=2, activation='relu', padding='same'),
        BatchNormalization(),
        Dropout(0.25),
        Flatten(),
        Dense(16, activation='relu'),
        Dropout(0.2),
        Dense(1, activation='sigmoid')  # 二分类输出
    ])
    model.compile(
        optimizer=Adam(learning_rate=0.0005),
        loss='binary_crossentropy',
        metrics=['accuracy']
    )
    return model

# ==========================================================
# --- 3. 修复的神经网络评估函数 (仅二分类) ---
# ==========================================================
def evaluate_neural_network_binary(model_creator, X, y, groups, n_splits=5, epochs=100, 
                                 batch_size=32, evaluate_reasonable_set=False, y_reasonable=None):
    """评估神经网络二分类模型，K折CV评估主任务，可选地在完整数据上评估合理集"""
    group_kfold = GroupKFold(n_splits=n_splits)
    scaler = StandardScaler()
    train_acc_scores = []
    test_acc_scores = []
    train_f1_scores = []
    test_f1_scores = []
    train_precision_scores = []
    test_precision_scores = []
    train_recall_scores = []
    test_recall_scores = []

    for fold, (train_idx, test_idx) in enumerate(group_kfold.split(X, y, groups)):
        print(f"  折叠 {fold + 1}/{n_splits}", end=" | ")
        # 分割数据
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        # 处理y的分割
        if hasattr(y, 'iloc'):  # 如果是pandas Series
            y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        else:  # 如果是numpy array
            y_train, y_test = y[train_idx], y[test_idx]

        # 标准化
        scaler_fold = StandardScaler() # 为每个fold创建独立的scaler
        X_train_scaled = scaler_fold.fit_transform(X_train)
        X_test_scaled = scaler_fold.transform(X_test)

        # 为CNN重塑数据
        if 'cnn' in model_creator.__name__.lower():
            X_train_reshaped = np.expand_dims(X_train_scaled, axis=2)
            X_test_reshaped = np.expand_dims(X_test_scaled, axis=2)
            input_dim = X_train_reshaped.shape[1]
        else:
            input_dim = X_train_scaled.shape[1]

        # 创建模型
        model = model_creator(input_dim)
        y_train_cat = y_train
        y_test_cat = y_test

        # 回调函数
        early_stop = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True, verbose=0)
        reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=8, min_lr=1e-6, verbose=0)

        # 训练模型
        if 'cnn' in model_creator.__name__.lower():
            history = model.fit(
                X_train_reshaped, y_train_cat,
                validation_data=(X_test_reshaped, y_test_cat),
                epochs=epochs,
                batch_size=batch_size,
                callbacks=[early_stop, reduce_lr],
                verbose=0
            )
            # 预测
            y_train_pred_proba = model.predict(X_train_reshaped, verbose=0)
            y_test_pred_proba = model.predict(X_test_reshaped, verbose=0)
        else:
            history = model.fit(
                X_train_scaled, y_train_cat,
                validation_data=(X_test_scaled, y_test_cat),
                epochs=epochs,
                batch_size=batch_size,
                callbacks=[early_stop, reduce_lr],
                verbose=0
            )
            # 预测
            y_train_pred_proba = model.predict(X_train_scaled, verbose=0)
            y_test_pred_proba = model.predict(X_test_scaled, verbose=0)

        # 转换预测结果为类别
        y_train_pred = (y_train_pred_proba > 0.5).astype(int).flatten()
        y_test_pred = (y_test_pred_proba > 0.5).astype(int).flatten()

        # 计算指标
        train_acc = accuracy_score(y_train, y_train_pred)
        test_acc = accuracy_score(y_test, y_test_pred)
        # 使用 binary 平均方式计算 F1, Precision, Recall
        train_f1 = f1_score(y_train, y_train_pred, average='binary', zero_division=0)
        test_f1 = f1_score(y_test, y_test_pred, average='binary', zero_division=0)
        train_precision = precision_score(y_train, y_train_pred, average='binary', zero_division=0)
        test_precision = precision_score(y_test, y_test_pred, average='binary', zero_division=0)
        train_recall = recall_score(y_train, y_train_pred, average='binary', zero_division=0)
        test_recall = recall_score(y_test, y_test_pred, average='binary', zero_division=0)

        train_acc_scores.append(train_acc)
        test_acc_scores.append(test_acc)
        train_f1_scores.append(train_f1)
        test_f1_scores.append(test_f1)
        train_precision_scores.append(train_precision)
        test_precision_scores.append(test_precision)
        train_recall_scores.append(train_recall)
        test_recall_scores.append(test_recall)

        print(f"训练准确率: {train_acc:.4f}, 测试准确率: {test_acc:.4f}, 测试F1: {test_f1:.4f}, 测试精确率: {test_precision:.4f}, 测试召回率: {test_recall:.4f}")

    result = {
        'train_accuracy': np.mean(train_acc_scores),
        'test_accuracy': np.mean(test_acc_scores),
        'train_f1': np.mean(train_f1_scores),
        'test_f1': np.mean(test_f1_scores),
        'train_precision': np.mean(train_precision_scores),
        'test_precision': np.mean(test_precision_scores),
        'train_recall': np.mean(train_recall_scores),
        'test_recall': np.mean(test_recall_scores)
    }
    # 评估合理选择集 - 在完整数据集上
    if evaluate_reasonable_set and y_reasonable is not None:
        print("  在完整数据集上评估合理选择集...")
        scaler_full = StandardScaler()
        X_full_scaled = scaler_full.fit_transform(X)
        
        # 训练完整模型
        full_model = model_creator(X_full_scaled.shape[1])
        if 'cnn' in model_creator.__name__.lower():
            X_full_reshaped = np.expand_dims(X_full_scaled, axis=2)
            full_model.fit(X_full_reshaped, y, epochs=epochs, batch_size=batch_size, verbose=0, callbacks=[early_stop, reduce_lr])
            y_full_pred_proba = full_model.predict(X_full_reshaped, verbose=0)
        else:
            full_model.fit(X_full_scaled, y, epochs=epochs, batch_size=batch_size, verbose=0, callbacks=[early_stop, reduce_lr])
            y_full_pred_proba = full_model.predict(X_full_scaled, verbose=0)

        y_full_pred = (y_full_pred_proba > 0.5).astype(int).flatten()

        # 计算合理选择集准确率
        unique_scenarios = groups.unique()
        reasonable_correct = 0
        for scenario in unique_scenarios:
            scenario_mask = groups == scenario
            if np.any(scenario_mask):
                X_scenario_scaled = X_full_scaled[scenario_mask]
                # 获取该场景的预测概率
                scenario_probs = y_full_pred_proba[scenario_mask].flatten()
                # 找出该场景中预测概率最高的位置
                best_pos_idx = np.argmax(scenario_probs)
                # 获取在原始数据中的索引
                scenario_indices = np.where(scenario_mask)[0]
                if best_pos_idx < len(scenario_indices):
                    actual_index = scenario_indices[best_pos_idx]
                    # 检查该位置是否在合理选择集中
                    if hasattr(y_reasonable, 'iloc'):
                        if actual_index < len(y_reasonable) and y_reasonable.iloc[actual_index] == 1:
                            reasonable_correct += 1
                    else:
                        if actual_index < len(y_reasonable) and y_reasonable[actual_index] == 1:
                            reasonable_correct += 1
        reasonable_accuracy = reasonable_correct / len(unique_scenarios) if len(unique_scenarios) > 0 else 0
        # 对于神经网络模型，训练集和测试集上的合理集评估也是一样的，因为模型在完整数据上训练
        result['train_reasonable_accuracy'] = reasonable_accuracy
        result['test_reasonable_accuracy'] = reasonable_accuracy
        print(f"  完整数据合理集准确率: {reasonable_accuracy:.4f}")
    return result

# ==========================================================
# --- 4. 传统模型配置 (仅二分类) ---
# ==========================================================
traditional_models = {
    "逻辑回归 (是否最佳)": LogisticRegression(random_state=42, max_iter=1000, C=0.5),
    "随机森林分类 (是否最佳)": RandomForestClassifier(
        random_state=42, n_estimators=100, max_depth=6, 
        min_samples_split=10, min_samples_leaf=5, class_weight='balanced'
    ),
    "XGBoost分类 (是否最佳)": XGBClassifier(
        random_state=42, n_estimators=100, max_depth=4, 
        learning_rate=0.1, n_jobs=-1
    ),
    "LightGBM分类 (是否最佳)": LGBMClassifier(
        random_state=42, n_estimators=100, max_depth=4, 
        learning_rate=0.1, n_jobs=-1, verbose=-1
    ),
}

# ==========================================================
# --- 5. 传统模型评估函数 (仅二分类) ---
# ==========================================================
def evaluate_traditional_binary_models(X, y, models_dict, groups, target_name, 
                                     evaluate_reasonable_set=False, y_reasonable=None):
    """评估传统机器学习二分类模型，支持合理选择集评估"""
    print(f"=== 评估传统模型: {target_name} ===")
    scaler = StandardScaler()
    group_kfold = GroupKFold(n_splits=5)
    results = []
    for name, model in models_dict.items():
        if target_name not in name:
            continue
        print(f"--- 交叉验证: {name} ---")
        # 调整类别权重
        if '是否最佳' in name and hasattr(model, 'scale_pos_weight'):
            pos_ratio = (y == 1).mean()
            if pos_ratio > 0:
                model.set_params(scale_pos_weight=(1 - pos_ratio) / pos_ratio)

        X_scaled = scaler.fit_transform(X)
        # 使用包含精确率、召回率、F1的scoring
        scoring = ['accuracy', 'f1_macro', 'precision_macro', 'recall_macro']
        cv_results = cross_validate(
            model, X_scaled, y, 
            groups=groups,
            cv=group_kfold,
            scoring=scoring,
            return_train_score=True,
            n_jobs=-1
        )
        result_entry = {
            "模型类型": "传统模型",
            "模型名称": name,
            "目标变量": target_name,
            "训练准确率": cv_results['train_accuracy'].mean(),
            "测试准确率": cv_results['test_accuracy'].mean(),
            "训练F1": cv_results['train_f1_macro'].mean(),
            "测试F1": cv_results['test_f1_macro'].mean(),
            "训练精确率": cv_results['train_precision_macro'].mean(),
            "测试精确率": cv_results['test_precision_macro'].mean(),
            "训练召回率": cv_results['train_recall_macro'].mean(),
            "测试召回率": cv_results['test_recall_macro'].mean(),
            "过拟合程度": cv_results['train_accuracy'].mean() - cv_results['test_accuracy'].mean()
        }
        # 如果需要评估合理选择集 - 使用完整数据集训练和评估
        if evaluate_reasonable_set and y_reasonable is not None:
            # 训练一个完整模型（在所有数据上）
            full_model = type(model)(**model.get_params()) # 创建模型的新实例
            full_model.fit(X_scaled, y)

            # 获取每个场景的预测（在所有数据上）
            unique_scenarios = groups.unique()
            reasonable_correct = 0
            for scenario in unique_scenarios:
                scenario_mask = groups == scenario
                X_scenario_scaled = X_scaled[scenario_mask]
                if len(X_scenario_scaled) > 0:
                    # 获取该场景的预测概率（在所有数据上）
                    if hasattr(full_model, 'predict_proba'):
                        proba = full_model.predict_proba(X_scenario_scaled)
                        # 二分类：选择正类概率最高的位置
                        if proba.shape[1] > 1:
                            pos_probs = proba[:, 1]
                        else:
                            pos_probs = proba.flatten()
                        best_pos_idx = np.argmax(pos_probs)
                    else:
                        best_pos_idx = 0
                    # 获取在原始数据中的索引
                    scenario_indices = np.where(scenario_mask)[0]
                    if best_pos_idx < len(scenario_indices):
                        actual_index = scenario_indices[best_pos_idx]
                        # 检查该位置是否在合理选择集中（使用所有数据的标签）
                        if hasattr(y_reasonable, 'iloc'):
                            if actual_index < len(y_reasonable) and y_reasonable.iloc[actual_index] == 1:
                                reasonable_correct += 1
                        else:
                            if actual_index < len(y_reasonable) and y_reasonable[actual_index] == 1:
                                reasonable_correct += 1
            reasonable_accuracy = reasonable_correct / len(unique_scenarios) if len(unique_scenarios) > 0 else 0
            # 对于传统模型，训练集和测试集上的合理集评估是一样的，因为模型在完整数据上训练
            result_entry["训练合理集准确率"] = reasonable_accuracy
            result_entry["测试合理集准确率"] = reasonable_accuracy
            print(f"  测试准确率: {cv_results['test_accuracy'].mean():.4f}, 测试F1: {cv_results['test_f1_macro'].mean():.4f}, 测试精确率: {cv_results['test_precision_macro'].mean():.4f}, 测试召回率: {cv_results['test_recall_macro'].mean():.4f}, 合理集准确率: {reasonable_accuracy:.4f}")
        else:
            print(f"  测试准确率: {cv_results['test_accuracy'].mean():.4f}, 测试F1: {cv_results['test_f1_macro'].mean():.4f}, 测试精确率: {cv_results['test_precision_macro'].mean():.4f}, 测试召回率: {cv_results['test_recall_macro'].mean():.4f}")
        results.append(result_entry)
    return pd.DataFrame(results)

# ==========================================================
# --- 6. 二分类模型评估 ---
# ==========================================================
all_results = []
print("开始二分类模型评估...")

# 1. 二分类任务：是否是最佳位置
print(" " + "="*50)
print("二分类任务：是否是最佳位置")
print("="*50)
y_binary = df['is_best_position']

# 评估传统模型
binary_traditional_results = evaluate_traditional_binary_models(
    X, y_binary, traditional_models, groups, "是否最佳",
    evaluate_reasonable_set=True, y_reasonable=y_reasonable
)
all_results.append(binary_traditional_results)

# 评估MLP二分类
print("--- 评估: MLP二分类 (是否最佳) ---")
mlp_binary_results = evaluate_neural_network_binary(
    create_mlp_binary, X, y_binary, groups, 
    epochs=100, batch_size=32,
    evaluate_reasonable_set=True, y_reasonable=y_reasonable
)
mlp_result_df = pd.DataFrame([{
    "模型类型": "神经网络",
    "模型名称": "MLP二分类 (是否最佳)",
    "目标变量": "是否最佳",
    "训练准确率": mlp_binary_results['train_accuracy'],
    "测试准确率": mlp_binary_results['test_accuracy'],
    "训练F1": mlp_binary_results['train_f1'],
    "测试F1": mlp_binary_results['test_f1'],
    "训练精确率": mlp_binary_results['train_precision'],
    "测试精确率": mlp_binary_results['test_precision'],
    "训练召回率": mlp_binary_results['train_recall'],
    "测试召回率": mlp_binary_results['test_recall'],
    "过拟合程度": mlp_binary_results['train_accuracy'] - mlp_binary_results['test_accuracy'],
    "训练合理集准确率": mlp_binary_results.get('train_reasonable_accuracy', np.nan),
    "测试合理集准确率": mlp_binary_results.get('test_reasonable_accuracy', np.nan)
}])
all_results.append(mlp_result_df)

# 评估CNN二分类
print("--- 评估: CNN二分类 (是否最佳) ---")
cnn_binary_results = evaluate_neural_network_binary(
    create_cnn_binary, X, y_binary, groups, 
    epochs=80, batch_size=32,
    evaluate_reasonable_set=True, y_reasonable=y_reasonable
)
cnn_result_df = pd.DataFrame([{
    "模型类型": "神经网络", 
    "模型名称": "CNN二分类 (是否最佳)",
    "目标变量": "是否最佳",
    "训练准确率": cnn_binary_results['train_accuracy'],
    "测试准确率": cnn_binary_results['test_accuracy'],
    "训练F1": cnn_binary_results['train_f1'],
    "测试F1": cnn_binary_results['test_f1'],
    "训练精确率": cnn_binary_results['train_precision'],
    "测试精确率": cnn_binary_results['test_precision'],
    "训练召回率": cnn_binary_results['train_recall'],
    "测试召回率": cnn_binary_results['test_recall'],
    "过拟合程度": cnn_binary_results['train_accuracy'] - cnn_binary_results['test_accuracy'],
    "训练合理集准确率": cnn_binary_results.get('train_reasonable_accuracy', np.nan),
    "测试合理集准确率": cnn_binary_results.get('test_reasonable_accuracy', np.nan)
}])
all_results.append(cnn_result_df)

# 合并所有结果
final_results = pd.concat(all_results, ignore_index=True)

# ==========================================================
# --- 7. 修复的场景级别评估函数 (仅二分类) ---
# ==========================================================
def evaluate_scenario_level_binary_fixed(df, model, features, target_column, model_type='traditional'):
    """修复的场景级别二分类评估函数"""
    print(f"=== 场景级别评估: {model_type} ===")
    # 分割场景
    unique_scenarios = df['scenario_id'].unique()
    train_scenarios, test_scenarios = train_test_split(unique_scenarios, test_size=0.2, random_state=42)
    train_mask = df['scenario_id'].isin(train_scenarios)
    test_mask = df['scenario_id'].isin(test_scenarios)

    X_train = df[train_mask][features]
    X_test = df[test_mask][features]
    y_train = df[train_mask][target_column]
    y_test = df[test_mask][target_column]

    # 训练模型
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    if model_type == 'traditional':
        model.fit(X_train_scaled, y_train)
    elif model_type == 'mlp':
        model.fit(X_train_scaled, y_train, epochs=100, batch_size=32, verbose=0)
    elif model_type == 'cnn':
        X_train_reshaped = np.expand_dims(X_train_scaled, axis=2)
        model.fit(X_train_reshaped, y_train, epochs=80, batch_size=32, verbose=0)

    # 修复的场景级别评估逻辑
    scenario_performance = []
    for scenario in test_scenarios:
        scenario_mask = (df['scenario_id'] == scenario) & test_mask
        if scenario_mask.sum() == 0:
            continue
        scenario_data = df[scenario_mask]
        scenario_features = scenario_data[features]
        scenario_features_scaled = scaler.transform(scenario_features)
        
        # 获取场景内数据的原始索引
        scenario_original_indices = scenario_data.index

        # 获取预测概率
        if model_type == 'traditional':
            if hasattr(model, 'predict_proba'):
                scenario_proba = model.predict_proba(scenario_features_scaled)
                # 二分类：选择正类概率最高的位置
                if scenario_proba.shape[1] > 1:
                    pos_probs = scenario_proba[:, 1]  # 正类概率
                else:
                    pos_probs = scenario_proba.flatten()
            else:
                # 对于没有predict_proba的模型，使用预测值
                scenario_pred = model.predict(scenario_features_scaled)
                pos_probs = scenario_pred.astype(float) # 假设预测值可以作为概率
        elif model_type == 'mlp':
            scenario_proba = model.predict(scenario_features_scaled, verbose=0)
            pos_probs = scenario_proba.flatten() # MLP二分类输出是 (N, 1) 形状
        elif model_type == 'cnn':
            scenario_features_reshaped = np.expand_dims(scenario_features_scaled, axis=2)
            scenario_proba = model.predict(scenario_features_reshaped, verbose=0)
            pos_probs = scenario_proba.flatten() # CNN二分类输出是 (N, 1) 形状

        # 对于二分类，选择正类概率最高的位置
        predicted_best_scenario_idx = np.argmax(pos_probs)
        
        # 获取在原始数据框中的正确索引
        predicted_best_original_idx = scenario_original_indices[predicted_best_scenario_idx]
        actual_best_original_idx = scenario_data['popularity_score'].idxmax()

        # 使用正确的索引获取数据
        predicted_best_position = df.loc[predicted_best_original_idx]
        actual_best_position = df.loc[actual_best_original_idx]

        # 检查预测是否正确 (是否预测到了实际的最佳位置)
        correct_prediction = (predicted_best_position['popularity_score'] == 
                            actual_best_position['popularity_score'])
        
        scenario_performance.append({
            'scenario_id': scenario,
            'predicted_correctly': correct_prediction,
            'predicted_score': predicted_best_position['popularity_score'],
            'actual_best_score': actual_best_position['popularity_score'],
            'positions_count': len(scenario_data)
        })

    scenario_performance_df = pd.DataFrame(scenario_performance)
    accuracy = scenario_performance_df['predicted_correctly'].mean()
    print(f"场景级别准确率: {accuracy:.4f}")
    print(f"测试场景数量: {len(scenario_performance_df)}")
    
    # 输出详细信息用于调试
    if accuracy == 0:
        print("⚠️ 场景级别准确率为0，详细分析:")
        for i, row in scenario_performance_df.iterrows():
            print(f"  场景 {row['scenario_id']}: 预测分数={row['predicted_score']:.3f}, 实际最佳分数={row['actual_best_score']:.3f}, 正确={row['predicted_correctly']}")
    return accuracy, scenario_performance_df

# ==========================================================
# --- 8. 重新运行场景级别评估 (仅二分类) ---
# ==========================================================
print("=== 重新运行场景级别评估（修复后）===")
# 选择最佳模型进行场景级别评估
best_models_info = []

# 二分类最佳模型
binary_results = final_results[final_results['目标变量'] == '是否最佳']
if not binary_results.empty:
    best_binary_idx = binary_results['测试准确率'].idxmax()
    best_binary_model_info = binary_results.loc[best_binary_idx]
    best_models_info.append(best_binary_model_info)
    print(f"最佳二分类模型: {best_binary_model_info['模型名称']}")
    print(f"测试准确率: {best_binary_model_info['测试准确率']:.4f}")
    # 根据模型类型进行场景评估
    if 'MLP' in best_binary_model_info['模型名称']:
        model = create_mlp_binary(X.shape[1])
        model_type = 'mlp'
    elif 'CNN' in best_binary_model_info['模型名称']:
        model = create_cnn_binary(X.shape[1])
        model_type = 'cnn'
    else:
        # 传统模型
        model_name = best_binary_model_info['模型名称']
        model = traditional_models[model_name]
        model_type = 'traditional'
    
    binary_scenario_accuracy, binary_details = evaluate_scenario_level_binary_fixed(
        df, model, selected_features, 'is_best_position', model_type
    )
else:
    binary_scenario_accuracy = 0
    print("没有找到二分类模型结果")

# ==========================================================
# --- 9. 结果总结与分析 ---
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

print(f"💡 修复后的场景级别表现:")
print(f"  二分类场景准确率: {binary_scenario_accuracy:.4f}")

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
    
    if 'MLP' in overall_best_model['模型名称']:
        if '二分类' in overall_best_model['模型名称']:
            best_model = create_mlp_binary(X.shape[1])
            best_model.fit(X_scaled, df['is_best_position'], epochs=100, batch_size=32, verbose=0)
    elif 'CNN' in overall_best_model['模型名称']:
        if '二分类' in overall_best_model['模型名称']:
            best_model = create_cnn_binary(X.shape[1])
            X_reshaped = np.expand_dims(X_scaled, axis=2)
            best_model.fit(X_reshaped, df['is_best_position'], epochs=80, batch_size=32, verbose=0)
    else:
        # 传统模型
        model_name = overall_best_model['模型名称']
        best_model = traditional_models[model_name]
        if '二分类' in model_name:
            best_model.fit(X_scaled, df['is_best_position'])

    model_info = {
        'model': best_model,
        'scaler': scaler_final,
        'features': selected_features,
        'model_type': overall_best_model['模型类型'],
        'target_type': overall_best_model['目标变量'],
        'test_accuracy': overall_best_model['测试准确率'],
        'class_names': None # 因为是二分类
    }
    joblib.dump(model_info, 'best_classification_model_binary_only.pkl')
    print("模型已保存为 'best_classification_model_binary_only.pkl'")
else:
    print("没有可用的模型结果")

print("✨ 二分类模型评估完成！")
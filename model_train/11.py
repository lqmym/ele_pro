# -*- coding: utf-8 -*-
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

# 神经网络相关
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, BatchNormalization, Input, Conv1D, Flatten
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2

# ========================
# 尝试导入新模型（需提前安装）
# ========================
import rtdl
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.preprocessing import QuantileTransformer


from tabpfn import TabPFNClassifier

# 添加新的baselines，FT-Transformer, TabPFN, SAINT, NODE
'''
CatBoost: 作为与XGBoost/LightGBM齐名的梯度提升树三巨头之一，它对于类别特征的处理非常出色，是一个非常强的基线。
TabNet: Google出品的开创性模型，它将注意力机制引入表格数据，兼具高性能和可解释性。
FT-Transformer: 将NLP领域的王者Transformer模型成功应用于表格数据，是目前该领域的性能标杆之一。
'''


# 固定随机种子
def set_all_seeds(seed=42):
    np.random.seed(seed)
    random.seed(seed)
    tf.random.set_seed(seed)

    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed(seed)

set_all_seeds()

# ==========================================================
# --- 0. 公式模型配置 ---
# ==========================================================
FIXED_FORMULA_WEIGHTS = {
    'op': np.float64(0.1),
    'ac': np.float64(0),
    'ps': np.float64(0.7),
    'sec': np.float64(0.2)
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
# --- 1. 数据加载与预处理 ---
# ==========================================================
print("📁 加载数据...")
df_full = pd.read_csv('training_dataset_merge_new_1102.csv')
df_full['rows'] = df_full['rows'].astype(int)
df_full['cols'] = df_full['cols'].astype(int)

def create_ranking_targets(df):
    df_rank = df.copy()
    df_rank['is_best_position'] = 0
    best_positions = df_rank.groupby('scenario_id')['popularity_score'].idxmax()
    df_rank.loc[best_positions, 'is_best_position'] = 1
    df_rank['in_reasonable_set'] = 0
    for scenario in df_rank['scenario_id'].unique():
        mask = df_rank['scenario_id'] == scenario
        sub = df_rank[mask]
        max_score = sub['popularity_score'].max()
        if max_score >= 0.8:
            best_idx = sub['popularity_score'].idxmax()
            df_rank.loc[best_idx, 'in_reasonable_set'] = 1
        else:
            threshold = max_score * 0.76
            reasonable = sub[sub['popularity_score'] >= threshold].index
            df_rank.loc[reasonable, 'in_reasonable_set'] = 1
    return df_rank

df_full = create_ranking_targets(df_full)
all_scenario_ids = df_full['scenario_id'].unique()
np.random.shuffle(all_scenario_ids)

data_ratios = [0.10, 0.20, 0.50, 1.0]
selected_features = [
    'layout_category', 'dist_to_door', 'dist_to_button',
    'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
    'is_button_pos', 'rows', 'cols', 'option_pos', 'is_wall',
]
X_ml_features = [f for f in selected_features if f != 'option_pos']

all_results_list = []

# ==========================================================
# --- 2. 评估指标（不平衡感知）---
# ==========================================================
def specificity_score(y_true, y_pred):
    tn = np.sum((y_true == 0) & (y_pred == 0))
    fp = np.sum((y_true == 0) & (y_pred == 1))
    return tn / (tn + fp) if (tn + fp) > 0 else 0

def fbeta_score_custom(y_true, y_pred, beta):
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    if prec + rec == 0:
        return 0
    return (1 + beta**2) * (prec * rec) / (beta**2 * prec + rec)

def geometric_mean_score(y_true, y_pred):
    sens = recall_score(y_true, y_pred, zero_division=0)
    spec = specificity_score(y_true, y_pred)
    return np.sqrt(sens * spec)

def balanced_accuracy_score(y_true, y_pred):
    sens = recall_score(y_true, y_pred, zero_division=0)
    spec = specificity_score(y_true, y_pred)
    return (sens + spec) / 2

# ==========================================================
# --- 3. 辅助函数 ---
# ==========================================================
def calculate_scale_pos_weight(y):
    n_pos = np.sum(y == 1)
    n_neg = np.sum(y == 0)
    return n_neg / n_pos if n_pos > 0 else 1

def focal_loss(gamma=2.0, alpha=0.25):
    def loss(y_true, y_pred):
        pt_1 = tf.where(tf.equal(y_true, 1), y_pred, tf.ones_like(y_pred))
        pt_0 = tf.where(tf.equal(y_true, 0), y_pred, tf.zeros_like(y_pred))
        epsilon = tf.keras.backend.epsilon()
        pt_1 = tf.clip_by_value(pt_1, epsilon, 1. - epsilon)
        pt_0 = tf.clip_by_value(pt_0, epsilon, 1. - epsilon)
        return -tf.reduce_mean(alpha * tf.pow(1. - pt_1, gamma) * tf.math.log(pt_1)) \
               -tf.reduce_mean((1 - alpha) * tf.pow(pt_0, gamma) * tf.math.log(1. - pt_0))
    return loss

# ==========================================================
# --- 4. 评估函数 ---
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
            mask = groups_test == scenario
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
        
        balanced_acc = balanced_accuracy_score(y_test, y_pred)
        f2 = fbeta_score_custom(y_test, y_pred, beta=2)
        mcc = matthews_corrcoef(y_test, y_pred)
        gmean = geometric_mean_score(y_test, y_pred)

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'reasonable_acc', 
                        'balanced_acc', 'f2', 'mcc', 'gmean'], 
                       [acc, prec, rec, f1, reasonable_acc, 
                        balanced_acc, f2, mcc, gmean]):
            metrics[k].append(v)
            
    return {
        "模型类型": "公式模型",
        "模型名称": "Formula Model",
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.nan,
        "测试合理集准确率": np.mean(metrics['reasonable_acc']),
        "平衡准确率": np.mean(metrics['balanced_acc']),
        "F2分数": np.mean(metrics['f2']),
        "MCC": np.mean(metrics['mcc']),
        "G-Mean": np.mean(metrics['gmean'])
    }

def evaluate_traditional_models_local(X_data, y_best, y_reasonable, groups):
    models = {
        "Logistic Regression": LogisticRegression(random_state=42, max_iter=1000, C=0.5, class_weight='balanced'),
        "Random Forest": RandomForestClassifier(random_state=42, n_estimators=150, max_depth=8, 
                                               min_samples_split=5, min_samples_leaf=3, class_weight='balanced'),
        "XGBoost": XGBClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, 
                                n_jobs=-1, use_label_encoder=False, eval_metric='logloss'),
        "LightGBM": LGBMClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, 
                                  n_jobs=-1, verbose=-1, class_weight='balanced')
    }
    results = []
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_data)
    group_kfold = GroupKFold(n_splits=5)
    for name, model in models.items():
        metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                                  'balanced_acc', 'f2', 'mcc', 'gmean']}
        for train_idx, test_idx in group_kfold.split(X_scaled, y_best, groups):
            X_train, X_test = X_scaled[train_idx], X_scaled[test_idx]
            y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
            y_test_reasonable = y_reasonable.iloc[test_idx]
            groups_test = groups.iloc[test_idx]
            if hasattr(model, 'scale_pos_weight'):
                model.set_params(scale_pos_weight=calculate_scale_pos_weight(y_train))
            model.fit(X_train, y_train)
            y_pred = model.predict(X_test)
            y_proba = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None
            auc = roc_auc_score(y_test, y_proba) if y_proba is not None else np.nan
            acc = accuracy_score(y_test, y_pred)
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)
            y_pred_best = pd.Series(y_pred, index=y_test.index)
            reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
            total_scenarios = len(groups_test.unique())
            reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
            balanced_acc = balanced_accuracy_score(y_test, y_pred)
            f2 = fbeta_score_custom(y_test, y_pred, beta=2)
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
            "平衡准确率": np.mean(metrics['balanced_acc']),
            "F2分数": np.mean(metrics['f2']),
            "MCC": np.mean(metrics['mcc']),
            "G-Mean": np.mean(metrics['gmean'])
        })
    return results

def create_mlp(input_dim, use_focal=False):
    model = Sequential([
        Input(shape=(input_dim,)),
        Dense(128, activation='relu', kernel_regularizer=l2(0.001)),
        BatchNormalization(), Dropout(0.4),
        Dense(64, activation='relu', kernel_regularizer=l2(0.001)),
        BatchNormalization(), Dropout(0.3),
        Dense(32, activation='relu'), Dropout(0.2),
        Dense(1, activation='sigmoid')
    ])
    if use_focal:
        model.compile(optimizer=Adam(1e-3), loss=focal_loss(), metrics=['accuracy'])
    else:
        model.compile(optimizer=Adam(1e-3), loss='binary_crossentropy', metrics=['accuracy'])
    return model

def create_cnn(input_dim, use_focal=False):
    model = Sequential([
        Input(shape=(input_dim, 1)),
        Conv1D(32, 3, activation='relu', padding='same'),
        BatchNormalization(), Dropout(0.4),
        Conv1D(16, 2, activation='relu', padding='same'),
        BatchNormalization(), Dropout(0.3),
        Flatten(),
        Dense(32, activation='relu'), Dropout(0.2),
        Dense(1, activation='sigmoid')
    ])
    if use_focal:
        model.compile(optimizer=Adam(1e-3), loss=focal_loss(), metrics=['accuracy'])
    else:
        model.compile(optimizer=Adam(1e-3), loss='binary_crossentropy', metrics=['accuracy'])
    return model

def evaluate_nn_model(model_fn, X_data, y_best, y_reasonable, groups, use_focal=False, epochs=80, batch_size=32):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                              'balanced_acc', 'f2', 'mcc', 'gmean']}
    is_cnn = 'cnn' in model_fn.__name__.lower()
    for train_idx, test_idx in group_kfold.split(X_data, y_best, groups):
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]
        scaler = StandardScaler()
        X_train = scaler.fit_transform(X_train)
        X_test = scaler.transform(X_test)
        if is_cnn:
            X_train = np.expand_dims(X_train, -1)
            X_test = np.expand_dims(X_test, -1)
        model = model_fn(X_train.shape[1], use_focal=use_focal)
        class_weight = {0: 1.0, 1: calculate_scale_pos_weight(y_train)} if y_train.sum() > 0 else {0:1, 1:1}
        callbacks = [
            EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True),
            ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=8, min_lr=1e-7)
        ]
        model.fit(X_train, y_train, validation_data=(X_test, y_test), epochs=epochs,
                  batch_size=batch_size, callbacks=callbacks, class_weight=class_weight, verbose=0)
        y_pred_proba = model.predict(X_test, verbose=0).flatten()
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
        balanced_acc = balanced_accuracy_score(y_test, y_pred)
        f2 = fbeta_score_custom(y_test, y_pred, beta=2)
        mcc = matthews_corrcoef(y_test, y_pred)
        gmean = geometric_mean_score(y_test, y_pred)
        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                        'balanced_acc', 'f2', 'mcc', 'gmean'], 
                       [acc, prec, rec, f1, auc, reasonable_acc,
                        balanced_acc, f2, mcc, gmean]):
            metrics[k].append(v)
    return {
        "模型类型": "神经网络",
        "测试准确率": np.nanmean(metrics['acc']),
        "测试精确率": np.nanmean(metrics['prec']),
        "测试召回率": np.nanmean(metrics['rec']),
        "测试F1": np.nanmean(metrics['f1']),
        "测试AUC": np.nanmean(metrics['auc']),
        "测试合理集准确率": np.nanmean(metrics['reasonable_acc']),
        "平衡准确率": np.nanmean(metrics['balanced_acc']),
        "F2分数": np.nanmean(metrics['f2']),
        "MCC": np.nanmean(metrics['mcc']),
        "G-Mean": np.nanmean(metrics['gmean'])
    }

# ========================
# 新模型评估函数
# ========================

def train_rtdl_model(model_class, X_train, y_train, X_val, y_val, model_params):
    preprocessor = QuantileTransformer(output_distribution='normal', n_quantiles=min(1000, len(X_train)))
    X_train = preprocessor.fit_transform(X_train)
    X_val = preprocessor.transform(X_val)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    X_train_t = torch.tensor(X_train, dtype=torch.float32).to(device)
    y_train_t = torch.tensor(y_train.values, dtype=torch.long).to(device)
    X_val_t = torch.tensor(X_val, dtype=torch.float32).to(device)
    y_val_t = torch.tensor(y_val.values, dtype=torch.long).to(device)
    train_loader = DataLoader(TensorDataset(X_train_t, y_train_t), batch_size=64, shuffle=True)
    model = model_class(d_in=X_train.shape[1], d_out=2, **model_params).to(device)
    optimizer = model.make_default_optimizer()
    weight = torch.tensor([1.0, calculate_scale_pos_weight(y_train)], dtype=torch.float32).to(device)
    loss_fn = nn.CrossEntropyLoss(weight=weight)
    best_loss = float('inf'); patience = 10; counter = 0
    for epoch in range(200):
        model.train()
        for Xb, yb in train_loader:
            optimizer.zero_grad()
            loss_fn(model(Xb), yb).backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            val_loss = loss_fn(model(X_val_t), y_val_t).item()
        if val_loss < best_loss:
            best_loss = val_loss; counter = 0; best_state = model.state_dict()
        else:
            counter += 1
            if counter >= patience:
                break
    model.load_state_dict(best_state)
    return model, preprocessor, device

def predict_rtdl(model, preprocessor, X_test, device):
    X_test = preprocessor.transform(X_test)
    X_test_t = torch.tensor(X_test, dtype=torch.float32).to(device)
    model.eval()
    with torch.no_grad():
        out = model(X_test_t)
        prob = torch.softmax(out, dim=1)[:, 1].cpu().numpy()
    return (prob > 0.5).astype(int), prob

def evaluate_rtdl_model(name, model_class, params, X_data, y_best, y_reasonable, groups):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                                'balanced_acc', 'f2', 'mcc', 'gmean']}
    for train_idx, test_idx in group_kfold.split(X_data, y_best, groups):
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        try:
            model, preprocessor, device = train_rtdl_model(model_class, X_train, y_train, X_test, y_test, params)
            y_pred, y_proba = predict_rtdl(model, preprocessor, X_test, device)
            acc = accuracy_score(y_test, y_pred)
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)
            auc = roc_auc_score(y_test, y_proba)
            y_pred_best = pd.Series(y_pred, index=y_test.index)
            reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
            total_scenarios = len(groups.iloc[test_idx].unique())
            reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
            balanced_acc = balanced_accuracy_score(y_test, y_pred)
            f2 = fbeta_score_custom(y_test, y_pred, beta=2)
            mcc = matthews_corrcoef(y_test, y_pred)
            gmean = geometric_mean_score(y_test, y_pred)
            for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                            'balanced_acc', 'f2', 'mcc', 'gmean'], 
                            [acc, prec, rec, f1, auc, reasonable_acc,
                            balanced_acc, f2, mcc, gmean]):
                metrics[k].append(v)
        except Exception as e:
            for k in metrics: metrics[k].append(np.nan)
    return {
        "模型类型": "新深度模型",
        "模型名称": name,
        "测试准确率": np.nanmean(metrics['acc']),
        "测试精确率": np.nanmean(metrics['prec']),
        "测试召回率": np.nanmean(metrics['rec']),
        "测试F1": np.nanmean(metrics['f1']),
        "测试AUC": np.nanmean(metrics['auc']),
        "测试合理集准确率": np.nanmean(metrics['reasonable_acc']),
        "平衡准确率": np.nanmean(metrics['balanced_acc']),
        "F2分数": np.nanmean(metrics['f2']),
        "MCC": np.nanmean(metrics['mcc']),
        "G-Mean": np.nanmean(metrics['gmean'])
    }


def evaluate_tabpfn_model(X_data, y_best, y_reasonable, groups):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                                'balanced_acc', 'f2', 'mcc', 'gmean']}
    for train_idx, test_idx in group_kfold.split(X_data, y_best, groups):
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        try:
            clf = TabPFNClassifier(device='cpu', N_ensemble_configurations=16)
            clf.fit(X_train.values, y_train.values)
            y_pred = clf.predict(X_test.values)
            y_proba = clf.predict_proba(X_test.values)[:, 1]
            acc = accuracy_score(y_test, y_pred)
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)
            auc = roc_auc_score(y_test, y_proba)
            y_pred_best = pd.Series(y_pred, index=y_test.index)
            reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
            total_scenarios = len(groups.iloc[test_idx].unique())
            reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
            balanced_acc = balanced_accuracy_score(y_test, y_pred)
            f2 = fbeta_score_custom(y_test, y_pred, beta=2)
            mcc = matthews_corrcoef(y_test, y_pred)
            gmean = geometric_mean_score(y_test, y_pred)
            for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                            'balanced_acc', 'f2', 'mcc', 'gmean'], 
                            [acc, prec, rec, f1, auc, reasonable_acc,
                            balanced_acc, f2, mcc, gmean]):
                metrics[k].append(v)
        except Exception as e:
            for k in metrics: metrics[k].append(np.nan)
    return {
        "模型类型": "新深度模型",
        "模型名称": "TabPFN",
        "测试准确率": np.nanmean(metrics['acc']),
        "测试精确率": np.nanmean(metrics['prec']),
        "测试召回率": np.nanmean(metrics['rec']),
        "测试F1": np.nanmean(metrics['f1']),
        "测试AUC": np.nanmean(metrics['auc']),
        "测试合理集准确率": np.nanmean(metrics['reasonable_acc']),
        "平衡准确率": np.nanmean(metrics['balanced_acc']),
        "F2分数": np.nanmean(metrics['f2']),
        "MCC": np.nanmean(metrics['mcc']),
        "G-Mean": np.nanmean(metrics['gmean'])
    }

# ==========================================================
# --- 5. 主循环 ---
# ==========================================================
for ratio in data_ratios:
    n_scenarios = int(len(all_scenario_ids) * ratio)
    selected_scenarios = all_scenario_ids[:n_scenarios]
    df_sub = df_full[df_full['scenario_id'].isin(selected_scenarios)].copy()
    print(f"\n{'='*60}")
    print(f"📊 数据比例: {ratio*100:.0f}% ({len(selected_scenarios)} 场景, {len(df_sub)} 样本)")
    y_best = df_sub['is_best_position']
    y_reasonable = df_sub['in_reasonable_set']
    X = df_sub[selected_features]
    X_ml = df_sub[X_ml_features]
    groups = df_sub['scenario_id']

    # 公式模型
    res = evaluate_fixed_formula_model_local(X, y_best, y_reasonable, groups, FIXED_FORMULA_WEIGHTS)
    res['数据比例'] = ratio
    all_results_list.append(res)

    # 传统模型
    for r in evaluate_traditional_models_local(X_ml, y_best, y_reasonable, groups):
        r['数据比例'] = ratio
        all_results_list.append(r)

    # MLP
    for use_focal in [True, False]:
        name = "MLP (Focal)" if use_focal else "MLP (WCE)"
        res = evaluate_nn_model(create_mlp, X_ml, y_best, y_reasonable, groups, use_focal=use_focal)
        res['模型名称'] = name
        res['数据比例'] = ratio
        all_results_list.append(res)

    # CNN
    for use_focal in [True, False]:
        name = "CNN (Focal)" if use_focal else "CNN (WCE)"
        res = evaluate_nn_model(create_cnn, X_ml, y_best, y_reasonable, groups, use_focal=use_focal, epochs=60)
        res['模型名称'] = name
        res['数据比例'] = ratio
        all_results_list.append(res)

    # 新模型
    
    for name, cls, params in [
        ("FT-Transformer", rtdl.FTTransformer, {"n_blocks": 3, "attention_n_heads": 8, "ffn_d_hidden": 128, "attention_dropout": 0.1, "ffn_dropout": 0.1}),
        ("SAINT", rtdl.SAINT, {"n_blocks": 3, "attention_n_heads": 8, "ffn_d_hidden": 128, "attention_dropout": 0.1, "ffn_dropout": 0.1}),
        ("NODE", rtdl.NODEResNet, {"d_layers": [128,128,128], "dropout": 0.1})
    ]:
        res = evaluate_rtdl_model(name, cls, params, X_ml, y_best, y_reasonable, groups)
        if res:
            res['数据比例'] = ratio
            all_results_list.append(res)

    res = evaluate_tabpfn_model(X_ml, y_best, y_reasonable, groups)
    if res:
        res['数据比例'] = ratio
        all_results_list.append(res)

# ==========================================================
# --- 6. 保存与可视化 ---
# ==========================================================
results_df = pd.DataFrame(all_results_list)
results_df['测试AUC'] = pd.to_numeric(results_df['测试AUC'], errors='coerce')
results_df.loc[results_df['模型名称'] == "Formula Model", '测试AUC'] = np.nan
results_df.to_csv('model_evaluation_results.csv', index=False)

# 绘图
plt.rcParams.update({'font.size': 12})
sns.set_style("whitegrid")

# 名称映射
name_map = {name: name for name in results_df['模型名称'].unique()}
plot_df = results_df.copy()
plot_df['Model'] = plot_df['模型名称'].map(name_map)
for col in ['测试准确率', '测试精确率', '测试召回率', '测试F1', '测试AUC', '测试合理集准确率', 
           '平衡准确率', 'F2分数', 'G-Mean']:
    plot_df[col] = plot_df[col] * 100
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)

# 图1：传统指标
fig, axes = plt.subplots(2, 3, figsize=(24, 16))
axes = axes.flatten()
metrics1 = [('测试准确率', 'Accuracy'), ('测试精确率', 'Precision'), ('测试召回率', 'Recall'),
            ('测试F1', 'F1-Score'), ('测试AUC', 'AUC-ROC'), ('测试合理集准确率', 'Reasonable Set Acc')]
for i, (col, title) in enumerate(metrics1):
    ax = axes[i]
    data = plot_df.dropna(subset=[col])
    sns.barplot(data=data, x='Model', y=col, hue='Data Size (%)', palette='Set2', edgecolor='black', linewidth=0.6, ax=ax)
    for p in ax.patches:
        h = p.get_height()
        if not np.isnan(h) and h > 0:
            ax.text(p.get_x() + p.get_width()/2, h + 0.5, f'{h:.1f}', ha='center', fontsize=9, fontweight='bold')
    ax.set_title(title, fontweight='bold')
    ax.set_ylabel(f'{title} (%)')
    ax.set_ylim(0, 100)
    ax.tick_params(axis='x', rotation=45)
    if i == 0:
        ax.legend(bbox_to_anchor=(0,1.02,1,0.2), loc='lower left', ncol=4)
    else:
        ax.legend_.remove()
plt.tight_layout()
plt.savefig('traditional_metrics_comparison.png', dpi=300, bbox_inches='tight')
plt.close()

# 图2：不平衡指标
fig, axes = plt.subplots(2, 2, figsize=(20, 12))
axes = axes.flatten()
metrics2 = [('平衡准确率', 'Balanced Acc'), ('F2分数', 'F2-Score'), ('MCC', 'MCC'), ('G-Mean', 'G-Mean')]
for i, (col, title) in enumerate(metrics2):
    ax = axes[i]
    data = plot_df.dropna(subset=[col])
    sns.barplot(data=data, x='Model', y=col, hue='Data Size (%)', palette='Set2', edgecolor='black', linewidth=0.6, ax=ax)
    for p in ax.patches:
        h = p.get_height()
        if not np.isnan(h) and h > 0:
            if col == 'MCC':
                ax.text(p.get_x() + p.get_width()/2, h + 0.02, f'{h:.3f}', ha='center', fontsize=9, fontweight='bold')
            else:
                ax.text(p.get_x() + p.get_width()/2, h + 0.5, f'{h:.1f}', ha='center', fontsize=9, fontweight='bold')
    ax.set_title(title, fontweight='bold')
    if col == 'MCC':
        ax.set_ylim(-1, 1)
        ax.set_ylabel(title)
    else:
        ax.set_ylim(0, 100)
        ax.set_ylabel(f'{title} (%)')
    ax.tick_params(axis='x', rotation=45)
    if i == 0:
        ax.legend(bbox_to_anchor=(0,1.02,1,0.2), loc='lower left', ncol=4)
    else:
        ax.legend_.remove()
plt.tight_layout()
plt.savefig('imbalanced_metrics_comparison.png', dpi=300, bbox_inches='tight')
plt.close()

print("\n✅ 所有评估完成！")
print("📁 结果已保存至: model_evaluation_results.csv")
print("📊 图表已保存至: traditional_metrics_comparison.png, imbalanced_metrics_comparison.png")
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
from catboost import CatBoostClassifier  # 新增CatBoost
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
import os

# PyTorch 相关导入 (新增)
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset

# 全部模型--使用适合不平衡数据的训练方法--只使用3x3网格数据训练--加了新的模型
'''
1. 适合不平衡数据的训练策略：
传统模型：
使用 class_weight='balanced' 自动平衡类别权重
为XGBoost动态计算 scale_pos_weight
每个fold都重新计算类别权重

神经网络：
实现了Focal Loss函数
提供了加权交叉熵和Focal Loss两种选择
使用动态类别权重
增加了网络容量和正则化

新增模型：
CatBoost: 新增梯度提升模型
FT-Transformer: PyTorch实现的Transformer模型
TabNet: PyTorch实现的注意力机制表格数据模型

2. 可视化改进：
第一个图（传统指标）
第二个图（不平衡感知指标）

'''

# 固定随机种子
np.random.seed(42)
random.seed(42)
tf.random.set_seed(42)
torch.manual_seed(42)  # 新增PyTorch随机种子
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(42)

# 设置PyTorch设备 (新增)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"Using PyTorch device: {device}")

folder = '3x3_data_train'
# 确保文件夹存在，不存在则创建
os.makedirs(folder, exist_ok=True)  # exist_ok=True：已存在时不报错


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
# --- 1. 数据准备 ---
# ==========================================================
print("加载数据...")
try:
    df_full = pd.read_csv('3x3_data.csv')
    df_full['rows'] = df_full['rows'].astype(int)
    df_full['cols'] = df_full['cols'].astype(int)
except FileNotFoundError:
    print("错误: '3x3_data.csv' 未找到。")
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
data_ratios = [1.0]
selected_features = [
    'layout_category', 'dist_to_door', 'dist_to_button',
    'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
    'is_button_pos', 'rows', 'cols', 'option_pos', 'is_wall',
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
# --- 3. 适合不平衡数据的模型配置 ---
# ==========================================================

def calculate_class_weight(y):
    """计算类别权重"""
    from sklearn.utils.class_weight import compute_class_weight
    classes = np.unique(y)
    weights = compute_class_weight('balanced', classes=classes, y=y)
    return dict(zip(classes, weights))

def calculate_scale_pos_weight(y):
    """计算正样本权重比例"""
    n_pos = np.sum(y == 1)
    n_neg = np.sum(y == 0)
    return n_neg / n_pos if n_pos > 0 else 1

# Focal Loss实现
def focal_loss(gamma=2.0, alpha=0.25):
    def focal_loss_fixed(y_true, y_pred):
        pt_1 = tf.where(tf.equal(y_true, 1), y_pred, tf.ones_like(y_pred))
        pt_0 = tf.where(tf.equal(y_true, 0), y_pred, tf.zeros_like(y_pred))
        epsilon = tf.keras.backend.epsilon()
        pt_1 = tf.clip_by_value(pt_1, epsilon, 1. - epsilon)
        pt_0 = tf.clip_by_value(pt_0, epsilon, 1. - epsilon)
        return -tf.reduce_mean(alpha * tf.pow(1. - pt_1, gamma) * tf.math.log(pt_1)) \
               -tf.reduce_mean((1 - alpha) * tf.pow(pt_0, gamma) * tf.math.log(1. - pt_0))
    return focal_loss_fixed

# 神经网络创建函数 - 使用适合不平衡数据的配置
def create_mlp_binary_imbalanced(input_dim, use_focal_loss=False):
    model = Sequential([
        Input(shape=(input_dim,)),
        Dense(128, activation='relu', kernel_regularizer=l2(0.001)), 
        BatchNormalization(), 
        Dropout(0.4),
        Dense(64, activation='relu', kernel_regularizer=l2(0.001)), 
        BatchNormalization(), 
        Dropout(0.3),
        Dense(32, activation='relu'), 
        Dropout(0.2),
        Dense(1, activation='sigmoid')
    ])
    
    if use_focal_loss:
        # 使用Focal Loss
        model.compile(optimizer=Adam(learning_rate=0.001), 
                      loss=focal_loss(gamma=2.0, alpha=0.25), 
                      metrics=['accuracy'])
    else:
        # 使用加权的二元交叉熵
        model.compile(optimizer=Adam(learning_rate=0.001), 
                      loss='binary_crossentropy', 
                      metrics=['accuracy'])
    
    return model

def create_cnn_binary_imbalanced(input_dim, use_focal_loss=False):
    model = Sequential([
        Input(shape=(input_dim, 1)),
        Conv1D(filters=32, kernel_size=3, activation='relu', padding='same'), 
        BatchNormalization(), 
        Dropout(0.4),
        Conv1D(filters=16, kernel_size=2, activation='relu', padding='same'), 
        BatchNormalization(), 
        Dropout(0.3),
        Flatten(),
        Dense(32, activation='relu'), 
        Dropout(0.2),
        Dense(1, activation='sigmoid')
    ])
    
    if use_focal_loss:
        model.compile(optimizer=Adam(learning_rate=0.001), 
                      loss=focal_loss(gamma=2.0, alpha=0.25), 
                      metrics=['accuracy'])
    else:
        model.compile(optimizer=Adam(learning_rate=0.001), 
                      loss='binary_crossentropy', 
                      metrics=['accuracy'])
    
    return model

# ==========================================================
# --- 4. PyTorch SOTA 模型实现 (新增) ---
# ==========================================================
# --- 4.1 FT-Transformer ---
class FTTransformer(nn.Module):
    def __init__(self, input_dim, d_model=192, n_head=8, n_layers=3, dropout=0.1, d_ffn=None):
        super().__init__()
        d_ffn = d_ffn if d_ffn is not None else d_model * 4
        
        # Feature Tokenizer for numerical features
        self.feature_tokenizer = nn.Linear(1, d_model)
        
        # CLS token
        self.cls_token = nn.Parameter(torch.randn(1, 1, d_model))

        # Transformer Encoder
        encoder_layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=n_head, dim_feedforward=d_ffn, dropout=dropout, batch_first=True)
        self.transformer_encoder = nn.TransformerEncoder(encoder_layer, num_layers=n_layers)
        
        # Classification Head
        self.head = nn.Sequential(
            nn.LayerNorm(d_model),
            nn.ReLU(),
            nn.Linear(d_model, 1)
        )

    def forward(self, x_num):
        # x_num shape: (batch_size, n_features)
        # Reshape for tokenizer: (batch_size, n_features, 1)
        x_num = x_num.unsqueeze(-1)
        
        # Tokenize features
        x = self.feature_tokenizer(x_num) # (batch_size, n_features, d_model)
        
        # Prepend CLS token
        cls_tokens = self.cls_token.expand(x.shape[0], -1, -1)
        x = torch.cat([cls_tokens, x], dim=1)
        
        # Pass through transformer
        x = self.transformer_encoder(x)
        
        # Get CLS token representation and classify
        cls_output = x[:, 0, :]
        return self.head(cls_output).squeeze(-1)

# --- 4.2 TabNet 修正版 ---
class GhostBatchNorm(nn.Module):
    def __init__(self, num_features, virtual_batch_size=128, momentum=0.01):
        super().__init__()
        self.num_features = num_features
        self.virtual_batch_size = virtual_batch_size
        self.bn = nn.BatchNorm1d(num_features, momentum=momentum)

    def forward(self, x):
        batch_size = x.shape[0]
        splits = x.chunk(int(np.ceil(batch_size / self.virtual_batch_size)), 0)
        res = [self.bn(s) for s in splits]
        return torch.cat(res, 0)

class GLU(nn.Module):
    def __init__(self, input_dim, output_dim, fc=None, virtual_batch_size=128):
        super().__init__()
        if fc is None:
            self.fc = nn.Linear(input_dim, 2 * output_dim)  # 关键：输入维度必须匹配上一层输出
        else:
            self.fc = fc
        self.bn = GhostBatchNorm(2 * output_dim, virtual_batch_size)
        self.gate = nn.Sigmoid()

    def forward(self, x):
        x = self.fc(x)
        x = self.bn(x)
        return x[:, :x.shape[1]//2] * self.gate(x[:, x.shape[1]//2:])

class FeatureTransformer(nn.Module):
    def __init__(self, input_dim, output_dim, shared_layers, n_glu_layers, virtual_batch_size=128):
        super().__init__()
        layers = []
        for i in range(n_glu_layers):
            if i == 0:
                # 第一层输入维度为input_dim（特征数）
                layers.append(GLU(input_dim, output_dim, virtual_batch_size=virtual_batch_size))
            else:
                # 后续层输入维度为output_dim（上一层输出）
                layers.append(GLU(output_dim, output_dim, virtual_batch_size=virtual_batch_size))
        self.layers = nn.ModuleList(layers)
        self.shared_layers = shared_layers  # 共享层由外部传入

    def forward(self, x):
        x = self.layers[0](x)  # 初始输入：(batch_size, input_dim)
        for layer in self.layers[1:]:
            x = (x + layer(x)) * np.sqrt(0.5)  # 残差连接
        # 共享层输入维度必须与FeatureTransformer输出维度一致
        for shared_layer in self.shared_layers:
            x = (x + shared_layer(x)) * np.sqrt(0.5)  # 残差连接
        return x

class AttentiveTransformer(nn.Module):
    def __init__(self, input_dim, output_dim, virtual_batch_size=128):
        super().__init__()
        self.fc = nn.Linear(input_dim, output_dim)  # 输入维度为n_a
        self.bn = GhostBatchNorm(output_dim, virtual_batch_size)
        self.sparsemax = nn.Softmax(dim=1)

    def forward(self, x, priors):
        x = self.fc(x)
        x = self.bn(x)
        x = x * priors
        return self.sparsemax(x)

class TabNet(nn.Module):
    def __init__(self, input_dim, output_dim=1, n_d=8, n_a=8, n_steps=3, gamma=1.3, n_shared=2, n_glu_layers=2, virtual_batch_size=128):
        super().__init__()
        self.n_d = n_d  # 决策特征维度
        self.n_a = n_a  # 注意力特征维度
        self.n_steps = n_steps  # 决策步骤数
        self.gamma = gamma  # 稀疏性控制参数
        self.bn = nn.BatchNorm1d(input_dim)  # 输入特征标准化
        
        # 共享层：输入输出维度均为n_d + n_a（与FeatureTransformer保持一致）
        shared_layers = nn.ModuleList()
        for _ in range(n_shared):
            shared_layers.append(GLU(n_d + n_a, n_d + n_a, virtual_batch_size=virtual_batch_size))
            
        self.feature_transformers = nn.ModuleList()
        self.attentive_transformers = nn.ModuleList()
        
        for _ in range(n_steps):
            # 特征转换器：输入为原始特征维度，输出为n_d + n_a
            self.feature_transformers.append(FeatureTransformer(
                input_dim=input_dim,
                output_dim=n_d + n_a,  # 输出维度为决策+注意力特征
                shared_layers=shared_layers,
                n_glu_layers=n_glu_layers,
                virtual_batch_size=virtual_batch_size
            ))
            # 注意力转换器：输入为n_a（注意力特征），输出为特征数
            self.attentive_transformers.append(AttentiveTransformer(
                input_dim=n_a,
                output_dim=input_dim,
                virtual_batch_size=virtual_batch_size
            ))
        
        self.final_mapping = nn.Linear(n_d, output_dim)  # 最终分类头

    def forward(self, x):
        x = self.bn(x)  # 输入标准化
        batch_size = x.shape[0]
        priors = torch.ones_like(x).to(x.device)  # 初始先验分布
        a = torch.zeros(batch_size, self.n_a).to(x.device)  # 初始注意力特征
        output_agg = torch.zeros(batch_size, self.n_d).to(x.device)  # 决策特征聚合

        for step in range(self.n_steps):
            # 计算特征选择掩码
            m = self.attentive_transformers[step](a, priors)
            priors = priors * (self.gamma - m)  # 更新先验分布（增强稀疏性）
            x_masked = x * m  # 特征选择
            
            # 特征转换：同时生成决策特征和注意力特征
            features = self.feature_transformers[step](x_masked)
            d = features[:, :self.n_d]  # 决策特征
            a = features[:, self.n_d:]  # 注意力特征
            
            output_agg += nn.functional.relu(d)  # 聚合决策特征
        
        return self.final_mapping(output_agg).squeeze(-1)

# 传统模型字典 - 使用适合不平衡数据的配置 (新增CatBoost)
traditional_models = {
    "逻辑回归 (是否最佳)": LogisticRegression(
        random_state=42, max_iter=1000, C=0.5, class_weight='balanced'
    ),
    "随机森林分类 (是否最佳)": RandomForestClassifier(
        random_state=42, n_estimators=150, max_depth=8, 
        min_samples_split=5, min_samples_leaf=3, class_weight='balanced'
    ),
    "XGBoost分类 (是否最佳)": XGBClassifier(
        random_state=42, n_estimators=150, max_depth=6, 
        learning_rate=0.1, n_jobs=-1, use_label_encoder=False, 
        eval_metric='logloss', scale_pos_weight=1  # 将在训练时动态设置
    ),
    "LightGBM分类 (是否最佳)": LGBMClassifier(
        random_state=42, n_estimators=150, max_depth=6, 
        learning_rate=0.1, n_jobs=-1, verbose=-1, class_weight='balanced'
    ),
    "CatBoost分类 (是否最佳)": CatBoostClassifier(  # 新增CatBoost
        random_state=42, n_estimators=150, max_depth=6,
        learning_rate=0.1, verbose=0, thread_count=-1,
        auto_class_weights='Balanced'  # 自动处理类别不平衡
    ),
}

# ==========================================================
# --- 5. 评估函数（使用适合不平衡数据的训练策略）---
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
        
        # 动态设置类别权重
        pos_ratio = (y_best == 1).mean()
        if pos_ratio > 0:
            if hasattr(model, 'scale_pos_weight'):
                scale_pos_weight = calculate_scale_pos_weight(y_best)
                model.set_params(scale_pos_weight=scale_pos_weight)
            elif hasattr(model, 'class_weight') and not hasattr(model, 'set_params'):
                # 如果模型已经有class_weight参数但不是通过set_params设置
                class_weight = calculate_class_weight(y_best)
                model.class_weight = class_weight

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

            # 为当前fold计算类别权重
            fold_pos_ratio = (y_train == 1).mean()
            if fold_pos_ratio > 0 and hasattr(model, 'scale_pos_weight'):
                fold_scale_pos_weight = calculate_scale_pos_weight(y_train)
                if hasattr(model, 'set_params'):
                    model.set_params(scale_pos_weight=fold_scale_pos_weight)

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

def evaluate_nn_model_local(model_creator, X_data, y_best, y_reasonable, groups, epochs=100, batch_size=32, use_focal_loss=False):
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

        model = model_creator(X_train.shape[1], use_focal_loss=use_focal_loss)
        
        # 处理类别不平衡 - 使用class_weight
        pos_ratio = (y_train == 1).mean()
        if pos_ratio > 0:
            class_weight = {0: 1, 1: (1 - pos_ratio) / pos_ratio}
        else:
            class_weight = {0: 1, 1: 1}
            
        early_stop = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True, verbose=0)
        reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=8, min_lr=1e-7, verbose=0)
        
        model.fit(X_train_scaled, y_train, 
                 validation_data=(X_test_scaled, y_test),
                 epochs=epochs, batch_size=batch_size, 
                 callbacks=[early_stop, reduce_lr], 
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

# 新增：PyTorch 模型评估函数
def evaluate_torch_model_local(model_class, model_params, X_data, y_best, y_reasonable, groups, epochs=50, batch_size=64, lr=1e-4):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc',
                              'balanced_acc', 'f2', 'mcc', 'gmean']}

    for train_idx, test_idx in group_kfold.split(X_data, y_best, groups):
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]

        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)

        X_train_tensor = torch.FloatTensor(X_train_scaled).to(device)
        y_train_tensor = torch.FloatTensor(y_train.values).to(device)
        X_test_tensor = torch.FloatTensor(X_test_scaled).to(device)
        
        model = model_class(input_dim=X_train.shape[1], **model_params).to(device)
        optimizer = optim.AdamW(model.parameters(), lr=lr)
        
        pos_weight = torch.tensor([calculate_scale_pos_weight(y_train)], dtype=torch.float).to(device)
        criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        
        # Early stopping setup
        best_loss = float('inf')
        patience_counter = 0
        patience = 10
        
        model.train()
        for epoch in range(epochs):
            optimizer.zero_grad()
            outputs = model(X_train_tensor)
            loss = criterion(outputs, y_train_tensor)
            loss.backward()
            optimizer.step()
            
            # Early stopping check
            if loss.item() < best_loss:
                best_loss = loss.item()
                patience_counter = 0
            else:
                patience_counter += 1
            if patience_counter >= patience:
                break
        
        model.eval()
        with torch.no_grad():
            y_pred_proba = torch.sigmoid(model(X_test_tensor)).cpu().numpy()
        y_pred = (y_pred_proba > 0.5).astype(int)
        
        # 计算合理集准确率
        y_pred_best = pd.Series(y_pred, index=y_test.index)
        reasonable_correct = (y_test_reasonable.loc[y_pred_best == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        y_test_np = y_test.values
        metrics['acc'].append(accuracy_score(y_test_np, y_pred))
        metrics['prec'].append(precision_score(y_test_np, y_pred, zero_division=0))
        metrics['rec'].append(recall_score(y_test_np, y_pred, zero_division=0))
        metrics['f1'].append(f1_score(y_test_np, y_pred, zero_division=0))
        metrics['auc'].append(roc_auc_score(y_test_np, y_pred_proba))
        metrics['reasonable_acc'].append(reasonable_acc)
        metrics['balanced_acc'].append(balanced_accuracy_score(y_test_np, y_pred))
        metrics['f2'].append(fbeta_score_custom(y_test_np, y_pred, beta=2, zero_division=0))
        metrics['mcc'].append(matthews_corrcoef(y_test_np, y_pred))
        metrics['gmean'].append(geometric_mean_score(y_test_np, y_pred))
        
    return {
        "模型类型": "PyTorch模型",
        "模型名称": model_class.__name__,
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.mean(metrics['auc']),
        "测试合理集准确率": np.mean(metrics['reasonable_acc']),
        "平衡准确率": np.mean(metrics['balanced_acc']),
        "F2分数": np.mean(metrics['f2']),
        "MCC": np.mean(metrics['mcc']),
        "G-Mean": np.mean(metrics['gmean'])
    }

# ==========================================================
# --- 6. 主循环：不同数据量 ---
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

    # 神经网络 - 使用适合不平衡数据的配置
    try:
        # MLP - 使用Focal Loss
        mlp_res = evaluate_nn_model_local(create_mlp_binary_imbalanced, X_ml, y_best, y_reasonable, groups, epochs=80, batch_size=32, use_focal_loss=True)
        mlp_res['模型名称'] = 'MLP二分类 (Focal Loss)'
        mlp_res['数据比例'] = ratio
        all_results_list.append(mlp_res)

        # MLP - 使用加权交叉熵
        mlp_res2 = evaluate_nn_model_local(create_mlp_binary_imbalanced, X_ml, y_best, y_reasonable, groups, epochs=80, batch_size=32, use_focal_loss=False)
        mlp_res2['模型名称'] = 'MLP二分类 (加权交叉熵)'
        mlp_res2['数据比例'] = ratio
        all_results_list.append(mlp_res2)

        # CNN - 使用Focal Loss
        cnn_res = evaluate_nn_model_local(create_cnn_binary_imbalanced, X_ml, y_best, y_reasonable, groups, epochs=60, batch_size=32, use_focal_loss=True)
        cnn_res['模型名称'] = 'CNN二分类 (Focal Loss)'
        cnn_res['数据比例'] = ratio
        all_results_list.append(cnn_res)

        # CNN - 使用加权交叉熵
        cnn_res2 = evaluate_nn_model_local(create_cnn_binary_imbalanced, X_ml, y_best, y_reasonable, groups, epochs=60, batch_size=32, use_focal_loss=False)
        cnn_res2['模型名称'] = 'CNN二分类 (加权交叉熵)'
        cnn_res2['数据比例'] = ratio
        all_results_list.append(cnn_res2)
    except Exception as e:
        print(f"NN 评估失败: {e}")

    # 新增：PyTorch SOTA 模型
    try:
        # FT-Transformer
        ft_params = {'d_model': 64, 'n_head': 4, 'n_layers': 2, 'dropout': 0.2}
        ft_res = evaluate_torch_model_local(FTTransformer, ft_params, X_ml, y_best, y_reasonable, groups, epochs=75, lr=1e-4)
        ft_res['模型名称'] = 'FT-Transformer'
        ft_res['数据比例'] = ratio
        all_results_list.append(ft_res)
        
        # TabNet
        tabnet_params = {'n_d': 8, 'n_a': 8, 'n_steps': 3, 'gamma': 1.3}
        tabnet_res = evaluate_torch_model_local(TabNet, tabnet_params, X_ml, y_best, y_reasonable, groups, epochs=75, lr=2e-3)
        tabnet_res['模型名称'] = 'TabNet'
        tabnet_res['数据比例'] = ratio
        all_results_list.append(tabnet_res)
        
    except Exception as e:
        print(f"PyTorch NN 评估失败: {e}")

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
# --- 7. 可视化：两个图表 ---
# ==========================================================

# Set style
plt.rcParams.update({'font.size': 12})
sns.set_style("whitegrid")

# --- Model name mapping to English ---
model_name_mapping = {
    "公式模型 (固定权重)": "Formula Model",
    "逻辑回归 (是否最佳)": "Logistic Regression",
    "随机森林分类 (是否最佳)": "Random Forest",
    "XGBoost分类 (是否最佳)": "XGBoost",
    "LightGBM分类 (是否最佳)": "LightGBM",
    "CatBoost分类 (是否最佳)": "CatBoost",  # 新增
    "MLP二分类 (Focal Loss)": "MLP (Focal)",
    "MLP二分类 (加权交叉熵)": "MLP (WCE)",
    "CNN二分类 (Focal Loss)": "CNN (Focal)",
    "CNN二分类 (加权交叉熵)": "CNN (WCE)",
    "FT-Transformer": "FT-Transformer",  # 新增
    "TabNet": "TabNet"  # 新增
}

# Prepare plot dataframe
plot_df = results_df.copy()
plot_df['Model'] = plot_df['模型名称'].map(model_name_mapping).fillna(plot_df['模型名称'])

# Convert to percentage
for col in ['测试准确率', '测试精确率', '测试召回率', '测试F1', '测试AUC', '测试合理集准确率', 
           '平衡准确率', 'F2分数', 'G-Mean']:
    plot_df[col] = plot_df[col] * 100

# Data size for hue
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())

# ==========================================================
# 第一个图：传统指标 (2x3网格)
# ==========================================================
fig1, axes1 = plt.subplots(2, 3, figsize=(24, 16))
axes1 = axes1.flatten()

traditional_metrics = [
    ('测试准确率', 'Accuracy'),
    ('测试精确率', 'Precision'), 
    ('测试召回率', 'Recall'),
    ('测试F1', 'F1-Score'),
    ('测试AUC', 'AUC-ROC'),
    ('测试合理集准确率', 'Reasonable Set Accuracy')
]

for i, (metric_ch, metric_eng) in enumerate(traditional_metrics):
    ax = axes1[i]
    
    # Drop NaN (e.g., AUC for Formula Model)
    data = plot_df.dropna(subset=[metric_ch]).copy()
    
    sns.barplot(
        data=data,
        x='Model',
        y=metric_ch,
        hue='Data Size (%)',
        palette='Set2',
        edgecolor='black',
        linewidth=0.6,
        hue_order=hue_order,
        ax=ax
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
                fontsize=9, fontweight='bold'
            )
    
    ax.set_title(f'{metric_eng} vs Data Size', fontsize=14, fontweight='bold')
    ax.set_ylabel(f'{metric_eng} (%)', fontsize=12)
    ax.set_xlabel('Model', fontsize=12)
    ax.set_ylim(0, 100)
    ax.tick_params(axis='x', rotation=45)
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    
    if i == 0:
        ax.legend(title='Data Size (%)', title_fontsize=10, fontsize=9,
                 bbox_to_anchor=(0, 1.02, 1, 0.2), loc='lower left', ncol=4)
    else:
        ax.legend_.remove()

plt.tight_layout()
# 用os.path.join拼接路径（兼容Windows的\和Linux的/）
save_path = os.path.join(folder, 'traditional_metrics_comparison.png')
plt.savefig(save_path, dpi=300, bbox_inches='tight')
plt.show()

# ==========================================================
# 第二个图：不平衡感知指标 (2x2网格)
# ==========================================================
fig2, axes2 = plt.subplots(2, 2, figsize=(20, 12))
axes2 = axes2.flatten()

imbalanced_metrics = [
    ('平衡准确率', 'Balanced Accuracy'),
    ('F2分数', 'F2-Score'),
    ('MCC', 'MCC'),
    ('G-Mean', 'G-Mean')
]

for i, (metric_ch, metric_eng) in enumerate(imbalanced_metrics):
    ax = axes2[i]
    
    data = plot_df.dropna(subset=[metric_ch]).copy()
    
    sns.barplot(
        data=data,
        x='Model',
        y=metric_ch,
        hue='Data Size (%)',
        palette='Set2',
        edgecolor='black',
        linewidth=0.6,
        hue_order=hue_order,
        ax=ax
    )
    
    # Annotate bars with values
    for patch in ax.patches:
        height = patch.get_height()
        if not np.isnan(height) and height > 0:
            if metric_ch == 'MCC':  # MCC的范围是-1到1
                ax.text(
                    patch.get_x() + patch.get_width() / 2,
                    height + 0.02,
                    f'{height:.3f}',
                    ha='center', va='bottom',
                    fontsize=9, fontweight='bold'
                )
            else:
                ax.text(
                    patch.get_x() + patch.get_width() / 2,
                    height + 0.5,
                    f'{height:.1f}',
                    ha='center', va='bottom',
                    fontsize=9, fontweight='bold'
                )
    
    ax.set_title(f'{metric_eng} vs Data Size', fontsize=14, fontweight='bold')
    if metric_ch == 'MCC':
        ax.set_ylabel(metric_eng, fontsize=12)
        ax.set_ylim(-1, 1)
    else:
        ax.set_ylabel(f'{metric_eng} (%)', fontsize=12)
        ax.set_ylim(0, 100)
        
    ax.set_xlabel('Model', fontsize=12)
    ax.tick_params(axis='x', rotation=45)
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    
    if i == 0:
        ax.legend(title='Data Size (%)', title_fontsize=10, fontsize=9,
                 bbox_to_anchor=(0, 1.02, 1, 0.2), loc='lower left', ncol=4)
    else:
        ax.legend_.remove()

plt.tight_layout()
save_path = os.path.join(folder, 'imbalanced_metrics_comparison.png')
plt.savefig(save_path, dpi=300, bbox_inches='tight')
plt.show()


# Save results
save_path = os.path.join(folder, 'model_evaluation_results_imbalanced_training.csv')
results_df.to_csv(save_path, index=False)
print("\n📊 Results saved to 'model_evaluation_results_imbalanced_training.csv'")
print("📈 Traditional metrics plot saved to 'traditional_metrics_comparison.png'")
print("📈 Imbalanced metrics plot saved to 'imbalanced_metrics_comparison.png'")

# 打印训练策略说明
print("\n🎯 不平衡数据训练策略说明:")
print("  - 传统模型: 使用class_weight='balanced'或动态计算scale_pos_weight")
print("  - 神经网络: 使用Focal Loss和加权交叉熵两种策略")
print("  - PyTorch模型: 使用BCEWithLogitsLoss和正样本权重")
print("  - 所有模型: 使用动态类别权重，根据每个fold的数据分布调整")
print("  - 评估指标: 重点关注不平衡感知指标（MCC、平衡准确率等）")
print("  - 新增模型: CatBoost, FT-Transformer, TabNet")



# ==========================================================
# --- 核心变量：统一管理网格尺寸（后续修改这里即可） ---
# ==========================================================
# grid_size = "3x2"  # 后续要换2x3、3x2，直接改这里！比如 grid_size = "2x3"

# ==========================================================
# --- 8. 在指定网格数据上测试所有模型 ---
# ==========================================================
for grid_size in ["2x2", "2x3", "3x2"]:
    print("\n" + "="*80)
    print(f"🚀 开始测试{grid_size}数据...")  # 变量替换
    print("="*80)

    # 读取指定网格测试数据（变量拼接文件名）
    try:
        df_grid = pd.read_csv(f'{grid_size}_data.csv')  # 变量替换：2x2_data.csv → {grid_size}_data.csv
        df_grid['rows'] = df_grid['rows'].astype(int)
        df_grid['cols'] = df_grid['cols'].astype(int)
        print(f"✅ 成功加载{grid_size}测试数据: {len(df_grid)} 行")  # 变量替换
    except FileNotFoundError:
        print(f"❌ 错误: '{grid_size}_data.csv' 未找到。")  # 变量替换
        exit()

    # 对数据应用相同的预处理
    df_grid = create_ranking_targets(df_grid)  # 变量替换：df_2x2 → df_grid

    # 分析数据的类别不平衡
    print(f"\n📊 {grid_size}测试数据类别不平衡分析:")  # 变量替换
    analyze_class_imbalance(df_grid)  # 变量替换

    # 准备测试数据（统一变量名，去掉2x2后缀）
    y_best_grid = df_grid['is_best_position']
    y_reasonable_grid = df_grid['in_reasonable_set']
    X_grid = df_grid[selected_features]
    X_ml_grid = df_grid[X_ml_features]
    groups_grid = df_grid['scenario_id']

    # 存储测试结果
    test_results_list = []

    # ==========================================================
    # --- 9. 在指定网格数据上评估所有模型 ---
    # ==========================================================

    # 公式模型评估函数（无需修改，参数由外部传入）
    def evaluate_on_testset_fixed_formula(X_data, y_best, y_reasonable, groups, fixed_weights):
        test_scores = X_data.apply(lambda row: calculate_total_score(row, fixed_weights), axis=1)
        y_pred = pd.Series(0, index=y_best.index)
        
        for scenario in groups.unique():
            mask = (groups == scenario)
            if mask.any():
                best_idx = test_scores[mask].idxmax()
                y_pred.loc[best_idx] = 1

        acc = accuracy_score(y_best, y_pred)
        prec = precision_score(y_best, y_pred, zero_division=0)
        rec = recall_score(y_best, y_pred, zero_division=0)
        f1 = f1_score(y_best, y_pred, zero_division=0)
        
        reasonable_correct = (y_reasonable.loc[y_pred == 1] == 1).sum()
        total_scenarios = len(groups.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        balanced_acc = balanced_accuracy_score(y_best, y_pred)
        f2 = fbeta_score_custom(y_best, y_pred, beta=2, zero_division=0)
        mcc = matthews_corrcoef(y_best, y_pred)
        gmean = geometric_mean_score(y_best, y_pred)
        
        return {
            "模型类型": "公式模型",
            "模型名称": "公式模型 (固定权重)",
            "测试准确率": acc,
            "测试精确率": prec,
            "测试召回率": rec,
            "测试F1": f1,
            "测试AUC": np.nan,
            "测试合理集准确率": reasonable_acc,
            "平衡准确率": balanced_acc,
            "F2分数": f2,
            "MCC": mcc,
            "G-Mean": gmean,
            "数据集": f"{grid_size}测试集"  # 变量替换
        }

    # 传统模型评估函数（无需修改，参数由外部传入）
    def evaluate_on_testset_traditional_models(X_train, y_train, X_test, y_test, y_reasonable_test, groups_test, models_dict):
        results = []
        
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        for name, model in models_dict.items():
            if '是否最佳' not in name: continue
            
            # 计算类别权重
            pos_ratio = (y_train == 1).mean()
            if pos_ratio > 0:
                if hasattr(model, 'scale_pos_weight'):
                    scale_pos_weight = calculate_scale_pos_weight(y_train)
                    model.set_params(scale_pos_weight=scale_pos_weight)
                elif hasattr(model, 'class_weight'):
                    class_weight = calculate_class_weight(y_train)
                    model.set_params(class_weight='balanced')

            # 训练模型
            model.fit(X_train_scaled, y_train)
            
            # 预测
            y_pred = model.predict(X_test_scaled)
            if hasattr(model, 'predict_proba'):
                y_proba = model.predict_proba(X_test_scaled)[:, 1]
                auc = roc_auc_score(y_test, y_proba)
            else:
                auc = np.nan

            acc = accuracy_score(y_test, y_pred)
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)

            y_pred_best = pd.Series(y_pred, index=y_test.index)
            reasonable_correct = (y_reasonable_test.loc[y_pred_best == 1] == 1).sum()
            total_scenarios = len(groups_test.unique())
            reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
            
            balanced_acc = balanced_accuracy_score(y_test, y_pred)
            f2 = fbeta_score_custom(y_test, y_pred, beta=2, zero_division=0)
            mcc = matthews_corrcoef(y_test, y_pred)
            gmean = geometric_mean_score(y_test, y_pred)

            results.append({
                "模型类型": "传统模型",
                "模型名称": name,
                "测试准确率": acc,
                "测试精确率": prec,
                "测试召回率": rec,
                "测试F1": f1,
                "测试AUC": auc,
                "测试合理集准确率": reasonable_acc,
                "平衡准确率": balanced_acc,
                "F2分数": f2,
                "MCC": mcc,
                "G-Mean": gmean,
                "数据集": f"{grid_size}测试集"  # 变量替换
            })
        
        return results

    # 神经网络模型评估函数（无需修改，参数由外部传入）
    def evaluate_on_testset_nn_model(model_creator, X_train, y_train, X_test, y_test, y_reasonable_test, groups_test, 
                                    epochs=100, batch_size=32, use_focal_loss=False):
        # 准备数据
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        is_cnn = 'cnn' in model_creator.__name__.lower()
        if is_cnn:
            X_train_scaled = np.expand_dims(X_train_scaled, axis=2)
            X_test_scaled = np.expand_dims(X_test_scaled, axis=2)

        # 创建和训练模型
        model = model_creator(X_train.shape[1], use_focal_loss=use_focal_loss)
        
        # 处理类别不平衡
        pos_ratio = (y_train == 1).mean()
        if pos_ratio > 0:
            class_weight = {0: 1, 1: (1 - pos_ratio) / pos_ratio}
        else:
            class_weight = {0: 1, 1: 1}
            
        early_stop = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True, verbose=0)
        reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=8, min_lr=1e-7, verbose=0)
        
        model.fit(X_train_scaled, y_train, 
                validation_data=(X_test_scaled, y_test),
                epochs=epochs, batch_size=batch_size, 
                callbacks=[early_stop, reduce_lr], 
                class_weight=class_weight, verbose=0)

        # 预测
        y_pred_proba = model.predict(X_test_scaled, verbose=0).flatten()
        y_pred = (y_pred_proba > 0.5).astype(int)

        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        auc = roc_auc_score(y_test, y_pred_proba)

        y_pred_best = pd.Series(y_pred, index=y_test.index)
        reasonable_correct = (y_reasonable_test.loc[y_pred_best == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        balanced_acc = balanced_accuracy_score(y_test, y_pred)
        f2 = fbeta_score_custom(y_test, y_pred, beta=2, zero_division=0)
        mcc = matthews_corrcoef(y_test, y_pred)
        gmean = geometric_mean_score(y_test, y_pred)
        
        model_name = 'MLP二分类 (Focal Loss)' if 'mlp' in model_creator.__name__.lower() and use_focal_loss else \
                    'MLP二分类 (加权交叉熵)' if 'mlp' in model_creator.__name__.lower() else \
                    'CNN二分类 (Focal Loss)' if use_focal_loss else 'CNN二分类 (加权交叉熵)'

        return {
            "模型类型": "神经网络",
            "模型名称": model_name,
            "测试准确率": acc,
            "测试精确率": prec,
            "测试召回率": rec,
            "测试F1": f1,
            "测试AUC": auc,
            "测试合理集准确率": reasonable_acc,
            "平衡准确率": balanced_acc,
            "F2分数": f2,
            "MCC": mcc,
            "G-Mean": gmean,
            "数据集": f"{grid_size}测试集"  # 变量替换
        }

    # 新增：PyTorch模型评估函数
    def evaluate_on_testset_torch_model(model_class, model_params, X_train, y_train, X_test, y_test, y_reasonable_test, groups_test,
                                      epochs=50, batch_size=64, lr=1e-4):
        # 准备数据
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)

        X_train_tensor = torch.FloatTensor(X_train_scaled).to(device)
        y_train_tensor = torch.FloatTensor(y_train.values).to(device)
        X_test_tensor = torch.FloatTensor(X_test_scaled).to(device)
        
        model = model_class(input_dim=X_train.shape[1], **model_params).to(device)
        optimizer = optim.AdamW(model.parameters(), lr=lr)
        
        pos_weight = torch.tensor([calculate_scale_pos_weight(y_train)], dtype=torch.float).to(device)
        criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        
        # Early stopping setup
        best_loss = float('inf')
        patience_counter = 0
        patience = 10
        
        model.train()
        for epoch in range(epochs):
            optimizer.zero_grad()
            outputs = model(X_train_tensor)
            loss = criterion(outputs, y_train_tensor)
            loss.backward()
            optimizer.step()
            
            # Early stopping check
            if loss.item() < best_loss:
                best_loss = loss.item()
                patience_counter = 0
            else:
                patience_counter += 1
            if patience_counter >= patience:
                break
        
        model.eval()
        with torch.no_grad():
            y_pred_proba = torch.sigmoid(model(X_test_tensor)).cpu().numpy()
        y_pred = (y_pred_proba > 0.5).astype(int)
        
        # 计算合理集准确率
        y_pred_best = pd.Series(y_pred, index=y_test.index)
        reasonable_correct = (y_reasonable_test.loc[y_pred_best == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        y_test_np = y_test.values
        return {
            "模型类型": "PyTorch模型",
            "模型名称": model_class.__name__,
            "测试准确率": accuracy_score(y_test_np, y_pred),
            "测试精确率": precision_score(y_test_np, y_pred, zero_division=0),
            "测试召回率": recall_score(y_test_np, y_pred, zero_division=0),
            "测试F1": f1_score(y_test_np, y_pred, zero_division=0),
            "测试AUC": roc_auc_score(y_test_np, y_pred_proba),
            "测试合理集准确率": reasonable_acc,
            "平衡准确率": balanced_accuracy_score(y_test_np, y_pred),
            "F2分数": fbeta_score_custom(y_test_np, y_pred, beta=2, zero_division=0),
            "MCC": matthews_corrcoef(y_test_np, y_pred),
            "G-Mean": geometric_mean_score(y_test_np, y_pred),
            "数据集": f"{grid_size}测试集"
        }

    # 使用完整的3x3数据作为训练集（保持不变）
    print(f"\n🔧 使用完整3x3数据训练模型，适配{grid_size}测试集...")  # 变量替换
    X_train_full = df_full[X_ml_features]
    y_train_best_full = df_full['is_best_position']
    y_train_reasonable_full = df_full['in_reasonable_set']

    # 公式模型评估（参数替换为grid变量）
    print("📐 评估公式模型...")
    formula_test_res = evaluate_on_testset_fixed_formula(X_grid, y_best_grid, y_reasonable_grid, groups_grid, FIXED_FORMULA_WEIGHTS)
    test_results_list.append(formula_test_res)

    # 传统模型评估（参数替换为grid变量）
    print("🤖 评估传统模型...")
    trad_test_results = evaluate_on_testset_traditional_models(
        X_train_full, y_train_best_full, 
        X_ml_grid, y_best_grid, y_reasonable_grid, groups_grid,  # 变量替换
        traditional_models
    )
    test_results_list.extend(trad_test_results)

    # 神经网络模型评估（参数替换为grid变量）
    print("🧠 评估神经网络模型...")
    try:
        # MLP - Focal Loss
        mlp_test_res1 = evaluate_on_testset_nn_model(
            create_mlp_binary_imbalanced, 
            X_train_full, y_train_best_full,
            X_ml_grid, y_best_grid, y_reasonable_grid, groups_grid,  # 变量替换
            epochs=80, batch_size=32, use_focal_loss=True
        )
        test_results_list.append(mlp_test_res1)

        # MLP - 加权交叉熵
        mlp_test_res2 = evaluate_on_testset_nn_model(
            create_mlp_binary_imbalanced, 
            X_train_full, y_train_best_full,
            X_ml_grid, y_best_grid, y_reasonable_grid, groups_grid,  # 变量替换
            epochs=80, batch_size=32, use_focal_loss=False
        )
        test_results_list.append(mlp_test_res2)

        # CNN - Focal Loss
        cnn_test_res1 = evaluate_on_testset_nn_model(
            create_cnn_binary_imbalanced, 
            X_train_full, y_train_best_full,
            X_ml_grid, y_best_grid, y_reasonable_grid, groups_grid,  # 变量替换
            epochs=60, batch_size=32, use_focal_loss=True
        )
        test_results_list.append(cnn_test_res1)

        # CNN - 加权交叉熵
        cnn_test_res2 = evaluate_on_testset_nn_model(
            create_cnn_binary_imbalanced, 
            X_train_full, y_train_best_full,
            X_ml_grid, y_best_grid, y_reasonable_grid, groups_grid,  # 变量替换
            epochs=60, batch_size=32, use_focal_loss=False
        )
        test_results_list.append(cnn_test_res2)
    except Exception as e:
        print(f"❌ 神经网络评估失败: {e}")

    # 新增：PyTorch模型评估
    print("🔥 评估PyTorch模型...")
    try:
        # FT-Transformer
        ft_params = {'d_model': 64, 'n_head': 4, 'n_layers': 2, 'dropout': 0.2}
        ft_test_res = evaluate_on_testset_torch_model(
            FTTransformer, ft_params,
            X_train_full, y_train_best_full,
            X_ml_grid, y_best_grid, y_reasonable_grid, groups_grid,
            epochs=75, lr=1e-4
        )
        ft_test_res['模型名称'] = 'FT-Transformer'
        test_results_list.append(ft_test_res)
        
        # TabNet
        tabnet_params = {'n_d': 8, 'n_a': 8, 'n_steps': 3, 'gamma': 1.3}
        tabnet_test_res = evaluate_on_testset_torch_model(
            TabNet, tabnet_params,
            X_train_full, y_train_best_full,
            X_ml_grid, y_best_grid, y_reasonable_grid, groups_grid,
            epochs=75, lr=2e-3
        )
        tabnet_test_res['模型名称'] = 'TabNet'
        test_results_list.append(tabnet_test_res)
    except Exception as e:
        print(f"❌ PyTorch模型评估失败: {e}")

    # 构建测试结果DataFrame
    test_results_df = pd.DataFrame(test_results_list)

    # 处理AUC列（保持不变）
    test_results_df['测试AUC'] = pd.to_numeric(test_results_df['测试AUC'], errors='coerce')
    test_results_df.loc[test_results_df['模型名称'] == "公式模型 (固定权重)", '测试AUC'] = np.nan

    print(f"\n✅ {grid_size}测试集评估完成！")  # 变量替换

    # ==========================================================
    # --- 10. 可视化测试结果 ---
    # ==========================================================

    print(f"\n📊 生成{grid_size}测试结果可视化...")  # 变量替换

    # 准备绘图数据（变量替换）
    plot_test_df = test_results_df.copy()
    plot_test_df['Model'] = plot_test_df['模型名称'].map(model_name_mapping).fillna(plot_test_df['模型名称'])

    # 转换为百分比（保持不变）
    for col in ['测试准确率', '测试精确率', '测试召回率', '测试F1', '测试AUC', '测试合理集准确率', 
            '平衡准确率', 'F2分数', 'G-Mean']:
        plot_test_df[col] = plot_test_df[col] * 100

    # ==========================================================
    # 第一个图：传统指标 (2x3网格) - 指定网格测试集
    # ==========================================================
    fig3, axes3 = plt.subplots(2, 3, figsize=(24, 16))
    axes3 = axes3.flatten()

    for i, (metric_ch, metric_eng) in enumerate(traditional_metrics):
        ax = axes3[i]
        
        # 过滤NaN值
        data = plot_test_df.dropna(subset=[metric_ch]).copy()
        
        # 创建条形图
        bars = ax.bar(range(len(data)), data[metric_ch], color='lightblue', edgecolor='black', alpha=0.7)
        
        # 添加数值标签
        for j, (bar, value) in enumerate(zip(bars, data[metric_ch])):
            height = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2., height + 0.5,
                    f'{height:.1f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
        
        ax.set_title(f'{metric_eng} on {grid_size} Test Set', fontsize=14, fontweight='bold')  # 变量替换
        ax.set_ylabel(f'{metric_eng} (%)', fontsize=12)
        ax.set_xlabel('Model', fontsize=12)
        ax.set_xticks(range(len(data)))
        ax.set_xticklabels(data['Model'], rotation=45, ha='right')
        ax.set_ylim(0, 100)
        ax.grid(axis='y', linestyle='--', alpha=0.7)

    plt.tight_layout()
    save_path = os.path.join(folder, f'traditional_metrics_{grid_size}_test.png')  # 变量替换：文件名含网格尺寸
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.show()

    # ==========================================================
    # 第二个图：不平衡感知指标 (2x2网格) - 指定网格测试集
    # ==========================================================
    fig4, axes4 = plt.subplots(2, 2, figsize=(20, 12))
    axes4 = axes4.flatten()

    for i, (metric_ch, metric_eng) in enumerate(imbalanced_metrics):
        ax = axes4[i]
        
        data = plot_test_df.dropna(subset=[metric_ch]).copy()
        
        bars = ax.bar(range(len(data)), data[metric_ch], color='lightgreen', edgecolor='black', alpha=0.7)
        
        for j, (bar, value) in enumerate(zip(bars, data[metric_ch])):
            height = bar.get_height()
            if metric_ch == 'MCC':  # MCC的范围是-1到1
                ax.text(bar.get_x() + bar.get_width()/2., height + 0.02,
                        f'{height:.3f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
            else:
                ax.text(bar.get_x() + bar.get_width()/2., height + 0.5,
                        f'{height:.1f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
        
        ax.set_title(f'{metric_eng} on {grid_size} Test Set', fontsize=14, fontweight='bold')  # 变量替换
        if metric_ch == 'MCC':
            ax.set_ylabel(metric_eng, fontsize=12)
            ax.set_ylim(-1, 1)
        else:
            ax.set_ylabel(f'{metric_eng} (%)', fontsize=12)
            ax.set_ylim(0, 100)
            
        ax.set_xlabel('Model', fontsize=12)
        ax.set_xticks(range(len(data)))
        ax.set_xticklabels(data['Model'], rotation=45, ha='right')
        ax.grid(axis='y', linestyle='--', alpha=0.7)

    plt.tight_layout()
    save_path = os.path.join(folder, f'imbalanced_metrics_{grid_size}_test.png')  # 变量替换：文件名含网格尺寸
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.show()

    # 保存测试结果（变量替换：文件名含网格尺寸）
    save_path = os.path.join(folder, f'model_evaluation_results_{grid_size}_test.csv')
    test_results_df.to_csv(save_path, index=False)

    print(f"\n🎉 所有{grid_size}测试完成！")  # 变量替换
    print(f"📊 {grid_size}测试结果保存到 'model_evaluation_results_{grid_size}_test.csv'")  # 变量替换
    print(f"📈 {grid_size}传统指标图保存到 'traditional_metrics_{grid_size}_test.png'")  # 变量替换
    print(f"📈 {grid_size}不平衡指标图保存到 'imbalanced_metrics_{grid_size}_test.png'")  # 变量替换

    # 打印测试结果摘要
    print("\n" + "="*80)
    print(f"📋 {grid_size}测试结果摘要")  # 变量替换
    print("="*80)

    # 按模型类型分组显示最佳性能（保持不变）
    best_models = test_results_df.groupby('模型类型').apply(
        lambda x: x.nlargest(1, '测试F1')
    ).reset_index(drop=True)[['模型类型', '模型名称', '测试准确率', '测试F1', '平衡准确率', 'MCC']]

    print(f"各模型类型在{grid_size}测试集上的最佳表现:")  # 变量替换
    for _, row in best_models.iterrows():
        print(f"  {row['模型类型']}: {row['模型名称']}")
        print(f"    - 准确率: {row['测试准确率']:.3f}")
        print(f"    - F1分数: {row['测试F1']:.3f}")
        print(f"    - 平衡准确率: {row['平衡准确率']:.3f}")
        print(f"    - MCC: {row['MCC']:.3f}")
        print()
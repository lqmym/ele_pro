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
from catboost import CatBoostClassifier  # 新增
import warnings
import math
from functools import lru_cache
import random
import matplotlib.pyplot as plt
import seaborn as sns
warnings.filterwarnings('ignore')

# 神经网络相关导入 (TensorFlow)
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, BatchNormalization, Input, Conv1D, Flatten
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2

# PyTorch 相关导入 (新增)
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset


# 添加新的模型
'''

'''


# ==========================================================
# --- 0. 环境与配置 ---
# ==========================================================
# 固定随机种子
np.random.seed(42)
random.seed(42)
tf.random.set_seed(42)
torch.manual_seed(42)
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(42)

# 设置PyTorch设备 (新增)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"Using device: {device}")

# 公式模型配置
FIXED_FORMULA_WEIGHTS = {
    'op': np.float64(0.1), 'ac': np.float64(0),
    'ps': np.float64(0.7), 'sec': np.float64(0.2)
}

# ==========================================================
# --- 1. 公式模型 & 数据准备 (与原代码相同) ---
# ==========================================================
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

print("加载数据...")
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
# --- 2. 不平衡感知评估指标 & 工具函数 (与原代码相同) ---
# ==========================================================
def specificity_score(y_true, y_pred):
    tn = np.sum((y_true == 0) & (y_pred == 0))
    fp = np.sum((y_true == 0) & (y_pred == 1))
    return tn / (tn + fp) if (tn + fp) > 0 else 0

def fbeta_score_custom(y_true, y_pred, beta, zero_division=0):
    prec = precision_score(y_true, y_pred, zero_division=zero_division)
    rec = recall_score(y_true, y_pred, zero_division=zero_division)
    if prec + rec == 0:
        return zero_division
    return (1 + beta**2) * (prec * rec) / (beta**2 * prec + rec)

def geometric_mean_score(y_true, y_pred):
    sensitivity = recall_score(y_true, y_pred, zero_division=0)
    specificity_val = specificity_score(y_true, y_pred)
    return np.sqrt(sensitivity * specificity_val)

def balanced_accuracy_score(y_true, y_pred):
    sensitivity = recall_score(y_true, y_pred, zero_division=0)
    specificity_val = specificity_score(y_true, y_pred)
    return (sensitivity + specificity_val) / 2

def analyze_class_imbalance(df):
    total_positions = len(df)
    best_positions = df['is_best_position'].sum()
    print(f"📊 类别不平衡分析: 总计 {total_positions} 行, 最佳位置 {best_positions} ({best_positions/total_positions*100:.2f}%)")

def calculate_scale_pos_weight(y):
    n_neg = np.sum(y == 0)
    n_pos = np.sum(y == 1)
    return n_neg / n_pos if n_pos > 0 else 1

# ==========================================================
# --- 3. TensorFlow & 传统模型配置 (与原代码类似, 新增CatBoost) ---
# ==========================================================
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

traditional_models = {
    "Logistic Regression": LogisticRegression(random_state=42, max_iter=1000, class_weight='balanced'),
    "Random Forest": RandomForestClassifier(random_state=42, n_estimators=150, max_depth=8, class_weight='balanced'),
    "XGBoost": XGBClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, use_label_encoder=False, eval_metric='logloss'),
    "LightGBM": LGBMClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, verbose=-1, class_weight='balanced'),
    "CatBoost": CatBoostClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, verbose=0) # 新增
}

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

# ==========================================================
# --- 5. 评估函数 ---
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
# --- 6. 主循环 (集成新模型) ---
# ==========================================================
for ratio in data_ratios:
    n_scenarios = int(len(all_scenario_ids) * ratio)
    selected_scenarios = all_scenario_ids[:n_scenarios]
    df_sub = df_full[df_full['scenario_id'].isin(selected_scenarios)].copy()
    print(f"\n{'='*60}\n评估数据比例: {ratio*100:.0f}% ({len(selected_scenarios)} 个场景, {len(df_sub)} 行)")
    analyze_class_imbalance(df_sub)

    y_best = df_sub['is_best_position']
    y_reasonable = df_sub['in_reasonable_set']
    X = df_sub[selected_features]
    X_ml = df_sub[X_ml_features]
    groups = df_sub['scenario_id']

    # 公式模型
    formula_res = evaluate_fixed_formula_model_local(X, y_best, y_reasonable, groups, FIXED_FORMULA_WEIGHTS)
    formula_res['数据比例'] = ratio; all_results_list.append(formula_res)

    # 传统模型 (包括CatBoost)
    trad_results = evaluate_traditional_models_local(X_ml, y_best, y_reasonable, traditional_models, groups)
    for res in trad_results: res['数据比例'] = ratio; all_results_list.append(res)
    
    # Keras/TF 模型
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
        ft_res['模型名称'] = 'FT-Transformer'; ft_res['数据比例'] = ratio; all_results_list.append(ft_res)
        
        # TabNet
        tabnet_params = {'n_d': 8, 'n_a': 8, 'n_steps': 3, 'gamma': 1.3}
        tabnet_res = evaluate_torch_model_local(TabNet, tabnet_params, X_ml, y_best, y_reasonable, groups, epochs=75, lr=2e-3)
        tabnet_res['模型名称'] = 'TabNet'; tabnet_res['数据比例'] = ratio; all_results_list.append(tabnet_res)
        
    except Exception as e: print(f"PyTorch NN 评估失败: {e}")

results_df = pd.DataFrame(all_results_list)
print("\n✅ 所有评估完成！")

# ==========================================================
# --- 7. 可视化 (更新模型名称) ---
# ==========================================================
plt.rcParams.update({'font.size': 10, 'figure.facecolor': 'white'})
sns.set_style("whitegrid", {"grid.linestyle": "--", "grid.color": "lightgrey"})

model_name_mapping = {
    "公式模型": "Formula Model",
    "Logistic Regression": "Logistic Regression",
    "Random Forest": "Random Forest",
    "XGBoost": "XGBoost",
    "LightGBM": "LightGBM",
    "CatBoost": "CatBoost",         # 新增
    "MLP二分类 (Focal Loss)": "MLP (Focal)",
    "MLP二分类 (加权交叉熵)": "MLP (WCE)",
    "CNN二分类 (Focal Loss)": "CNN (Focal)",
    "CNN二分类 (加权交叉熵)": "CNN (WCE)",
    "FT-Transformer": "FT-Transformer", # 新增
    "TabNet": "TabNet"              # 新增
}

plot_df = results_df.copy()
plot_df['Model'] = plot_df['模型名称'].map(model_name_mapping)
for col in ['测试准确率', '测试精确率', '测试召回率', '测试F1', '平衡准确率', 'F2分数', 'G-Mean']:
    plot_df[col] = plot_df[col] * 100
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())
model_order = list(model_name_mapping.values()) # 保证模型顺序

def create_plot(metrics, filename, grid_shape=(2, 2)):
    fig, axes = plt.subplots(grid_shape[0], grid_shape[1], figsize=(20, 12 if grid_shape[0]==2 else 6))
    axes = axes.flatten()
    palette = sns.color_palette("Set2", len(hue_order))
    
    for i, (metric_col, metric_name) in enumerate(metrics):
        ax = axes[i]
        data = plot_df.dropna(subset=[metric_col])
        sns.barplot(data=data, x='Model', y=metric_col, hue='Data Size (%)', palette=palette, edgecolor='black', linewidth=0.7, order=model_order, hue_order=hue_order, ax=ax)
        
        for patch in ax.patches:
            height = patch.get_height()
            if not np.isnan(height):
                label = f'{height:.1f}' if metric_col != 'MCC' else f'{height:.3f}'
                ax.text(patch.get_x() + patch.get_width() / 2, height, label, ha='center', va='bottom', fontsize=8, fontweight='bold', rotation=90, color='black')
        
        ax.set_title(f'{metric_name} vs Data Size', fontsize=14)
        ax.set_xlabel(None)
        ax.set_ylabel(f'{metric_name} (%)' if metric_col != 'MCC' else metric_name, fontsize=12)
        ax.tick_params(axis='x', rotation=45, labelsize=10)
        ax.set_ylim(bottom = -0.05 if metric_col == 'MCC' else 0)
        
        if metric_col == 'MCC': ax.set_ylim(-1, 1)
        else: ax.set_ylim(0, 105)

        if i == 0: ax.legend(title='Data Size (%)', bbox_to_anchor=(0.5, 1.25), loc='upper center', ncol=len(hue_order))
        else: ax.get_legend().remove()

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    plt.savefig(filename, dpi=300)
    plt.show()

# 图1: 传统指标
traditional_metrics_plot = [('测试准确率', 'Accuracy'), ('测试精确率', 'Precision'), ('测试召回率', 'Recall'), ('测试F1', 'F1-Score')]
create_plot(traditional_metrics_plot, 'all_models_traditional_metrics.png')

# 图2: 不平衡感知指标
imbalanced_metrics_plot = [('平衡准确率', 'Balanced Accuracy'), ('F2分数', 'F2-Score'), ('MCC', 'MCC'), ('G-Mean', 'G-Mean')]
create_plot(imbalanced_metrics_plot, 'all_models_imbalanced_metrics.png')

results_df.to_csv('all_models_evaluation_results.csv', index=False)
print("\n📊 Results saved to 'all_models_evaluation_results.csv'")
print("📈 Plots saved to 'all_models_traditional_metrics.png' and 'all_models_imbalanced_metrics.png'")
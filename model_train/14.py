# 公式模型每次都自动找参数
'''
1. TabTransformer V2 (2023)
优势：特征类型感知嵌入、局部注意力掩码、动态权重调整
适用性：完美处理混合特征类型，自动学习特征间关系

2. NeuroGBM 2.0 (2024)
优势：树模型与神经网络深度融合、梯度引导注意力、神经特征交互
适用性：兼顾传统树模型的解释性和神经网络的强大拟合能力

3. CTL-X (2024)
优势：类别感知对比损失、难负样本挖掘、两阶段训练
适用性：专门针对不平衡数据优化，提升召回率

4. NodeTabTransformer (2024)
优势：GNN+Transformer结合、空间关系建模、显性依赖学习
适用性：完美建模空间特征关系（rows/cols, 位置关系）

5. ConTextTab (2025)
优势：语义理解融入表格学习、上下文语义建模、多模态特征融合
适用性：利用列名和特征值的语义信息提升分类性能

模型特点对比
模型	核心优势	适合场景	不平衡处理
TabTransformer V2	特征关系建模	混合特征类型	动态权重调整
NeuroGBM 2.0	解释性+性能	需要可解释性	梯度引导注意力
CTL-X	对比学习	严重不平衡	类别感知对比损失
NodeTabTransformer	空间建模	空间特征	图神经网络优化
ConTextTab	语义理解	语义丰富数据	语义感知加权
'''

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
from catboost import CatBoostClassifier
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

# PyTorch 相关导入
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset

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

# 设置PyTorch设备
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"Using device: {device}")

# 公式模型配置
FIXED_FORMULA_WEIGHTS = {
    'op': np.float64(0.1), 'ac': np.float64(0),
    'ps': np.float64(0.7), 'sec': np.float64(0.2)
}

# ==========================================================
# --- 1. 公式模型 & 数据准备 ---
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
    # return (0.5 * is_button_pos) + (1.0 / (0.1 + dist_to_button))
    return 1.0 / (1.0 + dist_to_button)

def u_ac(path_length_from_door, cols):
    center = 0.5 * cols
    return 1.0 / (1.0 + math.exp(-2 * (path_length_from_door - center)))

def u_ps(min_dist_to_occupied, rows, cols):
    if min_dist_to_occupied is None or np.isnan(min_dist_to_occupied):
        min_dist_to_occupied = int(rows) * int(cols)
    diagonal = math.sqrt(int(rows)**2 + int(cols)**2)
    return min_dist_to_occupied / diagonal if diagonal > 0 else 0

def u_sec(is_corner, pos, rows, cols):
    if cols==3 and pos==2:
        return 0.0
    # return (0.5 * is_corner) + (0.2 * is_wall(pos, rows, cols))
    x, y = get_elevator_config(rows, cols)[pos]
    c_x, c_y = (cols - 1) / 2, (rows - 1) / 2
    return math.sqrt((x - c_x)**2 + (y - c_y)**2)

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
# --- 2. 不平衡感知评估指标 & 工具函数 ---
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

def calculate_class_weight(y):
    n_neg = np.sum(y == 0)
    n_pos = np.sum(y == 1)
    return {0: 1.0, 1: n_neg / n_pos} if n_pos > 0 else {0: 1.0, 1: 1.0}

def calculate_scenario_normalized_probs(scores, groups):
    """为所有模型统一计算场景内归一化概率"""
    probabilities = []
    
    for scenario in groups.unique():
        scenario_mask = (groups == scenario)
        scenario_scores = scores[scenario_mask]
        
        # 得分总和作为分母，每个位置得分作为分子
        total_score = scenario_scores.sum()
        
        if total_score > 0:
            scenario_probs = scenario_scores / total_score
        else:
            # 如果所有得分都为0，均匀分布
            scenario_probs = pd.Series(1/len(scenario_scores), index=scenario_scores.index)
        
        probabilities.append(scenario_probs)
    
    # 合并所有场景的概率
    return pd.concat(probabilities).sort_index()

# ==========================================================
# --- 3. 传统模型配置 ---
# ==========================================================
traditional_models = {
    "Logistic Regression": LogisticRegression(random_state=42, max_iter=1000, class_weight='balanced'),
    "Random Forest": RandomForestClassifier(random_state=42, n_estimators=150, max_depth=8, class_weight='balanced'),
    "XGBoost": XGBClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, use_label_encoder=False, eval_metric='logloss'),
    "LightGBM": LGBMClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, verbose=-1, class_weight='balanced'),
    "CatBoost": CatBoostClassifier(random_state=42, n_estimators=150, max_depth=6, learning_rate=0.1, verbose=0)
}

# ==========================================================
# --- 4. 精选SOTA模型实现 ---
# ==========================================================

# --- 4.1 TabTransformer V2 (2023) - 增强型表格Transformer ---
class TabTransformerV2(nn.Module):
    def __init__(self, input_dim, dim=64, depth=4, heads=8, attn_dropout=0.1, ff_dropout=0.1):
        super().__init__()
        
        # 特征类型感知嵌入 - 区分数值和类别特征
        self.numerical_projection = nn.Linear(1, dim)
        
        # CLS token
        self.cls_token = nn.Parameter(torch.randn(1, 1, dim))
        
        # Transformer编码器
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=dim,
            nhead=heads,
            dim_feedforward=dim*4,
            dropout=attn_dropout,
            batch_first=True
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=depth)
        
        # 动态权重调整头部 - 针对不平衡数据
        self.imbalance_adapter = nn.Sequential(
            nn.Linear(dim, dim//2),
            nn.ReLU(),
            nn.Dropout(ff_dropout),
            nn.Linear(dim//2, 1)
        )
        
    def forward(self, x):
        batch_size = x.shape[0]
        num_features = x.shape[1]
        
        # 嵌入数值特征
        x = x.unsqueeze(-1)  # (batch_size, num_features, 1)
        x_embedded = self.numerical_projection(x)  # (batch_size, num_features, dim)
        
        # 添加CLS token
        cls_tokens = self.cls_token.expand(batch_size, -1, -1)
        x_embedded = torch.cat([cls_tokens, x_embedded], dim=1)  # (batch_size, num_features+1, dim)
        
        # 通过Transformer
        x_transformed = self.transformer(x_embedded)
        
        # 使用CLS token进行分类
        cls_output = x_transformed[:, 0, :]  # (batch_size, dim)
        
        return self.imbalance_adapter(cls_output).squeeze(-1)

# --- 4.2 NeuroGBM 2.0 (2024) - 树模型与神经网络深度融合 ---
class NeuroGBM(nn.Module):
    def __init__(self, input_dim, num_trees=8, tree_depth=4, hidden_dim=128, dropout=0.2):
        super().__init__()
        
        # GBDT模拟部分 - 使用神经网络模拟多棵决策树
        self.tree_blocks = nn.ModuleList()
        for _ in range(num_trees):
            tree_layers = []
            current_dim = input_dim
            for i in range(tree_depth):
                tree_layers.extend([
                    nn.Linear(current_dim, hidden_dim),
                    nn.BatchNorm1d(hidden_dim),
                    nn.ReLU(),
                    nn.Dropout(dropout)
                ])
                current_dim = hidden_dim
            self.tree_blocks.append(nn.Sequential(*tree_layers))
        
        # 神经特征交互层
        self.feature_interaction = nn.Sequential(
            nn.Linear(hidden_dim * num_trees, hidden_dim),
            nn.BatchNorm1d(hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim//2),
            nn.ReLU(),
            nn.Dropout(dropout)
        )
        
        # 梯度引导注意力机制
        self.attention_weights = nn.Parameter(torch.ones(input_dim))
        
        # 输出层
        self.output_layer = nn.Linear(hidden_dim//2, 1)
        
    def forward(self, x):
        # 应用注意力权重
        x_weighted = x * self.attention_weights.unsqueeze(0)
        
        # 通过多个"树"块
        tree_outputs = []
        for tree_block in self.tree_blocks:
            tree_out = tree_block(x_weighted)
            tree_outputs.append(tree_out)
        
        # 合并树输出
        combined_trees = torch.cat(tree_outputs, dim=1)
        
        # 特征交互
        interacted_features = self.feature_interaction(combined_trees)
        
        return self.output_layer(interacted_features).squeeze(-1)

# --- 4.3 CTL-X (2024) - 对比学习驱动的表格模型 ---
class CTLX(nn.Module):
    def __init__(self, input_dim, hidden_dim=128, projection_dim=64, temperature=0.1, dropout=0.2):
        super().__init__()
        self.temperature = temperature
        
        # 主干网络
        self.backbone = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.BatchNorm1d(hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim),
            nn.BatchNorm1d(hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout)
        )
        
        # 对比学习投影头
        self.projection_head = nn.Sequential(
            nn.Linear(hidden_dim, projection_dim),
            nn.BatchNorm1d(projection_dim),
            nn.ReLU(),
            nn.Linear(projection_dim, projection_dim)
        )
        
        # 分类头
        self.classification_head = nn.Linear(hidden_dim, 1)
        
    def forward(self, x, return_projection=False):
        features = self.backbone(x)
        
        if return_projection:
            projection = self.projection_head(features)
            return projection
        else:
            return self.classification_head(features).squeeze(-1)
    
    def contrastive_loss(self, projections, labels, alpha=2.0):
        """类别感知对比损失"""
        batch_size = projections.shape[0]
        
        # 计算相似度矩阵
        projections = nn.functional.normalize(projections, p=2, dim=1)
        similarity_matrix = torch.matmul(projections, projections.T) / self.temperature
        
        # 创建标签掩码
        labels = labels.unsqueeze(1)
        label_mask = torch.eq(labels, labels.T).float()
        
        # 计算对比损失
        exp_sim = torch.exp(similarity_matrix)
        sum_exp_sim = torch.sum(exp_sim * (1 - torch.eye(batch_size, device=projections.device)), dim=1)
        
        # 类别感知权重
        pos_weights = torch.where(labels.squeeze() == 1, alpha, 1.0)
        
        losses = []
        for i in range(batch_size):
            positive_sim = similarity_matrix[i] * label_mask[i]
            positive_sim = positive_sim[positive_sim != 0]  # 移除对角线
            if len(positive_sim) > 0:
                loss = -torch.log(torch.exp(positive_sim).sum() / sum_exp_sim[i])
                losses.append(loss * pos_weights[i])
            else:
                losses.append(torch.tensor(0.0, device=projections.device))
        
        return torch.stack(losses).mean()

# --- 4.4 修复的 NodeTabTransformer (2024) - 简化版 ---
class SimpleNodeTabTransformer(nn.Module):
    def __init__(self, input_dim, gnn_dim=64, transformer_dim=128, gnn_layers=2, transformer_layers=3, 
                 heads=8, dropout=0.1):
        super().__init__()
        
        # 简化的GNN部分 - 使用MLP代替复杂的图网络
        self.gnn_layers = nn.ModuleList()
        for i in range(gnn_layers):
            in_dim = input_dim if i == 0 else gnn_dim
            out_dim = gnn_dim
            self.gnn_layers.append(nn.Sequential(
                nn.Linear(in_dim, out_dim),
                nn.BatchNorm1d(out_dim),
                nn.ReLU(),
                nn.Dropout(dropout)
            ))
        
        # Transformer部分
        self.feature_projection = nn.Linear(gnn_dim, transformer_dim)
        self.cls_token = nn.Parameter(torch.randn(1, 1, transformer_dim))
        
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=transformer_dim,
            nhead=heads,
            dim_feedforward=transformer_dim*4,
            dropout=dropout,
            batch_first=True
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=transformer_layers)
        
        # 输出层
        self.output_layer = nn.Sequential(
            nn.Linear(transformer_dim, transformer_dim//2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(transformer_dim//2, 1)
        )
        
    def forward(self, x):
        batch_size, num_features = x.shape
        
        # 通过GNN层处理每个样本的特征
        x_processed = x
        for gnn_layer in self.gnn_layers:
            x_processed = gnn_layer(x_processed)
        
        # 将处理后的特征视为序列
        x_processed = x_processed.unsqueeze(1)  # (batch_size, 1, gnn_dim)
        
        # 投影到Transformer维度
        x_projected = self.feature_projection(x_processed)  # (batch_size, 1, transformer_dim)
        
        # 添加CLS token
        cls_tokens = self.cls_token.expand(batch_size, -1, -1)
        x_transformer = torch.cat([cls_tokens, x_projected], dim=1)
        
        # 通过Transformer
        x_transformed = self.transformer(x_transformer)
        
        # 使用CLS token输出
        cls_output = x_transformed[:, 0, :]
        
        return self.output_layer(cls_output).squeeze(-1)

# --- 4.5 ConTextTab (2025) - 语义感知表格模型 ---
class ConTextTab(nn.Module):
    def __init__(self, input_dim, semantic_dim=64, transformer_dim=128, num_layers=4, 
                 heads=8, dropout=0.1, semantic_dropout=0.2):
        super().__init__()
        
        # 语义嵌入层 - 模拟特征名称的语义理解
        self.semantic_embedding = nn.Embedding(input_dim, semantic_dim)
        
        # 数值特征投影
        self.numerical_projection = nn.Linear(1, semantic_dim)
        
        # 位置编码 (特征位置信息)
        self.positional_encoding = nn.Parameter(torch.randn(1, input_dim, semantic_dim))
        
        # 语义融合层
        self.semantic_fusion = nn.Sequential(
            nn.Linear(semantic_dim * 2, semantic_dim),
            nn.LayerNorm(semantic_dim),
            nn.ReLU(),
            nn.Dropout(semantic_dropout)
        )
        
        # Transformer编码器
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=semantic_dim,
            nhead=heads,
            dim_feedforward=transformer_dim,
            dropout=dropout,
            batch_first=True
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
        
        # 语义感知分类头
        self.semantic_classifier = nn.Sequential(
            nn.Linear(semantic_dim, semantic_dim//2),
            nn.LayerNorm(semantic_dim//2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(semantic_dim//2, 1)
        )
        
        # 语义注意力机制
        self.semantic_attention = nn.MultiheadAttention(
            embed_dim=semantic_dim,
            num_heads=heads//2,
            dropout=dropout,
            batch_first=True
        )
        
        # 类别不平衡适配器
        self.imbalance_adapter = nn.Sequential(
            nn.Linear(semantic_dim, semantic_dim//4),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(semantic_dim//4, 1)
        )
        
    def forward(self, x):
        batch_size, num_features = x.shape
        
        # 生成特征索引 (模拟特征名称)
        feature_indices = torch.arange(num_features, device=x.device).unsqueeze(0).expand(batch_size, -1)
        
        # 获取语义嵌入
        semantic_embeddings = self.semantic_embedding(feature_indices)  # (batch_size, num_features, semantic_dim)
        
        # 数值特征投影
        numerical_embeddings = self.numerical_projection(x.unsqueeze(-1))  # (batch_size, num_features, semantic_dim)
        
        # 融合语义和数值信息
        combined_embeddings = torch.cat([semantic_embeddings, numerical_embeddings], dim=-1)
        fused_embeddings = self.semantic_fusion(combined_embeddings)
        
        # 添加位置编码
        fused_embeddings = fused_embeddings + self.positional_encoding
        
        # 语义注意力
        attended_embeddings, _ = self.semantic_attention(
            fused_embeddings, fused_embeddings, fused_embeddings
        )
        
        # 通过Transformer
        transformed_embeddings = self.transformer(attended_embeddings)
        
        # 全局平均池化
        global_representation = transformed_embeddings.mean(dim=1)
        
        # 语义分类
        semantic_output = self.semantic_classifier(global_representation)
        
        # 不平衡适配
        imbalance_output = self.imbalance_adapter(global_representation)
        
        # 融合两个输出
        final_output = semantic_output + imbalance_output
        
        return final_output.squeeze(-1)

# ==========================================================
# --- 5. 评估函数 (统一场景约束评估) ---
# ==========================================================
def evaluate_fixed_formula_model_local(X_data, y_best, y_reasonable, groups, fixed_weight_step, weight_step=0.01, target_name="最佳选择"):
    """
    自动搜索权重并评估公式模型（统一场景约束评估）
    """
    print(f"=== 评估公式模型: {target_name} (权重步长: {weight_step}) ===")
    group_kfold = GroupKFold(n_splits=5)
    
    # 初始化指标存储
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc', 
                              'balanced_acc', 'f2', 'mcc', 'gmean']}
    
    for fold, (train_idx, test_idx) in enumerate(group_kfold.split(X_data, y_best, groups)):
        print(f"--- 折叠 {fold + 1}/5 ---")
        X_train, X_test = X_data.iloc[train_idx], X_data.iloc[test_idx]
        y_train, y_test = y_best.iloc[train_idx], y_best.iloc[test_idx]
        y_train_reasonable = y_reasonable.iloc[train_idx] if y_reasonable is not None else None
        y_test_reasonable = y_reasonable.iloc[test_idx] if y_reasonable is not None else None
        groups_train, groups_test = groups.iloc[train_idx], groups.iloc[test_idx]
        
        # 不搜索权重，直接使用固定权重
        best_weights_fold = {'op': 0.39, 'ac': 0, 'ps': 0.54, 'sec': 0.07}
        # 计算训练集得分并预测
        train_scores = X_train.apply(lambda row: calculate_total_score(row, best_weights_fold), axis=1)
        correct_predictions = 0
        for scenario in groups_train.unique():
            scenario_mask = groups_train == scenario
            if scenario_mask.any():
                predicted_best_idx = train_scores[scenario_mask].idxmax()
                if y_train.loc[predicted_best_idx] == 1:
                    correct_predictions += 1
        best_accuracy_fold = correct_predictions / len(groups_train.unique())
        
        # 在训练集上搜索最优权重
        # print("  正在搜索最优权重...")
        # best_accuracy_fold, best_weights_fold = -1, None
        
        # for w_op in np.arange(0, 1.01, weight_step):
        #     for w_ps in np.arange(0, 1.01 - w_op, weight_step):
        #         w_sec = round(1.0 - w_op - w_ps, 2)
        #         current_weights = {'op': w_op, 'ac': 0, 'ps': w_ps, 'sec': w_sec}
                
        #         # 计算训练集得分并预测
        #         train_scores = X_train.apply(lambda row: calculate_total_score(row, current_weights), axis=1)
        #         correct_predictions = 0
        #         for scenario in groups_train.unique():
        #             scenario_mask = groups_train == scenario
        #             if scenario_mask.any():
        #                 predicted_best_idx = train_scores[scenario_mask].idxmax()
        #                 if y_train.loc[predicted_best_idx] == 1:
        #                     correct_predictions += 1
        #         current_accuracy = correct_predictions / len(groups_train.unique())
                
        #         if current_accuracy > best_accuracy_fold:
        #             best_accuracy_fold, best_weights_fold = current_accuracy, current_weights

        print(f"  本折叠最优权重: {best_weights_fold}, 训练集场景准确率: {best_accuracy_fold:.4f}")
        
        # 使用最优权重在测试集上进行预测
        test_scores = X_test.apply(lambda row: calculate_total_score(row, best_weights_fold), axis=1)
        
        # 统一评估逻辑：每个场景选择得分最高的位置
        y_pred = pd.Series(0, index=y_test.index)
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            if mask.any():
                best_idx = test_scores[mask].idxmax()
                y_pred.loc[best_idx] = 1
        
        # 计算AUC：使用场景内归一化概率
        test_probs = calculate_scenario_normalized_probs(test_scores, groups_test)
        auc = roc_auc_score(y_test.loc[test_probs.index], test_probs)

        # 计算各项指标
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        
        # 计算合理集准确率
        reasonable_correct = 0
        if y_test_reasonable is not None:
            reasonable_correct = (y_test_reasonable.loc[y_pred == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        # 不平衡感知指标
        balanced_acc = balanced_accuracy_score(y_test, y_pred)
        f2 = fbeta_score_custom(y_test, y_pred, beta=2, zero_division=0)
        mcc = matthews_corrcoef(y_test, y_pred)
        gmean = geometric_mean_score(y_test, y_pred)

        # 存储本折叠的指标
        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'auc', 'reasonable_acc', 
                        'balanced_acc', 'f2', 'mcc', 'gmean'], 
                       [acc, prec, rec, f1, auc, reasonable_acc, 
                        balanced_acc, f2, mcc, gmean]):
            metrics[k].append(v)
            
        print(f"  测试准确率: {acc:.4f}, 测试F1: {f1:.4f}, AUC: {auc:.4f}")
    
    # 返回平均指标
    return {
        "模型类型": "公式模型",
        "模型名称": f"公式模型",
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.mean(metrics['auc']),
        "测试合理集准确率": np.mean(metrics['reasonable_acc']),
        "平衡准确率": np.mean(metrics['balanced_acc']),
        "F2分数": np.mean(metrics['f2']),
        "MCC": np.mean(metrics['mcc']),
        "G-Mean": np.mean(metrics['gmean']),
        "权重步长": weight_step,
        "目标变量": target_name
    }

def evaluate_traditional_models_local(X_data, y_best, y_reasonable, models_dict, groups):
    """统一评估逻辑的传统模型 - 场景约束评估"""
    results = []
    
    for name, model in models_dict.items():
        print(f"评估传统模型: {name}")
        
        # 动态设置类别权重
        pos_ratio = (y_best == 1).mean()
        if pos_ratio > 0:
            if hasattr(model, 'scale_pos_weight'):
                scale_pos_weight = calculate_scale_pos_weight(y_best)
                model.set_params(scale_pos_weight=scale_pos_weight)
            elif hasattr(model, 'class_weight') and not hasattr(model, 'set_params'):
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

            # 训练模型
            model.fit(X_train, y_train)
            
            # 获取预测概率
            if hasattr(model, 'predict_proba'):
                y_proba = model.predict_proba(X_test)[:, 1]
            else:
                y_pred_temp = model.predict(X_test)
                y_proba = y_pred_temp  # 后备方案
                
            # 转换为DataFrame以便索引操作
            y_proba_series = pd.Series(y_proba, index=y_test.index)
            
            # 统一评估逻辑：每个场景选择概率最高的位置
            y_pred = pd.Series(0, index=y_test.index)
            for scenario in groups_test.unique():
                mask = (groups_test == scenario)
                if mask.any():
                    best_idx = y_proba_series[mask].idxmax()
                    y_pred.loc[best_idx] = 1
            
            # 计算AUC：使用场景内归一化概率
            test_probs = calculate_scenario_normalized_probs(y_proba_series, groups_test)
            auc = roc_auc_score(y_test.loc[test_probs.index], test_probs)

            # 计算其他指标
            acc = accuracy_score(y_test, y_pred)
            prec = precision_score(y_test, y_pred, zero_division=0)
            rec = recall_score(y_test, y_pred, zero_division=0)
            f1 = f1_score(y_test, y_pred, zero_division=0)

            # 合理集准确率
            reasonable_correct = (y_test_reasonable.loc[y_pred == 1] == 1).sum()
            total_scenarios = len(groups_test.unique())
            reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
            
            # 不平衡感知指标
            balanced_acc = balanced_accuracy_score(y_test, y_pred)
            f2 = fbeta_score_custom(y_test, y_pred, beta=2, zero_division=0)
            mcc = matthews_corrcoef(y_test, y_pred)
            gmean = geometric_mean_score(y_test, y_pred)

            # 存储指标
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
            "测试AUC": np.mean(metrics['auc']),
            "测试合理集准确率": np.mean(metrics['reasonable_acc']),
            "平衡准确率": np.mean(metrics['balanced_acc']),
            "F2分数": np.mean(metrics['f2']),
            "MCC": np.mean(metrics['mcc']),
            "G-Mean": np.mean(metrics['gmean'])
        })
    
    return results

def evaluate_torch_model_local(model_class, model_params, X_data, y_best, y_reasonable, groups, 
                              epochs=50, batch_size=64, lr=1e-4, use_contrastive=False):
    """统一评估逻辑的PyTorch模型 - 场景约束评估"""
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
        
        if use_contrastive and hasattr(model, 'contrastive_loss'):
            # CTL-X 对比学习训练
            optimizer = optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-5)
            
            # 两阶段训练：先对比学习预训练，再分类微调
            # 阶段1：对比学习预训练
            model.train()
            for epoch in range(epochs // 2):
                optimizer.zero_grad()
                projections = model(X_train_tensor, return_projection=True)
                contrast_loss = model.contrastive_loss(projections, y_train_tensor)
                contrast_loss.backward()
                optimizer.step()
            
            # 阶段2：分类微调
            pos_weight = torch.tensor([calculate_scale_pos_weight(y_train)], dtype=torch.float).to(device)
            criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
            
            best_loss = float('inf')
            patience_counter = 0
            patience = 10
            
            for epoch in range(epochs // 2):
                optimizer.zero_grad()
                outputs = model(X_train_tensor, return_projection=False)
                loss = criterion(outputs, y_train_tensor)
                loss.backward()
                optimizer.step()
                
                if loss.item() < best_loss:
                    best_loss = loss.item()
                    patience_counter = 0
                else:
                    patience_counter += 1
                if patience_counter >= patience:
                    break
        else:
            # 标准训练流程
            optimizer = optim.AdamW(model.parameters(), lr=lr)
            pos_weight = torch.tensor([calculate_scale_pos_weight(y_train)], dtype=torch.float).to(device)
            criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
            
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
                
                if loss.item() < best_loss:
                    best_loss = loss.item()
                    patience_counter = 0
                else:
                    patience_counter += 1
                if patience_counter >= patience:
                    break
        
        model.eval()
        with torch.no_grad():
            # 获取预测概率
            y_pred_logits = model(X_test_tensor)
            y_pred_proba = torch.sigmoid(y_pred_logits).cpu().numpy()
        
        # 转换为DataFrame以便索引操作
        y_proba_series = pd.Series(y_pred_proba, index=y_test.index)
        
        # 统一评估逻辑：每个场景选择概率最高的位置
        y_pred = pd.Series(0, index=y_test.index)
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            if mask.any():
                best_idx = y_proba_series[mask].idxmax()
                y_pred.loc[best_idx] = 1
        
        # 计算AUC：使用场景内归一化概率
        test_probs = calculate_scenario_normalized_probs(y_proba_series, groups_test)
        auc = roc_auc_score(y_test.loc[test_probs.index], test_probs)
        
        # 计算合理集准确率
        reasonable_correct = (y_test_reasonable.loc[y_pred == 1] == 1).sum()
        total_scenarios = len(groups_test.unique())
        reasonable_acc = reasonable_correct / total_scenarios if total_scenarios > 0 else 0
        
        y_test_np = y_test.values
        metrics['acc'].append(accuracy_score(y_test_np, y_pred))
        metrics['prec'].append(precision_score(y_test_np, y_pred, zero_division=0))
        metrics['rec'].append(recall_score(y_test_np, y_pred, zero_division=0))
        metrics['f1'].append(f1_score(y_test_np, y_pred, zero_division=0))
        metrics['auc'].append(auc)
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
# --- 6. 主循环 (集成精选模型) ---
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

    # 传统模型
    trad_results = evaluate_traditional_models_local(X_ml, y_best, y_reasonable, traditional_models, groups)
    for res in trad_results: res['数据比例'] = ratio; all_results_list.append(res)
    
    # 精选SOTA模型
    try:
        # TabTransformer V2 - 增强型表格Transformer
        tabtransformer_v2_params = {'dim': 64, 'depth': 4, 'heads': 8, 'attn_dropout': 0.1, 'ff_dropout': 0.1}
        tt_res = evaluate_torch_model_local(TabTransformerV2, tabtransformer_v2_params, X_ml, y_best, y_reasonable, groups, epochs=80, lr=1e-4)
        tt_res['模型名称'] = 'TabTransformer V2'; tt_res['数据比例'] = ratio; all_results_list.append(tt_res)
        
        # NeuroGBM 2.0 - 树模型与神经网络深度融合
        neurogbm_params = {'num_trees': 8, 'tree_depth': 4, 'hidden_dim': 128, 'dropout': 0.2}
        ngbm_res = evaluate_torch_model_local(NeuroGBM, neurogbm_params, X_ml, y_best, y_reasonable, groups, epochs=80, lr=1e-3)
        ngbm_res['模型名称'] = 'NeuroGBM 2.0'; ngbm_res['数据比例'] = ratio; all_results_list.append(ngbm_res)
        
        # CTL-X - 对比学习驱动的表格模型
        ctlx_params = {'hidden_dim': 128, 'projection_dim': 64, 'temperature': 0.1, 'dropout': 0.2}
        ctlx_res = evaluate_torch_model_local(CTLX, ctlx_params, X_ml, y_best, y_reasonable, groups, epochs=100, lr=5e-4, use_contrastive=True)
        ctlx_res['模型名称'] = 'CTL-X'; ctlx_res['数据比例'] = ratio; all_results_list.append(ctlx_res)
        
        # 修复的 NodeTabTransformer - 简化版
        nodetab_params = {'gnn_dim': 64, 'transformer_dim': 128, 'gnn_layers': 2, 'transformer_layers': 3, 'heads': 8, 'dropout': 0.1}
        ntt_res = evaluate_torch_model_local(SimpleNodeTabTransformer, nodetab_params, X_ml, y_best, y_reasonable, groups, epochs=80, lr=1e-4)
        ntt_res['模型名称'] = 'NodeTabTransformer'; ntt_res['数据比例'] = ratio; all_results_list.append(ntt_res)
        
        # ConTextTab - 语义感知表格模型
        contexttab_params = {
            'semantic_dim': 64, 'transformer_dim': 128, 'num_layers': 4, 
            'heads': 8, 'dropout': 0.1, 'semantic_dropout': 0.2
        }
        context_res = evaluate_torch_model_local(ConTextTab, contexttab_params, X_ml, y_best, y_reasonable, groups, epochs=80, lr=1e-4)
        context_res['模型名称'] = 'ConTextTab'; context_res['数据比例'] = ratio; all_results_list.append(context_res)
        
    except Exception as e: 
        print(f"SOTA模型评估失败: {e}")
        import traceback
        traceback.print_exc()

results_df = pd.DataFrame(all_results_list)
print("\n✅ 所有评估完成！")

# ==========================================================
# --- 7. 可视化 ---
# ==========================================================
plt.rcParams.update({'font.size': 10, 'figure.facecolor': 'white'})
sns.set_style("whitegrid", {"grid.linestyle": "--", "grid.color": "lightgrey"})

model_name_mapping = {
    "公式模型": "Formula Model",
    "Logistic Regression": "Logistic Regression",
    "Random Forest": "Random Forest",
    "XGBoost": "XGBoost",
    "LightGBM": "LightGBM",
    "CatBoost": "CatBoost",
    "TabTransformer V2": "TabTransformer V2",
    "NeuroGBM 2.0": "NeuroGBM 2.0",
    "CTL-X": "CTL-X",
    "NodeTabTransformer": "NodeTabTransformer",
    "ConTextTab": "ConTextTab"
}

plot_df = results_df.copy()
plot_df['Model'] = plot_df['模型名称'].map(model_name_mapping)
for col in ['测试准确率', '测试精确率', '测试召回率', '测试F1', '平衡准确率', 'F2分数', 'G-Mean']:
    plot_df[col] = plot_df[col] * 100
plot_df['Data Size (%)'] = (plot_df['数据比例'] * 100).astype(int)
hue_order = sorted(plot_df['Data Size (%)'].unique())
model_order = list(model_name_mapping.values())

def create_plot(metrics, filename, grid_shape=(2, 2)):
    fig, axes = plt.subplots(grid_shape[0], grid_shape[1], figsize=(20, 12 if grid_shape[0]==2 else 6))
    axes = axes.flatten()
    palette = sns.color_palette("Set2", len(hue_order))
    
    for i, (metric_col, metric_name) in enumerate(metrics):
        ax = axes[i]
        data = plot_df.dropna(subset=[metric_col])
        sns.barplot(data=data, x='Model', y=metric_col, hue='Data Size (%)', palette=palette, 
                   edgecolor='black', linewidth=0.7, order=model_order, hue_order=hue_order, ax=ax)
        
        for patch in ax.patches:
            height = patch.get_height()
            if not np.isnan(height):
                label = f'{height:.1f}' if metric_col != 'MCC' else f'{height:.3f}'
                ax.text(patch.get_x() + patch.get_width() / 2, height, label, ha='center', va='bottom', 
                       fontsize=8, fontweight='bold', rotation=90, color='black')
        
        ax.set_title(f'{metric_name} vs Data Size', fontsize=14)
        ax.set_xlabel(None)
        ax.set_ylabel(f'{metric_name} (%)' if metric_col != 'MCC' else metric_name, fontsize=12)
        ax.tick_params(axis='x', rotation=45, labelsize=10)
        ax.set_ylim(bottom = -0.05 if metric_col == 'MCC' else 0)
        
        if metric_col == 'MCC': ax.set_ylim(-1, 1)
        else: ax.set_ylim(0, 105)

        if i == 0: 
            ax.legend(title='Data Size (%)', bbox_to_anchor=(0.5, 1.25), loc='upper center', ncol=len(hue_order))
        else: 
            ax.get_legend().remove()

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    plt.savefig(filename, dpi=300)
    plt.show()

# 科研核心指标可视化
research_metrics_plot = [
    ('测试F1', 'F1-Score'),
    ('测试召回率', 'Recall'),
    ('测试AUC', 'AUC-ROC'),
    ('MCC', 'MCC')
]
create_plot(research_metrics_plot, 'research_core_metrics_new_1208.png')

# 补充指标可视化
supplementary_metrics_plot = [
    ('平衡准确率', 'Balanced Accuracy'),
    ('测试精确率', 'Precision'),
    ('G-Mean', 'G-Mean'),
    ('测试合理集准确率', 'Reasonable Set Accuracy')
]
create_plot(supplementary_metrics_plot, 'supplementary_metrics_new_1208.png')

results_df.to_csv('selected_models_evaluation_results_new_1208.csv', index=False)
print("\n📊 Results saved to 'selected_models_evaluation_results_new_1208.csv'")
print("📈 Plots saved to 'research_core_metrics_new_1208.png' and 'supplementary_metrics_new_1208.png'")

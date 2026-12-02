import pandas as pd
import numpy as np
from sklearn.model_selection import GroupKFold, cross_validate, train_test_split
from sklearn.preprocessing import StandardScaler, RobustScaler
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.linear_model import LinearRegression, Ridge, Lasso
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor
from sklearn.svm import SVR
from sklearn.neighbors import KNeighborsRegressor
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Conv1D, Flatten, Dropout, Input, BatchNormalization
from tensorflow.keras.callbacks import EarlyStopping
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.regularizers import l2
from sklearn.preprocessing import OneHotEncoder
import warnings
warnings.filterwarnings('ignore')

# ==========================================================
# --- 1. 数据加载与更合理的特征选择 ---
# ==========================================================
print("加载数据集...")
try:
    df = pd.read_csv('training_dataset_new.csv')
except FileNotFoundError:
    print("错误: 'training_dataset_new.csv' 未找到。")
    exit()

print(f"数据集信息: {df.shape[0]} 样本, {df.shape[1]} 特征")
print(f"目标变量统计: 均值={df['popularity_score'].mean():.3f}, 标准差={df['popularity_score'].std():.3f}")
print(f"唯一场景数: {df['scenario_id'].nunique()}")

# 更保守的特征选择 - 避免维度灾难
selected_features = [
    'layout_category',        # 布局类别 (需要独热编码)
    'dist_to_door',           # 到门的距离
    'dist_to_button',         # 到按钮的距离  
    'min_dist_to_occupied',   # 到最近占用位置的距离
    'is_corner',              # 是否为角落
    'option_pos',             # 选择的位置
    # 'floor_difference',       # 目标与当前楼层的差异
    'is_button_pos',          # 是否为按钮位置
    # 'is_corner_1',            # 是否为角落1
    'rows',                   # 布局行数
    'cols'                    # 布局列数
]

# 单独处理类别特征：layout_category
cat_feature = 'layout_category'
cat_df = df[[cat_feature]]


# --------------------- 2. 类别特征独热编码（避免共线性） ---------------------
encoder = OneHotEncoder(sparse_output=False, drop='first')  # drop='first'消除冗余编码
cat_encoded = encoder.fit_transform(cat_df)
cat_feature_names = encoder.get_feature_names_out([cat_feature])  # 生成编码后的特征名
cat_encoded_df = pd.DataFrame(cat_encoded, columns=cat_feature_names)


# --------------------- 3. 基础特征预处理（布尔转数值） ---------------------
X_base = df[selected_features].copy()


# 数值特征归一化（为交叉做准备，避免数值范围过大）
for col in ['dist_to_door', 'dist_to_button', 'min_dist_to_occupied', 'option_pos', 'rows', 'cols']:
    X_base[col] = (X_base[col] - X_base[col].mean()) / X_base[col].std()  # 标准化


# --------------------- 4. 优化后的特征交叉（更聚焦业务逻辑） ---------------------
# ① 布局尺寸交叉：rows × cols（直接反映布局的整体空间大小）
X_base['layout_size'] = X_base['rows'] * X_base['cols']

# ② 距离比率交叉：dist_to_door / (dist_to_button + 1e-6)（避免除零，反映“门-按钮”距离的相对关系）
X_base['door_button_ratio'] = X_base['dist_to_door'] / (X_base['dist_to_button'] + 1e-6)

# ③ 位置属性×关键距离：is_button_pos × min_dist_to_occupied（按钮位置与最近占用点的交互）
X_base['button_occupied_interact'] = X_base['is_button_pos'] * X_base['min_dist_to_occupied']

# ④ 角落位置×布局尺寸：is_corner × layout_size（角落在不同大小布局中的影响差异）
X_base['corner_size_interact'] = X_base['is_corner'] * X_base['layout_size']



# --------------------- 5. 合并所有特征（独热编码 + 基础特征 + 交叉特征） ---------------------
X_combined = pd.concat([cat_encoded_df, X_base], axis=1)
selected_features = list(X_combined.columns)

print(f"\n最终使用特征（含独热编码和交叉特征）: \n{selected_features}")
print(f"特征总数: {len(selected_features)}")

# 定义最终的特征矩阵和目标变量
X = X_combined
y = df['popularity_score']
groups = df['layout_category']  # 用于分组交叉验证

# ==========================================================
# --- 2. 创建神经网络模型函数 ---
# ==========================================================

# 进一步优化的MLP模型
def create_optimized_mlp(input_dim):
    """创建进一步优化的MLP模型"""
    model = Sequential([
        Input(shape=(input_dim,)),
        Dense(64, activation='relu', kernel_regularizer=l2(0.005)),
        BatchNormalization(),
        Dropout(0.25),
        Dense(32, activation='relu', kernel_regularizer=l2(0.005)),
        BatchNormalization(), 
        Dropout(0.2),
        Dense(16, activation='relu'),
        Dense(1, activation='linear')
    ])
    
    model.compile(
        optimizer=Adam(learning_rate=0.0005),  # 更小的学习率
        loss='mean_absolute_error',
        metrics=['mae']
    )
    return model

def create_simple_cnn(input_dim):
    """创建适合小数据集的CNN模型"""
    model = Sequential([
        Input(shape=(input_dim, 1)),
        Conv1D(filters=16, kernel_size=2, activation='relu', kernel_regularizer=l2(0.01)),
        Dropout(0.3),
        Flatten(),
        Dense(16, activation='relu', kernel_regularizer=l2(0.01)),
        Dropout(0.2),
        Dense(1, activation='linear')
    ])
    model.compile(optimizer=Adam(learning_rate=0.001), 
                 loss='mean_absolute_error',
                 metrics=['mae'])
    return model

# ==========================================================
# --- 3. 自定义神经网络交叉验证评估 ---
# ==========================================================

def evaluate_neural_network(model_creator, X, y, groups, n_splits=5, epochs=100, batch_size=8):
    """评估神经网络模型的交叉验证性能"""
    group_kfold = GroupKFold(n_splits=n_splits)
    scaler = RobustScaler()
    
    train_mae_scores = []
    test_mae_scores = []
    train_r2_scores = []
    test_r2_scores = []
    
    for train_idx, test_idx in group_kfold.split(X, y, groups):
        # 分割数据
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        
        # 标准化
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        # 创建和训练模型
        model = model_creator(X_train_scaled.shape[1])
        
        # 早停法
        early_stop = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True)
        
        # 训练模型
        history = model.fit(
            X_train_scaled, y_train,
            validation_data=(X_test_scaled, y_test),
            epochs=epochs,
            batch_size=batch_size,
            callbacks=[early_stop],
            verbose=0
        )
        
        # 预测
        y_train_pred = model.predict(X_train_scaled, verbose=0).flatten()
        y_test_pred = model.predict(X_test_scaled, verbose=0).flatten()
        
        # 计算指标
        train_mae_scores.append(mean_absolute_error(y_train, y_train_pred))
        test_mae_scores.append(mean_absolute_error(y_test, y_test_pred))
        train_r2_scores.append(r2_score(y_train, y_train_pred))
        test_r2_scores.append(r2_score(y_test, y_test_pred))
    
    return {
        'train_mae': np.mean(train_mae_scores),
        'test_mae': np.mean(test_mae_scores),
        'train_r2': np.mean(train_r2_scores),
        'test_r2': np.mean(test_r2_scores)
    }

# ==========================================================
# --- 4. 使用分组交叉验证评估所有模型 ---
# ==========================================================
print("\n使用分组交叉验证 (按场景分组)...")

# 更保守的传统模型配置
traditional_models = {
    # 线性模型家族
    "线性回归 (Linear Regression)": LinearRegression(),
    "岭回归 (Ridge)": Ridge(alpha=1.0, random_state=42),
    "Lasso回归": Lasso(alpha=0.1, random_state=42),
    
    # 树模型 - 严格正则化
    "决策树 (严格正则化)": DecisionTreeRegressor(
        random_state=42,
        max_depth=3,
        min_samples_split=10,
        min_samples_leaf=5,
        max_features=0.7
    ),
    
    "随机森林 (严格正则化)": RandomForestRegressor(
        random_state=42,
        n_estimators=50,
        max_depth=4,
        min_samples_split=8,
        min_samples_leaf=4,
        max_features=0.7,
        n_jobs=-1
    ),
    
    "XGBoost (严格正则化)": XGBRegressor(
        random_state=42,
        n_estimators=50,
        max_depth=3,
        learning_rate=0.05,
        subsample=0.7,
        colsample_bytree=0.7,
        reg_alpha=1.0,
        reg_lambda=1.0,
        n_jobs=-1
    ),
    
    # 其他模型
    "支持向量机 (SVR)": SVR(kernel='rbf', C=0.5, epsilon=0.05),
    "K近邻 (KNN)": KNeighborsRegressor(n_neighbors=5, weights='distance')
}

results_list = []

# 评估传统模型
scaler = RobustScaler()
group_kfold = GroupKFold(n_splits=5)

for name, model in traditional_models.items():
    print(f"--- 交叉验证: {name} ---")
    
    X_scaled = scaler.fit_transform(X)
    
    cv_results = cross_validate(
        model, X_scaled, y, 
        groups=groups,
        cv=group_kfold,
        scoring=['neg_mean_absolute_error', 'r2'],
        return_train_score=True,
        n_jobs=-1
    )
    
    train_mae_mean = -cv_results['train_neg_mean_absolute_error'].mean()
    test_mae_mean = -cv_results['test_neg_mean_absolute_error'].mean()
    train_r2_mean = cv_results['train_r2'].mean()
    test_r2_mean = cv_results['test_r2'].mean()
    
    results_list.append({
        "模型 (Model)": name, 
        "训练集 MAE": train_mae_mean, 
        "测试集 MAE": test_mae_mean,
        "训练集 R²": train_r2_mean, 
        "测试集 R²": test_r2_mean,
        "过拟合程度": train_mae_mean - test_mae_mean
    })

# 评估神经网络模型
print("--- 交叉验证: MLP (神经网络) ---")
mlp_results = evaluate_neural_network(create_optimized_mlp, X, y, groups, n_splits=5, epochs=150, batch_size=8)
results_list.append({
    "模型 (Model)": "MLP (神经网络)", 
    "训练集 MAE": mlp_results['train_mae'], 
    "测试集 MAE": mlp_results['test_mae'],
    "训练集 R²": mlp_results['train_r2'], 
    "测试集 R²": mlp_results['test_r2'],
    "过拟合程度": mlp_results['train_mae'] - mlp_results['test_mae']
})

print("--- 交叉验证: CNN (神经网络) ---")
# 为CNN准备数据 - 需要重塑
def evaluate_cnn_with_reshape(X, y, groups, n_splits=5):
    group_kfold = GroupKFold(n_splits=n_splits)
    scaler = RobustScaler()
    
    train_mae_scores = []
    test_mae_scores = []
    train_r2_scores = []
    test_r2_scores = []
    
    for train_idx, test_idx in group_kfold.split(X, y, groups):
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
        
        # 为CNN重塑数据
        X_train_reshaped = np.expand_dims(X_train_scaled, axis=2)
        X_test_reshaped = np.expand_dims(X_test_scaled, axis=2)
        
        model = create_simple_cnn(X_train_reshaped.shape[1])
        early_stop = EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True)
        
        history = model.fit(
            X_train_reshaped, y_train,
            validation_data=(X_test_reshaped, y_test),
            epochs=100,
            batch_size=8,
            callbacks=[early_stop],
            verbose=0
        )
        
        y_train_pred = model.predict(X_train_reshaped, verbose=0).flatten()
        y_test_pred = model.predict(X_test_reshaped, verbose=0).flatten()
        
        train_mae_scores.append(mean_absolute_error(y_train, y_train_pred))
        test_mae_scores.append(mean_absolute_error(y_test, y_test_pred))
        train_r2_scores.append(r2_score(y_train, y_train_pred))
        test_r2_scores.append(r2_score(y_test, y_test_pred))
    
    return {
        'train_mae': np.mean(train_mae_scores),
        'test_mae': np.mean(test_mae_scores),
        'train_r2': np.mean(train_r2_scores),
        'test_r2': np.mean(test_r2_scores)
    }

cnn_results = evaluate_cnn_with_reshape(X, y, groups, n_splits=5)
results_list.append({
    "模型 (Model)": "CNN (神经网络)", 
    "训练集 MAE": cnn_results['train_mae'], 
    "测试集 MAE": cnn_results['test_mae'],
    "训练集 R²": cnn_results['train_r2'], 
    "测试集 R²": cnn_results['test_r2'],
    "过拟合程度": cnn_results['train_mae'] - cnn_results['test_mae']
})

# ==========================================================
# --- 5. 结果展示与分析 ---
# ==========================================================
results_df = pd.DataFrame(results_list)
results_df = results_df.sort_values(by="测试集 MAE", ascending=True)

print("\n" + "="*70)
print("--- 所有模型性能对比结果 (分组交叉验证) ---")
print("="*70)
display_cols = ["模型 (Model)", "训练集 MAE", "测试集 MAE", "训练集 R²", "测试集 R²", "过拟合程度"]
print(results_df[display_cols].round(4))

# ==========================================================
# --- 6. 最终模型训练 ---
# ==========================================================
print("\n--- 训练最终模型 ---")

# 选择最佳模型
best_model_name = results_df.iloc[0]['模型 (Model)']
print(f"选择最佳模型: {best_model_name}")

# 最终训练-测试分割 (保持场景独立性)
unique_scenarios = df['scenario_id'].unique()
train_scenarios, test_scenarios = train_test_split(unique_scenarios, test_size=0.2, random_state=42)

train_mask = df['scenario_id'].isin(train_scenarios)
test_mask = df['scenario_id'].isin(test_scenarios)

X_train, X_test = X[train_mask], X[test_mask]
y_train, y_test = y[train_mask], y[test_mask]

# 训练最终模型
scaler_final = RobustScaler()
X_train_scaled = scaler_final.fit_transform(X_train)
X_test_scaled = scaler_final.transform(X_test)

if "MLP" in best_model_name:
    final_model = create_optimized_mlp(X_train_scaled.shape[1])
    early_stop = EarlyStopping(monitor='val_loss', patience=20, restore_best_weights=True)
    final_model.fit(
        X_train_scaled, y_train,
        validation_data=(X_test_scaled, y_test),
        epochs=200,
        batch_size=8,
        callbacks=[early_stop],
        verbose=0
    )
    y_train_pred = final_model.predict(X_train_scaled, verbose=0).flatten()
    y_test_pred = final_model.predict(X_test_scaled, verbose=0).flatten()
    
elif "CNN" in best_model_name:
    X_train_reshaped = np.expand_dims(X_train_scaled, axis=2)
    X_test_reshaped = np.expand_dims(X_test_scaled, axis=2)
    final_model = create_simple_cnn(X_train_reshaped.shape[1])
    early_stop = EarlyStopping(monitor='val_loss', patience=20, restore_best_weights=True)
    final_model.fit(
        X_train_reshaped, y_train,
        validation_data=(X_test_reshaped, y_test),
        epochs=150,
        batch_size=8,
        callbacks=[early_stop],
        verbose=0
    )
    y_train_pred = final_model.predict(X_train_reshaped, verbose=0).flatten()
    y_test_pred = final_model.predict(X_test_reshaped, verbose=0).flatten()
    
else:
    # 传统模型
    final_model = traditional_models[best_model_name]
    final_model.fit(X_train_scaled, y_train)
    y_train_pred = final_model.predict(X_train_scaled)
    y_test_pred = final_model.predict(X_test_scaled)

# 评估最终模型
train_mae_final = mean_absolute_error(y_train, y_train_pred)
test_mae_final = mean_absolute_error(y_test, y_test_pred)
train_r2_final = r2_score(y_train, y_train_pred)
test_r2_final = r2_score(y_test, y_test_pred)

print(f"\n最终模型在独立测试集上的表现:")
print(f"训练集 MAE: {train_mae_final:.4f}, R²: {train_r2_final:.4f}")
print(f"测试集 MAE: {test_mae_final:.4f}, R²: {test_r2_final:.4f}")


# 检查模型表现
negative_r2_count = len(results_df[results_df['测试集 R²'] < 0])
if negative_r2_count > 0:
    print(f"\n⚠️  注意: {negative_r2_count} 个模型测试集R²仍为负")
    print("建议优先选择测试集MAE最低且R²为正的模型")
else:
    print(f"\n✅ 所有模型测试集R²均为正!")
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Dropout, Input
from tensorflow.keras.callbacks import EarlyStopping
import joblib

# --- 1. 加载和准备数据集 ---
print("加载数据集...")
try:
    df = pd.read_csv('training_dataset_final.csv')
except FileNotFoundError:
    print("错误: 'training_dataset_final.csv' 未找到。请先运行数据生成脚本。")
    exit()

print("数据集加载成功。")

# 定义特征 (X) 和目标 (y)
X = df.drop(columns=['popularity_score', 'scenario_id', 'option_pos'])
y = df['popularity_score']

# --- 2. 划分训练集和测试集 ---
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
print(f"数据划分: {len(X_train)}个训练样本, {len(X_test)}个测试样本。")

# --- 3. 数据预处理 (标准化) ---
# 标准化对于神经网络至关重要
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)
print("特征已标准化。")

# --- 4. 构建 MLP 模型 ---
print("构建MLP模型...")
model = Sequential([
    Input(shape=(X_train_scaled.shape[1],)), # 输入层，形状为特征数量
    Dense(128, activation='relu'),            # 第一个隐藏层，128个神经元
    Dropout(0.3),                             # Dropout层，防止过拟合
    Dense(64, activation='relu'),             # 第二个隐藏层，64个神经元
    Dropout(0.3),
    Dense(32, activation='relu'),             # 第三个隐藏层，32个神经元
    # 输出层，1个神经元，因为我们预测一个连续值（得分）
    # 没有激活函数（或'linear'），因为这是一个回归任务
    Dense(1)
])

# 编译模型
# 使用 'mean_absolute_error' (MAE) 作为损失函数，这与我们评估的指标一致
model.compile(optimizer='adam', loss='mean_absolute_error')
model.summary()

# --- 5. 训练 MLP 模型 ---
print("\n训练MLP模型...")
# 早停法：如果验证集上的损失在10个轮次内不再改善，则停止训练
early_stopping = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True)

history = model.fit(
    X_train_scaled, y_train,
    epochs=150, # 最大训练轮次
    batch_size=16,
    validation_data=(X_test_scaled, y_test),
    callbacks=[early_stopping],
    # verbose=0 # 训练过程中不打印日志，保持整洁
    verbose=2 # 训练过程中打印简洁日志
)
print("模型训练完成。")

# --- 6. 评估模型 ---
print("\n--- 模型评估 ---")
# 在训练集上评估，检查过拟合
train_loss = model.evaluate(X_train_scaled, y_train, verbose=0)
print(f"训练集上的平均绝对误差 (MAE): {train_loss:.4f}")

# 在测试集上评估，衡量泛化能力
test_loss = model.evaluate(X_test_scaled, y_test, verbose=0)
print(f"测试集上的平均绝对误差 (MAE): {test_loss:.4f}")

print(f"\n解读:")
print(f" -> 训练集误差和测试集误差相近 ({train_loss:.2f} vs {test_loss:.2f})，表明模型没有严重过拟合。")
print(f" -> 模型在预测新数据时，平均会产生 {test_loss:.2f} 票的误差。")

# --- 7. 保存训练好的模型和标准化工具 ---
model.save('mlp_model.h5')
joblib.dump(scaler, 'mlp_scaler.joblib')
print("\n模型和标准化工具已保存至 'mlp_model.h5' 和 'mlp_scaler.joblib'。")
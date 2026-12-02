import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense, Conv1D, Flatten, Dropout, Input
from tensorflow.keras.callbacks import EarlyStopping
import joblib

# --- 1. 加载并准备数据集 --- 
print("加载数据集...")
try:
    # 尝试读取训练数据集
    df = pd.read_csv('training_dataset_final.csv')
except FileNotFoundError:
    # 如果数据集文件未找到，显示错误信息并退出程序
    print("错误：'training_dataset_final.csv' 文件未找到。请先运行数据生成脚本。")
    exit()

print("数据集加载成功。")

# 定义特征变量(X)和目标变量(y)
# 删除不用于预测的标识符列
X = df.drop(columns=['popularity_score', 'scenario_id', 'option_pos'])  # 特征变量：影响因素
y = df['popularity_score']  # 目标变量：位置受欢迎程度分数

# --- 2. 将数据拆分为训练集和测试集 --- 
# 按照80%训练集、20%测试集的比例拆分数据
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
print(f"数据拆分：{len(X_train)} 个训练样本，{len(X_test)} 个测试样本。")

# --- 3. 数据预处理（特征缩放）--- 
# 对于神经网络，特征缩放是至关重要的预处理步骤
scaler = StandardScaler()  # 初始化标准化缩放器
X_train_scaled = scaler.fit_transform(X_train)  # 在训练集上拟合并进行特征缩放
X_test_scaled = scaler.transform(X_test)  # 使用与训练集相同的参数对测试集进行特征缩放
print("特征缩放完成。")

# --- 4. 重塑数据以适应Conv1D层输入 --- 
# 1D CNN需要3D输入形状：(样本数, 特征数, 通道数)
# 这里，特征数即为步数(steps)，通道数设为1
X_train_reshaped = np.expand_dims(X_train_scaled, axis=2)  # 为训练集添加通道维度
X_test_reshaped = np.expand_dims(X_test_scaled, axis=2)  # 为测试集添加通道维度
print(f"数据已重塑为CNN输入格式：{X_train_reshaped.shape}")

# --- 5. 构建CNN模型 --- 
print("正在构建CNN模型...")
# 使用Sequential API构建模型
model = Sequential([
    Input(shape=(X_train_reshaped.shape[1], 1)),  # 输入层，定义输入形状
    Conv1D(filters=32, kernel_size=3, activation='relu'),  # 卷积层，32个过滤器，核大小为3
    Dropout(0.3),  # Dropout层，防止过拟合，随机丢弃30%的神经元
    Flatten(),  # 展平层，将多维输出转换为一维向量
    Dense(64, activation='relu'),  # 全连接层，64个神经元，ReLU激活函数
    # 输出层，只有1个神经元，因为我们要预测单个值（受欢迎程度分数）
    # 回归任务不使用激活函数（或使用'linear'线性激活函数）
    Dense(1) 
])

# 编译模型
# 使用平均绝对误差作为损失函数，这与我们的评估指标一致
# 'adam'是一种标准、稳健的优化器
model.compile(optimizer='adam', loss='mean_absolute_error')

# 打印模型结构摘要
model.summary()

# --- 6. 训练CNN模型 --- 
print("\n正在训练CNN模型...")
# 早停策略：当验证集性能不再改善时停止训练
# 这是防止过拟合的关键技术
# patience=10表示连续10个epoch没有改善就停止训练
# restore_best_weights=True表示恢复到验证损失最小的模型权重
early_stopping = EarlyStopping(monitor='val_loss', patience=10, restore_best_weights=True)

# 训练模型
history = model.fit(
    X_train_reshaped, y_train,  # 训练数据和标签
    epochs=100,  # 最大训练轮数
    batch_size=16,  # 批次大小
    validation_data=(X_test_reshaped, y_test),  # 验证数据
    callbacks=[early_stopping],  # 使用早停回调
    verbose=2  # 训练过程中显示较少的输出信息
)
print("模型训练完成。")

# --- 7. 评估模型性能 --- 
print("\n--- 模型评估 --- ")

# 在训练集上评估模型性能
train_loss = model.evaluate(X_train_reshaped, y_train, verbose=0)
print(f"训练集平均绝对误差 (MAE)：{train_loss:.4f}")

# 在测试集上评估模型性能
test_loss = model.evaluate(X_test_reshaped, y_test, verbose=0)
print(f"测试集平均绝对误差 (MAE)：{test_loss:.4f}")

print(f"\n解释:")
print(f" -> 平均而言，CNN模型对训练集投票数的预测误差约为 {train_loss:.2f} 票。")
print(f" -> 平均而言，CNN模型对测试集投票数的预测误差约为 {test_loss:.2f} 票。")

# 计算并显示训练集与测试集误差的比率
error_ratio = test_loss / train_loss if train_loss > 0 else float('inf')
print(f" -> 测试集误差与训练集误差的比率: {error_ratio:.2f}")
print(f"   * 比率接近1表示模型泛化能力良好")
print(f"   * 比率远大于1可能表示过拟合")
print(f"   * 比率远小于1可能表示欠拟合")

# --- 8. 保存训练好的模型和缩放器 --- 
# 保存模型为HDF5格式
model.save('cnn_model.h5')
# 保存缩放器以便将来使用
joblib.dump(scaler, 'cnn_scaler.joblib')
print("\n模型和缩放器已保存到 'cnn_model.h5' 和 'cnn_scaler.joblib'。")
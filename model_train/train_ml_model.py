import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, r2_score

# 导入所有需要的模型
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor
from sklearn.svm import SVR
from sklearn.neighbors import KNeighborsRegressor

# --- 1. 加载和准备数据集 ---
print("加载数据集...")
try:
    df = pd.read_csv('training_dataset_final.csv')
except FileNotFoundError:
    print("错误: 'training_dataset_final.csv' 未找到。")
    exit()

X = df.drop(columns=['popularity_score', 'scenario_id', 'option_pos'])
y = df['popularity_score']

# 划分训练集和测试集
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# 标准化数据
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)
print("数据准备完成。")

# --- 2. 定义要评估的模型 ---
# 我们在一个字典中定义好所有模型，方便循环处理
models = {
    "线性回归 (Linear Regression)": LinearRegression(),
    "决策树 (Decision Tree)": DecisionTreeRegressor(random_state=42),
    "随机森林 (Random Forest)": RandomForestRegressor(random_state=42),
    "XGBoost": XGBRegressor(random_state=42),
    "支持向量机 (SVR)": SVR(),
    "K近邻 (KNN)": KNeighborsRegressor()
}

# --- 3. 循环训练和评估所有模型 ---
print("\n开始训练和评估六大模型...")
# 创建一个列表来存储每个模型的结果
results_list = []

for name, model in models.items():
    print(f"--- 正在处理: {name} ---")
    
    # 训练模型
    # 注意：线性模型和树模型对数据缩放不敏感，但为了流程统一，我们都使用标准化后的数据
    model.fit(X_train_scaled, y_train)
    
    # 在训练集上进行预测
    y_train_pred = model.predict(X_train_scaled)
    train_mae = mean_absolute_error(y_train, y_train_pred)
    train_r2 = r2_score(y_train, y_train_pred)
    
    # 在测试集上进行预测
    y_test_pred = model.predict(X_test_scaled)
    test_mae = mean_absolute_error(y_test, y_test_pred)
    test_r2 = r2_score(y_test, y_test_pred)
    
    # 将结果存入列表
    results_list.append({
        "模型 (Model)": name,
        "训练集 MAE": train_mae,
        "测试集 MAE": test_mae,
        "训练集 R²": train_r2,
        "测试集 R²": test_r2
    })

# --- 4. 生成并展示最终的对比表格 ---
# 将结果列表转换为一个漂亮的Pandas DataFrame
results_df = pd.DataFrame(results_list)

# 根据最重要的指标“测试集 MAE”进行排序（数值越小越好）
results_df = results_df.sort_values(by="测试集 MAE", ascending=True)

print("\n\n--- 六大模型性能对比结果 ---")
# 使用 .round(4) 让表格更整洁
print(results_df.round(4))

# --- 5. 结论解读 ---
best_model_name = results_df.iloc[0]['模型 (Model)']
best_model_mae = results_df.iloc[0]['测试集 MAE']
baseline_mae = results_df[results_df['模型 (Model)'] == '线性回归 (Linear Regression)']['测试集 MAE'].values[0]

print("\n--- 结论 ---")
print(f"🏆 最佳性能模型: {best_model_name} (测试集平均绝对误差: {best_model_mae:.4f})")
print(f"📏 基准模型 (线性回归) 的测试集MAE为: {baseline_mae:.4f}")
print("💡 建议: 选择'测试集 MAE'最低且'训练集 MAE'与'测试集 MAE'差距较小的模型，以获得最佳的泛化能力。")
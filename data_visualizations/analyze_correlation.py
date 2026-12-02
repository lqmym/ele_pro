import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
import os  # 用于处理文件路径

# 设置中文字体支持
plt.rcParams["font.family"] = ["SimHei", "WenQuanYi Micro Hei", "Heiti TC"]
plt.rcParams["axes.unicode_minus"] = False  # 正确显示负号

def analyze_correlation(csv_path, save_path=None, fig_format='png'):
    """
    对CSV文件中的特征进行相关性分析，输出相关系数矩阵、显示热图并支持保存
    
    参数:
        csv_path: CSV文件的路径
        save_path: 热力图保存路径（如'./results/heatmap'，无需加后缀），默认None不保存
        fig_format: 保存图片格式（支持'png'/'jpg'/'svg'/'pdf'等），默认'png'
    """
    # 1. 读取数据
    try:
        df = pd.read_csv(csv_path)
        print("数据读取成功，前5行预览：")
        print(df.head())
    except FileNotFoundError:
        print(f"错误：未找到文件 {csv_path}，请检查路径是否正确")
        return
    except Exception as e:
        print(f"读取数据时发生错误：{e}")
        return
    
    # 2. 筛选数值型特征
    numeric_df = df.select_dtypes(include=['float64', 'int64'])
    if numeric_df.empty:
        print("警告：数据中没有数值型特征，无法进行相关性分析")
        return
    
    # 3. 计算相关系数矩阵
    corr_matrix = numeric_df.corr(method='pearson')  # 可改为'spearman'
    print("\n特征相关系数矩阵：")
    print(corr_matrix)
    
    # 4. 绘制热图
    plt.figure(figsize=(12, 8))
    sns.heatmap(
        corr_matrix,
        annot=True,
        annot_kws={"size": 8},
        cmap="coolwarm",
        vmin=-1, vmax=1,
        center=0,
        square=True,
        linewidths=0.5
    )
    plt.title("特征相关性热图", fontsize=15)
    plt.tight_layout()  # 自动调整布局，避免标签截断
    
    # 5. 保存热图（如果指定了保存路径）
    if save_path is not None:
        try:
            # 提取保存目录（如'./results/heatmap'的目录是'./results'）
            save_dir = os.path.dirname(save_path)
            # 若目录不存在，自动创建
            if save_dir and not os.path.exists(save_dir):
                os.makedirs(save_dir, exist_ok=True)
                print(f"已自动创建保存目录：{save_dir}")
            
            # 拼接完整路径（含格式）
            full_path = f"{save_path}.{fig_format}"
            # 保存图片（bbox_inches确保完整显示）
            plt.savefig(full_path, dpi=300, bbox_inches='tight')
            print(f"热力图已保存至：{full_path}")
        except Exception as e:
            print(f"保存热力图失败：{e}")
    
    # 显示热图
    plt.show()

# --------------------------
# 使用示例
# --------------------------
if __name__ == "__main__":
    csv_file_path = "training_dataset_merge_new_1102.csv"  # 替换为你的CSV文件路径
    
    # 示例1：仅显示热图，不保存
    # analyze_correlation(csv_file_path)
    
    # 示例2：保存热图到当前目录（格式为png）
    # analyze_correlation(csv_file_path, save_path="correlation_heatmap")
    
    # 示例3：保存到指定目录（自动创建目录），格式为svg（矢量图，适合论文）
    analyze_correlation(
        csv_file_path,
        save_path="./data_visualizations/correlation_heatmap_new_merge_new",  # 路径不含后缀
        fig_format="png"  # 支持png/jpg/svg/pdf等
    )
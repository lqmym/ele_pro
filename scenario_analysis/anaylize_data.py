import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import os

# --- 1. 基本设置 ---
DATASET_CSV = 'training_dataset_merge_new_1102.csv'
OUTPUT_DIR = 'scenario_analysis_merge_new'
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)
    
sns.set_theme(style="whitegrid")
plt.rcParams["font.family"] = ["SimHei", "WenQuanYi Micro Hei", "Heiti TC"]
plt.rcParams["axes.unicode_minus"] = False

# --- 2. 加载数据 ---
print(f"正在加载数据集: {DATASET_CSV}...")
try:
    df = pd.read_csv(DATASET_CSV)
except FileNotFoundError:
    print(f"错误: 文件 '{DATASET_CSV}' 不存在。")
    exit()

# 重命名目标变量
if 'popularity_score' in df.columns:
    df.rename(columns={'popularity_score': 'choice_probability'}, inplace=True)

print("数据集加载成功。")
print(f"布局类别数量: {df['layout_category'].nunique()}")
print(f"场景数量: {df['scenario_id'].nunique()}")

# --- 3. 分析每个场景类型中的最佳位置 ---
print("\n正在分析每个布局类别中的最佳位置...")

# 找出每个场景中的最高和次高概率位置
def find_top_positions(df):
    results = []
    
    for scenario in df['scenario_id'].unique():
        scenario_data = df[df['scenario_id'] == scenario]
        layout_type = scenario_data['layout_category'].iloc[0]
        
        # 按选择概率排序
        sorted_scenario = scenario_data.sort_values('choice_probability', ascending=False)
        
        if len(sorted_scenario) >= 1:
            # 最高概率位置
            top_position = sorted_scenario.iloc[0].copy()
            top_position['rank'] = 1
            top_position['rank_probability'] = top_position['choice_probability']
            results.append(top_position)
            
        if len(sorted_scenario) >= 2:
            # 次高概率位置
            second_position = sorted_scenario.iloc[1].copy()
            second_position['rank'] = 2
            second_position['rank_probability'] = second_position['choice_probability']
            results.append(second_position)
    
    return pd.DataFrame(results)

top_positions_df = find_top_positions(df)

print(f"分析完成: 共找到 {len(top_positions_df)} 个最佳位置 (最高+次高)")

# --- 4. 按布局类别分析最佳位置特征 ---
print("\n正在按布局类别分析最佳位置特征...")

# 为每个布局类别创建分析图表
layout_categories = sorted(df['layout_category'].unique())

for layout in layout_categories:
    print(f"分析布局类别 {layout}...")
    
    # 过滤当前布局的数据
    layout_data = top_positions_df[top_positions_df['layout_category'] == layout]
    
    if len(layout_data) == 0:
        continue
        
    # 创建分析图表
    fig, axes = plt.subplots(2, 3, figsize=(18, 12))
    fig.suptitle(f'布局类别 {layout} - 最佳位置分析', fontsize=16, fontweight='bold')
    
    # 1. 排名分布
    rank_counts = layout_data['rank'].value_counts().sort_index()
    axes[0,0].bar(rank_counts.index, rank_counts.values, color=['gold', 'silver'])
    axes[0,0].set_title('最高 vs 次高位置数量')
    axes[0,0].set_xlabel('排名 (1=最高, 2=次高)')
    axes[0,0].set_ylabel('数量')
    
    # 2. 选择概率分布
    sns.boxplot(data=layout_data, x='rank', y='choice_probability', ax=axes[0,1], 
                palette=['gold', 'silver'])
    axes[0,1].set_title('最佳位置的选择概率分布')
    axes[0,1].set_xlabel('排名')
    axes[0,1].set_ylabel('选择概率')
    
    # 3. 到门的距离分析
    sns.violinplot(data=layout_data, x='rank', y='dist_to_door', ax=axes[0,2],
                  palette=['gold', 'silver'])
    axes[0,2].set_title('最佳位置到门的距离')
    axes[0,2].set_xlabel('排名')
    axes[0,2].set_ylabel('到门的距离')
    
    # 4. 到按钮的距离分析
    sns.violinplot(data=layout_data, x='rank', y='dist_to_button', ax=axes[1,0],
                  palette=['gold', 'silver'])
    axes[1,0].set_title('最佳位置到按钮的距离')
    axes[1,0].set_xlabel('排名')
    axes[1,0].set_ylabel('到按钮的距离')
    
    # 5. 与最近占用位置的距离
    sns.violinplot(data=layout_data, x='rank', y='min_dist_to_occupied', ax=axes[1,1],
                  palette=['gold', 'silver'])
    axes[1,1].set_title('最佳位置与最近占用位置的距离')
    axes[1,1].set_xlabel('排名')
    axes[1,1].set_ylabel('与最近占用位置的距离')
    
    # 6. 角落位置比例
    corner_analysis = layout_data.groupby('rank')['is_corner'].mean()
    axes[1,2].bar(corner_analysis.index, corner_analysis.values, 
                  color=['gold', 'silver'], alpha=0.7)
    axes[1,2].set_title('最佳位置中角落位置的比例')
    axes[1,2].set_xlabel('排名')
    axes[1,2].set_ylabel('角落位置比例')
    axes[1,2].set_ylim(0, 1)
    
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    plt.savefig(os.path.join(OUTPUT_DIR, f'layout_{layout}_analysis.png'), dpi=300, bbox_inches='tight')
    plt.close()

# --- 5. 跨布局类别的比较分析 ---
print("\n正在进行跨布局类别的比较分析...")

# 创建综合比较图表
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle('跨布局类别的最佳位置特征比较', fontsize=16, fontweight='bold')

# 1. 各布局类别的平均选择概率
avg_prob_by_layout = top_positions_df.groupby(['layout_category', 'rank'])['choice_probability'].mean().unstack()
bars1 = avg_prob_by_layout.plot(kind='bar', ax=axes[0,0], color=['gold', 'silver'])
axes[0,0].set_title('各布局类别的平均选择概率')
axes[0,0].set_xlabel('布局类别')
axes[0,0].set_ylabel('平均选择概率')
axes[0,0].legend(['最高概率', '次高概率'])
axes[0,0].tick_params(axis='x', rotation=45)

# 为选择概率图添加数值标签
for container in bars1.containers:
    for bar in container:
        height = bar.get_height()
        if height > 0:  # 只显示大于0的值
            axes[0,0].text(bar.get_x() + bar.get_width()/2., height + 0.01,
                         f'{height:.3f}', 
                         ha='center', va='bottom', fontsize=9)

# 2. 各布局类别的平均到门距离
avg_door_dist = top_positions_df.groupby(['layout_category', 'rank'])['dist_to_door'].mean().unstack()
bars2 = avg_door_dist.plot(kind='bar', ax=axes[0,1], color=['gold', 'silver'])
axes[0,1].set_title('各布局类别的平均到门距离')
axes[0,1].set_xlabel('布局类别')
axes[0,1].set_ylabel('平均到门距离')
axes[0,1].legend(['最高概率', '次高概率'])
axes[0,1].tick_params(axis='x', rotation=45)

# 为到门距离图添加数值标签
for container in bars2.containers:
    for bar in container:
        height = bar.get_height()
        if height > 0:  # 只显示大于0的值
            axes[0,1].text(bar.get_x() + bar.get_width()/2., height + 0.05,
                         f'{height:.2f}', 
                         ha='center', va='bottom', fontsize=9)

# 3. 各布局类别的平均到按钮距离
avg_button_dist = top_positions_df.groupby(['layout_category', 'rank'])['dist_to_button'].mean().unstack()
bars3 = avg_button_dist.plot(kind='bar', ax=axes[1,0], color=['gold', 'silver'])
axes[1,0].set_title('各布局类别的平均到按钮距离')
axes[1,0].set_xlabel('布局类别')
axes[1,0].set_ylabel('平均到按钮距离')
axes[1,0].legend(['最高概率', '次高概率'])
axes[1,0].tick_params(axis='x', rotation=45)

# 为到按钮距离图添加数值标签
for container in bars3.containers:
    for bar in container:
        height = bar.get_height()
        if height > 0:  # 只显示大于0的值
            axes[1,0].text(bar.get_x() + bar.get_width()/2., height + 0.05,
                         f'{height:.2f}', 
                         ha='center', va='bottom', fontsize=9)

# 4. 各布局类别的角落位置比例
corner_ratio = top_positions_df.groupby(['layout_category', 'rank'])['is_corner'].mean().unstack()
bars4 = corner_ratio.plot(kind='bar', ax=axes[1,1], color=['gold', 'silver'])
axes[1,1].set_title('各布局类别的角落位置比例')
axes[1,1].set_xlabel('布局类别')
axes[1,1].set_ylabel('角落位置比例')
axes[1,1].legend(['最高概率', '次高概率'])
axes[1,1].tick_params(axis='x', rotation=45)

# 为角落位置比例图添加数值标签
for container in bars4.containers:
    for bar in container:
        height = bar.get_height()
        if height > 0:  # 只显示大于0的值
            axes[1,1].text(bar.get_x() + bar.get_width()/2., height + 0.01,
                         f'{height:.2f}', 
                         ha='center', va='bottom', fontsize=9)

plt.tight_layout(rect=[0, 0, 1, 0.96])
plt.savefig(os.path.join(OUTPUT_DIR, 'cross_layout_comparison.png'), dpi=300, bbox_inches='tight')
plt.close()

# --- 6. 生成详细分析报告 ---
print("\n正在生成详细分析报告...")

# 为每个布局类别生成统计摘要
layout_summaries = []

for layout in layout_categories:
    layout_data = top_positions_df[top_positions_df['layout_category'] == layout]
    
    if len(layout_data) == 0:
        continue
        
    top_rank1 = layout_data[layout_data['rank'] == 1]
    top_rank2 = layout_data[layout_data['rank'] == 2]
    
    summary = {
        'layout_category': layout,
        'scenario_count': layout_data['scenario_id'].nunique(),
        'avg_prob_rank1': top_rank1['choice_probability'].mean(),
        'avg_prob_rank2': top_rank2['choice_probability'].mean() if len(top_rank2) > 0 else 0,
        'avg_door_dist_rank1': top_rank1['dist_to_door'].mean(),
        'avg_door_dist_rank2': top_rank2['dist_to_door'].mean() if len(top_rank2) > 0 else 0,
        'avg_button_dist_rank1': top_rank1['dist_to_button'].mean(),
        'avg_button_dist_rank2': top_rank2['dist_to_button'].mean() if len(top_rank2) > 0 else 0,
        'corner_ratio_rank1': top_rank1['is_corner'].mean(),
        'corner_ratio_rank2': top_rank2['is_corner'].mean() if len(top_rank2) > 0 else 0,
    }
    
    layout_summaries.append(summary)

summary_df = pd.DataFrame(layout_summaries)

# 保存详细报告
with open(os.path.join(OUTPUT_DIR, 'analysis_report.txt'), 'w', encoding='utf-8') as f:
    f.write("最佳位置分析报告\n")
    f.write("=" * 50 + "\n\n")
    
    f.write("数据集概览:\n")
    f.write(f"- 总场景数: {df['scenario_id'].nunique()}\n")
    f.write(f"- 布局类别数: {len(layout_categories)}\n")
    f.write(f"- 分析的最佳位置数: {len(top_positions_df)}\n\n")
    
    f.write("各布局类别详细分析:\n")
    f.write("=" * 50 + "\n")
    
    for layout in layout_categories:
        layout_summary = summary_df[summary_df['layout_category'] == layout]
        if len(layout_summary) == 0:
            continue
            
        f.write(f"\n布局类别 {layout}:\n")
        f.write(f"- 场景数量: {layout_summary['scenario_count'].iloc[0]}\n")
        f.write(f"- 最高概率位置平均选择概率: {layout_summary['avg_prob_rank1'].iloc[0]:.3f}\n")
        f.write(f"- 次高概率位置平均选择概率: {layout_summary['avg_prob_rank2'].iloc[0]:.3f}\n")
        f.write(f"- 最高概率位置平均到门距离: {layout_summary['avg_door_dist_rank1'].iloc[0]:.3f}\n")
        f.write(f"- 最高概率位置平均到按钮距离: {layout_summary['avg_button_dist_rank1'].iloc[0]:.3f}\n")
        f.write(f"- 最高概率位置中角落位置比例: {layout_summary['corner_ratio_rank1'].iloc[0]:.1%}\n\n")

# --- 7. 最佳位置特征热力图 ---
print("\n正在生成特征热力图...")

# 选择关键特征进行热力图分析
key_features = ['dist_to_door', 'dist_to_button', 'min_dist_to_occupied', 
               'avg_dist_to_occupied', 'is_corner', 'path_length_from_door']

# 为每个布局类别和排名计算特征平均值
heatmap_data = top_positions_df.groupby(['layout_category', 'rank'])[key_features].mean().unstack()

plt.figure(figsize=(14, 10))
sns.heatmap(heatmap_data, annot=True, cmap='YlOrRd', fmt='.3f', 
            cbar_kws={'label': '特征平均值'})
plt.title('各布局类别最佳位置的特征热力图\n(按排名分组)', fontsize=16, fontweight='bold')
plt.xlabel('特征和排名')
plt.ylabel('布局类别')
plt.tight_layout()
plt.savefig(os.path.join(OUTPUT_DIR, 'feature_heatmap.png'), dpi=300, bbox_inches='tight')
plt.close()

print("\n" + "="*50)
print("分析完成!")
print(f"所有图表和报告已保存至: {OUTPUT_DIR}/")
print("="*50)

# 打印关键发现
print("\n关键发现摘要:")
for layout in layout_categories:
    layout_data = top_positions_df[top_positions_df['layout_category'] == layout]
    if len(layout_data) > 0:
        top_pos = layout_data[layout_data['rank'] == 1]
        avg_door_dist = top_pos['dist_to_door'].mean()
        corner_ratio = top_pos['is_corner'].mean()
        
        print(f"布局 {layout}:")
        print(f"  - 最佳位置平均到门距离: {avg_door_dist:.2f}")
        print(f"  - 最佳位置中角落比例: {corner_ratio:.1%}")
        print()


# --- 8. 新增：各布局类型中每个场景的最高和次高概率站位 ---
print("\n正在生成各布局场景的概率分布图...")

# 为每个布局类型创建单独的子图
fig, axes = plt.subplots(2, 3, figsize=(20, 12))
fig.suptitle('各布局类型中每个场景的最高和次高概率站位', fontsize=16, fontweight='bold')
axes = axes.flatten()

# 为每个布局类别绘制图表
for i, layout in enumerate(layout_categories):
    if i >= len(axes):  # 防止超出子图数量
        break
        
    # 获取当前布局的所有场景
    layout_scenarios = df[df['layout_category'] == layout]['scenario_id'].unique()
    
    # 为每个场景找出最高和次高概率
    scenario_data = []
    for scenario in layout_scenarios:
        scenario_df = df[(df['scenario_id'] == scenario) & (df['layout_category'] == layout)]
        sorted_scenario = scenario_df.sort_values('choice_probability', ascending=False)
        
        if len(sorted_scenario) >= 1:
            top_prob = sorted_scenario.iloc[0]['choice_probability']
            top_option = sorted_scenario.iloc[0]['option_pos']
        else:
            top_prob = 0
            top_option = None
            
        if len(sorted_scenario) >= 2:
            second_prob = sorted_scenario.iloc[1]['choice_probability']
            second_option = sorted_scenario.iloc[1]['option_pos']
        else:
            second_prob = 0
            second_option = None
            
        scenario_data.append({
            'scenario': scenario,
            'top_prob': top_prob,
            'top_option': top_option,
            'second_prob': second_prob,
            'second_option': second_option
        })
    
    # 转换为DataFrame
    scenario_df = pd.DataFrame(scenario_data)
    
    # 按场景ID排序以便更好的可视化
    scenario_df = scenario_df.sort_values('scenario')
    
    # 绘制条形图
    x_pos = np.arange(len(scenario_df))
    bar_width = 0.35
    
    # 最高概率条形
    bars1 = axes[i].bar(x_pos - bar_width/2, scenario_df['top_prob'], 
                bar_width, label='最高概率', color='gold', alpha=0.8)
    
    # 次高概率条形
    bars2 = axes[i].bar(x_pos + bar_width/2, scenario_df['second_prob'], 
                bar_width, label='次高概率', color='silver', alpha=0.8)
    
    # 添加数值标签和位置编号
    for j, (top_val, second_val, top_opt, second_opt) in enumerate(zip(
        scenario_df['top_prob'], scenario_df['second_prob'], 
        scenario_df['top_option'], scenario_df['second_option'])):
        
        # 最高概率柱子的标签
        if top_val > 0:
            # 概率值
            axes[i].text(j - bar_width/2, top_val + 0.01, f'{top_val:.2f}', 
                        ha='center', va='bottom', fontsize=8)
            # 位置编号 - 放在柱子内部中间位置
            axes[i].text(j - bar_width/2, top_val/2, f'Pos {int(top_opt)}', 
                        ha='center', va='center', fontsize=9, fontweight='bold', color='black')
        
        # 次高概率柱子的标签
        if second_val > 0:
            # 概率值
            axes[i].text(j + bar_width/2, second_val + 0.01, f'{second_val:.2f}', 
                        ha='center', va='bottom', fontsize=8)
            # 位置编号 - 放在柱子内部中间位置
            axes[i].text(j + bar_width/2, second_val/2, f'Pos {int(second_opt)}', 
                        ha='center', va='center', fontsize=9, fontweight='bold', color='black')
    
    axes[i].set_title(f'布局类别 {layout}', fontsize=12, fontweight='bold')
    axes[i].set_xlabel('场景')
    axes[i].set_ylabel('选择概率')
    axes[i].set_xticks(x_pos)
    axes[i].set_xticklabels([f'S{idx+1}' for idx in range(len(scenario_df))], rotation=45)
    axes[i].set_ylim(0, max(scenario_df['top_prob'].max() * 1.2, 0.5))
    axes[i].legend()
    axes[i].grid(True, alpha=0.3)

plt.tight_layout(rect=[0, 0, 1, 0.96])
plt.savefig(os.path.join(OUTPUT_DIR, 'scenario_probability_comparison.png'), dpi=300, bbox_inches='tight')
plt.close()

# --- 9. 新增：各布局类型中最高概率站位的特征分布 ---
print("\n正在生成最高概率站位的特征分布图...")

# 创建特征分布图
fig, axes = plt.subplots(3, 2, figsize=(16, 18))
fig.suptitle('各布局类型中最高概率站位的特征分布', fontsize=16, fontweight='bold')
axes = axes.flatten()

# 只分析最高概率站位
top_only_df = top_positions_df[top_positions_df['rank'] == 1]

# 1. 到门的距离分布
sns.violinplot(data=top_only_df, x='layout_category', y='dist_to_door', ax=axes[0])
axes[0].set_title('最高概率站位到门的距离分布')
axes[0].set_xlabel('布局类别')
axes[0].set_ylabel('到门的距离')

# 2. 到按钮的距离分布
sns.violinplot(data=top_only_df, x='layout_category', y='dist_to_button', ax=axes[1])
axes[1].set_title('最高概率站位到按钮的距离分布')
axes[1].set_xlabel('布局类别')
axes[1].set_ylabel('到按钮的距离')

# 3. 与最近占用位置的距离分布
sns.violinplot(data=top_only_df, x='layout_category', y='min_dist_to_occupied', ax=axes[2])
axes[2].set_title('最高概率站位与最近占用位置的距离分布')
axes[2].set_xlabel('布局类别')
axes[2].set_ylabel('与最近占用位置的距离')

# 4. 路径长度分布
sns.violinplot(data=top_only_df, x='layout_category', y='path_length_from_door', ax=axes[3])
axes[3].set_title('最高概率站位从门的路径长度分布')
axes[3].set_xlabel('布局类别')
axes[3].set_ylabel('路径长度')

# 5. 角落位置比例
corner_by_layout = top_only_df.groupby('layout_category')['is_corner'].mean()
axes[4].bar(corner_by_layout.index, corner_by_layout.values, color='lightblue', alpha=0.7)
axes[4].set_title('各布局类型中最高概率站位为角落的比例')
axes[4].set_xlabel('布局类别')
axes[4].set_ylabel('角落位置比例')
axes[4].set_ylim(0, 1)

# 6. 选择概率分布
sns.violinplot(data=top_only_df, x='layout_category', y='choice_probability', ax=axes[5])
axes[5].set_title('最高概率站位的选择概率分布')
axes[5].set_xlabel('布局类别')
axes[5].set_ylabel('选择概率')

plt.tight_layout(rect=[0, 0, 1, 0.96])
plt.savefig(os.path.join(OUTPUT_DIR, 'top_position_features.png'), dpi=300, bbox_inches='tight')
plt.close()

# --- 10. 新增：各布局类型中最佳位置的位置编号分析 ---
print("\n正在生成最佳位置的位置编号分析图...")

# 分析每个布局类型中最高和次高概率的位置编号分布
fig, axes = plt.subplots(2, 3, figsize=(18, 12))
fig.suptitle('各布局类型中最佳位置的位置编号分布', fontsize=16, fontweight='bold')
axes = axes.flatten()

for i, layout in enumerate(layout_categories):
    if i >= len(axes):
        break
        
    # 获取当前布局的最佳位置数据
    layout_data = top_positions_df[top_positions_df['layout_category'] == layout]
    
    # 统计每个位置编号出现的频率
    top_option_counts = layout_data[layout_data['rank'] == 1]['option_pos'].value_counts()
    second_option_counts = layout_data[layout_data['rank'] == 2]['option_pos'].value_counts()
    
    # 合并两个排名的数据
    all_options = sorted(set(top_option_counts.index) | set(second_option_counts.index))
    
    # 准备绘图数据
    top_counts = [top_option_counts.get(opt, 0) for opt in all_options]
    second_counts = [second_option_counts.get(opt, 0) for opt in all_options]
    
    # 绘制堆叠条形图
    x_pos = np.arange(len(all_options))
    bars1 = axes[i].bar(x_pos, top_counts, label='最高概率', color='gold', alpha=0.8)
    bars2 = axes[i].bar(x_pos, second_counts, bottom=top_counts, label='次高概率', color='silver', alpha=0.8)
    
    # 添加数值标签
    for j, (top_count, second_count) in enumerate(zip(top_counts, second_counts)):
        total = top_count + second_count
        if total > 0:
            axes[i].text(j, total + 0.1, str(total), ha='center', va='bottom', fontsize=9)
    
    axes[i].set_title(f'布局类别 {layout}', fontsize=12, fontweight='bold')
    axes[i].set_xlabel('位置编号')
    axes[i].set_ylabel('出现次数')
    axes[i].set_xticks(x_pos)
    axes[i].set_xticklabels([f'Pos {int(opt)}' for opt in all_options])
    axes[i].legend()
    axes[i].grid(True, alpha=0.3)

plt.tight_layout(rect=[0, 0, 1, 0.96])
plt.savefig(os.path.join(OUTPUT_DIR, 'position_number_analysis.png'), dpi=300, bbox_inches='tight')
plt.close()

print("\n" + "="*60)
print("所有分析完成!")
print(f"新增图表:")
print(f"- scenario_probability_comparison.png: 各布局场景的概率分布 (含位置编号)")
print(f"- top_position_features.png: 最高概率站位的特征分布")
print(f"- position_number_analysis.png: 最佳位置的位置编号分布")
print(f"所有图表和报告已保存至: {OUTPUT_DIR}/")
print("="*60)

# 更新分析报告
with open(os.path.join(OUTPUT_DIR, 'analysis_report.txt'), 'a', encoding='utf-8') as f:
    f.write("\n\n新增分析:\n")
    f.write("=" * 50 + "\n")
    f.write("1. 各布局类型中每个场景的最高和次高概率站位对比图 (含位置编号)\n")
    f.write("2. 最高概率站位的特征分布分析\n")
    f.write("3. 最佳位置的位置编号分布分析\n")
    f.write("\n关键洞察:\n")
    
    # 添加关键洞察
    for layout in layout_categories:
        layout_top = top_only_df[top_only_df['layout_category'] == layout]
        if len(layout_top) > 0:
            avg_door_dist = layout_top['dist_to_door'].mean()
            avg_button_dist = layout_top['dist_to_button'].mean()
            corner_ratio = layout_top['is_corner'].mean()
            avg_prob = layout_top['choice_probability'].mean()
            
            # 找出最常出现的位置编号
            top_positions = layout_top['option_pos'].value_counts().head(3)
            common_positions = ", ".join([f"Pos {int(pos)}" for pos in top_positions.index])
            
            f.write(f"\n布局 {layout}:\n")
            f.write(f"  - 最高概率站位平均选择概率: {avg_prob:.3f}\n")
            f.write(f"  - 平均到门距离: {avg_door_dist:.3f}\n")
            f.write(f"  - 平均到按钮距离: {avg_button_dist:.3f}\n")
            f.write(f"  - 角落位置比例: {corner_ratio:.1%}\n")
            f.write(f"  - 最常见的最佳位置: {common_positions}\n")
            
            # 添加一些洞察性描述
            if avg_door_dist < 1.0:
                f.write(f"  - 洞察: 用户偏好靠近门的位置\n")
            if corner_ratio > 0.5:
                f.write(f"  - 洞察: 用户偏好角落位置\n")
            if avg_button_dist < 1.0:
                f.write(f"  - 洞察: 用户偏好靠近按钮的位置\n")
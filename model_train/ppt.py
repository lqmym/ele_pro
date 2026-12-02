from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor
import os

def create_robot_elevator_ppt():
    # 创建演示文稿
    prs = Presentation()
    
    # 第1页：封面页
    slide_layout = prs.slide_layouts[0]  # 标题幻灯片布局
    slide = prs.slides.add_slide(slide_layout)
    title = slide.shapes.title
    subtitle = slide.placeholders[1]
    
    title.text = "机器人乘坐电梯的站位选择研究"
    subtitle.text = "基于人类行为偏好的启发式模型设计与验证\n研究团队：人工智能实验室\n日期：2024年1月"
    
    # 第2页：研究背景与意义
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "研究背景与意义"
    content.text = ("• 电梯是狭小短暂的社交空间\n"
                   "• 机器人需贴近人类习惯以更好融入社会\n"
                   "• 人类站位选择的核心影响因素：\n"
                   "  - 社交规范\n"
                   "  - 个人空间意识\n"
                   "  - 避免眼神接触\n"
                   "• 研究必要性：提升机器人社会适应性")
    
    # 第3页：研究目标
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "研究目标"
    content.text = ("• 探索不同电梯场景下人类站位选择偏好\n"
                   "• 分析人类站位决策的关键依据\n"
                   "• 建立数学模型描述站位选择行为\n"
                   "• 为服务型机器人提供智能决策算法\n"
                   "• 提升机器人在共享空间的社会接受度")
    
    # 第4页：数据收集与预处理
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "数据收集与预处理"
    content.text = ("数据来源：\n"
                   "• 76个电梯站位场景问卷调查\n"
                   "• 111份有效问卷\n"
                   "• 378条站位选择数据\n\n"
                   "特征处理流程：\n"
                   "• 原始特征：近20条\n"
                   "• 相关性分析筛选：11种关键特征\n"
                   "• 最终模型训练：7种核心特征")
    
    # 第5页：实验设计
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "实验设计"
    content.text = ("验证方案：\n"
                   "• 数据规模：10%/20%/50%/100%\n"
                   "• 验证方法：5折交叉验证（取平均值）\n\n"
                   "评价指标（6项）：\n"
                   "• 准确率 (Accuracy)\n"
                   "• 召回率 (Recall)\n"
                   "• F1分数 (F1-Score)\n"
                   "• 平衡准确率 (Balanced Accuracy)\n"
                   "• AUC值\n"
                   "• MCC系数 (Matthews Correlation Coefficient)")
    
    # 第6页：实验结果与分析（核心页）- 使用标题和内容布局
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "实验结果与分析"
    
    # 清除默认内容，我们将手动添加表格
    text_frame = content.text_frame
    text_frame.clear()
    
    # 添加表格说明
    p = text_frame.paragraphs[0]
    p.text = "公式模型在不同数据规模下的性能指标："
    p.font.size = Pt(14)
    
    # 创建表格
    rows, cols = 5, 7
    left, top, width, height = Inches(0.5), Inches(2), Inches(12), Inches(2)
    table_shape = slide.shapes.add_table(rows, cols, left, top, width, height)
    table = table_shape.table
    
    # 设置表头
    headers = ['数据规模', '准确率', '召回率', 'F1分数', '平衡准确率', 'AUC', 'MCC']
    for i, header in enumerate(headers):
        cell = table.cell(0, i)
        cell.text = header
        cell.text_frame.paragraphs[0].font.bold = True
        cell.text_frame.paragraphs[0].font.color.rgb = RGBColor(255, 255, 255)
        # 设置表头背景色
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor(59, 89, 152)
    
    # 添加数据行
    data_rows = [
        ['10%', '0.883', '0.700', '0.700', '0.813', '0.841', '0.627'],
        ['20%', '0.895', '0.733', '0.733', '0.833', '0.832', '0.667'],
        ['50%', '0.906', '0.767', '0.767', '0.853', '0.802', '0.701'],
        ['100%', '0.910', '0.767', '0.767', '0.857', '0.781', '0.721']
    ]
    
    for row_idx, row_data in enumerate(data_rows, 1):
        for col_idx, value in enumerate(row_data):
            cell = table.cell(row_idx, col_idx)
            cell.text = value
            # 突出显示关键数据
            if col_idx == 1 and (row_idx == 1 or row_idx == 4):  # 准确率列，第1行和第4行
                paragraph = cell.text_frame.paragraphs[0]
                paragraph.font.bold = True
                paragraph.font.color.rgb = RGBColor(220, 20, 60)
    
    # 添加分析文本
    left, top, width, height = Inches(0.5), Inches(4.5), Inches(12), Inches(2)
    textbox = slide.shapes.add_textbox(left, top, width, height)
    text_frame = textbox.text_frame
    text_frame.word_wrap = True
    
    p = text_frame.paragraphs[0]
    p.text = "关键结论："
    p.font.bold = True
    p.font.size = Pt(14)
    
    p = text_frame.add_paragraph()
    p.text = "• 公式模型在小样本（10%数据）下准确率达0.883，显著优于XGBoost、TabTransformer等机器学习模型"
    p.level = 0
    p.font.size = Pt(12)
    
    p = text_frame.add_paragraph()
    p.text = "• 模型性能稳定，数据扩展性好"
    p.level = 0
    p.font.size = Pt(12)
    
    p = text_frame.add_paragraph()
    p.text = "• AUC虽随数据量增加略有下降，但仍维持高位"
    p.level = 0
    p.font.size = Pt(12)
    
    p = text_frame.add_paragraph()
    p.text = "• 小数据场景优势明显，实用价值突出"
    p.level = 0
    p.font.size = Pt(12)
    
    # 第7页：模型优势与价值
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "模型优势与价值"
    content.text = ("核心优势：\n"
                   "• 不依赖大量训练数据\n"
                   "• 启发式规则适配实际应用场景\n"
                   "• 在小样本情况下表现优异\n\n"
                   "实用价值：\n"
                   "• 适用于数据稀缺的实际应用场景\n"
                   "• 为服务型机器人提供实时决策支持\n"
                   "• 提升机器人在社交空间的行为自然度\n"
                   "• 降低机器人部署的数据需求成本")
    
    # 第8页：总结与展望
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "总结与展望"
    content.text = ("研究成果总结：\n"
                   "• 成功建立基于人类行为偏好的启发式模型\n"
                   "• 验证了模型在小数据场景下的优越性能\n"
                   "• 提供了机器人电梯站位的智能决策方案\n\n"
                   "未来展望：\n"
                   "• 拓展模型到更多社交场景应用\n"
                   "• 结合深度学习进一步提升模型精度\n"
                   "• 在实际机器人系统中部署验证\n"
                   "• 研究跨文化背景下的行为差异")
    
    # 第9页：致谢页
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    content = slide.placeholders[1]
    
    title.text = "致谢"
    content.text = ("感谢所有参与问卷调查的志愿者\n"
                   "感谢研究团队成员的辛勤工作\n"
                   "感谢项目资助方的支持\n\n"
                   "联系方式：ai-lab@university.edu\n"
                   "项目网站：https://research.ai-lab.edu/elevator")
    
    # 保存PPT
    output_path = '机器人电梯站位选择研究.pptx'
    prs.save(output_path)
    print(f"PPT已成功生成：{os.path.abspath(output_path)}")
    return output_path

if __name__ == "__main__":
    try:
        create_robot_elevator_ppt()
        print("PPT生成完成！")
    except Exception as e:
        print(f"生成PPT时出错：{e}")
        import traceback
        traceback.print_exc()
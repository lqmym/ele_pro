# 电梯机器人统一决策模型文献库

该目录服务于论文的 `Related Work`、创新定位、方法设计依据与实验评价设计。检索截止日期为 **2026-09-18**。

## 建议先读

1. [RELATED_WORKS_ANNOTATED_REVIEW.md](RELATED_WORKS_ANNOTATED_REVIEW.md)：分类综述、逐篇贡献、与本文差异、可直接改写的 Related Work 草稿，以及创新声明边界。
2. [metadata/paper_catalog.csv](metadata/paper_catalog.csv)：37 条核心文献记录及全文获取状态。
3. [references.bib](references.bib)：可直接引入 LaTeX 的 BibTeX 文献库。

## 分类

- `01_elevator_dispatch_waiting/`：电梯群控、等待时间、容量和交通仿真。
- `02_robot_elevator_operation/`：按钮操作、门状态、登梯、语音互动和求助。
- `03_cabin_position_hri/`：轿厢站位、个人空间、隐私和电梯 HRI。
- `04_queue_choice_behavior/`：队列选择、步行距离和排队机器人。
- `05_social_navigation_evaluation/`：社会导航成本、学习方法、基准和评价规范。
- `06_multiattribute_decision_theory/`：加性多属性价值模型、效用独立性及三项加权和的理论边界。
- `07_evaluation_learning/`：NDCG、随机森林、梯度提升和学习排序等评价与学习基线原始文献。
- `08_social_navigation_foundations/`：人本导航综述、示范学习、深度强化学习以及面向排队规范的社会代价学习。

## 文件状态

- `downloaded_verified`：本地 PDF 已核验文件类型与首页题名。
- `metadata_only_*`：已核验出版信息，但由于付费墙、反爬或不存在合法开放版本，未把网页伪装成 PDF 保存。
- `metadata/excluded_false_matches/`：检索中隔离的错误匹配或反爬网页，不属于可引用全文。
- `metadata/incomplete_downloads/`：不完整下载，仅用于记录失败，不应引用。

当前正文分类目录包含 **26 篇已核验 PDF**。新增的 8 篇文献均已转换为同名 Markdown，论文正文只在阅读这些 Markdown 全文后加入相应引用。最新版、最直接但未发现合法开放 PDF 的论文，仍以 DOI/出版社页面记录在目录与 BibTeX 中，避免因为“无法下载”而从 Related Work 中遗漏。

## 论文定位一句话

本文不是首次研究机器人乘梯或轿厢站位；更可靠的创新定位是：在不接入电梯调度系统的条件下，将厅外多门选梯与轿厢内站位统一为具有共享无量纲响应结构的候选排序问题，并以效率和人因指标进行跨阶段验证。

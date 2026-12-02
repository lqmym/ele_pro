# 电梯排队选梯与轿厢站位统一模型：Related Work 与创新定位

> 检索截止：2026-09-18。本文档面向论文写作，区分“已下载并核验的全文”和“仅核验元数据/摘要的文献”。本地共收录 44 条核心文献记录，其中正文分类目录的 26 篇 PDF 已检查文件类型；新增文献均已转换为 Markdown 并在阅读全文后用于正文。完整状态见 [paper_catalog.csv](metadata/paper_catalog.csv)，BibTeX 见 [references.bib](references.bib)。

### 检索与纳入方法

检索围绕五组主题展开：电梯群控与等待估计、机器人自主乘梯、电梯厅/轿厢的位置选择与 HRI、队列选择行为，以及社会导航成本和评价。优先核对 DOI、出版社、会议论文集、作者机构主页或开放预印本；纳入与本文方法、实验假设、比较策略或人因评价至少一项直接相关的论文。正文优先引用同行评议成果，尚未正式发表的工作论文单独标明版本状态。只有能够取得合法开放全文且首页题名与目标记录一致的文件才放入正文分类目录；付费墙或反爬不影响其进入 Related Work，但状态明确标为 `metadata_only_*`。

## 1. 结论先行

当前工作不宜宣称“首次研究机器人乘梯”“首次选择轿厢站位”或“首次考虑电梯中的社会距离”。这些子问题已有直接工作：Kang 等较早在轿厢占用栅格上计算机器人停止位置；Robal 等用真实智慧电梯数据研究乘客站位；Shiomi 等专门研究机器人站位与语音提示；Racca 等研究厅外等待位置；Taketaka 与 Gonsalves 研究拥挤轿厢中的目标位置选择。[^kang2007] [^robal2022] [^shiomi2025] [^racca2025] [^taketaka2026]

更稳妥、也更有价值的创新定位是：

1. **跨阶段统一决策表示**：把厅外三门选梯和轿厢内站位两个通常分开研究的阶段，表示为相同的候选排序问题，并共用“移动—局部占用—动态情境”三类无量纲响应结构。
2. **面向无接口部署的选梯模型**：只使用机器人可见的门距、队列人数、显示楼层和方向，不依赖调度器、轿厢按钮、未来停靠、实时载重或其他乘客目的楼层。传统电梯群控研究通常拥有显著更多的系统状态。[^nikovski2003] [^ramalingam2017]
3. **非线性占用压力的跨场景映射**：排队人数与最近人距离先映射为压力比，再统一通过饱和函数处理；统一的是响应规律和决策语义，不是假装两种物理量相同。
4. **端到端且兼顾效率与人因的验证**：厅外以到达目标楼层耗时、尾部耗时和社会暴露验证，站位以问卷排序、NDCG、Top-1 和成对准确率验证，并做完整消融与跨网格测试。社会导航评价研究明确建议同时覆盖效率、安全、舒适、可理解性和情境响应，而不能只报告路径长度或成功率。[^francis2025] [^pirk2022]

在本次检索范围内，尚未发现一篇论文同时完成“多门选梯 + 轿厢站位”，并用同一组归一化响应结构贯穿两个阶段。因此，论文可使用“**据我们检索所知，现有研究大多分别处理电梯调度、机器人乘梯操作、厅外等待行为或轿厢站位；本文提出一个连接候梯与乘梯阶段的统一候选成本框架**”这一有限范围表述。不要写成未经系统综述证明的绝对“世界首次”。

## 2. 本文模型在文献图谱中的位置

当前模型为

$$
J_s(c)=\sum_{k=1}^{3}w_k^s\phi_k^s(c),
\qquad c_s^*=\arg\min_{c\in\mathcal C_s}J_s(c),
\qquad s\in\{Q,P\},
$$

并使用三种统一响应结构：

$$
\phi_1^s(c)=\frac{d_s(c)}{d_{s,\max}},
\qquad
\phi_2^s(c)=\frac{\rho_s(c)}{1+\rho_s(c)},
\qquad
\phi_3^s(c)=\frac{\delta_s(c)+I_s(c)}{2}.
$$

文献可被放到下列关系中：

| 研究线 | 通常解决的问题 | 与本文的关系 |
|---|---|---|
| 电梯群控与等待建模 | 控制器如何分配轿厢、最小化全体等待 | 给排队仿真和第三项提供理论背景，但信息条件强于本文 |
| 机器人乘梯操作 | 按钮识别、进出轿厢、门状态、求助 | 解决“如何完成乘梯动作”，通常不同时决定三门选梯与社会站位 |
| 站位与电梯 HRI | 人站在哪里、机器人如何站/提示 | 直接支撑站位场景，也限定了“首次站位”的声明 |
| 队列选择与排队行为 | 最短队列是否最优、步行距离与队列的耦合 | 支撑第一、第二项同时存在及最短队列基线的局限 |
| 社会导航与评价 | 个人空间、社会成本、学习式代价、评价协议 | 支撑非线性社交成本、问卷指标和多维评价 |

## 3. 最直接的相关工作与差异

| 文献 | 已有贡献 | 与本文最关键的差异 |
|---|---|---|
| Kang et al. (2007) | 识别按钮、楼层和方向；建立轿厢占用栅格，用距离变换选停止点并规划最短路径。[^kang2007] | 关注单个已知电梯内的几何可达位置，没有厅外多门选择、问卷偏好或统一跨阶段模型。 |
| Gallo et al. (2022, 2023) | 基于自然观察、bodystorming、在线研究和 Wizard-of-Oz 实验比较 human-like 与 machine-like 电梯行为；指出机器人与人类在优先权、近体距离和共享空间上的规范不同。[^gallo2022] [^gallo2023] | 主要贡献是行为设计与接受度，不是可计算的三门选梯成本或站位排序公式。 |
| Robal et al. (2022, 2025) | 用深度相机记录真实乘客坐标，提出可迁移的轿厢分区模型；发现单人和多人时偏好不同，拥挤时更受可用空间影响。[^robal2022] [^robal2025] | 是行为分析而非机器人决策；结果反而提示“固定偏好角落”过于简单，需要占用和人流情境项。 |
| Shiomi et al. (2025) | 先收集乘客站位偏好，再设计机器人站位，并研究机器人/电梯语音提示对印象的影响。[^shiomi2025] | 已直接研究机器人站位，本文的差异必须落在统一跨阶段成本、无接口选梯、非线性压力和泛化验证上。 |
| Racca et al. (2025) | 用程序化场景和 125 个专家标注样本学习机器人在电梯厅的社会可接受等待位置，并用社会规范特征图改善泛化。[^racca2025] | 选择的是“门外哪里等待”，不是“三扇门选哪一扇”；使用学习式目标选择，不处理轿厢站位与选梯统一。 |
| Taketaka & Gonsalves (2026) | 把拥挤电梯登梯建模为目标位置选择，组合 Directional Attention Map 与 Rear Safety Filter，报告仿真和实机成功率提升。[^taketaka2026] | 是当前最接近的轿厢目标选择工作，但没有厅外选梯、候梯队列成本、问卷权重或跨两个阶段的共同响应结构。 |
| Nikovski & Brand (2003) | 用嵌入连续相空间的离散 Markov 链和动态规划精确计算期望等待，并在大量群控设置中优于代理准则。[^nikovski2003] | 它是电梯控制器内部的群调度，不是站在厅外、只能看到显示屏和队列的机器人决策。 |

因此，本文真正的对照轴不是“我们的局部公式比拥有完整系统状态的调度器更聪明”，而是“**在无法访问调度接口的现实约束下，能否用低成本可见信息形成一致、可解释、跨阶段的决策方法**”。

## 4. 分类文献注释

### 4.1 电梯群控、等待估计与仿真

1. **Nikovski & Brand (2003), Decision-Theoretic Group Elevator Scheduling**  
   创新：用离散状态 Markov 链与动态规划对未来情形求期望，直接最小化乘客期望等待，而非使用完成既有任务等代理指标；报告在大量建筑与客流配置上的优势。[^nikovski2003]  
   用途：Related Work 中说明“精确 ETA/最优调度需要内部系统状态与概率模型”，从而界定本文单帧第三项只是可部署情境成本。  
   本地全文：[PDF](01_elevator_dispatch_waiting/2003_Nikovski_Brand_Decision_Theoretic_Scheduling.pdf)

2. **Ramalingam, Raghunathan & Nikovski (2017), Submodular Function Maximization for Group Elevator Scheduling**  
   创新：把厅呼分配写成带拟阵约束的次模函数最大化，用一元/二元项表示单个及成对分配的等待影响，并给出贪心近似保证。[^ramalingam2017]  
   用途：说明群控中的“成本项”以系统级等待为对象；本文成本则是单个机器人在有限观测下的候选选择。  
   本地全文：[PDF](01_elevator_dispatch_waiting/2017_Ramalingam_Submodular_Elevator_Scheduling.pdf)

3. **Feng & Redner (2021), When Will an Elevator Arrive?**  
   创新：建立极简事件模型，分析等待时间分布、候梯人数以及多梯在高到达率下的同步/拥堵转变，并用事件仿真验证。[^feng2021]  
   用途：支撑容量、批量服务、到达率和高负荷非线性；也说明“最近楼层”不能等同于真实到达时间。  
   本地全文：[PDF](01_elevator_dispatch_waiting/2021_Feng_Redner_When_Will_an_Elevator_Arrive.pdf)

4. **Crites & Barto (1998), Elevator Group Control Using Multiple Reinforcement Learning Agents**  
   创新：每部电梯由一个强化学习 agent 控制，在随机、部分可观测且多 agent 相互影响的群控问题上学习策略，并在仿真中超过当时的启发式方法。[^crites1998]  
   用途：作为学习式群控代表；与本文的差异是它控制电梯并从系统状态学习，本文不控制电梯。

5. **Siikonen (1993) 与 Hakonen & Siikonen (2008)**  
   主要内容：系统化描述电梯动力学、乘客生成、呼叫分配、预热期与统计重复；指出间隔、等待时间和负载之间不存在简单的一一对应，高负荷结果强烈依赖分配算法与客流模式。[^siikonen1993] [^hakonen2008]  
   用途：用于论文仿真参数与验证方法章节，尤其是多随机种子、预热/初态偏差、分层负载和真实乘客转移时间。

### 4.2 机器人乘梯、登梯与求助

1. **Klingbeil et al. (2010), Autonomous Operation of Novel Elevators for Robot Navigation**  
   创新：结合视觉检测、OCR 与面板布局上下文，识别未知电梯按钮并实机按键；在 60 多部电梯、150 张图像和 14 次实机试验中验证。[^klingbeil2010]  
   关系：解决“如何操作陌生电梯”，不解决多门选择和社会站位。  
   本地全文：[PDF](02_robot_elevator_operation/2010_Klingbeil_Autonomous_Operation_Novel_Elevators.pdf)

2. **Ma et al. (2022), RL-Based Voice Interaction to Clear Path**  
   创新：在拥挤电梯入口把“语音请求让路”作为强化学习动作，与 ORCA 等无主动沟通策略比较，提升登梯成功与奖励。[^ma2022]  
   关系：强调拥挤入口不是纯几何问题；可作为本文未来加入显式沟通动作的依据。  
   本地全文：[PDF](02_robot_elevator_operation/2022_Ma_RL_Voice_Clear_Path_Elevator.pdf)

3. **Arlt et al. (2025), A Humanoid Robot Asks Humans for Help to Navigate Elevators**  
   创新：根据实时可操作空间，在自主操作与向人求助之间反应式切换；组合多种导航成本，并用 LiDAR 在有人进出时判断门状态，在仿真和 ARMAR-7 实机上验证。[^arlt2025]  
   关系：证明电梯任务需要阶段化行为树和社会可操作空间；本文可作为其上游候选选择模块。  
   本地全文：[PDF](02_robot_elevator_operation/2025_Arlt_Humanoid_Asks_Humans_for_Help.pdf)

4. **Adachi & Kakio (2025), Human-Facility Interaction**  
   创新：让电梯设施用语音和灯光向乘客解释机器人候梯/登梯状态；酒店场景 31 人实验显示语音改善对电梯和机器人的印象并降低感知等待，灯光效果有限且可能增加感知等待。[^adachi2025]  
   关系：说明客观耗时之外还应报告感知等待、可理解性和安全感。  
   本地全文：[PDF](02_robot_elevator_operation/2025_Adachi_Human_Facility_Interaction_Elevators.pdf)

5. **Kim (2023)**  
   创新：为大型多层建筑中的机器人构造路径跟随与避碰控制，支持一部或多部电梯的建筑级导航。[^kim2023]  
   关系：是跨楼层运动控制基线，但不处理社会选梯偏好。

6. **Racca et al. (2025) 与 Taketaka & Gonsalves (2026)**  
   主要内容：前者学习厅外社会可接受等待位置；后者选择拥挤轿厢内部目标点。两者分别覆盖本文两个阶段附近的“位置选择”问题，是写 Related Work 时必须正面讨论的最新论文。[^racca2025] [^taketaka2026]

### 4.3 轿厢站位、个人空间与电梯 HRI

1. **Robal et al. (2022)**  
   创新：在真实智慧电梯中用深度相机跟踪乘客，建立分区式位置分析与行为评估方法；展示站位偏好、重复使用和移动模式依赖运行情境。[^robal2022]  
   关系：为站位项提供真实行为依据，也提示应区分单人、多人与后续人流。  
   本地全文：[PDF](03_cabin_position_hri/2022_Robal_In_Cabin_Behaviour.pdf)

2. **Robal & Reinsalu (2025)**  
   创新：把分区模型推广为可按轿厢尺寸构建的通用模型；在其 220 cm × 110 cm 轿厢中得到九个分析区域，并比较真实位置、显式偏好、重复站位、运动路径与隐私感受。[^robal2025]  
   关系：它与本文“不能只适配 3×3”的目标高度相关，但其九区是分析模型，本文网格是机器人候选决策空间。

3. **Shiomi, Kakio & Miyashita (2025), Designing Standing Position and Voice Cues**  
   创新：基于乘客偏好数据设计机器人站位，再操纵电梯/机器人语音提示；发现一方发声可改善对另一方的印象，但双方交替发声未产生额外收益。[^shiomi2025]  
   关系：是最直接的站位 HRI 前作。本文不能以“提出机器人站位”作为创新，只能强调跨阶段统一成本、候选泛化和可解释项。  
   本地全文：[PDF](03_cabin_position_hri/2025_Shiomi_Standing_Position_and_Voice_Cues.pdf)

4. **Mumm & Mutlu (2011), Human-Robot Proxemics**  
   创新：以受控实验研究人与机器人之间的物理距离、注视和心理距离，说明人机近体行为受机器人行为与心理亲近程度共同影响。[^mumm2011]  
   关系：支持最近人距离是合理特征，但也提醒单一各向同性距离不能覆盖注视、朝向和关系。  
   本地全文：[PDF](03_cabin_position_hri/2011_Mumm_Mutlu_Human_Robot_Proxemics.pdf)

5. **Diefenbach et al. (2024/2025), Civil Inattention**  
   创新：用质性研究和电梯视频实验讨论陌生人在公共遭遇中的“礼貌性忽视”，并操纵轿厢距离，连接接近程度、隐私、安全、自治等心理需要。[^diefenbach2025]  
   关系：说明“社交舒适”不只是碰撞距离，也包括目光、隐私与被关注感；可用于解释本文第二项是近体压力代理而非完整舒适模型。  
   本地全文：[PDF](03_cabin_position_hri/2024_Diefenbach_Civil_Inattention_Elevator_Distance.pdf)

6. **Shiomi et al. (2025), Waiting Times and Stress**  
   创新：在接近真实的电梯使用条件中联合记录客观等待、感知等待与压力，研究三者差异。[^shiomiwait2025]  
   关系：支撑后续真人实验增加感知等待与压力，而不是只以仿真总耗时作为 HRI 结论。

### 4.4 队列选择、步行距离与排队机器人

1. **Whitt (1986; 2014 回顾)**  
   创新：构造反例说明“总选最短队列”在一般服务时间分布下并非始终最优；回顾文进一步强调低信息条件、服务能力和已服务时间会改变选择。[^whitt1986]  
   关系：直接支持把最短队列作为基线而非理论最优；也解释本文为什么必须保留电梯楼层/方向情境。  
   本地回顾：[PDF](04_queue_choice_behavior/2014_Whitt_Retrospective_Which_Queue_to_Join.pdf)

2. **Yanagisawa et al. (2013), Walking-Distance Introduced Queueing Model**  
   创新：把队首到服务窗口的步行延迟加入多窗口队列模型，并用仿真、理论和真人排队实验比较单队列与并行队列；某些高到达率/长步行条件下传统结论会反转。[^yanagisawa2013]  
   关系：这是本文“门距 + 队列人数不能只留一个”的重要理论依据，但其研究的是队列组织，不是电梯方向兼容。

3. **Nakauchi & Simmons (2000), A Social Robot That Stands in Line**  
   创新：用立体视觉识别人及朝向，以实测个人空间判断队尾、加入队列并随队前进；在真实咖啡队列中展示社会排队机器人。[^nakauchi2000]  
   关系：说明机器人排队需要社会空间而非仅最短路径。本文选择电梯门后仍需一个队尾加入与跟随控制层。

4. **Bergamo, Allon & Moon (2026 working paper)**  
   创新：在保持人数等条件不变时考察队列几何外观对 join-or-balk 决策的影响，指出可见人数并非人的唯一线索。  
   关系：支持未来把队列形状、遮挡和空间占用加入第二项；该文目前为工作论文，引用时应标明版本状态。[^bergamo2026]

### 4.5 社会导航成本建模与评价

1. **Helbing & Molnar (1995), Social Force Model**  
   创新：用期望速度驱动、人与人/边界排斥及吸引项描述行人运动，形成非线性耦合动力学。[^helbing1995]  
   关系：是动态人流和排斥成本的基础，但不应把其连续动力学直接等同于本文离散候选评分。  
   本地全文：[PDF](05_social_navigation_evaluation/1995_Helbing_Molnar_Social_Force_Model.pdf)

2. **Lu, Allan & Smart (2013); Lu, Hershberger & Smart (2014)**  
   创新：前者分析高斯近体代价图难以调参和多代价相互作用的问题；后者以语义分层的 costmap 替代单体代价图，改善上下文扩展和模块分离。[^lu2013] [^lu2014]  
   关系：与本文加权成本结构最接近的通用方法背景；也提醒权重正值并不自动证明每项必要，必须用消融和独立数据验证。

3. **Kretzschmar et al. (2016), Socially Compliant Navigation via IRL**  
   创新：用逆强化学习从人类轨迹/遥操作示范中学习特征权重和轨迹分布，兼顾离散绕行选择与连续轨迹差异。[^kretzschmar2016]  
   关系：是手工权重公式的重要学习式对比；本文优势是低数据、透明和易部署，劣势是表达能力有限。  
   本地全文：[PDF](05_social_navigation_evaluation/2016_Kretzschmar_Socially_Compliant_IRL.pdf)

4. **Mavrogiannis et al. (2023), Core Challenges Survey**  
   创新：把社会导航难点组织为规划、行为设计和评价三类，指出预测与规划耦合、社会规范上下文依赖以及评价不一致等核心问题。[^mavrogiannis2023]  
   关系：可作为 Related Work 总述和局限性来源。  
   本地全文：[PDF](05_social_navigation_evaluation/2023_Mavrogiannis_Core_Challenges_Survey.pdf)

5. **SocNavBench (Biswas et al.)**  
   创新：提供基于真实行人数据的社会导航仿真场景和一组可解释指标，使不同方法能在相同框架下比较。[^socnavbench]  
   关系：支持本文固定场景、同初态重置、多指标和策略间配对比较。  
   本地全文：[PDF](05_social_navigation_evaluation/2021_Biswas_SocNavBench.pdf)

6. **Pirk et al. (2022), Validation Protocol**  
   创新：定义可复现实景交互场景，并用经历交互的参与者现场问卷评价社会合规性；强调仅靠外部观察者或仿真指标可能漏掉关键体验。[^pirk2022]  
   关系：强力支持站位问卷，但也意味着最终需要让真人实际经历机器人候梯/乘梯，而不仅是静态问卷。  
   本地全文：[PDF](05_social_navigation_evaluation/2022_Pirk_Protocol_Validating_Social_Navigation.pdf)

7. **Francis et al. (2025), Principles and Guidelines**  
   创新：提出社会导航应覆盖安全、舒适、可理解性、礼貌、社会能力、agent 理解、主动性和情境响应，并给出场景、指标、数据集和仿真器的评价建议。[^francis2025]  
   关系：可据此组织本文实验指标，不应只用平均耗时或准确率。  
   本地全文：[PDF](05_social_navigation_evaluation/2025_Francis_Principles_Evaluating_Social_Navigation.pdf)

## 5. 可直接改写进论文的 Related Work 草稿

### 5.1 Elevator scheduling and waiting

电梯群控研究通常把轿厢分配视为随机动态优化问题。Crites 和 Barto 以多智能体强化学习优化群控策略，Nikovski 和 Brand 则通过 Markov 链与动态规划计算未来情形下的期望等待时间，Ramalingam 等进一步把群梯分配建模为带拟阵约束的次模优化问题。上述方法主要面向具有轿厢状态、呼叫与任务信息的电梯控制器。与之不同，本文不控制电梯，也不假设可访问调度接口，而是研究机器人在电梯厅中仅依据可见门距、队列人数、楼层显示和方向显示进行个体选梯的问题。[^crites1998] [^nikovski2003] [^ramalingam2017]

电梯交通仿真研究表明，轿厢到达间隔、乘客等待、客流模式和呼叫分配之间不存在简单的一一关系；容量限制和高到达率还会引起同步与拥堵等非线性现象。[^siikonen1993] [^feng2021] 因而，本文不把单帧楼层与方向成本解释为精确 ETA，而将其作为无接口条件下的可观察情境代理，并通过独立事件仿真评价最终耗时。

### 5.2 Robot navigation and interaction around elevators

机器人乘梯研究已覆盖按钮识别与操作、门状态判断、进出轿厢、拥挤入口避障以及向人求助。Kang 等在轿厢占用图上计算目标位置与最短路径；Klingbeil 等面向未知电梯面板完成视觉识别与实机按键；Ma 等把语音让路作为强化学习动作；Arlt 等则根据实时可操作空间在自主操作和人类协助之间切换。[^kang2007] [^klingbeil2010] [^ma2022] [^arlt2025] 这些工作主要解决机器人如何完成乘梯动作，而非如何在多个电梯门之间做有限信息选择并与轿厢站位共享同一决策表示。

### 5.3 Social behavior and position selection in elevator spaces

电梯是高密度、短时且具有明确进出流线的社会空间。Gallo 等通过自然观察和用户研究发现，人们对机器人的优先权和近体行为期待并不完全等同于人与人规范；Robal 等从真实智慧电梯数据中发现，乘客站位随单人/多人情境变化；Shiomi 等进一步依据人类偏好设计机器人站位与语音提示。[^gallo2022] [^robal2022] [^shiomi2025] 最新工作还分别研究了厅外社会可接受等待位置和拥挤轿厢内部目标位置选择。[^racca2025] [^taketaka2026] 本文不主张首次研究电梯站位，其差异在于把门外选梯与门内站位共同表述为候选成本最小化，并在两个阶段复用相同的归一化响应结构。

### 5.4 Queue choice, proxemics, and evaluation

排队理论表明，最短队列在一般服务时间条件下并非总是最优，步行距离还会改变多服务窗口的队列组织效果。[^whitt1986] [^yanagisawa2013] 社会导航则从个人空间、社会力、学习式代价和语义 costmap 等角度把效率与人因约束共同纳入规划。[^helbing1995] [^mumm2011] [^kretzschmar2016] 基于这些工作，本文将排队人数和最近人距离转换为非线性局部占用压力，而不是使用线性人数或硬阈值。评价方面，本文遵循社会导航基准对可复现同初态场景、多维指标和现场问卷的建议，在客观效率之外报告社会暴露与人类偏好排序。[^socnavbench] [^pirk2022] [^francis2025]

## 6. 推荐的创新表述

### 6.1 可以写

> 本文提出一种面向服务机器人的跨阶段电梯决策框架，将厅外多门选梯与轿厢内站位统一为无量纲候选成本最小化问题。两个阶段共享移动、局部占用压力和动态情境冲突三类响应结构，同时允许各场景以可观察量进行实例化并学习不同权重。

> 与依赖电梯调度状态的群控方法不同，厅外模型仅使用机器人在公共空间可感知的信息；与单独研究等待位置或轿厢目标点的工作不同，本文关注候梯到乘梯的连续决策表示与端到端验证。

### 6.2 不建议写

- “首次提出机器人电梯站位选择”——Kang、Shiomi、Taketaka 等已经覆盖。
- “首次研究机器人在电梯外等待”——Gallo 与 Racca 等已有直接工作。
- “第三项预测电梯到达时间”——当前公式只有单帧楼层与方向代理，没有未来停靠或精确 ETA。
- “三项都被证明必要”——应严格按独立消融置信区间陈述；排队移动项或某些站位项若不显著，就只能称为结构保留或在受控子场景有作用。
- “统一公式意味着两场景物理过程相同”——统一的是候选决策结构、成本方向和响应函数，不是底层物理变量。

## 7. 对后续实验和论文结构的建议

1. **补充直接竞争基线**：站位侧尽量复现方向注意图/人流导向目标选择；厅外若数据允许，加入学习式等待位置或社会规范特征基线。若不能复现，应在 Related Work 中定性比较而不虚构数值。
2. **把“无接口”做成显式实验轴**：分别报告公开可见策略、内部状态策略和全知 oracle，避免把不可部署下界当成公平基线。
3. **加入人因外部验证**：让参与者实际经历机器人选择门、排队、进梯和站位；评价舒适、安全、礼貌、可理解性、干扰度、感知等待和总体偏好。
4. **验证文化与布局泛化**：左右通行、单/双侧开门、轿厢纵横比、按钮位置和高峰方向都会影响站位规律。现有真实数据来自特定建筑和文化，不应直接视为普遍常数。
5. **明确统一层级**：论文方法图中应把“共享响应算子”与“场景特定观测映射”分成两层。这能避免审稿人认为只是用符号掩盖不同展开式。

## 8. 本地文献目录说明

- `01_elevator_dispatch_waiting/`：电梯调度、等待分布、容量与仿真。
- `02_robot_elevator_operation/`：按钮操作、进出轿厢、语音互动、求助与设施互动。
- `03_cabin_position_hri/`：站位、人机近体距离、隐私和电梯内行为。
- `04_queue_choice_behavior/`：队列选择与低信息排队。
- `05_social_navigation_evaluation/`：社会成本、学习式导航、基准与评价协议。
- `06_multiattribute_decision_theory/`：加性多属性价值理论。
- `07_evaluation_learning/`：NDCG 与本文学习基线的原始方法文献。
- `08_social_navigation_foundations/`：人本导航、学习式社会导航与排队社会代价。
- `metadata/paper_catalog.csv`：44 条文献的全文/元数据状态。
- `references.bib`：可直接用于 LaTeX 的 BibTeX。

`metadata/excluded_false_matches/` 中保存了检索过程中隔离的错误匹配或反爬网页，不属于文献库正文，不应引用。

## Sources

[^kang2007]: J.-G. Kang, S.-Y. An, and S.-Y. Oh, “Navigation strategy for the service robot in the elevator environment,” ICCAS 2007. [IEEE record](https://doi.org/10.1109/ICCAS.2007.4407062).
[^robal2022]: T. Robal et al., “A Study into Elevator Passenger In-Cabin Behaviour on a Smart-Elevator Platform,” 2022. [Open-access article](https://doi.org/10.22364/bjmc.2022.10.4.05).
[^robal2025]: T. Robal and U. Reinsalu, “How Do You Ride an Elevator?,” 2025. [Springer open-access chapter](https://doi.org/10.1007/978-3-031-75887-4_10).
[^shiomi2025]: M. Shiomi, M. Kakio, and T. Miyashita, “Designing standing position and voice cues for a robot riding in a social elevator,” 2025. [Publisher page](https://doi.org/10.1080/01691864.2025.2508782).
[^racca2025]: M. Racca et al., “Robots Waiting for the Elevator: Integrating Social Norms in a Low-Data Regime Goal Selection Problem,” RO-MAN 2025. [NAVER LABS summary](https://europe.naverlabs.com/research/publications/robots-waiting-for-the-elevator/).
[^taketaka2026]: A. Taketaka and T. Gonsalves, “Goal Position Selection Method for Autonomous Delivery Robots in Crowded Elevator Environments,” 2026. [Open article page](https://doi.org/10.3233/ATDE260647).
[^nikovski2003]: D. Nikovski and M. Brand, “Decision-Theoretic Group Elevator Scheduling,” ICAPS 2003. [AAAI paper page](https://aaai.org/papers/icaps-03-014-decision-theoretic-group-elevator-scheduling/).
[^ramalingam2017]: S. Ramalingam, A. U. Raghunathan, and D. Nikovski, “Submodular Function Maximization for Group Elevator Scheduling,” ICAPS 2017. [AAAI article](https://doi.org/10.1609/icaps.v27i1.13799).
[^francis2025]: A. Francis et al., “Principles and Guidelines for Evaluating Social Robot Navigation Algorithms,” 2025. [ACM DOI](https://doi.org/10.1145/3700599).
[^pirk2022]: S. Pirk et al., “A Protocol for Validating Social Navigation Policies,” 2022. [Google Research page](https://research.google/pubs/a-protocol-for-validating-social-navigation-policies/).
[^feng2021]: Z. Feng and S. Redner, “When will an elevator arrive?,” 2021. [Journal DOI](https://doi.org/10.1088/1742-5468/abf7b6).
[^crites1998]: R. H. Crites and A. G. Barto, “Elevator Group Control Using Multiple Reinforcement Learning Agents,” 1998. [Springer DOI](https://doi.org/10.1023/A:1007518724497).
[^siikonen1993]: M.-L. Siikonen, “Elevator Traffic Simulation,” 1993. [SAGE DOI](https://doi.org/10.1177/003754979306100409).
[^hakonen2008]: H. Hakonen and M.-L. Siikonen, “Elevator Traffic Simulation Procedure,” 2008. [CTBUH record/PDF](https://global.ctbuh.org/resources/papers/download/399-elevator-traffic-simulation-procedure.pdf).
[^klingbeil2010]: E. Klingbeil et al., “Autonomous Operation of Novel Elevators for Robot Navigation,” ICRA 2010. [IEEE DOI](https://doi.org/10.1109/ROBOT.2010.5509466).
[^ma2022]: W. Ma et al., “Reinforcement Learning based Voice Interaction to Clear Path for Robots in Elevator Environment,” 2022. [arXiv](https://arxiv.org/abs/2203.09844).
[^arlt2025]: N. Arlt et al., “A Humanoid Robot Asks Humans for Help to Navigate Elevators,” 2025. [IEEE record](https://doi.org/10.1109/Humanoids65713.2025.11203138).
[^adachi2025]: M. Adachi and M. Kakio, “Human-facility interaction improving people’s understanding of service robots and elevators,” 2025. [Frontiers article](https://doi.org/10.3389/frobt.2025.1681187).
[^kim2023]: J. Kim, “Path-Following and Collision-Avoidance Controls of a Robot in a Large Building with One or More Elevators,” 2023. [MDPI DOI](https://doi.org/10.3390/app13179691).
[^gallo2022]: D. Gallo et al., “Exploring Machine-like Behaviors for Socially Acceptable Robot Navigation in Elevators,” HRI 2022. [NAVER LABS summary](https://europe.naverlabs.com/research/publications/exploring-machine-like-behaviors-for-socially-acceptable-robot-navigation-in-elevators/).
[^gallo2023]: D. Gallo et al., “Investigating the Integration of Human-Like and Machine-Like Robot Behaviors in a Shared Elevator Scenario,” HRI 2023. [ACM DOI](https://doi.org/10.1145/3568162.3576974).
[^mumm2011]: J. Mumm and B. Mutlu, “Human-Robot Proxemics,” HRI 2011. [ACM DOI](https://doi.org/10.1145/1957656.1957786).
[^diefenbach2025]: S. Diefenbach et al., “Psychological needs related to civil inattention,” 2025. [Wiley DOI](https://doi.org/10.1111/bjso.12828).
[^shiomiwait2025]: M. Shiomi et al., “How long is too long? Examining waiting times and stress in human-elevator interaction,” 2025. [PeerJ article](https://doi.org/10.7717/peerj.19913).
[^whitt1986]: W. Whitt, “Deciding Which Queue to Join: Some Counterexamples,” 1986. [INFORMS DOI](https://doi.org/10.1287/opre.34.1.55).
[^yanagisawa2013]: D. Yanagisawa et al., “Walking-distance introduced queueing model for pedestrian queueing system,” 2013. [Elsevier DOI](https://doi.org/10.1016/j.trc.2013.04.008).
[^nakauchi2000]: Y. Nakauchi and R. Simmons, “A social robot that stands in line,” IROS 2000. [IEEE DOI](https://doi.org/10.1109/IROS.2000.894631).
[^helbing1995]: D. Helbing and P. Molnar, “Social Force Model for Pedestrian Dynamics,” 1995. [APS DOI](https://doi.org/10.1103/PhysRevE.51.4282).
[^lu2013]: D. V. Lu, D. B. Allan, and W. D. Smart, “Tuning Cost Functions for Social Navigation,” 2013. [Springer DOI](https://doi.org/10.1007/978-3-319-02675-6_44).
[^lu2014]: D. V. Lu, D. Hershberger, and W. D. Smart, “Layered Costmaps for Context-Sensitive Navigation,” 2014. [IEEE DOI](https://doi.org/10.1109/IROS.2014.6942636).
[^kretzschmar2016]: H. Kretzschmar et al., “Socially Compliant Mobile Robot Navigation via Inverse Reinforcement Learning,” 2016. [SAGE DOI](https://doi.org/10.1177/0278364915619772).
[^mavrogiannis2023]: C. Mavrogiannis et al., “Core Challenges of Social Robot Navigation: A Survey,” 2023. [ACM DOI](https://doi.org/10.1145/3583741).
[^socnavbench]: A. Biswas et al., “SocNavBench,” 2021. [ACM DOI](https://doi.org/10.1145/3476413).
[^bergamo2026]: P. Bergamo, G. Allon, and K. Moon, “The Queue Is in the Eye of the Beholder: An Empirical Study of Join-or-Balk Decisions,” working paper, 2026. [SSRN record](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7039040).

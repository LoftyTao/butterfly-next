# 建模与核验方法

核对一条速度曲线时，先确认采样位置、参考解和求解时施加的边界条件。以[平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)为例，入口已经给定抛物线。在入口附近看到相同的曲线，只能说明边界被正确读入。更有用的检查是沿程观察剖面能否保持，同时核对维持这股流动所需的压力梯度。

## 从画布输入推到可核对的量

在 `BF Inlet` 上读出截面平均速度 $\bar U$，从上下壁面间距得到通道全高 $H$。令 $p$ 表示以 Pa 计的压力，运动压力为 $p/\rho$。对两壁静止、无滑移的充分发展层流，速度分布和运动压力梯度满足

$$u_x(y)=6\bar U\frac{y}{H}\left(1-\frac{y}{H}\right),\qquad -\frac{\mathrm d(p/\rho)}{\mathrm dx}=\frac{12\nu\bar U}{H^2}.$$

代入 $\bar U=0.20\ \mathrm{m/s}$、$H=0.40\ \mathrm m$ 和运动黏度 $\nu=0.001\ \mathrm{m^2/s}$，中线速度应为 `0.30 m/s`，运动压力沿流向每米降低 `0.015 m²/s²`。两项预测对通道高度的依赖不同。保持平均速度并将通道高度减半时，中线速度不变，压力梯度的绝对值增至四倍。修改画布时还要同步调整 `BF Velocity Profile` 的多项式系数。

### 先看边界，再看离散后的形状

搭建模型时先关闭求解开关，在 `BF Visualize by BC` 中辨认入口、出口与固壁。局部画布图里的命名参数代表上游已有的数据。遇到只显示名称的几何容器，可用相邻的拓扑图对照边线位置、朝向和分组，再沿连线追到 `BF Model`。

建网后，将 `case_dir` 接入 `BF Check Mesh` 与 `BF Load Mesh`。前者报告网格质量，后者用来检查离散后仍有哪些边界。对狭缝、口部和薄层，优先看局部截面与补丁面数。例如[动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)早期网格通过了质量检查，口部却只有四个面。这样的网格可以施加总流量，近场射流的形状仍需通过加密对照来判断。

### 用同一位置和同一单位比较

平行板案例沿高度划分 `41` 层计算单元，中间一层的中心恰好位于 $y=H/2$，数值为 `0.299911 m/s`。后处理切片沿高度只分 `20` 行，离中线最近的两个面心在 `0.19 m` 和 `0.21 m`。代入解析式，两处速度均为 `0.29925 m/s`。即使采样完全准确，探针列表中的最大值也会低于中线值。

因此，比较速度剖面时应把解析式算在每一个探针坐标上。比较压降时，先确认结果为运动压力还是以 Pa 表示的压力。若两端流量已相等而剖面仍有偏差，可分两次检查。先固定计算网格，只改变探针位置和密度。再固定采样坐标，重新加密计算网格。这样可以分辨偏差来自取样还是流场离散。

## 从求解记录判断结果能回答什么

稳态计算要查明停机原因。若因达到迭代上限而停止，可从最近一次写出的流场定位回流和高梯度区，并核对写盘步与停机步是否相同。若要引用压降或排污效率，还需检查方程残差、边界收支与目标量在后续迭代中是否稳定。

瞬态计算有三种不同的时间尺度。物理周期决定要模拟多久，求解步长决定方程推进的分辨率，写盘间隔决定事后能看到哪些时刻。[圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)每步记录升力，可以用连续的升力峰值测周期。[动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)若每秒保存一次流场，五秒内只能看到五个不同相位。减小求解步长而保持写盘间隔不变，回放帧数不会增加。

### 先约定控制体和通量方向

以房间空气为控制体，令 $\phi_f$ 为边界面 $f$ 上沿流体域外法向为正的质量流率。对同一个开口，把所有进流面和出流面分开累加，得到两个非负量

$$\dot m_{\mathrm{in}}=\sum_f\max(-\phi_f,0),\qquad \dot m_{\mathrm{out}}=\sum_f\max(\phi_f,0).$$

[单侧开窗](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)时，两者可能都很大且彼此接近。差值很小只表示该窗净流量小。核对整个房间时，还要计入其余开口和口部，在无体积质量源的条件下检查 $\mathrm dM/\mathrm dt=\dot m_{\mathrm{in}}-\dot m_{\mathrm{out}}$。房间升温并通过开口排气时，室内空气质量 $M$ 可能减少，应把同一时间段内的通量积分与质量变化相比较。

对于 CO₂，还要按各面的质量分数加权，并检查边界扩散通量。风扇回流在设备两端交换室内空气，统计室外新风量时应单独列出。[空调](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)和[风扇](Case-Carbonfly-09-Fan-Recirc-Transient.md)案例都对照了送回风的温度、浓度与质量流率。

## Carbonfly 的求解方案与结果判读

将 `BF Carbonfly Properties` 输出的模型接入 `BF Run Carbonfly`，把 `report` 接到文本面板。先设 `_write = True`、`run_ = False`，核对报告中的目录、求解方案与人体网格设置。确认后将 `run_` 设为 `True` 进入交互监控，或设为 `2` 静默求解。旧画布若缺少 `_numerics_` 和 `_manikin_mesh_`，可从工具栏重新放置组件并恢复连线。

对照不同方案时，用 `_folder_` 分别指定新目录，从相同初场开始。更改人体加密等级后打开 `_run_mesh_` 重新划网。求解完成后，先看 `report` 的达标步数或停机信息，再从 `case_dir` 核对实际保存的时刻。

### 瞬态计算如何判断每步收敛

`BF Carbonfly Properties` 的 `_sim_mode_` 决定房间流场是否随时间推进，`BF Carbonfly Manikin` 的 `_transient_` 决定口部是否按周期换向。研究房间稀释时可在瞬态流场中使用恒定呼气。研究吸气阶段的回吸量时，还要打开正弦呼吸。

在 OpenFOAM Foundation 13 中，`_numerics_` 留空时，瞬态多组分模型若启用质量分数换算、`RNGkEpsilon` 和每步求解的 P1 辐射，且动态窗未施加非零风压或总压，组件会选择 `transient-v13`。其余多组分模型使用 `standard`。

`transient-v13` 的目标最大库朗数上限为 0.5，初始步长和后续时间步上限均不超过 0.005 秒。带空调或风扇回流送风时，上限降至 0.001 秒。模型指定的更小值仍然有效。`_write_int_` 决定保存流场的间隔。检查呼吸换向时，写盘间隔应足以分辨一个周期内的变化。

逐步检查要求每个时间步都有 PIMPLE 外校正收敛记录。检查器在最后一轮外校正内，分别读取三个速度分量、`p_rgh`、`h`、`CO2`、`k`、`epsilon` 和 `G` 第一次线性求解的初始残差，要求全部低于 `1e-5`。同轮后续压力修正可能得到更小的残差。只看最后一次修正或最后一个时间步会遗漏中途的超限。

使用 `transient-v13` 时，`ok` 表示求解进程是否成功。报告出现警告时，应核对达标步数和终止时刻。若呼吸换向前后出现压力振荡，可按[动态呼吸案例](Case-Carbonfly-05-Dynamic-Respiration.md)选择 `transient-robust`。使用原生壁面函数时，还可选 `transient-damped` 对照强松弛的效果。这两种方案在完整运行时要求每步达标且到达目标终点。手动停机后应按实际写盘时刻选取结果。

### 稳态计算如何判断停机

稳态的 `_end_time_` 表示迭代上限。常规方案 `standard` 的残差目标为 `1e-5`。到达上限时，即使有可显示的切片，也应确认求解器是否因收敛而停机。

[无室内排放的单一送风房间](Case-Carbonfly-01b-Mech-Vent-Steady.md)可选 `steady-excess`。该方案从第一步开始就求解相对于送风的质量分数差 `CO2Excess`。停机步各受检分量的初始残差与原组分方程的不平衡比 `CO2 physical L1 defect / supply` 均须低于 `1e-5`。后处理仍读取完整的 `CO2` 场。

有呼气源的[机械通风](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)、[双分区窗](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)和 [Honeybee 联算](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)可选 `steady-staged`。将 `_delta_t_` 设为 `1`，`_end_time_` 设为整数。求解器先用一阶迎风建立初场，达到 `1e-4` 后继续求解组分和焓输运方程，此时改用高阶离散格式。两个阶段共用迭代上限。报告中的预热结束步标记格式切换，最终还需确认收敛停机且停机步各受检分量的初始残差均低于 `1e-5`。

`transient-robust`、`steady-staged` 和 `steady-excess` 需要预先[构建 Carbonfly 可选库](../packages/butterfly-solvers/README.md)。安装后仍由 `_numerics_` 选择方案。比较不同方案时还应核对网格、送回风与呼吸通量，以及实际关注位置的浓度。残差达标只说明离散方程满足了指定的迭代判据。

## 从已保存的流场取样

将 `BF Post Probe Grid` 的 `probe_cloud` 接到 `BF Probe Series`，把求解完成的 `solution` 或算例目录接到 `_case_dir`。默认的 `times_` 选取已保存的正时刻，初始场 `0` 单独处理。用同一索引分别从 `results` 和 `times` 选取结果和时刻。稳态算例的目录编号表示迭代进度。

若只改变图例或评价指标，沿用选中的单帧结果即可。移动测点或剖面后，重新运行采样组件。需要分析两个已保存时刻之间的呼吸换向时，现有流场无法补出中间帧，需调整写盘间隔后再求解。

[监测点](Case-Carbonfly-07-Postprocessing-Points.md)保留输入顺序，[切片](Case-Carbonfly-08-Postprocessing-Heatmap.md)保留每个面心的索引。落在固体内或域外的位置留空。统计分级比例时只计有效点，注明截面位置和有效点数。若关心整间房的平均浓度，应回到三维单元按体积加权。若关心排出的污染物，则应在出口按流量加权。

## 怎样比较两次计算

先写下要比较的量和取值范围。例如，考察风扇对人体近场的影响，可以固定送风条件、房间、人体位置与呼吸波形，只改变风扇工况。两次计算都按呼气起点对齐，用同一高度的测点、同一组时刻和相同单位比较。若两个案例连风口位置和新风量都不同，图中峰值的差异只能描述各自工况。

网格加密时，先固定物理几何和时间步设置。分别记录原网格与加密网格上的目标量 $J_1$、$J_2$。例如在[方弯管](Case-Classic-03-Square-Elbow.md)中，可以同时记录总压损失和出口横向速度。若一个变化很小，另一个仍在变，应分别说明哪些结论对网格敏感。对参考值接近零的量，例如对称模型中的升力，直接报告绝对差比相对百分数更有意义。

对照案例中的历史图表时，先确认网格、边界条件、求解方案和统计时段。只核对启动阶段的记录可以说明模型能进入计算，首个周期的检查只覆盖那一段时间。引用长期结果时，需要有对应时段的求解与采样记录。

## 可视化图件与画布截图来源

手册中的图件均由 [`tools/wiki_builder/`](../tools/wiki_builder/README.md) 中的无头脚本基于真实算例生成，按用途分为四类。

### Grasshopper 局部画布图

画布图由 [capture_gh_snippets.py](../tools/wiki_builder/capture_gh_snippets.py) 在 Rhino 8 中导出。脚本按输入端口水平对齐排布核心组件，消除连线遮挡，并通过多瓦片无损拼接输出高清 PNG。

### 几何与边界轴测图

几何图由 [render_data_ladybug.py](../tools/wiki_builder/render_data_ladybug.py) 的 `geometry` 子命令生成。脚本复用与 `BF Visualize by BC` 同源的 `faces_by_bc_to_vis_set` 接口构建 Ladybug Tools `VisualizationSet`，再通过 `VisualizationSet.to_svg` 导出轴测矢量 SVG。

### 计算网格图

网格图由 [render_mesh_paraview.py](../tools/wiki_builder/render_mesh_paraview.py) 驱动 ParaView 无头渲染生成。脚本通过 `OpenFOAMReader` 直接读取算例的 `constant/polyMesh`，在平行投影与 `Surface With Edges` 模式下输出全域及局部加密区 PNG。

### 流场切片图

流场图由 [render_data_ladybug.py](../tools/wiki_builder/render_data_ladybug.py) 的 `field` 子命令生成。脚本调用与 `BF Load Probe Result` 一致的 `probe_result_to_vis_set` 逻辑，沿用对应画布中的 `LB Color Range` 色带索引、`LB Legend Parameters` 与 `color_mode_` 参数导出矢量 SVG。

## 文档一致性检查

仓库中的 [tests/test_wiki_verification.py](../tests/test_wiki_verification.py) 在离线测试中自动校验案例注册表与 `.gh` 文件映射、站内链接与图件路径有效性、反引号内 `BF *` 组件名与官方目录一致性，以及文章行文与表格格式。

## 相关页面

- [手册首页](Home.md)
- [案例总览](Case-Index.md)

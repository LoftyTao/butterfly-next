# 垂直切片热力图与 EN 16798-1 分级后处理

同一张 CO₂ 切片可以用来回答两个问题。冷射流沿地板推进了多远，可以用固定色标比较前后两帧。达到某一空气品质等级的区域有多大，则要逐点读取浓度、应用分级阈值，并剔除落在固体中的点。两种读法共用同一份采样结果。

本文围绕独立后处理案例 [`examples/grasshopper/carbonfly/08_postprocessing_heatmap.gh`](../examples/grasshopper/carbonfly/08_postprocessing_heatmap.gh) 展开，记录求解与后处理解耦的垂直切片热力图与分级流程。

该案例参考开源项目 `RWTH-E3D/carbonfly` 的第八个官方示例，源自亚琛工业大学建筑能效与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D)。

本例在[机械通风混合室](Case-Carbonfly-01a-Mech-Vent-Transient.md)中平移一张垂直切片，经过送风射流、中央热体与侧面无遮挡区。[多监测点时序](Case-Carbonfly-07-Postprocessing-Points.md)使用的则是自然通风房间。切换这两份画布时，先确认 `Solved Case Dir` 与当前几何相符。

## 1. 上游算例背景与切片分级原理

### 上游算例边界与求解配置

将 `Solved Case Dir` 指向 `01a_simple_mech_vent_transient`。以下图表来自早期单独运行的 `01a` 算例。当前画布的默认时间步控制已调整，复算时请按实际保存时刻选帧。

算例房间为边长 $3.0\text{ m}$ 的立方体，占据 $x, y, z \in [0, 3.0]\text{ m}$。中央悬挂边长 $0.9\text{ m}$ 的等温发热体，范围 $[1.05, 1.95]^3\text{ m}$，表面温度 $31.85\thinspace^\circ\text{C}$，有效流体容积 $V _ {\text{fluid}} = 26.271\text{ m}^3$。

天花板 $z = 3.0\text{ m}$ 开设两处 $0.6\text{ m} \times 0.6\text{ m}$ 方形风口。送风口位于 $x \in [1.5, 2.1]\text{ m}$ 与 $y \in [0.3, 0.9]\text{ m}$，垂直向下送入速度 $(0, 0, -0.5)\text{ m/s}$、温度 $10.0\thinspace^\circ\text{C}$、二氧化碳 $400\text{ ppm}$ 的新风。

回风口位于 $x \in [1.5, 2.1]\text{ m}$ 与 $y \in [1.8, 2.4]\text{ m}$，为零表压自由排风。

六面围护壁面维持 $22.0\thinspace^\circ\text{C}$ 等温无滑移边界，红外发射率 $0.98$。初始时刻全室静止，气温 $26.85\thinspace^\circ\text{C}$，二氧化碳浓度 $1000\text{ ppm}$。

早期计算中，`multicomponentFluid` 求解器启用 RNG $k\text{-}\varepsilon$ 与 P1 辐射模型，在 $\text{Co} _ {\max} = 1.0$ 约束下推进 $0$ 至 $300\text{ s}$，约每 $5\text{ s}$ 写出一次三维流场。

### 解耦切片插值、索引不变量与七套国际 IAQ 判据

空间切片采样在求解完成后独立执行，不向求解期 `system/controlDict` 注入探针列表。`BF Post Probe Grid` 默认按 `_use_centroids_ = True` 提取自定义采样网格的全体面心坐标，写出 `system/bfPostProbes` 函数对象字典并调用 OpenFOAM `foamPostProcess -func bfPostProbes`，以 `sets` 模块的 `points` 点云类型与 `raw` 格式批量提取 `CO2`、`T` 与 `U` 场。默认插值格式为 `cellPoint`，即在查询点 $\mathbf{x}_p$ 所属宿主单元 $c$ 内，结合单元中心值与反距离加权重构的顶点值执行局部子四面体线性重心插值。

$$\phi(\mathbf{x}_p) = \sum_{k=1}^{4} \lambda_k(\mathbf{x}_p)\, \phi_k, \qquad \sum_{k=1}^{4} \lambda_k(\mathbf{x}_p) = 1, \qquad \lambda_k(\mathbf{x}_p) \ge 0$$

对落入计算域外或中央发热体 $[1.05, 1.95]^3\text{ m}$ 内部的采样面心，OpenFOAM 采样输出会直接跳过该点。解析器据此执行容差 $\epsilon = 10^{-3}\text{ m}$ 的空间网格哈希对齐与唯一最近归属匹配，防止紧贴固壁内侧的无效面心借用邻近流体点读数，并在原输入数组序号 $i \in \{0, \dots, N - 1\}$ 处严格保留 `NaN` 或 `None` 空值。这一索引不变量保证了 `900` 个网格面片与物理场列表始终逐项对应，可视化阶段自动剔除空值面片形成精确固体掩膜。

求解器直接输出二氧化碳质量分数 $Y_{\text{CO}_2}$。后处理组件按干空气摩尔质量 $M_{\text{air}} = 28.9647\text{ g/mol}$ 与二氧化碳摩尔质量 $M_{\text{CO}_2} = 44.01\text{ g/mol}$ 换算为体积分数浓度 $C_{\text{ppm}}$，并将非有限值或超出 $[0, 1]$ 质量分数范围的异常值显式置空为 `None` 且发出告警，不做静默截断。

$$C_{\text{ppm}} = \frac{Y_{\text{CO}_2} / M_{\text{CO}_2}}{Y_{\text{CO}_2} / M_{\text{CO}_2} + (1 - Y_{\text{CO}_2}) / M_{\text{air}}} \times 10^6$$

记切片上的有效流体点索引集合为 $\mathcal{V}_{\text{valid}} = \{i \in \{0, \dots, N - 1\} \mid C_i \in [0, 10^6]\text{ 且有限}\}$，有效点数为 $N_{\text{valid}} = \lvert \mathcal{V}_{\text{valid}} \rvert$。在任意国际标准 $S$ 下，分级占比 `iaq_fractions` 均严格以有效流体点数 $N_{\text{valid}}$ 为分母计算，剔除固体与域外空值。

$$f_k = \frac{100\%}{N_{\text{valid}}} \sum_{i \in \mathcal{V}_{\text{valid}}} \mathbf{1}\!\left[\text{cat}_S(C_i, C_{\text{out}}) = k\right]$$

当采样切片为等面积规则网格，如本例 `0.10 m × 0.10 m` 单元时，$f_k$ 直接近似该剖面空气区域的面积达标比例；均值、线性插值 `95` 分位数与峰值亦仅在有效流体点集 $\mathcal{V}_{\text{valid}}$ 上统计。

七套国际标准按判定基准分为两类。欧盟 `EN`、新加坡 `SS` 与巴西 `NBR` 采用相对室外背景的浓度增量 $\Delta C = C - C_{\text{out}}$，其等效室内绝对浓度门槛随室外基准 $C_{\text{out}}$ 线性移动；日本 `LEHB`、中国香港 `HK`、德国 `UBA` 与马来西亚 `DOSH` 则直接采用室内绝对体积浓度 $C$。需要特别注意 `1000 ppm` 处的区间开闭差异。`LEHB`、`DOSH` 与 `HK EPD` 均取闭区间上限 $C \le 1000\text{ ppm}$，而德国 `UBA` 首档 `Hygienically safe` 取严格开区间 $C < 1000\text{ ppm}$，次档 `Hygienically conspicuous` 取闭区间 $1000 \le C \le 2000\text{ ppm}$，因此恰好等于 `1000.0 ppm` 的读数在 `UBA` 下已属于需关注等级。七套标准的精确判据汇总如下。

| 标准代号 | 标准简称 | 判定依据 | 分档开闭区间判据 ppm |
| :---: | :--- | :---: | :--- |
| `EN` | CEN/EN 16798-1:2019 | $\Delta C$ | I $\le 550$, II $(550, 800]$, III $(800, 1350]$, IV $> 1350$ |
| `LEHB` | 日本建筑卫生法 LEHB | $C$ | Acceptable $\le 1000$, Unacceptable $> 1000$ |
| `SS` | 新加坡 SS 554:2016 | $\Delta C$ | Acceptable $\le 700$, Unacceptable $> 700$ |
| `HK` | 香港环保署 HK EPD | $C$ | Excellent $\le 800$, Good $(800, 1000]$, Unacc $> 1000$ |
| `UBA` | 德国联邦环境局 UBA 2008 | $C$ | Safe $< 1000$, Consp $[1000, 2000]$, Unacc $> 2000$ |
| `DOSH` | 马来西亚 DOSH ICOP 2010 | $C$ | Acceptable $\le 1000$, Unacceptable $> 1000$ |
| `NBR` | 巴西 NBR 16401-3 / 17037 | $\Delta C$ | Acceptable $\le 700$, Unacceptable $> 700$ |

右侧热力图把 `400` 至 `1600 ppm` 映射到固定色带，以便跨时刻比较。以 `960 ppm` 为例，它尚未达到图例上的 `1000 ppm` 刻度，却已经超过本例 `EN` 一类上限 `950 ppm`。要逐格显示一至四类，可使用 `BF Carbonfly IAQ Comfort` 输出的 `iaq_codes`。改变室外背景时，相对增量对应的浓度界线也随之移动。

同时，局部气温 $T$ 与三维风速幅值 $\lvert \mathbf{u} \rvert$ 传入纯 Python 实现的 Gagge 双节点人体热调节模型，参见 Gagge 等人 (1986)。在相对湿度 `50.0%`、代谢率 `1.2 met` 与服装热阻 `0.5 clo` 条件下迭代求解核心与皮肤节点热平衡，输出 `SET`、`PMV`、`T_skin` 与 `T_core`。

## 2. 参考房间与参数化垂直切片网格

打开米制单位 Rhino 8 文档并加载 [`08_postprocessing_heatmap.gh`](../examples/grasshopper/carbonfly/08_postprocessing_heatmap.gh)。全部采样开关默认关闭，第一阶段由两条独立泳道分别提供空间参照与可滑动垂直采样网格。

![参考房间上下文与参数化 30 乘 30 垂直切片网格 Grasshopper 局部画布](assets/carbonfly-08-postprocessing-heatmap/gh_snippet_01_ref_room_and_slice_grid.png)

上方泳道构建与 [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md) 重合的参考边界框。原生 `Domain Box` 节点 `Ref Room 01a` 接收三组 `0 To 3.0` 区间生成立方体，接入 `BF Room`，`_name_` 设为 `room_01a_ref`，再连入 `BF Visualize by BC` 节点 `Room Preview` 输出定位线框。

下方泳道搭建参数化垂直 `YZ` 切片。左侧滑块 `Slice X (m)` 默认 `1.50`，可调范围 `0.10` 至 `2.90`，两位小数精度，连同两个 `0.0` 面板接入 `Construct Point` 节点 `Slice Origin` 生成原点 $(X _ {\text{slice}}, 0, 0)$，驱动 `YZ Plane`。

原生 `Rectangle` 按 `0 To 3.0` 与 `0 To 3.0` 区间生成整室矩形，经 `Boundary Surfaces` 后由 `Mesh Surface` 以 `U = 30`、`V = 30` 划分为 `900` 个 `0.10 m` 四边形单元。

端口 `M` 接入 `BF Post Probe Grid` 节点 `Slice Grid`，`_name_` 设为 `heatmap_slice`，`_fields_` 指定 `CO2`、`T` 与 `U`。相比上游算例的 `24` 乘 `24` 网格，分辨率提升至 `30` 乘 `30`。

### 空间切片布局与网格拓扑

以下两图由 Ladybug Tools 无头导出，呈现三维切片位置与 `X = 1.50 m` 处 `30` 乘 `30` 采样网格拓扑。除穿过热体中心与风口西缘的主切面 `X = 1.50 m` 外，轴测图另标出无遮挡侧切面 `X = 0.75 m` 与射流核心切面 `X = 1.70 m`。

![参考房间几何与三处垂直 YZ 采样切片空间位置 Ladybug Tools 三维轴测图](assets/carbonfly-08-postprocessing-heatmap/geom_slice_context_iso.svg)

![X 等于 1.50 米处 30 乘 30 采样网格与固体置空区拓扑 Ladybug Tools 示意图](assets/carbonfly-08-postprocessing-heatmap/geom_slice_grid_yz.svg)

### 上游计算网格核对

对上游算例在 $X = 1.50\text{ m}$ 纵剖面上经 ParaView 离屏渲染，采用 `Surface With Edges` 平行投影模式导出全室网格与局部放大图。

![X 等于 1.50 米垂直剖面全房间贴体计算网格 ParaView 无头渲染图](assets/carbonfly-08-postprocessing-heatmap/mesh_full.png)

![顶棚送回风口与中央热体周边多级加密体网格 ParaView 局部放大图](assets/carbonfly-08-postprocessing-heatmap/mesh_zoom.png)

外围区域保留 `0.25 m` 背景单元，围护墙体周边过渡至一级 `0.125 m` 与二级 `0.0625 m` 单元，顶棚风口与中央发热体周边加密至三级 `0.03125 m` 单元。`30` 乘 `30`、`0.10 m` 间距的切片网格与主体区体网格尺度相近。

## 3. 采样与保存时刻的选择

![解耦时序切片采样 BF Probe Series 与时间帧选择 Grasshopper 局部画布](assets/carbonfly-08-postprocessing-heatmap/gh_snippet_02_probe_series_time_select.png)

第二阶段以 `BF Probe Series` 为核心枢纽。`_case_dir` 端口接入 `Solved Case Dir` 面板，指向 `01a_simple_mech_vent_transient` 目录。`_probe_cloud` 接收 `Slice Grid` 输出，`run_` 连接布尔开关 `Run Slice`，默认 `False`。

切换 `Run Slice` 为 `True` 或传入 `2` 执行静默采样时，底层写出 `system/bfPostProbes` 字典并调用 `foamPostProcess`，提取全部已重构时间目录的 `CO2`、`T` 与 `U` 场。各时刻 JSON 文件路径按升序自 `results` 输出，物理时刻自 `times` 输出。

把 `results` 和 `times` 分别接入两个 `List Item`，用同一个 `Time Frame` 滑块选择结果与时刻。原滑块范围为 `0` 至 `60`。默认采样跳过 `0 s`，若返回 `60` 个正时刻，最大有效索引为 `59`。下文统计另含初始场，比较时以 `times` 的实际读数为准。

## 4. 物理场、分级与固定色标三条支路

第三阶段将选定的单帧结果分发至三条并行分析支路，分别处理原始物理场、空气品质与热舒适评估，以及固定标尺四段二氧化碳热力图。

### 原始物理场与 IAQ 及 Gagge 支路

![原始物理场与 IAQ 及 Gagge 双节点热舒适并行支路 Grasshopper 局部画布](assets/carbonfly-08-postprocessing-heatmap/gh_snippet_03_cfd_and_iaq_branches.png)

左侧 `LB Color Range` 索引设为 `0`，连接 `LB Legend Parameters` 构成共享配色源，分别连入上下两条支路的 `legend_par_` 端口。

上方支路接入 `BF Load Probe Result`，`_probe_result` 接收当前帧，`_field_` 由 `Field` 列表在 `CO2 (mass frac)`、`Air Temp (C)` 即 `T_C` 与 `Velocity (U)` 间切换。`vector_scale_` 接默认 `0.0` 的 `Arrow Scale` 滑块，`color_mode_` 设为 `1`。其中 `color_mode_` 支持四种着色模式，依次为 `0` 原始单元平涂、`1` 共享顶点连续插值、`2` 保留单元中心实测值插值以及 `3` 仅作用于显示颜色的共边邻域平滑滤波。

下方支路接入 `BF Carbonfly IAQ Comfort`，昵称设为 `Slice IAQ & Gagge`。值列表 `IAQ Standard` 切换 `EN`、`LEHB`、`SS`、`HK`、`UBA`、`DOSH` 与 `NBR` 七套标准。`_outdoor_co2_` 设为 `400`，`co2_unit_` 指定为 `mass_fraction` 以按质量分数换算体积分数 `ppmv`。

组件设定相对湿度 `_rh_` 为 `50.0`、代谢率 `_met_` 为 `1.2`、服装热阻 `_clo_` 为 `0.5`，姿势默认为坐姿 `sitting`，未外接平均辐射温度时取局部空气温度。输出包含 `co2_ppm`、`iaq_categories`、`iaq_codes`、`iaq_fractions`、`set_c`、`pmv_gagge`、`t_skin_c`、`t_core_c` 以及聚合对象 `result` 与 `vis_set`。

### 固定标尺四段二氧化碳热力图支路

![EN 16798-1 四段固定色标 CO2 热力图配置 Grasshopper 局部画布](assets/carbonfly-08-postprocessing-heatmap/gh_snippet_04_en16798_banded_heatmap.png)

将独立的 `LB Legend Parameters` 节点 `EN16798 Legend` 设为 `min_ = 400`、`max_ = 1600`、`seg_count_ = 4` 与 `num_decimals_ = 0`。这样，切换时间帧时同一种颜色始终代表同一浓度范围。分级比例从上游 `iaq_fractions` 读取。

其输出 `leg_par` 连入专用 `BF Load Probe Result` 节点 `CO2 IAQ Heatmap` 的 `legend_par_` 端口。`_probe_result` 承接上游 `Slice IAQ & Gagge` 输出的 `result` 对象，`_field_` 指定 `CO2_ppm`，`color_mode_` 设为 `1`。该原生组合自动继承固体掩膜与切片网格拓扑，待机状态下无警告。

## 5. 四通道图层切换预览

![四通道 Stream Filter 与 Ladybug Tools 预览组件 Grasshopper 局部画布](assets/carbonfly-08-postprocessing-heatmap/gh_snippet_05_stream_filter_preview.png)

第四阶段通过四通道 `Stream Filter` 节点 `Layer` 将各可视化图层收口至 `LB Preview VisualizationSet`。值列表 `Preview Layer` 连接选通端 `G`，四组通道依次为通道 `0` 的 `Room Preview`、通道 `1` 的 `CFD Slice`、通道 `2` 的 `Slice IAQ & Gagge`，以及通道 `3` 的 `CO2 IAQ Heatmap`。

处于通道 `2` 时，连入 `data_set_` 端口的值列表 `Metric` 生效。索引 `0` 至 `4` 依次切换 `CO2 (ppm)`、`SET (C)`、`PMV (Gagge)`、`T_skin (C)` 与 `T_core (C)`。

## 6. 从冷射流到顶部滞留区的浓度演化

上游 `01a_simple_mech_vent_transient` 在四核并行下完成贴体建网，含 `19,760` 个单元，其中六面体 `17,983` 个、过渡多面体 `1,777` 个。流体总容积 `26.271 m³`，最大非正交角 `31.31°`，最大扭曲度 `0.3735`，网格质量检查零失败。求解推进至 `300.00 s`，耗时 `758.4 s`，共写出 `61` 个时间目录。

本次对照包含初始场，在主切面 `X = 1.50 m` 上采样 `61` 帧，耗时 `6.71 s`。切片的 `900` 个面心中，有 `64` 个落入中央热体，始终在原位置留空。统计分级时，分母是 `836` 个有效点。这里每格等面积，点数比例可近似表示该剖面空气区域的面积比例。

| 时刻 s | CO₂ 均值 ppm | CO₂ 区间 ppm | 均温 °C | 峰值风速 m/s | EN Cat I 占比 | EN Cat II 占比 | Gagge 均 SET °C | Gagge 均 PMV |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `999.8` | `977.0` 至 `1000.0` | `26.77` | `0.019` | `0.00%` | `100.00%` | `26.06` | `+0.73` |
| `15.01` | `949.7` | `673.6` 至 `1000.0` | `25.25` | `0.743` | `33.85%` | `66.15%` | `24.41` | `+0.37` |
| `30.01` | `864.3` | `633.4` 至 `997.5` | `23.22` | `0.740` | `82.89%` | `17.11%` | `22.41` | `-0.04` |
| `44.97` | `810.3` | `612.7` 至 `996.0` | `22.07` | `0.555` | `93.42%` | `6.58%` | `21.21` | `-0.22` |
| `60.01` | `757.4` | `580.6` 至 `987.3` | `21.24` | `0.628` | `98.92%` | `1.08%` | `20.42` | `-0.33` |
| `89.99` | `668.1` | `540.0` 至 `881.4` | `20.09` | `0.606` | `100.00%` | `0.00%` | `19.25` | `-0.46` |
| `120.02` | `607.0` | `508.2` 至 `727.6` | `19.50` | `0.600` | `100.00%` | `0.00%` | `18.62` | `-0.53` |
| `179.98` | `522.5` | `460.7` 至 `609.5` | `19.04` | `0.565` | `100.00%` | `0.00%` | `18.15` | `-0.59` |
| `239.99` | `472.2` | `433.8` 至 `527.1` | `18.81` | `0.527` | `100.00%` | `0.00%` | `17.83` | `-0.64` |
| `300.00` | `443.4` | `419.5` 至 `479.2` | `18.73` | `0.560` | `100.00%` | `0.00%` | `17.69` | `-0.65` |

初始时刻全室为 `1000 ppm`，相对室外增量 `600 ppm`，整体位于 EN 16798-1 Category II。`15.01 s` 时冷射流抵达地板并向底部铺展，切片均值为 `949.7 ppm`，Category I 占比达 `33.85%`。`30.01 s` 时 Category I 升至 `82.89%`，均温 `23.22 °C`，平均 `PMV` 为 `-0.04`。

在 `60.01 s`，`836` 个有效点中仍有 `9` 个超过 `950 ppm`，因此一类占比为 `827 / 836`，约 `98.92%`。最高值 `987.3 ppm` 位于顶部滞留区。到 `90 s` 这一帧，所有有效点都已进入一类。末帧均值为 `443.4 ppm`，95 分位为 `457.3 ppm`，峰值为 `479.2 ppm`。

### 固定标尺热力图与风速及舒适度切片

以下四张 `X = 1.50 m` 主切面图由 Ladybug Tools 无头导出，采用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1`。前两张锁定 `400` 至 `1600 ppm` 等距四段固定色标作为跨帧视觉参考尺度，精确分档统计以 `BF Carbonfly IAQ Comfort` 输出的 `iaq_fractions` 为准；后两张展示末帧风速矢量箭头与标准有效温度 `SET`。

![60 秒过渡时刻 X 等于 1.50 米 EN 16798-1 固定色标 CO2 热力图](assets/carbonfly-08-postprocessing-heatmap/field_CO2_iaq_t60.svg)

![300 秒末帧 X 等于 1.50 米 EN 16798-1 固定色标 CO2 热力图](assets/carbonfly-08-postprocessing-heatmap/field_CO2_iaq_t300.svg)

![300 秒末帧 X 等于 1.50 米风速幅值与平面矢量箭头切片图](assets/carbonfly-08-postprocessing-heatmap/field_U_vec_t300.svg)

![300 秒末帧 X 等于 1.50 米 Gagge 双节点标准有效温度 SET 切片图](assets/carbonfly-08-postprocessing-heatmap/field_SET_t300.svg)

`t = 60.0 s` 时，左侧送风口正下方 `580` 至 `660 ppm` 洁净射流沿地板向右推进，`z > 2.4 m` 顶部与上角仍存 `890` 至 `987 ppm` 较暖滞留层。相同 `400` 至 `1600 ppm` 等距标尺下，`t = 300.0 s` 全切面呈深蓝色低浓度分布。切回通道 `2` 自动量程时可分辨 `419.5` 至 `479.2 ppm` 区间内的顶棚双风口回流差异。

风速图显示 `10 °C` 冷风以 `0.50 m/s` 离开顶棚送风口，在负浮力作用下沿左侧下落并加速至贴地冲击峰值 `0.560 m/s`，随后贴地右移并沿右墙回升至回风口。中央热体四周风速普遍低于 `0.08 m/s`。需要指出的是，本文重跑上游算例并以 `30 × 30` 网格采样所得的 `300 s` 主切面均速 `0.152 m/s` 与峰值 `0.560 m/s`，较 [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md) 的 `0.157 m/s` 与 `0.546 m/s` 存在细微差别，源于两次独立建网、瞬态自适应步长微差以及切片采样分辨率变化。

末帧 `836` 个有效单元平均 `SET` 为 `17.69 °C`，平均 `PMV` 为 `-0.65`。平均 `T_skin` 为 `30.89 °C`、区间 `28.16` 至 `35.05 °C`，平均 `T_core` 为 `36.84 °C`、区间 `36.80` 至 `36.96 °C`。

左侧冷射流冲击区局部 `SET` 低至 `10.25 °C`、`PMV = -1.81`。紧贴 `31.85 °C` 发热体边缘处局部 `SET` 达 `31.22 °C`、`PMV = +2.03`，跨度超过 `20 °C`。

## 7. 移动切片与更换分级标准

### 三切面平移对比

移动 `Slice X (m)` 后重新运行 `Run Slice`，沿用原来的三维流场。`X = 0.75 m` 时剖面避开热体，`900` 点均有效，采样耗时 `6.40 s`。`X = 1.50 m` 和 `X = 1.70 m` 都穿过热体，各有 `836` 个有效点，后者采样耗时 `5.55 s`。比较三处切面时，应固定采样时刻和色标，并按各自的有效点数计算占比。

![60 秒过渡时刻无遮挡侧切面 X 等于 0.75 米 CO2 浓度热力图](assets/carbonfly-08-postprocessing-heatmap/field_CO2_x075_t60.svg)

`t = 60.0 s` 的侧切面 `X = 0.75 m` 无固体留白。因远离送风口，该切面未出现垂直射流柱，表现为贴地新风层缓慢抬升的水平分层。三处切面在 `30.01 s`、`60.01 s` 与 `300.00 s` 的定量对照如下。

| 切面位置与时刻 | 有效单元 | CO₂ 均值 ppm | EN Cat I | HK Excellent | 均速/峰值 m/s | 均 SET °C | 最低 SET °C | 均 PMV |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `X = 0.75 m`, `30 s` | `900` | `888.8` | `70.56%` | `6.56%` | `0.107 / 0.805` | `22.50` | `13.31` | `-0.07` |
| `X = 1.50 m`, `30 s` | `836` | `864.3` | `82.89%` | `21.53%` | `0.133 / 0.740` | `22.41` | `12.51` | `-0.04` |
| `X = 1.70 m`, `30 s` | `836` | `817.2` | `85.29%` | `39.59%` | `0.260 / 0.846` | `20.33` | `4.02` | `-0.31` |
| `X = 0.75 m`, `60 s` | `900` | `768.5` | `98.56%` | `74.22%` | `0.091 / 0.732` | `20.27` | `12.48` | `-0.39` |
| `X = 1.50 m`, `60 s` | `836` | `757.4` | `98.92%` | `78.95%` | `0.136 / 0.628` | `20.42` | `11.84` | `-0.33` |
| `X = 1.70 m`, `60 s` | `836` | `721.0` | `98.80%` | `79.90%` | `0.263 / 0.964` | `18.41` | `4.15` | `-0.61` |
| `X = 0.75 m`, `300 s` | `900` | `446.7` | `100.00%` | `100.00%` | `0.089 / 0.697` | `17.79` | `10.82` | `-0.68` |
| `X = 1.50 m`, `300 s` | `836` | `443.4` | `100.00%` | `100.00%` | `0.152 / 0.560` | `17.69` | `10.25` | `-0.65` |
| `X = 1.70 m`, `300 s` | `836` | `439.4` | `100.00%` | `100.00%` | `0.254 / 1.010` | `16.10` | `4.41` | `-0.89` |

`X = 0.75 m` 在前期稀释较慢，`30 s` 时 EN Category I 较中心切面低 `12.33` 个百分点，HK Excellent 占比 `6.56%`，末帧最高 `SET` 为 `20.51 °C`。

`X = 1.70 m` 处于射流核心，`30 s` 时 HK Excellent 占比达 `39.59%`。其风速峰值 `1.010 m/s`，末帧均值 `0.254 m/s`，局部最低 `SET` 为 `4.41 °C`、`PMV = -2.60`，截面均 `SET` 为 `16.10 °C`、均 `PMV = -0.89`。

### 七套室内空气品质标准横向对照

主切面 `X = 1.50 m` 在室外基准 `400 ppm` 条件下四个时刻的七套国际标准分级占比如下。

| 国际标准 | `15.01 s` 分级占比 | `30.01 s` 分级占比 | `60.01 s` 分级占比 | `300.00 s` 分级占比 |
| :--- | :--- | :--- | :--- | :--- |
| `EN` | I `33.85%`, II `66.15%` | I `82.89%`, II `17.11%` | I `98.92%`, II `1.08%` | I `100.00%` |
| `HK` | Exc `5.14%`, Good `87.68%`, Unacc `7.18%` | Exc `21.53%`, Good `78.47%` | Exc `78.95%`, Good `21.05%` | Exc `100.00%` |
| `LEHB` | Acc `92.82%`, Unacc `7.18%` | Acc `100.00%` | Acc `100.00%` | Acc `100.00%` |
| `DOSH` | Acc `92.82%`, Unacc `7.18%` | Acc `100.00%` | Acc `100.00%` | Acc `100.00%` |
| `UBA` | Safe `92.82%`, Consp `7.18%` | Safe `100.00%` | Safe `100.00%` | Safe `100.00%` |
| `SS` | Acc `100.00%` | Acc `100.00%` | Acc `100.00%` | Acc `100.00%` |
| `NBR` | Acc `100.00%` | Acc `100.00%` | Acc `100.00%` | Acc `100.00%` |

香港 `HK EPD` 的 Excellent Class 绝对上限为 `800 ppm`，在 `30.01 s` 与 `60.01 s` 分别给出 `21.53%` 与 `78.95%`。欧盟 `EN 16798-1` 在 `400 ppm` 室外基准下对应 `950 ppm` 的一类门槛，在 `15.01 s` 与 `30.01 s` 分别给出 `33.85%` 与 `82.89%`。

日本 `LEHB` 与马来西亚 `DOSH` 以闭区间 $C \le 1000\text{ ppm}$ 为达标上限，德国 `UBA` 以严格开区间 $C < 1000\text{ ppm}$ 为安全上限，三者在 `15.01 s` 均识别出 `7.18%` 超限或需关注区域，至 `30.01 s` 全部达标。新加坡 `SS 554` 与巴西 `NBR` 采用相对室外增量 $\Delta C \le 700\text{ ppm}$ 即等效室内浓度 `1100 ppm` 的判据，全程保持 `100.00%` 可接受率。

> [!NOTE]
> 上游 [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md) 采用 `19,760` 单元网格且未设置近壁棱柱层，紧贴 `31.85 °C` 发热体与 `22 °C` 墙面首个半格内的热边界层梯度受网格尺度限制，`BF Carbonfly IAQ Comfort` 在默认未接入 `_mrt_c_` 时以局部空气温度近似平均辐射温度。同时，上游算例为空室机械通风工况，室内未配置人员呼吸排放源，末帧 `100%` 达标率对应纯新风稀释清洗结果。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow (`RWTH-E3D/carbonfly`)*. [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A Standard Predictive Index of Human Response to the Thermal Environment*. ASHRAE Transactions, Vol. 92, Part 2B, pp. 709–731.
- European Committee for Standardization (2019). *EN 16798-1:2019 Energy Performance of Buildings — Ventilation for Buildings — Part 1: Indoor Environmental Input Parameters for Design and Assessment of Energy Performance of Buildings*.
- Hong Kong Indoor Air Quality Management Group (2019). *Guidance Notes for the Management of Indoor Air Quality in Offices and Public Places*.
- Umweltbundesamt (2008). *Gesundheitliche Bewertung von Kohlendioxid in der Innenraumluft*. Bundesgesundheitsblatt — Gesundheitsforschung — Gesundheitsschutz, 51(11), pp. 1358–1369.

## 相关页面

- [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md)
- [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)
- [多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 机械通风与简化人体瞬态耦合仿真

当室内存在处于代谢产热与呼气排放状态的人员时，房间气流组织由顶部冷送风射流、人体体表自然对流热羽流与口部高浓度二氧化碳呼气射流共同决定。三者在三维空间内发生瞬态耦合，直接影响呼吸区污染物的稀释速度与局部热环境。

本文以 Grasshopper 案例 [`examples/grasshopper/carbonfly/02a_simple_mech_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/02a_simple_mech_vent_human_lod0_transient.gh) 为对象。

该算例对应亚琛工业大学能源效率与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D) 开源项目 `RWTH-E3D/carbonfly` 的机械通风与简化人体瞬态配置。

文章依次介绍控制方程与箱式稀释模型、开洞房间与 `BF Carbonfly Manikin` 参数化建模、多级贴体网格、300 s 瞬态多组分求解以及解耦后处理结果。空室无源瞬态工况见 [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md)。

## 1. 物理问题与控制方程

### 1.1 计算域、人体尺寸与边界设定

计算域为长 $L_x = 3.5\text{ m}$、宽 $L_y = 3.5\text{ m}$、高 $L_z = 3.0\text{ m}$ 的室内房间，几何包络容积 $36.75\text{ m}^3$。天花板 $z = 3.0\text{ m}$ 对称开设两处 $0.70\text{ m} \times 0.70\text{ m}$ 的方形风口，单口面积 $0.49\text{ m}^2$。

送风口位于 $x \in [1.75, 2.45]\text{ m}$、 $y \in [0.35, 1.05]\text{ m}$，以竖直向下速度 $(0, 0, -0.2)\text{ m/s}$ 送入 $20.0\ ^\circ\text{C}$、 $400\text{ ppm}$ 新风。回风口位于 $x \in [1.75, 2.45]\text{ m}$、 $y \in [2.10, 2.80]\text{ m}$，施加零表压出口条件 $p _ {\text{rgh}} = 0\text{ Pa}$。六面围护壁面设为 $22.0\ ^\circ\text{C}$ 恒温无滑移壁面，热辐射表面发射率为 $0.98$。

房间偏北侧放置一名面向南侧 $-Y$ 方向的坐姿简化人体 LOD0 Manikin。脚部基准点位于 $(2.0, 2.2, 0.2)\text{ m}$，肩宽 $W = 0.34\text{ m}$，胸厚 $D = 0.5W = 0.17\text{ m}$，总高 $H = 1.08\text{ m}$，占据高度区间 $z \in [0.20, 1.28]\text{ m}$，体表恒温 $34.7\ ^\circ\text{C}$。人体扣除体积为 $0.0624\text{ m}^3$，室内净流体体积为 $V = 36.6876\text{ m}^3$。

嘴部中心距头顶 $0.17\text{ m}$，世界坐标 $(2.0, 2.115, 1.11)\text{ m}$。呼吸分钟通气量为 $\dot{V} _ E = 7.2\text{ L/min} = 1.2 \times 10^{-4}\text{ m}^3/\text{s}$，呼出气体温度 $36.0\ ^\circ\text{C}$，二氧化碳浓度 $46{,}000\text{ ppm}$。初始时刻全室静止，空气初始温度 $26.85\ ^\circ\text{C}$，即 $300.0\text{ K}$，初始二氧化碳浓度为 $1{,}000\text{ ppm}$。

### 1.2 多组分控制方程与单区箱式基准

OpenFOAM v13 `multicomponentFluid` 求解器将空气建模为干空气与二氧化碳的理想气体二元混合物，摩尔质量分别为 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与 $M _ {\text{CO2}} = 44.01\text{ g/mol}$，热物性参考绝对压力采用 Carbonfly 默认值 $p _ {\text{ref}} = 100{,}000\text{ Pa}$（以 $1\text{ bar}$ 为工程基准，区别于海平面标准大气压 $101{,}325\text{ Pa}$）。求解器联立 RNG $k\text{-}\varepsilon$ 湍流模型与 P1 辐射模型求解质量、动量、显焓、组分质量分数 $Y _ {\text{CO2}}$ 及入射辐射强度 $G$ 的耦合瞬态方程。其中 P1 辐射默认将表面发射率与介质吸收率均设为 $0.98$，属于 Carbonfly 为灰体壁面热辐射耦合设定的简化参数，并不代表干燥洁净空气的真实红外吸收系数。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \boldsymbol{\tau}_{\text{eff}}$$

$$\frac{\partial (\rho Y_{\text{CO2}})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO2}}) = \nabla \cdot \left[\left(\rho D_{\text{CO2}} + \frac{\mu_t}{\text{Sc}_t}\right)\nabla Y_{\text{CO2}}\right]$$

式中湍流施密特数 $\text{Sc} _ t = 0.7$，湍流普朗特数 $\text{Pr} _ t = 0.85$，重力加速度 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$。体积分数 $x _ {\text{CO2}}$ 换算至质量分数 $Y _ {\text{CO2}}$ 遵循摩尔质量加权关系。送风 $400\text{ ppm}$ 对应 $Y _ {\text{CO2}} = 6.077 \times 10^{-4}$，室内初始 $1{,}000\text{ ppm}$ 对应 $1.5186 \times 10^{-3}$，人体呼气 $46{,}000\text{ ppm}$ 对应 $6.8263 \times 10^{-2}$。

$$Y_{\text{CO2}} = \frac{x_{\text{CO2}} M_{\text{CO2}}}{x_{\text{CO2}} M_{\text{CO2}} + (1 - x_{\text{CO2}}) M_{\text{air}}}$$

单区充分混合箱式模型用于提供全局稀释基准。送风体积流量为 $\dot{V} _ {\text{sup}} = 0.49 \times 0.2 = 0.098\text{ m}^3/\text{s}$，换气次数 $\text{ACH} = 3600\dot{V} _ {\text{sup}}/V \approx 9.62\text{ h}^{-1}$，按净流体体积计算的名义时间常数为 $\tau = V / \dot{V} _ {\text{sup}} = 36.6876 / 0.098 \approx 374.4\text{ s}$（若按未扣除人体的房间毛容积 $36.75\text{ m}^3$ 估算则为 $375.0\text{ s}$，两者在 $300\text{ s}$ 处的箱式预测差值不足 $0.4\text{ ppm}$）。将呼吸视为净排放率 $\dot{V} _ {\text{CO2}} = \dot{V} _ E x _ {\text{exh}}$ 的持续源项，稳态平衡浓度 $C _ \infty$ 与瞬态稀释曲线 $C(t)$ 如下。

$$C_\infty = C_{\text{sup}} + \frac{\dot{V}_{\text{CO2}}}{\dot{V}_{\text{sup}}} = 400 + \frac{1.2 \times 10^{-4} \times 46{,}000}{0.098} \approx 456.33\text{ ppm}$$

$$C(t) = C_\infty + (C_0 - C_\infty)\exp\left(-\frac{t}{\tau}\right)$$

在 $t = 300\text{ s}$ 处，单区理想混合预测浓度为 $700.6\text{ ppm}$。

## 2. 房间围护与简化人体搭建

在米制单位的 Rhino 8 文档中打开 [`02a_simple_mech_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/02a_simple_mech_vent_human_lod0_transient.gh)。全部写出、求解与后处理开关默认保持关闭状态。

### 2.1 房间包络与顶部送回风边界

![房间包络与顶部送回风边界 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_01_room_and_hvac.png)

最上方泳道使用原生 `Domain Box` 输入区间 `0 To 3.5`、`0 To 3.5` 与 `0 To 3.0` 构造包络体，接入 `BF Room` 的 `_geo` 端口，面板 `room_env` 接入 `_name_`。该对象向自动网格组件传递背景网格边界。

下方三条边界泳道分别构建六面围护壁面、送风口与回风口。天花板在 $z = 3.0\text{ m}$ 处经原生 `Boundary Surfaces` 从外框矩形扣出两处风口内孔，避免共面重叠。第一条泳道将 `Room Walls (6)` 接入 `BF Face`，`_name_` 设为 `wall`，恒温 `22.0` 的 `BF Wall` 连入 `_bc_`，加密范围 `_refine_min_` 与 `_refine_max_` 设为 `1` 和 `2`。

第二条泳道将滑块 `U_in (m/s)` 取值 `-0.2`，范围 `-1.5` 至 `-0.05`，经原生 `Unit Z` 输出矢量 `(0, 0, -0.2)` 接入 `BF HVAC Inlet` 的 `_velocity_` 端口。`_role_` 设为 `supply`，`_supply_temp_c_` 设为 `20.0`，`co2_ppm_` 设为 `400`，入口湍流强度 $I$ 与混合长度 $l$ 保留默认 `0.08` 与 `0.05 m`，底层按 $k = 1.5(UI)^2$ 与 $\varepsilon = C_\mu^{3/4} k^{3/2} / l$（$C_\mu = 0.09$）换算入口湍流参数。

输出连入 `Inlet Patch` 的 `BF Face`，`_name_` 设为 `inlet`，`_type_` 设为 `Inlet`，加密等级 `2` 至 `3`。第三条泳道将 `_role_` 为 `return` 的 `BF HVAC Inlet` 绑定至 `Outlet Patch` 的 `BF Face`，`_name_` 设为 `outlet`，`_type_` 设为 `Outlet`，加密等级 `2` 至 `3`。

### 2.2 参数化简化人体与呼气边界

![简化人体参数化构造与全模型面汇总 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_02_lod0_manikin.png)

`BF Carbonfly Manikin` 基于纯 `ladybug_geometry` 生成 9 个水密无重叠躯干补丁与 1 个嘴部呼气补丁，全部面片法向朝外。躯干默认加密等级为 `(2, 3)`，嘴部默认加密等级为 `(4, 5)`。

左侧 `Construct Point` 以坐标 `2.0`、`2.2`、`0.2` 接入 `_base_pt_`。`_name_` 设为 `occupant_1`，`_width_`、`_height_` 与 `_stv_height_` 分别设为 `0.34`、`1.08` 与 `0.17`。

`_angle_` 设为 `180.0`，使面部朝向由默认 $+Y$ 转向 $-Y$。热学与呼吸输入包括 `_body_temp_c_ = 34.7`、`_exhale_temp_c_ = 36.0`、`_exhale_co2_ = 46000`、`_breath_rate_ = 7.2` 与 `_weight_kg_ = 60.0`。

在 `BF Carbonfly Manikin` 中，`heavy` 活动等级对应较大的未缩放基准口腔面积 $2.5 \times 10^{-4}\text{ m}^2$（高于 `light` 的 $1.2 \times 10^{-4}\text{ m}^2$ 与 `medium` 的 $1.8 \times 10^{-4}\text{ m}^2$），但在室内粗网格下直接离散仍易被切割吞并。因此画布将 `_activity_` 设为 `heavy` 并配合 `_mouth_scale_ = 10.0` 将嘴部放大至 $0.0025\text{ m}^2$（宽 $0.0612\text{ m}$、高 $0.0408\text{ m}$），以便体网格稳定解析口腔射流。同时，呼吸通气量显式覆写为静息典型值 $\dot{V} _ E = 7.2\text{ L/min}$ 而非重体力通气量，组件保持该流量守恒并按缩放面积自动折算平均呼气风速 $U _ {\text{mouth}} = \dot{V} _ E / A _ {\text{mouth}} = 0.048\text{ m/s}$；下游 `BF Carbonfly IAQ Comfort` 的热舒适评估则另按办公静坐代谢率 `_met_ = 1.2` 独立设定。Du Bois 体表面积经验式与几何躯干表面积对照如下。

$$\text{BSA} = 0.007184 \times H_{\text{cm}}^{0.725} \times W_{\text{kg}}^{0.425} = 0.007184 \times 108^{0.725} \times 60^{0.425} = 1.2199\text{ m}^2$$

| 人体几何与生理指标 | 计算值 |
| :--- | :---: |
| 躯干水密面板数量 | `9` |
| 躯干几何总表面积 | `1.2147 m²` |
| Du Bois 体表面积 BSA | `1.2199 m²` |
| 缩放后嘴部补丁尺寸 | `0.0612 m × 0.0408 m` |
| 缩放后嘴部补丁面积 | `0.0025 m²` |
| 嘴部中心世界坐标 | `(2.000, 2.115, 1.110) m` |
| 质量守恒平均呼气风速 | `0.0480 m/s` |
| 呼气 CO₂ 质量分数 | `0.068263` |

> [!NOTE]
> 画布上接入 `_transient_` 端口的 `Sinusoidal Breath` 开关默认为 `False`，但 `BF Carbonfly Manikin` 同时写入了默认呼吸频率元数据 `15.0 bpm`，即 $f = 0.25\text{ Hz}$、周期 $4.0\text{ s}$。下游启用 `transient` 瞬态模式时，写出器自动为 `occupant_1_mouth` 生成 OpenFOAM v13 `flowRateInletVelocity` 正弦入口，瞬时流量振幅为 $\pi \dot{V} _ E = 3.770 \times 10^{-4}\text{ m}^3/\text{s}$。在 $2.0\text{ s}$ 呼气半周期积分并除以 $4.0\text{ s}$ 后，时间平均流量仍等于 $7.2\text{ L/min}$。在 $2.0\text{ s}$ 吸气半周期内，`CO2` 与 `T` 的 `inletOutlet` 自动切为零梯度吸入周围空气。显式周期呼吸配置参见 [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)。

组件右侧 `faces` 端口输出 10 个补丁，与 `wall faces`、`inlet face` 及 `outlet face` 经 `Merge` 汇总为 `All Faces`，共计 18 个独立边界面。

### 2.3 轴测边界着色与中剖面拓扑

`BF Visualize by BC` 在求解前核查各面边界归属与法向朝向。Ladybug Tools 无头导出的轴测边界视图将东墙与南墙以半透明线框呈现，展示蓝色送风口、红色回风口、橙色 9 面人体与面向南侧的翠绿色嘴部补丁。过人体对称中轴 $X = 2.0\text{ m}$ 的垂直剖面图标注了房间尺度、风口投影、人体离地间隙 $0.20\text{ m}$、躯干高 $1.08\text{ m}$ 与嘴部高度 $Z = 1.11\text{ m}$。

![房间、顶部送回风与简化人体三维轴测边界条件着色图](assets/carbonfly-02a-mech-vent-human-transient/geom_bc_iso.svg)

![过人体中轴垂直剖面尺寸与边界拓扑示意图](assets/carbonfly-02a-mech-vent-human-transient/geom_section_yz.svg)

## 3. 贴体加密网格与瞬态配置

![自动网格、模型组装与 Carbonfly 瞬态属性配置 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_03_mesh_model_cfprops.png)

### 3.1 背景网格与瞬态属性

`BF Auto Mesh` 接收上游 `Mesh Envelope` 至 `_domain`，`cell_size_` 面板设为 `0.28`，`Construct Point` 坐标 `0.597`、`1.5`、`1.5` 接入 `loc_in_mesh_` 指定室内流体域种子点。该坐标沿用上游 `RWTH-E3D/carbonfly` 示例室内的自由流体域内部定位点，确保远离人体与全部围护壁面以供 `snappyHexMesh` 保留空气域。组件在房间外围预留两层缓冲网格，生成 `17 × 17 × 15` 六面体背景拓扑并连入 `BF SnappyHexMesh Settings`。`_n_procs_` 设为 `4` 开启四核并行，`castellated`、`snap` 与特征角保持默认。

`BF Model` 接收拍平后的 `All Faces` 与 `mesh_settings_`，`_study_type_` 设为 `indoor`，`_name_` 设为 `02a_simple_mech_vent_human_lod0_transient`。模型输出连入 `BF Carbonfly Properties` 与 `BF Visualize by BC`。

瞬态属性中 `_sim_mode_` 设为 `transient`，`_amb_co2_ppm_` 设为 `1000.0`，`_amb_temp_c_` 设为 `26.85`，`P1 Radiation` 设为 `True`，`_turbulence_` 设为 `RNGkEpsilon`。时间控制滑块 `End Time` 设为 `300 s`，初始步长 `_delta_t_` 设为 `0.05 s`，写盘间隔 `_write_int_` 设为 `5`。选择 `5 s` 间隔在 `300 s` 长时程瞬态算例中输出 `60` 帧三维场，用于平衡磁盘存储体量、后处理采样耗时与宏观浓度演化分辨率，该间隔对 `4.0 s` 呼吸周期的相位混叠影响见第 6.2 节局限性说明。

### 3.2 网格形态与质量统计

ParaView 无头渲染的 `Surface With Edges` 平行投影模式切取过人体中轴的 $X = 2.0\text{ m}$ 垂直剖面。全室网格中送回风口处为 `(2, 3)` 加密区，主体为均匀笛卡尔背景单元，人体周围呈现逐级加密过渡。

![过人体中轴全室计算网格 ParaView 无头渲染图](assets/carbonfly-02a-mech-vent-human-transient/mesh_full.png)

头部与嘴部局部放大图中，躯干 `(2, 3)` 加密层向面部前缘过渡至嘴部补丁 `(4, 5)` 加密层，局部网格尺寸降至约 $0.017\text{ m}$。在 $0.28\text{ m}$ 背景网格尺度下，高 $0.0408\text{ m}$ 的嘴部开孔轮廓保持完整。

![简化人体头部与嘴部高阶加密区局部放大 ParaView 无头渲染图](assets/carbonfly-02a-mech-vent-human-transient/mesh_zoom.png)

标准 `checkMesh` 检验结果与 18 个补丁的面数统计见下两表。总单元数为 `22,414`，六面体占比 `88.0%`，失败检查数为 `0`。流体域总容积 `36.6876 m³` 与理论净容积一致，`occupant_1_mouth` 保留 `8` 个边界网格面。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `22,414` |
| 六面体单元数 | `19,718` |
| 多面体过渡单元数 | `2,696` |
| 总面数 | `74,298` |
| 总顶点数 | `29,874` |
| 最大非正交角 | `39.58°` |
| 平均非正交角 | `9.27°` |
| 最大扭曲度 | `2.203` |
| 最大长宽比 | `4.113` |
| 最小单元体积 | `1.827e-06 m³` |
| 流体域总容积 | `36.6876 m³` |
| 标准 checkMesh 失败项 | `0` |

| 补丁分组 | 补丁名称 | 面数 |
| :--- | :--- | :---: |
| 房间围护 | `wall_0` 至 `wall_5` 共 6 面 | `5,515` |
| 顶部送风口 | `inlet` | `110` |
| 顶部回风口 | `outlet` | `100` |
| 人体前胸下段 | `occupant_1_body_front_bottom` | `288` |
| 人体前胸上段与两侧 | `front_top` 与 `front_left` 与 `front_right` | `109` |
| 人体背部与左右侧面 | `body_back` 与 `body_left` 与 `body_right` | `636` |
| 人体顶面与底面 | `occupant_1_body_top` 与 `body_bottom` | `115` |
| 人体嘴部呼气口 | `occupant_1_mouth` | `8` |

## 4. 瞬态求解与稀释平衡分析

![模型校验、WSL2 Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_04_validate_and_run_cf.png)

### 4.1 求解过程与质量守恒

`BF Carbonfly Properties` 输出连入 `BF Validate Model` 与 `BF Run Carbonfly`。打开文件时 `Validate` 默认开启以核对边界完备性与扩展属性。

启动计算时将 `Write Case` 与 `Run Solver` 设为 `True`，`Run Mesh` 与 `Stage ext4` 保持开启，自动执行建网、四核分区与 `0–300 s` 瞬态求解。`BF Run Carbonfly` 的 `run_` 端口支持三态控制，`0` 或 `False` 仅待机写盘，`1` 或 `True` 启动带实时残差监控的交互式 TUI 窗口，`2` 执行无窗口静默后台求解。右侧 `BF Check Mesh` 与 `BF Load Mesh` 从 `case_dir` 读取网格质量并载入 18 个补丁检查 `occupant_1_mouth` 完整性。

四核计算启用 `maxCo = 1.0` 自适应时间步，完成 `10,241` 个时间步抵达 $t = 300.009\text{ s}$，总耗时 `1,457.3 s`。步长在 `0.0215 s` 至 `0.1659 s` 之间调节，末步为 `0.0391 s`。全程最大库朗数 `1.381`，末步平均库朗数 `0.0336`、最大库朗数 `0.9907`。

末步残差为 `Ux = 4.36e-04`、`Uy = 3.53e-04`、`Uz = 3.16e-04`、`CO2 = 6.09e-04`、`h = 2.62e-04`、`G = 1.89e-05`、`k = 4.88e-04`、`epsilon = 1.92e-04`。末帧边界质量流量积分为入口流入 `0.116229 kg/s`，嘴部瞬时流入 `6.17e-06 kg/s`，出口流出 `0.116021 kg/s`，相对差值为 `0.1839%`。

### 4.2 全室稀释演化与单区箱式对照

下表对比 `0` 至 `300 s` 期间单区箱式解析解（平衡浓度 $C _ \infty = 456.33\text{ ppm}$，净容积名义时间常数 $\tau = 374.4\text{ s}$，表中参照列按毛容积近似 $\tau = 375.0\text{ s}$ 计算，两者差值小于 $0.4\text{ ppm}$）与三维瞬态全室体积均值及中轴切片统计值。

| 时刻 / s | 单区箱式 CO₂ / ppm | 全室体平均 CO₂ / ppm | 切片平均 CO₂ / ppm | 切片峰值 CO₂ / ppm | 全室体平均气温 / °C |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `1000.0` | `1000.0` | `1000.0` | `1000.0` | `26.85` |
| `50.00` | `932.2` | `924.4` | `932.9` | `25597.1` | `24.51` |
| `99.99` | `872.8` | `855.5` | `827.5` | `1892.5` | `23.26` |
| `149.99` | `820.9` | `797.4` | `827.0` | `28255.7` | `22.59` |
| `200.00` | `775.4` | `745.8` | `729.5` | `1452.9` | `22.23` |
| `250.00` | `735.5` | `702.3` | `730.2` | `26587.8` | `22.03` |
| `300.01` | `700.6` | `666.1` | `653.4` | `1379.1` | `21.92` |

全室体积平均二氧化碳浓度由初始 `1,000.0 ppm` 单调降至 `300.01 s` 时的 `666.1 ppm`，比单区箱式预测值低 `34.5 ppm`。同期全室体平均气温从 `26.85 °C` 降至 `21.92 °C`。由于天花板回风口位于人体正上方，体表上升热羽流将呼出的高浓度暖空气直接送入回风口排出，减少了向背景空间的二次掺混。

局部呼吸微环境呈现周期脉动特征。在 `50.00 s`、`149.99 s`、`250.00 s` 及抽检呼气峰 `265.00 s` 等呼气相时刻，嘴部前方 `-Y` 方向出现 `22,765` 至 `28,256 ppm` 的呼气核心。在 `99.99 s`、`200.00 s` 及末帧 `300.01 s` 等吸气结束过零点附近，前序呼气已上升并稀释至头顶热羽流中，切片峰值回落至 `1,379` 至 `1,893 ppm`。

## 5. 解耦时序采样与标准评估

![时间序列采样、七国 IAQ 分级与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_05_post_iaq_preview.png)

后处理阶段与流体求解解耦。上方泳道由滑块 `Slice X (m)` 设为 `2.0`，范围 `0.2` 至 `3.3`，经 `Construct Point`、`YZ Plane`、`Rectangle` 区间 `0 To 3.5` 乘 `0 To 3.0`、`Boundary Surfaces` 与 `Mesh Surface` 参数 `U = 24`、`V = 24` 生成 `576` 个规则采样单元。

网格接入 `BF Post Probe Grid`，`_name_` 设为 `cf_slice`，`_fields_` 设为 `CO2`、`T` 与 `U`。连同上游 `solution` 接入 `BF Probe Series`，开启 `Run Post` 后输出全部瞬态帧，并经 `List Item` 与 `Frame Index` 滑块切换时刻。落入人体躯干内部的 `8` 个面心自动置空并保留原有网格索引。

下方泳道共享 `LB Color Range` 索引 `0`（Ladybug 默认 `Original` 蓝绿黄红渐变色带）与 `LB Legend Parameters`。上支路 `BF Load Probe Result` 配合 `CFD Field` 列表切换 `CO2`、`T_C` 与 `U`，`Arrow Scale` 控制矢量箭头，`color_mode_` 设为 `1`（枚举涵盖 `0` 单元常色、`1` 连续平滑插值、`2` 格心点保留、`3` 邻域平滑显示）。

下支路 `BF Carbonfly IAQ Comfort` 设 `co2_unit_ = mass_fraction`，`_outdoor_co2_ = 400`，按 `IAQ Standard` 默认 `EN 16798-1` 评估七套国际标准。

同时按 Gagge (1986) 双节点模型参数 `_rh_ = 50.0`、`_met_ = 1.2`、`_clo_ = 0.5` 与 `_position_ = sitting` 输出 `SET`、`T_skin`、`T_core` 与 `PMV_Gagge`。右侧 `Stream Filter` 与 `LB Preview VisualizationSet` 配合 `IAQ / Comfort Metric` 切换视图字段。

## 6. 末帧流场切片与计算假设

### 6.1 末帧切片特征与七套标准占比

以下四张切片图取自末帧 $t = 300.01\text{ s}$ 的 $X = 2.0\text{ m}$ 垂直中剖面，采用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1` 连续着色无头导出。人体轮廓内部 `8` 个探针单元自动留白。

![末帧二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_CO2.svg)

![末帧空气温度切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_T.svg)

![末帧速度幅值切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_U.svg)

![末帧 Gagge 双节点标准有效温度切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_SET.svg)

二氧化碳切片中，左侧送风口下方形成低浓度新风下沉区，最低值 `398.3 ppm` 位于 `(2.0, 0.802, 2.812) m`。室内大部稀释至 `600` 至 `700 ppm`，截面均值 `653.4 ppm`，95 分位 `764.4 ppm`。人体头顶上方残留高浓度呼吸羽流，峰值 `1,379.1 ppm` 位于 `(2.0, 2.115, 1.562) m`，向回风口抬升。

空气温度与速度切片呈现两组浮力结构。左侧 `20.0 °C` 冷新风射流受负浮力加速，在 `(2.0, 0.656, 2.062) m` 处达到峰值 `0.317 m/s`，超过出口初速 `0.20 m/s`，撞地后贴壁流向人体脚下。

右侧 `34.7 °C` 人体形成高温边界层，前胸近壁测点 `34.41 °C`，头顶 `(2.0, 2.260, 1.312) m` 处形成 `24.87 °C` 暖核，以 `0.17` 至 `0.18 m/s` 上升至回风口。全截面均温 `22.07 °C`，均速 `0.1155 m/s`。

Gagge 双节点舒适切片中，全截面 `SET` 均值为 `21.32 °C`，范围 `18.80` 至 `33.86 °C`。`PMV_Gagge` 均值为 `-0.26`，范围 `-0.54` 至 `+2.74`。平均皮肤温度 `32.83 °C`，平均核心温度 `36.85 °C`。冷射流主轴局部 `SET` 为 `18.80 °C`，`PMV_Gagge` 为 `-0.54`。紧贴 `34.7 °C` 体表的近壁格点因处于热边界层内，局部 `SET` 与 `PMV_Gagge` 偏高。

末帧 `568` 个有效流体点在七套国际标准下的占比统计如下。

| 国际标准 | 达标与优良等级占比 | 关注与超标等级占比 |
| :--- | :---: | :---: |
| `EN 16798-1` 欧盟 | Category I `98.94%` | II `0.53%`，III `0.53%`，IV `0.00%` |
| `LEHB` 日本 | Acceptable `99.30%` | Unacceptable `0.70%` |
| `SS 554` 新加坡 | Acceptable `99.47%` | Unacceptable `0.53%` |
| `HK EPD` 中国香港 | Excellent `98.24%`，Good `1.06%` | Unacceptable `0.70%` |
| `UBA` 德国 | Safe `99.30%` | Conspicuous `0.70%`，Unacceptable `0.00%` |
| `DOSH` 马来西亚 | Acceptable `99.30%` | Unacceptable `0.70%` |
| `NBR` 巴西 | Acceptable `99.47%` | Unacceptable `0.53%` |

同构型稳态计算见 [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)，南墙自然通风瞬态工况见 [自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)。

### 6.2 计算假设与边界限制

> [!NOTE]
> 人体采用坐姿简化长方体 LOD0 与 `mouth_scale = 10.0` 缩放嘴部补丁。体流量保持守恒，但放大面积会降低出口初始射流动量与穿透距离，模型仅表征大尺度通风稀释、热羽流卷吸与呼吸区宏观浓度。

> [!NOTE]
> 本算例尚未针对 `cell_size_` 开展多套连续加密的网格独立性检验。`write_int_` 设为 `5 s`，采样时间间隔高于 `4.0 s` 呼吸周期内的亚秒级波形变化分辨率。

## 参考文献

- Huang, Q., et al. (2026). *Carbonfly: An integrated indoor CFD simulation tool for CO₂ dispersion and thermal comfort in Grasshopper/OpenFOAM*. SoftwareX, RWTH Aachen University (E3D). Repository [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Du Bois, D., & Du Bois, E. F. (1916). *A formula to estimate the approximate surface area if height and weight be known*. Archives of Internal Medicine, 17(6), 863–871.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings*.

## 相关页面

- [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md)
- [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)
- [自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)
- [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)
- [案例总览](Case-Index.md)

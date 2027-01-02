# 机械通风与简化人体瞬态耦合仿真

顶棚送入新风时，室内 CO₂ 总体下降，人体面前却可能反复出现高浓度气团。全室平均浓度主要反映新风量和排放量的相对大小，口部附近的读数还受呼吸方向与体表热羽流影响。本例在送风口和回风口下方布置一名坐姿人体，分别考察这两种尺度上的变化。

本文以 Grasshopper 案例 [`examples/grasshopper/carbonfly/02a_simple_mech_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/02a_simple_mech_vent_human_lod0_transient.gh) 为对象。

该算例对应亚琛工业大学能源效率与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D) 开源项目 `RWTH-E3D/carbonfly` 的机械通风与简化人体瞬态配置。

画布中的 `BF Carbonfly Manikin` 默认将 `Sinusoidal Breath` 设为 `False` 以施加 `7.2 L/min` 恒定呼气，便于单独考察瞬态房间换气稀释过程。下文第 4 节与第 6 节展示的 300 秒完整演化数据集则采用 `standard` 自适应步长配置并启用 `15 bpm` 正弦周期呼吸，可用于同时观察全室稀释与不同呼吸相位下的口部浓度脉动。若需严格对比恒定呼气与正弦呼吸的近场差异，应固定房间、风量与求解方案，仅切换 `Sinusoidal Breath`。[无排放混合室瞬态案例](Case-Carbonfly-01a-Mech-Vent-Transient.md)对应不同的房间尺度与高换气工况。

## 1. 人体排放与单区稀释模型

### 1.1 计算域、人体尺寸与边界设定

计算域为长 $L_x = 3.5\text{ m}$、宽 $L_y = 3.5\text{ m}$、高 $L_z = 3.0\text{ m}$ 的室内房间，几何包络容积 $36.75\text{ m}^3$。天花板 $z = 3.0\text{ m}$ 对称开设两处 $0.70\text{ m} \times 0.70\text{ m}$ 的方形风口，单口面积 $0.49\text{ m}^2$。

送风口位于 $x \in [1.75, 2.45]\text{ m}$、 $y \in [0.35, 1.05]\text{ m}$，以竖直向下速度 $(0, 0, -0.2)\text{ m/s}$ 送入 $20.0\ ^\circ\text{C}$、 $400\text{ ppm}$ 新风。回风口位于 $x \in [1.75, 2.45]\text{ m}$、 $y \in [2.10, 2.80]\text{ m}$，设为压力出口。当前默认瞬态方案按静止空气柱处理出口压力。六面围护壁面设为 $22.0\ ^\circ\text{C}$ 恒温无滑移壁面，热辐射表面发射率为 $0.98$。

房间偏北侧放置一名面向南侧 $-Y$ 方向的坐姿简化人体 LOD0 Manikin。`BF Carbonfly Manikin` 默认面向站姿成人建模，默认肩宽 $0.40\text{ m}$、身高 $1.70\text{ m}$、体表温度 $34.0\ ^\circ\text{C}$、呼气浓度 $38{,}000\text{ ppm}$；本例画布对照上游 `RWTH-E3D/carbonfly` 基准覆写为坐姿人体参数，脚部基准点位于 $(2.0, 2.2, 0.2)\text{ m}$，肩宽 $W = 0.34\text{ m}$，胸厚由代码按 $D = \max(0.05, 0.5W)$ 自动取为 $0.17\text{ m}$，总高 $H = 1.08\text{ m}$，占据高度区间 $z \in [0.20, 1.28]\text{ m}$，体表恒温 $34.7\ ^\circ\text{C}$，即 $307.85\text{ K}$。人体扣除固体体积为 $0.0624\text{ m}^3$，室内净流体体积为 $V = 36.6876\text{ m}^3$。

嘴部中心距头顶垂直距离 `stv_height` 为 $0.17\text{ m}$，世界坐标 $(2.0, 2.115, 1.11)\text{ m}$。肺分钟通气量取静息典型值 $\dot{V} _ E = 7.2\text{ L/min} = 1.2 \times 10^{-4}\text{ m}^3/\text{s}$，呼出气体温度 $36.0\ ^\circ\text{C}$，即 $309.15\text{ K}$，二氧化碳体积分数设为 $46{,}000\text{ ppm}$。初始时刻全室静止，空气初始温度 $26.85\ ^\circ\text{C}$，即 $300.0\text{ K}$，初始二氧化碳浓度为 $1{,}000\text{ ppm}$。

### 1.2 多组分控制方程与单区箱式基准

OpenFOAM Foundation v13 `multicomponentFluid` 求解器将室内空气建模为干空气与二氧化碳的二元理想气体混合物，热物性参考绝对压力采用 Carbonfly 默认工程基准 $p _ {\text{ref}} = 100{,}000\text{ Pa}$，区别于海平面标准大气压 $101{,}325\text{ Pa}$。干空气摩尔质量取 $M _ {\text{air}} = 28.9647\text{ kg/kmol}$、定压比热容 $c _ {p,\text{air}} = 1005\text{ J/(kg K)}$，二氧化碳摩尔质量取 $M _ {\text{CO} _ 2} = 44.01\text{ kg/kmol}$、定压比热容 $c _ {p,\text{CO} _ 2} = 844\text{ J/(kg K)}$，动力黏度遵循 Sutherland 公式。求解器在可压缩浮力瞬态框架下联立 RNG $k\text{-}\varepsilon$ 湍流模型与 P1 辐射模型求解连续性方程、动量方程、显焓与动能耦合能量方程、二氧化碳质量分数 $Y _ {\text{CO} _ 2}$ 输运方程、二元理想气体状态方程以及入射辐射强度 $G$ 输运方程。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\frac{\partial (\rho h)}{\partial t} + \nabla \cdot (\rho \mathbf{u} h) + \frac{\partial (\rho K)}{\partial t} + \nabla \cdot (\rho \mathbf{u} K) - \frac{\partial p}{\partial t} = \nabla \cdot \left[\left(\alpha + \frac{\mu_t}{Pr_t}\right)\nabla h\right] + \rho \mathbf{u} \cdot \mathbf{g} + S_{\text{rad}}$$

$$\frac{\partial (\rho Y_{\text{CO}_2})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{Sc_t}\right)\nabla Y_{\text{CO}_2}\right]$$

$$\rho = \frac{p}{R_u T \left(Y_{\text{CO}_2}/M_{\text{CO}_2} + (1 - Y_{\text{CO}_2})/M_{\text{air}}\right)}$$

$$-\nabla \cdot \left(\frac{1}{3\kappa}\nabla G\right) = \kappa (4\sigma T^4 - G), \qquad S_{\text{rad}} = \kappa (G - 4\sigma T^4)$$

式中 $p _ {\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$ 为扣除静水压头后的修正压力，重力加速度 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$，通用气体常数 $R_u = 8314.46\text{ J/(kmol K)}$，Stefan-Boltzmann 常数 $\sigma = 5.67037 \times 10^{-8}\text{ W/(m}^2\text{ K}^4\text{)}$，$K = \frac{1}{2}\lvert\mathbf{u}\rvert^2$ 为比动能。能量方程中的层流与湍流热扩散率之和 $\alpha + \mu_t / Pr_t$ 以及组分方程中的有效扩散率 $\rho D _ {\text{CO} _ 2} + \mu_t / Sc_t$ 均采用质量基动态扩散率量纲 $\text{kg/(m}\cdot\text{s)}$，湍流施密特数取 $Sc_t = 0.7$，湍流普朗特数取 $Pr_t = 0.85$。P1 辐射模块沿用 Carbonfly 默认简化参数，壁面 Marshak 发射率设为 $0.98$ 且介质吸收系数 $\kappa$ 设为 $0.98\text{ m}^{-1}$，用于灰体壁面热辐射耦合近似，并不代表干燥洁净空气的真实红外吸收系数。

体积分数 $x _ {\text{CO} _ 2} = C _ {\text{ppm}} \times 10^{-6}$ 换算至质量分数 $Y _ {\text{CO} _ 2}$ 遵循摩尔质量加权关系。送风 $400\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{in}} = 6.0765 \times 10^{-4}$，室内初始 $1{,}000\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,0} = 1.5186 \times 10^{-3}$，人体呼气 $46{,}000\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{mouth}} = 6.8263 \times 10^{-2}$。

$$Y_{\text{CO}_2} = \frac{x_{\text{CO}_2} M_{\text{CO}_2}}{x_{\text{CO}_2} M_{\text{CO}_2} + (1 - x_{\text{CO}_2}) M_{\text{air}}}$$

当开启正弦呼吸周期时，底层 `flowRateInletVelocity` 施加瞬时体积流量 $\dot{V} _ {\text{mouth}}(t) = \pi \dot{V} _ E \sin(2\pi f t)$，其中 $f = 15/60 = 0.25\text{ Hz}$，前半周期呼气、后半周期吸气。对单个周期的呼气半波积分可得 $\frac{1}{T}\int_0^{T/2} \pi \dot{V} _ E \sin(2\pi f t)\,\mathrm{d}t = \dot{V} _ E$，即全周期平均呼气通气量仍严格等于 $\dot{V} _ E = 7.2\text{ L/min}$；吸气半波经 `inletOutlet` 零梯度出流抽回口部前方近场空气。

单区常密度充分混合箱式模型用于提供全局稀释基准。送风体积流量为 $\dot{V} _ {\text{sup}} = 0.49 \times 0.2 = 0.098\text{ m}^3/\text{s}$，换气次数 $\text{ACH} = 3600\dot{V} _ {\text{sup}}/V \approx 9.62\text{ h}^{-1}$，按净流体体积计算的名义时间常数为 $\tau = V / \dot{V} _ {\text{sup}} = 36.6876 / 0.098 \approx 374.4\text{ s}$，若按房间毛容积 $36.75\text{ m}^3$ 估算则为 $375.0\text{ s}$，两者在 $300\text{ s}$ 处的箱式预测差值不足 $0.4\text{ ppm}$。将呼吸视为净排放率 $\dot{V} _ {\text{CO} _ 2} = \dot{V} _ E x _ {\text{exh}}$ 的持续源项，常密度稳态平衡浓度 $C _ \infty$ 与瞬态稀释曲线 $C(t)$ 如下。

$$C_\infty = C_{\text{sup}} + \frac{\dot{V}_{\text{CO}_2}}{\dot{V}_{\text{sup}}} = 400 + \frac{1.2 \times 10^{-4} \times 46{,}000}{0.098} \approx 456.33\text{ ppm}$$

$$C(t) = C_\infty + (C_0 - C_\infty)\exp\left(-\frac{t}{\tau}\right)$$

在可压缩控制体中，考虑全局质量守恒 $\frac{\mathrm{d}M _ {\text{room}}}{\mathrm{d}t} = \dot{m} _ {\text{in}} + \dot{m} _ {\text{mouth}} - \dot{m} _ {\text{out}}$ 与全局组分质量平衡，当体系趋近稳态且口部恒定呼气时，排风口质量流量加权平衡质量分数须满足 $Y _ {\text{out,bulk}} = (\dot{m} _ {\text{in}} Y _ {\text{in}} + \dot{m} _ {\text{mouth}} Y _ {\text{mouth}}) / (\dot{m} _ {\text{in}} + \dot{m} _ {\text{mouth}})$，该极限平衡态与通风排污效率的系统分析见 [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)。本例仿真时长 `300 s` 约为名义时间常数的 `0.80` 倍，按净容积估算末时刻箱式浓度为 `700.3 ppm`，按房间毛容积估算为 `700.6 ppm`，两者均远高于 `456.33 ppm` 的长期平衡值，因此在五分钟时段内应着重考察瞬态稀释轨迹而非将末帧视作稳态平衡。

## 2. 房间围护与简化人体搭建

在米制单位的 Rhino 8 文档中打开 [`02a_simple_mech_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/02a_simple_mech_vent_human_lod0_transient.gh)。全部写出、求解与后处理开关默认保持关闭状态。

### 2.1 房间包络与顶部送回风边界

![房间包络与顶部送回风边界 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_01_room_and_hvac.png)

最上方泳道使用原生 `Domain Box` 输入区间 `0 To 3.5`、`0 To 3.5` 与 `0 To 3.0` 构造包络体，接入 `BF Room` 的 `_geo` 端口，面板 `room_env` 接入 `_name_`。该对象向自动网格组件传递背景网格边界。

下方三条边界泳道分别构建六面围护壁面、送风口与回风口。天花板在 $z = 3.0\text{ m}$ 处经原生 `Boundary Surfaces` 从外框矩形扣出两处风口内孔，避免共面重叠。第一条泳道将 `Room Walls (6)` 接入 `BF Face`，`_name_` 设为 `wall`，恒温 `22.0` 的 `BF Wall` 连入 `_bc_`，加密范围 `_refine_min_` 与 `_refine_max_` 设为 `1` 和 `2`。

第二条泳道将滑块 `U_in (m/s)` 取值 `-0.2`，范围 `-1.5` 至 `-0.05`，经原生 `Unit Z` 输出矢量 `(0, 0, -0.2)` 接入 `BF HVAC Inlet` 的 `_velocity_` 端口。`_role_` 设为 `supply`，`_supply_temp_c_` 设为 `20.0`，`co2_ppm_` 设为 `400`，入口湍流强度 $I$ 与混合长度 $l$ 保留默认 `0.08` 与 `0.05 m`，底层按 $k = 1.5(UI)^2$ 与 $\varepsilon = C_\mu^{3/4} k^{3/2} / l$ 换算入口湍流参数，其中 $C_\mu = 0.09$。

输出连入 `Inlet Patch` 的 `BF Face`，`_name_` 设为 `inlet`，`_type_` 设为 `Inlet`，加密等级 `2` 至 `3`。第三条泳道将 `_role_` 为 `return` 的 `BF HVAC Inlet` 绑定至 `Outlet Patch` 的 `BF Face`，`_name_` 设为 `outlet`，`_type_` 设为 `Outlet`，加密等级 `2` 至 `3`。

### 2.2 参数化简化人体与呼气边界

![简化人体参数化构造与全模型面汇总 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_02_lod0_manikin.png)

`BF Carbonfly Manikin` 基于纯 `ladybug_geometry` 生成 9 个水密无重叠躯干补丁与 1 个嘴部呼气补丁，全部面片法向朝外。躯干默认加密等级为 `(2, 3)`，嘴部默认加密等级为 `(4, 5)`。

左侧 `Construct Point` 以坐标 `2.0`、`2.2`、`0.2` 接入 `_base_pt_`。`_name_` 设为 `occupant_1`，`_width_`、`_height_` 与 `_stv_height_` 分别设为 `0.34`、`1.08` 与 `0.17`。

`_angle_` 设为 `180.0`，使面部朝向由默认 $+Y$ 转向 $-Y$。热学与呼吸输入包括 `_body_temp_c_ = 34.7`、`_exhale_temp_c_ = 36.0`、`_exhale_co2_ = 46000`、`_breath_rate_ = 7.2` 与 `_weight_kg_ = 60.0`。

在 `BF Carbonfly Manikin` 中，未缩放基准口腔面积按活动等级对应 `light` 的 $1.2 \times 10^{-4}\text{ m}^2$、`medium` 的 $1.8 \times 10^{-4}\text{ m}^2$ 与 `heavy` 的 $2.5 \times 10^{-4}\text{ m}^2$。若在 `0.28 m` 背景网格下直接离散原始口孔，极易在贴体切割中被吞并，因此画布选取 `heavy` 等级并配合 `_mouth_scale_ = 10.0` 将嘴部按 `1.5` 宽高比放大至 $0.0025\text{ m}^2$，即宽 $0.0612\text{ m}$、高 $0.0408\text{ m}$，由前胸四块无重叠矩形面围绕构成水密棱柱。呼吸通气量同时显式覆写为静息典型值 $\dot{V} _ E = 7.2\text{ L/min}$ 而非重体力通气量，组件保持该体积流量守恒并折算平均呼气风速 $U _ {\text{mouth}} = \dot{V} _ E / A _ {\text{mouth}} = 0.0480\text{ m/s}$；嘴部入口湍流强度默认设为 `0.1`，混合长度设为 `0.015 m`。下游 `BF Carbonfly IAQ Comfort` 的热舒适评估则另按办公静坐代谢率 `_met_ = 1.2` 独立设定。Du Bois 体表面积经验式与几何躯干表面积对照如下。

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
> `BF Carbonfly Manikin` 的 `_transient_` 接入 `Sinusoidal Breath`，本例设为 `False`。房间流场随时间推进，嘴部按 7.2 L/min 恒定呼气。保留的 15 bpm 频率只在开启正弦呼吸时生效。需要观察吸气和呼气交替时，见[动态呼吸案例](Case-Carbonfly-05-Dynamic-Respiration.md)。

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

瞬态属性中 `_sim_mode_` 设为 `transient`，`_amb_co2_ppm_` 设为 `1000.0`，`_amb_temp_c_` 设为 `26.85`，`P1 Radiation` 设为 `True`，`_turbulence_` 设为 `RNGkEpsilon`。画布输入 `_end_time_ = 300`、`_delta_t_ = 0.05` 与 `_write_int_ = 5`，单位为秒。当 `BF Run Carbonfly` 的 `_numerics_` 留空时，面向 OpenFOAM Foundation v13 瞬态多组分算例的默认配置自动解析为 `transient-v13`，将初始步长与自适应步长上限收紧至 `0.005 s`、目标最大库朗数收紧至 `0.5`，并在法向恒定呼气口上启用 `flowRateInletVelocity` 以在离散网格面积上保持精确体积流量。5 秒写盘间隔用于记录房间尺度的浓度演化。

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

## 4. 全室稀释与口部浓度波动

![模型校验、WSL2 Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_04_validate_and_run_cf.png)

### 4.1 求解过程与质量守恒

`BF Carbonfly Properties` 输出连入 `BF Validate Model` 与 `BF Run Carbonfly`。打开文件时 `Validate` 默认开启以核对边界完备性与扩展属性。

保留 `Run Mesh` 和 `Stage ext4`，依次开启 `Write Case` 与 `Run Solver`。建网后，从 `case_dir` 接到 `BF Check Mesh` 和 `BF Load Mesh`。在本例的 `18` 个补丁中找到 `occupant_1_mouth`，检查它是否位于面向房间的一侧。若口部未保留下来，先处理局部网格，延长计算时间无法补回丢失的呼气边界。

本例在求解配置与呼吸波形之间具有清晰边界。当 `_numerics_` 留空时，组件默认采用 `transient-v13` 严格步长方案，以 `maxDeltaT = 0.005 s`、`maxCo = 0.5`、`GAMG` 压力求解器、最多 50 轮 PIMPLE 外校正与 `prghUniformDensityHydrostaticPressure` 出口对每个时间步执行 `1e-5` 初始残差核查，同时当前画布默认将 `Sinusoidal Breath` 设为 `False` 以施加恒定呼气。下文 4.2 节与第 6 节给出的 300 秒完整演化数据集则基于 `standard` 自适应步长配置并启用 `15 bpm` 正弦周期呼吸求得，其时间步受控于 `maxCo = 1.0`、`maxDeltaT = 0.2 s` 与 `nOuterCorrectors = 2`。按当前画布默认恒定呼气配置复算时，全室稀释主趋势一致，但口部瞬时流量及近场峰值不再出现吸气回落，复算判读方法见 [建模与核验方法](Guide-Methodology.md)。

该 `standard` 配置下的 300 秒四核并行计算完成 `10,241` 个自适应时间步，抵达 $t = 300.009\text{ s}$，挂钟耗时 `1,457.3 s`。步长在 `0.0215 s` 至 `0.1659 s` 之间调节，末步为 `0.0391 s`。全程最大库朗数 `1.381`，末步平均库朗数 `0.0336`、最大库朗数 `0.9907`。

末步残差为 `Ux = 4.36e-04`、`Uy = 3.53e-04`、`Uz = 3.16e-04`、`CO2 = 6.09e-04`、`h = 2.62e-04`、`G = 1.89e-05`、`k = 4.88e-04`、`epsilon = 1.92e-04`。末帧边界质量流量积分为入口流入 `0.116229 kg/s`，嘴部瞬时流入 `6.17e-06 kg/s`，出口流出 `0.116021 kg/s`，进出口净质量差占比为 `0.1839%`。

### 4.2 全室稀释演化与单区箱式对照

下表对比 `0` 至 `300 s` 期间常密度单区箱式解析解与三维瞬态全室体积均值及中轴切片统计值。箱式曲线平衡浓度为 $C _ \infty = 456.33\text{ ppm}$，按净容积计算的名义时间常数为 $\tau = 374.4\text{ s}$，表中参照列按房间毛容积近似 $\tau = 375.0\text{ s}$ 计算，两者在全时段差值小于 $0.4\text{ ppm}$。

| 时刻 / s | 单区箱式 CO₂ / ppm | 全室体平均 CO₂ / ppm | 切片平均 CO₂ / ppm | 切片峰值 CO₂ / ppm | 全室体平均气温 / °C |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `1000.0` | `1000.0` | `1000.0` | `1000.0` | `26.85` |
| `50.00` | `932.2` | `924.4` | `932.9` | `25597.1` | `24.51` |
| `99.99` | `872.8` | `855.5` | `827.5` | `1892.5` | `23.26` |
| `149.99` | `820.9` | `797.4` | `827.0` | `28255.7` | `22.59` |
| `200.00` | `775.4` | `745.8` | `729.5` | `1452.9` | `22.23` |
| `250.00` | `735.5` | `702.3` | `730.2` | `26587.8` | `22.03` |
| `300.01` | `700.6` | `666.1` | `653.4` | `1379.1` | `21.92` |

全室平均浓度在 `300.01 s` 降至 `666.1 ppm`，比表中常密度单区箱式预测低 `34.5 ppm`，同期体平均气温由 `26.85 °C` 降至 `21.92 °C`。对照非等温可压缩控制体守恒关系，该偏低幅度由三项物理机制共同促成。第一，`20.0 °C` 送风空气密度高于初始 `26.85 °C` 与冷却过程中的室内平均空气密度，密度比 $\rho _ {\text{in}} / \bar{\rho} _ {\text{room}}$ 由初期约 `1.023` 渐降至末期约 `1.007`，带来约 `1%` 的质量换气率抬升，使理想混合值略微下移。第二，占据主导地位的是置换型气流组织，冷新风自南侧送风口下沉并沿地板向北推进，而 `34.7 °C` 人体热羽流将 `36.0 °C` 呼气与周围较高浓度空气直接向上输运至正上方回风口，使排风口流量加权浓度持续高于全室体均浓度，从而提高单位排风的污染物清除效率。第三，在该 `15 bpm` 交替呼吸数据集中，吸气半周期通过 `inletOutlet` 边界回吸部分口部前方高浓度气团，也在周期平均意义上降低了进入房间主体区的净二氧化碳增量。

再看切片峰值。`50.00 s`、`149.99 s`、`250.00 s` 和另行抽查的 `265.00 s`，嘴部前方出现 `22,765` 至 `28,256 ppm` 的高浓度气团，而 `99.99 s`、`200.00 s` 与 `300.01 s` 的切片峰值仅为 `1,379` 至 `1,893 ppm`。在 `15 bpm` 即每周期 `4 s` 的正弦呼吸下，相隔 `5 s` 的写盘间隔恰好跨越 `1.25` 个周期，导致相邻采样帧之间产生四分之一周期的频闪相位漂移；比较 `50 s` 与 `100 s` 时，两帧相位相差半个周期，分别落入呼气波峰与吸气波谷。若需在固定呼吸相位上对比不同时刻，应选取间隔为 `20 s` 整数倍的帧并按实际写盘时刻复核。

## 5. 呼吸区时序采样与分级

![时间序列采样、IAQ 分级与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/carbonfly-02a-mech-vent-human-transient/gh_snippet_05_post_iaq_preview.png)

后处理阶段与流体求解解耦。上方泳道由滑块 `Slice X (m)` 设为 `2.0`，范围 `0.2` 至 `3.3`，经 `Construct Point`、`YZ Plane`、`Rectangle` 区间 `0 To 3.5` 乘 `0 To 3.0`、`Boundary Surfaces` 与 `Mesh Surface` 参数 `U = 24`、`V = 24` 生成 `576` 个规则采样单元。

网格接入 `BF Post Probe Grid`，`_name_` 设为 `cf_slice`，`_fields_` 设为 `CO2`、`T` 与 `U`。连同上游 `solution` 接入 `BF Probe Series`，开启 `Run Post` 后输出全部瞬态帧，并经 `List Item` 与 `Frame Index` 滑块切换时刻。落入人体躯干内部的 `8` 个面心自动置空并保留原有网格索引。

下方泳道共享 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`，前者对应 Ladybug 默认 `Original` 蓝绿黄红渐变色带。上支路 `BF Load Probe Result` 配合 `CFD Field` 列表切换 `CO2`、`T_C` 与 `U`，`Arrow Scale` 控制矢量箭头，`color_mode_` 设为 `1` 以启用连续平滑插值，该端口枚举涵盖 `0` 单元常色、`1` 连续平滑插值、`2` 格心点保留与 `3` 邻域平滑显示。

下支路 `BF Carbonfly IAQ Comfort` 设 `co2_unit_ = mass_fraction`，`_outdoor_co2_ = 400`，按 `IAQ Standard` 默认 `EN 16798-1` 评估七套国际标准。

同时按 Gagge (1986) 双节点模型参数 `_rh_ = 50.0`、`_met_ = 1.2`、`_clo_ = 0.5` 与 `_position_ = sitting` 输出 `SET`、`T_skin`、`T_core` 与 `PMV_Gagge`。右侧 `Stream Filter` 与 `LB Preview VisualizationSet` 配合 `IAQ / Comfort Metric` 切换视图字段。

## 6. 送风射流与人体上方的残余气团

### 6.1 末帧切片特征与七套标准占比

以下四张切片图取自末帧 $t = 300.01\text{ s}$ 的 $X = 2.0\text{ m}$ 垂直中剖面，采用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1` 连续着色无头导出。人体轮廓内部 `8` 个探针单元自动留白。

![末帧二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_CO2.svg)

![末帧空气温度切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_T.svg)

![末帧速度幅值切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_U.svg)

![末帧 Gagge 双节点标准有效温度切片 Ladybug Tools 可视化图](assets/carbonfly-02a-mech-vent-human-transient/field_SET.svg)

二氧化碳切片中，左侧送风口下方形成低浓度新风下沉区，最低值 `398.3 ppm` 位于 `(2.0, 0.802, 2.812) m`。室内大部稀释至 `600` 至 `700 ppm`，截面均值 `653.4 ppm`，95 分位 `764.4 ppm`。人体头顶上方残留高浓度呼吸羽流，峰值 `1,379.1 ppm` 位于 `(2.0, 2.115, 1.562) m`，向回风口抬升。

最低读数比送风低 `1.7 ppm`。在初始浓度和呼气浓度都高于送风的条件下，应先对照邻近计算单元的原始组分值，检查输运离散与插值是否出现下冲。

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

人体采用九面水密坐姿简化棱柱 LOD0 与 `mouth_scale = 10.0` 缩放嘴部补丁。该设置在保持呼吸体积流量守恒的同时将出口平均流速降至 `0.0480 m/s`，削弱了口腔初始射流动量与水平穿透距离，因此模型用于表征大尺度通风稀释、体表热羽流卷吸与呼吸区宏观浓度，不用于还原未缩放真实口腔高速射流核心区。

本例基于 `22,414` 单元单一贴体网格完成计算，尚未开展网格加密独立性与 `transient-v13` 全程 300 秒步长收敛对比。此外，第 4 节与第 6 节的 `15 bpm` 正弦呼吸基准数据集写盘间隔为 `5 s`，长于 `4 s` 呼吸周期，相邻输出帧存在频闪相位漂移，若需高时间分辨率重构单次呼吸波形，应按 [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md) 将写盘间隔缩小至周期的十分之一以下。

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

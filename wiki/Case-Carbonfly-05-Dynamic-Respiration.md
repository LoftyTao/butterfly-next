# 正弦呼吸的口部流量与头顶浓度

口部已经开始吸气，头顶的 CO₂ 浓度却仍在上升。要解释这段时间差，需要分别看口部的流向和上方测点的读数。前者由呼吸边界给定，后者取决于气团从嘴部到测点经历的输运与混合。本例在低速顶送风房间内布置一名坐姿人体，用同一条垂直剖面追踪这两个过程。恒定呼气的设置见[机械通风与人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)。

打开 Grasshopper 案例 [`05_dynamic_respiration.gh`](../examples/grasshopper/carbonfly/05_dynamic_respiration.gh)，先由分钟通气量与呼吸频率导出单次潮气量与正弦波形参数，再用当前默认 `transient-v13` 与可选 `transient-robust` 方案下的首个 `5 s` 周期记录核查口部通量积分与逐步收敛。后半篇结合早期 `120 s` 归档计算保存的流场切片，剖析呼出气团随人体热羽流上移引起的相位延迟与局部空气品质变化。两组数据对应不同的网格与时间步设定，各自的前提条件在对应章节分别说明。

本例参考 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building 的开源项目 [Carbonfly](https://github.com/RWTH-E3D/carbonfly)，代谢参数参考 Persily & De Jonge (2017)。

## 1. 呼吸波形与房间 CO₂ 收支

### 计算域与正弦呼吸人体

计算域长 $L_x = 4.0\text{ m}$、宽 $L_y = 4.0\text{ m}$、高 $L_z = 3.0\text{ m}$，包络容积为 $48.00\text{ m}^3$。天花板 $z = 3.0\text{ m}$ 处设有两处边长 $0.60\text{ m}$ 的正方形风口，单口面积 $0.36\text{ m}^2$。送风口位于 $x \in [2.0, 2.6]\text{ m}$ 与 $y \in [0.667, 1.267]\text{ m}$，速度为 $(0, 0, -0.05)\text{ m/s}$，温度 $20.0\ ^\circ\text{C}$，二氧化碳 $400\text{ ppm}$。回风口位于 $x \in [2.0, 2.6]\text{ m}$ 与 $y \in [2.667, 3.267]\text{ m}$，设为压力出口。当前默认瞬态方案按静止空气柱处理该出口的参考压力。六面围护壁面均设为 $22.0\ ^\circ\text{C}$ 恒温无滑移，热辐射发射率 $0.98$。

房间偏北侧布置一名面向南侧 $-Y$ 的坐姿 LOD0 人体。脚部基点位于 $(2.35, 2.80, 0.20)\text{ m}$，肩宽 $W = 0.40\text{ m}$，胸厚 $D = 0.5W = 0.20\text{ m}$，总高 $H = 1.055\text{ m}$，占据 $z \in [0.20, 1.255]\text{ m}$。体表恒温 $34.4\ ^\circ\text{C}$，扣除固体体积 $0.0844\text{ m}^3$ 后净流体容积为 $V = 47.9156\text{ m}^3$。

嘴部中心位于 $(2.35,2.70,1.085)\ \mathrm m$，距头顶 `0.17 m`。画布沿用 Carbonfly 示例的体表温度 `34.4 °C` 和呼气温度 `36.9 °C`。初始空气静止，温度为 `22.0 °C`，CO₂ 浓度为 `800 ppm`。

本例参考 Persily & De Jonge (2017)，取 `1.4 met` 活动水平下的 CO₂ 产率 `0.0056 L/s`。将分钟通气量 `7.2 L/min` 换成 `0.12 L/s`，两者相除得到 `0.046667`。画布据此指定呼气浓度为 `46,667 ppm`。计算一个周期内实际进入房间的净排放量时，还要扣除吸气带走的 CO₂。

### 瞬态多组分与正弦边界方程

OpenFOAM v13 的 `multicomponentFluid` 求解器求解干空气与二氧化碳二元理想气体方程组，联立 RNG $k\text{-}\varepsilon$ 湍流闭合与 P1 入射辐射强度 $G$。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \boldsymbol{\tau}_{\text{eff}}$$

$$\frac{\partial (\rho Y_{\text{CO2}})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO2}}) = \nabla \cdot \left[\left(\rho D_{\text{CO2}} + \frac{\mu_t}{\text{Sc}_t}\right)\nabla Y_{\text{CO2}}\right]$$

按 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与 $M _ {\text{CO2}} = 44.01\text{ g/mol}$ 换算，送风 $400\text{ ppm}$ 对应质量分数 $6.0765 \times 10^{-4}$，初始 $800\text{ ppm}$ 对应 $1.21504 \times 10^{-3}$，呼气 $46{,}667\text{ ppm}$ 对应 $6.9229 \times 10^{-2}$。

将 `Freq (bpm)` 设为 `12`，对应呼吸频率 $f = 12/60 = 0.20\text{ Hz}$、呼吸周期 $T_{\text{resp}} = 1/f = 5.0\text{ s}$ 与角频率 $\omega = 2\pi f = 2\pi / 5 = 0.4\pi\text{ rad/s}$。以呼气进入流体域为正，嘴部边界 `occupant_1_mouth` 通过 OpenFOAM v13 原生 `flowRateInletVelocity` 的 `sine` 函数给定瞬时体积流量 $Q(t)$，并按实际离散口部面积 $A_{\text{mouth}}$ 换算为沿流体域内法向的均匀法向速度 $u_n(t)$。式中 $\dot{V}_E = 7.2\text{ L/min} = 1.2 \times 10^{-4}\text{ m}^3/\text{s}$ 为按完整呼吸周期折算的平均呼出流量。

$$Q(t) = Q_{\text{peak}} \sin(\omega t) = \pi \dot{V}_E \sin\!\left(\frac{2\pi t}{T_{\text{resp}}}\right) = 3.770 \times 10^{-4} \sin(0.4\pi t)\ \text{m}^3/\text{s}, \qquad u_n(t) = \frac{Q(t)}{A_{\text{mouth}}}$$

振幅系数中出现 $\pi$，是因为分钟通气量 $\dot{V}_E$ 仅统计呼气半周期累计排出的气体体积，而对称正弦波在半周期内的平均值为峰值的 $2/\pi$、在整周期内呼气半波的时间均值为峰值的 $1/\pi$。对呼气半周期 $t \in [0, T_{\text{resp}}/2]$ 积分，可得单次呼吸潮气量 $V_T$ 与分钟通气量的精确数学关系。

$$V_T = \int_0^{T_{\text{resp}}/2} Q(t)\,\mathrm{d}t = \pi \dot{V}_E \int_0^{T_{\text{resp}}/2} \sin\!\left(\frac{2\pi t}{T_{\text{resp}}}\right)\mathrm{d}t = \dot{V}_E T_{\text{resp}} = \frac{\dot{V}_E}{f} = \frac{0.12}{0.20}\ \text{L} = 0.60\ \text{L}$$

据此，$\dot{V}_E = f V_T = V_T / T_{\text{resp}}$，且前 $2.5\text{ s}$ 呼气沿 $-Y$ 方向送入 $0.60\text{ L}$ 气体，后 $2.5\text{ s}$ 吸气沿 $+Y$ 方向从流体域抽回等体积 $0.60\text{ L}$ 气体。整周期带符号积分 $\int_0^{T_{\text{resp}}} Q(t)\,\mathrm{d}t = 0$，因此核验口部边界流量时必须分别对呼气与吸气半周期做单向积分。

对温度 $T$、二氧化碳质量分数 $Y_{\text{CO}_2}$ 与干空气质量分数 $Y_{\text{air}}$，嘴部补丁统一采用 `inletOutlet` 分段边值条件。设 $\phi_f = \rho_f \mathbf{u}_f \cdot \mathbf{S}_f$ 为 OpenFOAM 约定下沿流体域外法向为正的边界面质量通量，则口部标量边界按瞬时流向自动切换。

$$\psi\big|_{\Gamma_{\text{mouth}}} = \begin{cases} \psi_{\text{exh}}, & \phi_f < 0 \\ \partial \psi / \partial n = 0, & \phi_f \ge 0 \end{cases}, \qquad \psi \in \left\{T,\ Y_{\text{CO}_2},\ Y_{\text{air}}\right\}$$

在呼气半周期内 $\phi_f < 0$，气体流入流体域，边界施加 Dirichlet 固定值 $T_{\text{exh}} = 310.05\text{ K}$ 即 $36.9\ ^\circ\text{C}$、$Y_{\text{CO}_2,\text{exh}} = 6.9229 \times 10^{-2}$ 与 $Y_{\text{air},\text{exh}} = 1 - Y_{\text{CO}_2,\text{exh}}$。进入吸气半周期后 $\phi_f \ge 0$，气体流出流体域，边界自动切换为齐次 Neumann 零梯度条件 `zeroGradient`，使吸入的空气温度与组分由口部近场实际混合流场决定。压力场 `p_rgh` 在口部施加 `fixedFluxPressure`，由瞬时边界法向通量与浮力项自洽确定法向压力梯度。

### 从单次呼吸到全室浓度

房间的换气时间远长于一次呼吸。对多个周期取平均，假设室内充分混合、吸入空气的浓度等于室内平均值 $C$，则送风和呼吸分别贡献一项浓度变化，

$$V\frac{\mathrm dC}{\mathrm dt}=\dot V_{\mathrm{sup}}(C_{\mathrm{sup}}-C)+\dot V_E(C_{\mathrm{exh}}-C).$$

初始时两项符号相反。送风每秒带走的超额 CO₂ 约为 `7.20 mL`，呼吸净补入约 `5.50 mL`。因此，即便每次呼气都会在面部形成浓度峰值，全室均值仍应缓慢下降。

送风流量为 $\dot{V} _ {\text{sup}} = 0.36 \times 0.05 = 0.018\text{ m}^3/\text{s}$，换气次数 $\text{ACH} = 3600 \dot{V} _ {\text{sup}} / V = 1.352\text{ h}^{-1}$，名义时间常数 $\tau = V / \dot{V} _ {\text{sup}} = 2{,}662\text{ s}$。计入吸气半周期抽吸背景浓度带来的净源项 $\dot{V} _ E (C _ {\text{exh}} - C(t))$ 后，等效时间常数为 $\tau _ {\text{eff}} = V / (\dot{V} _ {\text{sup}} + \dot{V} _ E) = 2{,}644\text{ s}$。长期平衡浓度为 $C _ \infty = (\dot{V} _ {\text{sup}} C _ {\text{sup}} + \dot{V} _ E C _ {\text{exh}}) / (\dot{V} _ {\text{sup}} + \dot{V} _ E) = 706.40\text{ ppm}$。

$$C(t) = C_\infty + (C_0 - C_\infty)\exp\left(-\frac{t}{\tau_{\text{eff}}}\right)$$

由此估算 `120 s` 时的全室浓度为 `795.85 ppm`。此时仅过去约 $0.045\tau_{\mathrm{eff}}$，最适合用来核对稀释的方向和量级。口部附近的瞬时浓度需要回到三维流场中读取。

## 2. 顶棚风口与周期呼吸人体

打开米制单位 Rhino 8 文档并加载 [`05_dynamic_respiration.gh`](../examples/grasshopper/carbonfly/05_dynamic_respiration.gh)。写出、求解与后处理开关默认保持关闭。

### 房间包络与顶送回风

![房间包络与低速顶送回风边界 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_01_room_and_hvac.png)

顶部泳道由原生 `Domain Box` 构建房间包络，三向区间为 `0 To 4.0`、`0 To 4.0` 与 `0 To 3.0`。输出 `B` 连入名为 `room_env` 的 `BF Room` 的 `_geo` 端口，专供下游生成背景网格边界。

下方三条并行泳道构建围护壁面与顶棚风口。天花板在 $z = 3.0\text{ m}$ 处经 `Boundary Surfaces` 从 $4.0\text{ m} \times 4.0\text{ m}$ 外框挖除两处风口，保持共面零重叠。`Room Walls (6)` 接入名为 `wall` 的 `BF Face`，加密等级为 `1` 至 `2`，绑定 `22.0` 摄氏度 `BF Wall`。

滑块 `U_in (m/s)` 默认 `-0.05`，范围 `-0.5` 至 `-0.01`，经 `Unit Z` 输出矢量 `(0, 0, -0.05)`。矢量接入 `BF HVAC Inlet`，设 `_role_` 为 `supply`、`_supply_temp_c_` 为 `20.0`、`co2_ppm_` 为 `400`。

送风边界绑定至名为 `inlet`、类型 `Inlet`、加密 `2` 至 `3` 级的 `BF Face`。回风口由 `_role_` 为 `return` 的 `BF HVAC Inlet` 绑定至名为 `outlet`、类型 `Outlet`、加密 `2` 至 `3` 级的 `BF Face`。

### 12 bpm 正弦呼吸简化人体

![正弦动态呼吸人体参数化构造与全模型面汇总 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_02_sinusoidal_manikin.png)

名为 `Dynamic Respiration` 的 `BF Carbonfly Manikin` 负责生成呼吸人体。`Construct Point` 给定基点 `2.35, 2.80, 0.20` 连入 `_base_pt_`，其余 14 项参数逐一绑定。名称 `_name_` 为 `occupant_1`，肩宽 `_width_` 为 `0.40`，身高 `_height_` 为 `1.055`，头顶至嘴距 `_stv_height_` 为 `0.17`，朝向角 `_angle_` 为 `180.0`。

把 `_activity_` 设为 `heavy`，对应的未缩放基准口部面积为 $2.5 \times 10^{-4}\text{ m}^2$，按 $1.5$ 宽高比折算仅为 $19.4\text{ mm} \times 12.9\text{ mm}$ 的毫米级开口。`_mouth_scale_ = 10.0` 将开口面积放大十倍，宽与高各放大 $\sqrt{10}$ 倍，得到约 `0.0612 m × 0.0408 m` 的矩形口部补丁，便于在 `0.28 m` 背景网格下维持开口几何不被贴体网格吞并。通气量由 `Breath (L/min)` 单独指定，滑块范围为 `4.0` 至 `20.0`，本例取 `7.2`，因此 `_activity_` 在此仅控制基准开口面积，不改变代谢通气率。

将平均呼出流量除以放大后的面积 `0.0025 m²`，得到等效连续呼气速度 `0.0480 m/s`，正弦峰值速度为其 $\pi$ 倍，即 `0.1508 m/s`。需要区分流量守恒与动量保真。`flowRateInletVelocity` 按离散口部实际面积反算速度，即使口部网格较粗也能保持总体积流量守恒，但放大开口面积会按反比降低射流出口速度与动量通量，从而缩短水平穿透距离。开展网格无关性对照时应固定开口面积，仅调整贴体加密等级。

体表温度 `_body_temp_c_` 为 `34.4`，呼气温度 `_exhale_temp_c_` 为 `36.9`，呼气浓度 `_exhale_co2_` 为 `46667`，体重 `_weight_kg_` 为 `75.0`。

开关 `Sinusoidal Breath` 接入 `_transient_` 并设为 `True`。滑块 `Freq (bpm)` 接入 `_breath_bpm_`，默认 `12.0`，范围 `6.0` 至 `24.0`。组件自动输出 9 面躯干补丁与 1 个嘴部补丁，躯干总面积 $1.4235\text{ m}^2$，加密等级 `(2, 3)`，嘴部加密等级 `(4, 5)`。Du Bois & Du Bois (1916) 体表面积为 $\text{BSA} = 0.007184 \times 105.5^{0.725} \times 75.0^{0.425} = 1.3186\text{ m}^2$。右侧 `Merge` 汇总全部 `18` 个边界面送往下游。

| 动态呼吸人体几何与生理指标 | 计算值 |
| :--- | :---: |
| 躯干水密面板数量 | `9` |
| 躯干几何总表面积 | `1.4235 m²` |
| Du Bois 体表面积 BSA | `1.3186 m²` |
| 缩放后嘴部补丁尺寸 | `0.0612 m × 0.0408 m` |
| 缩放后嘴部补丁面积 | `0.0025 m²` |
| 嘴部中心世界坐标 | `(2.350, 2.700, 1.085) m` |
| 等效连续呼气速度 | `0.0480 m/s` |
| 正弦峰值体积流量 | `3.770e-04 m³/s` |
| 正弦峰值呼气风速 | `0.1508 m/s` |
| 正弦呼吸频率与周期 | `0.20 Hz`，`5.0 s` |
| 呼气 CO₂ 质量分数 | `0.069229` |

### 轴测边界与中剖面拓扑

下方两张 Ladybug Tools 无头导出图分别展示三维轴测边界着色与过人体中轴 $X = 2.35\text{ m}$ 的 `YZ` 剖面拓扑。轴测图中东墙与南墙以线框显示，标出蓝色送风口、红色回风口、橙色 9 面躯干与翠绿色正弦呼吸嘴部。剖面图展示了房间 $4.0\text{ m} \times 3.0\text{ m}$ 轮廓、风口投影、人体离地高度 $0.20\text{ m}$、躯干高度 $1.055\text{ m}$ 及 $Z = 1.085\text{ m}$ 处的 `12 bpm` 呼吸边界。

![房间、顶送回风与正弦动态呼吸人体三维轴测边界着色图](assets/carbonfly-05-dynamic-respiration/geom_bc_iso.svg)

![过人体中轴垂直剖面尺寸与正弦呼吸拓扑示意图](assets/carbonfly-05-dynamic-respiration/geom_section_yz.svg)

## 3. 口部网格、时间步与写盘间隔

![自动网格、模型组装与 Carbonfly 瞬态属性配置 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_03_mesh_model_cfprops.png)

### 背景网格与时间步设定

`BF Auto Mesh` 接收上游 `Mesh Envelope` 至 `_domain`，`cell_size_` 设为 `0.28`，`Construct Point` `0.597, 1.5, 1.5` 接入 `loc_in_mesh_`。该内部锚点沿用上游 `RWTH-E3D/carbonfly` 示例坐标，处于房间偏西侧开阔空气区，既避开围护墙体与人体实体边界，又错开 `0.28 m` 均匀网格的整数倍网格面交线，防止建网域判定出现歧义。组件在外围预留两层缓冲单元，生成 `19 × 19 × 15` 六面体背景域。`block_mesh` 与 `loc_in_mesh` 接入 `BF SnappyHexMesh Settings`，`_n_procs_` 设为 `4`。

`BF Model` 接收拍平的 `All Faces` 与 `mesh_settings_`，设 `_study_type_` 为 `indoor`、`_name_` 为 `05_dynamic_respiration`，并接入 `BF Carbonfly Properties`。属性面板将 `_sim_mode_` 设为 `transient`，初始 `_amb_co2_ppm_` 设为 `800.0`，`_amb_temp_c_` 设为 `22.0`。

`P1 Radiation` 设为 `True`，`_turbulence_` 为 `RNGkEpsilon`。画布给定 `_end_time_ = 120`、`_delta_t_ = 0.02` 和 `_write_int_ = 1`，时间单位为秒。在当前默认 `transient-v13` 方案下，写出器自动将初始步长与最大时间步限制在 `0.005 s` 以内、目标最大库朗数限制在 `0.5` 以内，并对回风口 `outlet` 施加静水压参考边界 `prghUniformDensityHydrostaticPressure` 与 `pressureInletOutletVelocity`。每秒保存一次流场时，一个 `5 s` 周期仅输出五个相位，若需细致回放换向瞬变，可将终点设为 `5 s` 并将写盘间隔缩至 `0.05 s`。`BF Model` 同时连入 `BF Visualize by BC` 供视口预检。

### 贴体网格形态与质量指标

ParaView 无头渲染以 `Surface With Edges` 平行投影模式输出 $X = 2.35\text{ m}$ 剖面全图与人体头胸局部放大图。室内核心保持均匀背景单元，顶部风口处形成 `(2, 3)` 加密区。人体躯干周侧呈平滑过渡，面部前缘继续细分至嘴部的 `(4, 5)` 高阶加密层，保留高度为 $0.0408\text{ m}$ 的呼吸开孔。

![过人体中轴全室计算网格 ParaView 无头渲染图](assets/carbonfly-05-dynamic-respiration/mesh_full.png)

![简化人体头部与嘴部高阶加密区局部放大 ParaView 无头渲染图](assets/carbonfly-05-dynamic-respiration/mesh_zoom.png)

下表和上图对应早期 `120 s` 归档算例的网格。`checkMesh` 检查零失败通过，六面体占 `88.8%`。在 `0.28 m` 背景单元下，默认 `(4, 5)` 表面加密对应的局部单元边长约为 `8.75` 至 `17.5 mm`，使 `61.2 mm × 40.8 mm` 的口部补丁 `occupant_1_mouth` 仅离散为 `4` 个面。该粗网格虽能借由 `flowRateInletVelocity` 精确施加总体积流量，但不足以分辨口部唇缘剪切层、核心射流剖面与吸气近场浓度梯度，毫米级口部几何的近场保真需要进一步提高局部加密等级。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `25,270` |
| 六面体单元数 | `22,450` |
| 多面体过渡单元数 | `2,820` |
| 总面数 | `83,508` |
| 总顶点数 | `33,379` |
| 最大非正交角 | `37.39°` |
| 平均非正交角 | `8.82°` |
| 最大扭曲度 | `2.407` |
| 最大长宽比 | `4.645` |
| 最小单元体积 | `1.326e-05 m³` |
| 流体域总容积 | `47.9156 m³` |
| 标准 checkMesh 失败项 | `0` |

| 补丁分组 | 补丁名称 | 面数 |
| :--- | :--- | :---: |
| 房间围护 | `wall_0` 至 `wall_5`，共 6 面 | `6,561` |
| 顶部送风口 | `inlet` | `81` |
| 顶部回风口 | `outlet` | `81` |
| 人体前胸下段 | `occupant_1_body_front_bottom` | `275` |
| 人体前胸上段与两侧 | `front_top` 与 `front_left` 与 `front_right` | `62` |
| 人体背部与左右侧面 | `body_back` 与 `body_left` 与 `body_right` | `742` |
| 人体顶面与底面 | `occupant_1_body_top` 与 `body_bottom` | `144` |
| 人体正弦呼吸嘴部 | `occupant_1_mouth` | `4` |

## 4. 逐步收敛、房间稀释与呼吸相位

![模型校验、WSL2 Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_04_validate_and_run_cf.png)

### 用一个呼吸周期检查求解

将 `BF Carbonfly Properties` 的模型接入 `BF Run Carbonfly`，从 `case_dir` 连接 `BF Check Mesh` 和 `BF Load Mesh`。开启 `Write Case` 和 `Run Solver`，在 `report` 中核对实际方案与达标步数。完整的检查条件见[建模与核验方法](Guide-Methodology.md)。

留空 `_numerics_` 时，本例使用 `transient-v13`。速度对流和梯度分别采用 `bounded Gauss limitedLinearV 0.5` 与 `cellLimited Gauss linear 0.5`，取自 Qirui Huang 提供的 [Carbonfly 动态呼吸 OF13 算例](../examples/openfoam/carbonfly/05_dynamic_respiration_v13/README.md)。比较两份算例时，先核对下面几项。

### 与 OpenFOAM v13 参考算例对照

**先对齐呼吸相位。** 参考算例的[口部速度](../examples/openfoam/carbonfly/05_dynamic_respiration_v13/0/U)沿流体域外法向施加正弦波，首个正半波为空气离开房间进入口部。Grasshopper 画布从呼气开始。两者的频率与分钟通气量相同，呼气峰却相隔半个周期。将各自的呼气起点记为相位零点，可以比较边界波形。起算时的流场还在发展，平移 `2.5 s` 不能消除初场影响。

**再核对组分。** 参考算例的[初始与边界场](../examples/openfoam/carbonfly/05_dynamic_respiration_v13/0/CO2)直接给出送风 `0.0004`、初场 `0.0008` 和口部 `0.046667`。本页画布将 ppm 换算为质量分数后写入，三处质量分数分别约为 `0.000608`、`0.001215` 和 `0.069229`。比较浓度前，应统一输入的物理含义，并按各自的组分摩尔质量换算。直接把质量分数乘以一百万会高估以体积计的 ppm。

**最后确认网格和残差记录。** 参考算例沿用 OpenFOAM v10 的网格，共 `535,891` 个单元，[口部补丁](../examples/openfoam/carbonfly/05_dynamic_respiration_v13/constant/polyMesh/boundary)有 `105` 个面。它以 PISO 模式推进，[残差记录](../examples/openfoam/carbonfly/05_dynamic_respiration_v13/system/residuals)取每步首次求解的初始残差。本页逐步检查读取 PIMPLE 最后一轮外校正中各分量首次求解的初始残差。两种记录反映的是一步内不同阶段的状态。

### 换向瞬变、流量积分与逐步收敛核验

对正弦呼吸速度求时间导数，可得口部法向加速度的解析形式。

$$\frac{\partial u_n}{\partial t} = \omega u_{\text{peak}} \cos(\omega t) = \frac{2\pi^2 f \dot{V}_E}{A_{\text{mouth}}} \cos(2\pi f t)$$

在过零换向时刻 $t = k T_{\text{resp}}/2$，即 $2.5\text{ s}$ 由呼转吸及 $5.0\text{ s}$ 由吸转呼处，口部瞬时速度虽穿过零点，但速度时间导数幅值 $\lvert \partial u_n / \partial t \rvert$ 恰好达到周期极值 $\omega u_{\text{peak}} \approx 0.1895\text{ m/s}^2$，对应流量变化率极值 $4.737 \times 10^{-4}\text{ m}^3/\text{s}^2$。与此同时，`T` 与 `CO2` 的 `inletOutlet` 边界在 Dirichlet 高温高浓度呼气值与 Neumann 零梯度出流之间发生跳变，叠加 `p_rgh` 的 `fixedFluxPressure` 边界按瞬时惯性加速度 $\rho \partial \mathbf{u}/\partial t$ 与局部浮力跳变更新法向压力梯度，极易在压力泊松方程中诱发压力与速度耦合振荡。

若报告提示部分时间步未达标，先核对口部面数与通量方向。需要抑制换向期压力振荡并满足全步收敛时，先[构建可选库](../packages/butterfly-solvers/README.md)，在 `BF Run Carbonfly` 中将 `_numerics_` 设为 `transient-robust`，换用新目录重算。`transient-robust` 通过四项协同机制增强耦合稳定性。第一，保留速度对流 `bounded Gauss limitedLinearV 0.5` 与梯度限制器 `cellLimited Gauss linear 0.5`，同时将速度方程松弛因子由 `0.7` 降至 `0.5`，阻尼 PIMPLE 外校正中的压力速度振荡。第二，将湍流输运 `div(phi,k)` 与 `div(phi,epsilon)` 切换为一阶有界迎风 `bounded Gauss upwind`，防止换向区出现色散下冲。第三，将壁面耗散率边界替换为 `libbfCarbonflySteady.so` 提供的 `cfSmoothEpsilonWallFunction`，在 $y^+ \in [y^+_{\text{lam}} - 2,\ y^+_{\text{lam}} + 2]$ 过渡带内以 $C^1$ 连续三次 Hermite 权函数 $w(x) = x^2(3 - 2x)$ 平滑衔接黏性底层与对数律层的生成项 $G$ 与耗散率 $\varepsilon$，消除近壁流动换向跨越 $y^+_{\text{lam}}$ 时的阶跃扰动。第四，将 `p_rgh` 的外校正收敛判定阈值收紧至 `2e-6`，配合 GAMG 线性求解容差 `1e-9` 与每步最多 `50` 轮外校正，使末轮压力修正后的首个初始残差稳定低于 `1e-5` 的逐步审计门槛。

在重新划分的 `25,256` 单元网格上，以 `8` 个进程从静止初场计算首个 `5 s` 周期，时间步上限为 `0.005 s`。默认方案 `transient-v13` 通过 `1,000` 步中的 `848` 步，未达标步集中出现在 `2.5 s` 过零换向后的吸气阶段，超限分量为 `p_rgh`。`transient-robust` 方案的 `1,000` 步全部通过。该组对照仅覆盖首个呼吸周期。

在每个时间步分别累计口部流入和流出的体积，两种方案在首个周期都得到约 `0.60 L` 呼出量和 `0.60 L` 吸入量，与第 1 节的潮气量积分一致。默认方案仍有 `152` 步未通过逐步检查。这表明边界指定的总流量得到满足，并不能等价于同一步内压力泊松方程与动量方程的耦合迭代已充分收敛。

若关心吸回的空气，令 $q_f$ 为口部各面朝流体域外的体积流率，$q_f^+=\max(q_f,0)$。以对应面的 CO₂ 体积浓度 $C_f$ 和实际步长 $\Delta t_n$ 计算吸入体积加权平均值，

$$\overline C_{\mathrm{inh}}=\frac{\sum_n\Delta t_n\sum_f q_{f,n}^{+}C_{f,n}}{\sum_n\Delta t_n\sum_f q_{f,n}^{+}}.$$

这项计算需要口部各面的通量和浓度。头顶测点记录气团经过的时刻，不能代替吸入浓度。

另用早期采用线性迎风的强化方案作对照。两版强化方案都逐步达标，但按吸入体积加权的口部 CO₂ 浓度相差约 `40 ppm`。周期末，两版均有少量单元低于 `400 ppm` 的送风浓度，最低约 `382 ppm`。用于近场分析前还需检查浓度范围、网格和时间步敏感性。

针对口部毫米级几何的贴体保真需求，在 `BF Run Carbonfly` 中将 `_manikin_mesh_` 设为 `fine` 并开启 `_run_mesh_` 重新划网，写出器会在模型副本上自动将人体躯干和口部的 `snappyHexMesh` 加密等级分别提高至至少 `(5, 7)` 与 `(6, 8)`，对应最小单元边长约 `1.09 mm`。本例口部补丁面数由此从 `4` 增至 `126`，清晰刻画口部矩形轮廓与唇缘。该加密网格目前仅核对了首步可解性，尚不能据此判定网格无关性。

### 早期归档算例中两分钟的稀释过程

下文的 `120 s` 时序、垂直切片与舒适度图件取自早期归档计算，用于阐释多周期稀释趋势、气团上移相位差与解耦后处理流程。该归档计算采用与当前默认 `transient-v13` 不同的自适应时间步上限，且未执行当前逐步收敛审计。

求解器在 `maxCo = 1.0` 上限下推进 `1,985` 个自适应步抵达 $t = 119.969\text{ s}$，耗时 `906.98 s`。步长位于 `0.0240 s` 至 `0.1783 s` 之间，末步为 `0.0650 s`。全程最大库朗数 `1.145`，末步平均库朗数 `0.0447`，最大库朗数 `0.9604`。

末步第二轮 PIMPLE 外迭代终残差分别为 `Ux = 3.20e-08`、`Uy = 2.69e-08`、`Uz = 3.60e-08`、`CO2 = 5.51e-08`、`h = 7.07e-07`、`G = 1.53e-05`、`k = 3.43e-08` 与 `epsilon = 1.79e-08`。全局连续性误差为 `-4.96e-12`，累计误差为 `1.32e-06`。

下表将 `0` 至 `120 s` 的三维体均与中轴切片统计值同单区混合解析解对比，后者参数为 $C _ \infty = 706.40\text{ ppm}$ 与 $\tau _ {\text{eff}} = 2{,}644\text{ s}$。

| 时刻 s | 单区箱式 CO₂ ppm | 全室体平均 CO₂ ppm | 切片平均 CO₂ ppm | 切片峰值 CO₂ ppm | 全室体平均气温 °C |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `800.0` | `800.0` | `800.0` | `800.0` | `22.000` |
| `29.97` | `798.9` | `798.3` | `798.1` | `2305.0` | `22.041` |
| `60.00` | `797.9` | `796.1` | `802.7` | `2309.2` | `22.072` |
| `90.01` | `796.9` | `794.2` | `791.1` | `1939.6` | `22.096` |
| `119.97` | `795.9` | `792.7` | `795.8` | `2103.8` | `22.117` |

末帧切片均值 `795.8 ppm` 与单区估算 `795.9 ppm` 很接近。若按单区模型的定义，取全室体积加权平均值比较，实际读数为 `792.7 ppm`，低了 `3.2 ppm`。两者都只比初始值下降数个 ppm。对照表中的 `60 s` 一行也能看到，切片均值一度高于初始值，全室均值却已降到 `796.1 ppm`。

回风口位于人体上方，上升热羽流可能把部分呼出气体直接带向回风口。要判断这条排出路径的贡献，可按回风质量流率加权计算出口组分，再与同时刻的室内平均值比较。同期全室平均气温从 `22.000 °C` 升至 `22.117 °C`。

### 口部换向与头顶浓度峰值的时间差

下表记录末段约一个周期 $t = 115.02$ 至 $119.97\text{ s}$ 内的边界响应与头顶 `Y = 2.750 m` 轴线浓度变化。表中质量通量按流体域外法向取正，负值表示流入室内。它的正负方向与第 1 节以呼气为正的体积流量相反。

| 时刻 s | 嘴部均速 Uy m/s | 嘴部通量 kg/s | 回风通量 kg/s | 净质量差 % | 头顶 1.425 m CO₂ ppm | 头顶 1.725 m CO₂ ppm | 全室体均 CO₂ ppm |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `115.02` | `-0.0042` | `-1.28e-05` | `0.021503` | `0.627%` | `1761.9` | `2096.2` | `792.94` |
| `116.00` | `-0.1366` | `-4.13e-04` | `0.021902` | `0.610%` | `1206.2` | `1417.6` | `793.01` |
| `117.00` | `-0.0838` | `-2.53e-04` | `0.021729` | `0.551%` | `2078.8` | `1077.5` | `793.16` |
| `117.98` | `+0.0810` | `+2.49e-04` | `0.021231` | `0.578%` | `6341.1` | `1204.2` | `793.04` |
| `118.98` | `+0.1374` | `+4.23e-04` | `0.021057` | `0.577%` | `4004.0` | `2367.0` | `792.87` |
| `119.97` | `+0.0055` | `+1.70e-05` | `0.021437` | `0.456%` | `1944.0` | `2103.8` | `792.70` |

按画布设定，最后一个周期从 `115 s` 开始，呼气峰、换向和吸气峰依次在 `116.25 s`、`117.50 s` 和 `118.75 s`。最接近两个流量峰的保存帧是 `116.00 s` 与 `118.98 s`，对应 `Uy` 分别为 `−0.1366 m/s` 和 `+0.1374 m/s`。保存帧并未恰好落在正弦波的极值上。

两帧的送风质量流率均为 `0.021357 kg/s`，回风流率分别为 `0.021902 kg/s` 和 `0.021057 kg/s`。以 `116.00 s` 为例，按表中的外法向约定，净流出为 $0.021902-0.021357-0.000413=0.000132\ \mathrm{kg/s}$，约占送风量的 `0.62%`。判断质量是否守恒，还需将一段时间内的净流出量与室内空气质量的减少量相对照。

在 `116.00 s` 这一帧，头顶 `1.425 m` 测点只有 `1,206.2 ppm`。到 `117.98 s`，口部已经吸气，测点浓度却升到 `6,341.1 ppm`，约为前值的 `5.26` 倍。该点气温为 `25.34 °C`，`SET` 为 `24.92 °C`。全室平均浓度在这两帧之间仅从 `793.01 ppm` 变为 `793.04 ppm`。

再向上看 `0.30 m`，`1.725 m` 测点在 `117.98 s` 仍为 `1,204.2 ppm`，到 `118.98 s` 升至 `2,367.0 ppm`。同一时段下方测点已从 `6,341.1 ppm` 降至 `4,004.0 ppm`。一上一下的变化与热羽流携带呼出气体上移的解释一致。约 `1 s` 的帧间隔可以辨认先后顺序，精确的传播时间还需更密的采样。

## 5. 按相位回放垂直切片

![时间序列采样、IAQ 分级与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_05_post_iaq_preview.png)

后处理无需重算流场。上方泳道由滑块 `Slice X (m)` 控制坐标，默认 `2.35`，范围 `0.2` 至 `3.8`。通过 `Construct Point`、`YZ Plane`、`Rectangle` 的 `0 To 4.0` 与 `0 To 3.0` 尺寸、`Boundary Surfaces` 及 `Mesh Surface` 生成 `U = 24`、`V = 20` 共 `480` 个单元。

网格接入 `BF Post Probe Grid`，`_name_` 设为 `cf_slice`，`_fields_` 为 `CO2`、`T` 与 `U`。连同 `solution` 接入 `BF Probe Series`，开启 `Run Post` 输出全部时刻序列，再由 `List Item` 与 `Frame Index` 回放各相位。落入人体内的 `7` 个面心自动置空并保留索引，输出 `473` 个有效流体点。

下方泳道共享左下角 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`。上支路接入 `BF Load Probe Result`，由 `CFD Field` 在 `CO2`、`T_C` 与 `U` 间切换，配合 `Arrow Scale` 与 `color_mode_ = 1`。其中 `color_mode_` 提供四种着色模式，分别为 `0` 原始单元平涂、`1` 共享顶点连续插值、`2` 保留单元中心实测值插值以及 `3` 仅作用于显示颜色的共边邻域平滑滤波。

下支路接入 `BF Carbonfly IAQ Comfort`，设 `co2_unit_ = mass_fraction` 与 `_outdoor_co2_ = 400`，按 `IAQ Standard` 默认 `EN 16798-1` 评估七套标准。

热舒适采用 Gagge (1986) 双节点模型，参数为 `_rh_ = 50.0`、`_met_ = 1.4`、`_clo_ = 0.5` 与 `_position_ = sitting`。此处代谢率 `_met_ = 1.4` 高于前序 `01a` 至 `04` 算例静坐办公采用的 `1.2`，对应轻度室内活动水平，并与上游 Persily & De Jonge (2017) 表格中 $0.0056\text{ L/s}$ 产率及 $46{,}667\text{ ppm}$ 呼气浓度的代谢口径保持一致。右侧 `Stream Filter` 在边界、物理场与 IAQ 舒适度三类图层间切换并送入 `LB Preview VisualizationSet`。

## 6. 气团上移对局部浓度与热舒适的影响

### 头顶测点的峰值帧与周期末帧

下方两张二氧化碳切片分别取自头顶低位测点的浓度峰值帧 $t = 117.98\text{ s}$ 与周期末帧 $t = 119.97\text{ s}$。图件均位于 $X = 2.35\text{ m}$ 剖面，使用 `LB Color Range` 索引 `0`、`color_mode_ = 1` 与统一色标 `400` 至 `2,400 ppm`，人体内 `7` 点留白。

![呼气脉冲云团峰值时刻二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-05-dynamic-respiration/field_CO2_exhale.svg)

![周期末帧二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-05-dynamic-respiration/field_CO2_end.svg)

在 $t = 117.98\text{ s}$ 帧中，高浓度云团聚集于头顶 `(2.35, 2.750, 1.425) m` 处，峰值 `6,341.1 ppm`，截面均值 `800.8 ppm`。两秒后的 $t = 119.97\text{ s}$ 帧中，云团升至 `Z = 1.725 m` 附近，峰值降至 `2,103.8 ppm`，截面均值 `795.8 ppm`。两帧左上角均存在源自送风口的低浓度冷舌，最低浓度为 `400.2` 至 `400.6 ppm`，斜向南墙下沉。

前一帧的峰值超出图例上限，超过 `2,400 ppm` 的区域都落在色带顶端。保持两帧色标一致可以比较气团覆盖范围，读取峰值则要查看 `co2_ppm` 数值列表。两帧的截面平均值只差 `5.0 ppm`，峰值却相差一倍以上。

### 末帧温度、速度与热舒适

以下三图为末帧 $t = 119.97\text{ s}$ 的空气温度、速度幅值与标准有效温度切片。

![末帧空气温度切片 Ladybug Tools 可视化图](assets/carbonfly-05-dynamic-respiration/field_T.svg)

![末帧速度幅值切片 Ladybug Tools 可视化图](assets/carbonfly-05-dynamic-respiration/field_U.svg)

![末帧 Gagge 双节点标准有效温度切片 Ladybug Tools 可视化图](assets/carbonfly-05-dynamic-respiration/field_SET.svg)

室内呈单环自然对流结构。送风速度仅 `-0.05 m/s`，流场由右侧 `34.4 °C` 人体驱动的上升热羽流主导。羽流在 `(2.35, 2.917, 1.275) m` 处达速度峰值 `0.3046 m/s`，近壁温度峰值 `24.37 °C`。

触顶后沿顶棚向 $-Y$ 方向铺展，推动 `20.0 °C` 冷送风偏向南墙 `Y = 0` 并加速下沉，南墙近壁风速达 `0.24 m/s`。气流随后贴地北行返回人体脚部，房间中部形成风速低于 `0.06 m/s` 的缓流区。末帧截面平均气温 `22.18 °C`，范围 `20.04` 至 `24.37 °C`，平均风速 `0.1005 m/s`。

在 `1.4 met`、`0.5 clo` 与 `50%` 相对湿度下，末帧全截面 `SET` 均值 `21.91 °C`，范围 `19.83` 至 `23.99 °C`。`PMV_Gagge` 均值 `-0.21`，范围 `-0.50` 至 `+0.22`。平均皮肤温度 `33.27 °C`，核心温度 `36.88 °C`。呼气脉冲峰帧中热羽流处局部 `SET` 升至 `24.92 °C`，`PMV_Gagge` 为 `+0.43`。两帧统计对照如下。

| 截面统计指标，473 个有效点 | 呼气脉冲峰帧 117.98 s | 周期末帧 119.97 s |
| :--- | :---: | :---: |
| 截面均值 CO₂ ppm | `800.8` | `795.8` |
| 截面 95 分位 CO₂ ppm | `911.0` | `915.2` |
| 截面最低 CO₂ ppm | `400.6` | `400.2` |
| 截面峰值 CO₂ ppm | `6341.1` | `2103.8` |
| 截面均值气温 °C | `22.18` | `22.18` |
| 截面峰值气温 °C | `25.34` | `24.37` |
| 截面均值风速 m/s | `0.1011` | `0.1005` |
| 截面峰值风速 m/s | `0.3078` | `0.3046` |
| 截面均值 SET °C | `21.91` | `21.91` |
| 截面峰值 SET °C | `24.92` | `23.99` |
| 截面均值 PMV Gagge | `-0.21` | `-0.21` |

### 七套 IAQ 标准分级

下表列出末帧 $t = 119.97\text{ s}$ 截面 `473` 个有效流体点在七套标准下的占比。`EN 16798-1` 一类占比 `96.41%`，`LEHB`、`SS 554`、`UBA`、`DOSH` 与 `NBR` 达标比例均为 `98.31%`，羽流内 `1.69%` 格点超限。`HK EPD` 以 `800 ppm` 为 Excellent 与 Good 界线，恰好重合初始背景浓度，划分为 `64.48%` Excellent 与 `33.83%` Good，合计 `98.31%`。

| 国际标准 | 达标与优良等级占比 | 关注与超标等级占比 |
| :--- | :---: | :---: |
| `EN 16798-1` 欧盟 | Category I `96.41%` | II `2.33%`，III `0.42%`，IV `0.85%` |
| `LEHB` 日本 | Acceptable `98.31%` | Unacceptable `1.69%` |
| `SS 554` 新加坡 | Acceptable `98.31%` | Unacceptable `1.69%` |
| `HK EPD` 中国香港 | Exc `64.48%`，Good `33.83%` | Unacceptable `1.69%` |
| `UBA` 德国 | Safe `98.31%` | Conspicuous `1.48%`，Unacc `0.21%` |
| `DOSH` 马来西亚 | Acceptable `98.31%` | Unacceptable `1.69%` |
| `NBR` 巴西 | Acceptable `98.31%` | Unacceptable `1.69%` |

> [!NOTE]
> 本例的正弦波将呼气和吸气各分配半个周期。口部面积放大后，出口速度随之降低。若要研究射流能否抵达另一名人员，应先在相同通气量下逐步恢复口部尺寸，并同步细化网格，比较水平穿透距离和吸入体积加权浓度。

## 参考文献

- Huang, Q., et al. (2026). *Carbonfly: An integrated indoor CFD simulation tool for CO₂ dispersion and thermal comfort in Grasshopper/OpenFOAM*. SoftwareX, RWTH Aachen University (E3D). Repository [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Persily, A., & De Jonge, L. (2017). *Carbon dioxide generation rates for building occupants*. Indoor Air, 27(5), 868–879.
- Du Bois, D., & Du Bois, E. F. (1916). *A formula to estimate the approximate surface area if height and weight be known*. Archives of Internal Medicine, 17(6), 863–871.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings*.

## 相关页面

- [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)
- [双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)
- [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)
- [落地扇等温等浓度回流](Case-Carbonfly-09-Fan-Recirc-Transient.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

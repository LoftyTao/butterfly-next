# 双人体清醒与睡眠双节点热舒适仿真

居住卧室与护理病房等低风速机械通风空间常同时容纳卧床睡眠者与坐姿清醒人员。微弱顶部送风射流、双人体表自然对流热羽流与双口部呼气射流相互耦合，会在室内形成热分层与局部污染物富集区。相同空气微环境在清醒坐姿与覆被睡眠两种生理状态下对应不同的热调节响应。

本文基于 Grasshopper 案例 [`examples/grasshopper/carbonfly/04_thermal_comfort_Gagge_two_node_model.gh`](../examples/grasshopper/carbonfly/04_thermal_comfort_Gagge_two_node_model.gh) 展开。该算例对齐亚琛工业大学 E3D 研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building 开源项目 `RWTH-E3D/carbonfly` 的双节点示例。

后处理并行调用 Gagge et al. (1971, 1986) 清醒双节点模型与 Yan et al. (2022) 睡眠双节点模型。全文沿画布顺序记录几何搭建、网格检查、600 秒瞬态求解、双呼吸源演化与两类热舒适定量对照。

## 1. 物理问题与控制方程

### 房间几何与双人体边界

房间长 $L_x = 4.0\text{ m}$、宽 $L_y = 4.0\text{ m}$、高 $L_z = 3.0\text{ m}$，包络容积为 $48.0\text{ m}^3$。天花板 $z = 3.0\text{ m}$ 处开设两处 $0.60\text{ m} \times 0.60\text{ m}$ 正方形风口，单口面积 $A = 0.36\text{ m}^2$。送风口位于 $x \in [2.0, 2.6]\text{ m}$ 与 $y \in [0.667, 1.267]\text{ m}$，速度为 $\mathbf{u} _ {\text{in}} = (0, 0, -0.05)\text{ m/s}$，温度 $20.0\thinspace^\circ\text{C}$，二氧化碳 $400\text{ ppm}$。回风口位于 $x \in [2.0, 2.6]\text{ m}$ 与 $y \in [2.667, 3.267]\text{ m}$，设为零表压 $p _ {\text{rgh}} = 0\text{ Pa}$。六面壁面维持 $22.0\thinspace^\circ\text{C}$ 恒温无滑移，热辐射发射率 $0.98$。

南侧卧姿睡眠人体占据 $x \in [2.0765, 3.10]\text{ m}$、 $y \in [0.35, 0.75]\text{ m}$ 与 $z \in [0.30, 0.70]\text{ m}$。扣除体积 $0.16376\text{ m}^3$，体表按覆盖 $3.0\text{ cm}$ 被褥热阻后的平衡温度设为 $33.67\thinspace^\circ\text{C}$。顶面 $z = 0.70\text{ m}$ 处开设面积 $0.0048\text{ m}^2$ 的矩形嘴部，范围为 $x \in [2.21, 2.27]\text{ m}$ 与 $y \in [0.51, 0.59]\text{ m}$。该处以 $(0, 0, +0.025)\text{ m/s}$ 持续向上呼出 $37.03\thinspace^\circ\text{C}$、 $46{,}000\text{ ppm}$ 气流，流量为 $\dot{V} _ {E,1} = 0.0048 \times 0.025 = 1.2 \times 10^{-4}\text{ m}^3/\text{s}$ 即 $7.2\text{ L/min}$。

北侧回风口下方放置坐姿简化人体，基点 $(2.35, 2.80, 0.20)\text{ m}$。宽 $0.40\text{ m}$，胸厚 $0.20\text{ m}$，高 $0.99\text{ m}$，占据 $x \in [2.15, 2.55]\text{ m}$、 $y \in [2.70, 2.90]\text{ m}$ 与 $z \in [0.20, 1.19]\text{ m}$。扣除体积 $0.07920\text{ m}^3$，体表恒温 $34.44\thinspace^\circ\text{C}$，面朝南侧 $-Y$。嘴部中心高 $z = 1.02\text{ m}$，平均呼气流量为 $\dot{V} _ {E,2} = 7.2\text{ L/min}$，温度 $36.89\thinspace^\circ\text{C}$，浓度 $46{,}000\text{ ppm}$。扣除双人体后有效流体容积为 $V _ {\text{fluid}} = 48.0 - 0.16376 - 0.07920 = 47.75704\text{ m}^3$。初始全场静止，室温 $26.85\thinspace^\circ\text{C}$ 即 $300.0\text{ K}$，二氧化碳 $1{,}000\text{ ppm}$。

上述卧姿人体坐标范围 $x \in [2.0765, 3.10]\text{ m}$、卧姿嘴部开孔面积 $0.0048\text{ m}^2$，以及卧姿初始体表与核心呼气温度 $33.67\thinspace^\circ\text{C}$ 和 $37.03\thinspace^\circ\text{C}$、坐姿初始体表与核心呼气温度 $34.44\thinspace^\circ\text{C}$ 和 $36.89\thinspace^\circ\text{C}$，均源自上游 `RWTH-E3D/carbonfly` 双姿热生理示例的基准参数。两组初态温度分别反映了静卧覆被低代谢平衡状态与清醒坐姿代谢平衡状态下皮肤与核心温度的生理差异。

### 多组分瞬态与箱式平衡方程

OpenFOAM Foundation v13 的 `multicomponentFluid` 求解器将空气与二氧化碳视为二元理想气体，联立 RNG $k\text{-}\varepsilon$ 湍流闭合与 P1 辐射传热求解连续性、动量、总焓、组分 $Y _ {\text{CO} _ 2}$ 与入射辐射强度 $G$。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \boldsymbol{\tau}_{\text{eff}}$$

$$\frac{\partial (\rho Y_{\text{CO}_2})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{\text{Sc}_t}\right)\nabla Y_{\text{CO}_2}\right]$$

湍流施密特数取 $\text{Sc} _ t = 0.7$，湍流普朗特数取 $\text{Pr} _ t = 0.85$。按 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与 $M _ {\text{CO} _ 2} = 44.01\text{ g/mol}$ 换算， $400\text{ ppm}$、 $1{,}000\text{ ppm}$ 与 $46{,}000\text{ ppm}$ 分别对应质量分数 $6.0765 \times 10^{-4}$、 $1.5186 \times 10^{-3}$ 与 $6.8263 \times 10^{-2}$。

送风名义流量为 $Q _ {\text{in}} = 0.36 \times 0.05 = 0.018\text{ m}^3/\text{s}$ 即 $64.8\text{ m}^3/\text{h}$。换气次数为 $\text{ACH} = 1.357\text{ h}^{-1}$，名义时间常数 $\tau_n \approx 2{,}653\text{ s}$。双人总呼气流量为 $Q _ {\text{breath}} = 14.4\text{ L/min} = 2.4 \times 10^{-4}\text{ m}^3/\text{s}$。常密度充分混合箱式假设下总进风流量为 $Q _ {\text{tot}} = Q _ {\text{in}} + Q _ {\text{breath}} = 0.01824\text{ m}^3/\text{s}$，稳态平衡浓度如下。

$$C_\infty = \frac{Q_{\text{in}} C_{\text{sup}} + Q_{\text{breath}} C_{\text{exh}}}{Q_{\text{in}} + Q_{\text{breath}}} = \frac{0.018 \times 400 + 0.00024 \times 46{,}000}{0.01824} = 1000.0\text{ ppm}$$

本算例初始浓度 $C_0 = 1{,}000.0\text{ ppm}$ 恰好等于理论平衡点 $C _ \infty$。理想混合模型下全室平均浓度恒定保持 $1{,}000.0\text{ ppm}$。因此三维瞬态解对 $1{,}000.0\text{ ppm}$ 的偏离直接反映低温送风密度差、热羽流浮升排污与局部滞留效应。

### 双节点热调节方程

Gagge et al. (1971, 1986) 双节点模型将人体划分为核心层与皮肤层两个热容节点。方程联立求解血管舒缩血流量 $m _ {\text{bl}}$、排汗蒸发散热 $E _ {\text{rsw}}$、显热散热 $Q _ {\text{sensible}}$ 以及呼吸传热传质。

$$C_{\text{cr}} \frac{d T_{\text{core}}}{dt} = M - W - Q_{\text{res}} - C_{\text{res}} - (5.28 + 1.163\thinspace m_{\text{bl}})(T_{\text{core}} - T_{\text{skin}})$$

$$C_{\text{sk}} \frac{d T_{\text{skin}}}{dt} = (5.28 + 1.163\thinspace m_{\text{bl}})(T_{\text{core}} - T_{\text{skin}}) - \frac{T_{\text{skin}} - T_{\text{op}}}{R_a + R_{\text{clo}}} - E_{\text{skin}}$$

方程中 $C _ {\text{cr}}$ 与 $C _ {\text{sk}}$ 分别为核心层与皮肤层单位体表面积等效热容，单位为 $\text{J/(m}^2\cdot\text{K)}$。$M$ 为代谢产热率，$W$ 为对外机械功，$Q _ {\text{res}}$ 与 $C _ {\text{res}}$ 分别为呼吸潜热与显热散失，$E _ {\text{skin}}$ 为皮肤排汗与扩散总蒸发散热通量，五项热通量单位均为 $\text{W/m}^2$。核皮间综合换热系数 $5.28 + 1.163\thinspace m _ {\text{bl}}$ 单位为 $\text{W/(m}^2\cdot\text{K)}$，其中 $5.28\text{ W/(m}^2\cdot\text{K)}$ 为基础组织导热系数，$m _ {\text{bl}}$ 为皮肤血流量，单位为 $\text{L/(h}\cdot\text{m}^2)$，系数 $1.163\text{ W}\cdot\text{h/(L}\cdot\text{K)}$ 为血液比热容换算因子。$T _ {\text{op}}$ 为操作温度，单位为 $^\circ\text{C}$，$R_a$ 与 $R _ {\text{clo}}$ 分别为外表面空气层综合热阻与服装热阻，单位均为 $\text{m}^2\cdot\text{K/W}$。

清醒坐姿模型默认积分 60 分钟，服装面积系数为 $f _ {a,\text{cl}} = 1 + 0.15 I _ {\text{clo}}$，有效辐射面积比为 $0.70$。卧姿睡眠调用 Yan et al. (2022) 修正模型，采用入睡初期约 $1.10\text{ met}$ 代谢率多项式与核心基准温度 $37.02\thinspace^\circ\text{C}$。被褥厚度 $d _ {\text{quilt}}$ 单位为 cm，修正面积系数为 $f _ {a,\text{cl}} = 0.0308\thinspace d _ {\text{quilt}} + 0.7695$。当 $d _ {\text{quilt}} = 3.0\text{ cm}$ 时 $f _ {a,\text{cl}} = 0.8619$，较清醒坐姿低约 $20$%。对流换热采用 $h_c = 4.4854\thinspace|T _ {\text{skin}} - T_a|^{0.2740}\thinspace v _ {\text{eff}}^{0.1242}$，其中 $h_c$ 单位为 $\text{W/(m}^2\cdot\text{K)}$，$T_a$ 为局部空气干球温度（单位 $^\circ\text{C}$），$v _ {\text{eff}} = \max(|\mathbf{u}|, 0.10)\text{ m/s}$ 为施加低风速下限保护后的有效空气风速，辐射面积因子为 $0.72$。

## 2. Grasshopper 建模与边界配置

在米制单位 Rhino 8 中载入 [`04_thermal_comfort_Gagge_two_node_model.gh`](../examples/grasshopper/carbonfly/04_thermal_comfort_Gagge_two_node_model.gh)。写出、求解与后处理开关默认保持关闭。

### 房间包络与低速顶送回风

![房间包络与低速机械送回风边界 Grasshopper 局部画布](assets/carbonfly-04-gagge-two-node-comfort/gh_snippet_01_room_and_hvac.png)

顶部泳道由原生 `Domain Box` 构建房间包络，三向区间为 `0 To 4.0`、`0 To 4.0` 与 `0 To 3.0`。几何接入名为 `room_env` 的 `BF Room`，供下游自动生成背景网格范围。

下方三条边界泳道装配围护壁面与顶棚风口。天花板 $z = 3.0\text{ m}$ 经 `Boundary Surfaces` 扣出送风口 `[2.0, 2.6] × [0.667, 1.267]` 与回风口 `[2.0, 2.6] × [2.667, 3.267]`。六面 `Room Walls (6)` 接入名为 `wall` 的 `BF Face`，加密层级为 `1` 至 `2`，并绑定 `22.0` 摄氏度 `BF Wall`。

送风滑块 `U_in (m/s)` 取值 `-0.05`，范围 `-0.50` 至 `-0.01`，经 `Unit Z` 输出矢量 `(0, 0, -0.05)`。矢量接入 `BF HVAC Inlet`，设 `_role_` 为 `supply`、`_supply_temp_c_` 为 `20.0`、`co2_ppm_` 为 `400`。

送风边界绑定至名为 `inlet`、类型 `Inlet`、加密 `2` 至 `3` 级的 `BF Face`。回风口经 `_role_` 为 `return` 的 `BF HVAC Inlet` 绑定至名为 `outlet`、类型 `Outlet`、加密 `2` 至 `3` 级的 `BF Face`。

### 卧姿睡眠人体与坐姿简化人体

![卧姿睡眠人体开洞、坐姿参数化人体与六路汇总 Grasshopper 局部画布](assets/carbonfly-04-gagge-two-node-comfort/gh_snippet_02_dual_manikins_and_merge.png)

上方两条泳道以原生平面构造卧姿人体。躯干底面、四侧壁与顶面共六片经 `Merge` 汇总为 `Sleeping Body (6)`。顶面 $z = 0.70\text{ m}$ 由 `Boundary Surfaces` 扣出 `[2.21, 2.27] × [0.51, 0.59]` 嘴部开孔。

该组面接入名为 `sleeping_body` 的 `BF Face`，加密为 `2` 至 `3` 级，`_as_mesh_` 设为 `True`，绑定 `33.67` 摄氏度 `BF Wall`。组件按顺序生成 `sleeping_body_0` 至 `sleeping_body_5` 六个补丁。

嘴部面片 `Sleep Mouth` 接入名为 `sleeping_mouth`、类型 `Inlet` 的 `BF Face`，加密提升至 `4` 至 `5` 级。边界由 `Unit Z` `0.025` 驱动的 `BF HVAC Inlet` 提供，`_role_` 为 `supply`，`_supply_temp_c_` 为 `37.03`，`co2_ppm_` 为 `46000`。

下方泳道使用 `BF Carbonfly Manikin` 生成坐姿人体。`Construct Point` 给定基点 `2.35, 2.80, 0.20` 接入 `_base_pt_`。其余几何与活动参数为 `_name_ = sitting_occupant`、`_width_ = 0.40`、`_height_ = 0.99`、`_stv_height_ = 0.17`、`_activity_ = heavy`。

呼吸与体态参数为 `_breath_rate_ = 7.2`、`_mouth_scale_ = 10.0`、`_angle_ = 180.0` 与 `_weight_kg_ = 75.0`。在 `BF Carbonfly Manikin` 中，`_activity_` 仅决定未缩放的基准嘴部开口面积，其中 `light` 为 $1.2 \times 10^{-4}\text{ m}^2$、`medium` 为 $1.8 \times 10^{-4}\text{ m}^2$、`heavy` 为 $2.5 \times 10^{-4}\text{ m}^2$，呼吸体积流量则由 `_breath_rate_` 独立指定。此处选用 `_activity_ = heavy` 搭配 `_mouth_scale_ = 10.0` 以获取较大的口部补丁面积，便于在 `0.28 m` 背景网格下可靠捕捉嘴部面片，同时通过 `_breath_rate_ = 7.2` 与下游热舒适 `_met_ = 1.2` 维持坐姿静息生理工况。

热学与呼吸参数为 `_body_temp_c_ = 34.44`、`_exhale_temp_c_ = 36.89`、`_exhale_co2_ = 46000` 与 `_transient_ = False`。组件生成 9 个 `2` 至 `3` 级加密躯干补丁与 1 个 `4` 至 `5` 级加密嘴部补丁。放大 10 倍后嘴部面积为 $0.0025\text{ m}^2$，尺寸为 $0.0612\text{ m} \times 0.0408\text{ m}$，平均呼气速度 $0.0480\text{ m/s}$。Du Bois (1916) 体表面积为 $\text{BSA} = 0.007184 \times 99^{0.725} \times 75^{0.425} = 1.2592\text{ m}^2$。

| 双人体几何与呼吸参数 | 卧姿睡眠人体 | 坐姿简化人体 |
| :--- | :---: | :---: |
| 空间坐标范围 m | `[2.0765, 3.10] × [0.35, 0.75] × [0.30, 0.70]` | `[2.15, 2.55] × [2.70, 2.90] × [0.20, 1.19]` |
| 躯干总表面积 m² | `1.9528` | `1.3455`，Du Bois BSA `1.2592` |
| 扣除实体体积 m³ | `0.16376` | `0.07920` |
| 躯干表面恒温 °C | `33.67` | `34.44` |
| 嘴部面积与朝向 | `0.0048 m²`，顶面 $+Z$ | `0.0025 m²`，前面 $-Y$ |
| 呼气流量与平均风速 | `7.2 L/min`，`0.025 m/s` | `7.2 L/min`，`0.048 m/s` |
| 呼气温度与 CO₂ 浓度 | `37.03 °C`，`46,000 ppm` | `36.89 °C`，`46,000 ppm` |

> [!NOTE]
> 在 `transient` 瞬态模式下，`sleeping_mouth` 保持恒定速度入口 `(0, 0, 0.025) m/s` 持续呼气。`BF Carbonfly Manikin` 生成的 `sitting_occupant_mouth` 携带 `HumanRespirationBC` 与默认呼吸频率 `15.0 bpm`，即 $0.25\text{ Hz}$、周期 $4.0\text{ s}$。写出器自动生成 OpenFOAM v13 原生 `flowRateInletVelocity` 正弦入口，振幅 $\pi \dot{V} _ E = 3.770 \times 10^{-4}\text{ m}^3/\text{s}$。呼气半周期输出 $36.89\thinspace^\circ\text{C}$ 与 $46{,}000\text{ ppm}$，吸气半周期经 `inletOutlet` 自动切换为零梯度抽吸周围空气。周期正弦呼吸的专项分析见[正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)。

右侧六通道 `Merge` 汇集 `wall`、`inlet`、`outlet`、`sleeping_body`、`sleeping_mouth` 与 `sitting_occupant`，共输出 `25` 个边界补丁。

### 三维边界与中剖面拓扑

下游 `BF Visualize by BC` 输出下方两张 Ladybug Tools 无头导出图。轴测图中南墙与东墙仅显示线框。中剖面位于 $X = 2.35\text{ m}$，同时穿过顶棚送回风口、坐姿人体对称面及嘴部中心与卧姿人体躯干。卧姿嘴部 $x \in [2.21, 2.27]\text{ m}$ 距该平面约 `0.08 m`。

![双人体与顶棚送回风房间三维轴测边界着色 Ladybug Tools 可视化图](assets/carbonfly-04-gagge-two-node-comfort/geom_bc_iso.svg)

![X 等于 2.35 米垂直中剖面双人体与风口拓扑 Ladybug Tools 示意图](assets/carbonfly-04-gagge-two-node-comfort/geom_section_yz.svg)

## 3. 计算网格与多组分求解配置

![自动网格、模型组装与 600 秒瞬态 Carbonfly 属性 Grasshopper 局部画布](assets/carbonfly-04-gagge-two-node-comfort/gh_snippet_03_mesh_model_cfprops.png)

### 背景网格与瞬态参数

左侧 `BF Auto Mesh` 接收上游 `Mesh Envelope` 至 `_domain`，`cell_size_` 面板设为 `0.28`，`Construct Point` `0.597, 1.5, 1.5` 接入 `loc_in_mesh_`。该锚点沿用上游 `RWTH-E3D/carbonfly` 示例坐标，位于房间偏西侧开阔空气区内，既远离墙体、风口与双人体固体表面，又避开 `0.28 m` 均匀背景网格面的整数倍交线，确保 `snappyHexMesh` 稳定保留室内流体域。

组件在房间外围增加两层缓冲单元，生成覆盖 $[-0.56, 4.56] \times [-0.56, 4.56] \times [-0.56, 3.56]\text{ m}$ 的 `19 × 19 × 15` 六面体背景块。`block_mesh` 与 `loc_in_mesh` 连入 `BF SnappyHexMesh Settings`，`_n_procs_` 设为 `4`，阶梯细分与贴体吸附开启，边界层关闭。

`BF Model` 接收拍平后的 `25` 个 `All Faces` 与 `mesh_settings_`，设定 `_study_type_ = indoor` 与 `_name_ = 04_thermal_comfort_Gagge_two_node_model`。模型向下连接 `BF Visualize by BC`，向右接入 `BF Carbonfly Properties`。

属性面板将 `_sim_mode_` 设为 `transient`，初始 `_amb_co2_ppm_` 设为 `1000.0`，`_amb_temp_c_` 设为 `26.85`。`P1 Radiation` 保持 `True`，发射率 `0.98`，`_turbulence_` 为 `RNGkEpsilon`。

`End Time` 滑块设为 `600` 秒，初始步长 `_delta_t_` 设为 `0.05`，自动开启 `adjustTimeStep` 并约束 `maxCo = 1.0` 与 `maxDeltaT = 0.2 s`。`_write_int_` 设为 `5`，共写出 120 余个时间帧。

### 网格剖面与质量检查

ParaView 无头渲染以 `Surface With Edges` 平行投影模式导出全室 $X = 2.35\text{ m}$ 剖面网格，以及过卧姿嘴部中心 $X = 2.24\text{ m}$ 的局部放大图。

![X 等于 2.35 米同时切过卧姿与坐姿人体的全室贴体网格 ParaView 无头渲染图](assets/carbonfly-04-gagge-two-node-comfort/mesh_full.png)

![X 等于 2.24 米卧姿睡眠人体顶面口部四至五级加密区 ParaView 局部放大图](assets/carbonfly-04-gagge-two-node-comfort/mesh_zoom.png)

房间中部核心区保持 `0.28 m` 背景单元，围护墙体周边细分为 `1` 至 `2` 级，风口与双人体躯干四周细分为 `2` 至 `3` 级，特征尺度 `0.035 m`。放大图中 `sleeping_mouth` $0.06\text{ m} \times 0.08\text{ m}$ 上方平滑过渡至 `4` 至 `5` 级加密，特征尺度达 `0.00875 m`。下两表汇总 `checkMesh` 指标与 `25` 个补丁的面数。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总网格单元数 | `34,208` |
| 六面体单元数 | `29,912`，占比 `87.4%` |
| 多面体与过渡单元数 | `4,296`，多面体 `4,258` 棱柱 `28` 楔体 `10` |
| 总面数与总顶点数 | `113,258` 面、`45,314` 点 |
| 边界补丁总数 | `25` |
| 流体域总容积 | `47.75704 m³` |
| 最大与平均非正交角 | `44.577°` 与 `9.649°` |
| 最大扭曲度 | `2.3704` |
| 最大长宽比 | `4.5853` |
| 最小单元体积 | `1.1583e-06 m³` |
| 失败检查数 | `0`，`Mesh OK` |

| 补丁分组 | 对应补丁名称 | 补丁类型 | 面数 |
| :--- | :--- | :---: | :---: |
| 房间地板与四壁 | `wall_0` 至 `wall_4`，共 5 面 | `wall` | `5,364` |
| 开洞天花板 | `wall_5` | `wall` | `1,359` |
| 顶棚送风口 | `inlet` | `patch` | `81` |
| 顶棚回风口 | `outlet` | `patch` | `81` |
| 卧姿睡眠躯干 | `sleeping_body_0` 至 `sleeping_body_5`，共 6 面 | `wall` | `1,790` |
| 卧姿睡眠嘴部 | `sleeping_mouth` | `patch` | `16` |
| 坐姿躯干面板 | `sitting_occupant_body_*`，共 9 面 | `wall` | `1,154` |
| 坐姿人体嘴部 | `sitting_occupant_mouth` | `patch` | `4` |

`checkMesh` 检查零失败。流体域容积 `47.75704 m³` 与解析净容积吻合至小数点后五位。`sleeping_mouth` 保留 `16` 面，`sitting_occupant_mouth` 保留 `4` 面。

## 4. 模型校验、求解收敛与守恒核对

![模型校验、Carbonfly 瞬态求解与网格质量检查 Grasshopper 局部画布](assets/carbonfly-04-gagge-two-node-comfort/gh_snippet_04_validate_and_run_cf.png)

### 瞬态计算与质量守恒

第三阶段将 `BF Carbonfly Properties` 输出连入 `BF Validate Model` 与 `BF Run Carbonfly`。默认开启 `Validate = True`、`Run Mesh` 与 `Stage ext4`。

依次将 `Write Case` 与 `Run Solver` 置为 `True` 后执行建网、并行分解与 600 秒求解。右侧 `BF Check Mesh` 与 `BF Load Mesh` 读取 `case_dir` 复核网格与 `25` 个补丁。

求解器在 `maxCo = 1.0` 约束下经 `10,332` 个时间步抵达 $t = 600.03\text{ s}$，分段续算累计墙钟耗时约 `4,383 s`。自适应步长位于 `0.0299 s` 至 `0.1604 s` 之间，末步为 `0.0658 s`。初期射流冲击峰值库朗数为 `1.385`，末步全局最大库朗数为 `0.9991`，平均库朗数为 `0.0593`。

末步各方程初始残差分别为 `Ux = 3.83e-04`、`Uy = 7.24e-04`、`Uz = 4.67e-04`、`CO2 = 2.52e-04`、`h = 1.81e-04`、`G = 1.16e-04`、`p_rgh = 5.83e-04`、`k = 9.16e-04` 与 `epsilon = 5.34e-04`。

末帧 $t = 600.03\text{ s}$ 的质量通量场 `phi` 面积分显示，送风口为 `-0.02135662 kg/s`，卧姿嘴部为 `-0.00013320 kg/s`，坐姿嘴部处于正弦呼气初段为 `-0.00002242 kg/s`。总流入为 `0.02151225 kg/s`，回风口排出 `+0.02149302 kg/s`，其余 `21` 个壁面补丁通量绝对值不超过 `2.87e-18 kg/s`。总质量相对守恒误差为 `0.089%`。

### 双呼吸源演化与箱式平衡对照

下表对比 `0` 至 `600 s` 期间八个代表时刻的箱式平衡基准 `1,000.0 ppm`、全室体均二氧化碳与气温、 $X = 2.35\text{ m}$ 切片均值与峰值，以及 CEN/EN 16798-1:2019 的 Category I 与 II 占比。

| 时刻 s | 箱式基准 CO₂ ppm | 全室体均 CO₂ ppm | 切片均值 CO₂ ppm | 切片峰值 CO₂ ppm | 全室体均温度 °C | EN I / II 占比 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `1000.0` | `1000.0` | `1000.0` | `1000.0` | `26.85` | `0.00% / 100.00%` |
| `49.99` | `1000.0` | `999.8` | `985.4` | `1613.2` | `25.19` | `15.42% / 83.73%` |
| `100.02` | `1000.0` | `999.3` | `1001.7` | `3251.3` | `24.18` | `13.92% / 83.51%` |
| `200.02` | `1000.0` | `997.3` | `1021.9` | `2690.5` | `23.15` | `1.93% / 96.15%` |
| `299.99` | `1000.0` | `995.1` | `1008.7` | `2071.8` | `22.76` | `14.56% / 82.23%` |
| `399.98` | `1000.0` | `993.7` | `1014.6` | `4119.1` | `22.61` | `1.93% / 95.93%` |
| `500.03` | `1000.0` | `991.9` | `1016.6` | `1805.9` | `22.55` | `1.50% / 95.29%` |
| `600.03` | `1000.0` | `992.1` | `1023.7` | `3209.3` | `22.53` | `1.93% / 96.15%` |

全室体均二氧化碳浓度贴近 `1,000.0 ppm` 平衡线缓降至 `992.1 ppm`，偏低约 `7.9 ppm`。该差异源于两项三维效应。一方面 `20.0 °C` 低温送风密度略高，使实际新风质量流量占优。另一方面坐姿人体位于回风口正下方，上升热羽流将部分暖呼气直接送往排风口。全室体均气温由 `26.85 °C` 降至 `22.53 °C`，在 `500` 至 `600 s` 间仅降 `0.02 °C`，趋于准热平衡。

$X = 2.35\text{ m}$ 切片均值较全室体均值高约 `20` 至 `32 ppm`，末帧为 `1,023.7 ppm`。局部峰值随坐姿正弦呼吸相位与羽流摆动在 `1,806` 至 `4,119 ppm` 间波动。低风速混合不足环境下，呼吸带周边存在显著浓度富集，超出单区充分混合假设的预测水平。

## 5. 解耦时序采样与双分支热舒适管线

![YZ 切片时序采样、清醒与睡眠双分支 Gagge 热舒适及四路预览 Grasshopper 局部画布](assets/carbonfly-04-gagge-two-node-comfort/gh_snippet_05_dual_gagge_preview.png)

后处理与求解完全解耦，切换切片、调整被褥厚度或更换标准无需重算流场。上方泳道由滑块 `Slice X (m)` 控制坐标，默认 `2.35`，范围 `0.20` 至 `3.80`。通过 `Construct Point` 与 `YZ Plane` 驱动 `Rectangle` 的 `0 To 4.0` 与 `0 To 3.0` 尺寸，再经 `Boundary Surfaces` 与 `Mesh Surface` 生成 `U = 24`、`V = 20` 共 `480` 个网格单元，尺寸 `0.167 m × 0.150 m`。

网格接入 `BF Post Probe Grid`，`_name_` 为 `cf_slice`，`_fields_` 为 `CO2`、`T` 与 `U`。探针云与 `solution` 接入 `BF Probe Series`，开启 `Run Post` 输出全部时刻序列，并由 `List Item` 与 `Frame Index` 选取帧。落入双人体内的 `13` 个面心按原索引置空，其中卧姿内 `6` 点、坐姿内 `7` 点，保留 `467` 个有效流体点。

下方泳道将选定帧分流至三条支路，共享左侧 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`。上方支路接入 `BF Load Probe Result`，由 `CFD Field` 列表切换 `CO2`、`T_C` 与 `U`，并配合 `Arrow Scale` 与 `color_mode_ = 1`。其中 `color_mode_` 支持四种着色模式，分别为 `0` 原始单元平涂、`1` 共享顶点连续插值、`2` 保留单元中心实测值插值以及 `3` 仅作用于显示颜色的共边邻域平滑滤波。

中间支路为标签 `IAQ & Gagge` 的首个 `BF Carbonfly IAQ Comfort`，设 `co2_unit_ = mass_fraction`、`_outdoor_co2_ = 400`，按 `IAQ Standard` 切换七套标准。热舒适参数为 `_rh_ = 50.0`、`_met_ = 1.2`、`_clo_ = 0.5` 与 `_position_ = sitting`。

下方支路为标签 `Gagge Sleep` 的第二个 `BF Carbonfly IAQ Comfort`，设 `_position_ = sleeping`。滑块 `Quilt (cm)` 控制被褥厚度，默认 `3.0`，范围 `0.5` 至 `8.0`，激活 Yan et al. (2022) 睡眠双节点模型。

最右侧四路 `Stream Filter` 由 `Preview Layer` 切换四个图层。`0` 为 `Model BCs`，`1` 为 `CFD Slice`，`2` 为 `Carbonfly IAQ / Gagge`，`3` 为 `Gagge Sleep (Yan 2022)`。

输出送入 `LB Preview VisualizationSet`，由 `IAQ / Comfort Metric` 控制 `data_set_` 切换 `CO2 (ppm)`、`SET (C)`、`PMV (Gagge)`、`T_skin (C)` 与 `T_core (C)`。

## 6. 末帧流场、双节点对照与 IAQ 分级

### 物理场切片与双柱状呼气羽流

下方四张 $t = 600.03\text{ s}$ 时刻 $X = 2.35\text{ m}$ 切片沿用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1` 导出，外置右侧 3D 图例。人体内 `13` 个固体采样点留白并加细框，顶棚蓝线与红线标示送风口与回风口。

![末帧 600 秒二氧化碳浓度垂直切片 Ladybug Tools 可视化图](assets/carbonfly-04-gagge-two-node-comfort/field_CO2.svg)

![末帧 600 秒空气温度垂直切片 Ladybug Tools 可视化图](assets/carbonfly-04-gagge-two-node-comfort/field_T.svg)

空气温度色标范围设为 `20.0` 至 `25.0 °C`，卧姿近壁热边界层峰值 `33.67 °C` 以深红饱和显示。二氧化碳色标范围设为 `450` 至 `1,400 ppm`，局地呼气核心峰值达 `3,209.3 ppm`。

送风初速为 `0.05 m/s`，冷射流穿透有限，在 `(2.35, 1.083, 2.925) m` 处形成低温洁净团，温度 `20.34 °C`，二氧化碳 `477.9 ppm`。其余区域风速均值 `0.089 m/s`，95 分位 `0.150 m/s`。全场速度峰值 `0.206 m/s` 出现在坐姿肩顶上方 `(2.35, 2.917, 1.275) m`，由体表自然对流热羽流驱动。

二氧化碳呈双柱状分布。卧姿人体向上呼出的 `37.03 °C` 气流在 `(2.35, 0.583, 0.825) m` 处形成切片峰值 `3,209.3 ppm`，随上升羽流向左上方扩散。坐姿人体头顶呼气羽流沿体表热羽流直冲顶棚回风口，在回风口下方形成 `1,100` 至 `1,300 ppm` 的排风通道。

### 清醒与睡眠双节点热舒适对照

以下两张 `SET` 云图采用统一色标 `17.5` 至 `24.5 °C`。下表汇总末帧 `467` 个有效流体点的全部物理量与两套双节点指标统计。

![末帧 600 秒坐姿清醒 Gagge 双节点标准有效温度切片 Ladybug Tools 可视化图](assets/carbonfly-04-gagge-two-node-comfort/field_SET_awake.svg)

![末帧 600 秒卧姿睡眠 Yan 2022 双节点标准有效温度切片 Ladybug Tools 可视化图](assets/carbonfly-04-gagge-two-node-comfort/field_SET_sleep.svg)

| 切片物理量或双节点指标 $t = 600.03\text{ s}$ | 最小值 | 空间均值 | 95 分位数 | 最大值 |
| :--- | :---: | :---: | :---: | :---: |
| 二氧化碳浓度 `CO2` ppm | `477.9` | `1023.7` | `1091.6` | `3209.3` |
| 空气温度 `T` °C | `20.34` | `22.77` | `23.00` | `33.67` |
| 风速幅值 `U` m/s | `0.000` | `0.089` | `0.150` | `0.206` |
| 坐姿清醒 `SET` °C，`met=1.2, clo=0.5` | `19.60` | `22.08` | `22.30` | `33.10` |
| 坐姿清醒 `PMV_Gagge` | `-0.46` | `-0.21` | `-0.18` | `+2.53` |
| 坐姿清醒热感觉 `t_sens` | `-0.20` | `0.00` | `-0.01` | `+2.10` |
| 坐姿清醒皮肤温度 `T_skin` °C | `31.90` | `33.33` | `33.45` | `35.33` |
| 坐姿清醒核心温度 `T_core` °C | `36.85` | `36.86` | `36.86` | `36.99` |
| 卧姿睡眠 `SET` °C，`quilt=3.0 cm` | `15.88` | `19.32` | `19.64` | `37.97` |
| 卧姿睡眠热感觉 `t_sens`，Yan 2022 | `+1.04` | `+1.09` | `+1.10` | `+1.28` |
| 卧姿睡眠不舒适度 `disc`，Yan 2022 | `+0.76` | `+0.87` | `+0.86` | `+4.46` |
| 卧姿睡眠皮肤温度 `T_skin` °C | `33.55` | `33.62` | `33.62` | `33.89` |
| 卧姿睡眠核心温度 `T_core` °C | `37.03` | `37.03` | `37.03` | `37.03` |

面对同一 `22.77 °C` 与 `0.089 m/s` 微环境，坐姿清醒模型经 60 分钟积分后，皮肤温度降至 `33.33 °C`，核心温度稳定在 `36.86 °C`。`PMV_Gagge` 均值为 `-0.21`，`t_sens` 为 `0.00`，送风口冷团局部微凉至 `PMV = -0.46`。

Yan et al. (2022) 睡眠模型因床垫遮蔽与 `3.0 cm` 被褥包覆，体表外露面积系数由 `1.075` 降至 `0.8619`。睡眠皮肤温度均值维持 `33.62 °C`，较清醒高 `+0.28 °C`，全室极差仅 `0.34 °C`。核心温度恒为 `37.03 °C`，较清醒高 `+0.17 °C`，与睡眠呼气温度 `37.03 °C` 一致。全室睡眠 `t_sens` 处于 `+1.04` 至 `+1.28`，均值 `+1.09`。

> [!NOTE]
> 在统一色标下，室内主流区坐姿清醒 `SET` 均值为 `22.08 °C`，卧姿睡眠 `SET` 均值为 `19.32 °C`，而在近壁 `33.67 °C` 处睡眠 `SET` 升至 `37.97 °C`。该差异源自标准有效温度的定义与积分步长。Yan (2022) 模型默认以单分钟步长从高初始皮温 `33.7 °C` 评估散热通量，而反算 `SET` 的参考环境仍采用无床垫遮蔽的常规因子 $f _ {a,\text{cl,s}} = 1 + 0.25 R _ {\text{clo,s}}$。高皮温 `33.62 °C` 向 `22.77 °C` 环境释放较大显热流时，折算至参考环境对应更低的等效温度 `19.32 °C`。

### 七套 IAQ 标准分级对照

末帧切片平均二氧化碳浓度 `1,023.7 ppm`，95 分位数 `1,091.6 ppm`，横跨 `1,000 ppm` 常见限值。七套国际标准在 `467` 个有效流体点上的分级统计如下。

| 国际标准 | 判定基准类型 | 达标与优良等级占比 | 关注与超标等级占比 |
| :--- | :---: | :---: | :---: |
| `EN 16798-1` 欧盟 | 相对增量 $\Delta\text{CO} _ 2$ | Cat I `1.93%`，II `96.15%` | III `0.86%`，IV `1.07%` |
| `SS 554` 新加坡 | $\Delta\text{CO} _ 2 \le 700\text{ ppm}$ | Acceptable `95.50%` | Unacceptable `4.50%` |
| `NBR 16401 / 17037` 巴西 | $\Delta\text{CO} _ 2 \le 700\text{ ppm}$ | Acceptable `95.50%` | Unacceptable `4.50%` |
| `LEHB` 日本 | 绝对限值 $\le 1000\text{ ppm}$ | Acceptable `55.67%` | Unacceptable `44.33%` |
| `DOSH ICOP` 马来西亚 | 绝对限值 $\le 1000\text{ ppm}$ | Acceptable `55.67%` | Unacceptable `44.33%` |
| `UBA 2008` 德国 | 绝对限值 `< 1000 / 2000 ppm` | Safe `55.67%` | Conspicuous `43.25%`，Unacc `1.07%` |
| `HK EPD` 中国香港 | 绝对限值 $\le 800 / 1000\text{ ppm}$ | Exc `1.07%`，Good `54.60%` | Unacceptable `44.33%` |

以室内外差值为判据的 `EN 16798-1`、`SS 554` 与 `NBR` 在室外 `400 ppm` 基准下均给出 `95.5%` 以上可接受占比，超标区集中于双人上方呼气羽流核心。执行 `1,000 ppm` 绝对上限的 `LEHB`、`DOSH`、`UBA` 与 `HK EPD` 均统计出超过 `44.3%` 的剖面空间超出优良阈值。单人强迫机械通风稳态基线见[机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)，离散监测点时序统计见[多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md)。

> [!NOTE]
> 本算例的计算假设如下。计算采用单一 `34,208` 单元 `snappyHexMesh` 网格且未添加壁面棱柱边界层，未开展网格与时间步独立性对比。卧姿人体以长方体与恒温 `33.67 °C` 近似覆被表面，未显式建立被褥多孔传热与床垫导热。`BF Carbonfly IAQ Comfort` 默认以局部空气温度近似平均辐射温度。室内空气与双人体相对湿度恒定为 `50%`，未耦合出汗与呼吸潜热带来的水蒸气传输。

## 参考文献

- Huang, Q., et al. (2026). *Carbonfly: An integrated indoor CFD simulation tool for CO₂ dispersion and thermal comfort in Grasshopper/OpenFOAM*. SoftwareX, RWTH Aachen University (E3D). Repository [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Gagge, A. P., Stolwijk, J. A. J., & Nishi, Y. (1971). *An effective temperature scale based on a simple model of human physiological regulatory response*. ASHRAE Transactions, Vol. 77, Part 1, pp. 247–262.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, Vol. 92, Part 2B, pp. 709–731.
- Yan, S., Xiong, J., Kim, J., & de Dear, R. (2022). *A two-node model of human thermoregulation during sleep*. Building and Environment, Vol. 221, 109300.
- Du Bois, D., & Du Bois, E. F. (1916). *A formula to estimate the approximate surface area if height and weight be known*. Archives of Internal Medicine, 17(6), 863–871.
- European Committee for Standardization (2019). *EN 16798-1:2019 Energy Performance of Buildings — Ventilation for Buildings — Part 1: Indoor Environmental Input Parameters for Design and Assessment of Energy Performance of Buildings*.

## 相关页面

- [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)
- [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)
- [多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

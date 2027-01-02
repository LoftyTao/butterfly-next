# 自然通风动态开窗与人体呼吸瞬态求解

南墙只有一扇窗，窗面上却可以同时有冷空气进入、暖空气排出。若把整扇窗的通量直接相加，方向相反的两股气流会大致抵消。研究单侧开窗的换气能力，需要知道进出流各有多大、流向在哪里翻转，以及新风进入后先到达房间的哪个高度。

本文以 Grasshopper 案例 [`examples/grasshopper/carbonfly/03a_simple_nat_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/03a_simple_nat_vent_human_lod0_transient.gh) 为对象。

该算例对应亚琛工业大学能源效率与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D) 开源项目 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly) 的自然通风与人体瞬态基准。

与[机械送风](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)不同，这里没有预先给定进风速度。在 Grasshopper 中把整扇窗设为一个动态开口，让每个网格面按局部压力和流向交换空气。再把窗面分成水平窄带，分别与热压模型给出的中性面高度和单向风量比较。

## 1. 物理问题与热压通风理论

### 1.1 几何尺度与初始边界条件

计算域为长 $L_x = 3.5\text{ m}$、进深 $L_y = 3.5\text{ m}$、净高 $H = 3.0\text{ m}$ 的单室房间，空间范围 $[0, 3.5] \times [0, 3.5] \times [0, 3.0]\text{ m}^3$，毛容积 $36.75\text{ m}^3$。南墙 $y = 0$ 开设宽 $W_w = 1.4\text{ m}$、高 $H_w = 1.2\text{ m}$ 的矩形外窗 `window`，占据 $x \in [1.2, 2.6]\text{ m}$、 $z \in [1.1, 2.3]\text{ m}$，有效面积 $A_w = 1.68\text{ m}^2$。

室内放置面向南窗 $-Y$ 方向、方位角 $180^\circ$ 的坐姿 LOD0 人体 `occupant_1`。基点位于 $(2.0, 2.2, 0.2)\text{ m}$，肩宽 $0.34\text{ m}$，厚 $0.17\text{ m}$，躯干高 $1.08\text{ m}$，占据 $x \in [1.83, 2.17]\text{ m}$、 $y \in [2.115, 2.285]\text{ m}$、 $z \in [0.20, 1.28]\text{ m}$，体积 $0.0624\text{ m}^3$。扣除人体后净空气容积为 $V _ {\text{air}} = 36.6876\text{ m}^3$。

头顶至嘴部垂直距 `stv_height` 为 $0.17\text{ m}$，嘴部中心坐标 $(2.0, 2.115, 1.11)\text{ m}$，与南窗及 $X = 2.0\text{ m}$ 的 `YZ` 剖面共面。

初始时刻 $t = 0\text{ s}$ 室内空气静止，气温 $T_0 = 26.85\text{ °C}$、即 $300.0\text{ K}$， $\text{CO} _ 2$ 浓度 $1,000\text{ ppm}$，对应 $Y _ {\text{CO} _ 2,0} = 1.5186 \times 10^{-3}$。六面围护壁面维持 $22.0\text{ °C}$ 恒温无滑移。南窗采用无外加风压的动态开口 `OpeningBC`，室外气温 $12.0\text{ °C}$、即 $285.15\text{ K}$，室外 $\text{CO} _ 2$ 为 $400\text{ ppm}$，对应 $Y _ {\text{CO} _ 2,\text{out}} = 6.0765 \times 10^{-4}$。

当前默认方案在无外加风压时启用 `transient-v13` 数值配置，并针对静室自然通风同步开启 `hydrostaticInitialisation` 静水压场初始化，对初始静压场 `0/ph_rgh` 执行 `5` 轮校正。窗面速度采用 `pressureInletOutletVelocity` 且初值为 `(0, 0, 0)`，局部通量向外即 $\phi_f > 0$ 时按零法向梯度外推速度，局部通量向内即 $\phi_f < 0$ 时将切向速度置零并由面通量反算入流法向速度。窗面修正压力 `p_rgh` 采用 `prghUniformDensityHydrostaticPressure`，由室外理想气体混合物常数 $R _ {\text{mix,out}} = 8314.462618\,[(1 - Y _ {\text{CO} _ 2,\text{out}})/M _ {\text{air}} + Y _ {\text{CO} _ 2,\text{out}}/M _ {\text{CO} _ 2}]$ 与参考绝压共同确定室外冷空气柱密度 $\rho _ {\text{ref}} = (p _ {\text{ref}} + p _ {\text{gauge}})/(R _ {\text{mix,out}} T _ {\text{out}}) \approx 1.222\text{ kg/m}^3$，从而沿窗高方向施加连续的静水压分布。温度、`CO2`、`air` 及湍流场 `k`、`epsilon` 均采用 `inletOutlet`，出流面沿用零法向梯度携出室内空气属性，入流面自动切换为室外定值 $12.0\text{ °C}$ 与 $400\text{ ppm}$。辐射场 `G` 在固壁与人体表面采用发射率 $0.98$ 的 `MarshakRadiation`，在开放窗面则取黑体近似发射率 $1.0$。当窗面施加非零外加风压或总压时，写出器自动回退至 `standard` 配置，窗面 `p_rgh` 改用 `totalPressure` 并以 `p0` 施加风压。

人体九面躯干维持 $34.7\text{ °C}$、即 $307.85\text{ K}$ 恒温。嘴部选用 `heavy` 活动等级对应较大的未缩放基准面积 $2.5 \times 10^{-4}\text{ m}^2$ 并经十倍放大至 $25.0\text{ cm}^2$，以便体网格稳定解析口腔射流。同时将分钟通气量显式覆写为静息典型值 $7.2\text{ L/min}$ 保持体积流量守恒，对应名义连续呼气流速 $0.048\text{ m/s}$，下游热舒适评估另按办公静坐代谢率 `met = 1.2` 独立设定。本例按恒定流量呼出 $36.0\text{ °C}$、 $46,000\text{ ppm}$ 气体，按干空气摩尔质量 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与二氧化碳摩尔质量 $M _ {\text{CO} _ 2} = 44.01\text{ g/mol}$ 代入质量分数换算式 $Y _ {\text{CO} _ 2} = x _ {\text{CO} _ 2} M _ {\text{CO} _ 2} / [x _ {\text{CO} _ 2} M _ {\text{CO} _ 2} + (1 - x _ {\text{CO} _ 2}) M _ {\text{air}}]$，得精确质量分数 $Y _ {\text{CO} _ 2} = 0.068263$。

### 1.2 控制方程与热压中性面机理

空气建模为干空气 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与二氧化碳 $M _ {\text{CO} _ 2} = 44.01\text{ g/mol}$ 的可压缩理想混合气体，参考绝对压力取 Carbonfly 默认工程基准 $p _ {\text{ref}} = 100,000\text{ Pa}$，区别于海平面标准大气压 $101,325\text{ Pa}$，分子黏度遵循 Sutherland 定律。OpenFOAM Foundation v13 瞬态 `multicomponentFluid` 在 PIMPLE 框架下联立求解质量、动量、显焓、二氧化碳质量分数与 P1 辐射方程。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u} \mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x}) \nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\frac{\partial (\rho h)}{\partial t} + \nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot \left[\left(\alpha + \frac{\mu_t}{Pr_t}\right)\nabla h\right] + S_{\text{rad}}$$

$$\frac{\partial (\rho Y_{\text{CO}_2})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{Sc_t}\right)\nabla Y_{\text{CO}_2}\right]$$

$$-\nabla \cdot \left(\frac{1}{3\kappa}\nabla G\right) = \kappa \left(4\sigma T^4 - G\right)$$

各方程量纲严格自洽。连续性与组分方程各项单位均为 $\text{kg/(m}^3\cdot\text{s)}$，组分扩散项中 $\rho D _ {\text{CO} _ 2}$ 与 $\mu_t / Sc_t$ 均具有动力扩散率量纲 $\text{kg/(m}\cdot\text{s)}$。动量方程各项单位为 $\text{N/m}^3$，修正压力定义为 $p _ {\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$，其中 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$，由梯度恒等式 $-\nabla p _ {\text{rgh}} - (\mathbf{g} \cdot \mathbf{x}) \nabla \rho = -\nabla p + \rho \mathbf{g}$ 可知浮力体源已精确并入压力与密度梯度项。显焓与辐射方程各项单位均为 $\text{W/m}^3$，式中显焓 $h$ 单位为 $\text{J/kg}$，层流动力热扩散系数 $\alpha = \lambda / c_p$ 与湍流项 $\mu_t / Pr_t$ 同为 $\text{kg/(m}\cdot\text{s)}$。求解器内部同时保留动能输运、压力功与重力功项，但在室内低马赫数流动即 $\text{Ma} < 3 \times 10^{-3}$ 下量级可忽略。湍流选用 RNG $k\text{-}\varepsilon$ 模型，$Pr_t = 0.85$，$Sc_t = 0.7$。P1 辐射关闭介质散射，表面发射率与介质吸收系数 $\kappa$ 均沿用 Carbonfly 默认简化数值 $0.98$，其中 $\kappa = 0.98\text{ m}^{-1}$ 用于室内灰体辐射耦合近似，不代表干燥洁净空气的真实红外吸收系数，入射辐射强度 $G$ 单位为 $\text{W/m}^2$，辐射热源项为 $S _ {\text{rad}} = \kappa (G - 4\sigma T^4)$，Stefan-Boltzmann 常数 $\sigma = 5.670374419 \times 10^{-8}\text{ W/(m}^2\cdot\text{K}^4)$。体积浓度 $\text{ppmv}$ 与质量分数 $Y _ {\text{CO} _ 2}$ 换算如下。

$$Y_{\text{CO}_2} = \frac{x_{\text{CO}_2} M_{\text{CO}_2}}{x_{\text{CO}_2} M_{\text{CO}_2} + (1 - x_{\text{CO}_2}) M_{\text{air}}}, \qquad x_{\text{CO}_2} = C_{\text{ppm}} \times 10^{-6}$$

无风纯热压工况下，室外冷空气密度 $\rho _ {\text{out}}$ 高于室内暖空气密度 $\rho _ {\text{in}}$，两者静水压梯度之差在窗高 $H_w$ 方向建立线性跨窗静压分布。设中性面高程为 $z_n$，该处室内外静压相等，则任意高度 $z$ 处的跨窗压差满足下式。

$$\Delta p(z) = p_{\text{ext}}(z) - p_{\text{int}}(z) = -(\rho_{\text{out}} - \rho_{\text{in}}) g (z - z_n)$$

中性面以下即 $z < z_n$ 时 $\Delta p(z) > 0$，冷空气在负浮力驱动下自窗台区域涌入房间。中性面以上即 $z > z_n$ 时 $\Delta p(z) < 0$，室内较暖空气受正浮力抬升经窗楣区域外溢。经典单侧开窗理论 Warren (1977)、Linden (1999) 与 Caciolo et al. (2011) 指出均匀温差下中性面位于窗高几何中点 $z _ {\text{mid}} = 1.70\text{ m}$ 附近，单向换气风量公式如下。

$$Q_{\text{theory}} = \frac{1}{3} C_d A_w \sqrt{\frac{g H_w \Delta T}{T_{\text{avg}}}}$$

式中 $C_d \approx 0.61$ 为锐缘矩形窗孔流量系数， $\Delta T = T _ {\text{room}} - T _ {\text{out}}$， $T _ {\text{avg}}$ 为室内外绝对平均温度。Maas (1995) 博士论文基于单侧开窗实测换气实验拟合得到经验关系式 $Q _ {\text{Maas}} = 0.5 A_w \sqrt{0.0056 u^2 + 0.0037 H_w \Delta T + 0.012}$，单位为 $\text{m}^3/\text{s}$，乘以 $3600$ 折合 $\text{m}^3/\text{h}$，该式已内置于 `butterfly_carbonfly.physiology.air_exchange_rate_maas1995`。式中 $u$ 为室外未受扰动来流风速，单位为 $\text{m/s}$，本算例无主导风压取 $u = 0$，三项经验系数 $0.0056$、 $0.0037$ 与 $0.012$ 分别对应风压驱动项、热压浮力项与室外微风脉动底噪项。

由于 OpenFOAM 边界面法向指向计算域外侧，面质量通量 $\phi_f < 0$ 表示室外进流， $\phi_f > 0$ 表示室内出流。评价单一双向窗面的真实换气能力时，必须严格区分窗面双向绝对进出质量流量与净质量差。

$$\dot{m}_{\text{in}} = \sum_{\phi_f < 0} (-\phi_f), \qquad \dot{m}_{\text{out}} = \sum_{\phi_f > 0} \phi_f, \qquad \frac{d}{dt}\int_{V_{\text{air}}} \rho\, dV = \dot{m}_{\text{in}} - \dot{m}_{\text{out}} + \dot{m}_{\text{mouth}}$$

式中绝对进流 $\dot{m} _ {\text{in}}$ 与按面密度折算的单向进风体积流量 $Q _ {\text{in}} = \sum _ {\phi_f < 0}(-\phi_f / \rho_f)$ 表征空气置换能力，可与上述单向理论风量直接对照。若把绝对进流与出流直接相加，会将一次空气交换计入两次。若仅对全窗通量做代数求和得到微小净差 $\dot{m} _ {\text{in}} - \dot{m} _ {\text{out}}$，进出两股主流彼此抵消，余量仅反映可压缩室内空气降温增密时的质量蓄积率与呼气源贡献。

## 2. 南向动态窗与人体搭建

在米制单位的 Rhino 8 文档中打开 [`03a_simple_nat_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/03a_simple_nat_vent_human_lod0_transient.gh)。写盘、求解与后处理开关默认处于关闭状态。

### 2.1 房间包络与南墙开洞

![房间包络与南墙精确窗洞 Grasshopper 局部画布](assets/carbonfly-03a-nat-vent-human-transient/gh_snippet_01_south_window_cutout.png)

画布第一段采用原生几何组件在南墙平面精准挖洞以消除共面重叠。上方泳道 `Domain Box` 命名 `Room Envelope`，接收区间 `0 To 3.5`、`0 To 3.5` 与 `0 To 3.0`，连入 `BF Room` 的 `_geo` 端口，`_name_` 为 `room_env`。

下方泳道处理 $y = 0$ 南墙开洞。原点 `0,0,0` 连入 `XZ Plane` 构建南墙基准面，接入两个 `Rectangle` 组件。`Outer Rect` 区间 `0 To 3.5` 乘 `0 To 3.0`，`Dynamic Window Rect` 区间 `1.2 To 2.6` 乘 `1.1 To 2.3`。

两条曲线经 `Merge` 送入 `Boundary Surfaces` 生成带孔南墙。`Dynamic Window Rect` 另行接入 `Boundary Surfaces` 输出窗户曲面。其余五面墙体同样由原生矩形生成，合并为六面 `Room Walls (6)`。

### 2.2 动态窗与 LOD0 人体边界

![壁面、动态开窗 OpeningBC 与 LOD0 人体边界绑定 Grasshopper 局部画布](assets/carbonfly-03a-nat-vent-human-transient/gh_snippet_02_opening_bc_and_manikin.png)

三条平行泳道绑定物理边界与表面加密等级。顶部泳道将 `Room Walls (6)` 接入 `BF Face`，`_name_` 设为 `wall` 并展开为 `wall_0` 至 `wall_5`。`22.0` 经 `BF Wall` 连入 `_bc_`，加密范围 `1` 至 `2`。

中部泳道配置动态窗。`BF Boundary Condition` 的 `_bc_type_` 设为 `OpeningBC`，滑块 `Outdoor T (C)` 当前值 `12.0`、范围 `0.0` 至 `26.0` 接入 `temperature_c_`，`pressure_` 设为 `0.0`，`co2_ppm_` 设为 `400`。输出与 `Dynamic Window` 曲面、`_name_ = window`、`_type_ = Opening` 及 `2` 至 `3` 级加密连入 `BF Face`。

底部泳道调用 `BF Carbonfly Manikin`。`Construct Point` 坐标 `2.0`、`2.2`、`0.2` 接入 `_base_pt_`。其余输入依次为 `occupant_1`、肩宽 `0.34`、高度 `1.08`、头顶至嘴距 `0.17`、活动等级 `heavy`、通气量 `7.2`、放大倍率 `10.0`、方位角 `180.0`、体表温度 `34.7`、呼气温度 `36.0`、呼气浓度 `46000`、`Sinusoidal Breath = False` 与体重 `60.0`。其中 `heavy` 等级提供较大的基准口腔面积 $2.5 \times 10^{-4}\text{ m}^2$，放大十倍后达 $25.0\text{ cm}^2$ 便于网格稳定捕捉口腔射流。通气量显式覆写为静息值 `7.2 L/min` 并据此折算呼气流速，下游热舒适另按办公静坐 `met = 1.2` 评估。保持 `Sinusoidal Breath = False` 时，室内气流和温度仍随时间变化，嘴部不随呼吸频率换向。

九片体表恒温壁面加密层级为 `2` 至 `3`，一片嘴部呼吸面加密层级为 `4` 至 `5`。按 Du Bois (1916) 公式参考体表面积为 $1.220\text{ m}^2$，几何体表面积 $1.2147\text{ m}^2$，放大后嘴部面积 $25.0\text{ cm}^2$。三条泳道经 `Merge` 汇集为 `All Faces`。

### 2.3 三维边界拓扑与剖面示意

以下两张 Ladybug Tools 无头导出图分别展示西南轴测边界着色与 $X = 2.0\text{ m}$ 处的 `YZ` 垂直中剖面尺寸标注。图中南窗 $z \in [1.1, 2.3]\text{ m}$、嘴部 $y = 2.115\text{ m}$ 与 $z = 1.11\text{ m}$ 及 `24` 乘 `24` 切片探针网格在同一纵剖面对齐。

![自然通风动态开窗房间与 LOD0 人体边界条件三维轴测图](assets/carbonfly-03a-nat-vent-human-transient/geom_bc_iso.svg)

![X 等于 2.0 米处 YZ 垂直剖面尺寸与单侧热压交换示意图](assets/carbonfly-03a-nat-vent-human-transient/geom_section_yz.svg)

## 3. 贴体网格与瞬态配置

![背景网格、贴体加密设置与瞬态 Carbonfly 属性 Grasshopper 局部画布](assets/carbonfly-03a-nat-vent-human-transient/gh_snippet_03_mesh_model_cfprops.png)

### 3.1 背景网格与瞬态属性

`BF Auto Mesh` 接收 `Mesh Envelope`、`cell_size_ = 0.28` 及 `Inside Point` 坐标 `(0.6, 2.1, 1.5)`。该种子点位于西侧开阔自由流体域内部，远离人体与全部围护壁面，供 `snappyHexMesh` 保留室内空气域。六向各扩展两层单元，生成覆盖 $[-0.56, 4.06] \times [-0.56, 4.06] \times [-0.56, 3.56]\text{ m}^3$ 的 `17` 乘 `17` 乘 `15` 背景网格域。`BF SnappyHexMesh Settings` 设 `_n_procs_ = 4`。

`BF Model` 接收展平的 `All Faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `03a_simple_nat_vent_human_lod0_transient`，规范化标识为 `bf_03a_simple_nat_vent_human_lod0_transient`。

`BF Carbonfly Properties` 设 `_sim_mode_ = transient`。本例未指定窗风压，默认使用 `transient-v13`。自适应步长上限为 0.005 秒，目标最大库朗数为 0.5。其余参数为 `_amb_co2_ppm_ = 1000.0`、`_amb_temp_c_ = 26.85`、`P1 Radiation = True`、`_turbulence_ = RNGkEpsilon`、`End Time = 300`、`_delta_t_ = 0.05` 及 `_write_int_ = 5`。

### 3.2 贴体网格形态与质量指标

ParaView 无头渲染的 $X = 2.0\text{ m}$ 剖面图中，核心区保持 $0.28\text{ m}$ 六面体单元，左侧南窗 $z \in [1.1, 2.3]\text{ m}$ 与右侧人体周围为 `2` 至 `3` 级加密，嘴部 $z = 1.11\text{ m}$ 处嵌套 `4` 至 `5` 级微尺度单元。

![X 等于 2.0 米 YZ 剖面全室计算网格 ParaView 无头渲染图](assets/carbonfly-03a-nat-vent-human-transient/mesh_full.png)

![南墙动态窗与 LOD0 人体及嘴部局部加密区 ParaView 无头渲染图](assets/carbonfly-03a-nat-vent-human-transient/mesh_zoom.png)

`checkMesh` 检验零失败，十七个补丁全部保留，统计见下两表。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `22,883` |
| 六面体单元数 | `20,164` |
| 过渡多面体单元数 | `2,719` |
| 总面数 | `75,783` |
| 内部面数 | `68,800` |
| 总顶点数 | `30,414` |
| 最大非正交角 | `39.581°` |
| 平均非正交角 | `9.224°` |
| 最大扭曲度 | `2.203` |
| 最大长宽比 | `4.113` |
| 最小单元体积 | `1.8273e-06 m³` |
| 空气域总体积 | `36.6876 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 对应部位 | 补丁类型 | 面数 | 面积 |
| :--- | :---: | :---: | :---: | :---: |
| `wall_0` | 房间地板 | `wall` | `1,063` | `12.250 m²` |
| `wall_1` | 西侧墙面 | `wall` | `848` | `10.500 m²` |
| `wall_2` | 东侧墙面 | `wall` | `848` | `10.500 m²` |
| `wall_3` | 北侧墙面 | `wall` | `848` | `10.500 m²` |
| `wall_4` | 房间天花板 | `wall` | `976` | `12.250 m²` |
| `wall_5` | 开窗南墙 | `wall` | `884` | `8.822 m²` |
| `window` | 南墙动态窗 | `patch` | `360` | `1.678 m²` |
| `occupant_1_body_*` | 人体躯干九面合计 | `wall` | `1,148` | `1.214 m²` |
| `occupant_1_mouth` | 人体嘴部呼吸口 | `patch` | `8` | `0.00258 m²` |

空气域总体积 `36.6876 m³` 与解析净容积偏差低于 `0.0001%`。南窗保留 `360` 个网格面、`1.6779 m²`，嘴部保留 `8` 个网格面、`25.8 cm²`。

## 4. 窗面双向流量与热压公式对照

![模型校验、Carbonfly 瞬态求解与网格检查 Grasshopper 局部画布](assets/carbonfly-03a-nat-vent-human-transient/gh_snippet_04_validate_and_run_cf.png)

### 4.1 求解过程与时序演进

`BF Validate Model` 检查补丁和属性。保留 `Run Mesh` 与 `Stage ext4`，打开 `Write Case`，在 `BF Run Carbonfly` 的 `report` 中核对方案后再打开 `Run Solver`。建网后确认 `window` 覆盖整个窗洞。这里不预先将窗面切成上下两块，分带统计在取得结果后进行。

当前静水压开口方案即 `transient-v13` 已检查启动阶段，其窗面 `p_rgh` 采用 `prghUniformDensityHydrostaticPressure` 并对恒定呼气嘴部输出 `flowRateInletVelocity`。下文的 300 秒时序、窗面通量和图件取自早期算例，对应 `standard` 压力配置与 `15 bpm` 正弦呼吸，窗面 `p_rgh` 施加零参考 `totalPressure`。由于 `totalPressure` 与 `prghUniformDensityHydrostaticPressure` 沿窗高建立的静压差分布不同，且正弦呼吸与恒定呼气改变口部瞬时通量，跨算例对比交换流量时须先统一压力边界与呼吸模式。

早期求解推进 `8,109` 个自适应时间步至 $t = 299.983\text{ s}$，求解器耗时 `1,425.26 s`，全流程耗时 `1,468.87 s`。步长在 `0.0267 s` 至 `0.0891 s` 之间调节，末步 `0.0368 s`。全程最大 Courant 数 `1.350`，末步平均 `0.0177`、最大 `0.9994`。末步各方程初始与终残差如下。

| 物理场方程 | 末步外循环初始残差 | 末步收敛终残差 |
| :--- | :---: | :---: |
| 速度 $U_x$ | `1.24e-03` | `4.25e-08` |
| 速度 $U_y$ | `1.75e-03` | `8.40e-08` |
| 速度 $U_z$ | `1.39e-03` | `5.87e-08` |
| 修正压力 $p _ {\text{rgh}}$ | `4.81e-04` | `9.55e-07` |
| 显焓 $h$ | `4.65e-04` | `4.00e-08` |
| 组分 $\text{CO} _ 2$ | `2.26e-04` | `7.47e-07` |
| 辐射强度 $G$ | `2.35e-02` | `2.33e-03` |
| 湍动能 $k$ | `4.33e-04` | `4.11e-08` |
| 耗散率 $\varepsilon$ | `9.91e-04` | `9.17e-08` |

四个代表时刻的全室均值、窗面进风量、中性面高程与 $X = 2.0\text{ m}$ 切片统计如下。

| 物理时刻 | 全室均温 | 全室平均 $\text{CO} _ 2$ | 窗面进风量 | 中性面 $z_n$ | 切片均温 | 切片均值 $\text{CO} _ 2$ | 切片均值 `SET` | `EN` 一类占比 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00 s` | `26.85 °C` | `1,000.0 ppm` | `0.0 m³/h` | 未建立 | `26.79 °C` | `1,000.0 ppm` | `26.07 °C` | `0.00%` |
| `50.01 s` | `24.19 °C` | `1,008.1 ppm` | `311.5 m³/h` | `1.649 m` | `24.49 °C` | `1,024.1 ppm` | `23.76 °C` | `32.39%` |
| `150.00 s` | `22.19 °C` | `940.4 ppm` | `346.8 m³/h` | `1.612 m` | `22.56 °C` | `959.6 ppm` | `21.83 °C` | `60.74%` |
| `299.98 s` | `21.47 °C` | `807.4 ppm` | `301.7 m³/h` | `1.679 m` | `21.78 °C` | `834.1 ppm` | `21.06 °C` | `91.02%` |

前 `50 s`，室内平均气温由 `26.85 °C` 降至 `24.19 °C`。进风绝对质量流量持续大于出风，净质量差占比 $(\dot{m} _ {\text{in}} - \dot{m} _ {\text{out}})/\dot{m} _ {\text{in}}$ 从 `50.01 s` 的 `4.57%` 降至 `150.00 s` 的 `1.39%`，末帧收敛至 `0.46%`。这一单调衰减由室内空气降温增密驱动，按理想气体状态方程估算冷却期 $d(\bar{\rho} V _ {\text{air}})/dt > 0$，因此在可压缩瞬态质量守恒中必须把室内空气质量蓄积计入收支。

所列时刻中，`150 s` 的窗面进风量最大，为 `346.8 m³/h`，折合 `9.45 ACH`。到末帧，室内外温差缩小至 `9.47 K`，进风量降为 `301.7 m³/h`，折合 `8.22 ACH`。相应中性面高度在 `1.61 m` 至 `1.68 m` 之间。

`50.01 s` 时，切片下部已有 `32.39%` 的有效点进入 `EN 16798-1` 一类，全室均值却仍为 `1,008.1 ppm`。低位空气先被置换，口部附近和上部空间仍可能保留较高浓度。`50.01 s` 与 `150.00 s` 的切片峰值分别为 `28,745.9 ppm` 和 `27,669.7 ppm`。

随后新风持续清扫中下部空间，全室平均 $\text{CO} _ 2$ 在 `150 s` 降至 `940.4 ppm`，`300 s` 降至 `807.4 ppm`，`EN` 一类占比增至 `91.02%`，切片平均 `SET` 由 `26.07 °C` 降至 `21.06 °C`。

### 4.2 窗面中性面与理论公式对照

末帧 $t = 299.98\text{ s}$ 时按 `0.1 m` 高度分带统计 `window` 补丁全部 `360` 个网格面。 $\phi < 0$ 表示室外进流， $\phi > 0$ 表示室内出流。

| 窗高分带中心 $z$ | 净质量通量 $\phi$ | 等效法向流速 $u _ \phi$ | 面积平均温度 $T$ | 面积平均 $\text{CO} _ 2$ |
| :--- | :---: | :---: | :---: | :---: |
| `1.165 m` 窗台底部 | `-0.01795 kg/s` | `+0.0831 m/s` | `12.00 °C` | `400.0 ppm` |
| `1.263 m` | `-0.00156 kg/s` | `+0.0140 m/s` | `12.26 °C` | `413.5 ppm` |
| `1.364 m` | `-0.00227 kg/s` | `+0.0100 m/s` | `12.99 °C` | `452.3 ppm` |
| `1.534 m` | `-0.00115 kg/s` | `+0.0100 m/s` | `13.71 °C` | `490.4 ppm` |
| `1.637 m` 近中性面下 | `-0.00064 kg/s` | `+0.0028 m/s` | `14.96 °C` | `555.1 ppm` |
| `1.740 m` 近中性面上 | `+0.00046 kg/s` | `-0.0040 m/s` | `15.36 °C` | `577.1 ppm` |
| `1.843 m` | `+0.00112 kg/s` | `-0.0048 m/s` | `15.78 °C` | `598.6 ppm` |
| `1.946 m` | `+0.00368 kg/s` | `-0.0321 m/s` | `15.87 °C` | `597.4 ppm` |
| `2.047 m` | `+0.00988 kg/s` | `-0.0439 m/s` | `14.67 °C` | `538.3 ppm` |
| `2.239 m` 窗楣顶部 | `+0.00820 kg/s` | `-0.0405 m/s` | `16.70 °C` | `640.8 ppm` |

`12.00 °C`、`400.0 ppm` 室外冷空气自窗台涌入，底层等效进流速度为 $+0.0831\text{ m/s}$。中性面位于 $z_n = 1.679\text{ m}$，占窗高 `48.3%`，接近纯热压中点 $z _ {\text{mid}} = 1.70\text{ m}$、即 `50.0%`。中性面以上室内空气外排，顶部 $z = 2.05$ 至 $2.24\text{ m}$ 达 $-0.044\text{ m/s}$，窗楣出流气温 `16.70 °C`、 $\text{CO} _ 2$ 为 `640.8 ppm`。

在末帧温差 $\Delta T = 9.47\text{ K}$、 $T _ {\text{avg}} = 289.89\text{ K}$ 条件下，全窗通量与两套理论公式对照如下。

| 核验与理论对照项 | 数值结果 |
| :--- | :---: |
| 窗面进流网格面数与面积 | `186 面` / `0.864 m²` |
| 窗面出流网格面数与面积 | `174 面` / `0.814 m²` |
| 窗面进流质量流量 $\dot{m} _ {\text{in}}$ | `0.10082 kg/s` |
| 窗面出流质量流量 $\dot{m} _ {\text{out}}$ | `0.10036 kg/s` |
| 窗面双向净质量通量偏差 | `0.460%` |
| 窗面进流体积风量 $Q _ {\text{CFD}}$ | `0.0838 m³/s` / `301.7 m³/h` |
| 等效换气次数 ACH | `8.22 h⁻¹` |
| 窗面中性面高程 $z_n$ | `1.679 m` / 窗高 `48.3%` |
| 经典 Warren / Caciolo 理论值 $C_d = 0.61$ | `0.2116 m³/s` / `761.7 m³/h` |
| Maas 1995 无风经验公式 | `0.1950 m³/s` / `702.2 m³/h` |
| 本算例等效流量系数 $C _ {d,\text{eff}}$ | `0.242` |

末帧的窗面绝对进流与绝对出流分别为 $\dot{m} _ {\text{in}} = 0.10082\text{ kg/s}$ 和 $\dot{m} _ {\text{out}} = 0.10036\text{ kg/s}$，代数相减得到的净质量差仅为 `0.00046 kg/s`，而口部该帧瞬时质量流率位于 $10^{-5}\text{ kg/s}$ 量级。只有按进流网格面逐面换算得到的单向体积风量 `301.7 m³/h` 才能与第 1 节的热压理论和经验公式对照。

中性面高程 `1.679 m` 与窗高中点 `1.700 m` 仅差 `0.021 m`，但该早期算例的进风量仅为经典孔口公式 `761.7 m³/h` 的约 `40%`，也低于 Maas 经验值 `702.2 m³/h`。其原因在于早期算例将窗面直接置于外墙平面并对 `p_rgh` 施加零参考 `totalPressure`，虽借助入流面与出流面的局部密度差维持了近中点的流向翻转，但未在整扇窗高上施加连续的室外冷空气柱静压梯度，从而弱化了实际驱动压差。由此反推的等效流量系数 $C _ {d,\text{eff}} = 0.242$ 仅表征该边界设定下的数值工况，复算时可固定网格和呼吸模式，对比 `prghUniformDensityHydrostaticPressure` 静水压开口前后的分带通量差异。

> [!NOTE]
> 早期 300 秒归档算例在南墙窗面采用零参考 `totalPressure`，未显式施加室外冷空气柱的连续静水压分布。当前默认 `transient-v13` 方案已在零风压窗面改用 `prghUniformDensityHydrostaticPressure` 并启用静水压场初始化。若需同时解析室外来流、窗扇绕流与缩脉效应，见[单侧平开窗与室外包围盒](Case-Carbonfly-03c-Nat-Vent-BoundingBox.md)。

## 5. 南窗至人体的纵剖面采样

![YZ 切片时序探针、物理场加载、IAQ 与热舒适评估及视口切换 Grasshopper 局部画布](assets/carbonfly-03a-nat-vent-human-transient/gh_snippet_05_post_iaq_preview.png)

后处理与上游求解解耦。`Slice X (m)` 默认 `2.00 m`、范围 `0.20` 至 `3.30 m`，经 `Construct Point`、`YZ Plane`、`Rectangle` 区间 `0 To 3.5` 乘 `0 To 3.0`、`Boundary Surfaces` 与 `Mesh Surface` 参数 `U = 24`、`V = 24` 构建 `576` 单元规则网格，接入 `BF Post Probe Grid`，命名 `cf_slice`，请求场量 `CO2`、`T` 与 `U`。

`solution` 与 `probe_cloud` 共同接入 `BF Probe Series`，开启 `Run Post` 执行多时刻采样。`List Item` 配合 `Frame Index` 滑块 `0` 至 `60` 回放各时刻帧。落入人体内部的 `8` 个采样点位于 $y = 2.260\text{ m}$、 $z \in [0.312, 1.188]\text{ m}$，原位保留置空，其余 `568` 个流体点返回有效值。

下方两条支路共享 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`，索引 `0` 对应 Ladybug 默认 `Original` 蓝绿黄红渐变色带。`BF Load Probe Result` 通过 `CFD Field` 切换 `CO2 (mass frac)`、`Air Temp (C)` 与 `Velocity (U)`，`color_mode_` 设为 `1`，其中 `0` 为单元常色、`1` 为连续平滑插值、`2` 为格心点保留、`3` 为邻域平滑显示。

`BF Carbonfly IAQ Comfort` 设 `co2_unit_ = mass_fraction`，经 `IAQ Standard` 切换七套国际标准，基于室外 `400 ppm`、相对湿度 `50.0%`、代谢率 `1.2 met`、服装热阻 `0.5 clo` 与 `sitting` 参数计算 Gagge 双节点 `SET`、`PMV`、`T_skin` 与 `T_core`。最右侧 `Stream Filter` 与 `LB Preview VisualizationSet` 切换显示图层。

## 6. 冷空气下沉与室内浓度分层

### 6.1 切片场量、IAQ 分级与舒适统计

以下四张 $t = 299.98\text{ s}$ 时刻的 $X = 2.0\text{ m}$ 垂直切片图按 `LB Color Range` 索引 `0` 与连续着色模式无头导出。横轴 $Y \in [0, 3.5]\text{ m}$，左侧 $Y = 0$ 为南墙，蓝线标出 $z \in [1.1, 2.3]\text{ m}$ 动态窗。纵轴 $Z \in [0, 3.0]\text{ m}$，右侧褐色矩形为人体轮廓，框内白色竖条为置空的 `8` 个固体单元。

![t 等于 300 秒 YZ 切片空气温度场 Ladybug Tools 可视化图](assets/carbonfly-03a-nat-vent-human-transient/field_T.svg)

![t 等于 300 秒 YZ 切片风速幅值场 Ladybug Tools 可视化图](assets/carbonfly-03a-nat-vent-human-transient/field_U.svg)

![t 等于 300 秒 YZ 切片二氧化碳浓度场 Ladybug Tools 可视化图](assets/carbonfly-03a-nat-vent-human-transient/field_CO2.svg)

![t 等于 300 秒 YZ 切片标准有效温度 SET Ladybug Tools 可视化图](assets/carbonfly-03a-nat-vent-human-transient/field_SET.svg)

速度与温度切片中，南窗下部进入的冷空气紧贴南墙下坠，在 $y = 0.073\text{ m}$、 $z = 0.938\text{ m}$ 处达峰值风速 `0.321 m/s`、 $U_z = -0.319\text{ m/s}$，附近 $z = 1.062\text{ m}$ 录得最低气温 `16.44 °C`。冷空气撞地后形成厚约 `0.25 m`、风速 `0.16` 至 `0.26 m/s` 的贴地重力流，沿地板流至人体脚下。房间下部 $z < 1.2\text{ m}$ 温度为 `18.5` 至 `21.2 °C`，上部暖层维持 `21.8` 至 `22.4 °C`。

`34.7 °C` 躯干表面近壁最高气温达 `34.37 °C`，形成速度约 `0.10` 至 `0.16 m/s` 的上升热羽流。 $\text{CO} _ 2$ 切片中，呼气团受热羽流卷吸上升，在头顶 $y = 2.115\text{ m}$、 $z = 1.438\text{ m}$ 形成峰值 `1,669.7 ppm`，随后升入上部暖层 `900` 至 `1,020 ppm` 并漂移至南窗上部排出。活动区 $0.1 \le z \le 1.8\text{ m}$ 内 `304` 个有效测点平均 $\text{CO} _ 2$ 为 `783.7 ppm`，低于全切片均值 `834.1 ppm`，最低浓度为 `627.9 ppm`。

| 评估指标 | 切片最小值 | 切片均值 | 切片最大值 | 切片 P95 | 活动区均值 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 空气温度 $T$ | `16.44 °C` | `21.78 °C` | `34.37 °C` | `22.38 °C` | `21.64 °C` |
| 风速幅值 $\lvert \mathbf{U} \rvert$ | `0.002 m/s` | `0.056 m/s` | `0.321 m/s` | `0.163 m/s` | `0.057 m/s` |
| 二氧化碳 $\text{CO} _ 2$ | `627.9 ppm` | `834.1 ppm` | `1,669.7 ppm` | `981.1 ppm` | `783.7 ppm` |
| 标准有效温度 `SET` | `14.53 °C` | `21.06 °C` | `33.82 °C` | `21.69 °C` | `20.91 °C` |
| 双节点 `PMV` | `-1.12` | `-0.29` | `+2.72` | `-0.27` | `-0.28` |
| 皮肤温度 $T _ {\text{skin}}$ | `29.59 °C` | `32.69 °C` | `35.43 °C` | `33.16 °C` | `32.52 °C` |
| 核心温度 $T _ {\text{core}}$ | `36.82 °C` | `36.86 °C` | `37.01 °C` | `36.86 °C` | `36.85 °C` |

七套国际标准对末帧切片的分级占比如下。全切片中仅头顶呼吸羽流核心 `20` 个测点、即 `3.52%` 超过 `1,000 ppm`。

| IAQ 标准体系 | 最优等级占比 | 次优等级占比 | 超标或警示占比 |
| :--- | :---: | :---: | :---: |
| `EN 16798-1 (EU)` | `Category I 91.02%` | `Category II 8.27%` | `Category III 0.70%` |
| `LEHB (JP)` | `Acceptable 96.48%` | 无分级 | `Unacceptable 3.52%` |
| `SS 554 (SG)` | `Acceptable 98.94%` | 无分级 | `Unacceptable 1.06%` |
| `HK EPD` | `Excellent 42.96%` | `Good 53.52%` | `Unacceptable 3.52%` |
| `UBA (DE)` | `Safe 96.48%` | `Conspicuous 3.52%` | `Unacceptable 0.00%` |
| `DOSH (MY)` | `Acceptable 96.48%` | 无分级 | `Unacceptable 3.52%` |
| `NBR (BR)` | `Acceptable 98.94%` | 无分级 | `Unacceptable 1.06%` |

Gagge 双节点 `SET` 切片中，全切片均值 `21.06 °C`、`PMV = -0.29`，活动区均值 `20.91 °C`、`PMV = -0.28`，位于 $\lvert \text{PMV} \rvert < 0.5$ 的热中性范围。南窗下方 `0.3 m` 宽冷气流带及近地板区最低 `SET` 为 `14.53 °C`、`PMV = -1.12`，皮肤温度 `29.59 °C`。胸前极近壁网格因处于 `34.7 °C` 热边界层内出现 `33.82 °C` 的局部高 `SET`。

同系列双分区窗稳态算例见 [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)，多监测点时序分析见 [多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md)。

### 6.2 计算假设与边界限制

> [!NOTE]
> 本算例基于 `0.28 m` 背景网格与局部加密组成的 `22,883` 单元网格完成五分钟瞬态计算，未开展网格独立性检验，且未生成棱柱边界层，壁面对流换热由标准壁面函数估算。动态窗 `OpeningBC` 直接布置于单室南墙外表面，未附加室外空气缓冲区，窗面施加零风压，因此不计室外主导风速脉动与窗扇三维绕流阻力。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow for Grasshopper and OpenFOAM* (`RWTH-E3D/carbonfly`). [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Warren, P. R. (1977). Ventilation through openings on one wall only. *Proceedings of the ICHMT Seminar on Heat and Mass Transfer in Buildings*, Dubrovnik, 189–206.
- Linden, P. F. (1999). The fluid mechanics of natural ventilation. *Annual Review of Fluid Mechanics*, 31, 201–238.
- Caciolo, M., Stabat, P., & Marchio, D. (2011). Full scale experimental study of single-sided ventilation: Analysis of stack and wind effects. *Energy and Buildings*, 43(7), 1765–1773.
- Maas, A. (1995). *Experimentelle Quantifizierung des Luftwechsels bei Fensterlüftung* (PhD Thesis). Universität Gesamthochschule Kassel.
- Du Bois, D., & Du Bois, E. F. (1916). A formula to estimate the approximate surface area if height and weight be known. *Archives of Internal Medicine*, 17(6), 863–871.
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings addressing indoor air quality, thermal environment, lighting and acoustics*.
- Gagge, A. P., Stolwijk, J. A. J., & Nishi, Y. (1971). An effective temperature scale based on a simple model of human physiological regulatory response. *ASHRAE Transactions*, 77(1), 247–262.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). A standard predictive index of human response to the thermal environment. *ASHRAE Transactions*, 92(2B), 709–731.

## 相关页面

- [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)
- [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)
- [单侧平开窗与室外包围盒](Case-Carbonfly-03c-Nat-Vent-BoundingBox.md)
- [多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md)
- [案例总览](Case-Index.md)

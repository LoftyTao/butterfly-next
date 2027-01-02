# 自然通风双分区简化窗与 LOD0 人体稳态求解

已知开窗进风速度时，可以先估算新风量，再考察低温空气能否到达人员活动区。本例在南窗的下部指定进风速度，把上部设为压力出口。下部流量由画布参数确定，上部各处的流向仍要从计算结果中读取。

这样的划分使房间内的冷空气下沉、人体热羽流和 CO₂ 输运可以放在同一次稳态计算中考察。与[封闭热方腔](Case-Classic-04-Heated-Cavity.md)相比，这里还要处理气流穿越边界时携带的热量和组分。若关心整扇窗的进风量如何随温差变化，可改用[动态开窗](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)。

本文基于 Grasshopper 案例 [`examples/grasshopper/carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh`](../examples/grasshopper/carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh) 展开。该算例对应亚琛工业大学 E3D 研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building 开源项目 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly) 的简化自然通风稳态基准。

沿画布先看窗洞分割线与两个补丁的边界条件。求解后再按流向拆开上窗的通量，就能判断单区模型中只从下窗进风的假设是否成立。

## 1. 给定下窗进风量时的浓度估算

### 计算域与边界条件

房间长宽为 $L_x = L_y = 3.5\text{ m}$，净高为 $H = 3.0\text{ m}$。空间覆盖 $[0, 3.5] \times [0, 3.5] \times [0, 3.0]\text{ m}^3$，总容积为 $36.750\text{ m}^3$。一名面向南窗就坐的 LOD0 简化人体 `occupant_1` 位于基点 $(2.0, 2.2, 0.2)\text{ m}$ 处。其肩宽为 $0.34\text{ m}$，胸厚为 $0.17\text{ m}$，身高为 $1.08\text{ m}$，体积为 $0.0624\text{ m}^3$。扣除固体后有效空气容积为 $V _ {\text{air}} = 36.6876\text{ m}^3$。

南墙 $y = 0$ 处开设宽 $1.40\text{ m}$、高 $1.20\text{ m}$ 的窗洞。窗洞覆盖 $x \in [1.2, 2.6]\text{ m}$ 与 $z \in [1.10, 2.30]\text{ m}$，总面积为 $1.680\text{ m}^2$。该窗洞沿高程 $z = 1.94\text{ m}$，即距窗台 `70%` 窗高处，划分为两块无重叠边界补丁。其余六面围护壁面均设为 $22.0\text{ °C}$ 即 $295.15\text{ K}$ 的恒温无滑移边界。

下窗 `window_bottom` 覆盖 $z=1.10$ 至 `1.94 m`，高 `0.84 m`，面积为 `1.176 m²`。该补丁绑定 `VelocityInletBC`，在 OpenFOAM Foundation v13 中对速度 `U`、温度 `T`、组分 `CO2` 与 `air` 写入 `fixedValue`，对修正压力 `p_rgh` 写入 `fixedFluxPressure`，沿 $+Y$ 方向以 `0.01 m/s` 送入 `12.0 °C`、`400 ppm` 的室外空气。面积乘以法向速度得到名义进风量 `0.01176 m³/s`，约合 `1.15 ACH`。按室内净容积计算，名义换气时间常数约为 `3,120 s`。

上部排风补丁 `window_top` 覆盖 $z \in [1.94, 2.30]\text{ m}$，高度为 `0.36 m`，面积为 $A _ {\text{out}} = 0.504\text{ m}^2$，绑定 `PressureOutletBC`。在默认 `standard` 稳态写出配置下，`window_top` 的 `p_rgh` 设为零表压 `fixedValue`，速度 `U` 设为回流置零的 `inletOutlet`，温度与组分采用 `inletOutlet`。若改用 `steady-staged` 或 `steady-robust` 数值配置，上窗 `U` 自动切换为 `pressureInletOutletVelocity`，`p_rgh` 改用基于出口参考温度与组分的 `prghUniformDensityHydrostaticPressure`，固壁 `epsilon` 改用 `cfSmoothEpsilonWallFunction`。无论何种配置，上窗局部流向均由压力梯度与浮力共同决定，部分网格面可能发生回流。

### 单侧自然通风经验公式与双分区稳态近似机理

工程估算单侧自然通风换气量时，经典理论与欧洲规范给出两类代表性关系式。无风纯热压工况下，Warren (1977) 与 Linden (1999) 的锐缘矩形孔口理论给出单向换气流量 $Q _ {\text{stack}} = \frac{1}{3} C_d A_w \sqrt{g H_w \Delta T / T _ {\text{avg}}}$，典型流量系数取 $C_d \approx 0.61$。综合考虑风压与热压时，de Gids & Phaff (1982) 与 EN 16798-7 采用上下等面积对半划分的双向开口模型，令单向体积流量为 $Q = 0.5 A_w u _ {\text{eff}}$，有效换气风速写为如下合成形式。

$$u_{\text{eff}} = \sqrt{C_1 u^2 + C_2 H_w \Delta T + C_3}$$

式中 $u$ 为未受扰动室外风速，单位 $\text{m/s}$，$H_w$ 为开口高度，单位 $\text{m}$，$\Delta T = T _ {\text{in}} - T _ {\text{out}}$ 为室内外温差，单位 $\text{K}$。de Gids & Phaff (1982) 与 EN 16798-7 取风压系数 $C_1 = 0.001$、热压系数 $C_2 = 0.0035$ 与脉动底噪项 $C_3 = 0.01$。`butterfly_carbonfly.physiology.air_exchange_rate_maas1995` 则直接实现了 Maas (1995) 基于实测回归的系数 $C_1 = 0.0056$、$C_2 = 0.0037$ 与 $C_3 = 0.012$，按 $Q _ {\text{Maas}} = 3600 \times 0.5 A _ {\text{eff}} u _ {\text{eff}}$ 输出小时换气量。上述各式中窗高 $H_w$ 在根号内均为一次幂，即热压驱动风速与 $H_w^{1/2} \Delta T^{1/2}$ 成正比，固定窗宽时单向体积流量与 $H_w^{3/2}$ 成正比。

在稳态 RANS 迭代求解中，若将整扇窗设为单一双向 `OpeningBC`，靠近中性面的网格面通量 $\phi_f$ 容易在连续迭代步间反复变号。一旦面通量变号，`inletOutlet` 边界便在内部零梯度外推与室外定值 $12.0\text{ °C}$、`400 ppm` 之间发生阶跃切换，导致局地密度与浮力体源剧烈跳变，诱发中性面高程漂移与压力残差振荡。将双向开口人为拆分为下部固定速度进风口与上部定压排风口后，入室冷空气质量流率与热通量被单调锚定，从而在稳态 SIMPLE 类压力速度耦合迭代中显著抑制中性面振荡。

这一工程简化同时带来明确的物理近似边界。经验公式预设进排风面积相等即上下各占窗面积一半，中性面固定在窗高中点 `1.70 m` 处，而本例沿用上游 `RWTH-E3D/carbonfly` 示例将分割线设在 `1.94 m`，即距窗台 `70%` 窗高处，形成下部 `70%` 进风、上部 `30%` 排风的不对称划分。无论采用等面积对半划分还是不对称分区，预先固定进排风分界高程与面积比都无法随室内垂直温差、人体热羽流或密度比自动调整真实中性面位置，也削弱了中性面附近反向剪切层的自然卷吸与动量混合。本例分割线高于纯热压中点 `0.24 m` 且下窗给定流速仅 `0.01 m/s`，正是后文上窗下缘仍出现回流的力学根源。若要由双向压力边界自发解析中性面，可对照[动态开窗](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)中的分带统计。

### 人体皮肤与呼气参数

人体外表面由九块无重叠平面围合而成，总几何面积为 $1.2147\text{ m}^2$。按身高 $108\text{ cm}$ 与体重 $60.0\text{ kg}$ 由 Du Bois 公式估算的体表面积为 $1.220\text{ m}^2$，两者基本一致。皮肤表面维持 $34.7\text{ °C}$ 即 $307.85\text{ K}$ 的恒温无滑移边界。

人体朝向角设为 $180^\circ$，胸前面位于 $y = 2.115\text{ m}$，嘴部正对南窗 $-Y$ 方向。嘴部补丁 `occupant_1_mouth` 位于高程 $z = z _ {\text{base}} + H - h _ {\text{stv}} = 1.11\text{ m}$。重度活动水平 `heavy` 的原始嘴部面积为 $2.5 \times 10^{-4}\text{ m}^2$，取自 Gupta et al. (2010)。

模型将嘴部面积放大 `10.0` 倍至 $A _ {\text{mouth}} = 2.50 \times 10^{-3}\text{ m}^2$，使贴体网格能够稳定分辨开口与呼气射流。此处选用 `heavy` 等级是为了取得较大的未缩放基准口面积 $2.5 \times 10^{-4}\text{ m}^2$，高于 `light` 的 $1.2 \times 10^{-4}\text{ m}^2$ 与 `medium` 的 $1.8 \times 10^{-4}\text{ m}^2$，而通气量显式覆写为静息值 $\dot{V} _ {\text{breath}} = 7.2\text{ L/min} = 1.20 \times 10^{-4}\text{ m}^3/\text{s}$。按体积流量守恒原则，据此折算的稳态呼气速度为 $u _ {\text{mouth}} = 0.048\text{ m/s}$，下游热舒适评估则另按办公静坐代谢率 `met = 1.2` 独立设定。呼气温度为 $36.0\text{ °C}$ 即 $309.15\text{ K}$，呼出浓度为 $C _ {\text{exh}} = 46,000\text{ ppm}$，质量分数为 $Y _ {\text{CO} _ 2,\text{exh}} = 6.8263 \times 10^{-2}$。

### 稳态多组分控制方程

OpenFOAM Foundation v13 的 `multicomponentFluid` 求解器在稳态 RANS 框架下运行。求解器联立处理干空气 `air` 与二氧化碳 `CO2` 组成的二元理想气体混合物，热物性参考绝对压力采用 Carbonfly 默认工程基准 $p _ {\text{ref}} = 100,000\text{ Pa}$，区别于海平面标准大气压 $101,325\text{ Pa}$。摩尔质量分别为 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与 $M _ {\text{CO} _ 2} = 44.01\text{ g/mol}$。方程组涵盖质量、动量、显焓、组分输运与 P1 热辐射，其中 P1 辐射表面发射率与介质吸收系数 $\kappa$ 均取 Carbonfly 默认简化数值 $0.98$，用于灰体表面热辐射耦合近似，并不代表干燥洁净空气的真实红外吸收系数。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u} \mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x}) \nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot \left[\left(\alpha + \frac{\mu_t}{Pr_t}\right)\nabla h\right] + \kappa (G - 4\sigma T^4)$$

$$\nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{Sc_t}\right)\nabla Y_{\text{CO}_2}\right]$$

$$-\nabla \cdot \left(\frac{1}{3\kappa}\nabla G\right) = \kappa \left(4\sigma T^4 - G\right)$$

连续性与组分方程各项单位为 $\text{kg/(m}^3\cdot\text{s)}$，动量方程各项单位为 $\text{N/m}^3$，显焓与 P1 辐射方程各项单位为 $\text{W/m}^3$。显焓扩散项中层流动力热扩散系数 $\alpha = \lambda / c_p$ 与 $\mu_t / Pr_t$ 同为 $\text{kg/(m}\cdot\text{s)}$，组分扩散项中 $\rho D _ {\text{CO} _ 2}$ 与 $\mu_t / Sc_t$ 亦同为 $\text{kg/(m}\cdot\text{s)}$，Stefan-Boltzmann 常数 $\sigma = 5.670374419 \times 10^{-8}\text{ W/(m}^2\cdot\text{K}^4)$。湍流封闭选用适用于弱强迫与强浮力混合对流的 RNG $k\text{-}\varepsilon$ 模型，湍流 Prandtl 数取 $Pr_t = 0.85$，湍流 Schmidt 数取 $Sc_t = 0.7$。

### 箱式平衡浓度基准

连续呼气排放与低进风量并存时，全室充分混合的理论稳态浓度可由质量守恒解析求得。按简化体积流量近似，纯 $\text{CO} _ 2$ 释放率为 $\dot{V} _ {\text{CO} _ 2} = \dot{V} _ {\text{breath}} \cdot C _ {\text{exh}} = 5.52 \times 10^{-6}\text{ m}^3/\text{s}$。对应的理论箱式平衡浓度如下。

$$C_{\infty}^{\text{vol}} = C_{\text{sup}} + \frac{\dot{V}_{\text{CO}_2}}{Q_{\text{in}}} = 400 + \frac{5.52 \times 10^{-6}}{0.01176} \times 10^6 \approx 869.4\text{ ppm}$$

计入呼气总体积流量对总排风量的贡献后，充分混合时的体积平衡值为 $C _ {\infty}^{\text{mix}} = (Q _ {\text{in}} C _ {\text{sup}} + \dot{V} _ {\text{breath}} C _ {\text{exh}}) / (Q _ {\text{in}} + \dot{V} _ {\text{breath}}) = 860.6\text{ ppm}$。进一步考虑低温进风与高温呼气的密度差，其中 $12.0\text{ °C}$ 进风密度为 $\rho = 1.2217\text{ kg/m}^3$， $36.0\text{ °C}$ 呼气密度为 $\rho = 1.1536\text{ kg/m}^3$。假定上窗只排风，用实际网格面积和各入口的质量流率可估算出口组分质量分数。

$$Y_{\text{CO}_2,\infty} = \frac{\dot{m}_{\text{win,in}} Y_{\text{CO}_2,\text{sup}} + \dot{m}_{\text{mouth}} Y_{\text{CO}_2,\text{exh}}}{\dot{m}_{\text{win,in}} + \dot{m}_{\text{mouth}}} = 1.2761 \times 10^{-3} \iff C_{\infty}^{\text{mass}} = 840.2\text{ ppm}$$

`869.4 ppm`、`860.6 ppm` 和 `840.2 ppm` 分别来自忽略呼气体积、计入该体积和按质量流量加权的计算。三者都假定上窗只排风。若上窗有回流，需将这部分空气的质量流率和浓度也放入混合平衡式。

## 2. 窗面分割与上下窗边界

打开米制单位 Rhino 8 文档并载入 [`03b_simple_nat_vent_human_lod0_steadystate.gh`](../examples/grasshopper/carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh)。所有写出、求解与后处理开关默认保持关闭，仅上游 `BF Validate Model` 处于开启状态。

### 房间包络与南墙双分区窗

![房间包络、南墙开洞与上下双分区窗口 Grasshopper 局部画布](assets/carbonfly-03b-nat-vent-human-steady/gh_snippet_01_room_and_split_window.png)

画布第一段使用原生平面挖洞法，避免围护墙体与窗口补丁共面重叠。顶部泳道中，命名为 `Room Envelope` 的 `Domain Box` 接收两个 `0 To 3.5` 与一个 `0 To 3.0` 面板。其 `B` 端口接入名为 `Mesh Envelope` 的 `BF Room` 的 `_geo` 端口，面板 `room_env` 接入 `_name_` 端口。该包络体专供下游生成背景网格域。

中部泳道建立带洞南墙。原点面板 `0,0,0` 接入 `XZ Plane` 的 `O` 端口建立 $y = 0$ 南墙平面，并驱动两个 `Rectangle` 组件。`Outer Rect` 使用 `0 To 3.5` 与 `0 To 3.0` 绘制外框，`Window Hole` 使用 `1.2 To 2.6` 与 `1.1 To 2.3` 绘制窗洞。

两条矩形经 `Merge` 汇总为 `Outer+Hole` 后送入 `Boundary Surfaces`，扣除窗洞并输出带洞南墙。带洞南墙与地板、西墙、东墙、北墙及天花板合并为六面 `Room Walls`。

下方泳道在同一 `South XZ` 平面上构造两块子窗面。`Win Bottom Rect` 接收 `1.2 To 2.6` 与 `1.1 To 1.94`，经 `Boundary Surfaces` 输出下部进风面 `Window Bottom`。`Win Top Rect` 接收 `1.2 To 2.6` 与 `1.94 To 2.3`，输出上部排风面 `Window Top`。两块曲面在 $z = 1.94\text{ m}$ 处无缝拼接，共同填满南墙窗洞。

### 边界绑定与 LOD0 人体

![围护墙体、双分区窗边界与 LOD0 人体 Grasshopper 局部画布](assets/carbonfly-03b-nat-vent-human-steady/gh_snippet_02_window_bcs_and_manikin.png)

四条平行泳道负责为曲面绑定边界条件，并汇总至右侧名为 `All Faces` 的 `Merge` 组件。第一条泳道将六面 `Room Walls (6)` 接入 `BF Face` 的 `_geo` 端口，面板 `wall` 接入 `_name_` 端口并自动展开为 `wall_0` 至 `wall_5`。面板 `22.0` 经 `BF Wall` 连入 `_bc_`，表面加密范围 `_refine_min_` 与 `_refine_max_` 分别为 `1` 与 `2`。

第二条泳道配置下部进风窗 `window_bottom`。滑块 `U_win (m/s)` 取值 `0.01`，范围 `0.005` 至 `0.500`，接入 `Unit Y` 的 `F` 端口生成矢量 `(0, 0.01, 0)`。矢量由 `V` 端口连入名为 `Win Bottom BC` 的 `BF HVAC Inlet` 的 `_velocity_` 端口。

`_role_` 设为 `supply`，滑块 `Outdoor T (C)` 取值 `12.0` 接入 `_supply_temp_c_`，面板 `400` 接入 `co2_ppm_`。入口湍流强度 $I$ 保持默认 `0.08`，室内送风口特征混合长度 $l$ 保持 `0.05 m`，底层通过 `turbulentIntensityKineticEnergyInlet` 与 `turbulentMixingLengthDissipationRateInlet` 按 $k = 1.5(UI)^2$ 与 $\varepsilon = C _ \mu^{3/4} k^{3/2} / l$ 换算入口湍流边界，式中模型常数 $C _ \mu = 0.09$。输出的 `VelocityInletBC` 接入 `BF Face`，`_type_` 设为 `Inlet`，加密等级设为 `2` 至 `3`。

第三条泳道配置上部排风窗 `window_top`。`Window Top` 接入第三个 `BF Face` 的 `_geo` 端口。名为 `Win Top BC` 的 `BF Outlet` 连入 `_bc_`，保持默认零表压 `0.0 Pa` 与回流参考温 `20.0 °C`。`_type_` 设为 `Outlet`，加密等级设为 `2` 至 `3`。上窗未单独指定回流浓度时沿用室内初始值 1,000 ppm。若上下窗都接通同一室外环境，需核对上窗回流与下窗进风的温度和浓度是否符合建模假设。

第四条泳道通过 `BF Carbonfly Manikin` 生成九面闭合躯干与嘴部呼吸补丁。上游 `Construct Point` 接收 `2.0`、`2.2`、`0.2` 并接入 `_base_pt_`。其余十三项参数自上而下依次接入，包含名称 `occupant_1`、肩宽 `0.34`、身高 `1.08`、嘴部距头顶垂距 `0.17` 与活动等级 `heavy`。

呼吸通气量设为 `7.2`，嘴部放大倍数为 `10.0`，绕 $Z$ 轴旋转角为 `180.0`，体表温度为 `34.7`。呼气温度为 `36.0`，呼气浓度为 `46000`，体重为 `60.0`，开关 `Sinusoidal Breath` 设为 `False` 以启用稳态呼气。

> [!NOTE]
> `BF Carbonfly Manikin` 内部自动为九块身躯面设置 `2` 至 `3` 级表面加密，为小尺寸嘴部补丁 `occupant_1_mouth` 设置 `4` 至 `5` 级局部加密，以免贴体网格生成时丢失嘴部开口。

### 边界拓扑与剖面视图

下游 `BF Visualize by BC` 按边界类型对全部面片着色。下方两张 Ladybug Tools 无头导出图分别展示东南轴测视角与 $X = 2.0\text{ m}$ 处的 `YZ` 垂直中剖面。轴测图中东墙与天花板仅显示线框以便透视室内。中剖面标注了南墙双分区窗高程分界、朝向 $-Y$ 的 LOD0 人体与嘴部方向，以及后续 `24` 乘 `24` 探针网格的相对位置。

![自然通风双分区简化窗与 LOD0 人体边界条件三维轴测图](assets/carbonfly-03b-nat-vent-human-steady/geom_bc_iso.svg)

![X 等于 2.0 米处 YZ 垂直中剖面几何尺寸与边界条件示意图](assets/carbonfly-03b-nat-vent-human-steady/geom_section_yz.svg)

## 3. 计算网格与稳态多组分配置

![自动背景网格、贴体设置与稳态 Carbonfly 属性 Grasshopper 局部画布](assets/carbonfly-03b-nat-vent-human-steady/gh_snippet_03_mesh_model_steady_cf.png)

### 背景网格与求解属性

`BF Auto Mesh` 接收上游 `Mesh Envelope` 连入 `_domain` 端口，面板 `0.28` 连入 `cell_size_` 端口。组件在房间六个方向各向外扩展两层单元，生成 `17` 乘 `17` 乘 `15` 的六面体背景域。下方 `Construct Point` 以 `0.6`、`2.1`、`1.5` 构造位于西侧开阔自由流体域内部且远离人体与壁面的空气域种子点，接入 `loc_in_mesh_` 端口以指示 `snappyHexMesh` 保留室内空气域。

`block_mesh` 与 `loc_in_mesh` 随后接入 `BF SnappyHexMesh Settings`。面板 `4` 接入 `_n_procs_` 启用四核并行建网，阶梯切割与贴体吸附保持开启，棱柱边界层保持关闭。`BF Model` 汇合展平后的十八块 `All Faces` 与 `mesh_settings`，并由面板分别将 `_study_type_` 设为 `indoor`、`_name_` 设为 `03b_simple_nat_vent_human_lod0_steadystate`。

右侧 `BF Carbonfly Properties` 挂载稳态多组分求解配方。`_sim_mode_` 设为 `steady` 以求取定常解，初始环境 `_amb_co2_ppm_` 与 `_amb_temp_c_` 分别设为 `1000.0` 与 `26.85`。`P1 Radiation` 设为 `True` 开启热辐射交换，`_turbulence_` 设为 `RNGkEpsilon`。

将 `End Time` 设为 `5000`，`_delta_t_` 设为 `1.0`，`_write_int_` 设为 `100`。画布每 `100` 次迭代保存一次结果，方便追踪上窗回流和出口浓度的变化。与[稳态机械通风](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)一样，迭代编号不能换算为实际换气时间。下方将 `BF Model` 连入 `BF Visualize by BC`，检查两块窗面的边界归属。

### 网格剖面与质量检查

ParaView 无头管线沿 $X = 2.0\text{ m}$ 的 `YZ` 中面执行平行投影剖切渲染。下图展示了全室剖面及双分区窗与人体的局部放大区。室内主体为规整笛卡尔六面体单元，左侧南墙窗洞 $z \in [1.10, 2.30]\text{ m}$ 与右侧人体四周过渡至 `2` 至 `3` 级细化单元。人体前胸嘴部 $y = 2.115\text{ m}$、 $z = 1.11\text{ m}$ 处形成 `4` 至 `5` 级八叉树加密区，完整分辨出约 $6\text{ cm} \times 4\text{ cm}$ 的嘴部开口。

![X 等于 2.0 米 YZ 剖面全室计算网格 ParaView 无头渲染图](assets/carbonfly-03b-nat-vent-human-steady/mesh_full.png)

![南墙双分区窗与 LOD0 人体及嘴部局部加密区 ParaView 无头渲染图](assets/carbonfly-03b-nat-vent-human-steady/mesh_zoom.png)

`checkMesh` 检验结果零失败，总流体体积为 `36.6876 m³`，与理论值误差不足万分之一。下两表汇总了网格质量指标与全部十八个补丁的统计数据。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `22,750` |
| 六面体单元数 | `20,035` |
| 过渡多面体单元数 | `2,715` |
| 总面数 | `75,375` |
| 总顶点数 | `30,272` |
| 最大非正交角 | `39.581°` |
| 平均非正交角 | `9.248°` |
| 最大扭曲度 | `2.2032` |
| 最大长宽比 | `4.1128` |
| 最小单元体积 | `1.8273e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称或分组 | 对应位置 | 补丁类型 | 面数 | 面积 |
| :--- | :---: | :---: | :---: | :---: |
| `wall_0` | 房间地板 | `wall` | `1,063` | `12.250 m²` |
| `wall_1` | 西侧墙面 | `wall` | `848` | `10.500 m²` |
| `wall_2` | 东侧墙面 | `wall` | `848` | `10.500 m²` |
| `wall_3` | 北侧墙面 | `wall` | `848` | `10.500 m²` |
| `wall_4` | 房间天花板 | `wall` | `976` | `12.250 m²` |
| `wall_5` | 带窗洞南墙 | `wall` | `884` | `8.824 m²` |
| `window_bottom` | 南窗下部进风 | `patch` | `240` | `1.172 m²` |
| `window_top` | 南窗上部排风 | `patch` | `120` | `0.503 m²` |
| `occupant_1_body_*` | 人体身躯九面合计 | `wall` | `1,148` | `1.214 m²` |
| `occupant_1_mouth` | 人体嘴部呼气口 | `patch` | `8` | `0.00258 m²` |

十八个物理补丁全部保留。`occupant_1_mouth` 包含 `8` 个贴体网格面，面积 `0.00258 m²` 与目标放大面积 `0.00250 m²` 接近。

## 4. 上窗回流与组分收支

![模型校验、Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-03b-nat-vent-human-steady/gh_snippet_04_validate_and_run_cf.png)

### 分阶段求解与停机条件

第三阶段包含 `BF Validate Model`、`BF Run Carbonfly`、`BF Check Mesh` 与 `BF Load Mesh`。上游 `CF Model` 同时连入 `BF Validate Model` 与 `BF Run Carbonfly`。

保持 `Run Mesh` 与 `Stage ext4` 开启。将 `Write Case` 设为 `True`，先核对写出目录与求解设置，再开启 `Run Solver`。若采用静默求解，保留 `Write Case`，向 `run_` 输入 `2`。

核对严格稳态收敛时，可按[建模与核验方法](Guide-Methodology.md)选用 `steady-staged` 配置并保留 `5,000` 步上限。该两阶段方案先以一阶迎风预热至 `1e-4` 残差，再切换有限制线性迎风推进至全部九个方程初始残差低于 `1e-5`，同时在上窗采用 `prghUniformDensityHydrostaticPressure` 与 `pressureInletOutletVelocity` 静水压边界。先在 `report` 中确认最终停机步，再分别检查上窗的流入和流出，以免仅看净通量而低估室外空气进入房间的流量。

下表及后续场量分析对应早期的 `standard` 配置 5,000 步归档计算，边界条件沿用原画布即上窗 `fixedValue` 零表压与 `inletOutlet` 速度边界。该次计算到达迭代上限时，多项初始残差仍高于 `1e-5`，跨算例比较时须明确区分该归档配置与 `steady-staged` 方案。

| 物理场方程 | 初始步残差 | 第 5,000 步残差 |
| :--- | :---: | :---: |
| 速度 $U_x$ | `1.00e+00` | `1.09e-03` |
| 速度 $U_y$ | `1.00e+00` | `7.80e-04` |
| 速度 $U_z$ | `1.00e+00` | `8.78e-04` |
| 修正压力 $p _ {\text{rgh}}$ | `8.53e-01` | `5.54e-03` |
| 显焓 $h$ | `1.00e+00` | `1.26e-03` |
| 组分 $\text{CO} _ 2$ | `1.00e+00` | `6.23e-04` |
| 辐射强度 $G$ | `1.00e+00` | `1.79e-03` |
| 湍动能 $k$ | `1.00e+00` | `9.37e-04` |
| 耗散率 $\varepsilon$ | `9.95e-01` | `1.50e-03` |

### 边界通量与箱式平衡对照

对第 `5,000` 步的三个开放边界积分。下表按进入房间为正、离开房间为负列出净流率。由求解器的外法向通量复算时需要反转符号。

| 守恒核验项 | 下窗 `window_bottom` | 嘴部 `occupant_1_mouth` | 上窗 `window_top` |
| :--- | :---: | :---: | :---: |
| 净质量流量 $\dot{m}$ | `+1.4320e-02 kg/s` | `+1.4289e-04 kg/s` | `-1.4464e-02 kg/s` |
| 质量加权平均温度 | `12.00 °C` | `36.00 °C` | `20.67 °C` |
| 面积加权平均温度 | `12.00 °C` | `36.00 °C` | `21.26 °C` |
| 面积平均密度 $\rho$ | `1.2217 kg/m³` | `1.1536 kg/m³` | `1.1835 kg/m³` |
| 质量加权平均 $\text{CO} _ 2$ | `400.00 ppm` | `46,000.00 ppm` | `976.23 ppm` |
| 面积加权平均 $\text{CO} _ 2$ | `400.00 ppm` | `46,000.00 ppm` | `959.64 ppm` |
| 净 $\text{CO} _ 2$ 质量流率 | `+8.7018e-06 kg/s` | `+9.7542e-06 kg/s` | `-2.1444e-05 kg/s` |

下窗的 `240` 个面与口部的 `8` 个面均为单向进流，合计约 `0.014463 kg/s`，其中口部占 `0.99%`。上窗净排出约 `0.014464 kg/s`，按未舍入的数据计算，相对差值为 `0.0037%`。本步室内体积平均气温为 `21.86 °C`，排风质量加权温度为 `20.67 °C`，按进风温度 `12.00 °C` 估算净显热负荷约 `122.6 W`。

将上窗的 `120` 个面按方向拆开，`91` 个面排出 `0.016207 kg/s`，靠近下缘的 `29` 个面流入 `0.0017436 kg/s`。回流量约为单向排出量的 `10.8%`。两者相减才得到表中的净排出量。由此可见，`1.94 m` 标记的是画布上的分割线，实际流向翻转还出现在上窗内部。

上窗发生回流时，`BF Outlet` 按本例设置引入 `20 °C`、`1,000 ppm` 的空气，与下窗的 `12 °C`、`400 ppm` 不同。全室体积平均浓度 `889.7 ppm` 比第 1 节的简化估算高 `20.3 ppm`，比单向进排风的质量平衡参考值高 `49.5 ppm`。这些差值同时受边界假设和迭代状态影响。

上部排风口 `window_top` 的质量加权浓度达到 `976.2 ppm`，净排出 $\text{CO} _ 2$ 质量流率较进口总和偏高 `16.2%`。解尚未达到稳态停机条件。核算口部总排放时，固定呼气浓度边界上的扩散通量也应计入。

若希望比较不同的窗洞分割高度，可先固定下窗的总进风量。每次改变分割线后，用原流量除以新的下窗面积，更新法向速度，再对照上窗回流比例。若保留 `0.01 m/s` 不变，分割线移动也会改变输入的新风量。显式建立室外风场与窗扇的方法见[单侧平开窗与室外包围盒](Case-Carbonfly-03c-Nat-Vent-BoundingBox.md)。

## 5. 纵剖面采样与空气品质分级

![稳态解耦后处理、7 国 IAQ、Gagge 热舒适与视口切换 Grasshopper 局部画布](assets/carbonfly-03b-nat-vent-human-steady/gh_snippet_05_steady_post_iaq_preview.png)

后处理流程与上游求解相互独立。上方泳道由滑块 `Slice X (m)` 控制纵剖面坐标。该滑块默认 `2.00 m`，范围 `0.20` 至 `3.30 m`，经 `Construct Point` 与 `YZ Plane` 穿过南窗开口与人体中轴。随后经 `Rectangle` 的 `0 To 3.5` 与 `0 To 3.0` 尺寸、`Boundary Surfaces` 及 `Mesh Surface` 生成 `576` 单元采样网格，细分参数为 `U = 24` 与 `V = 24`。

采样网格接入 `BF Post Probe Grid` 的 `_geo` 端口。`_name_` 设为 `cf_slice`，`_fields_` 设为多行面板 `CO2`、`T` 与 `U`。`BF Run Carbonfly` 的 `solution` 端口接入 `BF Run PostProcess` 的 `_case_dir` 端口，与 `probe_cloud` 和 `Run Post` 开关共同触发终态采样。落入人体内部的 `8` 个格点位于 $Y = 2.260\text{ m}$、 $Z \in [0.313, 1.188]\text{ m}$。采样器保留其索引并置空，对其余 `568` 个流体格点返回完整数值。

下方两条并行支路共享左下角的 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`，索引 `0` 对应 Ladybug 默认 `Original` 蓝绿黄红渐变色带。上方支路通过 `BF Load Probe Result` 切换 `CO2`、`T_C` 与 `U`，`color_mode_` 设为 `1` 连续平滑插值，该端口枚举值 `0` 至 `3` 分别对应单元常色、连续平滑插值、格心点保留与邻域平滑显示。

下方支路通过 `BF Carbonfly IAQ Comfort` 将质量分数换算为体积浓度 $\text{ppmv}$，`co2_unit_` 设为 `mass_fraction`。组件依据 `EN 16798-1`、`LEHB`、`SS 554`、`HK EPD`、`UBA`、`DOSH` 与 `NBR` 七套标准逐点分级，室外基准 `_outdoor_co2_` 取 `400`。

热舒适同时按相对湿度 `50.0%`、代谢率 `1.2 met`、服装热阻 `0.5 clo` 与坐姿 `sitting` 调用 Gagge 双节点模型，见 Gagge et al. (1971, 1986)。输出包含 `SET`、`PMV`、`T_skin` 与 `T_core`。最右侧的 `Stream Filter` 与 `LB Preview VisualizationSet` 负责切换可视化图层。

## 6. 第 5,000 步的分层与空气品质

### 垂直切片物理场与环流结构

下方四张 $X = 2.0\text{ m}$ 垂直切片沿用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1` 连续着色导出。横轴为 $Y \in [0, 3.5]\text{ m}$，左侧为南墙，右侧为北墙。纵轴为高度 $Z \in [0, 3.0]\text{ m}$。左边界蓝段为下部进风窗 $Z \in [1.10, 1.94]\text{ m}$，红段为上部排风窗 $Z \in [1.94, 2.30]\text{ m}$。黑框与紫点标记人体轮廓与嘴部位置，框内白条对应置空的 `8` 个固体单元。温度、二氧化碳与 `SET` 的色标上限分别截断在 `24.5 °C`、`1,300 ppm` 与 `24.0 °C`，以免嘴前极值 `19,819 ppm` 与 `34.47 °C` 压缩全室色阶。

![X 等于 2.0 米 YZ 切片稳态温度场 Ladybug Tools 可视化图](assets/carbonfly-03b-nat-vent-human-steady/field_T.svg)

![X 等于 2.0 米 YZ 切片稳态速度场与矢量箭头 Ladybug Tools 可视化图](assets/carbonfly-03b-nat-vent-human-steady/field_U.svg)

![X 等于 2.0 米 YZ 切片稳态二氧化碳浓度场 Ladybug Tools 可视化图](assets/carbonfly-03b-nat-vent-human-steady/field_CO2.svg)

![X 等于 2.0 米 YZ 切片稳态标准有效温度 SET Ladybug Tools 可视化图](assets/carbonfly-03b-nat-vent-human-steady/field_SET.svg)

速度与温度切片呈现出冷流下沉、贴地射流、人体热羽流上升与贴顶回流上排的闭环结构。`window_bottom` 的法向初速为 `0.01 m/s`。受 `12.0 °C` 进风与 `22.0 °C` 室内空气密度差驱动，冷空气入窗后紧贴南墙垂直下落。在窗台下方 $Y = 0.073\text{ m}$、 $Z = 0.938\text{ m}$ 处出现切片最大风速 $\lvert \mathbf{U} \rvert _ {\max} = 0.257\text{ m/s}$，垂向分量 $U_z = -0.256\text{ m/s}$，同时出现最低气温 `19.68 °C`。气流撞击地板后向北铺展，在人体下方 `0.20 m` 缝隙处形成峰值 $U_y = +0.246\text{ m/s}$ 的贴地射流。地板西南角 $Y = 0.073\text{ m}$、 $Z = 0.063\text{ m}$ 处出现切片最低浓度 `788.5 ppm`。

房间中北侧的 `34.7 °C` 人体产生上升热羽流。头顶上方 $Y \in [1.8, 2.6]\text{ m}$、 $Z > 1.28\text{ m}$ 处最大上升分速为 $U_z = +0.198\text{ m/s}$，轴心温度达 `25.35 °C`。嘴前紧邻单元 $Y = 2.115\text{ m}$、 $Z = 1.188\text{ m}$ 处出现浓度峰值 `19,819.1 ppm` 与温度峰值 `34.47 °C`。呼气初速仅 `0.048 m/s` 且温度为 `36.0 °C`，高浓度气团随即被胸前热羽流卷吸抬升。头顶上方羽流峰值浓度仍达 `5,865.5 ppm`。气流抵顶后向南北扩散，南向分支沿顶棚回流至南墙并经 `window_top` 排出。

### 分层统计与七套 IAQ 标准分级

按高度分带统计切片的 `568` 个有效流体点，定量结果体现垂直分层特征。窗台以下 $Z < 1.10\text{ m}$ 区域含 `209` 点，平均 $\text{CO} _ 2$ 为 `863.4 ppm`。中层呼吸带 $1.10 \le Z \le 1.94\text{ m}$ 含 `167` 点，平均为 `1,052.6 ppm`。上部排风层 $Z > 1.94\text{ m}$ 含 `192` 点，平均为 `924.3 ppm`，较下层高 `+60.9 ppm`。切片全部 `568` 点与人员活动区 $0.1 \le Z \le 1.8\text{ m}$ 内 `304` 点的统计指标汇总如下。

| 评估指标 | 切片最小值 | 切片均值 | 切片 P95 | 切片最大值 | 活动区均值 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 空气温度 $T$ | `19.68 °C` | `22.11 °C` | `22.50 °C` | `34.47 °C` | `22.17 °C` |
| 二氧化碳 $\text{CO} _ 2$ | `788.5 ppm` | `939.6 ppm` | `995.0 ppm` | `19,819.1 ppm` | `961.6 ppm` |
| 风速幅值 $\lvert \mathbf{U} \rvert$ | `0.002 m/s` | `0.068 m/s` | `0.165 m/s` | `0.257 m/s` | `0.068 m/s` |
| 标准有效温度 `SET` | `18.45 °C` | `21.41 °C` | `21.81 °C` | `33.92 °C` | `21.46 °C` |
| 双节点 `PMV` | `-0.59` | `-0.26` | `-0.26` | `+2.75` | `-0.22` |
| 皮肤温度 $T _ {\text{skin}}$ | `31.29 °C` | `32.88 °C` | `33.24 °C` | `35.44 °C` | `32.84 °C` |
| 核心温度 $T _ {\text{core}}$ | `36.84 °C` | `36.86 °C` | `36.86 °C` | `37.01 °C` | `36.86 °C` |

全室本底 $\text{CO} _ 2$ 位于 `850` 至 `995 ppm` 区间，不同标准的阈值差异产生了不同的分级占比。`HK EPD` 以 `800 ppm` 作为优良上限，全切片仅窗下冷流区的 `0.70%` 格点达到 `Excellent Class`，`94.54%` 属于 `Good Class`，羽流内 `4.75%` 超出 `1,000 ppm`。

`EN 16798-1` 在 `400 ppm` 室外基准上允许增量 `550 ppm` 即 `950 ppm` 为一类上限，`92.08%` 达到 `Category I`，`6.69%` 为 `Category II`，`1.23%` 落入三、四类。限值 `1,000 ppm` 的 `LEHB`、`DOSH` 与 `UBA` 达标率均为 `95.25%`。限值 `1,100 ppm` 且增量不超过 `700 ppm` 的 `SS 554` 与 `NBR` 达标率均为 `98.42%`。

| IAQ 标准体系 | 最优或达标等级 | 切片占比 | 次级或超标分布 |
| :--- | :---: | :---: | :---: |
| `EN 16798-1 (EU)` | `Category I` | `92.08%` | `Cat II 6.69%, Cat III 0.70%, Cat IV 0.53%` |
| `LEHB (JP)` | `Acceptable` | `95.25%` | `Unacceptable 4.75%` |
| `SS 554 (SG)` | `Acceptable` | `98.42%` | `Unacceptable 1.58%` |
| `HK EPD` | `Excellent Class` | `0.70%` | `Good 94.54%, Unacceptable 4.75%` |
| `UBA (DE)` | `Hygienically safe` | `95.25%` | `Conspicuous 4.23%, Unacceptable 0.53%` |
| `DOSH (MY)` | `Acceptable` | `95.25%` | `Unacceptable 4.75%` |
| `NBR (BR)` | `Acceptable` | `98.42%` | `Unacceptable 1.58%` |

Gagge 双节点结果在 `1.2 met`、`0.5 clo` 与 `50%` 相对湿度下呈热中性分布。全切片平均 `SET` 为 `21.41 °C`，`PMV` 为 `-0.26`。活动区平均 `SET` 为 `21.46 °C`，`PMV` 为 `-0.22`。

平均皮肤温度为 `32.88 °C`，核心温度为 `36.86 °C`。南窗台下方冷流核心因低温与 `0.25 m/s` 下冲气流叠加，局部 `SET` 降至 `18.45 °C`，`PMV` 降至 `-0.59`。人体紧邻边界及上升羽流内的空气局部 `SET` 升至 `23` 至 `33.92 °C`。

> [!NOTE]
> 本算例的计算假设如下。单侧自然通风以双分区简化开口近似，给定进风法向速度 `0.01 m/s` 与窗面分割高程 `1.94 m`，未显式求解室外风压与窗扇阻力，上部出口存在约 `10.8%` 的弱热压回流。计算采用 `0.28 m` 背景网格与局部加密共 `22,750` 单元，未开展网格独立性检验及棱柱边界层加密。热舒适模型默认以局部空气温度近似平均辐射温度。瞬态累积演化见[自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)，含室外包围盒的双向交换见[单侧平开窗与室外包围盒](Case-Carbonfly-03c-Nat-Vent-BoundingBox.md)。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow for Grasshopper and OpenFOAM* (`RWTH-E3D/carbonfly`). [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Warren, P. R. (1977). Ventilation through openings on one wall only. *Proceedings of the ICHMT Seminar on Heat and Mass Transfer in Buildings*, Dubrovnik, 189–206.
- de Gids, W., & Phaff, H. (1982). Ventilation rates and energy consumption due to open windows: A brief overview of research in the Netherlands. *Air Infiltration Review*, 4(1), 4–5.
- Maas, A. (1995). *Experimentelle Quantifizierung des Luftwechsels bei Fensterlüftung* (PhD Thesis). Universität Gesamthochschule Kassel.
- Linden, P. F. (1999). The fluid mechanics of natural ventilation. *Annual Review of Fluid Mechanics*, 31, 201–238.
- CEN (2017). *EN 16798-7:2017 Energy performance of buildings — Ventilation for buildings — Part 7: Calculation methods for the determination of air flow rates in buildings including infiltration*.
- Du Bois, D., & Du Bois, E. F. (1916). A formula to estimate the approximate surface area if height and weight be known. *Archives of Internal Medicine*, 17(6), 863–871.
- Gupta, J. K., Lin, C.-H., & Chen, Q. (2010). Characterizing exhaled airflow from breathing and talking. *Indoor Air*, 20(1), 31–39.
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings addressing indoor air quality, thermal environment, lighting and acoustics*.
- Gagge, A. P., Stolwijk, J. A. J., & Nishi, Y. (1971). An effective temperature scale based on a simple model of human physiological regulatory response. *ASHRAE Transactions*, 77(1), 247–262.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). A standard predictive index of human response to the thermal environment. *ASHRAE Transactions*, 92(2B), 709–731.

## 相关页面

- [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)
- [自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)
- [单侧平开窗与室外包围盒](Case-Carbonfly-03c-Nat-Vent-BoundingBox.md)
- [封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

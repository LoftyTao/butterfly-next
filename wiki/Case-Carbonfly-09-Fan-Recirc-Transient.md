# 落地扇等温等浓度回流与动态呼吸瞬态仿真

风扇吹散了人体面前的呼气，房间里的 CO₂ 到了哪里？在这个模型中，送风继承吸入口的温度和组分。风扇给空气提供动量，射流把呼出的气体带向别处，房间仍在接收人体排放。要判断变化发生在局部还是全室，需同时观察呼气峰值的位置和全室平均浓度。

打开 Grasshopper 案例 [`09_fan_recirc_transient.gh`](../examples/grasshopper/carbonfly/09_fan_recirc_transient.gh)，先核对风扇前后盘面的法向方向、离散面积与双场回流映射方程，再对照送回风温度、二氧化碳浓度和质量流率。后半篇结合早期 `180 s` 归档计算的流场切片，定量分析水平强迫射流如何破坏人体热羽流包裹层、驱动呼出气团迁移并经强迫对流降低局部 `SET`。当前画布默认设置与早期归档算例的步长差异在对应章节分别说明。

该算例对齐德国亚琛工业大学能源效率与可持续建筑研究所开源项目 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly) 的落地电风扇回流配置，机构英文全称为 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D)。

人员呼吸源项参照 Persily 与 De Jonge (2017) 设定。本文在动态呼吸设定上承接 [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)，在设备边界上与 [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md) 构成等温与制冷循环对照。

## 1. 物理问题与控制方程

### 计算域与几何尺寸

计算域为单室房间，尺寸 $4.0\text{ m} \times 4.0\text{ m} \times 3.0\text{ m}$，包络毛容积 $48.0000\text{ m}^3$。

南墙 $y = 0\text{ m}$ 底边开设贴底矩形泄压缝 `door_bottom_gap`，宽 $1.20\text{ m}$、高 $0.15\text{ m}$，占据 $x \in [0.1, 1.3]\text{ m}$ 与 $z \in [0.0, 0.15]\text{ m}$。其名义面积 $0.180\text{ m}^2$，设为压力出口。当前默认瞬态方案按静止空气柱处理出口压力。

房间南侧偏东放置落地电风扇外壳实体 `fan`，空间范围为 $x \in [2.7, 2.9]\text{ m}$、 $y \in [0.8, 1.0]\text{ m}$、 $z \in [0.0, 1.2]\text{ m}$。外壳距南墙预留 $0.80\text{ m}$ 背部进风通道，扣除固体体积 $0.0480\text{ m}^3$。

风扇前表面 $y = 1.0\text{ m}$ 开设送风补丁 `fan_supply`，范围 $x \in [2.72, 2.88]\text{ m}$ 与 $z \in [0.2, 1.1]\text{ m}$，名义面积 $0.144\text{ m}^2$，沿 $+Y$ 方向以 $+1.5\text{ m/s}$ 送风。

后表面 $y = 0.8\text{ m}$ 对称位置开设同尺寸吸入口 `fan_return`，同样沿 $+Y$ 方向以 $+1.5\text{ m/s}$ 吸气。

名义内循环风量为 $\dot{V} _ {\text{fan}} = 0.2160\text{ m}^3/\text{s}$，折合 $777.6\text{ m}^3/\text{h}$。等效内循环次数 $16.24\text{ h}^{-1}$，循环周转时间常数 $\tau _ {\text{fan}} = 221.6\text{ s}$。

这里的 `16.24 h⁻¹` 表示同一批室内空气通过设备的频率。对照[分体空调](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)时，先看送风温度由谁决定。空调把送风温度固定在 `18 °C`，风扇则沿用吸入口的温度。两种设备的循环风量都应与门缝交换的室外风量分开统计。

风扇正前方 $2.00\text{ m}$ 处放置坐姿简化人体 LOD0 Manikin，方位角 $180^\circ$，朝向 $-Y$。脚部基准点为 $(2.80, 3.10, 0.20)\text{ m}$，肩宽 $0.40\text{ m}$、胸厚 $0.20\text{ m}$、坐姿总高 $1.055\text{ m}$，占据 $z \in [0.20, 1.255]\text{ m}$。

扣除固体体积 $0.0844\text{ m}^3$，体表恒温 $34.4\ ^\circ\text{C}$。综合扣除风扇外壳与人体后，净流体体积为 $V _ {\text{fluid}} = 47.8676\text{ m}^3$，即 $48.0000 - 0.0480 - 0.0844\text{ m}^3$。

人体嘴部中心距头顶 $0.17\text{ m}$，位于 $(2.80, 3.00, 1.085)\text{ m}$，与落地扇中轴面 $X = 2.80\text{ m}$ 共面。

参照 Persily 与 De Jonge (2017)，21 至 30 岁成年男性在 $1.4\text{ met}$ 轻度活动下的二氧化碳产率为 $\dot{V} _ {\text{CO}_2} = 0.0056\text{ L/s} = 5.6 \times 10^{-6}\text{ m}^3/\text{s}$，分钟通气量取 $\dot{V} _ E = 7.2\text{ L/min} = 0.12\text{ L/s} = 1.2 \times 10^{-4}\text{ m}^3/\text{s}$。由此换算得呼出二氧化碳体积分数为 $5.6 \times 10^{-6} / (1.2 \times 10^{-4}) = 0.046667$，即 $46{,}667\text{ ppm}$。呼气温度 $36.9\ ^\circ\text{C}$，正弦呼吸频率 $12.0\text{ bpm}$，即 $0.20\text{ Hz}$，单周期 $5.0\text{ s}$。

六面围护壁面与风扇外壳均设为 $22.0\ ^\circ\text{C}$ 恒温无滑移壁面，表面发射率 $0.98$。初始时刻全室静止，初始气温 $T_0 = 28.0\ ^\circ\text{C}$，对应 $301.15\text{ K}$，初始二氧化碳浓度 $800\text{ ppm}$。

### 求解器与双场等值映射

底层由 OpenFOAM Foundation v13 可压缩多组分浮力求解器 `multicomponentFluid` 在 PIMPLE 框架下求解干空气与二氧化碳二元理想气体。

摩尔质量分别为 $28.9647\text{ g/mol}$ 与 $44.01\text{ g/mol}$。求解变量含质量、动量、显焓、 $Y _ {\text{CO} _ 2}$ 与 P1 辐射强度 $G$，湍流封闭选用 RNG $k\text{-}\varepsilon$ 模型，取 $Pr_t = 0.85$ 与 $Sc_t = 0.7$。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \boldsymbol{\tau}_{\text{eff}}$$

$$\frac{\partial (\rho Y_{\text{CO}_2})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{\text{Sc}_t}\right)\nabla Y_{\text{CO}_2}\right]$$

初始环境 $800\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,0} = 1.21504 \times 10^{-3}$，呼气 $46{,}667\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{exh}} = 6.92294 \times 10^{-2}$。

与 [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md) 不同，电风扇不具备制冷或加热盘管，亦无化学过滤介质，设定 $\Delta T = 0\text{ K}$ 与过滤效率 $\eta_{\text{filt}} = 0$。在默认原生映射模式下，吸风面 `fan_return` 即 $\Gamma_{\text{ret}}$ 对 `T`、`CO2` 与 `air` 均施加 `inletOutlet` 边界，正常吸风出流 $\phi_f \ge 0$ 时表现为齐次 Neumann 零梯度条件。送风面 `fan_supply` 即 $\Gamma_{\text{sup}}$ 对 `T`、`CO2` 与 `air` 三场全部写出 OpenFOAM v13 原生 `outletMappedUniformInlet`，将吸风面的实时质量通量加权平均温度与组分质量分数直接传递给送风面。

$$T_{\text{sup}}(t) = \frac{\sum_{f \in \Gamma_{\text{ret}}} \phi_f\, T_f(t)}{\sum_{f \in \Gamma_{\text{ret}}} \phi_f}, \qquad Y_{\text{CO}_2,\text{sup}}(t) = \frac{\sum_{f \in \Gamma_{\text{ret}}} \phi_f\, Y_{\text{CO}_2,f}(t)}{\sum_{f \in \Gamma_{\text{ret}}} \phi_f}, \qquad Y_{\text{air},\text{sup}}(t) = \frac{\sum_{f \in \Gamma_{\text{ret}}} \phi_f\, Y_{\text{air},f}(t)}{\sum_{f \in \Gamma_{\text{ret}}} \phi_f}$$

由于送风面同时继承了吸风面的温度与组分质量分数，在忽略微小机械压缩功与电机发热的理想化模型下，气流穿越风扇前后保持比焓 $h(T, Y)$ 与组分浓度不变，仅获得轴向动量增量。落地扇由此等效为一台**等焓、等组分浓度的纯动量推进器**。在速度边界上，`standard` 与 `transient-v13` 方案因存在独立压力出口 `door_bottom_gap`，对 `fan_supply` 与 `fan_return` 施加相等法向速度 `(0, +1.5, 0) m/s` 与 `fixedFluxPressure`；而 `transient-robust` 方案对垂直于法向的配对盘面自动改写为 `flowRateInletVelocity`，按实际离散面积施加 $+0.216\text{ m}^3/\text{s}$ 与 $-0.216\text{ m}^3/\text{s}$ 体积流量，从而消除窄边框离散面积偏差带来的流量失配。

嘴部 `occupant_1_mouth` 使用原生 `flowRateInletVelocity` 与正弦波形函数，周期 $T_{\text{resp}} = 5.0\text{ s}$，振幅 $\dot{V}_{\text{peak}} = \pi \dot{V}_E = 3.770 \times 10^{-4}\text{ m}^3/\text{s}$，单次呼吸潮气量 $V_T = \dot{V}_E / f = 0.60\text{ L}$。温度与组分场通过 `inletOutlet` 按流向切换，呼气半周期 $\phi_f < 0$ 给定 $36.9\ ^\circ\text{C}$ 与 $46{,}667\text{ ppm}$，吸气半周期 $\phi_f \ge 0$ 自动切换为零梯度出流。

$$\dot{V}_{\text{mouth}}(t) = \pi \dot{V}_E \sin(2\pi f t) = 3.770 \times 10^{-4} \sin(0.4\pi t)\ \text{m}^3/\text{s}$$

### 零新风基准、羽流剥离与强迫对流降温

在无新风补给的理想密闭充分混合箱式模型下，纯动量内循环既不引入室外低浓度空气，也不改变全室总新风换气量，全室平均二氧化碳浓度仍完全由人员净排放率 $\dot{V}_E (C_{\text{exh}} - C(t))$ 驱动。

$$\frac{\mathrm{d}C}{\mathrm{d}t} = \frac{\dot{V}_E \left(C_{\text{exh}} - C(t)\right)}{V_{\text{fluid}}}, \qquad \left.\frac{\mathrm{d}C}{\mathrm{d}t}\right|_{C_0 = 800\text{ ppm}} = \frac{1.2 \times 10^{-4} \times (46{,}667 - 800)}{47.8676} = 0.1150\text{ ppm/s}$$

据此在 $30\text{ s}$、 $60\text{ s}$、 $120\text{ s}$、 $150\text{ s}$ 与 $180\text{ s}$ 处的基准浓度分别为 $803.45\text{ ppm}$、 $806.90\text{ ppm}$、 $813.80\text{ ppm}$、 $817.24\text{ ppm}$ 与 $820.69\text{ ppm}$，三分钟净增 $+20.69\text{ ppm}$。

尽管落地扇不改变全室总换气量，但高速水平射流显著改变了人体近场的动量、组分与传热机制。以阿基米德数 $\text{Ar}$ 衡量人体体表浮力与来流强迫射流惯性力的相对强弱。

$$\text{Ar} = \frac{g \beta \Delta T_{\text{body}} H_{\text{body}}}{U_{\text{jet}}^2}$$

取体表与环境温差 $\Delta T_{\text{body}} \approx 11\text{ K}$、热膨胀系数 $\beta \approx 1/296.5\text{ K}^{-1}$、坐姿高度 $H_{\text{body}} = 1.055\text{ m}$ 以及抵达人体前缘的射流速度 $U_{\text{jet}} \approx 0.8$ 至 $1.5\text{ m/s}$，得 $\text{Ar} \approx 0.17$ 至 $0.60 < 1$，表明流动处于强迫剪切主导区。高剪切湍流射流持续剥离附着在 $34.4\ ^\circ\text{C}$ 人体周侧的上升暖热羽流包裹层，借由增强的湍流扩散项 $\mu_t / \text{Sc}_t$ 与平流输运将呼出高浓度气团迅速吹离口部呼吸带并卷入背风尾流与上部大循环，从而大幅削平局部呼吸区浓度尖峰。

在热生理层面，依据 Gagge (1986) 双节点理论，强迫对流换热系数按 $h_{fc} = 8.6\,(v_{\text{eff}}\, p_{\text{atm}}^*)^{0.53}$ 随有效风速 $v_{\text{eff}} = \max(\lvert \mathbf{u} \rvert, 0.10)\text{ m/s}$ 幂次增长，其中 $h_{fc}$ 单位为 $\text{W/(m}^2\cdot\text{K)}$，$p_{\text{atm}}^* = p_{\text{atm}} / 101325$ 为相对大气压，模型在 $h_{fc}$、自然对流基准 $3.0 (p_{\text{atm}}^*)^{0.53}$ 与活动诱导对流 $5.66(\text{met} - 0.85)^{0.39}$ 之间取最大值作为对流换热系数 $h_c$。$h_c$ 升高不仅直接增大人体干显热对流散热，还经路易斯关系同步降低边界层蒸发传质阻力 $R_{ea} = 1 / (\text{LR}\, f_{acl}\, h_c)$ 以提升最大蒸发散热能力，从而在空气温度未制冷的前提下显著降低局部标准有效温度 `SET`。

在气温与平均辐射温度均为 $26.5\ ^\circ\text{C}$、代谢率 $1.4\text{ met}$、服装热阻 $0.5\text{ clo}$ 与相对湿度 $50$% 坐姿条件下，风速从 $0.10$ 升至 $1.00$ 至 $1.50\text{ m/s}$ 时，`SET` 由 $26.04\ ^\circ\text{C}$ 降至 $23.46$ 至 $22.77\ ^\circ\text{C}$，`PMV` 由 `+0.68` 降至 `+0.22` 至 `+0.08`，对应 $2.6$ 至 $3.3\ ^\circ\text{C}$ 的纯对流体感降温量级。

## 2. 风扇的成对风口与正弦呼吸人体

打开米制单位 Rhino 8 文档并加载 [`09_fan_recirc_transient.gh`](../examples/grasshopper/carbonfly/09_fan_recirc_transient.gh)。全部写盘、求解与后处理开关默认关闭，画布按水平泳道组织围护结构、门底缝、风扇外壳、回流映射与呼吸人体。

### 房间包络、门底缝与落地扇外壳

![房间包络、南墙门底泄压缝与落地电风扇外壳 Grasshopper 局部画布](assets/carbonfly-09-fan-recirc-transient/gh_snippet_01_room_gap_and_fan_housing.png)

最上方泳道用原生 `Domain Box` 构建房间包络体，三向区间为 `0 To 4.0`、`0 To 4.0` 与 `0 To 3.0`。输出 `B` 连入 `BF Room` 节点 `Mesh Envelope` 的 `_geo` 端口，名称设为 `room_env`，供下游划分背景网格。

第二条泳道将 `Room Walls (6)` 接入 `BF Face`，命名为 `wall`。南墙 $y = 0$ 平面借助 `Region Difference` 从 $4.0 \times 3.0\text{ m}$ 外框扣除底边缺口 `[0.1, 1.3] × [0.0, 0.15]`。

围护壁面统一绑定温度 `22.0` 的 `BF Wall` 节点 `Wall 22C`，加密等级 `_refine_min_` 与 `_refine_max_` 为 `1` 和 `2`。

第三条泳道将 `Door Bottom Gap` 接入 `BF Face` 节点 `door_bottom_gap`，`_type_` 为 `Outlet`，`_bc_` 绑定零表压 `BF Outlet` 节点 `Door Gap BC`，加密等级 `2` 至 `3`。

第四条泳道装配风扇外壳 `Fan Housing (6)`，范围 `[2.7, 2.9] × [0.8, 1.0] × [0.0, 1.2]`，前后面板经 `Boundary Surfaces` 挖除 `[2.72, 2.88] × [0.2, 1.1]`。外壳共享 `22.0` `BF Wall` 与 `2` 至 `3` 级加密，`_as_mesh_` 设为 `True`。

### 双场回流映射与正弦呼吸人体

![落地风扇双场等温等浓度回流边界、正弦动态呼吸人体与全模型面汇总 Grasshopper 局部画布](assets/carbonfly-09-fan-recirc-transient/gh_snippet_02_fan_recirc_and_manikin.png)

上部泳道由 `U_fan (m/s)` 取值 `1.5`、范围 `0.3` 至 `4.0`，经 `Unit Y` 节点 `Fan U` 生成 `(0, +1.5, 0)` 连入 `BF HVAC Inlet` 节点 `FanSupply` 的 `_velocity_` 端口。

`_role_` 设为 `fan_supply`，`area_` 设为 `0.144`，`pair_patch_` 指向 `fan_return`。该角色将 `delta_temp_k` 锁定为 `0.0`，在 `0/T`、`0/CO2` 与 `0/air` 生成 `outletMappedUniformInlet`。输出绑定 `BF Face` 节点 `fan_supply`，`_type_` 为 `Inlet`，加密等级 `2` 至 `3`。

中部泳道复用 `(0, +1.5, 0)` 接入 `BF HVAC Inlet` 节点 `FanReturn`。`_role_` 设为 `fan_return`，`area_` 设为 `0.144`，`pair_patch_` 指向 `fan_supply`，绑定 `BF Face` 节点 `fan_return`，`_type_` 为 `Outlet`，加密等级 `2` 至 `3`。因空气从 $y < 0.8\text{ m}$ 流向机壳，吸风速度同样沿 $+Y$ 方向。

底部泳道由 `BF Carbonfly Manikin` 节点 `Dynamic Manikin` 生成坐姿动态呼吸人体，`Construct Point` 节点 `Occupant Base` 以 `(2.80, 3.10, 0.20)` 接入 `_base_pt_`。

其余十四项参数含名称 `occupant_1`、肩宽 `0.40`、身高 `1.055`、头顶至嘴距 `0.17`、活动等级 `heavy`、分钟通气量 `7.2`、嘴部放大倍数 `10.0`、朝向角 `180.0`、体表温度 `34.4`、呼气温度 `36.9`、呼气浓度 `46667`、`Sinusoidal Breath` 为 `True`、呼吸频率 `12.0` 与体重 `75.0`。其中 `_activity_ = heavy` 仅决定未缩放的基准嘴部开口面积 $2.5 \times 10^{-4}\text{ m}^2$，搭配 `_mouth_scale_ = 10.0` 以便在 `0.28 m` 背景网格下可靠捕捉口部面片，呼气流量则由 `_breath_rate_ = 7.2` 独立指定。

该组件生成九面水密躯干壁面，总面积 $1.4235\text{ m}^2$，加密等级 `2` 至 `3`；同时生成放大至 $0.0612 \times 0.0408\text{ m}$、面积 $0.0025\text{ m}^2$ 的嘴部补丁，加密等级 `4` 至 `5`。按 Du Bois 与 Du Bois (1916) 公式核算的体表面积为 $1.3186\text{ m}^2$。右侧 `Merge` 节点 `All Faces` 汇总全部 25 片曲面送往下游。

### 三维轴测与中剖面拓扑

以下两图由 Ladybug Tools 无头导出。西南轴测图中，南墙、西墙与顶棚以细线框显示，并叠加紫色 $X = 2.80\text{ m}$ 切片框，展示青绿色门底泄压缝、灰蓝色风扇外壳后表面红色吸风口与前表面蓝色送风箭头，以及橙色人体与翠绿色嘴部。

![房间、门底泄压缝、落地电风扇与动态呼吸人体三维轴测边界着色图](assets/carbonfly-09-fan-recirc-transient/geom_bc_iso.svg)

过 $X = 2.80\text{ m}$ 的正立垂直剖面标示了风扇外壳 `[0.8, 1.0] × [0.0, 1.2]` 与坐姿人体 `[3.0, 3.2] × [0.20, 1.255]` 间 $2.00\text{ m}$ 送风走廊、风扇顶部等温等浓度双场映射回路、 $Z = 1.085\text{ m}$ 处 `12 bpm` 呼吸边界，以及上部沿 $-Y$ 方向回流至风扇背面的大循环路径。

![过落地扇与人体中轴垂直剖面尺寸与气流循环拓扑示意图](assets/carbonfly-09-fan-recirc-transient/geom_section_yz.svg)

## 3. 贴体多级加密网格与瞬态配置

![自动网格、模型组装与 Carbonfly 瞬态属性配置 Grasshopper 局部画布](assets/carbonfly-09-fan-recirc-transient/gh_snippet_03_mesh_model_cfprops.png)

左侧 `BF Auto Mesh` 接收 `Mesh Envelope`，设 `cell_size_` 为 `0.28`，并由 `(0.597, 1.5, 1.5)` 接入 `loc_in_mesh_`。该锚点沿用上游 `RWTH-E3D/carbonfly` 示例坐标，位于房间偏西侧开阔空气区内，既远离围护墙体、风扇机壳与人体实体，又错开 `0.28 m` 均匀背景网格的整数倍网格面交线，保证贴体建网准确保留室内流体域。

组件自动外扩两层缓冲单元，生成 `19 × 19 × 15` 背景拓扑。`block_mesh` 与 `loc_in_mesh` 连入 `BF SnappyHexMesh Settings`，`_n_procs_` 设为 `4`。

`BF Model` 接收展平后的 `All Faces` 与 `mesh_settings_`，`_study_type_` 设为 `indoor`，`_name_` 设为 `09_fan_recirc_transient`。

输出连入 `BF Carbonfly Properties`，`_sim_mode_` 设为 `transient`，初始 `_amb_co2_ppm_` 为 `800.0`，初始 `_amb_temp_c_` 为 `28.0`。

面板开启 `P1 Radiation` 为 `True`，选用 `RNGkEpsilon`，`End Time` 为 `180` 秒，`_delta_t_` 为 `0.02`，`_write_int_` 为 `1`。下方分支连接 `BF Visualize by BC`。

### 贴体网格剖面形态

经 ParaView 离屏平行投影模式 `Surface With Edges` 切取 $X = 2.80\text{ m}$ 垂直剖面。全室网格图显示房间中上部为正交六面体单元，风扇与人体周边呈现平顺的 `2:1` 八叉树局部加密过渡。

![过落地扇与人体中轴全室计算网格 ParaView 无头渲染图](assets/carbonfly-09-fan-recirc-transient/mesh_full.png)

放大至高度 $0.0$ 至 $1.48\text{ m}$、纵向 $0.55$ 至 $3.35\text{ m}$ 范围可见，左侧 `fan_supply` 的 $y = 1.0\text{ m}$ 与 `fan_return` 的 $y = 0.8\text{ m}$ 处形成 `(2, 3)` 表面加密层，右侧人体躯干保持 `(2, 3)` 加密，面部 $Z = 1.085\text{ m}$ 处细分为 `(4, 5)` 加密层。

![落地扇前后风口与人体口部高阶加密区局部放大 ParaView 无头渲染图](assets/carbonfly-09-fan-recirc-transient/mesh_zoom.png)

### 网格质量与补丁面数统计

计算网格共 `36,475` 个单元，六面体占比 `88.2%`，标准 `checkMesh` 零失败通过。离散流体总容积 `47.8676 m³`，与解析净容积一致。

25 片输入曲面中，风扇底面 `fan_3` 被裁除，其余 `24` 个流体补丁保留。`door_bottom_gap` 离散面积 `0.1797 m²`，`fan_supply` 为 `0.1609 m²`，`fan_return` 为 `0.1435 m²`，`occupant_1_mouth` 为 `0.001865 m²`。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `36,475` |
| 六面体单元数 | `32,180` |
| 三棱柱与四面楔单元数 | `45` |
| 多面体过渡单元数 | `4,250` |
| 总面数 | `120,437` |
| 内部面数 | `109,800` |
| 总顶点数 | `47,906` |
| 最大非正交角 | `38.17°` |
| 平均非正交角 | `9.50°` |
| 最大扭曲度 | `2.453` |
| 最大长宽比 | `8.227` |
| 最小单元体积 | `6.468e-06 m³` |
| 流体域总容积 | `47.8676 m³` |
| 标准 checkMesh 失败项 | `0` |

| 补丁分组 | 补丁名称 | 面数 |
| :--- | :--- | :---: |
| 房间围护 | `wall_0` 至 `wall_5`, 共 6 面 | `8,501` |
| 南墙贴底门缝 | `door_bottom_gap` | `140` |
| 落地风扇外壳 | `fan_0` 至 `fan_2` 与 `fan_4` 与 `fan_5`, 共 5 面 | `634` |
| 风扇前送风口 | `fan_supply` | `104` |
| 风扇后吸风口 | `fan_return` | `130` |
| 人体前胸下段 | `occupant_1_body_front_bottom` | `213` |
| 人体前胸上段与两侧 | `front_top` 与 `front_left` 与 `front_right` | `60` |
| 人体背部与左右侧面 | `body_back` 与 `body_left` 与 `body_right` | `709` |
| 人体顶面与底面 | `occupant_1_body_top` 与 `body_bottom` | `144` |
| 人体正弦呼吸嘴部 | `occupant_1_mouth` | `2` |

## 4. 温度和组分映射与风口流量差

![模型校验、WSL2 Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-09-fan-recirc-transient/gh_snippet_04_validate_and_run_cf.png)

第三阶段将 `BF Carbonfly Properties` 输出接入 `BF Validate Model` 与 `BF Run Carbonfly`。默认仅开启 `Validate` 核验边界拓扑、配对补丁名与多组分属性。

确认无误后开启 `Write Case` 与 `Run Solver`，保持 `Run Mesh` 与 `Stage ext4` 开启执行求解。右侧 `BF Check Mesh` 与 `BF Load Mesh` 用于复核网格与补丁。

当前默认方案 `transient-v13` 和可选的 [`transient-robust`](Case-Carbonfly-05-Dynamic-Respiration.md) 在检测到风扇回流送风角色时，均将初始步长与最大时间步限制在 `0.001 s` 以内、目标最大库朗数限制在 `0.5` 以内，并对 `door_bottom_gap` 施加静水压参考边界 `prghUniformDensityHydrostaticPressure`。强化方案 `transient-robust` 已在本例核对前 `10` 步的收敛性。由于模型包含人体呼气排放，等温回流仍输运非均匀二氧化碳场，不能选用面向无源闭式循环的 `transient-excess`。

下文的 `180 s` 时序、边界通量与切片图件来自早期归档计算，当时采用 `maxCo = 15` 与 `maxDeltaT = 0.08 s` 以及均匀零表压门缝出口。评估风扇高速射流时，应重点核对风口唇缘局部库朗数与贴体风口的离散实际面积。

求解器经 `2,423` 步推进至 $t = 179.970\text{ s}$，步长介于 `0.0240 s` 至 `0.0800 s`，末步 `0.0760 s`。全程最大局部库朗数 `17.37`，末步 `15.19`，四核并行耗时 `455.85 s`。

末步第二轮 PIMPLE 终残差为 `Ux = 2.51e-07`、`Uy = 1.81e-07`、`Uz = 1.47e-07`、`CO2 = 9.43e-07`、`h = 3.99e-07`、`p_rgh = 9.76e-07`、`G = 2.20e-05`、`k = 3.94e-07`、`epsilon = 2.10e-07`。全局连续性误差 `5.58e-11`，累计误差 `-8.78e-06`。

### 宏观累积演化与强制对流降温

下表汇总了 `0` 至 `180 s` 全室体积平均二氧化碳、体均气温与中轴切片核心统计，并与零新风箱式基准逐点对照。

| 时刻 s | 箱式基准 CO₂ ppm | 全室体均 CO₂ ppm | 切片均值 CO₂ ppm | 全室体均气温 °C | 切片均速 m/s | 切片均 SET °C |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `800.00` | `800.00` | `800.00` | `28.000` | `0.0000` | `27.29` |
| `30.00` | `803.45` | `803.71` | `805.99` | `26.597` | `0.3243` | `25.45` |
| `60.02` | `806.90` | `807.48` | `811.65` | `25.547` | `0.3448` | `24.44` |
| `120.03` | `813.80` | `814.88` | `821.10` | `24.140` | `0.3391` | `23.26` |
| `150.04` | `817.24` | `818.63` | `824.16` | `23.694` | `0.3499` | `22.80` |
| `179.97` | `820.69` | `822.37` | `826.66` | `23.361` | `0.3496` | `22.49` |

至 `179.97 s`，全室体积平均 CO₂ 浓度从 `800.00 ppm` 增至 `822.37 ppm`，平均增速为 `0.1243 ppm/s`，比箱式基准 `820.69 ppm` 高 `1.68 ppm`。要追查这项差异，除了呼吸源，还需核对风扇两端的实际流量以及门底缝的排出量。

风扇回送的空气没有经过制冷，房间平均气温仍从 `28.000 °C` 下降到 `23.361 °C`。这里的围护壁面固定在 `22.0 °C`，循环气流加强了空气与较冷壁面的对流换热。与此同时，风速本身也进入热舒适计算。切片平均 `SET` 从 `27.29 °C` 降至 `22.49 °C`，`PMV` 从 `+0.96` 降至 `−0.07`。

### 送回风的温度、浓度与质量流率

下表列出 `175.98 s` 至 `179.97 s` 的保存帧，记录风扇两端温度和浓度、嘴部均速、切片浓度峰值与边界质量流率。负号表示流入计算域，正号表示流出计算域。

| 时刻 s | 风扇送风温度 °C | 风扇回风温度 °C | 温差 ΔT K | 送风 CO₂ ppm | 回风 CO₂ ppm | 嘴部均速 Uy m/s | 切片峰值 CO₂ ppm |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `175.98` | `23.3246` | `23.3243` | `+0.0002` | `819.61` | `819.62` | `-0.1909` | `1132.11` |
| `176.99` | `23.3132` | `23.3129` | `+0.0002` | `819.58` | `819.59` | `-0.1218` | `1534.59` |
| `177.98` | `23.3024` | `23.3020` | `+0.0004` | `819.57` | `819.58` | `+0.1151` | `1059.80` |
| `178.98` | `23.2922` | `23.2918` | `+0.0004` | `819.62` | `819.63` | `+0.1941` | `915.64` |
| `179.97` | `23.2833` | `23.2828` | `+0.0005` | `819.74` | `819.75` | `+0.0076` | `883.53` |

| 时刻 s | fan_supply 通量 kg/s | fan_return 通量 kg/s | door_bottom_gap 通量 kg/s | mouth 通量 kg/s | 峰值位置 Y, Z m |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `175.98` | `-0.28374` | `+0.25307` | `+0.02919` | `-4.10e-04` | `(3.083, 1.425)` |
| `176.99` | `-0.28375` | `+0.25308` | `+0.02906` | `-2.61e-04` | `(3.083, 1.425)` |
| `177.98` | `-0.28376` | `+0.25309` | `+0.02856` | `+2.52e-04` | `(3.083, 1.575)` |
| `178.98` | `-0.28377` | `+0.25310` | `+0.02841` | `+4.25e-04` | `(3.250, 1.875)` |
| `179.97` | `-0.28378` | `+0.25311` | `+0.02884` | `+1.66e-05` | `(3.417, 2.325)` |

所列各帧中，`fan_supply` 与 `fan_return` 的温差为 `0.0002` 至 `0.0005 K`，浓度差为 `−0.01` 至 `0.00 ppm`。这两组数值说明回风温度和组分都传到了送风端。两端通过的空气质量还取决于网格上的风口面积。

风扇前边框只有 `0.02 m` 宽，小于约 `0.035 m` 的局部单元宽度。贴体后的送风面积为 `0.1609 m²`，回风面积为 `0.1435 m²`。若两端均按 `1.5 m/s` 施加法向速度，体积流量差约为 $(0.1609-0.1435)\times1.5=0.0261\ \mathrm{m^3/s}$。

末帧送风和回风质量流率的绝对值分别为 `0.28378 kg/s` 和 `0.25311 kg/s`，相差 `0.03067 kg/s`。门底缝向外排出 `0.02884 kg/s`，抵消了其中大部分。计入口部后，房间仍有约 `0.0018 kg/s` 的净流入。复算时应优先检查这对风口的离散面积，避免将几何偏差引起的门缝排气解释成风扇提供的换气能力。

嘴部 `flowRateInletVelocity` 在 `175.98 s` 呼气喷入 `-4.10e-04 kg/s`，均速 `-0.1909 m/s`；`178.98 s` 吸气抽吸 `+4.25e-04 kg/s`，均速 `+0.1941 m/s`；`179.97 s` 回归过零点。

`176.99 s` 的切片峰值为 `1,534.59 ppm`，位于 `(2.80, 3.083, 1.425) m`。约三秒后，峰值降至 `883.53 ppm`，位置移到 `(2.80, 3.417, 2.325) m`。这一段记录显示高浓度区向人体后上方移动。前表中的全室浓度仍在增加，局部峰值下降主要反映气团的迁移与混合。

## 5. 风扇轴线上的时序采样与热舒适计算

![时间序列采样、IAQ 分级与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/carbonfly-09-fan-recirc-transient/gh_snippet_05_post_iaq_preview.png)

第四与第五阶段在求解结束后独立提取全时序切片。上方泳道由滑块 `Slice X (m)` 取值 `2.80`、范围 `0.2` 至 `3.8` 定义原点，经 `YZ Plane` 与 `Rectangle` 的 `0 To 4.0` 乘 `0 To 3.0` 区间生成轮廓，再经 `Boundary Surfaces` 与 `Mesh Surface` 以 `U = 24`、`V = 20` 划分 `480` 个面心采样单元。

网格接入 `BF Post Probe Grid`，`_name_` 设为 `cf_slice`，`_fields_` 设为 `CO2`、`T` 与 `U`，与 `solution` 一同连入 `BF Probe Series`。开启 `Run Post` 后提取全部 `181` 帧切片，经 `List Item` 与 `Frame Index` 逐秒回放。风扇内部 `8` 个与人体内部 `7` 个单元自动置空留白，保留 `465` 个有效流体点及原始索引顺序。

下方上分支由 `BF Load Probe Result` 搭配 `CFD Field`、`Arrow Scale` 与 `color_mode_ = 1` 绘制 `CO2`、`T_C` 与 `U` 云图。其中 `color_mode_` 支持四种着色模式，依次为 `0` 原始单元平涂、`1` 共享顶点连续插值、`2` 保留单元中心实测值插值以及 `3` 仅作用于显示颜色的共边邻域平滑滤波。

下分支由 `BF Carbonfly IAQ Comfort` 按 `co2_unit_ = mass_fraction` 换算 `CO2_ppm`，依默认 `EN 16798-1` 与 `_outdoor_co2_ = 400` 评估七套标准。

Gagge (1986) 双节点模型设 `_rh_ = 50.0`、`_met_ = 1.4`、`_clo_ = 0.5` 与 `_position_ = sitting`，输出 `SET`、`T_skin`、`T_core` 与 `PMV_Gagge`。此处代谢率 `_met_ = 1.4` 对应轻度室内活动水平，高于 `01a` 至 `04` 静坐办公工况的 `1.2`，与上游 `46,667 ppm` 呼气产率设定保持一致。

左侧共享 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`。右侧由 `Stream Filter` 切换三类图层后连入 `LB Preview VisualizationSet`。

## 6. 呼气峰值迁移与局部热舒适

以下五张切片均在 $X = 2.80\text{ m}$ 中剖面无头导出，采用 `LB Color Range` 索引 `0`、`color_mode_ = 1` 连续平滑着色与右侧外置图例。左侧风扇 `8` 格与右侧人体 `7` 格共 `15` 个固体单元留白。

### 速度与二氧化碳浓度场

末帧 $t = 179.97\text{ s}$ 时，`y = 1.0 m` 处 `+1.5 m/s` 射流穿透 $2.00\text{ m}$ 冲击人体胸腹与面部，在人体前缘分流为越过头顶的上升绕流与 $z \in [0, 0.20]\text{ m}$ 贴地射流。

风扇背面 $y < 0.8\text{ m}$ 出现吸风加速核，峰值风速 `1.9231 m/s` 位于 `(2.80, 0.750, 0.525) m`。上部回流为 `0.15` 至 `0.35 m/s`，截面均速 `0.3496 m/s`。

![末帧速度幅值切片 Ladybug Tools 可视化图](assets/carbonfly-09-fan-recirc-transient/field_U.svg)

在[低速顶送风的正弦呼吸案例](Case-Carbonfly-05-Dynamic-Respiration.md)中，头顶测点曾录得 `6,341.1 ppm`。本例的送风方式、人体位置、网格与统计时段均不同。两张图适合比较高浓度区向哪个方向移动。要量出单独开启风扇的影响，应在同一个房间内只改变风扇工况，按相同的呼吸相位和坐标重新采样。

本例 `176.99 s` 帧的切片峰值为 `1,534.59 ppm`，位于 `(2.80, 3.083, 1.425) m`。此时口部仍在呼气，走廊浓度为 `815` 至 `825 ppm`，高浓度区主要集中在人体附近。

三秒后末帧 $t = 179.97\text{ s}$ 时，云团移至 `(2.80, 3.417, 2.325) m` 并降至 `883.53 ppm`，截面范围 `814.23` 至 `883.53 ppm`，均值 `826.66 ppm`，95 分位 `857.96 ppm`。

![呼气脉冲峰值帧二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-09-fan-recirc-transient/field_CO2_exhale.svg)

![末帧二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-09-fan-recirc-transient/field_CO2.svg)

### 空气温度与标准有效温度场

末帧空气温度切片中，风扇吸风侧与送风侧均为约 `23.28` 至 `23.35 °C`，与实测温差 `+0.0005 K` 一致。 $34.4\ ^\circ\text{C}$ 人体暖边界层被吹扫至背风侧静风尾流区，在 `(2.80, 3.250, 0.675) m` 处形成 `25.85 °C` 暖尾涡，全截面均温 `23.38 °C`，范围 `22.69` 至 `25.85 °C`。

![末帧空气温度切片 Ladybug Tools 可视化图](assets/carbonfly-09-fan-recirc-transient/field_T.svg)

同帧 Gagge 双节点 `SET` 切片显示，高速气流使风扇与人体间形成较低 `SET` 走廊，最低 `19.02 °C`、`PMV_Gagge = -0.52`，较上方低风速区 `23.2` 至 `23.8 °C` 低约 `4.0 °C`。

人体背部避风尾流区维持 `25.41 °C`、`PMV_Gagge = +0.54`。截面平均 `SET` 为 `22.49 °C`，平均 `PMV_Gagge` 为 `-0.07`，平均皮肤温度 `33.38 °C`，平均核心温度 `36.88 °C`。

![末帧 Gagge 双节点标准有效温度切片 Ladybug Tools 可视化图](assets/carbonfly-09-fan-recirc-transient/field_SET.svg)

### 截面统计与七套标准分级

下表汇总了呼气峰帧与周期末帧在 `465` 个有效流体点上的统计量与七套标准达标占比。

| 截面统计指标, 465 个有效点 | 呼气峰帧 176.99 s | 周期末帧 179.97 s |
| :--- | :---: | :---: |
| 截面均值 CO₂ ppm | `830.97` | `826.66` |
| 截面 95 分位 CO₂ ppm | `860.00` | `857.96` |
| 截面最低 CO₂ ppm | `814.98` | `814.23` |
| 截面峰值 CO₂ ppm | `1534.59` | `883.53` |
| 截面均值气温 °C | `23.41` | `23.38` |
| 截面最高气温 °C | `25.81` | `25.85` |
| 截面均值风速 m/s | `0.3472` | `0.3496` |
| 截面峰值风速 m/s | `2.2265` | `1.9231` |
| 截面均值 SET °C | `22.52` | `22.49` |
| 截面最低 SET °C | `18.80` | `19.02` |
| 截面最高 SET °C | `25.37` | `25.41` |
| 截面均值 PMV Gagge | `-0.07` | `-0.07` |

| 国际标准 | 呼气峰帧达标占比 176.99 s | 周期末帧达标占比 179.97 s |
| :--- | :---: | :---: |
| `EN 16798-1` 欧盟 | Cat I `98.92%`, II `0.65%`, III `0.43%` | Cat I `100.00%` |
| `LEHB` 日本 | Acceptable `99.35%`, Unacc. `0.65%` | Acceptable `100.00%` |
| `SS 554` 新加坡 | Acceptable `99.57%`, Unacc. `0.43%` | Acceptable `100.00%` |
| `HK EPD` 中国香港 | Good `99.35%`, Unacc. `0.65%` | Good `100.00%` |
| `UBA` 德国 | Safe `99.35%`, Consp. `0.65%` | Safe `100.00%` |
| `DOSH` 马来西亚 | Acceptable `99.35%`, Unacc. `0.65%` | Acceptable `100.00%` |
| `NBR` 巴西 | Acceptable `99.57%`, Unacc. `0.43%` | Acceptable `100.00%` |

末帧截面在 `EN 16798-1`、`LEHB`、`SS 554`、`UBA`、`DOSH` 与 `NBR` 六套标准下均为 `100.00%` 优良达标，呼气峰值帧也有 `98.92%` 至 `99.57%` 位于最高等级。由于无新风输入且背景浓度升至 `814.23 ppm` 以上，`HK EPD` 的 Excellent 占比为 `0.00%`，全部转为 Good。

> [!NOTE]
> 本算例以均匀定常轴向速度 `+1.5 m/s` 的平直风口近似电风扇，未计入扇叶旋转旋流及通常约 `0.2` 至 `0.4 K` 的电机温升；人体采用 `mouth_scale = 10.0` 放大嘴部、对称正弦呼吸波形与恒定 `50%` 相对湿度假设。此外，在早期归档计算的定速边界下，风扇机壳 `0.02 m` 窄边框使送风口离散面积比名义值偏大约 `11.7%`；选用 `transient-robust` 方案时，若成对风口均沿法向送回风且存在独立压力出口，写出器自动改用 `flowRateInletVelocity` 按实际网格面积施加指定体积流量，复算时仍应分别积分两处面通量以核对闭环守恒。

## 参考文献

- Huang, Q., et al. (2026). *Carbonfly: An integrated indoor CFD simulation tool for CO₂ dispersion and thermal comfort in Grasshopper/OpenFOAM*. SoftwareX, RWTH Aachen University (E3D). Repository [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Persily, A., & De Jonge, L. (2017). *Carbon dioxide generation rates for building occupants*. Indoor Air, 27(5), 868–879.
- Du Bois, D., & Du Bois, E. F. (1916). *A formula to estimate the approximate surface area if height and weight be known*. Archives of Internal Medicine, 17(6), 863–871.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings*.

## 相关页面

- [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)
- [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

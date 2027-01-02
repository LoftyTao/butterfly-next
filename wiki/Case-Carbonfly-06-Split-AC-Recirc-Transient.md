# 分体式空调回流映射与动态呼吸瞬态仿真

分体空调开机三分钟后，本例房间的平均气温下降了 `6.25 °C`，CO₂ 浓度却上升了约 `21 ppm`。这两个变化可以同时发生。柜机从下部吸入室内空气，把它冷却后从上部送回。空气每经过一次柜机都会与冷端换热，呼出的 CO₂ 也随之回到房间。

在 Grasshopper 案例 [`06_split_ac_recirc_transient.gh`](../examples/grasshopper/carbonfly/06_split_ac_recirc_transient.gh) 中，分体空调送风端固定冷温，送风二氧化碳质量分数由回风端实时通量加权映射。本文先建立设备两端的质量、能量与组分耦合方程，再结合门底泄压缝、正弦呼吸口部与变密度蓄积项完成全室收支核算。第 4 节与第 6 节的 `180 s` 时序与流场切片数据取自早期归档计算，其与当前默认时间步和静水压出口设定的差异在对应章节明确界定。

该算例对齐德国亚琛工业大学能源效率与可持续建筑研究所开源项目 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly) 的分体式空调回流与动态呼吸配置，英文机构全称为 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D)。

代谢二氧化碳源项参照 Persily 与 De Jonge (2017) 的研究设定。本文在呼吸源项上延续 [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md) 的配置方式，并在回流边界设计上与 [落地扇等温等浓度回流](Case-Carbonfly-09-Fan-Recirc-Transient.md) 构成制冷与等温工况对照。

## 1. 物理问题与控制方程

### 计算域与几何尺寸

计算域为单室房间，尺寸为 $4.0\text{ m} \times 4.0\text{ m} \times 3.0\text{ m}$，包络毛容积为 $48.0000\text{ m}^3$。

南墙 $y = 0\text{ m}$ 贴近地板处设有门底泄压缝 `door_bottom_gap`，宽 $1.20\text{ m}$、高 $0.15\text{ m}$，占据 $x \in [0.1, 1.3]\text{ m}$ 与 $z \in [0.0, 0.15]\text{ m}$。该缝隙名义面积为 $0.180\text{ m}^2$，作为室内压力参考出口。早期归档计算对该缝隙施加均匀零表压 $p_{\text{rgh}} = 0\text{ Pa}$，当前默认瞬态方案 `transient-v13` 则施加静水压参考边界 `prghUniformDensityHydrostaticPressure` 并保持参考表压 $p_{\text{ref}} = 0\text{ Pa}$。

房间南侧偏东放置落地式分体空调室内柜机 `ac`，空间范围为 $x \in [2.5, 3.1]\text{ m}$、 $y \in [0.2, 0.5]\text{ m}$、 $z \in [0.0, 2.0]\text{ m}$。柜机距南墙预留 $0.20\text{ m}$ 背面间隙，扣除固体体积 $0.3600\text{ m}^3$。

柜机前表面位于 $y = 0.5\text{ m}$，上下对称开设两处面积均为 $0.240\text{ m}^2$ 的矩形风口，即 $0.48\text{ m} \times 0.50\text{ m}$。

上部送风口 `ac_supply` 位于 $x \in [2.56, 3.04]\text{ m}$ 与 $z \in [1.4, 1.9]\text{ m}$，沿 $+Y$ 方向以 $0.80\text{ m/s}$ 送出冷射流。下部回风口 `ac_return` 位于 $x \in [2.56, 3.04]\text{ m}$ 与 $z \in [0.1, 0.6]\text{ m}$，沿 $-Y$ 方向以 $-0.80\text{ m/s}$ 抽取室内空气。

分体柜机名义循环风量为 $\dot{V} _ {\text{AC}} = 0.192\text{ m}^3/\text{s}$，折合 $691.2\text{ m}^3/\text{h}$。等效内循环次数为 $14.53\text{ h}^{-1}$，循环周转时间常数 $\tau _ {\text{recirc}} = 247.7\text{ s}$。

空调柜机正前方放置一名坐姿简化人体 LOD0 Manikin，方位角 $180^\circ$，朝向 $-Y$ 方向。脚部基准点为 $(2.80, 3.10, 0.20)\text{ m}$，肩宽 $0.40\text{ m}$、胸厚 $0.20\text{ m}$、坐姿总高 $1.055\text{ m}$，占据 $z \in [0.20, 1.255]\text{ m}$。

人体扣除固体体积 $0.0844\text{ m}^3$，体表恒温 $34.4\ ^\circ\text{C}$。综合扣除柜机与人体后，室内净空气域体积为 $V _ {\text{fluid}} = 47.5556\text{ m}^3$，即 $48.0000 - 0.3600 - 0.0844\text{ m}^3$。

人体嘴部中心距头顶 $0.17\text{ m}$，位于 $(2.80, 3.00, 1.085)\text{ m}$。嘴部与分体柜机中轴 $X = 2.80\text{ m}$ 共面，水平正对距离 $2.50\text{ m}$。

参照 Persily 与 De Jonge (2017)，21 至 30 岁成年男性在 $1.4\text{ met}$ 轻度活动下的二氧化碳产率为 $\dot{V} _ {\text{CO}_2} = 0.0056\text{ L/s} = 5.6 \times 10^{-6}\text{ m}^3/\text{s}$，分钟通气量取 $\dot{V} _ E = 7.2\text{ L/min} = 0.12\text{ L/s} = 1.2 \times 10^{-4}\text{ m}^3/\text{s}$。由此换算得呼出二氧化碳体积分数为 $5.6 \times 10^{-6} / (1.2 \times 10^{-4}) = 0.046667$，即 $46{,}667\text{ ppm}$。呼气温度为 $36.9\ ^\circ\text{C}$，呼吸频率为 $12.0\text{ bpm}$，即 $0.20\text{ Hz}$，单周期 $5.0\text{ s}$。

六面围护壁面与空调柜机外壳均设为 $22.0\ ^\circ\text{C}$ 恒温无滑移壁面，表面发射率为 $0.98$。初始时刻全室空气静止，初始气温 $T_0 = 28.0\ ^\circ\text{C}$，对应 $301.15\text{ K}$，初始二氧化碳浓度为 $800\text{ ppm}$。

### 求解器与回流映射边界

底层采用 OpenFOAM Foundation v13 可压缩多组分浮力求解器 `multicomponentFluid`，在 PIMPLE 框架下联立求解干空气与二氧化碳二元理想气体混合物。

干空气摩尔质量为 $28.9647\text{ g/mol}$，二氧化碳为 $44.01\text{ g/mol}$。求解变量包含质量、动量、显焓、组分质量分数 $Y _ {\text{CO} _ 2}$ 与 P1 辐射强度 $G$，湍流封闭选用 RNG $k\text{-}\varepsilon$ 模型，取 $Pr_t = 0.85$ 与 $Sc_t = 0.7$。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \boldsymbol{\tau}_{\text{eff}}$$

$$\frac{\partial (\rho Y_{\text{CO}_2})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{\text{Sc}_t}\right)\nabla Y_{\text{CO}_2}\right]$$

按二元气体摩尔质量关系换算，初始背景 $800\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,0} = 1.21504 \times 10^{-3}$，呼气 $46{,}667\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{exh}} = 6.92294 \times 10^{-2}$。

分体空调内循环耦合体现在送风面 `ac_supply` 即 $\Gamma_{\text{sup}}$ 与回风面 `ac_return` 即 $\Gamma_{\text{ret}}$ 成对边界上。因计算域存在独立压力参考出口 `door_bottom_gap`，在 `standard` 与 `transient-v13` 方案下，送回风速度均施加固定法向速度 $\mathbf{u}_{\text{sup}} = (0, +0.8, 0)\text{ m/s}$ 与 $\mathbf{u}_{\text{ret}} = (0, -0.8, 0)\text{ m/s}$，按相等名义面积 $0.240\text{ m}^2$ 匹配名义循环体积流量 $\dot{V}_{\text{AC}} = 0.192\text{ m}^3/\text{s}$，两端压力场 `p_rgh` 均采用 `fixedFluxPressure`。选用 `transient-robust` 方案时，写出器对垂直于法向的配对风口自动切换为 `flowRateInletVelocity`，直接按实际离散补丁面积施加 $+0.192\text{ m}^3/\text{s}$ 与 $-0.192\text{ m}^3/\text{s}$ 体积流量。

对于温度场，回风面 `ac_return` 采用 `inletOutlet` 边界，正常抽吸出流时为齐次 Neumann 零梯度条件。送风面 `ac_supply` 在默认原生映射模式下相对初始室温 $T_0 = 301.15\text{ K}$ 施加设定温降 $\Delta T_{\text{set}} = -10.0\text{ K}$，维持恒定送风冷温 $T_{\text{sup}} = 291.15\text{ K}$ 即 $18.0\ ^\circ\text{C}$。该边界条件等效于盘管对循环空气施加瞬时显热制冷功率，其量值随回风通量加权均温 $\bar{T}_{\text{ret}}(t)$ 的下降而动态衰减。

$$\dot{Q}_{\text{cool}}(t) = \dot{m}_{\text{AC}}(t)\, c_p \left(\bar{T}_{\text{ret}}(t) - T_{\text{sup}}\right), \qquad \bar{T}_{\text{ret}}(t) = \frac{\sum_{f \in \Gamma_{\text{ret}}} \phi_f\, T_f(t)}{\sum_{f \in \Gamma_{\text{ret}}} \phi_f}$$

式中 $\phi_f = \rho_f \mathbf{u}_f \cdot \mathbf{S}_f$ 为沿流体域外法向为正的边界面质量通量，干空气定压比热容 $c_p = 1005\text{ J/(kg}\cdot\text{K)}$。若在模型属性中关闭原生映射模式，写出器可改由 `codedFixedValue` 按回风面面积加权均温叠加 $\Delta T_{\text{set}}$ 计算送风温度。

对于组分场 `CO2` 与 `air`，在默认无过滤条件下过滤效率 $\eta_{\text{filt}} = 0$，`ac_return` 采用 `inletOutlet` 零梯度出流，`ac_supply` 采用 OpenFOAM v13 原生 `outletMappedUniformInlet` 边界。每个时间步由求解器计算回风面上的质量通量加权平均组分质量分数，并将其均匀赋给送风面。

$$Y_{\text{CO}_2,\text{sup}}(t) = \frac{\sum_{f \in \Gamma_{\text{ret}}} \phi_f\, Y_{\text{CO}_2,f}(t)}{\sum_{f \in \Gamma_{\text{ret}}} \phi_f}, \qquad Y_{\text{air},\text{sup}}(t) = \frac{\sum_{f \in \Gamma_{\text{ret}}} \phi_f\, Y_{\text{air},f}(t)}{\sum_{f \in \Gamma_{\text{ret}}} \phi_f}$$

当设定非零过滤效率或关闭原生映射时，写出器退回面积加权的 `codedFixedValue` 映射并乘以穿透系数 $1 - \eta_{\text{filt}}$。

在可压缩理想气体框架下，该边界配对存在一项关键的变密度质量通量平衡细节。分体空调两端约束的是相等的**体积流量** $\dot{V}_{\text{sup}} = \dot{V}_{\text{ret}} = \dot{V}_{\text{AC}}$，而非相等的质量流量。由于低温送风空气密度 $\rho_{\text{sup}}$ 高于较暖回风空气平均密度 $\bar{\rho}_{\text{ret}}(t)$，理想气体状态方程导致送风质量流率绝对值恒高于回风抽吸质量流率。

$$\frac{\lvert \dot{m}_{\text{sup}} \rvert}{\dot{m}_{\text{ret}}(t)} = \frac{\rho_{\text{sup}} \dot{V}_{\text{sup}}}{\bar{\rho}_{\text{ret}}(t) \dot{V}_{\text{ret}}} \approx \frac{\bar{T}_{\text{ret}}(t)}{T_{\text{sup}}} > 1$$

因此，尽管空调盘管内部既不产生也不去除二氧化碳，送回风质量分数严格相等 $Y_{\text{CO}_2,\text{sup}}(t) = \bar{Y}_{\text{CO}_2,\text{ret}}(t)$，但温差引起的总质量通量差 $\Delta \dot{m}_{\text{AC}}(t) = \lvert \dot{m}_{\text{sup}} \rvert - \dot{m}_{\text{ret}}(t) > 0$ 会伴随一股以回风浓度计的净二氧化碳质量通量 $\Delta \dot{m}_{\text{AC}}(t)\,\bar{Y}_{\text{CO}_2,\text{ret}}(t)$ 进入控制体。该项净质量注入与室内降温密度收缩 $V_{\text{fluid}}\,\mathrm{d}\bar{\rho}/\mathrm{d}t$ 及门底泄压缝 `door_bottom_gap` 的进排气通量共同闭环，核算全室质量与组分收支时必须将三者联立计入。

人体嘴部 `occupant_1_mouth` 使用 OpenFOAM v13 原生 `flowRateInletVelocity` 与正弦波形函数，周期 $T_{\text{resp}} = 5.0\text{ s}$，振幅 $\dot{V}_{\text{peak}} = \pi \dot{V}_E = 3.770 \times 10^{-4}\text{ m}^3/\text{s}$，单次呼吸潮气量 $V_T = \dot{V}_E / f = 0.60\text{ L}$。温度与组分场通过 `inletOutlet` 按流向切换，呼气半周期 $\phi_f < 0$ 给定 $36.9\ ^\circ\text{C}$ 与 $46{,}667\text{ ppm}$，吸气半周期 $\phi_f \ge 0$ 自动切换为零梯度出流。

$$\dot{V}_{\text{mouth}}(t) = \pi \dot{V}_E \sin(2\pi f t) = 3.770 \times 10^{-4} \sin(0.4\pi t)\ \text{m}^3/\text{s}$$

### 零新风箱式累积基准

在无新风补给的理想密闭充分混合箱式模型下，分体空调内循环不改变房间二氧化碳总量。室内浓度仅受人员净呼出源项 $\dot{V} _ E (C _ {\text{exh}} - C(t))$ 驱动。

$$\frac{\mathrm{d}C}{\mathrm{d}t} = \frac{\dot{V}_E \left(C_{\text{exh}} - C(t)\right)}{V_{\text{fluid}}}, \qquad \left.\frac{\mathrm{d}C}{\mathrm{d}t}\right|_{C_0 = 800\text{ ppm}} = \frac{1.2 \times 10^{-4} \times (46{,}667 - 800)}{47.5556} = 0.1157\text{ ppm/s}$$

据此推算，理想零新风密闭房间在 $30\text{ s}$、 $60\text{ s}$、 $120\text{ s}$ 与 $180\text{ s}$ 处的理论二氧化碳浓度分别为 $803.5\text{ ppm}$、 $806.9\text{ ppm}$、 $813.9\text{ ppm}$ 与 $820.8\text{ ppm}$，三分钟累计净增 $+20.8\text{ ppm}$。

> [!NOTE]
> 在可压缩理想气体模型下，全室空气在三分钟内由 $28.0\ ^\circ\text{C}$ 冷却至约 $21.8\ ^\circ\text{C}$，引发约 $2$% 以上的气体密度收缩。零表压门底缝 `door_bottom_gap` 会自动发生微量质量交换以维持静压平衡。

## 2. 柜机送回风、门底缝与呼吸人体

打开米制单位 Rhino 8 文档并加载 [`06_split_ac_recirc_transient.gh`](../examples/grasshopper/carbonfly/06_split_ac_recirc_transient.gh)。文件打开时全部写盘、求解与后处理开关默认关闭。画布按水平泳道组织房间围护、贴底门缝、分体柜机、回流映射边界与动态呼吸人体。

### 房间包络、贴底门缝与空调柜机外壳

![房间包络、南墙门底泄压缝与分体空调柜机外壳 Grasshopper 局部画布](assets/carbonfly-06-split-ac-recirc-transient/gh_snippet_01_room_gap_and_ac_cabinet.png)

最上方泳道使用原生 `Domain Box` 构建房间包络体，三向区间为 `0 To 4.0`、`0 To 4.0` 与 `0 To 3.0`。输出连入 `BF Room` 的 `_geo` 端口，昵称设为 `Mesh Envelope`，名称设为 `room_env`，供下游自动生成背景网格域。

第二条泳道将六面房间围护壁面 `Room Walls (6)` 接入 `BF Face`，命名为 `wall`。门底泄压缝下缘与南墙底边 $z = 0\text{ m}$ 重合。

画布在南墙 $y = 0$ 平面借助 `Region Difference`，从 $4.0\text{ m} \times 3.0\text{ m}$ 外框扣除矩形缺口 `[0.1, 1.3] × [0.0, 0.15]`，使带缺口南墙与门缝补丁零重叠并共线。六面围护壁面绑定温度为 `22.0` 的 `BF Wall` 节点 `Wall 22C`，加密等级 `_refine_min_` 与 `_refine_max_` 设为 `1` 和 `2`。

第三条泳道将 `Door Bottom Gap` 曲面接入 `BF Face`，补丁名设为 `door_bottom_gap`。端口 `_type_` 设为 `Outlet`，`_bc_` 接入默认零表压的 `BF Outlet`，标签为 `Door Gap BC`。表面加密设为 `2` 至 `3` 级，以解析 $0.15\text{ m}$ 高的狭长缝隙。

第四条泳道装配落地式空调柜机外壳 `AC Cabinet (6)`，占据 `[2.5, 3.1] × [0.2, 0.5] × [0.0, 2.0]`。几何体由背面、东西侧面、顶面、底面以及经 `Boundary Surfaces` 挖除上下两处风口孔洞的前表面组成。外壳共享 `22.0` 恒温 `BF Wall` 与 `2` 至 `3` 级加密，`_as_mesh_` 端口开启 `Single Patch` 设为 `True`，以三角化网格面形式写出至建网流程。

### 回流映射边界与正弦动态呼吸人体

![分体空调映射回流边界、正弦动态呼吸人体与全模型面汇总 Grasshopper 局部画布](assets/carbonfly-06-split-ac-recirc-transient/gh_snippet_02_recirc_bcs_and_manikin.png)

前两条泳道成对配置分体空调的送风与回风内循环边界。上部送风泳道由滑块 `U_AC (m/s)` 取值 `0.8`、范围 `0.2` 至 `2.5`，经 `Unit Y` 节点 `AC Supply U` 生成 `(0, +0.8, 0)` 后连入 `BF HVAC Inlet` 节点 `RecircSupply` 的 `_velocity_` 端口。

`_role_` 设为 `recirc_supply`，`area_` 设为 `0.24`，`pair_patch_` 指向 `ac_return`。制冷温差滑块 `Cool dT (C)` 设为 `-10.0`，范围 `-14.0` 至 `-2.0`。输出绑定至 `BF Face` 节点 `ac_supply`，`_type_` 为 `Inlet`，加密等级 `2` 至 `3`。

中部回风泳道将面板 `-0.8` 经 `Unit Y` 节点 `AC Return U` 生成 `(0, -0.8, 0)`，接入 `BF HVAC Inlet` 节点 `RecircReturn`。`_role_` 设为 `recirc_return`，`area_` 设为 `0.24`，`pair_patch_` 指向 `ac_supply`，`delta_temp_c_` 设为 `-10.0`。

输出绑定至 `BF Face` 节点 `ac_return`，`_type_` 为 `Outlet`，加密等级 `2` 至 `3`。需要说明的是，在 `BF HVAC Inlet` 中，`recirc_return` 与 `recirc_supply` 均将 `delta_temp_c_` 写入配对循环边界元数据 `RecirculationBC.delta_temp_k`。在写出 OpenFOAM 温度场 `0/T` 时，`ac_return` 仅施加 `inletOutlet` 零梯度回风边界而不在回风端产生温降，`-10.0 K` 制冷温差仅由配对送风端 `ac_supply` 消费以确定 $18.0\ ^\circ\text{C}$ 恒定送风温度。回风端同步填入 `-10.0` 一方面保持成对循环回路元数据一致，另一方面供角色推断将其与 `delta_temp_k = 0.0` 的等温风扇角色 `fan_return` 明确区分。调整 `U_AC (m/s)` 或 `Cool dT (C)` 时，空调循环风量与送风冷量联动更新。

底部泳道由 `BF Carbonfly Manikin` 节点 `Dynamic Manikin` 生成坐姿动态呼吸人体。`Construct Point` 节点 `Occupant Base` 以 `(2.80, 3.10, 0.20)` 接入 `_base_pt_`。

其余十四项参数沿端口对齐接入，含名称 `occupant_1`、肩宽 `0.40`、身高 `1.055`、头顶至嘴距 `0.17`、活动等级 `heavy`、分钟通气量 `7.2`、嘴部放大倍数 `10.0`、朝向角 `180.0`、体表温度 `34.4`、呼气温度 `36.9`、呼气浓度 `46667`、`Sinusoidal Breath` 为 `True`、呼吸频率 `12.0` 与体重 `75.0`。其中 `_activity_ = heavy` 仅决定未缩放的基准嘴部开口面积 $2.5 \times 10^{-4}\text{ m}^2$，与 `_mouth_scale_ = 10.0` 配合以便在 `0.28 m` 背景网格下捕捉口部面片，实际呼气流量由 `_breath_rate_ = 7.2` 独立指定，与重体力代谢无关。

该组件输出九片水密躯干壁面，总面积 $1.4235\text{ m}^2$，加密等级 `2` 至 `3`。同时输出放大至 $0.0612 \times 0.0408\text{ m}$ 的嘴部补丁，面积 $0.0025\text{ m}^2$，加密等级 `4` 至 `5`。

按 Du Bois 与 Du Bois (1916) 公式核算的体表面积为 $1.3186\text{ m}^2$。右侧 `Merge` 节点 `All Faces` 汇集围护壁面、门底缝、柜机外壳、送回风口与人体共 25 片曲面。

### 三维边界着色与中剖面拓扑对照

以下两图由 Ladybug Tools 无头导出。三维西北轴测图中，朝向观察者的西墙、北墙与天花板以细线框显示，展示了南墙底部的青绿色门底泄压缝、灰蓝色柜机前表面的蓝色上送风口与红色下回风口，以及正对柜机的橙色人体与翠绿色嘴部。

![房间、门底泄压缝、分体空调柜机与动态呼吸人体三维轴测边界着色图](assets/carbonfly-06-split-ac-recirc-transient/geom_bc_iso.svg)

过 $X = 2.80\text{ m}$ 的垂直中剖面以正立 `YZ` 视角标注了柜机 `[0.2, 0.5] × [0.0, 2.0]` 与人体 `[3.0, 3.2] × [0.20, 1.255]` 的相对尺寸。图中同时标示了从 `ac_return` 至 `ac_supply` 的二氧化碳等浓度回流映射回路，以及 $Z = 1.085\text{ m}$ 处的 `12 bpm` 双向正弦呼吸边界。

![过空调柜机与人体中轴垂直剖面尺寸与回流映射拓扑示意图](assets/carbonfly-06-split-ac-recirc-transient/geom_section_yz.svg)

## 3. 贴体多级加密网格与瞬态配置

![自动网格、模型组装与 Carbonfly 瞬态属性配置 Grasshopper 局部画布](assets/carbonfly-06-split-ac-recirc-transient/gh_snippet_03_mesh_model_cfprops.png)

左侧 `BF Auto Mesh` 接收 `Mesh Envelope`，设 `cell_size_` 为 `0.28`，并由 `(0.597, 1.5, 1.5)` 接入 `loc_in_mesh_` 锚定流体保留域。该点沿用上游 `RWTH-E3D/carbonfly` 示例坐标，落在房间偏西侧开阔空气中，既避开围护壁面、空调柜机与人体实体，又错开 `0.28 m` 背景网格的整数倍网格面交线，确保贴体网格稳定保留室内流体域。

组件在房间外围外扩两层单元，生成 `19 × 19 × 15` 六面体背景拓扑。`block_mesh` 与 `loc_in_mesh` 接入 `BF SnappyHexMesh Settings`，`_n_procs_` 设为 `4` 开启四核并行。

`BF Model` 接收展平后的 `All Faces` 与 `mesh_settings_`，`_study_type_` 设为 `indoor`，`_name_` 设为 `06_split_ac_recirc_transient`。

输出连入 `BF Carbonfly Properties`，`_sim_mode_` 设为 `transient`，初始 `_amb_co2_ppm_` 为 `800.0`，初始 `_amb_temp_c_` 为 `28.0`。

面板开启 `P1 Radiation` 为 `True`，选用 `RNGkEpsilon`，`End Time` 为 `180` 秒，`_delta_t_` 为 `0.02`，`_write_int_` 为 `1`。下方分支同步接入 `BF Visualize by BC`。

### 贴体网格剖面形态

完成 `blockMesh`、`surfaceFeatures` 与 `snappyHexMesh` 后，经 ParaView 离屏渲染在 `Surface With Edges` 平行投影模式下切取 $X = 2.80\text{ m}$ 垂直剖面。全室网格图显示开阔区域保持正交笛卡尔单元，空调柜机与坐姿人体周边形成平顺的 `2:1` 八叉树局部加密过渡。

![过空调柜机与人体中轴全室计算网格 ParaView 无头渲染图](assets/carbonfly-06-split-ac-recirc-transient/mesh_full.png)

放大左侧落地式分体柜机区域后，柜机背面与南墙之间的 $0.20\text{ m}$ 窄缝、前表面上部 `ac_supply` 的 $z \in [1.4, 1.9]\text{ m}$ 区域与下部 `ac_return` 的 $z \in [0.1, 0.6]\text{ m}$ 区域均呈现规整的 `(2, 3)` 局部加密单元，解析了冷射流出口剪切层与回风口抽吸加速区。

![分体空调柜机及出回风口局部加密区放大 ParaView 无头渲染图](assets/carbonfly-06-split-ac-recirc-transient/mesh_zoom.png)

### 网格质量与补丁面数统计

计算网格共包含 `44,578` 个单元，六面体占比 `87.9%`，标准 `checkMesh` 检验项零失败通过。离散流体域总容积 `47.5556 m³`，与扣除空调柜机及人体后的解析净容积一致。25 片输入曲面中，贴合地板的柜机底面 `ac_4` 位于固体与地板交界处而被裁除，其余 `24` 个流体边界补丁完整保留。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `44,578` |
| 六面体单元数 | `39,170` |
| 三棱柱与四面楔单元数 | `233` |
| 多面体过渡单元数 | `5,175` |
| 总面数 | `147,035` |
| 内部面数 | `133,967` |
| 总顶点数 | `58,346` |
| 最大非正交角 | `42.57°` |
| 平均非正交角 | `9.83°` |
| 最大扭曲度 | `2.382` |
| 最大长宽比 | `8.227` |
| 最小单元体积 | `6.468e-06 m³` |
| 流体域总容积 | `47.5556 m³` |
| 标准 checkMesh 失败项 | `0` |

| 补丁分组 | 补丁名称 | 面数 |
| :--- | :--- | :---: |
| 房间围护 | `wall_0` 至 `wall_5`, 共 6 面 | `8,939` |
| 南墙贴底门缝 | `door_bottom_gap` | `140` |
| 空调柜机外壳 | `ac_0` 至 `ac_3` 与 `ac_5`, 共 5 面 | `2,511` |
| 空调上部送风口 | `ac_supply` | `176` |
| 空调下部回风口 | `ac_return` | `174` |
| 人体前胸下段 | `occupant_1_body_front_bottom` | `213` |
| 人体前胸上段与两侧 | `front_top` 与 `front_left` 与 `front_right` | `60` |
| 人体背部与左右侧面 | `body_back` 与 `body_left` 与 `body_right` | `709` |
| 人体顶面与底面 | `occupant_1_body_top` 与 `body_bottom` | `144` |
| 人体正弦呼吸嘴部 | `occupant_1_mouth` | `2` |

## 4. 回风组分映射与门缝流向

![模型校验、WSL2 Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-06-split-ac-recirc-transient/gh_snippet_04_validate_and_run_cf.png)

第三阶段画布包含 `BF Validate Model`、`BF Run Carbonfly`、`BF Check Mesh` 与 `BF Load Mesh`。默认仅开启 `Validate` 核验 25 片边界与映射回流参数。

将 `Write Case` 与 `Run Solver` 依次设为 `True` 并保持 `Run Mesh` 与 `Stage ext4` 开启，即可执行建网与 `0` 至 `180 s` 瞬态求解。右侧 `BF Check Mesh` 与 `BF Load Mesh` 从 `case_dir` 读入网格并核查 24 个有效补丁。

分体空调的回风浓度重新参与送风。本例包含室内人体呼气源，不能选用面向无源闭式循环的 `transient-excess`。当前默认 `transient-v13` 与可选的 [`transient-robust`](Case-Carbonfly-05-Dynamic-Respiration.md) 在检测到回流送风角色时，自动将初始步长与最大时间步限制在 `0.001 s` 以内、目标最大库朗数限制在 `0.5` 以内，并对 `door_bottom_gap` 施加静水压参考边界。强化方案 `transient-robust` 已在本例核对前 `10` 步的可解性与收敛性。

下文的 `180 s` 时序、边界通量与切片图件来自早期归档算例。该次四核并行瞬态求解经 `4,563` 步推进至 $t = 179.960\text{ s}$，纯求解耗时 `3,006 s`，全流程耗时 `3,148.26 s`。

早期归档计算采用了较宽松的库朗数控制，最大时间步达 `0.1177 s`，局部峰值库朗数达 `30.09`。全室平均库朗数较低时，风口射流唇缘与嘴部近场仍可能积累时间离散误差。若需精确解析回流瞬态热响应或单次呼吸脉冲，应采用当前默认 `0.001 s` 步长上限重算，并同步核对送回风通量与同相位浓度。

末步第二轮 PIMPLE 外迭代的各场终残差均保持较低量级，其中 `Ux = 3.07e-07`、`Uy = 3.03e-08`、`Uz = 1.85e-07`、`CO2 = 9.27e-07`、`h = 2.04e-07`、`p_rgh = 9.87e-07`、`G = 8.82e-05`、`k = 4.34e-07`、`epsilon = 4.57e-08`。末步全局连续性误差为 `3.50e-11`，累计连续性误差为 `-2.30e-05`。

### 回流映射守恒与门底泄压通量

下表汇总了 `0` 至 `180 s` 期间 `ac_supply`、`ac_return` 与 `door_bottom_gap` 的质量流量、通量加权温度与二氧化碳浓度。质量流量沿用 OpenFOAM 惯例，负值表示流入计算域，正值表示流出计算域。

| 时刻 s | 回风温 T_ret °C | 制冷温差 ΔT K | 回风 CO₂ ppm | 送风 CO₂ ppm | 送风流量 kg/s | 回风流量 kg/s | 门缝流量 kg/s |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `28.00` | `-10.00` | `800.00` | `800.00` | `0.000000` | `0.000000` | `0.000000` |
| `29.98` | `25.59` | `-7.59` | `800.03` | `800.03` | `-0.229453` | `+0.223654` | `-0.005767` |
| `60.01` | `23.79` | `-5.79` | `809.76` | `809.76` | `-0.229454` | `+0.225012` | `-0.003067` |
| `119.96` | `22.33` | `-4.33` | `817.05` | `817.06` | `-0.229455` | `+0.226124` | `-0.000147` |
| `175.00` | `21.71` | `-3.71` | `822.69` | `822.71` | `-0.229455` | `+0.226598` | `+0.001155` |
| `179.96` | `21.67` | `-3.67` | `823.29` | `823.30` | `-0.229455` | `+0.226629` | `+0.001182` |

先核对同一行的两列二氧化碳浓度。`29.98 s` 至 `179.96 s` 的记录中，送回风通量加权浓度相差不超过 `0.017 ppm`，说明 `outletMappedUniformInlet` 已将回风组分变化准确传回送风端。再核对旁边的质量流率。在等体积流量 $0.192\text{ m}^3/\text{s}$ 条件下，低温高密度送风流入 `-0.229453` 至 `-0.229455 kg/s` 始终高于较暖低密度回风流出 `+0.223654` 至 `+0.226629 kg/s`。以 `29.98 s` 为例，质量流率比值为 $0.229453 / 0.223654 = 1.0259$，与绝对温比 $\bar{T}_{\text{ret}}/T_{\text{sup}} = 298.74 / 291.15 = 1.0261$ 吻合；至 `179.96 s`，质量流率比降至 $0.229455 / 0.226629 = 1.0125$，同样与绝对温比 $294.82 / 291.15 = 1.0126$ 一致。这直接印证了第 1 节推导的变密度质量通量差关系，即两端质量分数相等时，通过空调的二氧化碳质量流率仍按 $\Delta\dot{m}_{\text{AC}}\,\bar{Y}_{\text{CO}_2,\text{ret}}$ 随密度差产生微量差额。

温度的变化呈现明显的盘管制冷特征。`ac_supply` 始终维持 `18.00 °C` 恒定送风温度，回风温度从 `28.00 °C` 逐渐降至 `21.67 °C`，两端温差绝对值由 `10.00 K` 缩窄至 `3.67 K`，对应显热制冷功率从 `29.98 s` 的约 `1.71 kW` 衰减至末帧的约 `0.84 kW`。

门底缝 `door_bottom_gap` 在三分钟内完成了由补气向泄压的流向反转。前期 `0` 至 `120 s` 全室空气快速降温，平均密度由 `1.1569` 升至 `1.1786 kg/m³`，`29.98 s` 处室内质量蓄积速率 `+0.0116 kg/s` 高于送回风质量流率净差 `+0.00580 kg/s`，因此门底缝向室内补入空气，流量由 `-0.005767` 收敛至 `-0.000147 kg/s`。

后期 `120` 至 `180 s` 降温趋缓，室内质量蓄积速率降至 `+0.00162 kg/s`，低于同期送回风质量流率净差 `+0.00283 kg/s`。门底缝由此反转为向外泄压，末帧流出 `+0.001182 kg/s`，占循环质量流量的 `0.515%`。

在末段 `175.00 s` 至 `179.96 s` 内，取全部开放边界流入质量流率的代数和并计入口部周期变化，区间平均净流入约为 `0.001663 kg/s`。由同一时段的体积平均密度变化计算，$V_{\mathrm{fluid}}\Delta\bar\rho/\Delta t$ 约为 `0.001662 kg/s`，在所列精度下两者仅差约 $10^{-6}\text{ kg/s}$，证实全室瞬态质量守恒闭合。

### 全室降温与无新风二氧化碳累积对照

下表将三维瞬态仿真的全室体积平均气温、体积平均二氧化碳浓度及中轴切片统计值，与初始累积速率 $0.1157\text{ ppm/s}$ 的零新风密闭箱式解析解逐点对照。

| 时刻 s | 零新风解析 CO₂ ppm | 全室体均 CO₂ ppm | 切片均值 CO₂ ppm | 切片峰值 CO₂ ppm | 全室体均气温 °C | 全室平均密度 kg/m³ |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `800.00` | `800.00` | `800.00` | `800.00` | `28.000` | `1.1569` |
| `29.98` | `803.47` | `803.21` | `801.64` | `813.24` | `25.715` | `1.1659` |
| `60.01` | `806.95` | `806.68` | `804.76` | `816.36` | `24.182` | `1.1719` |
| `119.96` | `813.88` | `813.73` | `812.12` | `829.03` | `22.507` | `1.1786` |
| `175.00` | `820.25` | `820.04` | `818.71` | `847.96` | `21.793` | `1.1814` |
| `179.96` | `820.82` | `820.65` | `819.73` | `853.36` | `21.750` | `1.1816` |

在 `14.53 h⁻¹` 内循环送风与 $22.0\ ^\circ\text{C}$ 围护壁面协同冷却下，全室体均气温在三分钟内由 $28.000\ ^\circ\text{C}$ 降至 $21.750\ ^\circ\text{C}$，降幅 `6.250 K`。前 60 秒降温 `3.818 K`，占全过程降幅的 `61.1%`。

`179.96 s` 时全室平均 CO₂ 从 `800.00 ppm` 增至 `820.65 ppm`，平均增速为 `0.1147 ppm/s`。零新风箱式模型给出 `820.82 ppm`，两者仅差 `0.17 ppm`。即使每小时循环的空气体积相当于房间容积的 `14.53` 倍，人员排放仍在累积。

末帧空调送风浓度为 `823.30 ppm`，比全室体积平均值高 `2.65 ppm`。可以把回风口所在的低位区域与上方滞留区分开取样，检查这种差异是否在多个呼吸周期内持续出现。判断室外空气补入量时，应单独统计门缝向室内流入的部分。

## 5. 穿过柜机和人体的切片采样

![时间序列采样、IAQ 分级与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/carbonfly-06-split-ac-recirc-transient/gh_snippet_05_post_iaq_preview.png)

第四与第五阶段采用解耦方式采样切片并评估指标，工作流与 [垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md) 及 [多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md) 一致。

上方泳道由 `Slice X (m)` 取值 `2.80`、范围 `0.2` 至 `3.8` 定义原点，经 `YZ Plane` 与 `Rectangle` 区间 `0 To 4.0` 乘 `0 To 3.0` 生成轮廓，再由 `Mesh Surface` 以 `U = 24`、`V = 20` 划分 `480` 个面心单元。

网格接入 `BF Post Probe Grid`，设 `_name_` 为 `cf_slice`、`_fields_` 为 `CO2`、`T` 与 `U`，与 `solution` 一同连入 `BF Probe Series`。

开启 `Run Post` 后输出全时段序列，经 `List Item` 与 `Frame Index` 选取时刻，末帧对应 `t = 179.96 s`。柜机内 `26` 个与人体内 `7` 个共 `33` 个探针自动置空保留索引，其余 `447` 个有效点全部输出。

下方上支路使用 `BF Load Probe Result`，配合 `CFD Field` 下拉列表、`Arrow Scale` 滑块与 `color_mode_ = 1` 绘制 `CO2`、`T_C` 与 `U` 连续云图。其中 `color_mode_` 支持四种模式，依次为 `0` 原始单元平涂、`1` 共享顶点连续插值、`2` 保留单元中心实测值插值以及 `3` 仅作用于显示颜色的共边邻域平滑滤波。

下支路使用 `BF Carbonfly IAQ Comfort`，`co2_unit_` 设为 `mass_fraction` 以换算 `CO2_ppm`。`IAQ Standard` 默认 `EN 16798-1`，室外基准 `_outdoor_co2_` 设为 `400`。

Gagge (1986) 双节点模型设定 `_rh_ = 50.0`、`_met_ = 1.4`、`_clo_ = 0.5` 与 `_position_ = sitting`，输出 `SET`、`T_skin`、`T_core` 与 `PMV_Gagge`。此处 `_met_ = 1.4` 对应轻度活动代谢水平，高于 `01a` 至 `04` 静坐办公工况的 `1.2`，与上游 `46,667 ppm` 呼气产率设定保持一致。

左侧共享 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`。右侧由 `Stream Filter` 经 `Preview Layer` 与 `IAQ / Comfort Metric` 菜单切换图层后连入 `LB Preview VisualizationSet`。

## 6. 室内降温与 CO₂ 累积

以下四张末帧 $t = 179.96\text{ s}$ 切片图在 $X = 2.80\text{ m}$ 垂直中剖面经 Ladybug Tools 无头导出，使用 `LB Color Range` 索引 `0`、`color_mode_ = 1` 连续平滑着色与右侧独立 3D 色标。左右两处矩形留白分别对应柜机内部 `26` 个置空单元与人体躯干内部 `7` 个置空单元。

### 温度与速度场

![末帧空气温度切片 Ladybug Tools 可视化图](assets/carbonfly-06-split-ac-recirc-transient/field_T.svg)

![末帧速度幅值切片 Ladybug Tools 可视化图](assets/carbonfly-06-split-ac-recirc-transient/field_U.svg)

左侧上部 `ac_supply` 位于 $z \in [1.4, 1.9]\text{ m}$，以 $+0.80\text{ m/s}$ 送出的 $18.0\ ^\circ\text{C}$ 冷射流在负浮力作用下向下弯曲。射流穿越 $2.50\text{ m}$ 后以约 `0.55` 至 `0.70 m/s` 风速与 `19.5` 至 `20.5 °C` 气温抵达人体前胸与下肢。

气流随后沿地板向南回流，在下部 `ac_return` 即 $z \in [0.1, 0.6]\text{ m}$ 边缘受抽吸加速，达到截面峰值风速 `1.2376 m/s`。

柜机顶面 $z = 2.0\text{ m}$ 以上空间未受射流扰动，维持风速低于 `0.10 m/s`、气温 `22.5` 至 `23.2 °C` 的热分层区。人体背部 $34.4\ ^\circ\text{C}$ 体表在北侧形成最高 `24.03 °C` 的暖尾流。末帧均温 `21.35 °C`，范围 `18.01` 至 `24.03 °C`；均速 `0.1998 m/s`，范围 `0.0046` 至 `1.2376 m/s`。

### 二氧化碳与标准有效温度场

![末帧二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-06-split-ac-recirc-transient/field_CO2.svg)

![末帧 Gagge 双节点标准有效温度切片 Ladybug Tools 可视化图](assets/carbonfly-06-split-ac-recirc-transient/field_SET.svg)

受正面冷射流压制，呼出的二氧化碳未垂直攀升至天花板，而是被卷入人体背风侧与北墙间的回流涡区，在身后下方形成峰值 `853.4 ppm` 的富集带，再随贴地回风被抽入 `ac_return`。

经 `outletMappedUniformInlet` 映射后，`ac_supply` 送风浓度升至 `823.3 ppm`。整个 $z < 2.0\text{ m}$ 下中层循环区介于 `818` 至 `835 ppm`，上方滞留层为 `804.4` 至 `812 ppm`，全截面均值 `819.7 ppm`，95 分位 `841.8 ppm`。

在 `1.4 met`、`0.5 clo` 与 `50%` 相对湿度的坐姿条件下，全截面 `SET` 均值 `20.76 °C`，`PMV_Gagge` 均值 `-0.36`，平均皮肤温度 `32.72 °C`，平均核心温度 `36.88 °C`。

冷射流主轴及人体前胸走廊受 `18.0` 至 `20.0 °C` 与 `0.55` 至 `0.80 m/s` 叠加影响，局部 `SET` 降至 **`15.15 °C`**，对应 `PMV_Gagge = -0.92`。背部暖尾流与上部静风层为 `21.5` 至 `23.67 °C`，`PMV_Gagge` 最高 `+0.15`，空间极差达 `8.52 K`。

### 末帧截面统计与七套标准分级

下表列出末帧 `447` 个有效流体采样点的核心统计量。

| 末帧截面统计指标, 447 个有效点 | 最小值 | 均值 | 95 分位或峰值 |
| :--- | :---: | :---: | :---: |
| 空气温度 `T_C` °C | `18.01` | `21.35` | `24.03` |
| 速度幅值 `U` m/s | `0.0046` | `0.1998` | `1.2376` |
| 二氧化碳浓度 `CO2_ppm` ppm | `804.4` | `819.7` | `853.4`, p95 `841.8` |
| 标准有效温度 `SET` °C | `15.15` | `20.76` | `23.67` |
| Gagge 热感觉指标 `PMV_Gagge` | `-0.92` | `-0.36` | `+0.15` |
| 皮肤温度 `T_skin` °C | `29.61` | `32.72` | `33.73` |
| 核心温度 `T_core` °C | `36.85` | `36.88` | `36.88` |

在 `BF Carbonfly IAQ Comfort` 全部七套国际标准下，开启空调三分钟时 `EN 16798-1` 一类、`LEHB`、`SS 554`、`UBA`、`DOSH` 与 `NBR` 的达标占比均为 `100.0%`。香港 `HK EPD` 标准以 `800 ppm` 作为 Excellent 上限，因截面最低浓度已达 `804.4 ppm`，全室 `100.0%` 转入 Good 等级。

| 国际标准 | 优良与达标等级占比 | 关注与超标等级占比 |
| :--- | :---: | :---: |
| `EN 16798-1` 欧盟 | Category I `100.0%` | II/III/IV 合计 `0.0%` |
| `LEHB` 日本 | Acceptable `100.0%` | Unacceptable `0.0%` |
| `SS 554` 新加坡 | Acceptable `100.0%` | Unacceptable `0.0%` |
| `HK EPD` 中国香港 | Excellent `0.0%`, Good `100.0%` | Unacceptable `0.0%` |
| `UBA` 德国 | Hygienically safe `100.0%` | Conspicuous/Unacceptable `0.0%` |
| `DOSH` 马来西亚 | Acceptable `100.0%` | Unacceptable `0.0%` |
| `NBR` 巴西 | Acceptable `100.0%` | Unacceptable `0.0%` |

> [!NOTE]
> 本算例对计算条件作了三项简化假设。第一，送风口施加恒定送风温度 $18.0\ ^\circ\text{C}$ 与水平速度 $+0.8\text{ m/s}$，未考虑变频调节与导风百叶俯仰变化。第二，嘴部采用十倍面积放大 `mouth_scale = 10.0` 与对称正弦呼吸波形，以适配 $0.28\text{ m}$ 背景网格尺度。第三，Gagge 双节点舒适评估采用固定相对湿度 `50%`，未计入蒸发器凝结除湿引起的室内绝对含湿量下降。

## 参考文献

- Huang, Q., et al. (2026). *Carbonfly: An integrated indoor CFD simulation tool for CO₂ dispersion and thermal comfort in Grasshopper/OpenFOAM*. SoftwareX, RWTH Aachen University (E3D). Repository [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Persily, A., & De Jonge, L. (2017). *Carbon dioxide generation rates for building occupants*. Indoor Air, 27(5), 868–879.
- Du Bois, D., & Du Bois, E. F. (1916). *A formula to estimate the approximate surface area if height and weight be known*. Archives of Internal Medicine, 17(6), 863–871.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings*.

## 相关页面

- [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)
- [落地扇等温等浓度回流](Case-Carbonfly-09-Fan-Recirc-Transient.md)
- [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

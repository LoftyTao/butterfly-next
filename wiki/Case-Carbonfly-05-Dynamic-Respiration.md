# 周期性正弦动态呼吸瞬态仿真

在室内空气品质评估与近场暴露分析中，恒定呼出射流假设可以反映宏观二氧化碳排放率，但无法描述呼气与吸气交替产生的脉冲云团、热羽流卷吸相位滞后与边界流量脉动。相较于恒定呼气设定，如[机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)所示，在低换气率与弱背景风速下引入周期性正弦呼吸能够直接再现呼吸微环境中的瞬时峰值浓度与向上排风节律。

本文围绕 Grasshopper 案例 [`examples/grasshopper/carbonfly/05_dynamic_respiration.gh`](../examples/grasshopper/carbonfly/05_dynamic_respiration.gh) 展开。

该算例对齐亚琛工业大学 E3D 研究所开源项目 `RWTH-E3D/carbonfly` 的动态呼吸配置，机构全称为 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building。代谢参数参考 Persily & De Jonge (2017)。全文沿画布顺序记录几何搭建、正弦呼吸设置、网格质量、120 秒瞬态求解、末周期脉冲演化以及 IAQ 与 Gagge 热舒适评估。

## 1. 物理问题与控制方程

### 计算域与正弦呼吸人体

计算域长 $L_x = 4.0\text{ m}$、宽 $L_y = 4.0\text{ m}$、高 $L_z = 3.0\text{ m}$，包络容积为 $48.00\text{ m}^3$。天花板 $z = 3.0\text{ m}$ 处设有两处边长 $0.60\text{ m}$ 的正方形风口，单口面积 $0.36\text{ m}^2$。送风口位于 $x \in [2.0, 2.6]\text{ m}$ 与 $y \in [0.667, 1.267]\text{ m}$，速度为 $(0, 0, -0.05)\text{ m/s}$，温度 $20.0\ ^\circ\text{C}$，二氧化碳 $400\text{ ppm}$。回风口位于 $x \in [2.0, 2.6]\text{ m}$ 与 $y \in [2.667, 3.267]\text{ m}$，施加零表压 $p _ {\text{rgh}} = 0\text{ Pa}$。六面围护壁面均设为 $22.0\ ^\circ\text{C}$ 恒温无滑移，热辐射发射率 $0.98$。

房间偏北侧布置一名面向南侧 $-Y$ 的坐姿 LOD0 人体。脚部基点位于 $(2.35, 2.80, 0.20)\text{ m}$，肩宽 $W = 0.40\text{ m}$，胸厚 $D = 0.5W = 0.20\text{ m}$，总高 $H = 1.055\text{ m}$，占据 $z \in [0.20, 1.255]\text{ m}$。体表恒温 $34.4\ ^\circ\text{C}$，扣除固体体积 $0.0844\text{ m}^3$ 后净流体容积为 $V = 47.9156\text{ m}^3$。

嘴部中心距头顶 $0.17\text{ m}$，位于 $(2.35, 2.70, 1.085)\text{ m}$。参考 Persily & De Jonge (2017)，21 至 30 岁成年男性在 $1.4\text{ met}$ 轻度活动下的二氧化碳产率为 $\dot{V} _ {\text{CO}_2} = 0.0056\text{ L/s} = 5.6 \times 10^{-6}\text{ m}^3/\text{s}$。配以分钟通气量 $\dot{V} _ E = 7.2\text{ L/min} = 0.12\text{ L/s} = 1.2 \times 10^{-4}\text{ m}^3/\text{s}$，换算得呼出二氧化碳体积分数为 $5.6 \times 10^{-6} / (1.2 \times 10^{-4}) = 0.046667$，即 $46{,}667\text{ ppm}$。体表恒温 $34.4\ ^\circ\text{C}$ 与呼气温度 $36.9\ ^\circ\text{C}$ 沿用 `RWTH-E3D/carbonfly` 动态呼吸基准设定，分别对应清醒坐姿人体在约 $22\ ^\circ\text{C}$ 室内近热中性环境下的典型平衡皮肤温度与核心呼出气流温度。呼吸频率设为 $f _ {\text{bpm}} = 12.0\text{ bpm}$，即 $f = 0.20\text{ Hz}$，单周期 $T = 5.0\text{ s}$。初始全场静止，室温 $22.0\ ^\circ\text{C}$ 即 $295.15\text{ K}$，初始二氧化碳 $800\text{ ppm}$。

### 瞬态多组分与正弦边界方程

OpenFOAM v13 的 `multicomponentFluid` 求解器求解干空气与二氧化碳二元理想气体方程组，联立 RNG $k\text{-}\varepsilon$ 湍流闭合与 P1 入射辐射强度 $G$。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \boldsymbol{\tau}_{\text{eff}}$$

$$\frac{\partial (\rho Y_{\text{CO2}})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO2}}) = \nabla \cdot \left[\left(\rho D_{\text{CO2}} + \frac{\mu_t}{\text{Sc}_t}\right)\nabla Y_{\text{CO2}}\right]$$

按 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与 $M _ {\text{CO2}} = 44.01\text{ g/mol}$ 换算，送风 $400\text{ ppm}$ 对应质量分数 $6.0765 \times 10^{-4}$，初始 $800\text{ ppm}$ 对应 $1.21504 \times 10^{-3}$，呼气 $46{,}667\text{ ppm}$ 对应 $6.9229 \times 10^{-2}$。

嘴部边界 `occupant_1_mouth` 采用 OpenFOAM v13 原生零编译 `flowRateInletVelocity` 配合 `sine` 函数驱动体积流量。振幅取 $\dot{V} _ {\text{peak}} = \pi \dot{V} _ E = 3.770 \times 10^{-4}\text{ m}^3/\text{s}$。

$$\dot{V}_{\text{mouth}}(t) = \pi \dot{V}_E \sin(2\pi f t) = 3.770 \times 10^{-4} \sin(0.4\pi t)\ \text{m}^3/\text{s}$$

> [!NOTE]
> 在 $5.0\text{ s}$ 呼吸周期内，前半周期 $t \in (0, 2.5)\text{ s}$ 为呼气相， $\dot{V} _ {\text{mouth}} > 0$，流体沿 $-Y$ 喷入室内，整周期平均流量恰好等于 $\dot{V} _ E = 7.2\text{ L/min}$。后半周期 $t \in (2.5, 5.0)\text{ s}$ 为吸气相， $\dot{V} _ {\text{mouth}} < 0$，空气沿 $+Y$ 吸入嘴部。`CO2` 与 `T` 采用 `inletOutlet` 边界，呼气时施加 $46{,}667\text{ ppm}$ 与 $36.9\ ^\circ\text{C}$，吸气时自动切换为零梯度。

### 单区混合箱式基准

送风流量为 $\dot{V} _ {\text{sup}} = 0.36 \times 0.05 = 0.018\text{ m}^3/\text{s}$，换气次数 $\text{ACH} = 3600 \dot{V} _ {\text{sup}} / V = 1.352\text{ h}^{-1}$，名义时间常数 $\tau = V / \dot{V} _ {\text{sup}} = 2{,}662\text{ s}$。计入吸气半周期抽吸背景浓度带来的净源项 $\dot{V} _ E (C _ {\text{exh}} - C(t))$ 后，等效时间常数为 $\tau _ {\text{eff}} = V / (\dot{V} _ {\text{sup}} + \dot{V} _ E) = 2{,}644\text{ s}$。长期平衡浓度为 $C _ \infty = (\dot{V} _ {\text{sup}} C _ {\text{sup}} + \dot{V} _ E C _ {\text{exh}}) / (\dot{V} _ {\text{sup}} + \dot{V} _ E) = 706.40\text{ ppm}$。

$$C(t) = C_\infty + (C_0 - C_\infty)\exp\left(-\frac{t}{\tau_{\text{eff}}}\right)$$

由此推算 $t = 120\text{ s}$ 处单区理想混合浓度为 $795.85\text{ ppm}$。

## 2. Grasshopper 建模与边界配置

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

活动等级 `_activity_` 设为 `heavy`。通气量滑块 `Breath (L/min)` 默认 `7.2`，范围 `4.0` 至 `20.0`。放大系数 `_mouth_scale_` 设为 `10.0`，将嘴部等比放大至 $0.0612\text{ m} \times 0.0408\text{ m}$、面积 $0.0025\text{ m}^2$。在 `BF Carbonfly Manikin` 中，`_activity_` 仅控制未缩放的基准嘴部面积（`heavy` 对应 $2.5 \times 10^{-4}\text{ m}^2$），呼气流量由 `_breath_rate_` 独立指定。此处借用 `heavy` 较大基准口面积以利于 `0.28 m` 背景网格可靠捕捉嘴部补丁，同时保持 $7.2\text{ L/min}$ 常规呼吸通气量。对应的周期平均呼气速度为 $0.0480\text{ m/s}$，正弦峰值风速为 $\pi U _ {\text{avg}} = 0.1508\text{ m/s}$。体表温度 `_body_temp_c_` 为 `34.4`，呼气温度 `_exhale_temp_c_` 为 `36.9`，呼气浓度 `_exhale_co2_` 为 `46667`，体重 `_weight_kg_` 为 `75.0`。

开关 `Sinusoidal Breath` 接入 `_transient_` 并设为 `True`。滑块 `Freq (bpm)` 接入 `_breath_bpm_`，默认 `12.0`，范围 `6.0` 至 `24.0`。组件自动输出 9 面躯干补丁与 1 个嘴部补丁，躯干总面积 $1.4235\text{ m}^2$，加密等级 `(2, 3)`，嘴部加密等级 `(4, 5)`。Du Bois & Du Bois (1916) 体表面积为 $\text{BSA} = 0.007184 \times 105.5^{0.725} \times 75.0^{0.425} = 1.3186\text{ m}^2$。右侧 `Merge` 汇总全部 `18` 个边界面送往下游。

| 动态呼吸人体几何与生理指标 | 计算值 |
| :--- | :---: |
| 躯干水密面板数量 | `9` |
| 躯干几何总表面积 | `1.4235 m²` |
| Du Bois 体表面积 BSA | `1.3186 m²` |
| 缩放后嘴部补丁尺寸 | `0.0612 m × 0.0408 m` |
| 缩放后嘴部补丁面积 | `0.0025 m²` |
| 嘴部中心世界坐标 | `(2.350, 2.700, 1.085) m` |
| 呼气周期平均风速 | `0.0480 m/s` |
| 正弦峰值体积流量 | `3.770e-04 m³/s` |
| 正弦峰值呼气风速 | `0.1508 m/s` |
| 正弦呼吸频率与周期 | `0.20 Hz`，`5.0 s` |
| 呼气 CO₂ 质量分数 | `0.069229` |

### 轴测边界与中剖面拓扑

下方两张 Ladybug Tools 无头导出图分别展示三维轴测边界着色与过人体中轴 $X = 2.35\text{ m}$ 的 `YZ` 剖面拓扑。轴测图中东墙与南墙以线框显示，标出蓝色送风口、红色回风口、橙色 9 面躯干与翠绿色正弦呼吸嘴部。剖面图展示了房间 $4.0\text{ m} \times 3.0\text{ m}$ 轮廓、风口投影、人体离地高度 $0.20\text{ m}$、躯干高度 $1.055\text{ m}$ 及 $Z = 1.085\text{ m}$ 处的 `12 bpm` 呼吸边界。

![房间、顶送回风与正弦动态呼吸人体三维轴测边界着色图](assets/carbonfly-05-dynamic-respiration/geom_bc_iso.svg)

![过人体中轴垂直剖面尺寸与正弦呼吸拓扑示意图](assets/carbonfly-05-dynamic-respiration/geom_section_yz.svg)

## 3. 计算网格与高时间分辨率瞬态配置

![自动网格、模型组装与 Carbonfly 瞬态属性配置 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_03_mesh_model_cfprops.png)

### 背景网格与时间步设定

`BF Auto Mesh` 接收上游 `Mesh Envelope` 至 `_domain`，`cell_size_` 设为 `0.28`，`Construct Point` `0.597, 1.5, 1.5` 接入 `loc_in_mesh_`。该内部锚点沿用上游 `RWTH-E3D/carbonfly` 示例坐标，处于房间偏西侧开阔空气区，既避开围护墙体与人体实体边界，又错开 `0.28 m` 均匀网格的整数倍网格面交线，防止建网域判定出现歧义。组件在外围预留两层缓冲单元，生成 `19 × 19 × 15` 六面体背景域。`block_mesh` 与 `loc_in_mesh` 接入 `BF SnappyHexMesh Settings`，`_n_procs_` 设为 `4`。

`BF Model` 接收拍平的 `All Faces` 与 `mesh_settings_`，设 `_study_type_` 为 `indoor`、`_name_` 为 `05_dynamic_respiration`，并接入 `BF Carbonfly Properties`。属性面板将 `_sim_mode_` 设为 `transient`，初始 `_amb_co2_ppm_` 设为 `800.0`，`_amb_temp_c_` 设为 `22.0`。

`P1 Radiation` 设为 `True`，`_turbulence_` 为 `RNGkEpsilon`。`End Time` 滑块设为 `120` 秒，初始步长 `_delta_t_` 设为 `0.02`，写盘间隔 `_write_int_` 设为 `1`。每秒写盘 1 帧，每个 $5.0\text{ s}$ 呼吸周期内包含 5 个离散相位。`BF Model` 同时连入 `BF Visualize by BC` 供视口预检。

### 贴体网格形态与质量指标

ParaView 无头渲染以 `Surface With Edges` 平行投影模式输出 $X = 2.35\text{ m}$ 剖面全图与人体头胸局部放大图。室内核心保持均匀背景单元，顶部风口处形成 `(2, 3)` 加密区。人体躯干周侧呈平滑过渡，面部前缘继续细分至嘴部的 `(4, 5)` 高阶加密层，完整分辨高度仅 $0.0408\text{ m}$ 的呼吸开孔。

![过人体中轴全室计算网格 ParaView 无头渲染图](assets/carbonfly-05-dynamic-respiration/mesh_full.png)

![简化人体头部与嘴部高阶加密区局部放大 ParaView 无头渲染图](assets/carbonfly-05-dynamic-respiration/mesh_zoom.png)

`checkMesh` 检查零失败。网格总计 `25,270` 单元，六面体占 `88.8%`。流体域总容积 `47.9156 m³` 与净流体容积解析值一致，`occupant_1_mouth` 保留 `4` 个有效网格面。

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

## 4. 模型校验、求解收敛与正弦相位分析

![模型校验、WSL2 Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_04_validate_and_run_cf.png)

### 瞬态求解与宏观稀释对照

第三阶段连接 `BF Validate Model`、`BF Run Carbonfly`、`BF Check Mesh` 与 `BF Load Mesh`。默认仅开启 `Validate`。依次将 `Write Case` 与 `Run Solver` 置为 `True` 后执行建网、四核并行分解与 `0` 至 `120 s` 求解。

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

在 $\text{ACH} = 1.352\text{ h}^{-1}$ 下，全室体均二氧化碳浓度两分钟内由 `800.0 ppm` 降至 `792.7 ppm`，低于箱式基准 `3.2 ppm`。人体正上方对应天花板回风口，上升热羽流直接将部分暖呼气卷吸排走，减少向背景区的扩散。因送风冷量较小，即 `-0.05 m/s` 与温差 $2.0\text{ K}$， $34.4\ ^\circ\text{C}$ 人体散热使体均气温从 `22.000 °C` 升至 `22.117 °C`。

### 末呼吸周期相位波形与脉冲爬升

下表记录最后一个完整周期 $t = 115.02$ 至 $119.97\text{ s}$ 内的边界响应与头顶 `Y = 2.750 m` 轴线浓度变化。负号表示流入室内，正号表示流出。

| 时刻 s | 嘴部均速 Uy m/s | 嘴部通量 kg/s | 回风通量 kg/s | 净质量差 % | 头顶 1.425 m CO₂ ppm | 头顶 1.725 m CO₂ ppm | 全室体均 CO₂ ppm |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `115.02` | `-0.0042` | `-1.28e-05` | `0.021503` | `0.627%` | `1761.9` | `2096.2` | `792.94` |
| `116.00` | `-0.1366` | `-4.13e-04` | `0.021902` | `0.610%` | `1206.2` | `1417.6` | `793.01` |
| `117.00` | `-0.0838` | `-2.53e-04` | `0.021729` | `0.551%` | `2078.8` | `1077.5` | `793.16` |
| `117.98` | `+0.0810` | `+2.49e-04` | `0.021231` | `0.578%` | `6341.1` | `1204.2` | `793.04` |
| `118.98` | `+0.1374` | `+4.23e-04` | `0.021057` | `0.577%` | `4004.0` | `2367.0` | `792.87` |
| `119.97` | `+0.0055` | `+1.70e-05` | `0.021437` | `0.456%` | `1944.0` | `2103.8` | `792.70` |

`115.02 s` 位于由吸转呼过零点附近，`Uy` 为 `-0.0042 m/s`。`116.00 s` 即相位 $72.1^\circ$ 接近呼气峰值，速度为 `-0.1366 m/s`，流入 `4.127e-04 kg/s`。`117.00 s` 为呼气衰减段，`-0.0838 m/s`。`117.98 s` 转为吸气，`+0.0810 m/s`。`118.98 s` 即相位 $286.9^\circ$ 接近吸气峰值，以 `+0.1374 m/s` 抽吸 `4.233e-04 kg/s`。`119.97 s` 回到过零点 `+0.0055 m/s`。

送风口质量流入恒为 `0.021357 kg/s`。呼气峰 `116.00 s` 时回风口流出升至 `0.021902 kg/s`，吸气峰 `118.98 s` 时回落至 `0.021057 kg/s`。周期内净质量差保持 `+9.74e-05` 至 `+1.34e-04 kg/s`，占比 `0.456%` 至 `0.627%`，对应室内升温导致的理想气体热膨胀效应。全室体均浓度在呼气期由 `792.94 ppm` 升至 `117.00 s` 的 `793.16 ppm`，再随吸气与新风稀释降至 `792.70 ppm`。

头顶轴线存在约 `1.5` 至 `2.0 s` 的对流相位滞后。`36.9 °C` 呼气自 $Z = 1.085\text{ m}$ 射出后被 `34.4 °C` 胸前热边界层卷吸向上，边界层速度约 `0.20` 至 `0.30 m/s`。`116.00 s` 呼气峰值时，头顶 $Z = 1.425\text{ m}$ 处于波谷 `1,206.2 ppm`。

两秒后 `117.98 s`，该周期脉冲气团扫过 `(2.35, 2.750, 1.425) m`，局部浓度升至 **`6,341.1 ppm`**，为波谷值的 `5.26` 倍。同时气温升至 `25.34 °C`，`SET` 升至 `24.92 °C`。

脉冲以约 `0.22 m/s` 速率上移，在 `118.98 s` 到达 $Z = 1.575\text{ m}$ 处 `3,031.5 ppm` 与 $Z = 1.725\text{ m}$ 处 `2,367.0 ppm`。在 `119.97 s` 到达 $Z = 1.725$ 至 `1.875 m`，分别为 `2,103.8 ppm` 与 `1,956.6 ppm`，与五秒前 `115.02 s` 的 `2,096.2 ppm` 与 `2,029.1 ppm` 基本重合。

## 5. 解耦时序采样、IAQ 分级与热舒适预览

![时间序列采样、七国 IAQ 分级与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/carbonfly-05-dynamic-respiration/gh_snippet_05_post_iaq_preview.png)

后处理无需重算流场。上方泳道由滑块 `Slice X (m)` 控制坐标，默认 `2.35`，范围 `0.2` 至 `3.8`。通过 `Construct Point`、`YZ Plane`、`Rectangle` 的 `0 To 4.0` 与 `0 To 3.0` 尺寸、`Boundary Surfaces` 及 `Mesh Surface` 生成 `U = 24`、`V = 20` 共 `480` 个单元。

网格接入 `BF Post Probe Grid`，`_name_` 设为 `cf_slice`，`_fields_` 为 `CO2`、`T` 与 `U`。连同 `solution` 接入 `BF Probe Series`，开启 `Run Post` 输出全部时刻序列，再由 `List Item` 与 `Frame Index` 回放各相位。落入人体内的 `7` 个面心自动置空并保留索引，输出 `473` 个有效流体点。

下方泳道共享左下角 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`。上支路接入 `BF Load Probe Result`，由 `CFD Field` 在 `CO2`、`T_C` 与 `U` 间切换，配合 `Arrow Scale` 与 `color_mode_ = 1`。其中 `color_mode_` 提供四种着色模式，分别为 `0` 原始单元平涂、`1` 共享顶点连续插值、`2` 保留单元中心实测值插值以及 `3` 仅作用于显示颜色的共边邻域平滑滤波。

下支路接入 `BF Carbonfly IAQ Comfort`，设 `co2_unit_ = mass_fraction` 与 `_outdoor_co2_ = 400`，按 `IAQ Standard` 默认 `EN 16798-1` 评估七套标准。

热舒适采用 Gagge (1986) 双节点模型，参数为 `_rh_ = 50.0`、`_met_ = 1.4`、`_clo_ = 0.5` 与 `_position_ = sitting`。此处代谢率 `_met_ = 1.4` 高于前序 `01a` 至 `04` 算例静坐办公采用的 `1.2`，对应轻度室内活动水平，并与上游 Persily & De Jonge (2017) 表格中 $0.0056\text{ L/s}$ 产率及 $46{,}667\text{ ppm}$ 呼气浓度的代谢口径保持一致。右侧 `Stream Filter` 在边界、物理场与 IAQ 舒适度三类图层间切换并送入 `LB Preview VisualizationSet`。

## 6. 呼吸脉冲云团与流场热舒适解读

### 脉冲峰值帧与周期末帧对比

下方两张二氧化碳切片分别取自呼气脉冲峰帧 $t = 117.98\text{ s}$ 与周期末帧 $t = 119.97\text{ s}$。图件均位于 $X = 2.35\text{ m}$ 剖面，使用 `LB Color Range` 索引 `0`、`color_mode_ = 1` 与统一色标 `400` 至 `2,400 ppm`，人体内 `7` 点留白。

![呼气脉冲云团峰值时刻二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-05-dynamic-respiration/field_CO2_exhale.svg)

![周期末帧二氧化碳浓度切片 Ladybug Tools 可视化图](assets/carbonfly-05-dynamic-respiration/field_CO2_end.svg)

在 $t = 117.98\text{ s}$ 帧中，高浓度云团聚集于头顶 `(2.35, 2.750, 1.425) m` 处，峰值 `6,341.1 ppm`，截面均值 `800.8 ppm`。两秒后的 $t = 119.97\text{ s}$ 帧中，云团升至 `Z = 1.725 m` 附近，峰值降至 `2,103.8 ppm`，截面均值 `795.8 ppm`。两帧左上角均存在源自送风口的低浓度冷舌，最低浓度为 `400.2` 至 `400.6 ppm`，斜向南墙下沉。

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
> 本算例的计算假设如下。呼吸边界采用理想对称正弦波刻画 `12 bpm` 周期，不含真实呼气略长于吸气及末段停顿的非对称波形。`BF Carbonfly Manikin` 将嘴部放大十倍即 `mouth_scale = 10.0` 以匹配 `0.28 m` 背景网格，这降低了出口初始射流动量与水平穿透距离，使呼气气团在面部附近即被胸前热羽流向上卷吸。双人体不同生理状态的热舒适分析见[双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)，室内循环设备耦合工况见[分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)与[落地扇等温等浓度回流](Case-Carbonfly-09-Fan-Recirc-Transient.md)。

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

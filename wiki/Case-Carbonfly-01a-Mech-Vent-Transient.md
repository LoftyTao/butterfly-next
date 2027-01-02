# 机械通风混合室瞬态求解

房间初始 CO₂ 浓度为 `1,000 ppm`，顶棚开始送入 `400 ppm` 的新风。若送入的空气恰好相当于一个房间的容积，原有空气还剩多少？在充分混合的房间里，排出的空气中也含有刚刚送入的新风。即使房间里没有新的排放，浓度也只能逐渐接近送风值。

本文以 Grasshopper 案例 [`examples/grasshopper/carbonfly/01a_simple_mech_vent_transient.gh`](../examples/grasshopper/carbonfly/01a_simple_mech_vent_transient.gh) 为对象。该算例对应亚琛工业大学能源效率与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D) 开源项目 `RWTH-E3D/carbonfly` 的机械通风混合室基准。

在画布中，送风口面积和速度决定送风量，房间与中央热体的体积差决定可供空气流动的空间。先由这两组输入估算稀释时间，再观察冷射流下沉、热羽流上升时，中央剖面与全室平均浓度的变化。长期平衡值可与[同一房间的稳态计算](Case-Carbonfly-01b-Mech-Vent-Steady.md)对照。

## 1. 无排放房间的浓度衰减

### 1.1 几何尺度与边界设定

计算房间为边长 $L = W = H = 3.0\text{ m}$ 的立方体空间，占据 $x, y, z \in [0, 3.0]\text{ m}$。房间中央悬挂一座边长 $0.9\text{ m}$ 的等温发热体，覆盖 $[1.05, 1.95]^3\text{ m}$。扣除固体体积后，室内流体有效容积为 $V _ {\text{fluid}} = 3.0^3 - 0.9^3 = 26.271\text{ m}^3$。

天花板平面 $z = 3.0\text{ m}$ 开设两处 $0.6\text{ m} \times 0.6\text{ m}$ 的方形风口，单口面积 $A = 0.36\text{ m}^2$。送风口位于 $x \in [1.5, 2.1]\text{ m}$、 $y \in [0.3, 0.9]\text{ m}$，垂直向下送出速度 $\mathbf{u} _ {\text{in}} = (0, 0, -0.5)\text{ m/s}$ 的室外新风。送风温度 $T _ {\text{in}} = 10.0\thinspace^\circ\text{C}$，即 $283.15\text{ K}$，二氧化碳体积分数为 $400\text{ ppm}$。回风口位于 $x \in [1.5, 2.1]\text{ m}$、 $y \in [1.8, 2.4]\text{ m}$，设为零表压自由排风。

地板、四面侧墙与开洞天花板共六个外围壁面均为等温无滑移边界，壁温 $T _ {\text{wall}} = 22.0\thinspace^\circ\text{C}$，即 $295.15\text{ K}$。中央热体表面保持 $T _ {\text{body}} = 31.85\thinspace^\circ\text{C}$，即 $305.0\text{ K}$。初始时刻 $t = 0\text{ s}$ 全室空气静止，初始室温 $T_0 = 26.85\thinspace^\circ\text{C}$，即 $300.0\text{ K}$，初始二氧化碳浓度为 $C_0 = 1000\text{ ppm}$。热体温度 $31.85\thinspace^\circ\text{C}$ 与初始室温 $26.85\thinspace^\circ\text{C}$ 均源自上游 `RWTH-E3D/carbonfly` 示例直接采用整开尔文数值 $305.0\text{ K}$ 与 $300.0\text{ K}$ 的基准设定。全部壁面的红外发射率均为 $0.98$。

### 1.2 多组分控制方程与非等温稀释基准

底层 OpenFOAM Foundation v13 `multicomponentFluid` 求解器将室内空气建模为干空气与二氧化碳的二元理想气体混合物，热物性参考绝对压力采用 Carbonfly 默认工程基准 $p _ {\text{ref}} = 100{,}000\text{ Pa}$，区别于海平面标准大气压 $101{,}325\text{ Pa}$。干空气摩尔质量取 $M _ {\text{air}} = 28.9647\text{ kg/kmol}$，定压比热容 $c _ {p,\text{air}} = 1005\text{ J/(kg K)}$；二氧化碳摩尔质量取 $M _ {\text{CO} _ 2} = 44.01\text{ kg/kmol}$，定压比热容 $c _ {p,\text{CO} _ 2} = 844\text{ J/(kg K)}$，两组分动力黏度均按 Sutherland 公式随温度更新。在可压缩浮力框架下，求解器联立求解连续性方程、采用 RNG $k\text{-}\varepsilon$ 封闭的雷诺平均动量方程、显焓与动能耦合能量方程、二氧化碳质量分数 $Y _ {\text{CO} _ 2}$ 输运方程、二元理想气体混合物状态方程以及 P1 入射辐射 $G$ 输运方程。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\frac{\partial (\rho h)}{\partial t} + \nabla \cdot (\rho \mathbf{u} h) + \frac{\partial (\rho K)}{\partial t} + \nabla \cdot (\rho \mathbf{u} K) - \frac{\partial p}{\partial t} = \nabla \cdot \left[\left(\alpha + \frac{\mu_t}{Pr_t}\right)\nabla h\right] + \rho \mathbf{u} \cdot \mathbf{g} + S_{\text{rad}}$$

$$\frac{\partial (\rho Y_{\text{CO}_2})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{Sc_t}\right)\nabla Y_{\text{CO}_2}\right]$$

$$\rho = \frac{p}{R_u T \left(Y_{\text{CO}_2}/M_{\text{CO}_2} + (1 - Y_{\text{CO}_2})/M_{\text{air}}\right)}$$

$$-\nabla \cdot \left(\frac{1}{3\kappa}\nabla G\right) = \kappa (4\sigma T^4 - G), \qquad S_{\text{rad}} = \kappa (G - 4\sigma T^4)$$

式中 $p _ {\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$ 为扣除静水压头后的修正压力，重力加速度 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$，通用气体常数 $R_u = 8314.46\text{ J/(kmol K)}$，Stefan-Boltzmann 常数 $\sigma = 5.67037 \times 10^{-8}\text{ W/(m}^2\text{ K}^4\text{)}$。能量方程中 $h$ 为显焓，$K = \frac{1}{2}\lvert\mathbf{u}\rvert^2$ 为比动能，两者之和构成总焓。热扩散项中的层流热扩散率 $\alpha = \lambda / c_p$ 与湍流热扩散率 $\alpha_t = \mu_t / Pr_t$ 均采用质量基动态扩散率量纲 $\text{kg/(m}\cdot\text{s)}$，与 OpenFOAM 可压缩 `alphat` 场量纲一致，且 `nonUnityLewisEddyDiffusivity` 模型在求解热通量时一并计入组分互扩散焓通量。组分方程中有效质量扩散率 $\rho D _ {\text{CO} _ 2} + \mu_t / Sc_t$ 同样具有 $\text{kg/(m}\cdot\text{s)}$ 量纲，湍流施密特数取 $Sc_t = 0.7$，湍流普朗特数取 $Pr_t = 0.85$。P1 辐射模块沿用 Carbonfly 默认简化参数，将壁面 Marshak 发射率设为 $0.98$ 并将介质吸收系数 $\kappa$ 设为 $0.98\text{ m}^{-1}$，用于室内壁面灰体辐射换热近似并保持辐射源项耦合稳定，并不代表室温干燥洁净空气的真实红外吸收系数。

求解器内部直接输运二氧化碳质量分数 $Y _ {\text{CO} _ 2}$，送风 $400\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{in}} = 6.0765 \times 10^{-4}$，室内初始 $1{,}000\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,0} = 1.5186 \times 10^{-3}$。后处理阶段按摩尔质量加权换算为体积分数浓度，单位 $\text{ppmv}$。

$$C_{\text{ppm}} = \frac{Y_{\text{CO}_2} / M_{\text{CO}_2}}{Y_{\text{CO}_2} / M_{\text{CO}_2} + (1 - Y_{\text{CO}_2}) / M_{\text{air}}} \times 10^6$$

送风名义体积流量为 $Q _ {\text{in}} = A \lvert\mathbf{u} _ {\text{in}}\rvert = 0.36 \times 0.5 = 0.18\text{ m}^3/\text{s}$，名义体积换气频率 $n _ {\text{vol}} = Q _ {\text{in}} / V _ {\text{fluid}} = 6.8517 \times 10^{-3}\text{ s}^{-1}$，约合 $24.67\text{ h}^{-1}$，名义时间常数 $\tau_n = 1/n _ {\text{vol}} = 145.95\text{ s}$。在常密度且全室瞬时完全混合的无内源假设下，二氧化碳浓度按一阶常微分方程的指数解衰减，该曲线用作三维瞬态稀释的基准参照。

$$C_{\text{ideal}}(t) = C_{\text{sup}} + (C_0 - C_{\text{sup}}) e^{-n_{\text{vol}} t} = 400 + 600\thinspace e^{-0.0068517\thinspace t}$$

此处按指数衰减的是超出送风背景的部分 $C - C _ {\text{sup}}$。经过一个时间常数，超额浓度从 `600 ppm` 降至 $600/e \approx 221\text{ ppm}$，叠加送风背景后约为 `621 ppm`，可据此确定仿真时长与写盘间隔。进一步考察非等温可压缩控制体，令室内空气总质量为 $M _ {\text{room}}(t) = \bar{\rho} _ {\text{room}}(t) V _ {\text{fluid}}$，全室质量加权平均二氧化碳质量分数为 $\bar{Y}(t)$。将全局组分守恒 $\frac{\mathrm{d}(M _ {\text{room}} \bar{Y})}{\mathrm{d}t} = \dot{m} _ {\text{in}} Y _ {\text{in}} - \dot{m} _ {\text{out}} Y _ {\text{out}}$ 与全局质量守恒 $\frac{\mathrm{d}M _ {\text{room}}}{\mathrm{d}t} = \dot{m} _ {\text{in}} - \dot{m} _ {\text{out}}$ 联立消去 $\mathrm{d}M _ {\text{room}}/\mathrm{d}t$，可得精确的控制体演化方程。

$$M_{\text{room}}(t) \frac{\mathrm{d}\bar{Y}}{\mathrm{d}t} = -\dot{m}_{\text{in}}\left(\bar{Y} - Y_{\text{in}}\right) - \dot{m}_{\text{out}}\left(Y_{\text{out}} - \bar{Y}\right)$$

由此可见，非等温三维流动相对常密度全混合基准存在两项叠加偏差来源。第一项是热密度差导致的质量换气率抬升，即使室内完全均匀混合使 $Y _ {\text{out}} = \bar{Y}$，瞬时质量换气率 $n _ {\text{mass}}(t) = \dot{m} _ {\text{in}} / M _ {\text{room}}(t) = (\rho _ {\text{in}} / \bar{\rho} _ {\text{room}}(t)) n _ {\text{vol}}$ 仍高于名义体积换气率 $n _ {\text{vol}}$。第二项是三维气流组织引起的置换效应，当冷射流下沉并将高浓度暖空气顶向顶棚回风口时，排风浓度高于全室均值即 $Y _ {\text{out}} > \bar{Y}$，右端第二项为负，进一步加快全室稀释。

## 2. 房间、中央热体与顶棚风口

在米制单位的 Rhino 8 文档中打开 [`01a_simple_mech_vent_transient.gh`](../examples/grasshopper/carbonfly/01a_simple_mech_vent_transient.gh)。全部网格、求解与后处理开关默认保持关闭状态，画布按自左向右的顺序依次组织几何、边界、网格、求解与后处理环节。

### 2.1 参数化房间包络与天花板开洞

![参数化房间包络、开洞天花板与中央热体 Grasshopper 局部画布](assets/carbonfly-01a-mech-vent-transient/gh_snippet_01_room_cutout_cube.png)

封闭室内计算域的建模前提是消除共面边界重叠。图中上方泳道使用原生 `Domain Box` 输入三组 `0 To 3.0` 区间生成 $3.0 \times 3.0 \times 3.0\text{ m}$ 房间包络，并接入 `BF Room`，将 `_name_` 设为 `room_env`。该对象仅向自动网格组件传递空间包围盒，不直接作为带风口的墙面边界。

中间泳道负责构建与送回风口无重叠的开洞天花板。原生 `XY Plane` 以 `0,0,3.0` 为原点建立顶面平面，同时驱动三个 `Rectangle` 组件。外轮廓区间为 `0 To 3.0` 乘 `0 To 3.0`，送风口为 `1.5 To 2.1` 乘 `0.3 To 0.9`，回风口为 `1.5 To 2.1` 乘 `1.8 To 2.4`。

三条闭合矩形曲线经 `Merge` 汇总后接入 `Boundary Surfaces`，在顶板内部扣出两处孔洞生成 `Ceiling (Cutout)`。两个风口矩形各自独立接入 `Boundary Surfaces` 形成 `Inlet Patch` 与 `Outlet Patch`。

其余五面完整围护墙面包括地板、东墙、西墙、南墙与北墙，均由平面矩形生成并与开洞天花板合并为六面 `Room Walls`。下方泳道使用 `Domain Box` 输入三组 `1.05 To 1.95` 区间生成中央发热体 `Heated Cube`。

### 2.2 机械送回风与四组物理边界

![四组物理边界与 BF Face 组装 Grasshopper 局部画布](assets/carbonfly-01a-mech-vent-transient/gh_snippet_02_hvac_and_faces.png)

画布通过四条并行支路将几何实体与热工、通风及网格加密层级绑定，最后经右侧四通道 `Merge` 汇集为 `All Faces`。第一条支路将六面 `Room Walls` 接入 `BF Face`，参数 `_name_` 设为 `wall`。由滑块 `Wall T (C)` 设定 `22.0` 驱动 `BF Wall` 提供恒温无滑移边界，`_refine_min_` 与 `_refine_max_` 设为 `1` 和 `2`。组件按输入列表顺序展开为 `wall_0` 至 `wall_5` 六个壁面补丁。

第二条支路配置顶送风口。滑块 `U_in (m/s)` 取值 `-0.5`，接入原生 `Unit Z` 输出向下射流矢量 `(0, 0, -0.5)` 并连入 `BF HVAC Inlet` 的 `_velocity_` 端口。

`_role_` 面板设为 `supply`，滑块 `Supply T (C)` 设为 `10.0`，`co2_ppm_` 面板设为 `400`，入口湍流强度 $I$ 与湍流混合长度 $l$ 保持 `BF HVAC Inlet` 默认值 `0.08` 与 `0.05 m`，表征室内小型送风风口的典型脉动水平与特征尺度。底层通过 `turbulentIntensityKineticEnergyInlet` 与 `turbulentMixingLengthDissipationRateInlet` 按 $k = 1.5(UI)^2$ 与 $\varepsilon = C_\mu^{3/4} k^{3/2} / l$ 换算入口湍动能与耗散率，其中 $C_\mu = 0.09$。生成的 `Supply BC` 接入 `BF Face`，`_name_` 设为 `inlet`，`_type_` 设为 `Inlet`，表面加密层级为 `2` 到 `3`。

第三条支路配置顶回风口。文本面板 `return` 接入 `BF HVAC Inlet` 的 `_role_` 端口，组件自动构建零表压且带回流抑制的出口边界。随后接入 `BF Face`，`_name_` 设为 `outlet`，`_type_` 设为 `Outlet`，表面加密层级同样为 `2` 到 `3`。

第四条支路将 `Heated Cube` 与 `BF Wall` 接入 `BF Face`，热体滑块 `Body T (C)` 设为 `31.85`，`_name_` 设为 `body`，加密层级为 `2` 到 `3`。`_as_mesh_` 端口连接 `True` 布尔开关 `Single Patch`，使立方体的六个表面在底层网格中保留为单一整体补丁 `body`。

### 2.3 边界着色与垂直剖面拓扑

模型组装后接入 `BF Visualize by BC`，可在求解前核验各边界的空间归属与封闭性。以下两张图件由 Ladybug Tools 无头管线导出。三维轴测边界图将前侧东墙与南墙以线框显示，以便观察内部发热体与顶棚双风口。垂直剖面图取自 $X = 1.5\text{ m}$ 平面，标注了顶送冷风、顶回风、中央 $0.9\text{ m}$ 热体、初始空气状态以及流体保留点 `Inside Point` 的位置。

![三维轴测边界条件着色与采样平面示意 Ladybug Tools 可视化图](assets/carbonfly-01a-mech-vent-transient/geom_bc_iso.svg)

![X 等于 1.5 米垂直剖面尺寸与边界拓扑 Ladybug Tools 示意图](assets/carbonfly-01a-mech-vent-transient/geom_section_yz.svg)

## 3. 贴体网格、模型组装与多组分属性

![贴体网格、模型组装与 Carbonfly 多组分属性 Grasshopper 局部画布](assets/carbonfly-01a-mech-vent-transient/gh_snippet_03_mesh_model_cfprops.png)

### 3.1 自动背景网格与多组分求解参数

左侧 `Construct Point` 由面板 `0.597`、`1.5` 与 `1.5` 构造流体域保留点 `Inside Point`。该坐标沿用上游 `RWTH-E3D/carbonfly` 示例室内的自由流体域内部定位点，位于西侧开阔空气域内部且远离中央 $[1.05, 1.95]^3\text{ m}$ 固体热体与全部围护壁面，用于指示 `snappyHexMesh` 在贴体裁剪时保留室内空气域。该点与上游 `Mesh Envelope` 及单元尺寸面板 `0.25` 一同接入 `BF Auto Mesh`。

`BF Auto Mesh` 在房间外围自动增加两层背景裕量，总厚度 $0.5\text{ m}$，生成覆盖 $[-0.5, 3.5]^3\text{ m}$ 的 `16` 乘 `16` 乘 `16` 六面体背景块。组件输出的 `block_mesh` 与 `loc_in_mesh` 连入 `BF SnappyHexMesh Settings`。阶梯细分 castellated 与贴体吸附 snap 保持开启，棱柱边界层保持关闭，`_n_procs_` 面板设为 `4` 以启用四核并行计算。

`BF Model` 在开启 Flatten 展平的 `faces_` 端口接收四组边界补丁，在 `mesh_settings_` 端口接收贴体网格配置。`_study_type_` 设为 `indoor`，`_name_` 设为 `01a_simple_mech_vent_transient`。模型输出分为两路，下方接入 `BF Visualize by BC` 用于边界预览，上方接入 `BF Carbonfly Properties`。

在 `BF Carbonfly Properties` 中，`_sim_mode_` 设为 `transient` 以启用瞬态 PIMPLE 求解器。初始状态 `_amb_co2_ppm_` 设为 `1000.0`，`_amb_temp_c_` 设为 `26.85`。`_radiation_` 连接布尔开关 `P1 Radiation` 取 `True`，全壁面发射率 `0.98`，`_turbulence_` 面板设为 `RNGkEpsilon`。

> [!NOTE]
> 画布输入 `End Time` 为 300 秒、`_delta_t_` 为 0.05 秒、`_write_int_` 为 5 秒，`_mass_frac_` 保持开启以将输入 ppm 换算为质量分数。当 `BF Run Carbonfly` 的 `_numerics_` 留空时，面向 OpenFOAM Foundation v13 瞬态多组分算例的默认配置自动解析为 `transient-v13`，将初始步长与自适应步长上限收紧至 `0.005 s`、目标最大库朗数收紧至 `0.5`，并启用 `GAMG` 压力求解器、最多 50 轮 PIMPLE 外校正与 `1e-5` 逐步初始残差核查。

### 3.2 贴体网格形态与质量核对

网格生成后，通过 ParaView 无头渲染的 `Surface With Edges` 平行投影模式输出 $X = 1.5\text{ m}$ 垂直剖面全室网格及局部放大图。

![X 等于 1.5 米垂直剖面全室贴体网格 ParaView 无头渲染图](assets/carbonfly-01a-mech-vent-transient/mesh_full.png)

![顶棚风口与中央热体附近多级贴体加密网格 ParaView 局部放大图](assets/carbonfly-01a-mech-vent-transient/mesh_zoom.png)

全室与局部剖面图呈现了 `snappyHexMesh` 的八叉树分级过渡结构。远离壁面的四个局部区域保留了少量 `0.25 m` 零级背景单元。围护墙面附近加密至一级 `0.125 m` 与二级 `0.0625 m`，顶部送回风口及中央热体四周加密至二级与三级 `0.03125 m` 贴体单元。各级之间维持三层过渡缓冲，完整保留了热体直角轮廓与顶棚风口边界。

`checkMesh` 质量统计与全部九个边界补丁的面数汇总如下。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总网格单元数 | `19,760` |
| 六面体单元数 | `17,983` |
| 多面体过渡单元数 | `1,777` |
| 总面数 | `65,124` |
| 总顶点数 | `25,883` |
| 流体域总体积 | `26.271 m³` |
| 最大非正交角 | `31.326°` |
| 平均非正交角 | `8.323°` |
| 最大扭曲度 | `0.3735` |
| 最大长宽比 | `1.5368` |
| 最小单元体积 | `1.7048e-04 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 对应几何 | 补丁类型 | 面数 |
| :--- | :--- | :---: | :---: |
| `wall_0` | 地板 $z = 0\text{ m}$ | `wall` | `852` |
| `wall_1` | 西墙 $x = 0\text{ m}$ | `wall` | `852` |
| `wall_2` | 东墙 $x = 3\text{ m}$ | `wall` | `852` |
| `wall_3` | 北墙 $y = 3\text{ m}$ | `wall` | `858` |
| `wall_4` | 南墙 $y = 0\text{ m}$ | `wall` | `858` |
| `wall_5` | 开洞天花板 $z = 3\text{ m}$ | `wall` | `966` |
| `inlet` | 顶棚送风口 | `patch` | `90` |
| `outlet` | 顶棚回风口 | `patch` | `90` |
| `body` | 中央高温热体 | `wall` | `1,176` |

网格质量检查全部通过且无警告。计算域流体总体积与理论值 `26.271 m³` 一致。最大非正交角 `31.326°` 与最大扭曲度 `0.3735` 处于低位。送回风口各自包含 `90` 个网格面，中央热体包含 `1,176` 个封闭表面单元。

## 4. 五分钟稀释过程与充分混合假设

![模型校验、Carbonfly 瞬态求解与网格质量检查 Grasshopper 局部画布](assets/carbonfly-01a-mech-vent-transient/gh_snippet_04_validate_and_run_cf.png)

### 4.1 求解执行与收敛记录

`BF Carbonfly Properties` 的输出驱动四个管理与执行组件。上方 `BF Validate Model` 默认开启 `Validate = True`，在写出算例前校验几何闭合性、补丁命名与扩展属性结构。中部 `BF Run Carbonfly` 串联建网、并行分区与瞬态多组分求解。

`Run Mesh` 与 `Stage ext4` 默认开启。先打开 `Write Case`，让 `Run Solver` 保持关闭，在 `BF Run Carbonfly` 的 `report` 中核对目录和方案。随后开启 `Run Solver` 进入交互监控，或向 `run_` 输入 `2` 静默求解。建网后从 `case_dir` 连接 `BF Check Mesh` 和 `BF Load Mesh`，对照中央热体与两个风口的位置。

本例在两种数值配置之间具有明确边界。将 `_numerics_` 留空时，组件默认采用 `transient-v13` 严格步长方案，以 `maxDeltaT = 0.005 s`、`maxCo = 0.5`、`GAMG` 压力求解、每步最多 50 轮 PIMPLE 外校正以及 `prghUniformDensityHydrostaticPressure` 静压出口对每个时间步执行 `1e-5` 初始残差核查，适合逐时间步严格验证。下文 4.2 节与第 6 节给出的完整 300 秒稀释时序与切片图件则来自 `standard` 自适应步长配置，该配置采用 `maxCo = 1.0`、`maxDeltaT = 0.2 s`、`nOuterCorrectors = 2`、`nCorrectors = 2`、`PCG`/`PBiCGStab` 线性求解器及零表压 `fixedValue` 出口。复算时可按[建模与核验方法](Guide-Methodology.md)在 `report` 中核对逐步残差与终止时刻，避免仅凭末帧残差推断全过程收敛状态。

`standard` 配置下的四核并行求解经历 `5,467` 个自适应时间步，推进至末帧 $t = 299.98\text{ s}$，挂钟耗时约 `696 s`。时间步长在 `0.0374 s` 至 `0.0667 s` 区间调节，末步步长为 `0.0547 s`。启动初期射流冲击阶段峰值库朗数短暂达到 `1.428`，随后受控于 `1.0` 以内。末步全局最大库朗数为 `1.000`，平均库朗数为 `0.0947`。

末步各方程初始残差为 $U_x = 3.36 \times 10^{-4}$、 $U_y = 3.35 \times 10^{-4}$、 $U_z = 3.57 \times 10^{-4}$、 $\text{CO} _ 2 = 1.06 \times 10^{-3}$、 $h = 1.53 \times 10^{-4}$、 $G = 2.53 \times 10^{-5}$、 $k = 1.68 \times 10^{-4}$、 $\varepsilon = 9.39 \times 10^{-5}$。

对末帧 $t = 299.98\text{ s}$ 进出口质量通量作面积分核对。送风口流入质量流量为 `-0.220281 kg/s`，入口平均密度 `1.2301 kg/m³`，对应 `10 °C` 新风。回风口排出质量流量为 `+0.220271 kg/s`，出口平均密度 `1.1907 kg/m³`。六面壁面与中央热体质量通量为零，进出口瞬时净流量占入口流量的比例约为 `0.0046%`。

### 4.2 二氧化碳稀释演化与全混合模型对照

下表汇总了从 $0\text{ s}$ 到 $300\text{ s}$ 间八个时刻的常密度全混合理论值 $C _ {\text{ideal}}(t)$、三维全室体积平均浓度与温度、 $X = 1.5\text{ m}$ 切片均值，以及 EN 16798-1:2019 标准下的分级面积占比，室外基准取 `400 ppm`。

| 时刻 / s | 理想全混合 CO₂ / ppm | 全室体均 CO₂ / ppm | 切片均值 CO₂ / ppm | 全室体均温度 / °C | EN Cat. I 占比 | EN Cat. II 占比 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00` | `1000.0` | `1000.0` | `1000.0` | `26.85` | `0.00%` | `100.00%` |
| `24.99` | `905.6` | `893.7` | `878.7` | `23.41` | `80.27%` | `19.73%` |
| `49.98` | `826.0` | `795.0` | `793.2` | `21.21` | `95.90%` | `4.10%` |
| `100.00` | `702.4` | `649.8` | `646.1` | `19.14` | `100.00%` | `0.00%` |
| `150.02` | `614.7` | `560.5` | `558.2` | `18.44` | `100.00%` | `0.00%` |
| `200.01` | `552.4` | `504.1` | `501.5` | `18.19` | `100.00%` | `0.00%` |
| `249.98` | `508.2` | `468.0` | `466.2` | `18.11` | `100.00%` | `0.00%` |
| `299.98` | `476.8` | `444.6` | `443.2` | `18.08` | `100.00%` | `0.00%` |

在 `299.98 s`，全室体积平均浓度为 `444.6 ppm`，中央切片为 `443.2 ppm`，两者相差 `1.4 ppm`。若把全室读数减去送风背景，再除以初始超额浓度，得到 $(444.6-400)/600\approx7.4\%$。同一时刻，充分混合模型给出 `476.8 ppm`，约有 `12.8%` 的超额浓度尚未消散。

两条曲线在 `299.98 s` 相差 `32.2 ppm`，这一偏差可由 1.2 节推导的非等温可压缩控制体方程定量分解为两部分。首先，`10.0 °C` 低温送风的入口平均密度达到 `1.2301 kg/m³`，明显高于初始 `26.85 °C` 室内空气密度 `1.161 kg/m³`，也高于降温后室内 `18.08 °C` 平均空气密度 `1.196 kg/m³` 与回风出口平均密度 `1.1907 kg/m³`。在相同送风体积流量 $Q _ {\text{in}} = 0.18\text{ m}^3/\text{s}$ 下，实际质量换气率 $n _ {\text{mass}}(t) = \dot{m} _ {\text{in}} / M _ {\text{room}}(t) = (\rho _ {\text{in}} / \bar{\rho} _ {\text{room}}(t)) n _ {\text{vol}}$ 在 300 秒内始终高于名义体积换气率 $n _ {\text{vol}}$，初期高出约 `5.9%`，热平衡后仍高出约 `2.8%` 至 `3.3%`。按表内室温历程对密度比作时间积分，300 秒内平均质量换气率增强系数约为 `1.034`，仅此热密度差一项就使完全混合理论末值由常密度的 `476.8 ppm` 降至约 `471.7 ppm`，贡献了约 `5.1 ppm` 的降幅。

其余约 `27.1 ppm` 的额外稀释源于三维气流组织的活塞式置换效应。冷新风因负浮力直接下冲至地板，随后贴地铺展并绕过中央热体向上推升较暖、浓度较高的既有室内空气，使其先于新鲜空气到达顶棚回风口。这种流动结构在大部分时段维持了 $Y _ {\text{out}} > \bar{Y}$，令单位质量排风携带出高于全室均值的二氧化碳。若需进一步量化不同时刻的置换效率，可逐帧积分回风口质量加权平均浓度并与全室体均浓度对照。

全室平均温度更早趋近准稳态。前 `100 s` 内体均温度由 `26.85 °C` 降至 `19.14 °C`。在 `200 s` 至 `300 s` 期间仅下降 `0.11 °C`，由 `18.19 °C` 降至 `18.08 °C`，说明 `10 °C` 冷风送入、`22 °C` 壁面补热与 `31.85 °C` 热体散热在约 `250 s` 后接近热平衡。

## 5. 切片时序与空气品质分级

![解耦时序切片、IAQ 与 Gagge 热舒适及 Ladybug 预览 Grasshopper 局部画布](assets/carbonfly-01a-mech-vent-transient/gh_snippet_05_post_iaq_preview.png)

后处理流程与流体求解解耦，无需在求解期 `system/controlDict` 中预设大批探针。

切片构建泳道由滑块 `Slice X (m)` 设为 `1.5`，可调范围 `0.2` 至 `2.8`，经 `Construct Point` 与 `YZ Plane` 建立基准面。再经 `Rectangle` 区间 `0 To 3.0` 乘 `0 To 3.0`、`Boundary Surfaces` 与 `Mesh Surface` 参数 `U = 24`、`V = 24`，生成 `576` 个 `0.125 m` 乘 `0.125 m` 规则采样单元。

网格送入 `BF Post Probe Grid`，`_name_` 设为 `cf_slice`，`_fields_` 为多行面板 `CO2`、`T`、`U`。探针云与求解目录 `solution` 接入 `BF Probe Series`，将 `Run Post` 切换为 `True` 后对全部 60 个写出时刻执行采样。落入中央热体 $[1.05, 1.95]^3\text{ m}$ 内部的 `64` 个面心在全部 60 帧中保持原索引位置置空，其余 `512` 个流体点返回有效数值。通过 `List Item` 与 `Frame Index` 滑块可读取任意时间帧。

下游分流至两条并行分析支路，并共享左侧的 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`，前者对应 Ladybug 默认蓝绿黄红 `Original` 渐变色带。上方支路接入 `BF Load Probe Result`，由 `CFD Field` 值列表切换 `CO2`、`T_C` 与 `U`，`Arrow Scale` 控制速度矢量箭头，`color_mode_` 设为 `1` 以启用顶点连续平滑插值，该端口同时支持 `0` 单元常色、`2` 保留实测格心值着色与 `3` 邻域平滑显示配色。

下方支路接入 `BF Carbonfly IAQ Comfort`，`co2_unit_` 设为 `mass_fraction` 以执行质量分数至 `ppmv` 换算。`IAQ Standard` 值列表覆盖七套国际标准，分别为 EN 16798-1、日本 LEHB、新加坡 SS 554、香港 HK EPD、德国 UBA、马来西亚 DOSH 与巴西 NBR，室外基准 `_outdoor_co2_` 设为 `400`。除本节给出的 EN 16798-1 统计外，其余六套国际标准的详细分级阈值汇总可参见 [垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md)。

组件同时调用纯 Python Gagge 双节点人体热调节模型，参数为 `_rh_ = 50.0`、`_met_ = 1.2`、`_clo_ = 0.5` 与 `_position_ = sitting`，逐点输出 `SET`、Gagge `PMV`、`T_skin` 与 `T_core`。

最右侧 `Stream Filter` 由 `Preview Layer` 在边界条件 `0`、物理场切片 `1` 与 IAQ 热舒适 `2` 之间切换。输出送入 `LB Preview VisualizationSet`，并由 `IAQ / Comfort Metric` 值列表控制 `data_set_` 输出字段。

## 6. 冷射流与热体周围的温度差异

### 6.1 末帧切片统计与场量特征

以下四张 $t = 299.98\text{ s}$ 时刻的 $X = 1.5\text{ m}$ 垂直切片图由 Ladybug Tools 无头导出，采用与画布一致的 `LB Color Range` 索引 `0` 及 `color_mode_ = 1` 连续着色设置。中央 `64` 个固体热体单元自动留白。下表列出末帧 `512` 个有效流体采样点的统计结果。

| 物理量或舒适指标 / t = 299.98 s | 最小值 | 空间均值 | 最大值 |
| :--- | :---: | :---: | :---: |
| 二氧化碳浓度 `CO2` / ppm | `419.9` | `443.2` | `478.4` |
| 空气温度 `T` / °C | `13.29` | `18.14` | `21.03` |
| 风速幅值 `U` / m/s | `0.033` | `0.157` | `0.546` |
| 标准有效温度 `SET` / °C | `10.23` | `17.09` | `20.31` |
| Gagge `PMV` | `-1.82` | `-0.77` | `-0.39` |
| 皮肤温度 `T_skin` / °C | `28.19` | `30.70` | `32.29` |
| 核心温度 `T_core` / °C | `36.80` | `36.84` | `36.85` |

![末帧 300 秒二氧化碳浓度垂直切片 Ladybug Tools 可视化图](assets/carbonfly-01a-mech-vent-transient/field_CO2.svg)

![末帧 300 秒空气温度垂直切片 Ladybug Tools 可视化图](assets/carbonfly-01a-mech-vent-transient/field_T.svg)

![末帧 300 秒风速幅值垂直切片 Ladybug Tools 可视化图](assets/carbonfly-01a-mech-vent-transient/field_U.svg)

![末帧 300 秒 Gagge 标准有效温度 SET 垂直切片 Ladybug Tools 可视化图](assets/carbonfly-01a-mech-vent-transient/field_SET.svg)

风速与温度切片记录了冷射流的负浮力加速过程。`10 °C` 新风以 `0.50 m/s` 离开送风口后沿 $y \in [0.3, 0.9]\text{ m}$ 下落加速，在近地板冲击区达到峰值风速 `0.546 m/s`，随后转为贴地水平射流向房间右侧推进。射流核心沿程卷吸室内暖空气，温度回升至约 `13.3 °C` 至 `16.5 °C`。

房间中上部与右侧区域风速处于 `0.05` 至 `0.15 m/s`，温度在壁面与热体加热下维持于 `18.5 °C` 至 `21.0 °C`。双风口之间的顶棚下方，即 $y \in [1.0, 1.7]\text{ m}$、 $z > 2.6\text{ m}$ 区域，流速降至低位并形成贴顶滞留回流涡。

二氧化碳切片呈现相同的流动映射。地板左侧新风射流处为最低浓度区 `419.9 ppm`，大部分流体区域被稀释至 `435` 至 `455 ppm`，切片第 95 百分位数为 `457.6 ppm`。局部浓度峰值 `478.4 ppm` 位于顶棚双风口之间的滞留回流区。

通风满 `100 s` 后，切片全部 `512` 个流体点相对于室外基准的浓度增量均低于 `550 ppm`。末帧 $t = 299.98\text{ s}$ 时，七套国际标准均达到各自最优等级 `100%` 占比，包括 CEN/EN 16798-1 Category I、香港 HK EPD Excellent Class、德国 UBA Hygienically safe 以及日本 LEHB、新加坡 SS 554、马来西亚 DOSH 与巴西 NBR 的 Acceptable 等级。

在 Gagge 标准有效温度切片中，高换气次数 `24.7 h⁻¹` 与 `10 °C` 低温送风使全切片平均 `SET` 降至 `17.09 °C`，平均 `PMV` 为 `-0.77`。左侧冷射流路径与近地板冲击区同时承受约 `14 °C` 低温与约 `0.50 m/s` 高风速，局部 `SET` 降至 `10.23 °C`，`PMV` 降至 `-1.82`，皮肤温度降至 `28.19 °C`。含人体呼吸源的瞬态对比构型见 [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)，切片热力图与分级展示方法见 [垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md)。

### 6.2 计算假设与边界条件限制

本算例采用单一中等密度 `snappyHexMesh` 网格，总单元数为 `19,760`，近壁区域依靠标准壁面函数处理对流换热而未生成棱柱边界层，尚未开展网格加密独立性与 `transient-v13` 全程 300 秒时间步无关性对照。

在热舒适后处理环节，`BF Carbonfly IAQ Comfort` 默认以各采样点的局部空气温度近似平均辐射温度，对紧邻 `31.85 °C` 中央热体表面的局部长波辐射不对称效应作了简化。此外，本构型设定为无室内人员产气的空室清洗工况，因此 300 秒末帧在七套国际 IAQ 标准下达到最优等级仅反映高换气次数对初始高浓度背景的清除能力。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow (`RWTH-E3D/carbonfly`)*. [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A Standard Predictive Index of Human Response to the Thermal Environment*. ASHRAE Transactions, Vol. 92, Part 2B, pp. 709–731.
- European Committee for Standardization (2019). *EN 16798-1:2019 Energy Performance of Buildings — Ventilation for Buildings — Part 1: Indoor Environmental Input Parameters for Design and Assessment of Energy Performance of Buildings*.

## 相关页面

- [机械通风混合室稳态求解](Case-Carbonfly-01b-Mech-Vent-Steady.md)
- [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)
- [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)
- [垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

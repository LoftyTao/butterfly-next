# 机械通风混合室稳态求解

一个持续散热的物体能改变房间的气流和温度，却未必会改变 CO₂ 的平衡浓度。本例把恒温热体悬在房间中央，只有顶棚送风口引入 CO₂。若回风口始终向外排气，充分迭代后，空气即使仍有明显的冷热分区，浓度也应处处接近送风的 `400 ppm`。

本文以 Grasshopper 案例 [`examples/grasshopper/carbonfly/01b_simple_mech_vent_steadystate.gh`](../examples/grasshopper/carbonfly/01b_simple_mech_vent_steadystate.gh) 为对象。该算例对应亚琛工业大学能源效率与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D) 开源项目 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly) 的机械通风稳态基准。

这给了稳态计算一个可以独立核对的目标。先由送回风通量检查空气收支，再看未消除的浓度差和组分残差。若要估算从 `1,000 ppm` 降到某个浓度需要多少分钟，见[机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md)。

## 1. 恒温热体与无源组分输运

### 1.1 几何尺寸与边界条件

计算域为边长 $L_x = L_y = H = 3.0\text{ m}$ 的立方体房间，覆盖 $[0, 3.0]^3\text{ m}^3$，总容积 $V _ {\text{room}} = 27.0\text{ m}^3$。房间中心悬置边长 $0.90\text{ m}$ 的高温实心立方体 `body`，占据 $[1.05, 1.95]^3\text{ m}^3$，体积 $V _ {\text{body}} = 0.729\text{ m}^3$，表面积 $4.86\text{ m}^2$。扣除固体后，有效空气域容积为 $V _ {\text{air}} = 26.271\text{ m}^3$。

天花板平面 $z = 3.0\text{ m}$ 开设两处 $0.60 \times 0.60 = 0.36\text{ m}^2$ 的矩形风口。送风口 `inlet` 位于 $x \in [1.5, 2.1]\text{ m}$、 $y \in [0.3, 0.9]\text{ m}$，回风口 `outlet` 位于 $x \in [1.5, 2.1]\text{ m}$、 $y \in [1.8, 2.4]\text{ m}$。两处风口均沿 $X$ 向偏置并与 $X = 1.5\text{ m}$ 纵剖面平齐。

送风口以 $\mathbf{u} _ {\text{in}} = (0, 0, -0.5)\text{ m/s}$ 向下送入 $10.0\text{ °C}$、 $400\text{ ppm}$ 新风，名义送风量 $Q = 0.18\text{ m}^3/\text{s}$，换气次数 $24.7\text{ ACH}$，标称换气时间常数 $\tau_n = V _ {\text{air}} / Q \approx 146\text{ s}$。送风口水力直径 $D_h = 0.60\text{ m}$，按阿基米德数定义 $Ar = g \beta \Delta T D_h / U_0^2$ 估算，取重力加速度 $g = 9.81\text{ m/s}^2$、热膨胀系数 $\beta \approx 1/290\text{ K}^{-1}$、冷射流与室内空气及壁面的特征温差 $\Delta T \approx 8\text{ 至 }12\text{ K}$、送风速度 $U_0 = 0.5\text{ m/s}$，得到 $Ar \approx 0.65\text{ 至 }0.97$，超过 $0.6$，属于浮力与惯性力并重的强混合对流工况。

六个围护壁面保持 $22.0\text{ °C}$、即 $295.15\text{ K}$ 的恒温无滑移条件。中央热体表面保持 $31.85\text{ °C}$、即 $305.0\text{ K}$ 的恒温无滑移条件，初始室温取 $26.85\text{ °C}$、即 $300.0\text{ K}$，两者均源自上游示例采用整开尔文温度的基准设定。顶部回风口施加零表压 $p _ {\text{rgh}} = 0\text{ Pa}$ 及 `inletOutlet` 零梯度出流条件。

### 1.2 稳态多组分控制方程与无源平衡基准

空气被建模为干空气与二氧化碳的二元理想混合气体，热物性参考绝对压力采用 Carbonfly 默认工程基准 $p _ {\text{ref}} = 100{,}000\text{ Pa}$，区别于海平面标准大气压 $101{,}325\text{ Pa}$，动力黏度遵循 Sutherland 输运定律。干空气摩尔质量为 $M _ {\text{air}} = 28.9647\text{ kg/kmol}$，定压比热容 $c _ {p,\text{air}} = 1005\text{ J/(kg K)}$；二氧化碳摩尔质量为 $M _ {\text{CO} _ 2} = 44.01\text{ kg/kmol}$，定压比热容 $c _ {p,\text{CO} _ 2} = 844\text{ J/(kg K)}$。

OpenFOAM Foundation v13 `multicomponentFluid` 求解器在稳态 RANS 框架下联立求解连续性方程、动量方程、显焓与动能耦合能量方程、二氧化碳质量分数方程、二元理想气体混合物状态方程以及 P1 热辐射方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u} \mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x}) \nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) + \nabla \cdot (\rho \mathbf{u} K) = \nabla \cdot \left[\left(\alpha + \frac{\mu_t}{Pr_t}\right)\nabla h\right] + \rho \mathbf{u} \cdot \mathbf{g} + S_{\text{rad}}$$

$$\nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{Sc_t}\right)\nabla Y_{\text{CO}_2}\right]$$

$$\rho = \frac{p}{R_u T \left(Y_{\text{CO}_2}/M_{\text{CO}_2} + (1 - Y_{\text{CO}_2})/M_{\text{air}}\right)}$$

$$-\nabla \cdot \left(\frac{1}{3\kappa}\nabla G\right) = \kappa (4\sigma T^4 - G), \qquad S_{\text{rad}} = \kappa (G - 4\sigma T^4)$$

式中 $p _ {\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$ 为扣除静水压头后的修正压力，重力加速度 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$，通用气体常数 $R_u = 8314.46\text{ J/(kmol K)}$，Stefan-Boltzmann 常数 $\sigma = 5.67037 \times 10^{-8}\text{ W/(m}^2\text{ K}^4\text{)}$，$K = \frac{1}{2}\lvert\mathbf{u}\rvert^2$ 为比动能。能量方程中的层流热扩散率 $\alpha = \lambda / c_p$ 与湍流热扩散率 $\alpha_t = \mu_t / Pr_t$ 均采用质量基动态扩散率量纲 $\text{kg/(m}\cdot\text{s)}$，组分方程中的有效扩散率 $\rho D _ {\text{CO} _ 2} + \mu_t / Sc_t$ 同样以 $\text{kg/(m}\cdot\text{s)}$ 计量。湍流普朗特数取 $Pr_t = 0.85$，湍流施密特数取 $Sc_t = 0.7$，湍流封闭选用 RNG $k\text{-}\varepsilon$ 模型。P1 辐射模块采用 Carbonfly 默认简化参数，将壁面 Marshak 发射率设为 $0.98$ 并将介质吸收系数 $\kappa$ 设为 $0.98\text{ m}^{-1}$，用于室内灰体表面热辐射耦合近似，并不代表干燥洁净空气的真实红外吸收系数。

质量分数 $Y _ {\text{CO} _ 2}$ 与体积百万分比浓度 $\text{ppmv}$ 依据摩尔质量换算。送风 $400\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{in}} = 6.0765 \times 10^{-4}$，初始场 $1{,}000\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,0} = 1.5186 \times 10^{-3}$。

$$Y_{\text{CO}_2} = \frac{x_{\text{CO}_2} M_{\text{CO}_2}}{x_{\text{CO}_2} M_{\text{CO}_2} + (1 - x_{\text{CO}_2}) M_{\text{air}}}, \qquad x_{\text{CO}_2} = C_{\text{ppm}} \times 10^{-6}$$

在无室内二氧化碳源、全壁面零通量、仅存在单一恒定浓度送风口且回风口单向出流的条件下，稳态组分输运方程的唯一物理精确解为全域常值 $Y _ {\text{CO} _ 2}(\mathbf{x}) \equiv Y _ {\text{CO} _ 2,\text{in}} = 6.0765 \times 10^{-4}$，即全室处处等于 `400 ppm`。无论浮力射流与热羽流在房间内形成多强的冷热分区，最终平衡浓度均应回归该精确值，从而为稳态数值收敛提供直接的守恒判据。

## 2. 顶棚送回风与围护边界

在米制单位的 Rhino 8 文档中打开 [`01b_simple_mech_vent_steadystate.gh`](../examples/grasshopper/carbonfly/01b_simple_mech_vent_steadystate.gh)。写出、求解与后处理开关默认保持关闭，仅上游模型校验开关处于开启状态。

### 2.1 房间包络、天花板开洞与中央热体

![房间包络、天花板开洞与中央热体 Grasshopper 局部画布](assets/carbonfly-01b-mech-vent-steady/gh_snippet_01_room_cutout_cube.png)

画布第一段通过原生平面挖洞避免天花板与风口共面重叠。上方泳道左侧 `Domain Box` 命名 `Room Envelope`，输入三个 `0 To 3.0` 面板生成 $3 \times 3 \times 3\text{ m}$ 包络盒。其 `B` 端口接入命名为 `Mesh Envelope` 的 `BF Room` 的 `_geo` 端口，面板 `room_env` 接入 `_name_` 端口，用于自动生成外扩背景网格域。同泳道右侧 `Domain Box` 命名 `Heated Cube`，输入三个 `1.05 To 1.95` 面板构造中央 $0.90\text{ m}$ 热体实心块。

下方泳道完成天花板开洞。原点面板 `0,0,3.0` 接入 `XY Plane` 的 `O` 端口，输出平面同时连入三个 `Rectangle` 组件。`Outer Rect` 区间为 `0 To 3.0` 乘 `0 To 3.0`，`Inlet Patch Rect` 为 `1.5 To 2.1` 乘 `0.3 To 0.9`，`Outlet Patch Rect` 为 `1.5 To 2.1` 乘 `1.8 To 2.4`。

三条矩形曲线的 `R` 端口经 `Merge` 合并后接入 `Boundary Surfaces`，扣出双孔形成 `Ceiling (Cutout)`。两个风口矩形各自独立接入 `Boundary Surfaces`，生成与孔洞边缘对齐的 `Inlet Patch` 与 `Outlet Patch`。地板、西墙、东墙、北墙与南墙同样由原生 `Rectangle` 经 `Boundary Surfaces` 构造，并与开洞天花板合并为六面 `Room Walls`。

### 2.2 四组边界条件与表面加密

![四组暖通与壁面边界绑定 Grasshopper 局部画布](assets/carbonfly-01b-mech-vent-steady/gh_snippet_02_hvac_and_faces.png)

画布通过四条平行泳道调用 `BF Face` 分配边界条件与加密等级。第一条泳道将六面 `Room Walls (6)` 接入 `_geo`，`_name_` 设为 `wall`，按顺序展开为 `wall_0` 至 `wall_5` 六个补丁。滑块 `Wall T (C)` 取值 `22.0` 接入 `BF Wall` 的 `temperature_c_` 并连入 `_bc_`，加密范围 `_refine_min_` 与 `_refine_max_` 设为 `1` 与 `2`。

第二条泳道配置顶送冷风口。滑块 `U_in (m/s)` 取值 `-0.5`，可调范围 `-2.0` 至 `-0.05`，接入 `Unit Z` 输出矢量 `(0, 0, -0.5)` 并连入 `BF HVAC Inlet` 的 `_velocity_` 端口。

`_role_` 面板设为 `supply`，滑块 `Supply T (C)` 设为 `10.0` 接入 `_supply_temp_c_`，面板 `400` 接入 `co2_ppm_`，入口湍流强度 $I$ 与混合长度 $l$ 保留 `BF HVAC Inlet` 默认值 `0.08` 与 `0.05 m` 以表征室内小型风口特征尺度。底层按 $k = 1.5(UI)^2$ 与 $\varepsilon = C_\mu^{3/4} k^{3/2} / l$ 生成入口湍流边界，其中 $C_\mu = 0.09$。输出 `VelocityInletBC` 连入 `BF Face`，与 `Inlet Patch`、`_name_` 面板 `inlet`、`_type_` 面板 `Inlet` 绑定，加密等级设为 `2` 与 `3`。

第三条泳道配置顶回风口。面板 `return` 接入第二个 `BF HVAC Inlet` 的 `_role_` 端口，构建零表压并带防回流选项的 `PressureOutletBC`。输出与 `Outlet Patch`、`_name_` 面板 `outlet`、`_type_` 面板 `Outlet` 以及 `2` 至 `3` 级加密一同连入 `BF Face`。

第四条泳道配置中央热体。`Heated Cube` 接入 `BF Face` 的 `_geo` 端口，滑块 `Body T (C)` 设为 `31.85` 经 `BF Wall` 连入 `_bc_`，`_name_` 设为 `body`，加密等级设为 `2` 至 `3`。底部布尔开关 `Single Patch` 设为 `True` 连入 `_as_mesh_`，使热体六个表面合并为单一补丁 `body`。四条泳道的 `faces` 输出汇入右侧 `Merge` 组件 `All Faces`。

### 2.3 三维边界拓扑与垂直剖面

`BF Visualize by BC` 在建网前按边界类型着色全部面片。下方两张 Ladybug Tools 无头导出图分别展示三维轴测视角与 $X = 1.5\text{ m}$ 处的 `YZ` 垂直剖面，确认天花板开洞、送回风口、中央热体以及 `24` 乘 `24` 探针切片在空间上对齐且无几何穿插。

![机械通风混合室边界条件三维轴测 Ladybug Tools 拓扑图](assets/carbonfly-01b-mech-vent-steady/geom_bc_iso.svg)

![X 等于 1.5 米处 YZ 垂直剖面几何尺寸与边界条件示意图](assets/carbonfly-01b-mech-vent-steady/geom_section_yz.svg)

## 3. 贴体八叉树网格与稳态配置

![自动背景网格、贴体设置与稳态 Carbonfly 属性 Grasshopper 局部画布](assets/carbonfly-01b-mech-vent-steady/gh_snippet_03_mesh_model_steady_cf.png)

### 3.1 背景网格与稳态 Carbonfly 属性

`BF Auto Mesh` 接收上游 `Mesh Envelope` 至 `_domain` 端口，面板 `0.25` 接入 `cell_size_` 端口。组件在房间六个方向各外扩两层背景单元，生成覆盖 $[-0.5, 3.5]^3\text{ m}^3$ 的 `16` 乘 `16` 乘 `16` 六面体背景域。`Construct Point` 命名 `Inside Point`，由面板 `0.597`、`1.5` 与 `1.5` 构造沿用上游 `RWTH-E3D/carbonfly` 示例的室内自由流体域内部定位点，确保远离中央热体与全部壁面，连入 `loc_in_mesh_` 端口以指示 `snappyHexMesh` 保留空气域。

`BF Auto Mesh` 输出的 `block_mesh` 与 `loc_in_mesh` 接入 `BF SnappyHexMesh Settings`。面板 `4` 接入 `_n_procs_` 启用四核并行分解，阶梯切割与表面贴体吸附保持开启，棱柱边界层关闭。特征边夹角默认 `150°`，相邻加密级缓冲层默认 `3` 格。

`BF Model` 接收展平后的 `All Faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `01b_simple_mech_vent_steadystate`。底层规范化后的算例名称为 `bf_01b_simple_mech_vent_steadystate`。模型同时分出一条支路接入 `BF Visualize by BC`，供下游预览边界着色。

将 `BF Model` 的输出接入 `BF Carbonfly Properties`，把 `_sim_mode_` 设为 `steady`。下方的初始浓度只决定迭代从哪个组分场开始。送风口的 `400 ppm` 则在整个求解过程中持续约束入口。

`_amb_co2_ppm_` 设为 `1000`，`_amb_temp_c_` 设为 `26.85`。布尔开关 `P1 Radiation` 设为 `True` 连入 `_radiation_`，`_turbulence_` 设为 `RNGkEpsilon`。滑块 `End Time` 设为 `2000` 连入 `_end_time_`，`_delta_t_` 设为 `1.0`，`_write_int_` 设为 `100`。

### 3.2 贴体网格形态与质量指标

建网后采用 ParaView 无头模式对 $X = 1.5\text{ m}$ 处的 `YZ` 垂直中面作平行投影剖切渲染。主体空气域保留规整六面体网格，围护壁面附近为 `1` 至 `2` 级过渡，中央热体四周及天花板送回风口下方为 `2` 至 `3` 级局部加密。风口边长 $0.60\text{ m}$ 与热体棱边 $0.90\text{ m}$ 边界清晰，无孤立碎片单元。

![X 等于 1.5 米 YZ 剖面全室计算网格 ParaView 无头渲染图](assets/carbonfly-01b-mech-vent-steady/mesh_full.png)

![中央热体与顶部送回风口局部加密区 ParaView 无头渲染图](assets/carbonfly-01b-mech-vent-steady/mesh_zoom.png)

`checkMesh` 检验零失败，网格质量指标与九个边界补丁统计见下两表。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `19,774` |
| 六面体单元数 | `17,997` |
| 过渡多面体单元数 | `1,777` |
| 总面数 | `65,172` |
| 总顶点数 | `25,903` |
| 最大非正交角 | `31.325°` |
| 平均非正交角 | `8.327°` |
| 最大扭曲度 | `0.3735` |
| 最大长宽比 | `1.5366` |
| 最小单元体积 | `1.7048e-04 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 对应位置 | 补丁类型 | 面数 | 面积 |
| :--- | :---: | :---: | :---: | :---: |
| `wall_0` | 房间地板 | `wall` | `858` | `9.000 m²` |
| `wall_1` | 西侧墙面 | `wall` | `852` | `9.000 m²` |
| `wall_2` | 东侧墙面 | `wall` | `852` | `9.000 m²` |
| `wall_3` | 北侧墙面 | `wall` | `858` | `9.000 m²` |
| `wall_4` | 南侧墙面 | `wall` | `852` | `9.000 m²` |
| `wall_5` | 开洞天花板 | `wall` | `972` | `8.284 m²` |
| `inlet` | 顶部送风口 | `patch` | `90` | `0.358 m²` |
| `outlet` | 顶部回风口 | `patch` | `90` | `0.358 m²` |
| `body` | 中央高温热体 | `wall` | `1,176` | `4.860 m²` |

九个补丁全部保留完整，最大非正交角 `31.33°`，最大扭曲度 `0.374`。

## 4. 稳态停机与送回风收支

![模型校验、Carbonfly 求解与网格检查 Grasshopper 局部画布](assets/carbonfly-01b-mech-vent-steady/gh_snippet_04_validate_and_run_cf.png)

### 4.1 求解过程与残差变化

上方 `BF Validate Model` 接收 `CF Model`，由默认开启的 `Validate` 开关在写出字典前校验几何闭合性、补丁命名与 Schema 规范。下方 `BF Run Carbonfly` 中 `Run Mesh` 与 `Stage ext4` 默认为 `True`，`Write Case` 与 `Run Solver` 默认为 `False`。

先把 `Write Case` 切为 `True`，检查 `BF Run Carbonfly` 的 `report`。开启 `Run Solver` 后可在交互窗口观察残差，向 `run_` 传入 `2` 可静默运行。建网后从 `case_dir` 连接 `BF Check Mesh` 和 `BF Load Mesh`，确认送风、回风和中央热体各有独立补丁。

本例仅存在单一 `400 ppm` 新风入口且室内无二氧化碳内源，稳态组分场趋近于恒定背景 $Y _ {\text{ref}} = 6.0765 \times 10^{-4}$。直接求解完整质量分数 $Y _ {\text{CO} _ 2}$ 时，空间超额梯度逐渐趋近于零而背景常数保持在 $6.08 \times 10^{-4}$ 量级，离散连续性残差耦合项 $Y _ {\text{ref}} \nabla \cdot \phi$ 与同量级通量相减产生的有效数字抵消会放大归一化残差误差，导致组分方程在 `1e-3` 量级停滞。

针对此类无内源等背景稳态工况，可按[建模与核验方法](Guide-Methodology.md)编译可选求解库 `libbfCarbonflySteady.so`，并向 `BF Run Carbonfly` 的 `_numerics_` 端口输入 `steady-excess`。该方案调用 `bfCarbonflySteady` 求解器，将输运变量平移为超额质量分数 $Y' = \text{CO2Excess} = Y _ {\text{CO} _ 2} - Y _ {\text{ref}}$，使送风入口边界化为齐次条件 $Y' _ {\text{in}} = 0$，初始场为 $Y'_0 = 9.1095 \times 10^{-4}$。同时配套采用 `Gauss upwind` 对流离散、`GAMG` 压力求解器与 $10^{-12}$ 容差、经 $y^+ _ {\text{lam}} \pm 2$ 区间 $C^1$ 三次光滑过渡的 `cfSmoothEpsilonWallFunction` 以及静压出口 `prghUniformDensityHydrostaticPressure`，并在每步更新后还原完整场 $Y _ {\text{CO} _ 2} = Y' + Y _ {\text{ref}}$ 以驱动物性更新与后处理输出。由于平移变量消去了方程中的 $Y _ {\text{ref}} \nabla \cdot \phi$ 项，求解器在松弛前另行计算未平移原始组分方程的 L1 物理残差并与入口供应通量 $Y _ {\text{ref}} \dot{m} _ {\text{in}}$ 归一化，记为 `CO2 physical L1 defect / supply`。`steady-excess` 停机核查要求全部平移方程初始残差与原组分方程不平衡比同时低于 `1e-5`。

本节下表与第 6 节全部切片对应 `standard` 直接求解方案在 2,000 步迭代上限处截取的参照数据集，该算例直接求解完整 $Y _ {\text{CO} _ 2}$ 场并使用 `limitedLinear01 1` 对流格式与 `PCG`/`PBiCGStab` 线性求解器。表内第 2,000 步的压力与组分初始残差仍高于 `1e-5` 收敛目标，恰能定量展示直接求解在迭代上限处尚未彻底清洗初场的数值特征。

| 物理场方程 | 初始步残差 | 第 2,000 步残差 |
| :--- | :---: | :---: |
| 速度 $U_x$ | `1.00e+00` | `2.54e-03` |
| 速度 $U_y$ | `1.00e+00` | `2.52e-03` |
| 速度 $U_z$ | `1.00e+00` | `1.83e-03` |
| 修正压力 $p _ {\text{rgh}}$ | `8.59e-01` | `9.37e-03` |
| 显焓 $h$ | `1.00e+00` | `1.55e-03` |
| 组分 $\text{CO} _ 2$ | `1.00e+00` | `4.22e-03` |
| 辐射强度 $G$ | `1.00e+00` | `5.18e-04` |
| 湍动能 $k$ | `1.00e+00` | `2.41e-03` |
| 耗散率 $\varepsilon$ | `9.95e-01` | `1.41e-03` |

### 4.2 边界通量守恒与稀释特征

对第 `2,000` 步流场在开放边界上执行通量积分，守恒指标如下表所示。

| 守恒核验项 | 送风口 `inlet` | 回风口 `outlet` | 相对偏差或差值 |
| :--- | :---: | :---: | :---: |
| 质量流量 $\dot{m}$ | `0.22028 kg/s` | `0.22047 kg/s` | `0.0858%` |
| 质量加权平均温度 | `10.00 °C` | `19.33 °C` | `+9.33 K` |
| 面积加权平均温度 | `10.00 °C` | `19.40 °C` | `+9.40 K` |
| 面积平均密度 $\rho$ | `1.2301 kg/m³` | `1.1906 kg/m³` | `-3.21%` |
| 面积平均 $\text{CO} _ 2$ | `400.00 ppm` | `479.54 ppm` | `+79.54 ppm` |
| 反向回流面数 | `0 / 90` | `0 / 90` | 全部单向通过 |

进出口质量流量相对误差为 `0.0858%`，回风口全部 `90` 个网格面均为正值单向出流。冷新风流经房间后质量加权温度由 `10.00 °C` 升至 `19.33 °C`。按定压比热容 $c_p = 1005\text{ J/(kg K)}$ 计算，通风气流带走的净显热负荷为 $\dot{Q} _ {\text{vent}} = \dot{m} c_p (T _ {\text{out}} - T _ {\text{in}}) \approx 2,067\text{ W}$。该换热量由中央 `31.85 °C` 热体与六面 `22.0 °C` 墙体通过对流与 P1 辐射提供，此时全室体平均温度为 `18.26 °C`。

同一步的全室体积平均浓度为 `464.69 ppm`，回风口截面平均为 `479.54 ppm`，相对唯一入口 `400 ppm` 仍残余 `64.69 ppm` 与 `79.54 ppm` 的超额浓度，约为初始 `600 ppm` 超额量的 `10.8%`。全室最低与最高浓度分别为 `396.70 ppm` 与 `489.24 ppm`，局部最低值低于唯一入口 `3.30 ppm`，反映出在未完全收敛状态下有界二阶离散仍伴随轻微数值下冲。这一对照说明，质量通量收支达到 `0.1%` 量级并不能保证稳态组分场已经收敛；采用 `steady-excess` 复算至 `1e-5` 停机后，应同步核查 $Y' = Y _ {\text{CO} _ 2} - Y _ {\text{ref}}$ 的全域极值、体积均值与 `CO2 physical L1 defect / supply` 是否共同收敛至零邻域。

## 5. 切片采样与空气品质分级

![稳态解耦后处理、7 国 IAQ、Gagge 热舒适与视口切换 Grasshopper 局部画布](assets/carbonfly-01b-mech-vent-steady/gh_snippet_05_steady_post_iaq_preview.png)

后处理流程独立于上游求解。左侧由 `Construct Point`、`YZ Plane`、`Rectangle` 区间 `0 To 3.0` 乘 `0 To 3.0`、`Boundary Surfaces` 与 `Mesh Surface` 参数 `U = 24`、`V = 24` 生成 `576` 单元规则网格，滑块 `Slice X (m)` 默认位于 `1.50 m`。网格接入 `BF Post Probe Grid`，`_name_` 设为 `cf_slice`，多行面板 `CO2`、`T`、`U` 接入 `_fields_`。

与 [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md) 采用 `BF Probe Series` 逐帧回放不同，本算例将 `BF Run Carbonfly` 的 `solution` 端口接入 `BF Run PostProcess` 的 `_case_dir` 端口，`probe_cloud` 接入 `samplers_` 端口。打开 `Run Post` 后提取最新步终态结果并从 `result_json` 输出。落入中央热体 $[1.05, 1.95]^2\text{ m}$ 内的 `64` 个网格面心保留原始索引位置置空，其余 `512` 个流体格点返回有效值。

下游分流至两条支路并共享左下角 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`，前者对应 Ladybug 默认 `Original` 蓝绿黄红渐变色带。上方支路将 `result_json` 接入 `BF Load Probe Result`，下拉列表 `CFD Field` 切换 `CO2 (mass frac)`、`Air Temp (C)` 与 `Velocity (U)`，`Arrow Scale` 默认 `0.00`，`color_mode_` 设为 `1` 以启用连续平滑插值，该端口枚举包含 `0` 单元常色、`1` 连续平滑插值、`2` 格心点保留与 `3` 邻域平滑显示。

下方支路接入 `BF Carbonfly IAQ Comfort`，`co2_unit_` 设为 `mass_fraction` 以执行 $Y _ {\text{CO} _ 2}$ 至 `ppmv` 换算。`IAQ Standard` 默认选中 `EN 16798-1 (EU)`，支持切换日本 `LEHB`、新加坡 `SS 554`、香港 `HK EPD`、德国 `UBA`、马来西亚 `DOSH` 与巴西 `NBR`。

其余输入设为 `_outdoor_co2_ = 400`、`_rh_ = 50.0`、`_met_ = 1.2`、`_clo_ = 0.5` 与 `_position_ = sitting`，并行计算 Gagge 双节点模型的 `SET`、`PMV`、`T_skin` 与 `T_core`。

最右侧 `Stream Filter` 由 `Preview Layer` 在边界着色 `0`、物理场切片 `1` 与 IAQ 热舒适 `2` 之间切换，经 `IAQ / Comfort Metric` 选择 `LB Preview VisualizationSet` 的显示字段。

## 6. 第 2,000 步的流场与热舒适

### 6.1 切片场量、IAQ 分级与热舒适统计

以下四张 $X = 1.5\text{ m}$ 处的 `YZ` 垂直切片图由 Ladybug Tools 无头管线导出，采用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1`。横轴 $Y \in [0, 3.0]\text{ m}$，纵轴 $Z \in [0, 3.0]\text{ m}$。顶部左侧蓝段为送风口 $Y \in [0.3, 0.9]\text{ m}$，右侧红段为回风口 $Y \in [1.8, 2.4]\text{ m}$，中央留白为置空的 `64` 个热体固体单元。

![X 等于 1.5 米 YZ 切片稳态温度场 Ladybug Tools 可视化图](assets/carbonfly-01b-mech-vent-steady/field_T.svg)

![X 等于 1.5 米 YZ 切片稳态风速幅值场 Ladybug Tools 可视化图](assets/carbonfly-01b-mech-vent-steady/field_U.svg)

![X 等于 1.5 米 YZ 切片稳态二氧化碳浓度场 Ladybug Tools 可视化图](assets/carbonfly-01b-mech-vent-steady/field_CO2.svg)

![X 等于 1.5 米 YZ 切片稳态标准有效温度 SET Ladybug Tools 可视化图](assets/carbonfly-01b-mech-vent-steady/field_SET.svg)

四张切片呈现冷射流下冲、贴地扩散、热体羽流抬升与顶回风抽吸构成的主循环。`10.0 °C` 低温射流沿 $Y \in [0.3, 0.9]\text{ m}$ 穿透房间高度，核心向下分速度极值达 `U_z = -0.411 m/s`，核心速度 `0.413 m/s`，切片最低气温 `13.44 °C` 位于房间下部。冷射流撞击地板后向南北两侧偏转铺展，西南角近地处出现全切片最高风速 `0.520 m/s`。

中央 `31.85 °C` 热体上方 $Y \in [1.05, 1.95]\text{ m}$、 $Z > 1.95\text{ m}$ 区域形成上升浮力羽流，最高上升分速度 `U_z = +0.174 m/s`，区域均温 `19.29 °C`，峰值 `20.88 °C`。热体北侧中下部 $Y \in [2.1, 2.9]\text{ m}$、 $Z \in [0.4, 1.4]\text{ m}$ 为低速滞止区，风速低于 `0.08 m/s`。全切片 `512` 个有效格点与活动区 $0.1 \le Z \le 1.8\text{ m}$ 内 `264` 个有效点的统计结果见下表。

| 评估指标 | 切片最小值 | 切片均值 | 切片最大值 | 切片 P95 | 活动区均值 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 空气温度 $T$ | `13.44 °C` | `18.37 °C` | `20.88 °C` | `20.00 °C` | `18.16 °C` |
| 风速幅值 $\lvert \mathbf{U} \rvert$ | `0.020 m/s` | `0.143 m/s` | `0.520 m/s` | `0.279 m/s` | `0.123 m/s` |
| 二氧化碳 $\text{CO} _ 2$ | `426.7 ppm` | `465.0 ppm` | `479.8 ppm` | `475.0 ppm` | `464.4 ppm` |
| 标准有效温度 `SET` | `10.33 °C` | `17.47 °C` | `20.15 °C` | `19.25 °C` | `17.31 °C` |
| 双节点 `PMV` | `-1.80` | `-0.72` | `-0.40` | `-0.50` | `-0.74` |
| 皮肤温度 $T _ {\text{skin}}$ | `28.22 °C` | `30.86 °C` | `32.20 °C` | `31.71 °C` | `30.77 °C` |
| 核心温度 $T _ {\text{core}}$ | `36.80 °C` | `36.84 °C` | `36.85 °C` | `36.85 °C` | `36.84 °C` |

$\text{CO} _ 2$ 切片中，`426.7` 至 `452 ppm` 的低浓度区位于左侧下冲射流与地板壁面射流带，热体周边与上部回风区浓度处于 `466` 至 `479.8 ppm`。全部 `512` 个有效格点均低于 EN 16798-1 第一类上限 `950 ppm`，七套国际标准的切片占比如下。

| IAQ 标准体系 | 最优等级名称 | 切片占比 |
| :--- | :---: | :---: |
| `EN 16798-1 (EU)` | `Category I` | `100.0%` |
| `LEHB (JP)` | `Acceptable` | `100.0%` |
| `SS 554 (SG)` | `Acceptable` | `100.0%` |
| `HK EPD` | `Excellent Class` | `100.0%` |
| `UBA (DE)` | `Hygienically safe` | `100.0%` |
| `DOSH (MY)` | `Acceptable` | `100.0%` |
| `NBR (BR)` | `Acceptable` | `100.0%` |

在 `1.2 met` 代谢率、`0.5 clo` 服装热阻与 `50%` 相对湿度条件下，全切片平均 `SET` 为 `17.47 °C`、`PMV = -0.72`，活动区平均 `SET` 为 `17.31 °C`、`PMV = -0.74`。

左侧冷射流下冲及地板撞击区叠加低温与 `0.25` 至 `0.52 m/s` 风速，局部 `SET` 降至 `10.33` 至 `15.11 °C`，`PMV` 达 `-1.80`，皮肤温度降至 `28.22 °C`。热体右侧及中上部 `SET` 位于 `18.0` 至 `20.15 °C`，`PMV` 约为 `-0.5` 至 `-0.4`。

引入人员呼气污染源的稳态算例见 [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)，射流混合验证与建筑能耗边界耦合分别见 [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md) 与 [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)。

### 6.2 计算假设与边界限制

本算例网格由 `0.25 m` 背景单元与 `2` 至 `3` 级局部加密构成，总单元数为 `19,774`，未开展多套加密网格的网格独立性对比，且近壁区域依赖标准壁面函数估算对流换热而未生成棱柱边界层。

第 4 节与第 6 节的流场与统计数据取自无室内人体污染源的 `standard` 2,000 步固定上限参照算例，若需获得严格满足 `1e-5` 残差与物理守恒的稳态组分均衡场，应在 `_numerics_` 中启用 `steady-excess`。在热舒适后处理阶段，`BF Carbonfly IAQ Comfort` 默认将各采样点的平均辐射温度取为局部空气温度以驱动 Gagge 双节点模型计算。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow for Grasshopper and OpenFOAM* (`RWTH-E3D/carbonfly`). [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings addressing indoor air quality, thermal environment, lighting and acoustics*.
- Gagge, A. P., Stolwijk, J. A. J., & Nishi, Y. (1971). An effective temperature scale based on a simple model of human physiological regulatory response. *ASHRAE Transactions*, 77(1), 247–262.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). A standard predictive index of human response to the thermal environment. *ASHRAE Transactions*, 92(2B), 709–731.

## 相关页面

- [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md)
- [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)
- [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md)
- [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)
- [案例总览](Case-Index.md)

# 稳态方柱绕流

将受限槽道中的圆柱替换为边长等于圆柱直径的方柱，障碍物的迎风投影面积与通道最小通流截面积均保持完全一致，但绕流阻力、升力偏置与尾流长度却发生显著跃升。圆柱两侧的最小间隙仅在通过圆心的单一横断面上出现，而方柱两侧的收缩窄缝则沿整个迎风至背风边长持续延伸，同时四个 90 度几何尖角彻底改变了边界层的加速、剪切与分离行为。

本例在雷诺数 $Re = 20$ 下与同槽道圆柱绕流展开严格对照。画布确保来流速度剖面、偏心距、网格单元规模与气动力归一化参数完全对齐，在相同后处理坐标系下比较升阻力系数、迎风驻点压差与柱后回流长度。

本文以 [`examples/grasshopper/benchmarks/03_square_post.gh`](../examples/grasshopper/benchmarks/03_square_post.gh) 为对象，沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的槽道尺寸、抛物线入口、15 块 O-Grid 拓扑与 `14,000` 单元规模，记录截面由圆形转为方形后的物理机理差异与数值分析。

## 1. 物理问题与控制方程

### 计算域与偏心设置

计算域为长 $L = 2.2\text{ m}$、高 $H = 0.41\text{ m}$ 的矩形平面槽道，覆盖 $x \in [0, 2.2]\text{ m}$ 与 $y \in [0, 0.41]\text{ m}$。方柱边长 $D = 0.1\text{ m}$，通道阻塞比 $\beta = D / H \approx 0.244$，几何中心位于 $(0.20, 0.20)\text{ m}$，实体占据 $x \in [0.15, 0.25]\text{ m}$ 与 $y \in [0.15, 0.25]\text{ m}$。

槽道几何中线为 $y = 0.205\text{ m}$，方柱同样向下偏心 $0.005\text{ m}$，使得上方通流净宽为 $0.16\text{ m}$，下方通流净宽为 $0.15\text{ m}$。与圆柱仅在 $x = 0.20\text{ m}$ 处达到最小间隙不同，方柱的非对称上下窄缝沿整个 $x \in [0.15, 0.25]\text{ m}$ 侧面维持恒定收缩，在整段 `0.10 m` 长度上持续放大上下通道的黏性压降与静压不对称性。

> [!NOTE]
> 二维平面网格沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后两个端面自动设为 `empty` 边界以屏蔽展向通量与梯度，全计算域包含 `inlet`、`outlet`、`walls`、`body` 与 `frontAndBack` 五个边界补丁。

### 控制方程、运动压力与气动力定义

流体为常物性、等温、不可压缩牛顿流体，运动黏度 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。在不可压缩求解器 `incompressibleFluid` 中，符号 $p = p_{\text{static}} / \rho_{\infty}$ 表示除以常参考密度 $\rho_{\infty}$ 后的运动压力，量纲为 $\text{m}^2/\text{s}^2$。稳态层流由质量守恒与动量守恒方程支配。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 施加充分发展平行板层流抛物线速度剖面。由上下固壁无滑移二次分布 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$ 及截面平均流速关系 $\bar{U} = \frac{2}{3}U_{\max}$（即 $U_{\max} = 1.5\bar{U}$）展开，以底壁 $y = 0$ 为原点可写为平均流速 $\bar{U} = 0.2\text{ m/s}$（中线峰值 $U_{\max} = 0.3\text{ m/s}$）与无量纲速度倍率 $f(y)$ 的乘积，竖向分速度与法向压力梯度均为零。

$$u_x(0, y) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = 2.92682926829\,y - 7.13860797145\,y^2, \qquad u_y = 0, \qquad \frac{\partial p}{\partial n} = 0$$

出口截面 $x = 2.2\text{ m}$ 设定零参考运动压力 $p = 0$ 与防回流速度边界条件 `inletOutlet`，上下槽道壁与方柱四个表面施加无滑移条件 $\mathbf{u} = \mathbf{0}$。以方柱特征边长 $D$ 与入口截面平均流速 $\bar{U}$ 定义的雷诺数为 20。

$$Re = \frac{\bar{U}D}{\nu} = \frac{0.2 \times 0.1}{0.001} = 20$$

对于阻塞比 $\beta \approx 0.244$ 的槽道受限方柱绕流，转入周期性卡门涡街的临界雷诺数高于 50（Breuer 等，2000），因此 $Re = 20$ 位于稳定的定常附着双涡区。

记 $\mathbf{n}$ 为由方柱表面 `body` 指向流体域的单位外法向矢量，沿阻力方向 $\mathbf{e}_D = (1, 0, 0)$ 与升力方向 $\mathbf{e}_L = (0, 1, 0)$ 的气动力系数以迎风投影面积 $A_{\text{ref}} = D d_z = 0.001\text{ m}^2$ 与平均流速 $\bar{U} = 0.2\text{ m/s}$ 归一化如下。

$$C_D = \frac{2F_D}{\rho_{\infty} \bar{U}^2 A_{\text{ref}}} = \frac{2}{\bar{U}^2 A_{\text{ref}}} \int_S \left(-p\mathbf{n} + \nu \left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right) \cdot \mathbf{n}\right) \cdot \mathbf{e}_D \, dS$$

$$C_L = \frac{2F_L}{\rho_{\infty} \bar{U}^2 A_{\text{ref}}} = \frac{2}{\bar{U}^2 A_{\text{ref}}} \int_S \left(-p\mathbf{n} + \nu \left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right) \cdot \mathbf{n}\right) \cdot \mathbf{e}_L \, dS$$

OpenFOAM `forceCoeffs` 在不可压缩模式下采用 `rho rhoInf`（默认 `rhoInf = 1.225 kg/m³`），参考密度 $\rho_{\infty}$ 在合力积分分子与归一化分母中精确约去，与上述基于运动压力和运动黏度的表面积分严格一致。

## 2. 方柱周围的分块与边界

在米制单位 Rhino 8 文档中打开 [`03_square_post.gh`](../examples/grasshopper/benchmarks/03_square_post.gh) 后，全部网格、求解与后处理开关默认关闭。画布由左至右依次构建方柱扇区、绑定边界并生成挤出网格。

### 参数化方柱扇区与拓扑

本案例沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的 15 块共面四边形布局，围绕障碍物布置 4 块环向 O-grid 扇区，外围拼接 11 块正交矩形块。由于方柱四条边界均为直线段，围绕方柱的每一块 O-grid 扇区由弧边扇区转为精确的等腰梯形。

以底部扇区为例，原生 Grasshopper 使用四个 `Line` 组件构造边界。方柱底边自 `(0.15, 0.15, 0)` 至 `(0.25, 0.15, 0)`，外框底边自 `(0.1, 0.1, 0)` 至 `(0.3, 0.1, 0)`，两条 45 度径向斜边分别自 `(0.15, 0.15, 0)` 至 `(0.1, 0.1, 0)` 与自 `(0.25, 0.15, 0)` 至 `(0.3, 0.1, 0)`。四条直线接入 `Edge Surface` 的 `A` 至 `D` 端口围成平面曲面，再经 `Mesh Surface` 以 `U = 1` 与 `V = 1` 生成单块拓扑四边形。

![原生 Grasshopper 参数化构建方柱 O-Grid 扇区局部画布](assets/benchmark-03-square-post/gh_snippet_01_square_sector.png)

将 4 块梯形扇区与外围 11 块矩形块拼合为 `O-Grid Quads` 网格，并提取 `Wall Edges`、`Outlet Edges`、`Inlet Edges` 与方柱四条直边 `Square Edges`。下方 Ladybug Tools 平面拓扑图标出了 15 块四边形与四组边界曲线的空间位置，橙色方框对应 `Square Edges` 容器。

![方柱十五块 O-Grid 四边形与四组边界曲线平面拓扑图](assets/benchmark-03-square-post/geom_edges_top.svg)

### 抛物线入口与边界绑定

抛物线入口沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的解耦结构，在同一槽道高度下调整来流速度时无需重算多项式系数，且基准速度矢量 `U_in` 可直接复用于 `BF Force Coefficients` 归一化。面板 `0.2` 接入原生 `Unit X` 输出 `(0.2, 0, 0)` 并连入 `BF Inlet` 的 `_velocity` 端口。

随后 `BF Inlet` 的 `bc` 输出、原生 `Unit Y` 轴向矢量 `(0, 1, 0)` 与升幂系数面板 `0`、`14.6341463415`、`-35.6930398572` 依次连入 `BF Velocity Profile` 的 `_inlet`、`_axis` 与 `_factors` 端口，生成 `Parabolic Inlet`。三个数值由 $c_0 = 0$、$c_1 = 6 / H$ 与 $c_2 = -6 / H^2$（$H = 0.41\text{ m}$）算得，多项式求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 为无量纲速度倍率，而三个升幂系数在米制坐标下的量纲依次为 $1$、$\text{m}^{-1}$ 与 $\text{m}^{-2}$。`positions_` 与 `origin_` 留空表示以底壁 $y = 0$ 为原点启用解析多项式模式，写出算例时与 `(0.2, 0, 0)` 相乘生成 OpenFOAM `fixedProfile`（`polynomial`）入口边界。

![四组边界曲线与物理条件绑定 Grasshopper 局部画布](assets/benchmark-03-square-post/gh_snippet_02_edge_boundaries.png)

四条并行 `BF Edge Boundary` 支路完成曲线与补丁绑定。第一条将 `Wall Edges`、面板 `walls` 与无滑移 `BF Wall` 绑定，第二条将 `Outlet Edges`、面板 `outlet` 与零参考压 `BF Outlet` 绑定，第三条将 `Inlet Edges`、面板 `inlet` 与 `Parabolic Inlet` 绑定，第四条将 `Square Edges`、面板 `body` 与 `BF Wall` 绑定。四组输出经 `Merge` 汇总为 `Boundaries`。

### 轴测几何与边界核查

经 `BF Visualize by BC` 与 Ladybug Tools `VisualizationSet.to_svg` 导出的三维轴测图如下所示，包含左侧入口、右侧出口、上下槽道壁、方形障碍物开孔以及前后单层 `empty` 盖板。方柱四条边界曲线在挤出后均完整映射至 `body` 补丁。

![方柱计算域与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-03-square-post/geom_bc_iso.svg)

## 3. 结构化 O-Grid 挤出网格与质量评估

### 三向加密引导与模型装配

画布沿用 15 块 O-grid 的三向结构化拓扑传递机制，在周向、径向与尾流方向指定引导边。下图高亮标出了 `Around Strip`、`Radial Strip` 与 `Wake Strip` 对应的几何边。

![方柱三向加密引导边在 O-Grid 拓扑中的位置示意图](assets/benchmark-03-square-post/geom_grading_strips.svg)

![三向加密引导与二维挤出建模 Grasshopper 局部画布](assets/benchmark-03-square-post/gh_snippet_03_mesh_and_model.png)

左侧并列三个 `BF Edge Grading` 组件。蓝色 `Around Strip` 连接滑块 `Around Cells` 与面板 `1.0`，取值 `28`、范围 12 至 48，使方柱每条边均分 28 格、四周合计 112 格，单格边长约 `0.00357 m`。

红色 `Radial Strip` 连接滑块 `Radial Cells` 与拉伸比 `5.0`，取值 `18`、范围 8 至 36，按 OpenFOAM `simpleGrading` 末首格比 `5.0` 向方柱四壁逐层加密。绿色 `Wake Strip` 连接滑块 `Wake Cells` 与末首格比 `2.6`，取值 `168`、范围 60 至 240，覆盖长 `1.80 m` 的回流尾迹区并向出口渐宽。三条支路经 `Merge` 汇总为 `Gradings`。

中央 `BF Extruded Mesh` 接收 `O-Grid Quads`、`Boundaries`、回退尺度 `0.007429`、单层厚度 `0.01` 与 `Gradings`，在 `n_cells` 端口反馈总单元数 `14000`。其中 `0.007429` 按 $2.08D / 28$ 换算得到，源于边长 $2D = 0.20\text{ m}$ 的 O-grid 外方框按 `28` 格划分所得格宽 $2D / 28 \approx 0.007143\text{ m}$ 留出约 `4%` 裕量。当三条 `BF Edge Grading` 沿拓扑连通带覆盖周向、径向与尾流结构带后，其余四条未指定外围结构带（三段 `0.10 m` 与上方偏心 `0.11 m`）由 `_cell_size` 兜底，按最长边除以回退尺度向上取整自动分为 `14`、`14`、`14` 与 `15` 格，保持与圆柱算例完全一致的 `14,000` 单元规模。下游 `BF Model` 接收 `faces` 与 `mesh_settings`，将 `_study_type_` 设为 `indoor`、`_name_` 设为 `03_square_post`。

### 网格形态与质量对比

ParaView 无头渲染 `Surface With Edges` 平行投影视图如下，四块梯形 O-grid 扇区贴合方柱四条直边与四个 90 度尖角，径向网格向外平滑展开并与外围正交矩形网格对接。

![全通道方柱 O-Grid 计算网格 ParaView 无头渲染图](assets/benchmark-03-square-post/mesh_full.png)

![方柱周边 O-Grid 径向加密区 ParaView 无头渲染图](assets/benchmark-03-square-post/mesh_zoom.png)

下表汇总了方柱网格 `checkMesh` 质量统计与 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 参考值以及五个补丁的面数。方柱四个 90 度尖角构成曲率奇点，迫使径向分界线沿 45 度对角线发散，贴体网格在角点处完成 90 度急剧转向，因此最大非正交角、平均非正交角、最大扭曲度与最大长宽比均高于同规模圆柱网格。全部指标仍处于有限体积求解安全阈值内，失败检查数为 `0`。

| 检查指标 | 方柱计算值 | 圆柱参考值 |
| :--- | :---: | :---: |
| 六面体单元数 | `14,000` | `14,000` |
| 总面数 | `56,337` | `56,337` |
| 总顶点数 | `28,674` | `28,674` |
| 最大非正交角 | `43.958°` | `42.649°` |
| 平均非正交角 | `10.318°` | `7.140°` |
| 最大扭曲度 | `1.6315` | `0.4853` |
| 最大长宽比 | `4.2345` | `2.4512` |
| 最小单元体积 | `3.9871e-08 m³` | `3.1547e-08 m³` |
| 失败检查数 | `0` | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet` | `patch` | `57` |
| `outlet` | `patch` | `57` |
| `walls` | `wall` | `448` |
| `body` | `wall` | `112` |
| `frontAndBack` | `empty` | `28,000` |

## 4. 气动力积分与稳态层流求解

![气动力积分与不可压缩稳态求解 Grasshopper 局部画布](assets/benchmark-03-square-post/gh_snippet_04_forces_and_solve.png)

### 力系数与求解参数

左侧 `BF Force Coefficients` 将方柱边界 `body` 接入 `_patches`，基准来流矢量 `U_in` 即 `(0.2, 0, 0)` 接入 `_velocity`，特征边长 `0.1` 接入 `_length`，参考迎风面积 `0.001` 接入 `_area`。

面板 `0.2`、`0.2` 与 `0.005` 经 `Construct Point` 构造轴线中点 `(0.2, 0.2, 0.005)` 接入 `center_`，其中 $z = 0.005\text{ m}$ 位于单层挤出厚度 $d_z = 0.01\text{ m}$ 的展向中面。`lift_` 留空默认以世界 $+Y$ 为升力正方向，输出 `forces` 送往求解器。

中央 `BF Incompressible Recipe` 接收 `BF Model`，设定运动黏度 `_nu_` 为 `0.001`、最大迭代步 `_end_time_` 为 `2500`、写盘间隔 `interval_` 为 `250`、保留目录数 `keep_` 为 `2`。`time_step_` 与 `turbulence_` 保持留空，按稳态 SIMPLE 算法与纯层流二阶中心格式（`div(phi,U)` 为 `Gauss linear`，`laplacian` 为 `Gauss linear corrected`，残差判据 `U < 1e-7`、`p < 1e-6`）求解。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，实现算例写盘与求解分离，其中 `run_` 取 `False` 或 `0` 待机、`True` 或 `1` 启动交互式监控控制台、`2` 为静默后台运行。

### 收敛历程与圆柱绕流机理对比

`Run CFD` 切为 `True` 后，初始残差从第 5 步的 $U_x = 7.30 \times 10^{-2}$、$U_y = 1.67 \times 10^{-1}$ 与 $p = 7.12 \times 10^{-1}$ 单调下降。

至第 553 步残差收敛于 $U_x = 4.76 \times 10^{-8}$、$U_y = 9.91 \times 10^{-8}$ 与 $p = 5.31 \times 10^{-8}$ 并自动停机，代数迭代截断误差已压制至 $10^{-8}$ 量级，末段连续五步的阻力与升力系数稳定至小数点后六位。

右侧 `BF Read Forces` 输出稳态阻力系数 $C_D = 7.335029$ 与升力系数 $C_L = 0.099561$。下表将关键流动指标与同通道、同雷诺数 $Re = 20$、同网格规模的 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 并列对比。

| 物理量 | 方柱计算值 | 圆柱基准值 | 相对变化 |
| :--- | :---: | :---: | :---: |
| 收敛迭代步数 | `553` | `550` | `+0.5%` |
| 阻力系数 $C_D$ | `7.335029` | `5.571339` | `+31.7%` |
| 升力系数 $C_L$ | `0.099561` | `0.010846` | `9.18 倍` |
| 回流区长度 $L_a$ | `0.106 m` | `0.080 m` | `+32.5%` |
| 通道峰值流速 | `0.4268 m/s` | `0.4045 m/s` | `+5.5%` |
| 近壁前后驻点压差 | `0.1271 m²/s²` | `0.1103 m²/s²` | `+15.2%` |
| 进出口流量相对误差 | `0.0234%` | `0.0190%` | 均低于 `0.03%` |

表中差异集中反映了尖角固定分离与曲率诱导移动分离两类钝体边界层机理的本质分野。对于圆柱，连续光滑的弧面使迎风边界层沿表面平缓加速并在肩部下游逐步转入逆压梯度，分离点并非由几何位置锁定，而是由壁面切应力 $\tau_w = \mu (\partial u_s / \partial n)_w = 0$ 与局部逆压梯度平衡决定的移动分离点；在 $Re = 20$ 低雷诺数下，圆柱边界层黏性抵抗逆压能力较强，分离点显著靠后，尾迹相对收窄，回流区长度仅 `0.080 m`（$0.80D$）。

对于方柱，迎风整块竖直平面直接正面阻滞来流，并在前缘上下两个 90 度尖角处迫使流体急剧转向，诱发强烈的局部负压吸力核与更高强度的剪切层涡量。在 $Re = 20$ 的黏性主导状态下，紧贴方柱上下侧面的流向速度仍维持正向、尚未在前角即刻形成大尺度侧壁分离泡，但流体抵达背风后缘两个 90 度直角时无法继续贴附，分离点被几何尖角严格锚定于后缘，使得分离剪切层初始宽度等于整条边长 $D$，显著延缓下游尾迹闭合，回流区长度随之拉长至 `0.106 m`（$1.06D$），较圆柱增加 `32.5%`。

从总阻力构成视角看，方柱阻力系数较圆柱高出 `31.7%`，而前后近壁两点采样压差仅高出 `15.2%`，这一差距源于压差形阻分布与黏性摩擦阻力的双重贡献。总阻力 $F_D = F_{D,p} + F_{D,v}$ 并非仅由前后两点压差按比例决定，一方面方柱整个 `0.10 m` 宽的迎风平壁承受接近驻点的高压载荷，而非像圆柱那样随表面法向偏转迅速卸压，显著抬升了积分压差阻力；另一方面，方柱在 $x \in [0.15, 0.25]\text{ m}$ 整段 `0.10 m` 长度上维持上方 `0.16 m`、下方 `0.15 m` 的最窄缝隙，高速绕流沿整块平直上下侧面持续产生高强度壁面黏性剪切，进一步推高了黏性摩擦阻力占比与通道总压损。

同样的机制也解释了升力系数的放大效应。两种障碍物均向下偏心 `0.005 m`，但方柱将非对称上下窄缝由圆柱的单一截面延展为长 `0.10 m` 的平行收缩通道，上下表面不对称静压差在更大流向长度上累积积分，使升力系数由圆柱的 `0.010846` 跃升至 `0.099561`，约为圆柱的 `9.18` 倍。因圆柱基线升力接近零，解读倍数时应同时对照两者的绝对增量 `0.088715`。若需将截面形状效应与偏心效应解耦，可保持入口剖面与网格分段不变并将方柱中心移至对称中线 $y = 0.205\text{ m}$ 复算，理想对称稳态解的升力应趋近于零。

第 `553` 步入口单宽流量为 `0.081976 m²/s`，出口为 `0.081995 m²/s`，守恒相对误差为 `0.0234%`。入口采样速度相对抛物线公式的最大偏差为 `4.26e-04 m/s`。

## 5. 采样平面与方柱内部的空值

![解耦后置探针采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/benchmark-03-square-post/gh_snippet_05_postprocess_vis.png)

采样网格位于展向中面 $z = 0.005\text{ m}$，由 `XY Plane`、`Rectangle` 范围 `0 To 2.2` 与 `0 To 0.41`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 220` 与 `V = 41` 生成 `9,020` 个 `0.01 m` 乘 `0.01 m` 规则单元，对应图件左侧的 `Probe Mesh (220x41)`。该网格接入 `BF Post Probe Grid` 的 `_geo` 端口，配合名称 `probe_grid` 与字段面板 `U`、`p`、`omegaZ` 生成 `probe_cloud`。

> [!NOTE]
> 规则采样步距 `0.01 m` 恰好整除方柱边长 `0.10 m`，落入 $x \in [0.15, 0.25]\text{ m}$ 与 $y \in [0.15, 0.25]\text{ m}$ 实体内部的单元数恰好为 `100`，较 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 多出 `20` 个角区单元。后置提取阶段严格保持数组索引顺序并将内部 `100` 个单元置空，剩余 `8,920` 个有效流体单元进入可视化。

`case_dir` 与 `probe_cloud` 接入 `BF Probe Series`，其 `run_` 端口支持 `False` 或 `0` 待机、`True` 或 `1` 交互式控制台提取以及 `2` 静默后台提取。`Run Post` 切为 `True` 后提取结果列表 `results`，经 `List Item` 与滑块 `Frame` 选定收敛帧送入 `BF Load Probe Result` 的 `_probe_result` 端口。

值列表 `Field` 提供 `U`、`p` 与 `omegaZ` 选项，面板 `1` 接入 `color_mode_`。`color_mode_` 支持 `0` 单元常色、`1` 连续平滑、`2` 格心点着色与 `3` 邻域平滑四种着色模式，本案选 `1` 以平滑呈现剪切层与尾迹梯度同时不对原始极值施加额外邻域滤波。`LB Color Range` 索引 `0` 默认彩虹色带经 `LB Legend Parameters` 连入 `legend_par_`，最终由 `LB Preview VisualizationSet` 呈现于视口。

## 6. 尖角压力与柱后回流

以下三张切片图采用 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1`，经 Ladybug Tools `VisualizationSet.to_svg` 无头导出。方柱内部 `100` 个无效探针单元在切片中自动留白。

![方柱绕流速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-03-square-post/field_U.svg)

![方柱绕流运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-03-square-post/field_p.svg)

![方柱绕流展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-03-square-post/field_omegaZ.svg)

### 速度场与回流区

抛物线来流抵达迎风平面前缘后减速停滞，上下绕流经前缘 90 度尖角向通道中央挤压加速。规则探针测得的峰值流速 `0.4268 m/s` 位于上方前角下游附近 `(0.155, 0.285) m`，高于 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的 `0.4045 m/s`。

沿 $y = 0.205\text{ m}$ 格心采样线（位于方柱几何中心 $y = 0.200\text{ m}$ 上方半格处），背风负向流向速度持续至 $x = 0.355\text{ m}$，经相邻格心线性插值在 $x = 0.3560\text{ m}$ 处转为正向，对应回流区长度 $L_a = 0.106\text{ m}$。进入下游长直管段后，黏性扩散逐步抹平尾流速度亏损，剖面重新向平行板抛物线恢复。

### 压力场与展向涡量

迎风平面形成宽广的高压驻点区，近壁格心 `(0.145, 0.205) m` 处运动压力峰值为 `0.1404 m²/s²`。前缘两个 90 度尖角外侧因流体绕角急剧加速诱发局部低压吸力核，最低运动压力降至 `-0.0344 m²/s²`，位于 `(0.155, 0.255) m`。背风近壁格心 `(0.255, 0.205) m` 处静压为 `0.0134 m²/s²`，探针前后压差 `0.1271 m²/s²` 较圆柱绕流高出 `15.2%`。

展向涡量高度集中于两个前缘尖角外侧，并沿上下侧面与后缘向后延伸为平直正负剪切层。规则探针采样极值分别为 `(0.145, 0.255) m` 处的 `-40.29 s⁻¹` 与 `(0.145, 0.145) m` 处的 `+39.79 s⁻¹`，绝对值较圆柱的 `-35.58 s⁻¹` 与 `+35.14 s⁻¹` 增大约 `13%`。受 `0.005 m` 向下偏心影响，全场平均涡量为微弱负值 `-9.06e-05 s⁻¹`，尾迹未见交替脱涡。

需严格区分体网格离散误差与后处理采样截断误差，由于 `220` 乘 `41` 规则探针网格面心距方柱迎风面 $x = 0.15\text{ m}$、背风面 $x = 0.25\text{ m}$ 以及上下侧面 $y = 0.15\text{ m}$ 与 $0.25\text{ m}$ 均存在 `0.005 m` 半格距偏移，切片中读出的尖角负压峰、近壁涡量极值与两点压差均受采样空间偏移截断，而体网格壁面积分给出的 $C_D$ 与 $C_L$ 则主要受角点处体网格非正交角、扭曲度与首层厚度的空间离散精度控制。

## 7. 计算假设与局限

> [!NOTE]
> 本算例基于 `14,000` 单元单套 O-Grid 网格完成同条件对比，尚未执行尖角局部加密与多级网格独立性研究。方柱四个 90 度尖角在连续介质方程中属于几何曲率奇点，角点邻域的压力吸力峰与剪切涡量极值对首层径向网格厚度以及角点处网格扭曲度（当前 `1.6315`）较为敏感。此外，当前稳态配置仅适用于低于脱涡临界雷诺数的流动状态。

与锐角锚定分离相关的另一类内部几何流动可参见 [二维后向台阶流动](Case-Classic-01-Backward-Step.md)，更高雷诺数下的周期脱涡现象参见 [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)。

## 参考文献

- Breuer, M., Bernsdorf, J., Zeiser, T., & Durst, F. (2000). *Accurate computations of the laminar flow past a square cylinder based on two different methods lattice-Boltzmann and finite-volume*. International Journal of Heat and Fluid Flow, 21(2), 186–196. DOI [`10.1016/S0142-727X(99)00081-8`](https://doi.org/10.1016/S0142-727X(99)00081-8).
- Schäfer, M., & Turek, S. (1996). *Benchmark Computations of Laminar Flow Around a Cylinder*. In Flow Simulation with High-Performance Computers II, Notes on Numerical Fluid Mechanics, Vol. 52, pp. 547–566. DOI [`10.1007/978-3-322-89849-4_39`](https://doi.org/10.1007/978-3-322-89849-4_39).

## 相关页面

- [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md)
- [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)
- [二维后向台阶流动](Case-Classic-01-Backward-Step.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

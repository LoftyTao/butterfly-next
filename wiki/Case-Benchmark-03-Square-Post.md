# 稳态方柱绕流

把圆柱换成边长等于圆柱直径的方柱，迎风投影面积与最小通流面积都保持不变，绕流阻力却有明显变化。圆柱两侧的间隙只在通过圆心的断面最小，方柱两侧的窄通道则从前缘一直延伸到后缘。气流绕过锐角时的加速和柱后回流，都受这段几何差异影响。

本例在雷诺数 `20` 下比较两种构型。先在画布上确认来流、偏心距和力系数的归一化参数一致，再沿相同的下游方向读取回流长度。

本文以 [`examples/grasshopper/benchmarks/03_square_post.gh`](../examples/grasshopper/benchmarks/03_square_post.gh) 为对象，沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的槽道尺寸、入口、O-Grid 拓扑与 14,000 单元规模，记录几何替换后的计算与物理对比。

## 1. 物理问题与控制方程

### 计算域与偏心设置

计算域为长 $L = 2.2\text{ m}$、高 $H = 0.41\text{ m}$ 的矩形平面槽道，覆盖 $x \in [0, 2.2]\text{ m}$ 与 $y \in [0, 0.41]\text{ m}$。方柱边长 $D = 0.1\text{ m}$，中心位于 $(0.20, 0.20)\text{ m}$，实体占据 $x \in [0.15, 0.25]\text{ m}$ 与 $y \in [0.15, 0.25]\text{ m}$。

槽道中线为 $y = 0.205\text{ m}$，方柱同样向下偏心 $0.005\text{ m}$。方柱上方通道净宽为 $0.16\text{ m}$，下方净宽为 $0.15\text{ m}$。该非对称间隙沿整个 $0.10\text{ m}$ 侧面维持收缩，放大了上下绕流的压差差异。

> [!NOTE]
> 二维平面网格沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后两面自动设为 `empty` 边界消除展向通量。整个计算域包含 `inlet`、`outlet`、`walls`、`body` 与 `frontAndBack` 五个边界补丁。

### 控制方程与边界条件

流体为常物性、等温、不可压缩牛顿流体，运动黏度 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。稳态流动满足连续性与动量方程，其中 $p$ 为运动压力，单位为 $\text{m}^2/\text{s}^2$。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 施加充分发展平行板层流抛物线速度剖面。由平行板抛物线 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$ 与截面平均流速关系 $\bar{U} = \frac{2}{3}U_{\max}$（即 $U_{\max} = 1.5\bar{U}$）展开，可写为平均流速 $\bar{U} = 0.2\text{ m/s}$（峰值 $U _ {\max} = 0.3\text{ m/s}$）与无量纲速度倍率 $f(y)$ 的乘积，竖向速度与法向压力梯度均为零。

$$u_x(0, y) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = 2.92682926829\thinspace y - 7.13860797145\thinspace y^2, \quad u_y = 0, \quad \frac{\partial p}{\partial n} = 0$$

出口截面 $x = 2.2\text{ m}$ 给定参考静压 $p = 0$，上下槽道壁与方柱四面施加无滑移条件 $\mathbf{u} = \mathbf{0}$。以方柱边长 $D$ 和入口平均流速 $\bar{U}$ 定义的雷诺数为 20。

$$Re = \frac{\bar{U}D}{\nu} = \frac{0.2 \times 0.1}{0.001} = 20$$

对于阻塞比 $\beta = D/H \approx 0.244$ 的槽道方柱绕流，周期脱涡临界雷诺数高于 50，因此 $Re = 20$ 位于稳态附着双涡区。作用在方柱表面 `body` 上的阻力 $F_D$ 与 $+Y$ 方向升力 $F_L$ 依据迎风投影面积 $A _ {\text{ref}} = D d_z = 0.001\text{ m}^2$ 与平均流速 $\bar{U} = 0.2\text{ m/s}$ 归一化如下。

$$C_D = \frac{2F_D}{\rho \bar{U}^2 A_{\text{ref}}}, \qquad C_L = \frac{2F_L}{\rho \bar{U}^2 A_{\text{ref}}}$$

## 2. 方柱周围的分块与边界

在米制单位 Rhino 8 文档中打开 [`03_square_post.gh`](../examples/grasshopper/benchmarks/03_square_post.gh) 后，全部网格、求解与后处理开关默认关闭。画布由左至右依次构建方柱扇区、绑定边界并生成挤出网格。

### 参数化方柱扇区与拓扑

本案例沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的 15 块共面四边形布局，围绕障碍物布置 4 块环向 O-grid 扇区，外围拼接 11 块正交矩形块。由于方柱四条边界均为直线段，围绕方柱的每一块 O-grid 扇区由弧边扇区转为精确的等腰梯形。

以底部扇区为例，原生 Grasshopper 使用四个 `Line` 组件构造边界。方柱底边自 `(0.15, 0.15, 0)` 至 `(0.25, 0.15, 0)`，外框底边自 `(0.1, 0.1, 0)` 至 `(0.3, 0.1, 0)`。

两条 45 度径向边分别自 `(0.15, 0.15, 0)` 至 `(0.1, 0.1, 0)`，以及自 `(0.25, 0.15, 0)` 至 `(0.3, 0.1, 0)`。四条直线接入 `Edge Surface` 的 `A` 至 `D` 端口围成曲面，再经 `Mesh Surface` 以 `U = 1` 与 `V = 1` 生成单块四边形。

![原生 Grasshopper 参数化构建方柱 O-Grid 扇区局部画布](assets/benchmark-03-square-post/gh_snippet_01_square_sector.png)

将 4 块梯形扇区与外围 11 块矩形块拼合为 `O-Grid Quads` 网格，并提取 `Wall Edges`、`Outlet Edges`、`Inlet Edges` 与方柱四条直边 `Square Edges`。下方 Ladybug Tools 平面拓扑图标出了 15 块四边形与四组边界曲线的空间位置，橙色方框对应 `Square Edges` 容器。

![方柱十五块 O-Grid 四边形与四组边界曲线平面拓扑图](assets/benchmark-03-square-post/geom_edges_top.svg)

### 抛物线入口与边界绑定

抛物线入口沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的解耦结构，使同一槽道高度下调整来流速度时无需重算多项式系数，且基准速度矢量 `U_in` 可直接复用于 `BF Force Coefficients` 归一化。面板 `0.2` 接入原生 `Unit X` 输出 `(0.2, 0, 0)`，并连入 `BF Inlet` 的 `_velocity` 端口。

随后 `BF Inlet` 的 `bc` 输出、原生 `Unit Y` 轴向矢量 `(0, 1, 0)` 与升幂系数面板 `0`、`14.6341463415`、`-35.6930398572` 依次连入 `BF Velocity Profile` 的 `_inlet`、`_axis` 与 `_factors` 端口，生成 `Parabolic Inlet`。三个数值由 $c_0 = 0$、 $c_1 = 6/H$ 与 $c_2 = -6/H^2$（$H = 0.41\text{ m}$）算得，多项式求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 为无量纲速度倍率，而三个升幂系数在米制坐标下的量纲分别为 $1$、 $\text{m}^{-1}$ 与 $\text{m}^{-2}$。`positions_` 与 `origin_` 留空表示以 $y = 0$ 为原点启用解析多项式模式，写出算例时与 `(0.2, 0, 0)` 相乘生成 OpenFOAM `fixedProfile`（`polynomial`）入口边界。

![四组边界曲线与物理条件绑定 Grasshopper 局部画布](assets/benchmark-03-square-post/gh_snippet_02_edge_boundaries.png)

四条并行 `BF Edge Boundary` 支路完成曲线与补丁绑定。第一条将 `Wall Edges`、面板 `walls` 与无滑移 `BF Wall` 绑定。第二条将 `Outlet Edges`、面板 `outlet` 与零参考压 `BF Outlet` 绑定。

第三条将 `Inlet Edges`、面板 `inlet` 与 `Parabolic Inlet` 绑定。第四条将 `Square Edges`、面板 `body` 与 `BF Wall` 绑定。四组输出经 `Merge` 汇总为 `Boundaries`。

### 轴测几何与边界核查

经 `BF Visualize by BC` 与 Ladybug Tools `VisualizationSet.to_svg` 导出的三维轴测图如下所示，包含左侧入口、右侧出口、上下槽道壁、方形障碍物开孔以及前后单层 `empty` 盖板。方柱四条边界曲线在挤出后均完整映射至 `body` 补丁。

![方柱计算域与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-03-square-post/geom_bc_iso.svg)

## 3. 结构化 O-Grid 挤出网格与质量评估

### 三向加密引导与模型装配

画布沿用 15 块 O-grid 的三向结构化拓扑传递机制，在周向、径向与尾流方向指定引导边。下图高亮标出了 `Around Strip`、`Radial Strip` 与 `Wake Strip` 对应的几何边。

![方柱三向加密引导边在 O-Grid 拓扑中的位置示意图](assets/benchmark-03-square-post/geom_grading_strips.svg)

![三向加密引导与二维挤出建模 Grasshopper 局部画布](assets/benchmark-03-square-post/gh_snippet_03_mesh_and_model.png)

左侧并列三个 `BF Edge Grading` 组件。蓝色 `Around Strip` 连接滑块 `Around Cells` 与面板 `1.0`，取值 `28`、范围 12 至 48，使方柱每边均分 28 格、四周合计 112 格。

红色 `Radial Strip` 连接滑块 `Radial Cells` 与拉伸比 `5.0`，取值 `18`、范围 8 至 36，按 OpenFOAM `simpleGrading` 末首格比 `5.0` 向方柱壁面逐层加密。绿色 `Wake Strip` 连接滑块 `Wake Cells` 与末首格比 `2.6`，取值 `168`、范围 60 至 240，覆盖长 `1.80 m` 的回流尾迹区并向出口渐宽。三条支路经 `Merge` 汇总为 `Gradings`。

中央 `BF Extruded Mesh` 接收 `O-Grid Quads`、`Boundaries`、回退尺度 `0.007429`、单层厚度 `0.01` 与 `Gradings`，在 `n_cells` 端口反馈总单元数 `14000`。其中 `0.007429` 按 $2.08D/28$ 换算得到，源于边长 $2D = 0.20\text{ m}$ 的 O-grid 外方框按 `28` 格划分所得格宽 $2D/28 \approx 0.007143\text{ m}$ 留出约 `4%` 裕量。当三条 `BF Edge Grading` 沿拓扑连通带覆盖周向、径向与尾流结构带后，其余四条未指定外围结构带（三段 `0.10 m` 与上方偏心 `0.11 m`）由 `_cell_size` 兜底，按最长边除以回退尺度向上取整自动分为 `14`、`14`、`14` 与 `15` 格，保持与圆柱算例一致的 14,000 单元规模。下游 `BF Model` 接收 `faces` 与 `mesh_settings`，将 `_study_type_` 设为 `indoor`、`_name_` 设为 `03_square_post`。

### 网格形态与质量对比

ParaView 无头渲染 `Surface With Edges` 平行投影视图如下，四块梯形 O-grid 扇区贴合方柱四条直边与四个 90 度尖角，径向网格向外平滑展开并与外围正交矩形网格对接。

![全通道方柱 O-Grid 计算网格 ParaView 无头渲染图](assets/benchmark-03-square-post/mesh_full.png)

![方柱周边 O-Grid 径向加密区 ParaView 无头渲染图](assets/benchmark-03-square-post/mesh_zoom.png)

下表汇总了方柱网格 `checkMesh` 质量统计与 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 参考值以及五个补丁的面数。方柱四个 90 度尖角迫使径向分界线沿 45 度对角线发散，贴体网格在角点处完成 90 度转向，因此最大非正交角、最大扭曲度与最大长宽比均高于同规模圆柱网格。全部指标仍处于安全阈值内，失败检查数为 `0`。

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

面板 `0.2`、`0.2` 与 `0.005` 经 `Construct Point` 构造轴线中点 `(0.2, 0.2, 0.005)` 接入 `center_`，其中 $z = 0.005\text{ m}$ 位于单层挤出厚度 $d_z = 0.01\text{ m}$ 的展向中面。`lift_` 留空默认以 $+Y$ 为升力正方向，输出 `forces` 送往求解器。

中央 `BF Incompressible Recipe` 接收 `BF Model`，设定运动黏度 `_nu_` 为 `0.001`、最大迭代步 `_end_time_` 为 `2500`、写盘间隔 `interval_` 为 `250`、保留目录数 `keep_` 为 `2`。最大迭代步 `2500` 为稳态求解留足上限以保证残差达标后自然停机，写盘间隔 `250` 在兼顾过程核查与磁盘开销的同时保留检查点，`keep_ = 2`（对应 `purgeWrite 2`）将保留目录限制为最新两帧以节约磁盘空间。`time_step_` 与 `turbulence_` 保持留空，按稳态 SIMPLE 算法与层流模式求解。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，实现算例写盘与求解分离，其中 `run_` 取 `False`（或 `0`）为待机、`True`（或 `1`）为交互式监控控制台运行、`2` 为静默后台运行。

### 收敛历程与圆柱绕流对比

`Run CFD` 切为 `True` 后，残差从第 5 步的 $U_x = 7.30 \times 10^{-2}$、 $U_y = 1.67 \times 10^{-1}$ 与 $p = 7.12 \times 10^{-1}$ 单调下降。

至第 553 步残差收敛于 $U_x = 4.76 \times 10^{-8}$、 $U_y = 9.91 \times 10^{-8}$ 与 $p = 5.31 \times 10^{-8}$ 并停止。末段连续五步阻力与升力系数已稳定至小数点后六位。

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

方柱的阻力系数比圆柱高 `31.7%`，近壁前后压差却只增加了 `15.2%`。压差由前后两个采样点给出，阻力则取决于整个表面上的压力和黏性应力积分。即使两种构型迎风投影相同，两点压差也不能按比例换算成总阻力。

两根柱子都向下偏移 `0.005 m`。方柱在 $x=0.15$ 至 $0.25\ \mathrm m$ 整段保持上方 `0.16 m`、下方 `0.15 m` 的间隙。升力系数从 `0.010846` 增至 `0.099561`，约为原来的 `9.18` 倍。由于圆柱的升力本来就接近零，读倍数时还应保留两者的绝对差 `0.088715`。

方柱回流区长度 $L_a = 0.106\text{ m}$ 约合 $1.06 D$，较圆柱 `0.080 m` 拉长 32.5%。在 $Re = 20$ 下，紧贴上下侧面的流向速度维持正向，但前缘尖角增强剪切层涡量并在后缘直角固定分离，延缓尾迹闭合。

若要进一步区分形状和偏心的作用，可保持入口与网格分段不变，将方柱中心移到 $y=0.205\ \mathrm m$，同时更新障碍物边线和周围分块。对称稳态解的升力应接近零。若仍有明显偏置，先检查上下两侧的网格分布和入口剖面的对称位置。

第 553 步入口单宽流量为 `0.081976 m²/s`，出口为 `0.081995 m²/s`，守恒相对误差为 `0.0234%`。入口采样速度相对抛物线公式的最大偏差为 `4.26e-04 m/s`。

## 5. 采样平面与方柱内部的空值

![解耦后置探针采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/benchmark-03-square-post/gh_snippet_05_postprocess_vis.png)

采样网格位于展向中面 $z = 0.005\text{ m}$，由 `XY Plane`、`Rectangle` 范围 `0 To 2.2` 与 `0 To 0.41`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 220` 与 `V = 41` 生成 9,020 个 `0.01 m` 乘 `0.01 m` 规则单元，对应图件左侧的 `Probe Mesh (220x41)`。

该网格接入 `BF Post Probe Grid` 的 `_geo` 端口，配合名称 `probe_grid` 与字段面板 `U`、`p`、`omegaZ` 生成 `probe_cloud`。

> [!NOTE]
> 规则网格尺寸恰好整除方柱边长，落入 $x \in [0.15, 0.25]\text{ m}$ 与 $y \in [0.15, 0.25]\text{ m}$ 实体内部的单元数恰好为 `100`，较 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 多出 20 个角区单元。后置提取阶段保持数组索引对齐并将内部 100 个单元置空，剩余 `8,920` 个有效流体单元进入可视化。

`case_dir` 与 `probe_cloud` 接入 `BF Probe Series`，其 `run_` 端口支持 `False`/`0`（待机）、`True`/`1`（交互式控制台提取）与 `2`（静默后台提取）。`Run Post` 切为 `True` 后提取结果列表 `results`，经 `List Item` 与滑块 `Frame` 选定收敛帧送入 `BF Load Probe Result` 的 `_probe_result` 端口。

值列表 `Field` 提供 `U`、`p` 与 `omegaZ` 选项，面板 `1` 接入 `color_mode_`。`color_mode_` 支持 `0`（单元常色）、`1`（连续平滑）、`2`（格心点着色）与 `3`（邻域平滑）四种着色模式，本案选 `1` 以平滑呈现剪切层与尾迹梯度同时避免额外邻域平滑削弱尖角极值。`LB Color Range` 索引 `0`（Ladybug Tools 内置默认彩虹色带）经 `LB Legend Parameters` 连入 `legend_par_`，最终由 `LB Preview VisualizationSet` 呈现于视口。

## 6. 尖角压力与柱后回流

以下三张切片图采用 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1`，经 Ladybug Tools `VisualizationSet.to_svg` 无头导出。方柱内部 100 个无效探针单元在切片中自动留白。

![方柱绕流速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-03-square-post/field_U.svg)

![方柱绕流运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-03-square-post/field_p.svg)

![方柱绕流展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-03-square-post/field_omegaZ.svg)

### 速度场与回流区

抛物线来流抵达迎风平面前缘后减速停滞，上下绕流经前缘 90 度尖角向通道中央挤压加速。峰值流速 `0.4268 m/s` 位于上方前角下游附近 `(0.155, 0.285) m`，高于 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的 `0.4045 m/s`。

沿 $y = 0.205\text{ m}$ 格心采样线，背风负向流速持续至 $x = 0.355\text{ m}$，并在插值位置 $x = 0.3560\text{ m}$ 处转为正向，对应回流区长度 $L_a = 0.106\text{ m}$。下游长直管段内黏性扩散逐步抹平速度亏损。

### 压力场与展向涡量

迎风平面形成高压驻点区，近壁格心 `(0.145, 0.205) m` 处压力峰值为 `0.1404 m²/s²`。前缘两个 90 度尖角外侧诱发局部低压吸力核，最低压力降至 `-0.0344 m²/s²`，位于 `(0.155, 0.255) m`。背风近壁格心 `(0.255, 0.205) m` 处静压为 `0.0134 m²/s²`，前后压差 `0.1271 m²/s²` 较圆柱绕流高出 15.2%。

展向涡量集中于两个前缘尖角外侧，向后延伸为平直正负剪切层。极值分别为 `(0.145, 0.255) m` 处的 `-40.29 s⁻¹` 与 `(0.145, 0.145) m` 处的 `+39.79 s⁻¹`，绝对值较圆柱的 `-35.58 s⁻¹` 与 `+35.14 s⁻¹` 增大约 13%。受 `0.005 m` 向下偏心影响，全场平均涡量为微弱负值 `-9.06e-05 s⁻¹`，尾迹未见交替脱涡。

## 7. 计算假设与局限

> [!NOTE]
> 本算例基于 14,000 单元单套 O-Grid 网格完成同条件对比，尚未执行尖角奇异性与多级网格独立性研究。方柱四个 90 度尖角在数学上属于几何奇点，角点局部压力吸力峰与涡量极值对近壁首层网格厚度较敏感，且当前稳态配置仅适用于低于脱涡临界雷诺数的流动状态。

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

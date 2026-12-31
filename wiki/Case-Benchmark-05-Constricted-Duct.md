# 弧壁收缩扩张通道

通道最窄处的截面平均速度最大，中心线上最快的流体却可能出现在下游。前一项由连续性和通流面积决定，后一项还取决于速度剖面如何随壁面曲率和压力梯度变化。本例用上下两条对称圆弧收缩再扩张通道，分别追踪这两个量。

打开 Grasshopper 案例 [`05_constricted_duct.gh`](../examples/grasshopper/benchmarks/05_constricted_duct.gh)，从 `XZ` 平面的圆弧中点读出喉部高度。先预测三个截面的平均速度，再把计算所得峰值与[平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)的抛物线剖面对照。

## 1. 物理问题与控制方程

### 几何构型与边界补丁

流道位于竖直 `XZ` 平面内，总长 $L = 3.0\text{ m}$，进出口高度 $H = 1.0\text{ m}$，覆盖 $x \in [0, 3.0]\text{ m}$ 与 $z \in [0, 1.0]\text{ m}$。上下两条圆弧壁面关于中线 $z = 0.5\text{ m}$ 对称，总收缩量为 $\delta = 0.30\text{ m}$。

下壁圆弧依次经过 $(0, 0, 0)$、喉部顶点 $(1.5, 0, 0.15)\text{ m}$ 与 $(3.0, 0, 0)\text{ m}$。上壁圆弧依次经过 $(0, 0, 1.0)\text{ m}$、喉部顶点 $(1.5, 0, 0.85)\text{ m}$ 与 $(3.0, 0, 1.0)\text{ m}$。由三点定圆关系可得圆弧半径与喉部高度。

$$R = \frac{(L/2)^2 + (\delta/2)^2}{2(\delta/2)} = \frac{1.5^2 + 0.15^2}{0.30} = 7.575\text{ m}, \qquad H_{\min} = H - \delta = 0.70\text{ m}$$

$x = 1.5\text{ m}$ 喉部截面处的几何收缩比为 $H / H _ {\min} = 1.0 / 0.70 = 1.4286$，弧壁两端最大倾角约 $11.42^\circ$。

> [!NOTE]
> 平面四边形沿 $+Y$ 方向单层挤出厚度 $d_y = 0.01\text{ m}$，占据 $y \in [0, 0.01]\text{ m}$。前后两个盖板自动设为 `empty` 边界消除展向梯度，形成 `inlet`、`outlet`、`walls` 与 `frontAndBack` 四个边界补丁。

### 控制方程与无量纲参数

流体为常物性、等温、不可压缩牛顿流体，运动黏度取 $\nu = 5.0 \times 10^{-3}\text{ m}^2/\text{s}$。该黏度与入口高度 $H = 1.0\text{ m}$、平均流速 $\bar{U} = 0.4\text{ m/s}$ 配合，用于将通道雷诺数精确设定为 $Re_H = 80$，与 [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md) 保持同一层流雷诺数量级，使流体在缓扩段保持无分离层流的同时呈现明显的对流惯性效应。稳态流场由连续性与动量方程支配，其中 $p$ 为运动压力，单位为 $\text{m}^2/\text{s}^2$。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 施加沿竖向坐标 $z$ 分布的充分发展层流抛物线速度剖面。由上下固壁无滑移的抛物线形式 $u_x(0, z) = 4U_{\max,\text{in}}\frac{z}{H}\left(1 - \frac{z}{H}\right)$ 结合截面平均流速关系 $\bar{U} = \frac{1}{H}\int_0^H u_x(0, z)\thinspace dz = \frac{2}{3}U_{\max,\text{in}}$（即 $U_{\max,\text{in}} = 1.5\bar{U} = 0.6\text{ m/s}$），展开并提取升幂多项式可得如下显式表达，竖向速度与法向压力梯度均为零。

$$u_x(0, z) = \bar{U}\left(0 + \frac{6}{H}z - \frac{6}{H^2}z^2\right) = 2.4z - 2.4z^2, \qquad u_z = 0, \qquad \frac{\partial p}{\partial n} = 0$$

入口理论单宽体积流量为 $Q = \int_0^H u_x(0, z)\thinspace dz = \bar{U}H = 0.40\text{ m}^2/\text{s}$。以入口高度和平均流速定义的雷诺数在沿程任意截面保持恒定。

$$Re_H = \frac{\bar{U}H}{\nu} = \frac{Q}{\nu} = \frac{0.4 \times 1.0}{0.005} = 80$$

出口截面 $x = 3.0\text{ m}$ 设定参考静压 $p = 0$，上下弧壁施加无滑移条件 $\mathbf{u} = \mathbf{0}$。在 $Re_H = 80$ 且弧壁倾角较缓条件下，流动处于稳态层流区。由质量守恒可得喉部理想平均流速 $\bar{U} _ {\text{throat}} = Q / H _ {\min} = 0.5714\text{ m/s}$，为入口平均流速的 $1.4286$ 倍。

## 2. 用圆弧构造收缩段和扩张段

在米制单位 Rhino 8 文档中加载 [`05_constricted_duct.gh`](../examples/grasshopper/benchmarks/05_constricted_duct.gh) 后，全部写盘、求解与后处理开关默认关闭。案例全部曲线与曲面均由原生 Grasshopper 组件实时生成。

### 对称双弧与单块曲面

![参数化对称双弧几何与 Edge Surface Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_01_parametric_arcs.png)

最左侧滑块 `Pinch (m)` 当前值为 `0.30`，范围 `0.05` 至 `0.45`，统一控制喉部总收缩量。该滑块与面板 `2` 接入 `Division` 节点 `Pinch/2`，求得单侧内凹高度 `0.15 m`。

该值分两路传递，一路送入 `Construct Point` 节点 `P10` 的 `Z` 端口构造底弧喉点 `(1.5, 0, 0.15)`。另一路与面板 `1.0` 接入 `Subtraction` 节点 `1-Pinch/2` 得到 `0.85`，送入 `P11` 构造顶弧喉点 `(1.5, 0, 0.85)`。

两个 `Arc 3Pt` 组件生成上下圆弧。`Bottom Arc` 依次连接 `0,0,0`、`P10` 与 `3.0,0,0`，`Top Arc` 依次连接 `0,0,1.0`、`P11` 与 `3.0,0,1.0`。

两个 `Line` 组件生成竖直直边，`Outlet Edge` 连接 `3.0,0,0` 与 `3.0,0,1.0`，`Inlet Edge` 连接 `0,0,0` 与 `0,0,1.0`。四条边界曲线依次接入 `Edge Surface` 节点 `Duct Quad`，构成 `XZ` 平面上的单块参数化曲面。

下方 Ladybug Tools 平面拓扑图展示了四条边界曲线的空间位置、圆弧曲率半径与 $x = 1.5\text{ m}$ 处的喉部高度。

![对称双弧通道 XZ 平面边界曲线与喉部拓扑图](assets/benchmark-05-constricted-duct/geom_edges_front.svg)

### 竖向抛物线入口与边界绑定

![XZ 平面抛物线速度入口与三组边界 Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_02_xz_boundaries.png)

由于通道立于 `XZ` 平面，入口速度剖面沿竖直 $Z$ 轴分布。`BF Velocity Profile` 将基准速度矢量与空间剖面多项式解耦，在入口高度 $H$ 固定时切换平均流速或雷诺数无需重算多项式系数，且上游基准速度矢量保持独立以便复用。面板 `0.4` 接入原生 `Unit X` 节点 `U_in` 生成 `(0.4, 0, 0)`，连入 `BF Inlet` 的 `_velocity` 端口。随后 `BF Inlet` 的 `bc` 输出连入 `BF Velocity Profile` 的 `_inlet` 端口，原生 `Unit Z` 节点 `Profile Axis` 连入 `_axis` 端口。

多行面板 `Parabola Poly` 填入三个升幂系数 `0`、`6.0` 与 `-6.0` 接入 `_factors`，它们对应 $c_0 = 0$、 $c_1 = 6/H$ 与 $c_2 = -6/H^2$ 在 $H = 1.0\text{ m}$ 下的取值。多项式在米制坐标 $z$ 下的求值结果 $f(z) = c_0 + c_1 z + c_2 z^2$ 为无量纲速度倍率，而三个升幂系数的量纲依次为 $1$、 $\text{m}^{-1}$ 与 $\text{m}^{-2}$。若修改通道进出口高度 $H$，一次项与二次项系数必须同步按 $6/H$ 与 $-6/H^2$ 重算，不可沿用 `6.0` 与 `-6.0`。`positions_` 与 `origin_` 留空表示以 $z = 0$ 为原点启用解析多项式模式，写出字典时组件自动以 `(0.4, 0, 0)` 缩放升幂系数，生成 OpenFOAM `fixedProfile`（`polynomial`）抛物线入口。

右侧三个 `BF Edge Boundary` 组件完成绑定。第一行经 `Merge` 节点 `Wall Arcs` 汇总 `Bottom Arc` 与 `Top Arc`，与面板 `walls` 及 `BF Wall.bc` 绑定。

第二行将 `Outlet Edge`、面板 `outlet` 与 `BF Outlet.bc` 绑定。第三行将 `Inlet Edge`、面板 `inlet` 与 `BF Velocity Profile.bc` 绑定。输出汇总至最右侧 `Merge` 节点 `Boundaries`。

### 轴测几何与边界核查

经 `BF Visualize by BC` 与 Ladybug Tools 导出的三维轴测图如下所示。左侧蓝色竖带为入口，右侧红色竖带为出口，上下深色弧带为无滑移圆弧壁面，浅灰色前后盖板为 `empty` 平面，双弧曲线与直边端点闭合无缺口。

![对称双弧通道三维轴测边界条件 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/geom_bc_iso.svg)

## 3. 单块曲线贴体挤出网格与模型组装

![单块四边形网格化、双向分段与模型组装 Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_03_grading_model.png)

### 曲线投影与双向分段

曲面 `Duct Quad` 先接入 `Mesh Surface` 节点 `Quad Mesh`，`U` 与 `V` 均设为 `1`，生成单个四顶点拓扑四边形。

> [!NOTE]
> 虽然粗网格拓扑单元仅包含四个角点，`BF Extruded Mesh` 会自动读取 `BF Edge Boundary` 中 `Wall Arcs` 携带的圆弧中点信息，在底层 `blockMesh` 生成精确的圆弧边投影。

两个并行 `BF Edge Grading` 组件指定分段密度。`Stream Grade` 将 `Bottom Arc` 接入 `_edges`，滑块 `Stream Cells` 当前值 `96`、范围 `20` 至 `200`，接入 `_count`，`ratio_` 留空表示均匀分段。

`Span Grade` 将 `Inlet Edge` 接入 `_edges`，滑块 `Span Cells` 当前值 `32`、范围 `10` 至 `100`，接入 `_count`。分段组合 `96` 乘 `32` 与通道外框长高比（$L = 3.0\text{ m}$ 比 $H = 1.0\text{ m}$，即 3 比 1）严格匹配，使进出口端单元呈 `0.03125 m` 近正方形，且即便在喉部竖向收缩至 `0.70 m` 后最大长宽比仍仅 `1.4378`。结构化拓扑自动将分段传递至对边 `Top Arc` 与 `Outlet Edge`。两条支路经 `Merge` 节点 `Gradings` 送往挤出组件。

中央 `BF Extruded Mesh` 接收 `Quad Mesh`、`Boundaries`、回退尺寸 `0.05`、挤出厚度 `0.01` 与 `Gradings`，自动将前后 `XZ` 盖板设为 `empty`，在 `n_cells` 输出总单元数 `3072`。`_cell_size` 传入的 `0.05` 为未指定拓扑带的兜底回退尺度，由于单块四边形的流向与竖向分段均已被 `Stream Grade` 与 `Span Grade` 显式覆盖，该值仅在断开对应引导支路时起作用。

最右侧 `BF Model` 接收 `faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `05_constricted_duct`。

### 网格形态与 `checkMesh` 统计

ParaView 无头渲染 `XZ` 平面平行投影 `Surface With Edges` 视图如下。3,072 个六面体单元贴合上下双弧轮廓，流向 96 列与竖向 32 行网格线平滑弯曲过渡。

![全通道对称双弧结构化网格 ParaView 无头渲染图](assets/benchmark-05-constricted-duct/mesh_full.png)

![喉部弯曲壁面贴体网格特写 ParaView 无头渲染图](assets/benchmark-05-constricted-duct/mesh_zoom.png)

`checkMesh` 质量统计与边界面数汇总如下表，最大非正交角为 `10.842°`，最大扭曲度为 `0.1914`，无失败项。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 六面体单元数 | `3,072` |
| 总面数 | `12,416` |
| 总顶点数 | `6,402` |
| 最大非正交角 | `10.842°` |
| 平均非正交角 | `3.737°` |
| 最大扭曲度 | `0.1914` |
| 最大长宽比 | `1.4378` |
| 最小单元体积 | `6.8820e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet` | `patch` | `32` |
| `outlet` | `patch` | `32` |
| `walls` | `wall` | `192` |
| `frontAndBack` | `empty` | `6,144` |

## 4. 稳态层流求解与定量核验

![不可压缩层流稳态求解 Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_04_solve_laminar.png)

### 求解参数与收敛历程

`BF Incompressible Recipe` 接收 `BF Model`，面板 `0.005` 接入 `_nu_`（确定目标雷诺数 $Re_H = 80$），滑块 `Iterations` 当前值 `600`、范围 `50` 至 `2000`，接入 `_end_time_`。`time_step_` 与 `turbulence_` 均留空，采用稳态 SIMPLE 算法与层流模式求解。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，实现算例写盘与求解分离（`_write_ = True` 且 `run_ = False` 时仅写出算例文件而不求解，`_write_ = False` 则同时阻断写盘与求解；`run_` 支持 `False`/`0` 待机、`True`/`1` 交互式监控控制台运行与 `2` 静默后台运行），右侧 `Solver Report` 显示状态摘要。

`Run CFD` 切为 `True` 后启动稳态迭代。初始残差由第 5 步的 $U_x = 5.03 \times 10^{-2}$、 $U_z = 5.80 \times 10^{-2}$ 与 $p = 1.79 \times 10^{-1}$ 单调下降，第 100 步降至 $U_x = 2.30 \times 10^{-4}$、 $U_z = 6.93 \times 10^{-4}$ 与 $p = 1.89 \times 10^{-4}$。

第 `314` 步达到稳态收敛判据并停机，终态残差为 $U_x = 9.13 \times 10^{-9}$、 $U_z = 9.89 \times 10^{-8}$ 与 $p = 2.04 \times 10^{-8}$。

### 变截面流量守恒与加速检验

提取第 314 步有限体积通量场 $\phi$ 在入口、喉部与出口三个竖直截面上的单宽流量 $Q$，并结合 `90` 乘 `30` 采样网格计算平均流速与峰值流速，汇总如下。

| 截面位置 | 局部高度 | 有限体积流量 $Q$ | 探针梯形积分 $Q$ | 截面平均流速 | 截面峰值流速 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 入口 $x = 0\text{ m}$ | `1.000 m` | `0.400195 m²/s` | `0.398124 m²/s` | `0.4002 m/s` | `0.6000 m/s` |
| 喉部 $x = 1.5\text{ m}$ | `0.700 m` | `0.400195 m²/s` | `0.398505 m²/s` | `0.5717 m/s` | `0.8018 m/s` |
| 出口 $x = 3.0\text{ m}$ | `1.000 m` | `0.400195 m²/s` | `0.398936 m²/s` | `0.4002 m/s` | `0.7159 m/s` |

三个截面的有限体积单宽体积流量彼此偏差低于 $10^{-8}$%。相对连续解析值 `0.400000 m²/s` 的 `+0.0488%` 正偏差，等于 32 段均匀中点求积对 $6z(1-z)$ 的解析离散余项 $1/(2 \times 32^2) = +0.0488$%。在独立的 `90` 乘 `30` 笛卡尔探针网格上，梯形积分所得流量的相对误差在 `0.27%` 至 `0.47%` 之间。

喉部截面平均流速由入口 `0.4002 m/s` 放大至 `0.5717 m/s`，放大倍数 `1.4286` 与几何收缩比 $1.00 / 0.70 = 1.4286$ 一致。喉部中心峰值流速 `0.8018 m/s` 为入口峰值 `0.60 m/s` 的 `1.3363` 倍，速度剖面形状因子 $U _ {\max} / \bar{U} = 1.4025$ 小于抛物线剖面的 `1.50`，表明顺压梯度使近壁流体加速、剖面更趋饱满。

如果喉部仍是充分发展的平行板抛物线，按平均速度反推，峰值应为 $1.5\times0.5717\approx0.858\ \mathrm{m/s}$。实际峰值为 `0.8018 m/s`。流量守恒和平均加速比都满足预期，偏差出在用直通道的剖面形状估计局部峰值这一步。

## 5. 曲壁内外的探针与切片显示

![XZ 中面探针采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_05_probe_and_preview.png)

后处理分为上方规则采样与下方视口预览两条支路，切换物理场或色带无需重算。

上方采样支路中，面板 `0,0.005,0` 接入 `XZ Plane` 原点 `O`，定位至展向中面 $y = 0.005\text{ m}$。经 `Rectangle` 范围 `0 To 3.0` 与 `0 To 1.0`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 90` 和 `V = 30`，生成 `2,700` 个 `0.0333 m` 乘 `0.0333 m` 规则单元。

网格接入 `BF Post Probe Grid` 的 `_geo` 端口，配合 `probe_grid` 与字段 `U`、`p`、`omegaY` 生成探针云。

> [!NOTE]
> 采样矩形覆盖整块 `3.0 m` 乘 `1.0 m` 包围框，无需按圆弧裁剪。`BF Probe Series` 的 `run_` 端口同样支持 `False`/`0`（待机）、`True`/`1`（交互式控制台提取）与 `2`（静默后台提取），提取时自动识别弧壁外侧的 `520` 个域外单元，保持索引位置置空，仅对流道内部 `2,180` 个有效流体面心赋值。

下方预览支路将 `results` 接入 `List Item` 的 `L` 端口，经滑块 `Frame` 选取收敛帧连入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U`、`p` 与 `omegaY` 选项接入 `_field_`，面板 `1` 接入 `color_mode_`。`color_mode_` 支持 `0`（单元常色）、`1`（连续平滑）、`2`（格心点着色）与 `3`（邻域平滑）四种着色模式，本案选 `1` 以平滑展现喉部加速与扩散段压差梯度，同时避免额外邻域滤波削弱壁面涡量极值。

`LB Color Range` 索引 `0`（Ladybug Tools 内置默认彩虹色带）经 `LB Legend Parameters` 连入 `legend_par_`，自动剔除 `520` 个域外空值单元并将 `2,180` 个有效单元输出至 `LB Preview VisualizationSet`。

## 6. 从喉部到出口的速度与压力变化

以下三张切片图使用 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1`，经 Ladybug Tools 无头导出并叠加双弧轮廓参考线。域外 `520` 个单元自动留白。

![速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/field_U.svg)

![运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/field_p.svg)

![展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/field_omegaY.svg)

### 速度峰值后移

从喉部 $x=1.50\ \mathrm m$ 继续向下游，截面已经扩大，平均速度开始回落。计算单元中心的最大速度却在 $x\approx1.83\ \mathrm m$ 才达到 `0.8136 m/s`。规则探针在 $x=1.85\ \mathrm m$ 读到 `0.8121 m/s`。两种取样都把峰值定位在喉部下游约 `0.34 m` 处。

刚进入缓扩段时，逆压梯度先使低动量近壁流体减速，中心高动量主流被继续挤压变尖，直至下游黏性扩散传递至轴线才开始减速。出口 $x \approx 2.98\text{ m}$ 处中心峰值仍为 `0.7157 m/s`。全部 3,072 个单元中最小流向速度为 `+0.0118 m/s`，扩张段壁面未出现流动分离或回流。

### 压力演化与展向涡量

入口近端高压区探针最大值为 `0.2237 m²/s²`，截面平均压力为 `0.2046 m²/s²`。收缩段静压陡降，喉部平均压力降至 `0.0083 m²/s²`。进入扩散段后压力于 $x \approx 2.15\text{ m}$ 探底至 `-0.0258 m²/s²`，随后温和恢复至出口零参考压。

流场关于中线 $z = 0.5\text{ m}$ 保持镜像对称，对称点速度最大偏差 `2.55e-06 m/s`，压力最大偏差 `8.99e-08 m²/s²`。

流道位于 `XZ` 平面，剪切涡量集中于 $Y$ 分量 $\omega_y = \partial u_x / \partial z - \partial u_z / \partial x$。下壁附近为正涡量，上壁附近为负涡量，中线为零。探针场上下壁近壁极值分别为 `+5.90 s⁻¹` 与 `-5.90 s⁻¹`，反对称误差为 `1.83e-05 s⁻¹`。峰值出现在喉部略上游 $x \approx 1.28\text{ m}$ 的强顺压梯度收缩段。

## 7. 计算假设与局限

> [!NOTE]
> 本算例基于 `96` 乘 `32` 单块结构化网格在 $Re_H = 80$ 与收缩量 `Pinch = 0.30 m` 条件下按稳态层流求解，扩张段无边界层分离。该单块网格与层流假设不适用于高雷诺数湍流、显著逆压梯度诱发的壁面分离或非对称偏附流动。

存在明确逆压分离与再附着的内部流动参见 [二维后向台阶流动](Case-Classic-01-Backward-Step.md)，涉及弯曲通道三维二次流的算例参见 [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md)。

## 相关页面

- [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)
- [二维后向台阶流动](Case-Classic-01-Backward-Step.md)
- [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

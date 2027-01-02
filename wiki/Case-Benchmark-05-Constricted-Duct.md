# 弧壁收缩扩张通道

在变截面黏性通道中，截面平均流速必然在几何最窄的喉部达到极大值，但中心轴线上的局部最大流速却常常滞后于喉部而出现在扩张段上游。前者由不可压缩连续性方程与通流截面高度唯一决定，后者则受顺压梯度向逆压梯度转换、近壁低动量流体减速以及中心主流再分布的共同支配。

打开 Grasshopper 案例 [`05_constricted_duct.gh`](../examples/grasshopper/benchmarks/05_constricted_duct.gh)，全原生曲线在竖直 `XZ` 平面内构造上下对称的圆弧收缩扩张壁面。本例将喉部平均流速放大比、可逆对流压降（Bernoulli 效应）与不可逆黏性压损逐项剥离，并与 [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md) 的充分发展抛物线剖面对照，定量解析收缩与缓扩段的速度剖面重塑机制。

## 1. 物理问题与控制方程

### 几何构型与边界补丁

流道位于竖直 `XZ` 平面内，总长 $L = 3.0\text{ m}$，进出口高度 $H = 1.0\text{ m}$，覆盖 $x \in [0, 3.0]\text{ m}$ 与 $z \in [0, 1.0]\text{ m}$。上下两条圆弧壁面关于中心对称线 $z = 0.5\text{ m}$ 镜像对称，喉部总收缩量为 $\delta = 0.30\text{ m}$。

下壁圆弧依次经过 $(0, 0, 0)$、喉部顶点 $(1.5, 0, 0.15)\text{ m}$ 与 $(3.0, 0, 0)\text{ m}$，上壁圆弧依次经过 $(0, 0, 1.0)\text{ m}$、喉部顶点 $(1.5, 0, 0.85)\text{ m}$ 与 $(3.0, 0, 1.0)\text{ m}$。由三点定圆关系可得圆弧半径与喉部最小高度。

$$R = \frac{(L/2)^2 + (\delta/2)^2}{2(\delta/2)} = \frac{1.5^2 + 0.15^2}{0.30} = 7.575\text{ m}, \qquad H_{\min} = H - \delta = 0.70\text{ m}$$

在 $x = 1.5\text{ m}$ 喉部截面处，几何收缩比为 $H / H_{\min} = 1.0 / 0.70 = 1.4286$，上下弧壁在进出口端面的最大倾角（亦即缓扩段半扩张角上限）约为 $\arcsin(1.5 / 7.575) \approx 11.42^\circ$。

> [!NOTE]
> 平面四边形沿 $+Y$ 方向单层挤出厚度 $d_y = 0.01\text{ m}$，占据 $y \in [0, 0.01]\text{ m}$。前后两个 `XZ` 盖板自动指定为 `empty` 边界以约束展向通量与梯度为零，全计算域包含 `inlet`、`outlet`、`walls` 与 `frontAndBack` 四个边界补丁。

### 控制方程、连续性放大与压力分解机理

流体为常物性、等温、不可压缩牛顿流体，运动黏度取 $\nu = 5.0 \times 10^{-3}\text{ m}^2/\text{s}$。在不可压缩求解器 `incompressibleFluid` 中，符号 $p = p_{\text{static}} / \rho_{\infty}$ 统一表示除以常参考密度 $\rho_{\infty}$ 后的运动压力，量纲为 $\text{m}^2/\text{s}^2$。稳态层流由质量守恒与动量守恒方程支配。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 施加沿竖向坐标 $z$ 分布的充分发展平行板层流抛物线速度剖面，截面平均流速取 $\bar{U} = 0.4\text{ m/s}$。由上下固壁无滑移的二次分布 $u_x(0, z) = 4U_{\max,\text{in}}\frac{z}{H}\left(1 - \frac{z}{H}\right)$ 及平均流速关系 $\bar{U} = \frac{1}{H}\int_0^H u_x(0, z)\,dz = \frac{2}{3}U_{\max,\text{in}}$（即入口中线峰值流速 $U_{\max,\text{in}} = 1.5\bar{U} = 0.6\text{ m/s}$），以底端 $z = 0$ 为原点展开升幂多项式可得如下边界条件，竖向分速度与法向压力梯度均为零。

$$u_x(0, z) = \bar{U}\left(0 + \frac{6}{H}z - \frac{6}{H^2}z^2\right) = 2.4\,z - 2.4\,z^2, \qquad u_z = 0, \qquad \frac{\partial p}{\partial n} = 0$$

出口截面 $x = 3.0\text{ m}$ 设定零参考运动压力 $p = 0$ 与防回流速度条件 `inletOutlet`，上下弧壁施加无滑移条件 $\mathbf{u} = \mathbf{0}$。

由二维不可压缩连续性方程对任意纵向位置 $x$ 处的局部高度 $h(x) = z_{\text{top}}(x) - z_{\text{bot}}(x)$ 积分，单宽体积流量 $Q$ 沿整个通道严格守恒。

$$Q = \int_{z_{\text{bot}}(x)}^{z_{\text{top}}(x)} u_x(x, z)\,dz = \bar{U}H = 0.40\text{ m}^2/\text{s}, \qquad \bar{U}(x) = \frac{Q}{h(x)}$$

由此直接决定喉部截面平均流速放大比精确等于几何收缩比。

$$\frac{\bar{U}_{\text{throat}}}{\bar{U}} = \frac{H}{H_{\min}} = \frac{1.0}{0.70} = 1.4286, \qquad \bar{U}_{\text{throat}} = 0.5714\text{ m/s}$$

以局部高度与局部平均流速定义的截面雷诺数在沿程任意位置保持严格恒定，并与 [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md) 保持相同量级，对应水力直径 $D_h = 2H = 2.0\text{ m}$ 下的雷诺数为 $Re_{D_h} = 160$。

$$Re_H = \frac{\bar{U}(x)\,h(x)}{\nu} = \frac{Q}{\nu} = \frac{0.4 \times 1.0}{0.005} = 80$$

为厘清变截面通道中流向压力演化的物理组成，考察对称中线 $z = 0.5\text{ m}$（满足 $u_z = 0$ 与 $\partial u_x / \partial z = 0$）上的稳态 $x$ 向动量方程。

$$\frac{\partial}{\partial x}\left(p + \frac{1}{2}u_x^2\right) = \nu \left(\frac{\partial^2 u_x}{\partial x^2} + \frac{\partial^2 u_x}{\partial z^2}\right)$$

在无黏理想流体极限（右侧黏性扩散项为零）下，该式退化为沿流线机械能守恒的 Bernoulli 方程 $p + \frac{1}{2}u_x^2 = \text{const}$。收缩段对流加速（$u_x$ 增大）产生可逆静压跌落，扩张段减速产生等量可逆静压回收，进出口等高时总净压降为零。

而在 $Re_H = 80$ 的黏性层流中，壁面剪切始终引发不可逆机械能耗散（方程右侧黏性项在流道尺度上总体为负）。因此，在收缩段 $x \in [0, 1.5]\text{ m}$ 内，对流加速引起的可逆静压跌落与黏性摩擦压损同向叠加，形成强顺压梯度并使壁面边界层变薄、速度剖面较抛物线更趋饱满。进入扩张段 $x \in (1.5, 3.0]\text{ m}$ 后，减速倾向带来的可逆动压回收与不可逆黏性压损相互竞争，下游逐渐建立的逆压梯度优先减缓低动量近壁流体并使剖面变尖，直至下游后段可逆静压恢复超过局部黏性摩擦，静压才沿程回升至出口零参考压，但全通道仍须维持显著的正净驱动压差以补偿全程不可逆黏性损失。

## 2. 用圆弧构造收缩段和扩张段

在米制单位 Rhino 8 文档中加载 [`05_constricted_duct.gh`](../examples/grasshopper/benchmarks/05_constricted_duct.gh) 后，全部写盘、求解与后处理开关默认关闭。案例全部曲线与曲面均由原生 Grasshopper 组件实时生成。

### 对称双弧与单块曲面

![参数化对称双弧几何与 Edge Surface Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_01_parametric_arcs.png)

最左侧滑块 `Pinch (m)` 当前值为 `0.30`，范围 `0.05` 至 `0.45`，统一控制喉部总收缩量 $\delta$。该滑块与面板 `2` 接入 `Division` 节点 `Pinch/2`，求得单侧内凹高度 `0.15 m`。

该值分两路传递，一路送入 `Construct Point` 节点 `P10` 的 `Z` 端口构造底弧喉点 `(1.5, 0, 0.15)`，另一路与面板 `1.0` 接入 `Subtraction` 节点 `1-Pinch/2` 得到 `0.85`，送入 `P11` 构造顶弧喉点 `(1.5, 0, 0.85)`。

两个 `Arc 3Pt` 组件生成上下圆弧，`Bottom Arc` 依次连接 `0,0,0`、`P10` 与 `3.0,0,0`，`Top Arc` 依次连接 `0,0,1.0`、`P11` 与 `3.0,0,1.0`。两个 `Line` 组件生成竖直直边，`Outlet Edge` 连接 `3.0,0,0` 与 `3.0,0,1.0`，`Inlet Edge` 连接 `0,0,0` 与 `0,0,1.0`。四条边界曲线依次接入 `Edge Surface` 节点 `Duct Quad`，构成 `XZ` 平面上的单块参数化曲面。

下方 Ladybug Tools 平面拓扑图展示了四条边界曲线的空间位置、圆弧曲率半径与 $x = 1.5\text{ m}$ 处的喉部高度。

![对称双弧通道 XZ 平面边界曲线与喉部拓扑图](assets/benchmark-05-constricted-duct/geom_edges_front.svg)

### 竖向抛物线入口与边界绑定

![XZ 平面抛物线速度入口与三组边界 Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_02_xz_boundaries.png)

由于通道位于竖直 `XZ` 平面，入口速度剖面沿竖直 $Z$ 轴分布。`BF Velocity Profile` 将基准速度矢量与空间剖面多项式解耦，在入口高度 $H$ 固定时切换平均流速或雷诺数无需重算多项式系数。面板 `0.4` 接入原生 `Unit X` 节点 `U_in` 生成 `(0.4, 0, 0)`，连入 `BF Inlet` 的 `_velocity` 端口。随后 `BF Inlet` 的 `bc` 输出连入 `BF Velocity Profile` 的 `_inlet` 端口，原生 `Unit Z` 节点 `Profile Axis` 连入 `_axis` 端口。

多行面板 `Parabola Poly` 填入三个升幂系数 `0`、`6.0` 与 `-6.0` 接入 `_factors`，它们对应 $c_0 = 0$、$c_1 = 6 / H$ 与 $c_2 = -6 / H^2$ 在 $H = 1.0\text{ m}$ 下的取值。在米制坐标 $z$ 下，多项式求值结果 $f(z) = c_0 + c_1 z + c_2 z^2$ 为无量纲速度倍率，而三个升幂系数各自的物理量纲依次为 $1$、$\text{m}^{-1}$ 与 $\text{m}^{-2}$。若修改进出口高度 $H$，一次项与二次项系数必须同步按 $6 / H$ 与 $-6 / H^2$ 重算。`positions_` 与 `origin_` 留空表示以底端 $z = 0$ 为坐标原点启用解析多项式模式，写出字典时组件自动以 `(0.4, 0, 0)` 缩放升幂系数，生成 OpenFOAM `fixedProfile`（`polynomial`）抛物线入口。

右侧三个 `BF Edge Boundary` 组件完成绑定。第一行经 `Merge` 节点 `Wall Arcs` 汇总 `Bottom Arc` 与 `Top Arc`，与面板 `walls` 及 `BF Wall` 的 `bc` 输出绑定；第二行将 `Outlet Edge`、面板 `outlet` 与 `BF Outlet` 的 `bc` 输出绑定；第三行将 `Inlet Edge`、面板 `inlet` 与 `BF Velocity Profile` 的 `bc` 输出绑定。输出汇总至最右侧 `Merge` 节点 `Boundaries`。

### 轴测几何与边界核查

经 `BF Visualize by BC` 与 Ladybug Tools 导出的三维轴测图如下所示。左侧蓝色竖带为入口，右侧红色竖带为出口，上下深色弧带为无滑移圆弧壁面，浅灰色前后盖板为 `empty` 平面，双弧曲线与直边端点闭合无缺口。

![对称双弧通道三维轴测边界条件 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/geom_bc_iso.svg)

## 3. 单块曲线贴体挤出网格与模型组装

![单块四边形网格化、双向分段与模型组装 Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_03_grading_model.png)

### 曲线投影与双向分段

曲面 `Duct Quad` 先接入 `Mesh Surface` 节点 `Quad Mesh`，`U` 与 `V` 均设为 `1`，生成单个四顶点拓扑四边形。

> [!NOTE]
> 虽然粗网格拓扑单元仅包含四个角点，`BF Extruded Mesh` 会自动读取 `BF Edge Boundary` 中 `Wall Arcs` 携带的圆弧中点信息，在底层 `blockMesh` 生成精确的圆弧边投影。

两个并行 `BF Edge Grading` 组件指定分段密度。`Stream Grade` 将 `Bottom Arc` 接入 `_edges`，滑块 `Stream Cells` 当前值 `96`、范围 `20` 至 `200`，接入 `_count`，`ratio_` 留空表示均匀分段。`Span Grade` 将 `Inlet Edge` 接入 `_edges`，滑块 `Span Cells` 当前值 `32`、范围 `10` 至 `100`，接入 `_count`。分段组合 `96` 乘 `32` 与通道外框长高比（$L = 3.0\text{ m}$ 比 $H = 1.0\text{ m}$，即 3 比 1）严格匹配，使进出口端单元呈 `0.03125 m` 近正方形，即便在喉部竖向收缩至 `0.70 m` 后最大长宽比仍仅 `1.4378`。结构化拓扑自动将分段传递至对边 `Top Arc` 与 `Outlet Edge`。两条支路经 `Merge` 节点 `Gradings` 送往挤出组件。

中央 `BF Extruded Mesh` 接收 `Quad Mesh`、`Boundaries`、回退尺寸 `0.05`、挤出厚度 `0.01` 与 `Gradings`，自动将前后 `XZ` 盖板设为 `empty`，在 `n_cells` 输出总单元数 `3072`。`_cell_size` 传入的 `0.05` 为未指定拓扑带的兜底回退尺度，由于单块四边形的流向与竖向分段均已被 `Stream Grade` 与 `Span Grade` 显式覆盖，该值仅在断开对应引导支路时起作用。最右侧 `BF Model` 接收 `faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `05_constricted_duct`。

### 网格形态与 `checkMesh` 统计

ParaView 无头渲染 `XZ` 平面平行投影 `Surface With Edges` 视图如下。`3,072` 个六面体单元贴合上下双弧轮廓，流向 `96` 列与竖向 `32` 行网格线平滑弯曲过渡。

![全通道对称双弧结构化网格 ParaView 无头渲染图](assets/benchmark-05-constricted-duct/mesh_full.png)

![喉部弯曲壁面贴体网格特写 ParaView 无头渲染图](assets/benchmark-05-constricted-duct/mesh_zoom.png)

`checkMesh` 质量统计与边界面数汇总如下表，最大非正交角为 `10.842°`，最大扭曲度为 `0.1914`，全部检查项通过。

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

`BF Incompressible Recipe` 接收 `BF Model`，面板 `0.005` 接入 `_nu_` 以确定目标雷诺数 $Re_H = 80$，滑块 `Iterations` 当前值 `600`、范围 `50` 至 `2000`，接入 `_end_time_`。`time_step_` 与 `turbulence_` 均留空，采用稳态 SIMPLE 算法与纯层流二阶中心格式（`div(phi,U)` 为 `Gauss linear`，`laplacian` 为 `Gauss linear corrected`，残差收敛阈值 `U < 1e-7`、`p < 1e-6`）求解。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，实现算例写盘与求解分离，其中 `run_` 支持 `False` 或 `0` 待机、`True` 或 `1` 启动交互式监控控制台以及 `2` 静默后台运行，右侧 `Solver Report` 显示状态摘要。

`Run CFD` 切为 `True` 后启动稳态迭代。初始残差由第 5 步的 $U_x = 5.03 \times 10^{-2}$、$U_z = 5.80 \times 10^{-2}$ 与 $p = 1.79 \times 10^{-1}$ 单调下降，第 100 步降至 $U_x = 2.30 \times 10^{-4}$、$U_z = 6.93 \times 10^{-4}$ 与 $p = 1.89 \times 10^{-4}$。至第 `314` 步达到全部稳态收敛判据并自动停机，终态残差为 $U_x = 9.13 \times 10^{-9}$、$U_z = 9.89 \times 10^{-8}$ 与 $p = 2.04 \times 10^{-8}$，代数迭代截断误差已被压制至 $10^{-8}$ 量级。

### 变截面流量守恒与加速剖面检验

提取第 `314` 步有限体积通量场 $\phi$ 在入口、喉部与出口三个竖直截面上的单宽体积流量 $Q$，并与 `90` 乘 `30` 笛卡尔规则探针网格的梯形积分以及截面平均流速、峰值流速并列对照如下。

| 截面位置 | 局部高度 | 有限体积流量 $Q$ | 探针梯形积分 $Q$ | 截面平均流速 | 截面峰值流速 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 入口 $x = 0\text{ m}$ | `1.000 m` | `0.400195 m²/s` | `0.398124 m²/s` | `0.4002 m/s` | `0.6000 m/s` |
| 喉部 $x = 1.5\text{ m}$ | `0.700 m` | `0.400195 m²/s` | `0.398505 m²/s` | `0.5717 m/s` | `0.8018 m/s` |
| 出口 $x = 3.0\text{ m}$ | `1.000 m` | `0.400195 m²/s` | `0.398936 m²/s` | `0.4002 m/s` | `0.7159 m/s` |

三个截面的有限体积单宽流量彼此偏差低于 $10^{-8}\%$，证实贴体曲壁网格在收缩与扩张全段严格守恒。与连续解析流量 `0.400000 m²/s` 相比的 `+0.0488%` 系统性正偏差，精确等于 `32` 段均匀有限体积面心对抛物线 $6z(1 - z)$ 作中点求积的解析离散余项 $1 / (2 \times 32^2) = +0.0488\%$（推导见 [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)），而非求解器质量误差。而在独立的 `90` 乘 `30` 笛卡尔规则探针网格上，由于规则探针面心未与弯曲圆弧壁面精确重合且在壁面附近存在半格距采样截断，梯形积分所得流量的相对偏差扩大至 `0.27%` 至 `0.47%`，这一对比再次界定了有限体积通量积分与后处理规则探针观测之间的误差层级差异。

喉部截面平均流速由入口 `0.4002 m/s` 放大至 `0.5717 m/s`，放大倍数 `1.4286` 与连续性方程决定的几何收缩比 $1.00 / 0.70 = 1.4286$ 精确一致。然而若直接按充分发展平行板抛物线剖面的形状因子 $U_{\max} / \bar{U} = 1.50$ 反推，喉部峰值流速应达到 $1.5 \times 0.5717 \approx 0.858\text{ m/s}$，而实际计算得到的喉部峰值流速仅为 `0.8018 m/s`（为入口峰值 `0.60 m/s` 的 `1.3363` 倍），实际形状因子降至 $U_{\max} / \bar{U} = 1.4025 < 1.50$。这一偏离并非数值误差，而是收缩段强顺压梯度加速近壁低动量流体、压薄壁面边界层、使速度剖面较抛物线更趋扁平饱满的物理体现。相反，在出口截面 $x = 3.0\text{ m}$ 处，经历缓扩段逆压梯度减速后，中心峰值流速仍维持 `0.7159 m/s`，形状因子升至 $U_{\max} / \bar{U} = 1.789 > 1.50$，表明出口剖面较入口充分发展抛物线更为尖锐集中。

## 5. 曲壁内外的探针与切片显示

![XZ 中面探针采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/benchmark-05-constricted-duct/gh_snippet_05_probe_and_preview.png)

后处理分为上方规则采样与下方视口预览两条支路，切换物理场或色带无需重新求解。

上方采样支路中，面板 `0,0.005,0` 接入 `XZ Plane` 原点 `O`，定位至展向中面 $y = 0.005\text{ m}$。经 `Rectangle` 范围 `0 To 3.0` 与 `0 To 1.0`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 90` 和 `V = 30`，生成 `2,700` 个 `0.0333 m` 乘 `0.0333 m` 规则单元。网格接入 `BF Post Probe Grid` 的 `_geo` 端口，配合 `probe_grid` 与字段 `U`、`p`、`omegaY` 生成探针云。

> [!NOTE]
> 采样矩形直接覆盖整块 `3.0 m` 乘 `1.0 m` 包围框，无需按圆弧预先裁剪。`BF Probe Series` 的 `run_` 端口支持 `False` 或 `0` 待机、`True` 或 `1` 交互式控制台提取以及 `2` 静默后台提取，提取时自动识别弧壁外侧的 `520` 个域外单元并保持数组索引顺序置空，仅对流道内部 `2,180` 个有效流体面心赋值。

下方预览支路将 `results` 接入 `List Item` 的 `L` 端口，经滑块 `Frame` 选取收敛帧连入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U`、`p` 与 `omegaY` 选项接入 `_field_`，面板 `1` 接入 `color_mode_`。`color_mode_` 支持 `0` 单元常色、`1` 连续平滑、`2` 格心点着色与 `3` 邻域平滑四种模式，本案选 `1` 以平滑展现喉部加速与扩散段压差梯度，同时不对原始极值施加额外邻域滤波。`LB Color Range` 索引 `0` 默认彩虹色带经 `LB Legend Parameters` 连入 `legend_par_`，自动剔除 `520` 个域外空值单元并将 `2,180` 个有效单元输出至 `LB Preview VisualizationSet`。

## 6. 从喉部到出口的速度与压力变化

以下三张切片图使用 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1`，经 Ladybug Tools 无头导出并叠加双弧轮廓参考线。域外 `520` 个单元自动留白。

![速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/field_U.svg)

![运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/field_p.svg)

![展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-05-constricted-duct/field_omegaY.svg)

### 扩张段逆压梯度与速度峰值后移

越过几何喉部 $x = 1.50\text{ m}$ 进入扩张段后，通流高度 $h(x)$ 逐渐增大，截面平均速度 $\bar{U}(x)$ 随即回落，但中心对称轴线上的最大速度却继续小幅攀升。在原始 `96` 乘 `32` 计算单元中心上，流向速度最大值 `0.8136 m/s` 出现在喉部下游约 `0.33 m` 的 $x \approx 1.83\text{ m}$ 处；在 `90` 乘 `30` 规则探针网格上，读到的对应峰值为 `0.8121 m/s`，位于 $x = 1.85\text{ m}$ 处。两者约 `0.02 m` 的位置差与 `0.0015 m/s` 的幅值差源于规则探针网格步距 `0.0333 m` 的离散量化与插值截断。

速度峰值后移源于扩张段上游逆压梯度对不同动量流体层的差异化作用。刚越过喉部时，流道扩张诱发的逆压倾向首先显著减缓动量较低的近壁流体，近壁有效通流面积随之收缩，在质量守恒约束下反而将高动量中心主流进一步挤压变尖并微幅加速，直至下游黏性动量扩散传递至通道轴线后，中心流速才开始单调衰减。至出口近端 $x \approx 2.98\text{ m}$ 处，中心峰值流速仍保持 `0.7157 m/s`。在 $Re_H = 80$ 且最大半扩张角仅 `11.42°` 的缓扩条件下，横向黏性动量输运足以克服逆压梯度，全部 `3,072` 个计算单元的最小流向速度维持在 `+0.0118 m/s`，扩张段壁面未出现流动分离或回流区。

### 可逆压降、不可逆压损与展向涡量

压力切片图清晰呈现了可逆 Bernoulli 压降与不可逆黏性压损的叠加特征。入口近端高压区探针最大值为 `0.2237 m²/s²`，入口截面平均运动压力为 `0.2046 m²/s²`。收缩段内对流加速与黏性剪切耗散同向叠加，静压急剧下降，至喉部截面平均运动压力降至 `0.0083 m²/s²`。进入扩散段后，由于喉部紧邻下游的黏性摩擦压损与核心区继续变尖加速仍强于几何扩张减速，静压并未在 $x = 1.50\text{ m}$ 立即反弹，而是继续微降至 $x \approx 2.15\text{ m}$ 处的极小值 `-0.0258 m²/s²`，随后扩张减速带来的可逆动压回收占据上风，静压温和回升至出口零参考压。

若与同长 $L = 3.0\text{ m}$、等高 $H = 1.0\text{ m}$、同流量与同黏度的平行板直通道对照，其 Poiseuille 理论黏性压降仅为 $\Delta p_{\text{rect}} = 12\nu\bar{U}L / H^2 = 0.072\text{ m}^2/\text{s}^2$。本弧壁收缩通道的总压降 `0.2046 m²/s²` 接近等截面直通道的 `2.84` 倍，定量印证了截面收缩造成的局部高速与陡峭近壁速度梯度大幅增强了不可逆黏性耗散（同时出口截面更尖锐的速度剖面亦携带了略高于入口的动能通量）。整个流场关于中线 $z = 0.5\text{ m}$ 严格保持镜像对称，对称点速度最大偏差仅 `2.55e-06 m/s`，运动压力最大偏差仅 `8.99e-08 m²/s²`。

由于流道位于 `XZ` 平面，剪切涡量集中于 $Y$ 分量 $\omega_y = \partial u_x / \partial z - \partial u_z / \partial x$。下壁附近为正涡量，上壁附近为负涡量，对称中线为零。规则探针场上下近壁极值分别为 `+5.90 s⁻¹` 与 `-5.90 s⁻¹`，反对称偏差仅 `1.83e-05 s⁻¹`。涡量极大值出现在喉部略上游 $x \approx 1.28\text{ m}$ 的强顺压梯度收缩段，直接对应近壁边界层被压缩至最薄、壁面剪切速率达到峰值的区域。

## 7. 计算假设与局限

> [!NOTE]
> 本算例基于 `96` 乘 `32` 单块贴体结构化网格在 $Re_H = 80$ 与收缩量 `Pinch = 0.30 m` 条件下按稳态层流求解，扩张段处于无分离附着流动区，尚未开展多级加密网格独立性分析。若增大 `Pinch (m)` 加剧扩张角或提高雷诺数进入强逆压分离区、非对称 Coanda 偏附区乃至湍流状态，必须加密近壁与扩张段网格并选用相应的非稳态或湍流求解配置。

存在明确逆压分离与再附着的内部流动参见 [二维后向台阶流动](Case-Classic-01-Backward-Step.md)，涉及弯曲通道三维二次流的算例参见 [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md)。

## 相关页面

- [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)
- [二维后向台阶流动](Case-Classic-01-Backward-Step.md)
- [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

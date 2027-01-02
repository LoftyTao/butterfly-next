# 平行板层流 Poiseuille 流动

两块无限宽平行平板之间的充分发展定常层流（平面 Poiseuille 流动）具有精确的封闭解析解。在该流动中，流体沿流向持续克服壁面黏性剪切而产生恒定线性压降，但速度剖面沿任意下游截面严格保持抛物线自相似不变，从而允许从同一组边界输入独立推演速度分布、壁面切应力、摩擦系数、沿程压力梯度与展向涡量场。

在 Grasshopper 案例 [`04_plane_poiseuille.gh`](../examples/grasshopper/benchmarks/04_plane_poiseuille.gh) 中，全部几何均由原生组件实时参数化生成，入口直接施加充分发展抛物线速度剖面。本算例在检验速度、线性压降与涡量解析吻合度的同时，分别对比有限体积边界通量与解耦规则探针中点积分，系统剥离入口离散求积余项、体网格空间离散误差、线性求解容差截断以及后处理采样偏移误差。

## 1. 物理问题与解析解推导

### 计算域与边界补丁

计算域为长 $L = 4.0\text{ m}$、高 $H = 0.4\text{ m}$ 的二维矩形直通道，覆盖 $x \in [0, 4.0]\text{ m}$ 与 $y \in [0, 0.4]\text{ m}$。流体为常物性、等温、不可压缩牛顿流体，运动黏度 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。

> [!NOTE]
> 平面区域沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后两个端面自动赋予 `empty` 边界以约束展向通量与梯度为零，整个计算域包含 `inlet`、`outlet`、`walls` 与 `frontAndBack` 四个边界补丁。

### 封闭解析解、壁面切应力与摩擦系数

在不可压缩求解器 `incompressibleFluid` 中，控制方程以常参考密度 $\rho_{\infty}$ 约化，下文符号 $p = p_{\text{static}} / \rho_{\infty}$ 统一表示运动压力，量纲为 $\text{m}^2/\text{s}^2$。对于稳态、不可压缩、充分发展平行流动，法向速度 $u_y \equiv 0$ 且流向速度沿程不变 $\partial u_x / \partial x \equiv 0$，连续性方程 $\nabla \cdot \mathbf{u} = 0$ 自动满足，对流项 $(\mathbf{u} \cdot \nabla)\mathbf{u}$ 恒为零，动量方程严格退化为流向压力梯度与横向黏性扩散项的常微分平衡关系。

$$\frac{\partial p}{\partial y} = 0, \qquad \nu \frac{d^2 u_x}{d y^2} = \frac{dp}{dx} = \text{const}$$

在上下固壁 $y = 0$ 与 $y = H$ 施加无滑移条件 $u_x(0) = u_x(H) = 0$，沿 $y$ 方向两次积分可得对称抛物线分布 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$。结合截面平均流速定义 $\bar{U} = \frac{1}{H}\int_0^H u_x(y)\,dy = \frac{2}{3}U_{\max} = 0.2\text{ m/s}$（即中线峰值流速 $U_{\max} = 1.5\bar{U} = 0.30\text{ m/s}$），以底壁 $y = 0$ 为坐标原点展开升幂多项式，可得速度场、流向常压力梯度与通道总压降的封闭表达式。

$$u_x(y) = 6\bar{U}\frac{y}{H}\left(1 - \frac{y}{H}\right) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = \bar{U}\left(15.0\,y - 37.5\,y^2\right) = 3.0\,y - 7.5\,y^2$$

$$U_{\max} = u_x\left(\frac{H}{2}\right) = \frac{3}{2}\bar{U} = 0.30\text{ m/s}$$

$$\frac{dp}{dx} = -\frac{12\nu\bar{U}}{H^2} = -\frac{12 \times 0.001 \times 0.2}{0.4^2} = -0.015\text{ m/s}^2, \qquad \Delta p = -\frac{dp}{dx}L = 0.060\text{ m}^2/\text{s}^2$$

出口截面 $x = L = 4.0\text{ m}$ 设定零参考运动压力 $p(L) = 0$，沿程压力分布满足严格的线性规律 $p(x) = 0.015\,(4.0 - x)$，入口理论运动压力为 $0.060\text{ m}^2/\text{s}^2$。

进一步由速度梯度求得底壁 $y = 0$ 处的壁面运动切应力 $\tau_w / \rho_{\infty}$（量纲为 $\text{m}^2/\text{s}^2$），顶壁 $y = H$ 处幅值相等而符号相反，满足通道控制体动量平衡 $2(\tau_w / \rho_{\infty}) = H(-dp / dx) = 0.006\text{ m}^3/\text{s}^2$。

$$\frac{\tau_w}{\rho_{\infty}} = \nu \left.\frac{du_x}{dy}\right|_{y=0} = \frac{6\nu\bar{U}}{H} = 3.0 \times 10^{-3}\text{ m}^2/\text{s}^2$$

对二维无限宽平行板通道，按通道高度与截面平均流速定义的雷诺数为 $Re_H = \bar{U}H / \nu = 80$。按工程管流常用的水力直径 $D_h = 2H = 0.8\text{ m}$ 与平均流速定义的水力直径雷诺数为 $Re_{D_h} = \bar{U}D_h / \nu = 2Re_H = 160$，均远低于平面 Poiseuille 流动的转捩临界值（以半槽高 $h = H / 2$ 与中线峰值流速 $U_{\max}$ 定义的理论特征雷诺数 $Re_c = U_{\max}h / \nu = \frac{3}{4}Re_H = 60$ 亦远低于线性失稳临界值 $Re_{c,\text{crit}} \approx 5772$）。据此可得充分发展平行板层流的达西摩擦系数 $f_D$ 与范宁摩擦系数 $C_f$ 解析恒等式。

$$f_D = \frac{(-dp/dx)\,D_h}{\tfrac{1}{2}\bar{U}^2} = \frac{96}{Re_{D_h}} = \frac{48}{Re_H} = 0.60, \qquad C_f = \frac{\tau_w / \rho_{\infty}}{\tfrac{1}{2}\bar{U}^2} = \frac{f_D}{4} = \frac{24}{Re_{D_h}} = \frac{12}{Re_H} = 0.15$$

对速度场求旋度，展向涡量 $\omega_z$ 呈严格线性反对称分布，上下固壁处达到极值 $\mp 3.0\text{ s}^{-1}$，通道中线 $y = 0.2\text{ m}$ 处为零。

$$\omega_z(y) = \frac{\partial u_y}{\partial x} - \frac{\partial u_x}{\partial y} = -6\bar{U}\left(\frac{1}{H} - \frac{2y}{H^2}\right) = -3.0 + 15.0\,y$$

由于入口 $x = 0$ 直接施加充分发展抛物线剖面，理想状态下全通道各截面速度分布与涡量分布沿 $x$ 方向保持恒定，连续理论单宽体积流量为 $Q = \bar{U}H = 0.080\text{ m}^2/\text{s}$。

## 2. 参数化通道几何与边界条件搭建

在米制单位 Rhino 8 环境中打开 [`04_plane_poiseuille.gh`](../examples/grasshopper/benchmarks/04_plane_poiseuille.gh) 后，全部写盘、求解与后处理开关默认关闭。本案例全部几何均由原生 Grasshopper 组件实时参数化驱动，与使用多块 O-Grid 拓扑的 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 形成对照。

### 全原生矩形通道与四条边提取

![原生参数化矩形通道与边提取 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_01_channel_geometry.png)

滑块 `Length (m)` 当前值为 `4.0`，范围 2.0 至 8.0，接入 `Rectangle` 节点 `Channel Rect` 的 `X` 端口。滑块 `Height (m)` 当前值为 `0.4`，范围 0.2 至 1.0，接入 `Y` 端口。输出的矩形轮廓经 `Boundary Surfaces` 节点 `Channel Quad` 转化为平面四边形曲面。

`Channel Quad` 的 `S` 输出连入 `Deconstruct Brep` 的 `B` 端口，拆解出逆时针排列的四条边列表 `E`。右侧四个并行 `List Item` 分别以索引 `0`、`2`、`1` 与 `3` 提取底边 `Bottom`、顶边 `Top`、出口边 `Outlet` 与入口边 `Inlet`，对应 $y = 0$、$y = 0.4\text{ m}$、$x = 4.0\text{ m}$ 与 $x = 0$。底边与顶边经 `Merge` 节点 `Wall Edges` 合并。

下图标出了 `Channel Quad` 的四条边界边。沿底壁指定流向分段，沿入口边指定高度方向分段，展向单层厚度由后续挤出组件独立控制。

![平行板通道平面拓扑与四条边界边标注图](assets/benchmark-04-plane-poiseuille/geom_edges_top.svg)

### 抛物线入口与三组边界绑定

![抛物线速度入口与三组边界绑定 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_02_parabola_boundaries.png)

三条并行 `BF Edge Boundary` 支路完成物理条件绑定。第一条将 `Wall Edges`、文本面板 `walls` 与默认无滑移 `BF Wall` 的 `bc` 输出绑定，第二条将 `Outlet`、面板 `outlet` 与零参考压 `BF Outlet` 的 `bc` 输出绑定。

第三条入口支路通过 `BF Velocity Profile` 将基准来流矢量与空间剖面多项式解耦，使得在同一通道高度 $H$ 下调节雷诺数或平均流速时无需重新计算多项式系数。面板 `0.2` 连入原生 `Unit X` 节点 `U_in` 的 `F` 端口，生成 `(0.2, 0, 0)` 接入 `BF Inlet` 的 `_velocity` 端口，等温工况下 `_temperature_c_` 留空。随后 `BF Inlet` 的 `bc` 输出连入 `BF Velocity Profile` 的 `_inlet` 端口，原生 `Unit Y` 节点 `Profile Axis` 连入 `_axis` 端口。

多行面板 `Parabola Poly` 提供二次多项式的三个升幂系数 `0`、`15.0` 与 `-37.5`，分别对应 $c_0 = 0$、$c_1 = 6 / 0.4$ 与 $c_2 = -6 / 0.4^2$，接入 `_factors` 端口。在米制坐标 $y$ 下，多项式求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 是无量纲速度倍率，而三个升幂系数各自的物理量纲依次为 $1$、$\text{m}^{-1}$ 与 $\text{m}^{-2}$。

> [!NOTE]
> `positions_` 与 `origin_` 保持留空，表示以底壁 $y = 0$ 为坐标原点启用解析多项式模式并按升幂次序解析。若通过滑块修改通道高度 `Height (m)`，`Parabola Poly` 中的一次项与二次项系数必须按 $6 / H$ 与 $-6 / H^2$ 同步更新，否则入口截面平均流速不再等于 `U_in`。

写出算例时，`BF Velocity Profile` 自动将三个升幂系数与 `(0.2, 0, 0)` 相乘，生成 OpenFOAM `fixedProfile`（`polynomial`）抛物线入口边界，再经第三个 `BF Edge Boundary` 与 `Inlet` 绑定为 `inlet`。三条支路输出汇总至原生 `Merge` 得到 `Boundaries`。

### 轴测几何与边界核查

经 `BF Visualize by BC` 与 Ladybug Tools `VisualizationSet.to_svg` 导出的轴测边界着色图如下所示，完整呈现长 `4.0 m`、高 `0.4 m`、厚 `0.01 m` 的平行板流道，前后为 `empty` 盖板，四周入口、出口与壁面无缺漏或错位。

![几何与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/geom_bc_iso.svg)

## 3. 二维结构化挤出网格与模型组装

### 均匀分段与挤出建模

单块矩形直通道不存在几何拐角或障碍物，采用完全正交的均匀笛卡尔结构网格即可高效离散求解。

![流向与高度方向的网格划分及挤出建模 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_03_grading_model.png)

上游 `Channel Quad` 经原生 `Mesh Surface` 节点 `Quad Mesh` 转化为单块四边形网格，`U` 与 `V` 均设为 `1`，连入 `BF Extruded Mesh` 的 `_quads` 端口。

下方两条 `BF Edge Grading` 支路控制分辨率。`Stream Grade` 将 `Bottom` 接入 `_edges`，滑块 `Stream Cells` 当前值 `110`、范围 20 至 200，接入 `_count`。`Span Grade` 将 `Inlet` 接入 `_edges`，滑块 `Span Cells` 当前值 `41`、范围 10 至 100，接入 `_count`。两条支路的 `ratio_` 均留空，默认等间距拉伸比 `1.0`，经 `Merge` 节点 `Gradings` 连入 `BF Extruded Mesh` 的 `grading_` 端口。

> [!NOTE]
> 画布上 `Span Cells` 沿入口边计数，对应两平板之间的 $Y$ 方向。取奇数 `41` 格时，第 `21` 行计算单元中心恰好落在理论中线 $y = 0.20\text{ m}$ 上，便于直接核对中线峰值流速 $U_{\max} = 0.30\text{ m/s}$，而展向 $Z$ 仅挤出单层。

`BF Extruded Mesh` 的 `_boundaries` 接收 `Boundaries`，`_cell_size` 接入回退尺寸 `0.05`，`_depth` 接入单层厚度 `0.01`。`_cell_size` 是 `BF Extruded Mesh` 的必填兜底参数，仅作用于未被 `BF Edge Grading` 覆盖的拓扑带。本算例单块矩形的底边与入口边均已被显式覆盖，因此 `0.05` 仅在断开引导支路时生效。组件最终生成 $110 \times 41 = 4,510$ 个六面体单元并自动设置前后 `empty` 面。最右侧 `BF Model` 接收 `faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `04_plane_poiseuille`。

### 网格形态与 `checkMesh` 统计

ParaView 无头渲染 `Surface With Edges` 平行投影视图如下，网格线严格平行于坐标轴，单元尺寸均一。

![全通道 110 乘 41 结构化网格 ParaView 无头渲染图](assets/benchmark-04-plane-poiseuille/mesh_full.png)

![入口段局部结构化网格特写 ParaView 无头渲染图](assets/benchmark-04-plane-poiseuille/mesh_zoom.png)

下表给出 `checkMesh` 质量指标与边界面数统计。最大与平均非正交角均为 `0.0°`，最大扭曲度处于浮点舍入零量级，消除了由网格非正交性引入的额外离散误差。流向单元宽度 $\Delta x = 4.0 / 110 = 0.03636\text{ m}$ 与高度方向单元宽度 $\Delta y = 0.4 / 41 = 0.009756\text{ m}$ 之比精确等于表中报告的最大长宽比 `3.7273`。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 六面体单元数 | `4,510` |
| 总面数 | `18,191` |
| 总顶点数 | `9,324` |
| 最大非正交角 | `0.0°` |
| 平均非正交角 | `0.0°` |
| 最大扭曲度 | `1.22e-13` |
| 最大长宽比 | `3.7273` |
| 最小单元体积 | `3.5477e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet` | `patch` | `41` |
| `outlet` | `patch` | `41` |
| `walls` | `wall` | `220` |
| `frontAndBack` | `empty` | `9,020` |

## 4. 稳态层流求解与解析解对照

![不可压缩稳态层流求解 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_04_laminar_solve.png)

### 求解配置、线性容差与两套对照记录界定

核心组件 `BF Incompressible Recipe` 接收上游 `BF Model`，运动黏度面板 `0.001` 接入 `_nu_`，滑块 `Iterations` 上限 `800`、范围 50 至 2000，接入 `_end_time_`。`time_step_`、`interval_`、`keep_`、`turbulence_` 与 `forces_` 均留空，按稳态 SIMPLE 算法与纯层流二阶中心格式（`div(phi,U)` 为 `Gauss linear`，`laplacian` 为 `Gauss linear corrected`）运行，稳态外迭代收敛判据为速度初始残差 `1e-7`、压力初始残差 `1e-6`。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，支持写盘与求解分离，其中 `run_` 取 `False` 或 `0` 待机、`True` 或 `1` 启动交互式监控控制台、`2` 为静默后台运行，右侧 `Solver Report` 显示执行摘要。

本文涉及两套边界条件、网格与物性完全一致、仅在线性求解器绝对容差与迭代终止步数上存在差异的计算记录，需严格区分其输入前提。第一套为当前画布配置，在 `BF Incompressible Recipe` 的 `linear_tolerance_` 端口接入 `1e-10`，将 `fvSolution` 中压力与速度线性求解器的绝对容差统一收紧至 `1e-10`（不改变 `relTol` 与外迭代残差判据）。当 `linear_tolerance_` 留空沿用层流默认绝对容差（压力 `1e-8`、速度 `1e-9`）时，推进至第 `800` 步上限时横向速度 $U_y$ 初始残差仍略高于 `1e-7`；收紧 `linear_tolerance_` 为 `1e-10` 后，内部线性方程残差截断显著减小，第 `723` 步的横向速度与压力初始残差即降至 `9.92e-8` 与 `7.91e-11` 并触发收敛停机。在该第 `723` 步解上，沿 `1,600` 个规则探针点逐点对照抛物线解析解，流向速度相对 $L_2$ 误差为 `0.096%`，最大绝对误差为 `0.000594 m/s`。

第二套为归档基准记录，对应 `linear_tolerance_` 留空、按默认容差推进至第 `800` 步的完整通量、单元中心与探针核验数据集及下文流场切片。以下对照表与流场分析统一基于该第 `800` 步归档记录展开，以便完整核对原始单元中心值、边界面通量积分与规则探针切片之间的量化关系。

### 与 Poiseuille 解析解的定量误差

下表汇总第 `800` 步数值解在 `80` 乘 `20` 规则探针切片及 `110` 乘 `41` 原始计算单元中心上的解析对照结果。

| 对比物理量 | 理论解析值 | 数值结果 | 误差指标 |
| :--- | :---: | :---: | :---: |
| 中段中线流速 $u_x(H/2)$（体网格） | `0.300000 m/s` | `0.299911 m/s` | 相对偏差 `0.030%` |
| 中段速度剖面（探针 $x = 2.025\text{ m}$） | $6\bar{U}\frac{y}{H}(1-\frac{y}{H})$ | 最大差 `2.21e-04 m/s` | $L_2$ 误差 `0.0711%` |
| 出口速度剖面（探针 $x = 3.975\text{ m}$） | $6\bar{U}\frac{y}{H}(1-\frac{y}{H})$ | 最大差 `2.22e-04 m/s` | $L_2$ 误差 `0.0712%` |
| 体网格速度剖面（中段与出口） | $6\bar{U}\frac{y}{H}(1-\frac{y}{H})$ | 最大差 `1.65e-04 m/s` | $L_2$ 误差 `0.0363%` |
| 流向压力梯度 $dp/dx$ | `-0.015000 m/s²` | `-0.014987 m/s²` | 相对误差 `0.0840%` |
| 通道总压降 $\Delta p$ | `0.060000 m²/s²` | `0.059950 m²/s²` | 相对误差 `0.0840%` |
| 中段与出口涡量剖面 $\omega_z(y)$ | $-6\bar{U}(\frac{1}{H}-\frac{2y}{H^2})$ | 最大差 `2.55e-03 s⁻¹` | $L_2$ 误差 `0.0891%` |
| 边界通量单宽流量与解析对照 | `0.080000 m²/s` | `0.080024 m²/s` | 相对偏差 `0.0297%` |

对比原始体网格与后处理规则探针的误差可以清晰分离体网格离散误差与采样插值截断误差。在 `110` 乘 `41` 原始计算单元中心上，中段与出口速度剖面的 $L_2$ 相对误差仅为 `0.0363%`，中线流速 `0.299911 m/s` 相对理论值 `0.300000 m/s` 偏差仅 `0.030%`，全通道横向速度最大值仅 `5.00e-05 m/s`。而在 `80` 乘 `20` 规则探针网格上，经 `cellPoint` 空间插值后的中段与出口速度剖面 $L_2$ 相对误差升高至约 `0.071%`，约有一半误差源自规则探针网格相对体网格的二次空间插值截断。

对 `80` 列探针断面平均运动压力作最小二乘线性回归，拟合斜率 `-0.014987 m/s²` 相对解析压力梯度 `-0.015000 m/s²` 的误差为 `0.0840%`（对应拟合达西摩擦系数 $f_D$ 同等量级偏差 `0.0840%`），线性决定系数 $R^2 = 0.9999995$，截面内横向压力极差中位数仅 `2.56e-09 m²/s²`，精确再现 $\partial p / \partial y = 0$ 的平行流特性。

在涡量方面，`80` 乘 `20` 规则探针网格距上下固壁最近的两行面心位于 $y = 0.01\text{ m}$ 与 $y = 0.39\text{ m}$，而非固壁 $y = 0$ 与 $y = 0.40\text{ m}$ 上。对应采样位置处的解析涡量为 $\mp 2.85000\text{ s}^{-1}$（而非壁面极值 $\mp 3.00000\text{ s}^{-1}$），中段与出口探针实测极值为 $\mp 2.84745\text{ s}^{-1}$ 与 $\mp 2.84746\text{ s}^{-1}$，全剖面 $L_2$ 相对误差为 `0.0891%`。

### 边界通量守恒与离散求积余项解析归因

直接累加有限体积入口与出口各 `41` 个边界面上的面通量，两端单宽体积流量按所示精度均为 `0.08002380 m²/s`，进出口彼此相差仅 `7.5e-08%`，证实有限体积求解器在通道内部严格满足离散质量守恒。然而将两端通量与连续抛物线解析积分 $Q = 0.08000000\text{ m}^2/\text{s}$ 对比，两者均系统性高出 `+0.0297%`。

这一微弱正偏差并非求解误差或质量不守恒，而是有限体积入口边界按面心值作复合中点求积的精确离散余项。将通道高度 $H$ 等分为 $N$ 个边界面（格宽 $\Delta y = H / N$），对每个边界面以面心速度乘以面宽计算通量。由于抛物线 $u_x(y)$ 具有恒定负二阶导数 $d^2 u_x / dy^2 = -12\bar{U} / H^2 < 0$（严格上凸），任意子区间中点处的函数值必然略高于该子区间的精确积分平均值。依据复合中点求积公式的精确余项对全部 $N$ 段求和，可得如下封闭关系。

$$Q_N - Q = \frac{H\,\Delta y^2}{24}\left\lvert\frac{d^2 u_x}{d y^2}\right\rvert = \frac{H}{24}\left(\frac{H}{N}\right)^2 \frac{12\bar{U}}{H^2} = \frac{Q}{2N^2}, \qquad Q = \bar{U}H$$

代入 $N = 41$ 与 $Q = 0.080\text{ m}^2/\text{s}$，解析余项精确给出 $Q_{41} - Q = 2.38 \times 10^{-5}\text{ m}^2/\text{s}$（相对偏差 `+0.02974%`），与数值边界通量偏差 `0.08002380 - 0.08000000` 严丝合缝。若将 `Span Cells` 加倍至 `82`，该项二阶收敛余项将严格缩减至原来的四分之一，但偶数分层将使最靠近中线的两排单元中心偏离 $y = 0.20\text{ m}$。

相比之下，若直接利用 `80` 乘 `20` 规则探针面心速度作中点积分，近入口列 $x = 0.025\text{ m}$ 测得单宽流量 `0.079890 m²/s`，中段与近出口列均为 `0.080042 m²/s`，断面相对偏差扩大至 `0.1905%`。探针面心全部位于流体内部且叠加了 `cellPoint` 插值，适合检视流场剖面形态，而严格核验质量守恒必须基于物理边界面的有限体积通量积分。

## 5. 沿通道布置剖面探针

![规则采样网格后置提取与 Ladybug Tools 预览 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_05_post_and_preview.png)

后处理划分为上方采样提取与下方视口预览两条独立链条，修改显示字段、色带或探针密度均直接复用已求解场文件。

上方链条中，面板 `0,0,0.005` 接入 `XY Plane` 原点 `O`，定位至展向中面 $z = 0.005\text{ m}$。经 `Rectangle` 范围 `0 To 4.0` 与 `0 To 0.4`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 80` 和 `V = 20`，生成 `1,600` 个 `0.05 m` 乘 `0.02 m` 规则单元。通道几何长高比为 10 比 1，速度与涡量梯度集中在高度方向 $y$，沿流向 $x$ 仅存在平缓线性压降，选用 4 比 1 的 `U = 80` 与 `V = 20` 采样分段可在较窄高度方向分配 `0.02 m` 细间距以解析抛物线分布，同时以轻量的 `1,600` 个探针点完整捕捉全段线性压降。

网格接入 `BF Post Probe Grid` 的 `_geo` 端口，配合 `probe_grid` 与字段 `U`、`p`、`omegaZ` 生成 `probe_cloud`。`case_dir` 与 `probe_cloud` 接入 `BF Probe Series`，其 `run_` 端口支持 `False` 或 `0` 待机、`True` 或 `1` 交互式控制台提取以及 `2` 静默后台提取，`Run Post` 切为 `True` 后输出 `1,600` 个有效探针结果 `results`。

下方链条中，`results` 接入 `List Item` 的 `L` 端口，滑块 `Frame` 默认取 `0` 并连入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U`、`p` 与 `omegaZ` 选项接入 `_field_`，面板 `1` 接入 `color_mode_`。`color_mode_` 提供 `0` 单元常色、`1` 连续平滑、`2` 格心点着色与 `3` 邻域平滑四种模式，本案选 `1` 以平滑展示连续速度、压力与线性涡量分布且不对原始值施加额外邻域滤波。`LB Color Range` 索引 `0` 默认彩虹色带经 `LB Legend Parameters` 连入 `legend_par_`，输出 `VisualizationSet` 至 `LB Preview VisualizationSet` 呈现于 Rhino 视口。

## 6. 速度、压力与涡量的沿程变化

以下三张切片图采用 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1`，经 Ladybug Tools `VisualizationSet.to_svg` 无头导出。

![速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/field_U.svg)

![运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/field_p.svg)

![展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/field_omegaZ.svg)

### 速度场分布

速度色带呈严格平行于上下壁面的水平条纹并关于中线 $y = 0.20\text{ m}$ 对称。近壁采样层 $y = 0.01\text{ m}$ 与 $0.39\text{ m}$ 的速度读数为 `0.029 m/s`。因高度方向设置了偶数 `20` 行规则探针，最靠近通道中线的两行面心位于 $y = 0.19\text{ m}$ 与 $0.21\text{ m}$，解析值为 `0.29925 m/s`，采样核心区读数为 `0.299 m/s`，该读数与体网格中线解析值 `0.300 m/s` 之间的差值属于偶数探针采样定位截断而非求解失准。自 $x = 0$ 至 $x = 4.0\text{ m}$ 色带边界平直无畸变，符合充分发展平行流特征。

### 压力场与展向涡量

等压线呈垂直于流向的竖直色带。压力由入口近端探针列 $x = 0.025\text{ m}$ 处最大值 `0.0597 m²/s²` 沿 $+X$ 严格线性过渡至出口近端探针列 $x = 3.975\text{ m}$ 处 `0.0004 m²/s²`，对应解析理论值分别为 `0.059625 m²/s²` 与 `0.000375 m²/s²`。同一横截面内压力沿 $y$ 保持一致，印证 $\partial p / \partial y = 0$。

展向涡量下半部为负值，近底壁采样层 $y = 0.01\text{ m}$ 处为 `-2.85 s⁻¹`；上半部为正值，近顶壁采样层 $y = 0.39\text{ m}$ 处为 `+2.85 s⁻¹`；通道中线附近形成零涡量带。涡量仅随 $y$ 呈线性变化而沿流向 $x$ 保持恒定，与理论旋度公式完全一致。

## 7. 计算假设与局限

> [!NOTE]
> 本案例在入口直接施加充分发展抛物线速度剖面，且 `BF Incompressible Recipe` 的 `turbulence_` 端口留空以按稳态层流求解。该设定刻意跳过均匀来流进入通道后的入口边界层发展段（层流发展段长度约为 $L_e \approx 0.05\,Re_H H$），仅适用于低于转捩临界雷诺数的二维层流验证。

同样采用纯原生参数化建模并引入变截面收缩扩张的通道算例见 [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md)。

## 参考文献

- White, F. M. (2006). *Viscous Fluid Flow* (3rd ed.). McGraw-Hill, New York, Chapter 3, pp. 114–120.
- Batchelor, G. K. (1967). *An Introduction to Fluid Dynamics*. Cambridge University Press, Section 4.2, pp. 179–186.

## 相关页面

- [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md)
- [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

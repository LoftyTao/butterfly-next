# 稳态圆柱绕流

在雷诺数 $Re = 20$ 的受限平面槽道内，圆柱背风侧形成一对稳定的附着回流涡。尽管流线轮廓近乎对称，圆柱表面仍承受着可观的正向微弱升力，其物理根源在于圆心相对槽道几何中线向下偏心 `5 mm`，使上下通流间隙内的局部加速与静压分布出现细微差异。

Grasshopper 案例 [`01_cylinder_steady.gh`](../examples/grasshopper/benchmarks/01_cylinder_steady.gh) 严格依据 Schäfer 与 Turek（1996）的 2D-1 层流绕流基准设定搭建。画布采用抛物线速度入口与环绕圆柱的 15 块结构化 O 型网格，调用 OpenFOAM Foundation v13 `incompressibleFluid` 求取稳态层流解。求解完成后，一条后处理支路直接对圆柱壁面气动力进行表面积分，另一条支路通过解耦规则探针网格采样尾流速度、压力与涡量，用以系统辨析体网格离散误差与后处理采样截断误差对不同物理观测量的影响。

## 1. 物理问题与控制方程

### 计算域与边界定义

计算域为长 $L = 2.2\text{ m}$、高 $H = 0.41\text{ m}$ 的矩形平面槽道，覆盖 $x \in [0, 2.2]\text{ m}$ 与 $y \in [0, 0.41]\text{ m}$。圆柱直径为 $D = 0.1\text{ m}$，对应半径 $R = 0.05\text{ m}$，圆心位于 $(0.20, 0.20)\text{ m}$，通道阻塞比为 $\beta = D / H \approx 0.244$。

槽道几何中线位于 $y = 0.205\text{ m}$，圆柱圆心向下偏心 $0.005\text{ m}$，使得上方通流净宽为 $0.16\text{ m}$，下方通流净宽为 $0.15\text{ m}$。这一刻意构造的几何非对称性打破上下绕流平衡，使压力与剪切应力沿 $+Y$ 方向的合力积分不再为零，产生量级约为 $0.01$ 的稳态正向升力系数。

> [!NOTE]
> 底层有限体积求解器运行于三维体网格。本案将平面网格沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后两个端面自动指定为 `empty` 边界以约束展向通量与梯度为零，全计算域共包含 `inlet`、`outlet`、`walls`、`body` 与 `frontAndBack` 五个边界补丁。

### 控制方程、运动压力与气动力定义

流体为常物性、等温、不可压缩牛顿流体，运动黏度取 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。在不可压缩求解器 `incompressibleFluid` 中，控制方程以常参考密度 $\rho_{\infty}$ 约化，定义运动压力 $p_k = p_{\text{static}} / \rho_{\infty}$，下文统一以符号 $p$ 表示运动压力，量纲为 $\text{m}^2/\text{s}^2$。稳态流动满足质量守恒与动量守恒方程。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 施加充分发展平行板层流抛物线速度剖面，其理论推导见 [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)。由上下固壁 $y = 0$ 与 $y = H$ 处无滑移的二次分布 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$ 对槽道高度积分，可得截面平均流速与中线峰值流速满足 $\bar{U} = \frac{1}{H}\int_0^H u_x(y)\,dy = \frac{2}{3}U_{\max}$，即 $U_{\max} = 1.5\bar{U}$。展开并提取以底壁 $y = 0$ 为原点的升幂多项式，入口速度可写为平均流速与无量纲速度倍率 $f(y)$ 的乘积。

$$u_x(0, y) = 6\bar{U}\frac{y}{H}\left(1 - \frac{y}{H}\right) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = \bar{U} f(y)$$

本算例给定截面平均流速 $\bar{U} = 0.2\text{ m/s}$，对应中线峰值流速 $U_{\max} = 0.3\text{ m/s}$，竖向分速度与法向压力梯度均为零。

$$u_x(0, y) = 2.92682926829\,y - 7.13860797145\,y^2, \qquad u_y = 0, \qquad \frac{\partial p}{\partial n} = 0$$

出口截面 $x = 2.2\text{ m}$ 设定零参考运动压力 $p = 0$ 与速度零法向梯度（配合防回流边界条件 `inletOutlet`），上下槽道固壁与圆柱表面施加无滑移条件 $\mathbf{u} = \mathbf{0}$ 与法向压力零梯度。遵循 Schäfer 与 Turek（1996）2D-1 文献约定，雷诺数以圆柱直径 $D$ 与入口截面平均流速 $\bar{U}$ 定义，而非中线峰值流速 $U_{\max}$。

$$Re = \frac{\bar{U}D}{\nu} = \frac{0.2 \times 0.1}{0.001} = 20$$

该雷诺数远低于圆柱绕流经由 Hopf 分岔转入周期脱涡的临界值 $Re_{\text{crit}} \approx 47$，因此流动具有唯一稳定的定常附着双涡解，直接按稳态层流方程求解。

记 $\mathbf{n}$ 为由圆柱固体表面 `body` 指向流体域的单位外法向矢量，流体作用于圆柱表面的总气动力矢量 $\mathbf{F}$ 由运动压力法向应力与黏性切应力沿壁面 $S$ 积分并乘回参考密度 $\rho_{\infty}$ 给出。

$$\mathbf{F} = \rho_{\infty} \int_S \left(-p\mathbf{n} + \nu \left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right) \cdot \mathbf{n}\right) dS$$

取阻力方向 $\mathbf{e}_D = (1, 0, 0)$、升力方向 $\mathbf{e}_L = (0, 1, 0)$，对应阻力 $F_D = \mathbf{F} \cdot \mathbf{e}_D$ 与升力 $F_L = \mathbf{F} \cdot \mathbf{e}_L$。以迎风投影面积 $A_{\text{ref}} = D d_z = 0.001\text{ m}^2$ 与入口平均流速 $\bar{U} = 0.2\text{ m/s}$ 归一化，阻力系数 $C_D$ 与升力系数 $C_L$ 定义如下。

$$C_D = \frac{2F_D}{\rho_{\infty} \bar{U}^2 A_{\text{ref}}} = \frac{2}{\bar{U}^2 A_{\text{ref}}} \int_S \left(-p\mathbf{n} + \nu \left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right) \cdot \mathbf{n}\right) \cdot \mathbf{e}_D \, dS$$

$$C_L = \frac{2F_L}{\rho_{\infty} \bar{U}^2 A_{\text{ref}}} = \frac{2}{\bar{U}^2 A_{\text{ref}}} \int_S \left(-p\mathbf{n} + \nu \left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right) \cdot \mathbf{n}\right) \cdot \mathbf{e}_L \, dS$$

在底层 OpenFOAM `system/controlDict` 中，`forceCoeffs` 函数对象在不可压缩模式下配置 `rho rhoInf` 并传入常参考密度 `rhoInf`（由流动物性默认密度 `1.225 kg/m³` 提供）。由于 $\rho_{\infty}$ 在合力积分分子与动压分母中严格相消，不可压缩无量纲力系数完全独立于参考密度取值，与上述基于运动压力和运动黏度的积分表达式严格自洽。

## 2. 抛物线入口与 O 型网格边界

在米制单位的 Rhino 8 文档中打开 [`01_cylinder_steady.gh`](../examples/grasshopper/benchmarks/01_cylinder_steady.gh) 时，全部网格、求解与后处理开关默认处于关闭状态。画布由左至右依次组织入口构建、几何分块与边界绑定。

### 抛物线速度入口

![抛物线速度入口 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_01_inlet_profile.png)

入口设置通过 `BF Velocity Profile` 将基准来流矢量与空间剖面多项式解耦。这种解耦带来两方面工程便利，一是在槽道高度 $H$ 保持不变时切换雷诺数或来流平均速度无需重算多项式系数（例如 [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md) 仅调整入口速度面板即可复用同一系数面板），二是上游基准来流矢量可直接复用于下游 `BF Force Coefficients` 的气动力归一化。

数值面板 `0.2` 接入原生 `Unit X` 的 `F` 端口，生成沿 $+X$ 方向、幅值 `0.2 m/s` 的基准来流矢量 `(0.2, 0, 0)`，经 `V` 端口接入 `BF Inlet` 的 `_velocity` 端口。由于工况为等温流动，`_temperature_c_` 保持留空。

随后 `BF Inlet` 的 `bc` 输出连入 `BF Velocity Profile` 的 `_inlet` 端口。下方原生 `Unit Y` 输出轴向矢量 `(0, 1, 0)` 连入 `_axis` 端口，指定速度剖面沿 $y$ 坐标变化。

多行面板 `Parabola Poly` 提供二次多项式的三个升幂系数 `0`、`14.6341463415` 与 `-35.6930398572`，分别对应 $c_0 = 0$、$c_1 = 6 / 0.41$ 与 $c_2 = -6 / 0.41^2$，接入 `_factors` 端口。在米制坐标 $s = y - y_0$（此处 $y_0 = 0$）下，多项式求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 是无量纲速度倍率，而三个升幂系数 $c_0$、$c_1$、$c_2$ 各自的物理量纲分别为 $1$、$\text{m}^{-1}$ 与 $\text{m}^{-2}$。

> [!NOTE]
> `BF Velocity Profile` 的 `positions_` 与 `origin_` 端口保持留空，表示以槽道底壁 $y = 0$ 为坐标原点启用解析多项式模式，并将 `_factors` 按升幂次序解析。写出边界字典时，组件将每个系数与 `BF Inlet` 的基准速度矢量 `(0.2, 0, 0)` 逐项相乘，在 OpenFOAM Foundation v13 中生成 `fixedProfile`（`polynomial`）抛物线入口边界条件。

### 二维 O-Grid 扇区与边界绑定

二维挤出网格由共面且绕序一致的四边形分块构成，外围边曲线用于定义物理边界补丁。槽道平面共划分为 15 块四边形，其中围绕圆柱布置 4 块环向 O-grid 扇区以贴合圆弧曲率，外围拼接 11 块矩形块延伸至进出口与上下槽壁。

以圆柱底部扇区为例，先用 `Arc 3Pt` 通过起点 `(0.165, 0.165, 0)`、弧顶中点 `(0.2, 0.15, 0)` 与终点 `(0.235, 0.165, 0)` 生成 90 度圆弧，再用三条 `Line` 连接外框边与两条 45 度径向斜边，接入 `Edge Surface` 构成单块曲面，最后送入 `Mesh Surface` 并将 `U` 与 `V` 均设为 `1`，转化为单块拓扑四边形单元。

![原生 Grasshopper 参数化构建单块 O-Grid 扇区局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_00_parametric_ogrid.png)

将 15 块共面四边形拼合后得到 `O-Grid Quads` 网格与四组边界曲线，分别为 `Wall Edges`、`Outlet Edges`、`Inlet Edges` 与 `Cylinder Arcs`。下方的 Ladybug Tools 平面拓扑图标出了 15 块四边形布局及四组边界曲线的空间位置，与画布中的曲线容器严格对应。

![十五块 O-Grid 四边形与四组边界曲线平面拓扑图](assets/benchmark-01-cylinder-steady/geom_edges_top.svg)

![四组边界曲线与物理条件绑定 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_02_edge_boundaries.png)

画布通过四个 `BF Edge Boundary` 组件完成曲线与边界条件绑定。第一行将 `Wall Edges`、文本面板 `walls` 与默认 `BF Wall` 的 `bc` 输出绑定，第二行将 `Outlet Edges`、面板 `outlet` 与零参考压 `BF Outlet` 的 `bc` 输出绑定。

第三行将 `Inlet Edges`、面板 `inlet` 与上一步生成的 `Parabolic Inlet` 绑定，第四行将 `Cylinder Arcs`、面板 `body` 与无滑移 `BF Wall` 的 `bc` 输出绑定。四条支路的 `boundary` 输出汇入原生 `Merge` 组件的 `D1` 至 `D4` 端口，生成 `Boundaries` 列表。

### 轴测几何与边界核查

组装后的模型接入 `BF Visualize by BC`，按边界条件着色在三维空间检查闭合性与补丁归属。下图由 Ladybug Tools `VisualizationSet.to_svg` 导出，包含左侧入口面、右侧出口面、上下槽道壁面、偏心圆形障碍物壁面以及前后单层挤出盖板，全部边界曲线挤出后闭合且补丁无错配。

![几何与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/geom_bc_iso.svg)

## 3. 结构化 O-Grid 挤出网格与模型组装

### 三向加密引导与挤出建模

圆柱近壁边界层速度梯度陡峭，下游尾流回流与恢复区绵长，因此通过 15 块 O-grid 拓扑上的周向、径向与尾流三条代表引导边分别控制分段数与几何拉伸比。结构化分块网格具有拓扑传递性，代表边的分段与拉伸规律会自动沿连通结构带传播至对边。下图在平面拓扑上高亮标出了 `Around Strip`、`Radial Strip` 与 `Wake Strip` 对应的几何边。

![三向加密引导边在 O-Grid 拓扑中的位置示意图](assets/benchmark-01-cylinder-steady/geom_grading_strips.svg)

![三向加密引导与二维挤出建模 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_03_mesh_and_model.png)

画布左侧并列三条 `BF Edge Grading` 支路。蓝色 `Around Strip` 连接滑块 `Around Cells` 与面板 `1.0`，当前滑块值为 `28`，可调范围 12 至 48，使每段 90 度圆弧均分为 28 格、整圆共 112 格，圆柱壁面单格弧长约 `0.00280 m`。

红色 `Radial Strip` 连接滑块 `Radial Cells` 与拉伸比面板 `5.0`，当前滑块值为 `18`，可调范围 8 至 36。在 `BF Edge Grading` 对应的 OpenFOAM `simpleGrading` 定义中，拉伸比表示沿有向边末端格宽与首端格宽之比。`Radial Strip` 由圆柱壁面指向外围方框，取 `5.0` 使近壁首层径向厚度加密至约 `0.0011 m` 量级并向外平滑放宽至约 `0.0055 m`，与外围矩形单元平稳衔接。

绿色 `Wake Strip` 连接滑块 `Wake Cells` 与拉伸比面板 `2.6`，当前滑块值为 `168`，可调范围 60 至 240，覆盖圆柱过渡框下游长 `1.80 m` 的尾流直段，首格宽约 `0.0064 m` 并沿流向以末首格比 `2.6` 渐宽至出口处的约 `0.0166 m`。三条支路的 `grading` 输出经原生 `Merge` 送往下游。

随后各输入汇入 `BF Extruded Mesh`。`_quads` 接入 `O-Grid Quads`，`_boundaries` 接入 `Boundaries`，`_depth` 接入挤出厚度 `0.01`，`grading_` 接入合并后的引导列表，`_cell_size` 接入按 $2.08D / 28 \approx 0.007429\text{ m}$ 换算的回退尺度 `0.007429`。

> [!NOTE]
> 围绕圆柱的 O-grid 外方框边长为 $2D = 0.20\text{ m}$，按 `Around Cells = 28` 划分时外框单格宽为 $2D / 28 \approx 0.007143\text{ m}$，系数 `2.08` 在该尺度上预留约 `4%` 裕量。`BF Extruded Mesh` 优先沿拓扑连通带传播三条 `BF Edge Grading` 规则，对未被引导边覆盖的其余四条外围结构带（上游 `0.10 m`、过渡框紧邻下游 `0.10 m`、下方 `0.10 m` 与偏心上方 `0.11 m`），则按该带最长边除以回退尺度 `_cell_size` 并向上取整均匀分段，依次得到 `14`、`14`、`14` 与 `15` 格。采用 $2.08D / 28$ 使偏心上方 `0.11 m` 结构带保持 `15` 格而非 `16` 格，格宽 `0.00733 m` 与相邻外框高度匹配，最终形成入口 `57` 面与总计 `14,000` 个六面体单元。

组件自动将前后两面设为 `empty`，在 `n_cells` 端口输出总单元数 `14000`。最右侧的 `BF Model` 接收 `BF Extruded Mesh` 的 `faces` 与 `mesh_settings` 输出，经面板将 `_study_type_` 设为 `indoor`、`_name_` 设为 `01_cylinder_steady`，输出完整计算模型。

### 网格形态与质量统计

经 ParaView 无头渲染 `Surface With Edges` 平行投影模式查看全通道与圆柱近壁网格，四块环向扇区贴合圆形轮廓并平滑过渡至外围矩形网格，圆柱表面保持规整贴体四边形布局。

![全通道 O-Grid 计算网格 ParaView 无头渲染图](assets/benchmark-01-cylinder-steady/mesh_full.png)

![圆柱周边 O-Grid 径向加密区 ParaView 无头渲染图](assets/benchmark-01-cylinder-steady/mesh_zoom.png)

`checkMesh` 质量统计与五个边界补丁面数汇总如下表，全部几何与拓扑检查项通过，最大非正交角 `42.649°` 与最大扭曲度 `0.4853` 均处于结构化贴体网格的良好区间。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 六面体单元数 | `14,000` |
| 总面数 | `56,337` |
| 总顶点数 | `28,674` |
| 最大非正交角 | `42.649°` |
| 平均非正交角 | `7.140°` |
| 最大扭曲度 | `0.4853` |
| 最大长宽比 | `2.4512` |
| 最小单元体积 | `3.1547e-08 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet` | `patch` | `57` |
| `outlet` | `patch` | `57` |
| `walls` | `wall` | `448` |
| `body` | `wall` | `112` |
| `frontAndBack` | `empty` | `28,000` |

## 4. 气动力积分配置与稳态层流求解

![气动力积分与不可压缩稳态求解 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_04_forces_and_solve.png)

### 气动力监测与求解参数

画布左侧使用 `BF Force Coefficients` 配置圆柱表面升阻力系数监测。圆柱边界 `body` 接入 `_patches`，基准来流矢量 `U_in` 即 `(0.2, 0, 0)` 接入 `_velocity`，特征长度 `0.1` 接入 `_length`，参考面积 `0.001` 接入 `_area`。

参考面积取垂直于来流的圆柱迎风投影面积 $A_{\text{ref}} = D d_z = 0.1 \times 0.01 = 0.001\text{ m}^2$。若调整单层挤出厚度 $d_z$，必须同步更新 `_area`。对于展向均匀的二维单层网格，表面积分合力与参考投影面积均与 $d_z$ 成正比，归一化后的力系数 $C_D$ 与 $C_L$ 严格与展向厚度无关。

三个面板 `0.2`、`0.2` 与 `0.005` 经 `Construct Point` 生成圆柱轴线中点 `(0.2, 0.2, 0.005)` 并接入 `center_`，其中 $z = 0.005\text{ m}$ 对应单层挤出厚度 $d_z = 0.01\text{ m}$ 的展向中面 $d_z / 2$，使力矩参考中心落在三维几何对称中面上。`lift_` 留空时默认取世界 $+Y$ 为升力正方向，输出 `forces` 送往求解组件。

中央 `BF Incompressible Recipe` 管理 OpenFOAM Foundation v13 `incompressibleFluid` 算例写出、建网与求解。顶部 `model_` 接收 `BF Model`，气动力定义接入 `forces_`，底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`。`_write_` 与 `run_` 支持算例写盘与求解执行分离，仅将 `_write_` 设为 `True` 而 `run_` 保持 `False` 时只写出算例字典供核查，`_write_` 设为 `False` 则同时阻断写盘与求解。`run_` 支持 `False` 或 `0` 保持待机、`True` 或 `1` 启动带交互式进度监控控制台的求解，以及 `2` 启动静默后台求解。

四个标量面板依次设置运动黏度 `_nu_` 为 `0.001`、最大迭代步数 `_end_time_` 为 `2500`、写盘间隔 `interval_` 为 `250` 以及保留步数 `keep_` 为 `2`。最大迭代上限 `2500` 为稳态 SIMPLE 留足收敛空间，写盘间隔 `250` 兼顾检查点留存与写入开销，`keep_ = 2` 对应 OpenFOAM `purgeWrite 2` 以仅保留最新两个写盘目录。

> [!NOTE]
> `BF Incompressible Recipe` 的 `time_step_` 与 `turbulence_` 端口均保持留空。`time_step_` 留空启用稳态 SIMPLE 算法，`turbulence_` 留空按纯层流方程求解，底层自动选用层流二阶中心差分格式（`div(phi,U)` 为 `Gauss linear`，`laplacian` 为 `Gauss linear corrected`），设置松弛因子 `p = 0.3`、`U = 0.7` 与稳态残差停机判据 `U < 1e-7`、`p < 1e-6`，压力与速度线性求解器绝对容差分别设为 `1e-8` 与 `1e-9`。

### 收敛历程与基准对比

将 `Run CFD` 切换为 `True` 后，组件依次完成 `blockMesh` 建网、`checkMesh` 核查与稳态 SIMPLE 迭代。第 5 步初始残差为 $U_x = 8.48 \times 10^{-2}$、$U_y = 2.14 \times 10^{-1}$ 与 $p = 2.76 \times 10^{-1}$。

随后各场初始残差单调衰减，至第 550 步降至 $U_x = 4.15 \times 10^{-8}$、$U_y = 9.85 \times 10^{-8}$ 与 $p = 5.31 \times 10^{-8}$，满足全部收敛判据后自动写盘停机。由此可知，代数线性求解与稳态外迭代截断误差已被压制至 $10^{-8}$ 量级，远小于空间网格离散误差。

右侧 `BF Read Forces` 从 `case_dir` 读取升阻力时程，在 `drag` 与 `lift` 端口输出收敛后的气动力系数。下表将本算例结果与 Schäfer 与 Turek（1996）2D-1 基准区间逐项对照。

| 物理量 | 计算值 | 文献基准区间 |
| :--- | :---: | :---: |
| 阻力系数 $C_D$ | `5.571339` | `5.5700` 至 `5.5900` |
| 升力系数 $C_L$ | `0.010846` | `0.0104` 至 `0.0110` |
| 回流区长度 $L_a$ | `0.080 m` | `0.0842` 至 `0.0852 m` |
| 进出口流量相对误差 | `0.0190%` | 应趋近于零 |

表中的误差表现须按三类来源严格区分。首先，迭代残差已达 $10^{-8}$ 量级，代数截断误差可忽略。其次，阻力系数 `5.571339` 与升力系数 `0.010846` 直接来自圆柱体网格表面 `112` 个贴体壁面单元的应力积分，二者均落入 Schäfer 与 Turek（1996）基准区间，表明当前 `14,000` 单元 O-Grid 的体网格空间离散精度足以准确还原圆柱整体受力。

相比之下，后处理中测得的回流区长度 `0.080 m` 较基准下限 `0.0842 m` 短约 `4.2 mm`，这一差距同时混杂了体网格尾流离散误差与后处理采样观测截断误差。回流区长度取决于背风中线上流向速度 $u_x$ 由负转正的鞍点位置，而本案下游 `BF Post Probe Grid` 所用的 `220` 乘 `41` 规则探针网格沿流向步距为 `10 mm`，已经大于 `4.2 mm` 的偏差量级，且探针面心未必恰好落在真实驻点或鞍点上。若需剥离观测误差与网格离散误差，应先固定体网格，在 $x \in [0.30, 0.36]\text{ m}$ 过零区间加密后处理采样以定位体网格真实回流长度，再通过加密 O-Grid 周向、径向与尾流单元数开展网格收敛对照。

第 `550` 步入口与出口采样截面的单宽体积流量分别为 `0.081832 m²/s` 与 `0.081848 m²/s`，相对差约 `0.0190%`，相对连续理论单宽流量 $Q = \bar{U}H = 0.082000\text{ m}^2/\text{s}$ 的微弱偏低反映了规则探针面心距上下固壁存在半格偏移所引入的采样积分截断误差。入口采样速度相对理论抛物线公式的最大偏差为 `3.14e-04 m/s`。同一槽道拓扑在方形障碍物下的对比见 [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)。

## 5. 在圆柱周围布置速度与压力探针

后处理拆分为规则采样网格提取与 Ladybug Tools 可视化装配两个独立环节，更换显示物理场或调整色标均直接复用已求解场文件。

### 规则采样平面与后置提取

![规则采样网格与解耦提取 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_05_probe_sampling.png)

面板 `0,0,0.005` 接入 `XY Plane` 的原点 `O`，将采样平面置于展向中面 $z = 0.005\text{ m}$。该平面连入 `Rectangle` 的 `P` 端口，范围取 `0 To 2.2` 与 `0 To 0.41`。

矩形经 `Boundary Surfaces` 转为平面后，由 `Mesh Surface` 按 `U = 220` 与 `V = 41` 剖分为 `9,020` 个 `0.01 m` 乘 `0.01 m` 规则单元，面心坐标沿 $x$ 位于 `0.005, 0.015, ..., 2.195 m`，沿 $y$ 位于 `0.005, 0.015, ..., 0.405 m`。

网格自 `M` 端口接入 `BF Post Probe Grid` 的 `_geo` 端口，面板 `probe_grid` 接入 `_name_`，多行面板 `U`、`p`、`omegaZ` 接入 `_fields_`，输出 `probe_cloud`。默认采用 `cellPoint` 空间插值在采样网格面心位置求值。

采样矩形可直接覆盖整块槽道外框，落入圆柱内部的 `80` 个面心在提取阶段保持原有数组索引位置并置空。随后 `case_dir` 与 `probe_cloud` 接入 `BF Probe Series`，其 `run_` 端口同样采用 `False` 或 `0` 待机、`True` 或 `1` 交互式控制台提取、`2` 静默后台提取三种控制模式。`Run Post` 切为 `True` 后经解耦后处理提取速度、压力与展向涡量场 `omegaZ`，从 `results` 输出时间帧列表。

### Ladybug Tools 视口预览

![帧选择与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_06_ladybug_preview.png)

`results` 接入原生 `List Item` 的 `L` 端口，滑块 `Frame` 通过 `i` 端口选定目标帧并接入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 包含 `U`、`p` 与 `omegaZ` 三个选项接入 `_field_`，面板 `1` 接入 `color_mode_`。`color_mode_` 支持四种着色模式，分别为 `0` 单元常色、`1` 按边连通有效单元顶点反距离加权插值的连续平滑着色、`2` 保留单元中心实测值的格心点着色，以及 `3` 仅作显示着色的邻域加权平滑。本案选用 `1` 以消除规则采样网格的色块阶梯感，同时保留原始格心极值统计。

下方色标支路将面板 `0` 接入 `LB Color Range` 的 `_index_` 端口以选用 Ladybug Tools 内置默认彩虹色带，输出 `colors` 至 `LB Legend Parameters` 的 `colors_` 端口，再将 `leg_par` 连入 `legend_par_` 端口。最终 `8,940` 个有效流体单元封装为 `VisualizationSet`，经 `vis_set` 送入 `LB Preview VisualizationSet` 在 Rhino 视口呈现。

## 6. 尾流长度、驻点压差与涡量

以下三张流场切片图采用与画布一致的 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1` 连续着色设置，经 Ladybug Tools `VisualizationSet.to_svg` 无头导出。圆柱内部 `80` 个无效探针单元在绘图中自动留白。

![速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/field_U.svg)

![运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/field_p.svg)

![展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/field_omegaZ.svg)

### 速度场分布

受圆柱体截面阻塞与连续性加速作用，圆柱上下两侧间隙中的流速峰值达到 `0.4045 m/s`，明显高于入口中线峰值 `0.30 m/s`。在背风侧，判别回流区必须查看速度矢量的流向分量 $u_x$，单看速度模 $\lVert\mathbf{u}\rVert$ 无法分辨回流方向。沿圆心高度 $y = 0.20\text{ m}$ 检视，$u_x$ 在 $x \approx 0.33\text{ m}$ 处由负转正，从圆柱后缘 $x = 0.25\text{ m}$ 量起，规则探针测得的回流区长度约为 `0.080 m`，即 $0.80D$。

### 压力场与展向涡量

迎风驻点附近因来流动能转化为静压而形成高压峰，近壁采样格心极值为 `0.1245 m²/s²`。上下绕流加速区静压显著降低，背风面维持低压，前后压差叠加表面黏性剪切共同构成总阻力。下游充分恢复的直管段内流动重新趋近平行板层流，受壁面黏性剪切控制呈线性压降，直至出口参考运动压力归零。

需要指出的是，`220` 乘 `41` 规则探针网格的面心未精确落在圆柱前后驻点壁面 $(0.15, 0.20)\text{ m}$ 与 $(0.25, 0.20)\text{ m}$ 上，距前后驻点最近的流体格心仍有约 `0.007 m` 偏移。受驻点附近陡峭法向压力梯度与采样位置偏移的共同影响，探针网格读出的近壁前后压差 `0.1103 m²/s²` 略低于 Schäfer 与 Turek（1996）壁面驻点精确基准 `0.1172` 至 `0.1176 m²/s²`。该偏差主要源于探针采样位置截断，不能直接归咎于求解器压力解失准。

展向涡量 $\omega_z = \partial u_y / \partial x - \partial u_x / \partial y$ 切片图中，圆柱上下表面因逆压梯度与边界层剪切分离出符号相反、轮廓平直的正负剪切层，采样格心极值分别为 `-35.58 s⁻¹` 与 `+35.14 s⁻¹`。受圆柱 `0.005 m` 向下偏心引起的微弱不对称影响，全场平均涡量呈极小负值 `-8.47e-05 s⁻¹`。整个尾迹区平直对称、无交替摆动的涡街结构，与 $Re = 20$ 稳态层流特征一致。

## 7. 计算假设与局限

> [!NOTE]
> 本例在 `14,000` 个单元的单套 O-Grid 网格上求得二维稳态层流解，尚未开展多级加密网格独立性验证。虽然升阻力系数均落入文献基准区间，但规则探针测得的回流长度与近壁前后压差仍叠加了采样空间分辨率截断误差。若继续提高来流速度使雷诺数接近或超过临界值，应监测升力迭代历史并在出现持续周期振荡时切换至瞬态求解。

相同几何拓扑在 $Re = 100$ 下的瞬态周期脱涡算例见 [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)。

## 参考文献

- Schäfer, M., & Turek, S. (1996). *Benchmark Computations of Laminar Flow Around a Cylinder*. In Flow Simulation with High-Performance Computers II, Notes on Numerical Fluid Mechanics, Vol. 52, pp. 547–566. DOI [`10.1007/978-3-322-89849-4_39`](https://doi.org/10.1007/978-3-322-89849-4_39).

## 相关页面

- [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)
- [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)
- [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 非稳态圆柱脱涡

当二维矩形槽道内的圆柱绕流雷诺数越过临界值 $Re _ {\text{crit}} \approx 47$ 并达到 $Re = 100$ 时，背风侧对称附着双涡失去稳定性。上下剪切层交替卷起并向下游周期性脱落，形成卡门涡街。

这种自激振荡绕流不再收敛到定常解。圆柱阻力与升力随时间呈周期脉动，升力以脱涡基频在正负峰值间摆动，阻力则以两倍基频小幅波动。

本文以 [`examples/grasshopper/benchmarks/02_cylinder_shedding.gh`](../examples/grasshopper/benchmarks/02_cylinder_shedding.gh) 为对象，依据 Schäfer 与 Turek（1996）的 2D-2 设定，沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的 15 块 O-Grid 网格记录瞬态求解与频谱统计。

## 1. 物理问题与非稳态控制方程

### 计算域与几何偏心

计算域与 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 保持一致，槽道长 $L = 2.2\text{ m}$、高 $H = 0.41\text{ m}$，圆柱直径 $D = 0.1\text{ m}$。圆心置于 $(0.20, 0.20)\text{ m}$，相对槽道中线 $y = 0.205\text{ m}$ 向下偏心 $0.005\text{ m}$。

该向下偏心既打破数值对称性以触发涡街起振，也使充分发展后的正负升力极值略微不对称。平面网格沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后盖板自动指定为 `empty`，外围包含 `inlet`、`outlet`、`walls` 与 `body` 四个物理补丁。

### 控制方程与无量纲参数

流体为常物性、等温、不可压缩牛顿流体，运动黏度 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。速度场 $\mathbf{u}(\mathbf{x}, t)$ 与除以密度后的运动压力 $p(\mathbf{x}, t)$ 满足含时间导数项的不可压缩 Navier-Stokes 方程。

$$\nabla \cdot \mathbf{u} = 0$$

$$\frac{\partial \mathbf{u}}{\partial t} + (\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 维持充分发展平行板抛物线速度剖面，截面平均流速提高至 $\bar{U} = 1.0\text{ m/s}$。与 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 中的推导一致，由 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$ 与 $\bar{U} = \frac{2}{3}U_{\max}$ 可得 $U_{\max} = 1.5\bar{U} = 1.5\text{ m/s}$，提取升幂多项式后可写为平均流速与无量纲速度倍率 $f(y)$ 的乘积，竖向分速度与法向压力梯度为零。

$$u_x(0, y) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = 14.6341463415\thinspace y - 35.6930398572\thinspace y^2, \quad u_y = 0, \quad \frac{\partial p}{\partial n} = 0$$

出口截面 $x = 2.2\text{ m}$ 施加零参考静压 $p = 0$，上下槽道壁面与圆柱表面施加无滑移条件 $\mathbf{u} = \mathbf{0}$。以圆柱直径和平均流速计算的雷诺数为 100。

$$Re = \frac{\bar{U}D}{\nu} = \frac{1.0 \times 0.1}{0.001} = 100$$

瞬态计算持续监测作用在圆柱 `body` 上的时变阻力系数 $C_D(t)$ 与升力系数 $C_L(t)$，参考面积为 $A _ {\text{ref}} = D d_z = 0.001\text{ m}^2$，参考速度为 $\bar{U} = 1.0\text{ m/s}$。进入周期稳态后，利用升力系数跨越均值的上升过零点计算脱涡主频 $f$，并无量纲化为 Strouhal 数 $St$。

$$C_D(t) = \frac{2F_D(t)}{\rho \bar{U}^2 A_{\text{ref}}}, \qquad C_L(t) = \frac{2F_L(t)}{\rho \bar{U}^2 A_{\text{ref}}}, \qquad St = \frac{f D}{\bar{U}}$$

## 2. 来流剖面与边边界配置

在米制单位的 Rhino 8 文档中加载 [`02_cylinder_shedding.gh`](../examples/grasshopper/benchmarks/02_cylinder_shedding.gh) 后，全部写出、求解与采样开关默认关闭。入口与边界段复用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的接线结构，仅将入口平均流速改为 `1.0`。

### 抛物线入口缩放

![非稳态抛物线速度入口 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_01_transient_inlet.png)

`BF Velocity Profile` 将基准速度矢量与剖面多项式解耦。同一槽道高度 $H = 0.41\text{ m}$ 下将平均流速由 `0.2 m/s` 提高至 `1.0 m/s`（雷诺数由 20 升至 100）时，画布无需重新计算二次多项式系数，且上游基准速度矢量 `U_in` 可直接复用于 `BF Force Coefficients` 的归一化计算。最左侧单行面板 `1.0` 接入原生 `Unit X` 节点 `U_in` 的 `F` 端口，生成基准来流矢量 `(1.0, 0, 0)` 并连入 `BF Inlet` 的 `_velocity` 端口。

随后 `BF Inlet.bc` 接入 `BF Velocity Profile` 的 `_inlet` 端口，原生 `Unit Y` 节点 `Y Axis` 接入 `_axis` 端口。

多行面板 `Parabola Poly` 保留与槽道高度 $H = 0.41\text{ m}$ 对应的三个升幂系数 `0`、`14.6341463415` 与 `-35.6930398572`（即 $c_0 = 0$、 $c_1 = 6/H$ 与 $c_2 = -6/H^2$）并接入 `_factors` 端口。多项式在米制坐标 $y$ 下的求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 为无量纲速度倍率，而三个升幂系数自身的量纲依次为 $1$、 $\text{m}^{-1}$ 与 $\text{m}^{-2}$。`positions_` 与 `origin_` 保持留空，表示以 $y = 0$ 为原点按升幂多项式模式解析。写出字典时，组件自动将各系数与 `(1.0, 0, 0)` 相乘，生成 OpenFOAM `fixedProfile`（`polynomial`）峰值 `1.5 m/s` 的抛物线入口。

### O-Grid 平面拓扑与三维边界

四个 `BF Edge Boundary` 组件完成曲线绑定。`Wall Edges` 与 `BF Wall` 绑定为 `walls`，`Outlet Edges` 与 `BF Outlet` 绑定为 `outlet`，`Inlet Edges` 与 `BF Velocity Profile` 绑定为 `inlet`，`Cylinder Arcs` 与 `BF Wall` 绑定为 `body`。输出经原生 `Merge` 汇总为 `Boundaries`。

下方 Ladybug Tools 平面拓扑图与轴测边界着色图分别展示了 15 块 O-Grid 四边形、四组边界曲线以及挤出闭合后的五个三维边界补丁，几何闭合且边界归属完整。

![十五块 O-Grid 四边形与四组边界曲线平面拓扑图](assets/benchmark-02-cylinder-shedding/geom_edges_top.svg)

![几何与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/geom_bc_iso.svg)

## 3. 结构化 O-Grid 挤出网格与质量核对

### 三向加密与挤出装配

瞬态卡门涡街对近壁边界层解析度与尾流区数值耗散均较敏感。画布在 15 块 O-Grid 拓扑上通过周向、径向与尾流三条引导边控制分段密度与拉伸比，引导边位置如下图所示。

![三向加密引导边在 O-Grid 拓扑中的位置示意图](assets/benchmark-02-cylinder-shedding/geom_grading_strips.svg)

![三向加密引导与二维挤出建模 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_02_ogrid_extrude.png)

画布左侧三条 `BF Edge Grading` 支路对应三个加密带。蓝色 `Around Strip` 接入滑块 `Around Cells` 与拉伸比 `1.0`，默认值 `28` 使圆柱整圆均分为 112 格。

红色 `Radial Strip` 接入滑块 `Radial Cells` 与拉伸比 `5.0`，默认值 `18` 在 OpenFOAM `simpleGrading` 末首格比 `5.0` 控制下将近壁首层加密至约 `0.0011 m` 量级并向外平滑放宽。绿色 `Wake Strip` 接入滑块 `Wake Cells` 与末首格比 `2.6`，默认值 `168` 覆盖圆柱过渡框下游长 `1.80 m` 的尾流区并沿流向渐宽。

三条支路经 `Merge` 节点 `Gradings` 连入 `BF Extruded Mesh` 的 `grading_` 端口，同时接入 `O-Grid Quads`、`Boundaries`、回退尺度 `0.007429` 与单层挤出厚度 `0.01`。回退尺度 `0.007429` 按 $2.08D/28$ 换算得到，源于边长 $2D = 0.20\text{ m}$ 的 O-grid 外方框按 `28` 格划分所得格宽 $2D/28 \approx 0.007143\text{ m}$ 留出约 `4%` 裕量。`BF Extruded Mesh` 优先沿连通带应用三条 `BF Edge Grading` 规则，其余四条未指定外围结构带（三段 `0.10 m` 与上方偏心 `0.11 m`）则自动按最长边除以回退尺度向上取整，分别得到 `14`、`14`、`14` 与 `15` 格，保证过渡区格宽衔接一致。

组件最终生成 14,000 个六面体单元并自动将前后盖板设为 `empty`。右侧 `BF Model` 接收 `faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `02_cylinder_shedding`。

### 网格形态与 `checkMesh` 结果

ParaView 无头渲染 `Surface With Edges` 平行投影视图如下，圆柱近壁四块环向扇区贴合圆弧并平滑过渡至下游尾流区。

![全通道 O-Grid 计算网格 ParaView 无头渲染图](assets/benchmark-02-cylinder-shedding/mesh_full.png)

![圆柱周边 O-Grid 径向加密区 ParaView 无头渲染图](assets/benchmark-02-cylinder-shedding/mesh_zoom.png)

对应的 `checkMesh` 质量统计与五个边界补丁面数汇总如下，零失败检查项。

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

## 4. 瞬态推进配置与周期气动力检验

![瞬态求解与周期气动力读取 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_03_transient_solve_forces.png)

### 瞬态求解器与力系数监测

左侧 `BF Force Coefficients` 的 `_velocity` 端口接收新来流矢量 `U_in`，值为 `(1.0, 0, 0)`。特征长度 `_length` 为 `0.1`，参考面积 `_area` 为 `0.001`，力矩中心 `center_` 由 `Construct Point` 指定为 `(0.2, 0.2, 0.005)`，其中 $z = 0.005\text{ m}$ 取单层挤出厚度 $d_z = 0.01\text{ m}$ 的展向中面。

> [!NOTE]
> 瞬态运行期间，底层 OpenFOAM 函数对象在每个时间步向磁盘追加一行表面力积分记录。`forceCoeffs.dat` 保留从 $t = 0\text{ s}$ 至 $t = 10.0\text{ s}$ 全部 5,001 个时间步的连续时程，不受写盘保留帧数 `keep_` 的限制。

中央 `BF Incompressible Recipe` 设置运动黏度 `_nu_` 为 `0.001`、终止时间 `_end_time_` 为 `10.0`。`time_step_` 接入面板 `0.002`，传入正值后组件由稳态 SIMPLE 切换为瞬态 PIMPLE 算法，默认包含 2 次外循环与 2 次压力修正。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，支持写盘与运行分离，其中 `run_` 取 `False`（或 `0`）为待机、`True`（或 `1`）为交互式监控控制台运行、`2` 为静默后台运行。

时间步长 `0.002 s` 依据近壁网格尺度与预期峰值流速按 CFL 条件事前估算。圆柱近壁径向首层格宽约 `0.0011 m`、周向格宽约 `0.0028 m`，受槽道阻塞加速影响，圆柱肩部预期峰值流速可达 `2.0` 至 `2.2 m/s`。取 $\Delta t = 0.002\text{ s}$ 可将主流区平均库朗数控制在 `0.3` 以下、近壁最细单元局部峰值库朗数约束在 `1.5` 至 `2.0` 的隐式二阶 `backward` PIMPLE 稳定区间内，同时在每个脱涡周期（约 `0.34 s`）内提供约 `170` 个时间步以准确解析涡街主频。

终止时间 `_end_time_ = 10.0` 与统计起始时刻 `start_ = 5.0` 按预期脱涡周期配置。在 $Re = 100$ 下，按经典 $St \approx 0.30$ 估算脱涡主频 $f \approx St\bar{U}/D \approx 3.0\text{ Hz}$，单周期约 `0.33` 至 `0.34 s`。总时长 `10.0 s` 约覆盖 `30` 个脱涡周期，足以确保流动由偏心微扰自激起振并进入周期稳态；后处理中取 `start_ = 5.0` 舍弃前约 `15` 个启动过渡周期，避免初始瞬态幅值漂移污染周期统计。

针对层流工况，求解器写出二阶隐式时间格式 `backward` 与二阶中心对流格式 `Gauss linear`。`turbulence_` 保持留空以按纯层流求解。

写盘间隔 `interval_` 设为 `0.04`，对应每 20 个时间步输出一帧完整流场。由于一次脱涡周期约 `0.34 s`，保留帧数 `keep_` 设为 `16`，覆盖末段从 `9.40 s` 到 `10.00 s` 共 `0.60 s` 的完整流场，兼顾近两个脱涡周期的回放需求与磁盘占用。

### 推进稳定性与文献对比

`Run CFD` 切为 `True` 后，求解器推进 5,000 个时间步至 `10.0 s`。演进期间全场平均 Courant 数稳定在 `0.269` 左右，圆柱近壁细网格单元的瞬时最大 Courant 数约 `1.64`，全程峰值 `1.73`。

右侧 `BF Read Forces` 从 `case_dir` 读取升阻力时程。向 `start_` 传入 `5.0` 截取后半段 $t \in [5.0, 10.0]\text{ s}$，跳过启动瞬态，共覆盖 2,501 个时间步与 13 个完整升力周期。

`periodic_` 端口的 `Boolean Toggle` 切为 `True` 后，组件在 `frequency` 输出 `2.954250 Hz`，在 `strouhal` 输出 `0.295425`。

下表将周期稳态统计结果与 Schäfer 与 Turek（1996）2D-2 基准区间逐项对照。

| 物理量 | 计算值 | 文献基准区间 |
| :--- | :---: | :---: |
| 最大阻力系数 $C _ {D,\max}$ | `3.200199` | `3.2200` 至 `3.2400` |
| 最小阻力系数 $C _ {D,\min}$ | `3.146420` | 周期波动下界 |
| 平均阻力系数 $\bar{C} _ D$ | `3.173506` | 周期均值参考 |
| 正向最大升力系数 $C _ {L,\max}$ | `0.962882` | `0.9900` 至 `1.0100` |
| 负向最小升力系数 $C _ {L,\min}$ | `-0.997746` | 偏心对称负峰值 |
| 脱涡主频 $f$ | `2.954250 Hz` | `2.95` 至 `3.05 Hz` |
| Strouhal 数 $St$ | `0.295425` | `0.2950` 至 `0.3050` |
| 末帧流量守恒相对误差 | `0.0193%` | 应趋近于零 |

Strouhal 数 `0.295425` 落入文献区间 `0.2950` 至 `0.3050`。分别从 `5.0 s`、`6.0 s`、`7.0 s` 与 `8.0 s` 截取子窗口时， $C _ {D,\max}$、 $C _ {L,\max}$ 与 $St$ 均保持五位有效数字不变，表明流动已进入周期定态。

在当前 14,000 单元网格与 `dt = 0.002 s` 下， $C _ {D,\max} = 3.200199$ 较基准中值 `3.23` 偏低 `0.92%`， $C _ {L,\max} = 0.962882$ 较基准下界 `0.99` 偏低 `2.74%`。受向下偏心 `0.005 m` 影响，负向升力极值幅值达到 `0.997746`。

末帧 $t = 10.0\text{ s}$ 入口单宽流量为 `0.409909 m²/s`，出口为 `0.409988 m²/s`，相对理论值 `0.410000 m²/s` 的守恒误差为 `0.0193%`。入口速度剖面相对解析抛物线的最大偏差为 `1.32e-03 m/s`。

## 5. 多帧解耦采样与截断色标可视化

### 批量提取十六个时间帧

![规则采样网格与多帧解耦提取 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_04_probe_series_sampling.png)

采样平面构造沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的配置。面板 `0,0,0.005` 接入 `XY Plane` 定位至展向中面 $z = 0.005\text{ m}$，经 `Rectangle` 范围 `0 To 2.2` 与 `0 To 0.41`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 220` 与 `V = 41`，生成 9,020 个均匀采样单元。

网格接入 `BF Post Probe Grid` 的 `_geo` 端口，`_name_` 设为 `probe_grid`，多行面板 `_fields_` 依次填入 `omegaZ`、`U` 与 `p`。

随后 `case_dir` 与 `probe_cloud` 连入 `BF Probe Series`，`times_` 留空表示遍历全部 16 个非零写盘时刻 `9.40 s` 至 `10.00 s`。其 `run_` 端口同样支持 `False`/`0`（待机）、`True`/`1`（交互式控制台提取）与 `2`（静默后台提取），`Run Post` 切为 `True` 后自动置空圆柱内部 80 个面心，每帧保留 8,940 个有效点并输出 16 个结果路径。

### 截断色标涡量预览

![末帧选择与截断色标涡量可视化 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_05_series_vorticity_vis.png)

可视化支路将 `results` 接入 `List Item` 的 `L` 端口。整数滑块 `Frame` 范围为 `0` 至 `15`，当前置于末帧 `15`，对应 $t = 10.00\text{ s}$，相邻帧间隔 `0.04 s`。值列表 `Field` 默认选中 `omegaZ` 并提供 `U` 与 `p` 选项，接入 `BF Load Probe Result` 的 `_field_` 端口，`color_mode_` 接入 `1`。`BF Load Probe Result` 的 `color_mode_` 提供 `0`（单元常色）、`1`（连续平滑）、`2`（格心点着色）与 `3`（邻域平滑）四种模式，本案选 `1` 以平滑呈现卡门涡核轮廓而不引入额外的邻域平滑失真。

> [!NOTE]
> 圆柱附着剪切层的瞬时展向涡量极值达 `-333.36 s⁻¹` 至 `+359.30 s⁻¹`，而尾流卡门涡核强度集中在 `±10` 至 `±36 s⁻¹` 量级。画布在 `LB Legend Parameters` 中显式设置 `min_ = -20` 与 `max_ = 20`，配合 `LB Color Range` 索引 `0`（Ladybug Tools 内置默认彩虹色带），避免壁面极值压缩尾流涡核的色阶动态范围。

## 6. 瞬态流场切片解读

以下三张末帧 $t = 10.00\text{ s}$ 切片图使用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1` 经 Ladybug Tools `VisualizationSet.to_svg` 导出。展向涡量图采用 `[-20, 20] s⁻¹` 截断色标，速度与压力图采用全量程自动色标。

![末帧展向涡量卡门涡街切片 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/field_omegaZ.svg)

![末帧速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/field_U.svg)

![末帧运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/field_p.svg)

### 卡门涡街涡量结构

截断色标下的展向涡量图显示双排交错涡街结构。圆柱下侧脱落的正向逆时针涡核与上侧脱落的负向顺时针涡核沿流向交替排列，并随黏性耗散平缓衰减。

正向涡核中心依次位于 $x = 0.655\text{ m}$ 处 $+36.39\text{ s}^{-1}$、 $1.065\text{ m}$ 处 $+26.37\text{ s}^{-1}$、 $1.395\text{ m}$ 处 $+18.63\text{ s}^{-1}$ 与 $1.785\text{ m}$ 处 $+14.92\text{ s}^{-1}$。

负向涡核中心依次位于 $x = 0.865\text{ m}$ 处 $-32.04\text{ s}^{-1}$、 $1.215\text{ m}$ 处 $-22.88\text{ s}^{-1}$、 $1.595\text{ m}$ 处 $-17.51\text{ s}^{-1}$ 与 $1.995\text{ m}$ 处 $-14.61\text{ s}^{-1}$。

同号相邻涡核的平均流向波长约 `0.38 m`，即 `3.8D`。结合脱涡频率 `2.954 Hz`，推得涡核对流速度约 `1.12 m/s`，介于平均流速 `1.0 m/s` 与中心峰值流速 `1.5 m/s` 之间。上下槽道壁面伴随正负壁面涡层，并随大尺度涡核掠过发生周期性起伏。

### 速度与压力瞬时分布

速度切片图中，全场瞬时峰值流速达到 `2.207 m/s`，平均流速为 `1.043 m/s`。背风侧高速主流呈正弦蛇形摆动，绕开低速涡核交替扫过上下半区，至出口 $x = 2.2\text{ m}$ 处仍保留波状调制。

运动压力切片图中，迎风驻点附近形成高压区，采样格心最大值为 `1.924 m²/s²`。背风下肩部处于涡核卷起脱落相位，形成采样格心最小值 `-1.132 m²/s²` 的低压中心。该瞬时低压与 `BF Read Forces` 记录的末步负向升力 $C_L(10.0) = -0.839809$ 及同时刻阻力 $C_D(10.0) = 3.197394$ 一致，下游亦可见与涡核对应的交错低压团依次输运至出口。

## 7. 计算假设与局限

> [!NOTE]
> 本算例基于 14,000 单元网格与 `dt = 0.002 s` 固定时间步长求解 $Re = 100$ 层流卡门涡街，升阻力极值相对基准区间仍存在约 `1%` 至 `3%` 的离散误差。当雷诺数升高至 180 至 200 以上时，圆柱尾流会出现三维展向失稳并逐步转捩，单层二维 `empty` 挤出网格与层流假设不再适用。

同一槽道几何在低雷诺数下的稳态层流与方形截面对比分别见 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 与 [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)。

## 参考文献

- Schäfer, M., & Turek, S. (1996). *Benchmark Computations of Laminar Flow Around a Cylinder*. In Flow Simulation with High-Performance Computers II, Notes on Numerical Fluid Mechanics, Vol. 52, pp. 547–566. DOI [`10.1007/978-3-322-89849-4_39`](https://doi.org/10.1007/978-3-322-89849-4_39).

## 相关页面

- [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md)
- [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

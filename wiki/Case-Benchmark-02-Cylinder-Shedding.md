# 非稳态圆柱脱涡

保持槽道与圆柱几何完全不变，将入口截面平均速度由 `0.2 m/s` 提高至 `1.0 m/s`，圆柱雷诺数随之由 `20` 升至 `100`，显著越过圆柱绕流的超临界 Hopf 分岔临界值 $Re_{\text{crit}} \approx 47$。稳态附着双涡解在扰动下失稳，上下剪切层交替卷起并向尾流周期性释放反向涡核，流场进入自持的卡门涡街周期极限环状态。

在 Grasshopper 中回放多帧体流场切片可以直观呈现涡核向下游输运的空间相位，而精确提取脱涡频率与力系数峰值则必须依托逐时间步记录的表面力历史。一侧涡核脱落后，另一侧涡核约隔半个周期脱落，横向升力随之周期性换向，相邻两个同号升力极值（或相邻同向过零点）之间的时间间隔对应一个完整脱涡周期；阻力因上下涡核对称脉动在每个升力周期内经历两次起伏，主频为升力主频的两倍。

本文以 [`examples/grasshopper/benchmarks/02_cylinder_shedding.gh`](../examples/grasshopper/benchmarks/02_cylinder_shedding.gh) 为对象，依据 Schäfer 与 Turek（1996）的 2D-2 非稳态层流基准设定，沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的 15 块 O-Grid 网格系统分析瞬态推进、库朗数约束、周期统计与误差来源。

## 1. 物理问题与非稳态控制方程

### 计算域与几何偏心

计算域与 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 完全一致，矩形平面槽道长 $L = 2.2\text{ m}$、高 $H = 0.41\text{ m}$，圆柱直径 $D = 0.1\text{ m}$，阻塞比 $\beta = D / H \approx 0.244$。圆心置于 $(0.20, 0.20)\text{ m}$，相对槽道中线 $y = 0.205\text{ m}$ 向下偏心 $0.005\text{ m}$。

该向下偏心具有双重物理与数值作用，一方面在启动初期无需人为引入扰动即可打破上下对称性、稳定触发卡门涡街起振，另一方面使充分发展后的周期极限环呈现微弱的上下非对称性，具体表现为负向升力极值幅值略大于正向升力极值。平面网格沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后盖板自动指定为 `empty` 边界以约束展向梯度为零，外围包含 `inlet`、`outlet`、`walls` 与 `body` 四个物理补丁。

### 控制方程、运动压力与周期特征量

流体为常物性、等温、不可压缩牛顿流体，运动黏度 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。在不可压缩求解器 `incompressibleFluid` 中，符号 $p(\mathbf{x}, t) = p_{\text{static}} / \rho_{\infty}$ 表示除以常参考密度 $\rho_{\infty}$ 后的运动压力，量纲为 $\text{m}^2/\text{s}^2$。速度场 $\mathbf{u}(\mathbf{x}, t)$ 与运动压力 $p(\mathbf{x}, t)$ 满足瞬态不可压缩 Navier-Stokes 方程。

$$\nabla \cdot \mathbf{u} = 0$$

$$\frac{\partial \mathbf{u}}{\partial t} + (\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 维持充分发展平行板层流抛物线速度剖面，截面平均流速提高至 $\bar{U} = 1.0\text{ m/s}$。由上下壁面无滑移二次分布 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$ 及平均流速关系 $\bar{U} = \frac{2}{3}U_{\max}$ 可得中线峰值流速 $U_{\max} = 1.5\bar{U} = 1.5\text{ m/s}$。以底壁 $y = 0$ 为原点提取升幂多项式，入口速度可写为平均流速与无量纲速度倍率 $f(y)$ 的乘积，竖向分速度与法向压力梯度均为零。

$$u_x(0, y) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = 14.6341463415\,y - 35.6930398572\,y^2, \qquad u_y = 0, \qquad \frac{\partial p}{\partial n} = 0$$

出口截面 $x = 2.2\text{ m}$ 施加零参考运动压力 $p = 0$ 与防回流速度边界条件 `inletOutlet`，上下槽道固壁与圆柱表面施加无滑移条件 $\mathbf{u} = \mathbf{0}$。遵循 Schäfer 与 Turek（1996）2D-2 基准定义，以圆柱直径 $D$ 与入口截面平均流速 $\bar{U}$ 定义的雷诺数为 100。

$$Re = \frac{\bar{U}D}{\nu} = \frac{1.0 \times 0.1}{0.001} = 100$$

当雷诺数越过超临界 Hopf 分岔阈值 $Re_{\text{crit}} \approx 47$ 后，稳态定常尾迹对二维反对称扰动线性失稳，扰动振幅经指数增长与非线性饱和后收敛至唯一稳定的二维周期极限环，其振荡频率与幅值仅取决于几何构型与雷诺数，与初始条件无关。同时，$Re = 100$ 低于三维尾流模态 A 展向失稳临界值（约 $Re \approx 180$ 至 $190$），因此二维单层 `empty` 模型在物理上与该流动机制相符。

记 $\mathbf{n}$ 为由圆柱壁面 `body` 指向流体域的单位外法向矢量，瞬时总气动力为运动压力法向应力与黏性切应力表面积分乘以参考密度 $\rho_{\infty}$。沿阻力方向 $\mathbf{e}_D = (1, 0, 0)$ 与升力方向 $\mathbf{e}_L = (0, 1, 0)$ 投影，并以迎风投影面积 $A_{\text{ref}} = D d_z = 0.001\text{ m}^2$ 与入口平均流速 $\bar{U} = 1.0\text{ m/s}$ 归一化，可得瞬时阻力系数 $C_D(t)$ 与升力系数 $C_L(t)$。

$$C_D(t) = \frac{2F_D(t)}{\rho_{\infty} \bar{U}^2 A_{\text{ref}}} = \frac{2}{\bar{U}^2 A_{\text{ref}}} \int_S \left(-p\mathbf{n} + \nu \left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right) \cdot \mathbf{n}\right) \cdot \mathbf{e}_D \, dS$$

$$C_L(t) = \frac{2F_L(t)}{\rho_{\infty} \bar{U}^2 A_{\text{ref}}} = \frac{2}{\bar{U}^2 A_{\text{ref}}} \int_S \left(-p\mathbf{n} + \nu \left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right) \cdot \mathbf{n}\right) \cdot \mathbf{e}_L \, dS$$

底层 OpenFOAM `forceCoeffs` 函数对象启用 `rho rhoInf`（默认 `rhoInf = 1.225 kg/m³`），参考密度在分子与分母中精确抵消，确保不可压缩运动压力场与气动力系数严格自洽。进入周期极限环后，记完整脱涡周期为 $T$（物理上等于相邻两个同号升力极值之间的时间间隔），脱涡主频为 $f = 1 / T$，以圆柱直径与入口平均流速定义的无量纲 Strouhal 数为

$$St = \frac{f D}{\bar{U}} = \frac{D}{T \bar{U}}$$

由于每脱落一个涡核（不论来自上侧或下侧）均引发一次阻力脉动，阻力系数主频满足 $f_D = 2f$，因此必须依据升力系数而非阻力系数提取脱涡周期。

## 2. 入口速度剖面与圆柱边界

在米制单位的 Rhino 8 文档中加载 [`02_cylinder_shedding.gh`](../examples/grasshopper/benchmarks/02_cylinder_shedding.gh) 后，全部写出、求解与采样开关默认关闭。入口与边界段复用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的接线结构，仅将入口平均流速面板由 `0.2` 调整为 `1.0`。

### 抛物线入口缩放

![非稳态抛物线速度入口 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_01_transient_inlet.png)

`BF Velocity Profile` 将基准速度矢量与空间剖面多项式解耦。同一槽道高度 $H = 0.41\text{ m}$ 下将平均流速由 `0.2 m/s` 提高至 `1.0 m/s`（雷诺数由 20 升至 100）时，无需重新计算二次多项式系数，且上游基准速度矢量 `U_in` 可直接复用于下游 `BF Force Coefficients` 的气动力归一化。最左侧单行面板 `1.0` 接入原生 `Unit X` 节点 `U_in` 的 `F` 端口，生成基准来流矢量 `(1.0, 0, 0)` 并连入 `BF Inlet` 的 `_velocity` 端口。

随后 `BF Inlet` 的 `bc` 输出接入 `BF Velocity Profile` 的 `_inlet` 端口，原生 `Unit Y` 节点 `Y Axis` 接入 `_axis` 端口。

多行面板 `Parabola Poly` 保留与槽道高度 $H = 0.41\text{ m}$ 对应的三个升幂系数 `0`、`14.6341463415` 与 `-35.6930398572`，分别对应 $c_0 = 0$、$c_1 = 6 / H$ 与 $c_2 = -6 / H^2$ 并接入 `_factors` 端口。多项式在米制坐标 $y$ 下的求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 为无量纲速度倍率，而三个升幂系数各自的量纲依次为 $1$、$\text{m}^{-1}$ 与 $\text{m}^{-2}$。`positions_` 与 `origin_` 保持留空，表示以槽道底壁 $y = 0$ 为原点按升幂多项式模式解析。写出算例字典时，组件自动将各系数与 `(1.0, 0, 0)` 相乘，生成峰值 `1.5 m/s` 的 OpenFOAM `fixedProfile`（`polynomial`）抛物线入口。

### O-Grid 平面拓扑与三维边界

四个 `BF Edge Boundary` 组件完成边界曲线与物理条件绑定。`Wall Edges` 与 `BF Wall` 绑定为 `walls`，`Outlet Edges` 与 `BF Outlet` 绑定为 `outlet`，`Inlet Edges` 与 `BF Velocity Profile` 绑定为 `inlet`，`Cylinder Arcs` 与 `BF Wall` 绑定为 `body`。四路输出经原生 `Merge` 汇总为 `Boundaries`。

下方 Ladybug Tools 平面拓扑图与轴测边界着色图分别展示了 15 块 O-Grid 四边形、四组边界曲线以及挤出闭合后的五个三维边界补丁，几何闭合且边界归属完整。

![十五块 O-Grid 四边形与四组边界曲线平面拓扑图](assets/benchmark-02-cylinder-shedding/geom_edges_top.svg)

![几何与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/geom_bc_iso.svg)

## 3. 结构化 O-Grid 挤出网格与质量核对

### 三向加密与挤出装配

瞬态卡门涡街的脱涡频率与升力幅值对近壁剪切层解析度以及尾流区数值耗散均较为敏感。画布在 15 块 O-Grid 拓扑上通过周向、径向与尾流三条引导边控制分段密度与拉伸比，引导边空间位置如下图所示。

![三向加密引导边在 O-Grid 拓扑中的位置示意图](assets/benchmark-02-cylinder-shedding/geom_grading_strips.svg)

![三向加密引导与二维挤出建模 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_02_ogrid_extrude.png)

画布左侧三条 `BF Edge Grading` 支路对应三个加密带。蓝色 `Around Strip` 接入滑块 `Around Cells` 与拉伸比 `1.0`，默认值 `28` 使圆柱整圆均分为 112 格，圆柱壁面单格周向宽度约 `0.00280 m`。

红色 `Radial Strip` 接入滑块 `Radial Cells` 与拉伸比 `5.0`，默认值 `18` 在 OpenFOAM `simpleGrading` 末首格比 `5.0` 控制下将近壁首层径向厚度加密至约 `0.0011 m` 量级并向外平滑放宽。绿色 `Wake Strip` 接入滑块 `Wake Cells` 与末首格比 `2.6`，默认值 `168` 覆盖圆柱过渡框下游长 `1.80 m` 的尾流区并沿流向渐宽。

三条支路经 `Merge` 节点 `Gradings` 连入 `BF Extruded Mesh` 的 `grading_` 端口，同时接入 `O-Grid Quads`、`Boundaries`、回退尺度 `0.007429` 与单层挤出厚度 `0.01`。回退尺度 `0.007429` 按 $2.08D / 28$ 换算得到，源于边长 $2D = 0.20\text{ m}$ 的 O-grid 外方框按 `28` 格划分所得格宽 $2D / 28 \approx 0.007143\text{ m}$ 留出约 `4%` 裕量。`BF Extruded Mesh` 优先沿连通带传播三条 `BF Edge Grading` 规则，其余四条未指定外围结构带（三段 `0.10 m` 与上方偏心 `0.11 m`）自动按最长边除以回退尺度向上取整，依次分为 `14`、`14`、`14` 与 `15` 格，保持过渡区格宽平滑衔接。

组件最终生成 `14,000` 个六面体单元并自动将前后盖板设为 `empty`。右侧 `BF Model` 接收 `faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `02_cylinder_shedding`。

### 网格形态与 `checkMesh` 结果

ParaView 无头渲染 `Surface With Edges` 平行投影视图如下，圆柱近壁四块环向扇区贴合圆弧并平滑过渡至下游尾流区。

![全通道 O-Grid 计算网格 ParaView 无头渲染图](assets/benchmark-02-cylinder-shedding/mesh_full.png)

![圆柱周边 O-Grid 径向加密区 ParaView 无头渲染图](assets/benchmark-02-cylinder-shedding/mesh_zoom.png)

对应的 `checkMesh` 质量统计与五个边界补丁面数汇总如下，全部几何与拓扑检查通过。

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

### 瞬态求解器、库朗数约束与双时间分辨率

左侧 `BF Force Coefficients` 的 `_velocity` 端口接收基准来流矢量 `U_in`，值为 `(1.0, 0, 0)`。特征长度 `_length` 为 `0.1`，参考投影面积 `_area` 为 `0.001`，力矩中心 `center_` 由 `Construct Point` 指定为 `(0.2, 0.2, 0.005)`，其中 $z = 0.005\text{ m}$ 对应单层挤出厚度 $d_z = 0.01\text{ m}$ 的展向中面。

中央 `BF Incompressible Recipe` 设置运动黏度 `_nu_` 为 `0.001`、终止时间 `_end_time_` 为 `10.0`。向 `time_step_` 传入正值 `0.002` 后，组件由稳态 SIMPLE 自动切换为瞬态 PIMPLE 算法，默认执行 `nOuterCorrectors = 2` 次外循环与 `nCorrectors = 2` 次压力修正，不施加稳态欠松弛。由于 `turbulence_` 留空处于纯层流模式，底层写出二阶隐式时间离散格式 `backward`、二阶无限制中心对流格式 `Gauss linear` 与固定步长控制 `adjustTimeStep false`，同时将时间与场写盘精度提升至 `10` 位有效数字。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，支持写盘与运行分离，其中 `run_` 取 `False` 或 `0` 待机、`True` 或 `1` 启动交互式监控控制台、`2` 为静默后台运行。

瞬态时间步长 $\Delta t = 0.002\text{ s}$ 的选取需兼顾计算稳定性与时间精度。二阶隐式 `backward` 格式虽不存在显式格式 $Co \le 1$ 的刚性稳定性上限，但局部对流库朗数 $Co = \lVert\mathbf{u}\rVert \Delta t / \Delta s$ 仍直接控制瞬态时间截断误差与相位误差。圆柱近壁首层单元径向宽度约 `0.0011 m`、周向宽度约 `0.0028 m`，肩部切向峰值流速约 `2.0` 至 `2.2 m/s`，沿主流方向的先验库朗数量级估算为 $U \Delta t / \Delta s \approx 1.4$ 至 `1.6`。实际求解过程中，OpenFOAM 按各单元面通量严格评估的局部库朗数全场均值约 `0.269`，圆柱近壁细网格处瞬时最大库朗数约 `1.64`，全程峰值 `1.73`。局部最大库朗数略高于 `1` 在两步 PIMPLE 外循环下保持数值稳定，但仍会对周期峰值带来一定的时间离散误差。

由 $St \approx 0.30$ 先验估算脱涡主频 $f = St \bar{U} / D \approx 3.0\text{ Hz}$，单周期约 `0.33 s`。算例设终止时间 `_end_time_ = 10.0`（约 30 个脱涡周期），并在下游统计阶段以 `start_ = 5.0` 截去前 5 秒启动过渡段，保证分析窗口落在充分发展的周期极限环内。

> [!NOTE]
> 瞬态求解必须明确区分两类输出的时间分辨率差异。其一，表面气动力函数对象按 `writeControl timeStep` 与 `writeInterval 1` 执行高频逐时步记录，每推进 `0.002 s` 向 `forceCoeffs.dat` 追加一行积分结果，全程保留从 $t = 0\text{ s}$ 至 $t = 10.0\text{ s}$ 全部 `5,001` 个时间步（每个脱涡周期包含约 `169` 个数据点），且不受 `keep_` 写盘保留帧数限制。其二，完整体流场按写盘间隔 $\Delta t_{\text{write}} = 0.04\text{ s}$（即每 `20` 个计算步写出 1 帧）输出，`keep_ = 16` 对应 `purgeWrite 16`，仅保留末段 `9.40 s` 至 `10.00 s` 共 `0.60 s` 的 16 帧体场数据，每个脱涡周期仅涵盖 `8` 至 `9` 张相位切片。因此，脱涡主频与气动力峰谷值须严格依据逐时步 `forceCoeffs.dat` 计算，而稀疏写盘的体流场帧专门用于尾流涡核空间结构与相位演化的可视化回放。

### 推进稳定性与文献对比

`Run CFD` 切为 `True` 后，求解器以固定步长 $\Delta t = 0.002\text{ s}$ 推进 `5,000` 个时间步至 `10.0 s`。右侧 `BF Read Forces` 从 `case_dir` 读取完整升阻力时程，向 `start_` 传入 `5.0` 截取后半段 $t \in [5.0, 10.0]\text{ s}$，共包含 `2,501` 个时间步与 `13` 个完整升力周期。

在物理定义上，脱涡周期 $T$ 为相邻两个同号升力极值（例如相邻正向升力峰）之间的时间间隔。若在离散时间步序列上直接读取相邻极值时刻，单周期测算结果会受限于步长 $\Delta t = 0.002\text{ s}$ 的时间网格量化误差。当 `BF Read Forces` 的 `periodic_` 端口切为 `True` 时，组件在稳态周期窗口内以升力系数均值为参考基线，通过对相邻时间步线性插值精确定位全部上升过零时刻 $t_0, t_1, \dots, t_N$（与相邻同号升力极值具有严格一致的周期 $T$，且在过零点附近斜率最大、插值抗噪性最高），再以多周期总时距计算平均频率 $f = N / (t_N - t_0)$ 与 Strouhal 数 $St = f D / \bar{U}$。

本算例输出脱涡主频 `frequency = 2.954250 Hz`（对应平均周期 $T = 1 / f \approx 0.3385\text{ s}$），无量纲 Strouhal 数 `strouhal = 0.295425`。在保留的 16 帧体流场中，选取相隔 `4` 帧（即 `0.16 s`，接近半周期 `0.169 s`）的两张展向涡量切片，即可清晰对照上下涡核的半周期反相交替。

下表将 $t \in [5.0, 10.0]\text{ s}$ 周期稳态统计结果与 Schäfer 与 Turek（1996）2D-2 基准区间逐项对照。

| 物理量 | 计算值 | 文献基准区间 |
| :--- | :---: | :---: |
| 最大阻力系数 $C_{D,\max}$ | `3.200199` | `3.2200` 至 `3.2400` |
| 最小阻力系数 $C_{D,\min}$ | `3.146420` | 周期波动下界 |
| 平均阻力系数 $\bar{C}_D$ | `3.173506` | 周期均值参考 |
| 正向最大升力系数 $C_{L,\max}$ | `0.962882` | `0.9900` 至 `1.0100` |
| 负向最小升力系数 $C_{L,\min}$ | `-0.997746` | 偏心对称负峰值 |
| 脱涡主频 $f$ | `2.954250 Hz` | `2.95` 至 `3.05 Hz` |
| Strouhal 数 $St$ | `0.295425` | `0.2950` 至 `0.3050` |
| 末帧流量守恒相对误差 | `0.0193%` | 应趋近于零 |

Strouhal 数 `0.295425` 落入文献基准区间 `0.2950` 至 `0.3050`。将统计起点 `start_` 依次后移至 `5.0 s`、`6.0 s`、`7.0 s` 与 `8.0 s` 检验截断敏感性时，$C_{D,\max}$、$C_{L,\max}$ 与 $St$ 均保持五位有效数字不变，证实流动已完全脱离启动瞬态并进入稳定极限环，排除了窗口截断误差。

频率落入基准区间的同时，两个力系数峰值仍略低于文献区间下限。按区间下限折算，$C_{D,\max} = 3.200199$ 较 `3.2200` 偏低约 `0.61%`，$C_{L,\max} = 0.962882$ 较 `0.9900` 偏低约 `2.74%`。由于圆柱向下偏心 `0.005 m` 使极限环正负峰不对称，评价正向升力极值时不可用负峰幅值 `0.997746` 替代。在已排除统计窗口截断后，上述幅值偏低主要归因于两类数值离散误差的叠加，一是 `14,000` 单元单套 O-Grid 的空间离散误差，二是固定步长 $\Delta t = 0.002\text{ s}$ 在圆柱近壁区产生局部最大库朗数 `1.64`（峰值 `1.73`）以及有限的 `2` 次 PIMPLE 外循环所引入的时间离散耗散与相位误差。开展收敛性分析时，可先保持当前网格不变并将 `time_step_` 减半至 `0.001 s` 分离时间截断误差，再加密 O-Grid 单元检验空间网格独立性。

末帧入口与出口的单宽体积流量分别为 `0.409909 m²/s` 与 `0.409988 m²/s`，两端相差 `0.000079 m²/s`，约占连续理论单宽流量 $Q = \bar{U}H = 0.410000\text{ m}^2/\text{s}$ 的 `0.0193%`。入口采样速度相对解析抛物线的最大偏差为 `1.32e-03 m/s`。

## 5. 回放涡街与设置涡量色标

### 批量提取十六个时间帧

![规则采样网格与多帧解耦提取 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_04_probe_series_sampling.png)

采样平面构造沿用 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 的配置。面板 `0,0,0.005` 接入 `XY Plane` 定位至展向中面 $z = 0.005\text{ m}$，经 `Rectangle` 范围 `0 To 2.2` 与 `0 To 0.41`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 220` 与 `V = 41`，生成 `9,020` 个 `0.01 m` 乘 `0.01 m` 均匀采样单元。

网格接入 `BF Post Probe Grid` 的 `_geo` 端口，`_name_` 设为 `probe_grid`，多行面板 `_fields_` 依次填入 `omegaZ`、`U` 与 `p`。

随后 `case_dir` 与 `probe_cloud` 连入 `BF Probe Series`，`times_` 留空表示遍历全部 `16` 个非零写盘时刻 `9.40 s` 至 `10.00 s`。其 `run_` 端口同样支持 `False` 或 `0` 待机、`True` 或 `1` 交互式控制台提取以及 `2` 静默后台提取，`Run Post` 切为 `True` 后自动置空圆柱内部 `80` 个面心并保留原始索引顺序，每帧输出 `8,940` 个有效流体点结果路径。

### 截断色标涡量预览

![末帧选择与截断色标涡量可视化 Grasshopper 局部画布](assets/benchmark-02-cylinder-shedding/gh_snippet_05_series_vorticity_vis.png)

可视化支路将 `results` 接入 `List Item` 的 `L` 端口。整数滑块 `Frame` 范围为 `0` 至 `15`，当前置于末帧 `15`，对应 $t = 10.00\text{ s}$，相邻帧间隔 `0.04 s`。值列表 `Field` 默认选中 `omegaZ` 并提供 `U` 与 `p` 选项，接入 `BF Load Probe Result` 的 `_field_` 端口，`color_mode_` 接入 `1`。`BF Load Probe Result` 的 `color_mode_` 提供 `0` 单元常色、`1` 连续平滑、`2` 格心点着色与 `3` 邻域平滑四种模式，本案选 `1` 以平滑呈现卡门涡核轮廓而不引入额外的邻域滤波失真。

> [!NOTE]
> 圆柱附着剪切层的瞬时展向涡量极值达 `-333.36 s⁻¹` 至 `+359.30 s⁻¹`，而尾流自由卡门涡核的涡量幅值集中在 `±10` 至 `±36 s⁻¹` 量级。画布在 `LB Legend Parameters` 中显式设置 `min_ = -20` 与 `max_ = 20`，配合 `LB Color Range` 索引 `0` 默认彩虹色带，防止壁面薄剪切层极值压缩尾流涡街的色阶动态范围。

## 6. 从升力周期到涡核间距

以下三张末帧 $t = 10.00\text{ s}$ 切片图采用 `LB Color Range` 索引 `0` 与 `color_mode_ = 1`，经 Ladybug Tools `VisualizationSet.to_svg` 无头导出。展向涡量图采用 `[-20, 20] s⁻¹` 截断色标，速度与压力图采用全量程自动色标。

![末帧展向涡量卡门涡街切片 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/field_omegaZ.svg)

![末帧速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/field_U.svg)

![末帧运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-02-cylinder-shedding/field_p.svg)

### 卡门涡街涡量结构

截断色标下的展向涡量图清晰呈现双排交错的卡门涡街结构。圆柱下侧脱落的正向逆时针涡核与上侧脱落的负向顺时针涡核沿流向交替排列，并在向下游输运过程中因黏性扩散平缓衰减。

在 `220` 乘 `41` 规则探针网格面心上定位到的正向涡核中心依次位于 $x = 0.655\text{ m}$ 处 `+36.39 s⁻¹`、$1.065\text{ m}$ 处 `+26.37 s⁻¹`、$1.395\text{ m}$ 处 `+18.63 s⁻¹` 与 $1.785\text{ m}$ 处 `+14.92 s⁻¹`。负向涡核中心依次位于 $x = 0.865\text{ m}$ 处 `-32.04 s⁻¹`、$1.215\text{ m}$ 处 `-22.88 s⁻¹`、$1.595\text{ m}$ 处 `-17.51 s⁻¹` 与 $1.995\text{ m}$ 处 `-14.61 s⁻¹`。上述坐标分辨率受规则探针网格步距 `0.01 m` 约束，存在半格距量级的空间定位截断。

同号相邻涡核的平均流向波长 $\lambda$ 约为 `0.38 m`，即 `3.8D`。结合逐时步升力历史提取的脱涡主频 $f = 2.954\text{ Hz}$，推得涡核对流输运速度 $U_c = \lambda f \approx 1.12\text{ m/s}$，位于槽道截面平均流速 `1.0 m/s` 与中心峰值流速 `1.5 m/s` 之间。上下槽道壁面伴随正负壁面诱导涡层，并随大尺度主流涡核掠过呈现周期性波动。

### 速度与压力瞬时分布

速度切片图中，全场瞬时采样峰值流速达到 `2.207 m/s`，平均流速为 `1.043 m/s`。背风侧高速主流呈正弦蛇形摆动，绕开低速涡核交替扫过上下半区，至出口截面 $x = 2.2\text{ m}$ 处仍保留明显的波状速度调制。

运动压力切片图中，迎风驻点附近形成高压区，规则探针格心最大值为 `1.924 m²/s²`。在末帧 $t = 10.00\text{ s}$ 相位下，圆柱背风下肩部正处于涡核卷起脱落阶段，形成格心最小值 `-1.132 m²/s²` 的低压中心。该下侧低压吸力区直接对应 `BF Read Forces` 记录的末步负向升力 $C_L(10.0) = -0.839809$ 及同时刻阻力 $C_D(10.0) = 3.197394$。下游尾迹中亦可见与各涡核中心严格对应的交错低压团依次向下游输运至出口。需要说明的是，规则探针网格面心未与圆柱壁面完全重合，切片读出的压力与涡量极值包含近壁采样偏移截断，而气动力系数来自体网格壁面单元的直接应力积分。

## 7. 计算假设与局限

> [!NOTE]
> 本例采用 `14,000` 个六面体单元与 `0.002 s` 固定时间步长求得二维瞬态层流解。在周期稳态窗口内，脱涡主频与 Strouhal 数落入文献基准区间，但升阻力正峰仍分别偏低 `2.74%` 与 `0.61%`，需通过缩小时间步长降低近壁库朗数以及加密网格进一步收敛。此外，单层 `empty` 网格仅描述二维流动，若雷诺数进一步升高至三维尾流失稳区（$Re \gtrsim 180$），必须构建全三维展向网格并合理设定展向周期或壁面边界。

同一槽道几何在低雷诺数下的稳态层流与方形截面对比分别见 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 与 [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)。

## 参考文献

- Schäfer, M., & Turek, S. (1996). *Benchmark Computations of Laminar Flow Around a Cylinder*. In Flow Simulation with High-Performance Computers II, Notes on Numerical Fluid Mechanics, Vol. 52, pp. 547–566. DOI [`10.1007/978-3-322-89849-4_39`](https://doi.org/10.1007/978-3-322-89849-4_39).

## 相关页面

- [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md)
- [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

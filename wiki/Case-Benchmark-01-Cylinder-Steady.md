# 稳态圆柱绕流

在雷诺数 $Re=20$ 的槽道中，圆柱背后有一对稳定的回流涡。两侧流线看起来近乎对称，圆柱却承受着微小的升力。要解释这个读数，先看圆心和槽道中线之间的 `5 mm` 偏差，再看上下间隙里的流速与压力。

Grasshopper 案例 [`01_cylinder_steady.gh`](../examples/grasshopper/benchmarks/01_cylinder_steady.gh) 采用 Schäfer 与 Turek（1996）的 2D-1 设定。画布用抛物线入口和环绕圆柱的 O 型网格求取稳态解。求解后，一条支路对圆柱表面受力积分，另一条沿尾流采样。两个结果对网格和取样位置的敏感程度不同。

## 1. 物理问题与控制方程

### 计算域与边界定义

计算域为长 $L = 2.2\text{ m}$、高 $H = 0.41\text{ m}$ 的矩形平面槽道，覆盖 $x \in [0, 2.2]\text{ m}$ 与 $y \in [0, 0.41]\text{ m}$。圆柱直径为 $D = 0.1\text{ m}$，对应半径 $R = 0.05\text{ m}$，圆心位于 $(0.20, 0.20)\text{ m}$。

槽道几何中线为 $y = 0.205\text{ m}$，圆柱圆心向下偏心 $0.005\text{ m}$。该偏心使圆柱上下两侧的绕流速度与压力产生轻微不对称，从而诱发量级约为 $0.01$ 的正向升力。

> [!NOTE]
> 底层有限体积求解器运行于三维网格。平面网格沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后两个平面自动设为 `empty` 边界以屏蔽展向梯度，整个计算域包含 `inlet`、`outlet`、`walls`、`body` 与 `frontAndBack` 五个边界补丁。

### 控制方程与无量纲参数

流体设为常物性、等温、不可压缩牛顿流体，运动黏度取 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。稳态流动满足连续性与动量方程，其中 $p$ 为除以密度后的运动压力，单位为 $\text{m}^2/\text{s}^2$。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nu \nabla^2 \mathbf{u}$$

入口截面 $x = 0$ 施加充分发展平行板层流抛物线速度剖面，分布形式与 [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md) 一致。由上下固壁无滑移的二次抛物线 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$ 对槽道高度 $H$ 积分，可得截面平均流速与中线峰值流速满足 $\bar{U} = \frac{1}{H}\int_0^H u_x(y)\thinspace dy = \frac{2}{3}U_{\max}$，即 $U_{\max} = 1.5\bar{U}$。代入展开并提取升幂多项式，即可写为平均流速与无量纲速度倍率 $f(y)$ 的乘积。

$$u_x(0, y) = 6\bar{U}\frac{y}{H}\left(1 - \frac{y}{H}\right) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = \bar{U} f(y)$$

本算例取截面平均流速 $\bar{U} = 0.2\text{ m/s}$，对应中线峰值流速 $U _ {\max} = 0.3\text{ m/s}$，竖向速度与法向压力梯度均为零。

$$u_x(0, y) = 2.92682926829\thinspace y - 7.13860797145\thinspace y^2, \quad u_y = 0, \quad \frac{\partial p}{\partial n} = 0$$

出口截面 $x = 2.2\text{ m}$ 给定参考静压 $p = 0$，上下槽道壁与圆柱表面均施加无滑移条件 $\mathbf{u} = \mathbf{0}$。以圆柱直径和截面平均流速计算的雷诺数为 20。

$$Re = \frac{\bar{U}D}{\nu} = \frac{0.2 \times 0.1}{0.001} = 20$$

该雷诺数远低于圆柱绕流转入周期脱涡的临界值 $Re _ {\text{crit}} \approx 47$，因此本案例采用稳态层流求解，不引入湍流模型。

圆柱表面 `body` 上的阻力 $F_D$ 沿 $+X$ 方向，升力 $F_L$ 沿 $+Y$ 方向。依据参考投影面积 $A _ {\text{ref}} = D d_z = 0.001\text{ m}^2$ 与特征速度 $\bar{U} = 0.2\text{ m/s}$，归一化阻力系数 $C_D$ 与升力系数 $C_L$ 定义如下。

$$C_D = \frac{2F_D}{\rho \bar{U}^2 A_{\text{ref}}}, \qquad C_L = \frac{2F_L}{\rho \bar{U}^2 A_{\text{ref}}}$$

## 2. 抛物线入口与 O 型网格边界

在米制单位的 Rhino 8 文档中打开 [`01_cylinder_steady.gh`](../examples/grasshopper/benchmarks/01_cylinder_steady.gh) 时，全部网格、求解与后处理开关默认处于关闭状态。画布由左至右依次组织入口构建、几何分块与边界绑定。

### 抛物线速度入口

![抛物线速度入口 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_01_inlet_profile.png)

入口设置通过 `BF Velocity Profile` 将基准速度矢量与空间剖面多项式解耦。这种解耦带来两方面工程便利，一是在槽道高度 $H$ 保持不变时切换雷诺数或来流平均速度无需重算多项式系数（如 [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md) 仅调整入口风速即可复用同一系数面板），二是上游基准速度矢量可直接复用于下游 `BF Force Coefficients` 的升阻力归一化。

数值面板 `0.2` 接入原生 `Unit X` 的 `F` 端口，生成沿 $+X$ 方向、大小为 `0.2 m/s` 的基准来流矢量 `(0.2, 0, 0)`，再经 `V` 端口接入 `BF Inlet` 的 `_velocity` 端口。由于工况为等温流动，`_temperature_c_` 保持留空。

随后 `BF Inlet` 的 `bc` 输出连入 `BF Velocity Profile` 的 `_inlet` 端口。下方原生 `Unit Y` 输出轴向矢量 `(0, 1, 0)` 连入 `_axis` 端口，指定速度随 $y$ 坐标分布。

多行面板 `Parabola Poly` 提供二次多项式的三个升幂系数 `0`、`14.6341463415` 与 `-35.6930398572`，分别对应 $c_0 = 0$、 $c_1 = 6/0.41$ 与 $c_2 = -6/0.41^2$，接入 `_factors` 端口。需要明确区分求值结果与系数的物理量纲，多项式在米制坐标 $y$ 下的求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 是无量纲速度倍率，而三个升幂系数 $c_0$、 $c_1$、 $c_2$ 的量纲分别为 $1$、 $\text{m}^{-1}$ 与 $\text{m}^{-2}$。

> [!NOTE]
> `BF Velocity Profile` 的 `positions_` 与 `origin_` 端口保持留空，表示以 $y = 0$ 为坐标原点启用解析多项式模式，并将 `_factors` 按 $c_0, c_1, c_2$ 升幂次序解析。写出边界字典时，组件自动将每个系数与 `BF Inlet` 的基准速度矢量 `(0.2, 0, 0)` 相乘，生成 OpenFOAM `fixedProfile`（`polynomial`）抛物线入口边界。

### 二维 O-Grid 扇区与边界绑定

二维挤出网格由共面且方向一致的四边形块组成，外围边曲线用于识别物理边界补丁。槽道平面共划分为 15 块四边形，其中围绕圆柱布置 4 块环向 O-grid 扇区以贴合圆弧曲率，外围拼接 11 块矩形块延伸至进出口与上下槽壁。

以圆柱底部扇区为例，先用 `Arc 3Pt` 通过起点 `(0.165, 0.165, 0)`、弧顶中点 `(0.2, 0.15, 0)` 与终点 `(0.235, 0.165, 0)` 生成 90 度圆弧。再用三条 `Line` 连接外框边与两条径向斜边，接入 `Edge Surface` 构成单块曲面。最后送入 `Mesh Surface` 并将 `U` 与 `V` 均设为 `1`，转化为单块拓扑四边形单元。

![原生 Grasshopper 参数化构建单块 O-Grid 扇区局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_00_parametric_ogrid.png)

将 15 块共面四边形拼合后得到 `O-Grid Quads` 网格与四组边界曲线，分别为 `Wall Edges`、`Outlet Edges`、`Inlet Edges` 与 `Cylinder Arcs`。下方的 Ladybug Tools 平面拓扑图标出了 15 块四边形布局及四组边界曲线的空间位置，与画布中的曲线容器一一对应。

![十五块 O-Grid 四边形与四组边界曲线平面拓扑图](assets/benchmark-01-cylinder-steady/geom_edges_top.svg)

![四组边界曲线与物理条件绑定 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_02_edge_boundaries.png)

画布通过四个 `BF Edge Boundary` 组件完成曲线与边界条件绑定。第一行将 `Wall Edges`、文本面板 `walls` 与默认 `BF Wall` 的 `bc` 输出绑定。第二行将 `Outlet Edges`、面板 `outlet` 与零参考压 `BF Outlet.bc` 绑定。

第三行将 `Inlet Edges`、面板 `inlet` 与上一步生成的 `Parabolic Inlet` 绑定。第四行将 `Cylinder Arcs`、面板 `body` 与无滑移壁面 `BF Wall.bc` 绑定。四条支路的 `boundary` 输出汇入原生 `Merge` 组件的 `D1` 至 `D4` 端口，生成 `Boundaries` 列表。

### 轴测几何与边界核查

组装后的模型接入 `BF Visualize by BC`，按边界条件颜色在三维空间检查闭合性与补丁归属。下图由 Ladybug Tools `VisualizationSet.to_svg` 导出，包含左侧入口面、右侧出口面、上下槽道壁面、偏心圆形障碍物壁面以及前后单层挤出盖板，全部边界曲线挤出后无漏面或错配。

![几何与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/geom_bc_iso.svg)

## 3. 结构化 O-Grid 挤出网格与模型组装

### 三向加密引导与挤出建模

圆柱近壁边界层速度梯度陡峭，下游尾流区较长，因此通过 15 块 O-grid 拓扑上的周向、径向与尾流三条代表引导边分别控制分段数与拉伸比。结构化分块网格具有拓扑传递性，代表边的分段规律会自动沿连通结构带传播。下图在平面拓扑上高亮标出了 `Around Strip`、`Radial Strip` 与 `Wake Strip` 对应的几何边。

![三向加密引导边在 O-Grid 拓扑中的位置示意图](assets/benchmark-01-cylinder-steady/geom_grading_strips.svg)

![三向加密引导与二维挤出建模 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_03_mesh_and_model.png)

画布左侧并列三条 `BF Edge Grading` 支路。蓝色 `Around Strip` 连接滑块 `Around Cells` 与面板 `1.0`，当前滑块值为 `28`，可调范围 12 至 48，使每段 90 度圆弧均分为 28 格、整圆共 112 格。

红色 `Radial Strip` 连接滑块 `Radial Cells` 与拉伸比面板 `5.0`，当前滑块值为 `18`，可调范围 8 至 36。在 `BF Edge Grading` 对应的 OpenFOAM `simpleGrading` 定义中，拉伸比表示沿有向边末端格宽与首端格宽之比。`Radial Strip` 由圆柱壁面指向外围方框，取 `5.0` 使近壁首层径向厚度加密至约 `0.0011 m` 量级并向外平滑放宽至约 `0.0055 m`，与外框单元平稳衔接。

绿色 `Wake Strip` 连接滑块 `Wake Cells` 与拉伸比面板 `2.6`，当前滑块值为 `168`，可调范围 60 至 240，覆盖圆柱过渡框下游长 `1.80 m` 的尾流直段，首格宽约 `0.0064 m` 并沿流向以末首格比 `2.6` 渐宽至出口处的约 `0.0166 m`。三条支路的 `grading` 输出经原生 `Merge` 送往下游。

随后各输入汇入 `BF Extruded Mesh`。`_quads` 接入 `O-Grid Quads`，`_boundaries` 接入 `Boundaries`，`_depth` 接入挤出厚度 `0.01`，`grading_` 接入合并后的引导列表。`_cell_size` 接入按 $2.08D/28 \approx 0.007429\text{ m}$ 换算的回退尺度 `0.007429`。

> [!NOTE]
> 围绕圆柱的 O-grid 外方框边长为 $2D = 0.20\text{ m}$，按 `Around Cells = 28` 划分时外框单格宽为 $2D/28 \approx 0.007143\text{ m}$，系数 `2.08` 在该尺度上预留约 `4%` 裕量。`BF Extruded Mesh` 优先沿拓扑连通带传播三条 `BF Edge Grading` 规则，对未被引导边覆盖的其余四条外围结构带（上游 `0.10 m`、过渡框紧邻下游 `0.10 m`、下方 `0.10 m` 与偏心上方 `0.11 m`），则按该带最长边除以回退尺度 `_cell_size` 并向上取整均匀分段，依次得到 `14`、`14`、`14` 与 `15` 格。采用 $2.08D/28$ 使偏心上方 `0.11 m` 结构带保持 `15` 格而非 `16` 格，格宽 `0.00733 m` 与相邻外框高度匹配，从而形成入口 `57` 面与总计 `14,000` 个六面体单元。

组件自动将前后两面设为 `empty`，在 `n_cells` 端口输出总单元数 `14000`。

最右侧的 `BF Model` 接收 `BF Extruded Mesh` 的 `faces` 与 `mesh_settings` 输出，经面板将 `_study_type_` 设为 `indoor`、`_name_` 设为 `01_cylinder_steady`，输出完整计算模型。

### 网格形态与质量统计

经 ParaView 无头渲染 `Surface With Edges` 平行投影模式查看全通道与圆柱近壁网格，四块环向扇区贴合圆形轮廓并平滑过渡至外围矩形网格，圆柱表面无阶梯锯齿或退化三角形单元。

![全通道 O-Grid 计算网格 ParaView 无头渲染图](assets/benchmark-01-cylinder-steady/mesh_full.png)

![圆柱周边 O-Grid 径向加密区 ParaView 无头渲染图](assets/benchmark-01-cylinder-steady/mesh_zoom.png)

`checkMesh` 质量统计与五个边界补丁面数汇总如下表，全部检查项通过且边界补丁完整。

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

这里的参考面积是垂直于来流的投影面积 $D d_z=0.1\times0.01=0.001\ \mathrm{m^2}$。若只改变挤出厚度，应同步更新 `_area`。对单层二维流动，积分力和参考面积都随厚度成比例变化，归一化后的力系数应保持不变。

三个面板 `0.2`、`0.2` 与 `0.005` 经 `Construct Point` 生成圆柱轴线中点 `(0.2, 0.2, 0.005)` 并接入 `center_`。其中 $z = 0.005\text{ m}$ 取单层挤出厚度 $d_z = 0.01\text{ m}$ 的展向中面 $d_z / 2$，使力矩参考中心与三维几何对称中面重合。`lift_` 留空时默认取 $+Y$ 为升力正方向，输出 `forces` 送往求解组件。

中央 `BF Incompressible Recipe` 管理算例写出、建网与求解。顶部 `model_` 接收 `BF Model`，气动力定义接入 `forces_`，底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`。`_write_` 与 `run_` 实现算例写盘与求解执行分离，仅将 `_write_` 设为 `True` 而 `run_` 保持 `False` 时只写出 OpenFOAM 字典供核查而不启动计算，`_write_` 设为 `False` 则同时阻断写盘与求解。`run_` 支持 `False`（或 `0`，保持待机）、`True`（或 `1`，启动带交互式进度监控控制台的求解）以及 `2`（静默后台求解）。

四个标量面板依次设置运动黏度 `_nu_` 为 `0.001`、最大迭代步数 `_end_time_` 为 `2500`、写盘间隔 `interval_` 为 `250` 以及保留步数 `keep_` 为 `2`。最大步数 `2500` 为稳态 SIMPLE 预留充裕的迭代上限，确保求解器在残差达标后自动停机而非提前截断。写盘间隔 `250` 便于长程迭代期间观察中间场或断点续算且不增加频繁磁盘写入开销，`keep_ = 2` 对应 OpenFOAM `purgeWrite 2`，仅保留最新两个写盘目录以控制磁盘占用。

> [!NOTE]
> `BF Incompressible Recipe` 的 `time_step_` 与 `turbulence_` 端口均保持留空。`time_step_` 留空启用稳态 SIMPLE 算法，`turbulence_` 留空则按纯层流方程求解。

### 收敛历程与基准对比

将 `Run CFD` 切换为 `True` 后，组件执行建网、`checkMesh` 检验与稳态迭代。第 5 步初始残差为 $U_x = 8.48 \times 10^{-2}$、 $U_y = 2.14 \times 10^{-1}$ 与 $p = 2.76 \times 10^{-1}$。

残差随后单调下降，至第 550 步收敛于 $U_x = 4.15 \times 10^{-8}$、 $U_y = 9.85 \times 10^{-8}$ 与 $p = 5.31 \times 10^{-8}$，达到阈值后自动写盘停止。

右侧 `BF Read Forces` 从 `case_dir` 读取升阻力时程，在 `drag` 与 `lift` 端口输出收敛后的气动力系数。下表将本算例结果与 Schäfer 与 Turek（1996）2D-1 基准区间逐项对照。

| 物理量 | 计算值 | 文献基准区间 |
| :--- | :---: | :---: |
| 阻力系数 $C_D$ | `5.571339` | `5.5700` 至 `5.5900` |
| 升力系数 $C_L$ | `0.010846` | `0.0104` 至 `0.0110` |
| 回流区长度 $L_a$ | `0.080 m` | `0.0842` 至 `0.0852 m` |
| 进出口流量相对误差 | `0.0190%` | 应趋近于零 |

阻力和升力系数都落在文献区间内，回流长度却比区间下限短约 `4.2 mm`。这里的受力来自圆柱表面积分，回流长度取决于尾流中流向速度过零的位置。沿流向的规则探针间距为 `10 mm`，大于这项偏差。若要进一步分辨差异，可以先固定计算网格，在尾流过零点附近加密采样，再换用更细的流场网格对照。

第 `550` 步的入口与出口采样截面单宽流量分别为 `0.081832 m²/s` 和 `0.081848 m²/s`，相对差约 `0.0190%`。

入口采样速度相对理论抛物线公式的最大偏差为 `3.14e-04 m/s`。同一槽道拓扑在方形障碍物下的对比见 [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)。

## 5. 在圆柱周围布置速度与压力探针

后处理拆分为规则采样网格提取与 Ladybug Tools 可视化装配两个独立环节，更换显示物理场或调整色标无需重新求解。

### 规则采样平面与后置提取

![规则采样网格与解耦提取 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_05_probe_sampling.png)

面板 `0,0,0.005` 接入 `XY Plane` 的原点 `O`，将采样平面置于展向中面 $z = 0.005\text{ m}$。该平面连入 `Rectangle` 的 `P` 端口，范围取 `0 To 2.2` 与 `0 To 0.41`。

矩形经 `Boundary Surfaces` 转为平面后，由 `Mesh Surface` 按 `U = 220` 与 `V = 41` 剖分为 9,020 个 `0.01 m` 乘 `0.01 m` 规则单元。

网格自 `M` 端口接入 `BF Post Probe Grid` 的 `_geo` 端口，面板 `probe_grid` 接入 `_name_`，多行面板 `U`、`p`、`omegaZ` 接入 `_fields_`，输出 `probe_cloud`。

采样矩形无需挖除圆柱孔洞，落入圆柱内部的 80 个面心在提取阶段保持原有数组索引位置并置空。随后 `case_dir` 与 `probe_cloud` 接入 `BF Probe Series`，其 `run_` 端口同样采用 `False`（或 `0`，待机）、`True`（或 `1`，交互式控制台提取）与 `2`（静默后台提取）控制模式。`Run Post` 切为 `True` 后提取速度、压力与展向涡量场 `omegaZ`，从 `results` 输出时间帧列表。

### Ladybug Tools 视口预览

![帧选择与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/benchmark-01-cylinder-steady/gh_snippet_06_ladybug_preview.png)

`results` 接入原生 `List Item` 的 `L` 端口，滑块 `Frame` 通过 `i` 端口选定目标帧并接入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 包含 `U`、`p` 与 `omegaZ` 三个选项接入 `_field_`，面板 `1` 接入 `color_mode_`。`color_mode_` 支持四种着色模式，分别为 `0`（单元常色，默认逐面纯色）、`1`（连续平滑，按边连通有效单元顶点反距离加权插值）、`2`（格心点着色，插值同时保留单元中心实测值）与 `3`（邻域平滑，仅作显示着色的邻域加权滤波）。本案选用 `1` 以消除规则采样网格的色块阶梯感，同时不对原始极值施加额外空间滤波。

下方色标支路将面板 `0` 接入 `LB Color Range` 的 `_index_` 端口，索引 `0` 对应 Ladybug Tools 内置默认彩虹色带，输出 `colors` 至 `LB Legend Parameters` 的 `colors_` 端口，再将 `leg_par` 连入 `legend_par_` 端口。

最终 `8,940` 个有效流体单元封装为 `VisualizationSet`，经 `vis_set` 送入 `LB Preview VisualizationSet` 在 Rhino 视口呈现。

## 6. 尾流长度、驻点压差与涡量

以下三张流场切片图采用与画布一致的 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1` 连续着色设置，经 Ladybug Tools `VisualizationSet.to_svg` 无头导出。圆柱内部 80 个无效探针单元在绘图中自动留白。

![速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/field_U.svg)

![运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/field_p.svg)

![展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-01-cylinder-steady/field_omegaZ.svg)

### 速度场分布

圆柱两侧间隙中的流速峰值达到 `0.4045 m/s`，高于入口中线的 `0.30 m/s`。在背风侧，判断回流需要查看速度矢量的 $x$ 分量，单看风速大小无法辨认方向。沿圆心高度 $y=0.20\ \mathrm m$，$u_x$ 在 $x\approx0.33\ \mathrm m$ 由负转正。从圆柱后缘 $x=0.25\ \mathrm m$ 量起，回流长度约为 `0.080 m`，即 $0.80D$。

### 压力场与展向涡量

迎风驻点附近形成高压峰，近壁采样格心极值为 `0.1245 m²/s²`。上下绕流加速区静压降低，背风面保持低压，前后压差构成主要阻力来源。下游直管段受壁面黏性剪切控制呈线性压降，直至出口参考压归零。

由于 `220` 乘 `41` 规则探针网格距前后驻点壁面最近的格心仍有约 `0.007 m` 间距，读出的采样压差 `0.1103 m²/s²` 略低于壁面驻点基准 `0.1172` 至 `0.1176 m²/s²`。

展向涡量图中，圆柱上下表面分离出符号相反、轮廓平直的正负剪切层，极值分别为 `-35.58 s⁻¹` 与 `+35.14 s⁻¹`。受圆柱 `0.005 m` 向下偏心影响，全场平均涡量呈微弱负值 `-8.47e-05 s⁻¹`。尾迹未见交替摆动的涡街结构，与稳态层流特征相符。

## 7. 计算假设与局限

> [!NOTE]
> 本例在 `14,000` 个单元的一套网格上求得稳态解。升阻力与基准相符，回流长度和近壁压差仍有偏差。提高来流速度后，应查看升力时程能否趋于常值。若升力持续交替变化，应转用瞬态计算。

相同几何拓扑在 $Re = 100$ 下的瞬态周期脱涡算例见 [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)。

## 参考文献

- Schäfer, M., & Turek, S. (1996). *Benchmark Computations of Laminar Flow Around a Cylinder*. In Flow Simulation with High-Performance Computers II, Notes on Numerical Fluid Mechanics, Vol. 52, pp. 547–566. DOI [`10.1007/978-3-322-89849-4_39`](https://doi.org/10.1007/978-3-322-89849-4_39).

## 相关页面

- [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)
- [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)
- [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

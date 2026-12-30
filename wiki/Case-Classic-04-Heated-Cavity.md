# 封闭热方腔自然对流

侧壁存在温差的封闭方腔是建筑热环境与传热流体力学中的自然对流基准构型。左侧竖壁保持高温、右侧竖壁保持低温且上下水平壁面绝热时，热壁近旁空气受热膨胀、密度降低并沿壁面上升。冷壁近旁空气冷却收缩、密度增大并沿壁面下沉，在腔体内组织起顺时针环流与垂直温度分层。该流动完全由温差密度变化驱动，不存在外部风机或进出口压差强迫。

本文围绕 Grasshopper 案例 [`examples/grasshopper/classics/04_heated_cavity.gh`](../examples/grasshopper/classics/04_heated_cavity.gh) 展开。全文从浮力控制方程与瑞利数分析出发，依次说明参数化体量建模、法向级联边界分配、自动贴体网格生成、浮力求解与流态诊断，以及解耦后置切片与流场结果核对。同属热浮力驱动与室内对流研究的案例包括 [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md) 与 [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)。

## 1. 物理问题与控制方程

### 腔体几何与热边界条件

计算域为宽 $L = 1.0\text{ m}$、高 $H = 1.0\text{ m}$、展向厚度 $d_y = 0.1\text{ m}$ 的封闭薄腔体。空间范围覆盖 $x \in [0, 1.0]\text{ m}$、 $y \in [0, 0.1]\text{ m}$ 与 $z \in [0, 1.0]\text{ m}$。

左侧竖直热壁位于 $x = 0$，外法向 $-X$，施加恒定壁温 $T_h = 30.0\ ^\circ\text{C} = 303.15\text{ K}$。右侧竖直冷壁位于 $x = 1.0\text{ m}$，外法向 $+X$，施加恒定壁温 $T_c = 20.0\ ^\circ\text{C} = 293.15\text{ K}$。左右壁面温差 $\Delta T = 10.0\text{ K}$，腔体算术平均温度 $T_m = 25.0\ ^\circ\text{C} = 298.15\text{ K}$。

顶面 $z = 1.0\text{ m}$ 与底面 $z = 0$ 保持绝热无滑移壁面条件，即 $\mathbf{u} = \mathbf{0}$ 且 $\partial T / \partial n = 0$。前后侧面 $y = 0$ 与 $y = 0.1\text{ m}$ 赋予对称边界条件，使展向速度分量与各标量法向梯度归零，以在三维有限体积网格上表征准二维自然对流。

### 变密度浮力控制方程

求解器采用 OpenFOAM Foundation v13 的 `fluid` 可压缩变密度热浮力模块。状态方程选取 `incompressiblePerfectGas`，密度仅随温度按理想气体律变化而忽略动压扰动。

$$\rho(T) = \frac{p_{\text{ref}}}{R_{\text{air}} T}$$

稳态流场由连续性方程、含浮力项的动量方程与显焓能量方程支配。重力加速度矢量取 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$，扣除静水压头后的修正动态压力定义为 $p _ {\text{rgh}} = p - \rho (\mathbf{g} \cdot \mathbf{x})$。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left(\mu_{\text{eff}}\left[\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right]\right)$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h)$$

### 物性常数与瑞利数流态

算例 `constant/physicalProperties` 字典中的空气热物性如下。分子摩尔质量 $M = 28.97\text{ g/mol}$，空气气体常数 $R _ {\text{air}} = 287.00\text{ J/(kg}\cdot\text{K)}$。参考压力 $p _ {\text{ref}} = 101325\text{ Pa}$，定压比热容 $c_p = 1005\text{ J/(kg}\cdot\text{K)}$，动力黏度 $\mu = 1.80 \times 10^{-5}\text{ Pa}\cdot\text{s}$，普朗特数 $Pr = 0.71$。特征平均温度 $T_m = 298.15\text{ K}$ 下的衍生热物理量汇总如下表。

| 热物性与无量纲参数 | 数值 |
| :--- | :---: |
| 参考密度 $\rho_m$ | `1.1841 kg/m³` |
| 运动黏度 $\nu = \mu / \rho_m$ | `1.520e-05 m²/s` |
| 层流导热系数 $k _ {\text{air}} = \mu c_p / Pr$ | `0.02548 W/(m K)` |
| 热扩散率 $\alpha = \nu / Pr$ | `2.141e-05 m²/s` |
| 热膨胀系数 $\beta = 1 / T_m$ | `3.354e-03 K⁻¹` |
| 格拉晓夫数 $Gr = g \beta \Delta T H^3 / \nu^2$ | `1.424e+09` |
| 瑞利数 $Ra = Gr \cdot Pr$ | `1.011e+09` |
| 自由落体特征速度 $U _ {\text{ff}} = \sqrt{g \beta \Delta T H}$ | `0.574 m/s` |

无量纲瑞利数 $Ra$ 决定自然对流的流态与传热机制。

$$Ra = \frac{g \beta \Delta T H^3}{\nu \alpha} = \frac{9.81 \times 3.354 \times 10^{-3} \times 10.0 \times 1.0^3}{1.520 \times 10^{-5} \times 2.141 \times 10^{-5}} = 1.011 \times 10^9$$

经典二维方腔基准中，de Vahl Davis（1983）给出 $Ra = 10^3$ 至 $10^6$ 的稳态层流解，Le Quéré（1991）扩展至 $Ra = 10^7$ 与 $10^8$。Le Quéré 与 Behnia（1998）指出空气方腔在 $Ra _ {\text{crit}} \approx 1.82 \times 10^8$ 附近发生首次 Hopf 分岔并转入非稳态，在 $Ra \sim 10^9$ 步入转捩与湍流自然对流区。本算例采用建筑尺度 $H = 1.0\text{ m}$ 与温差 $\Delta T = 10\text{ K}$，瑞利数达到 $1.011 \times 10^9$，流场表现为紧贴四壁的薄边界层射流与垂直分层的低速核心区。

## 2. 在 Grasshopper 中构建方腔与法向级联边界

打开米制单位的 Rhino 8 文档并加载 [`04_heated_cavity.gh`](../examples/grasshopper/classics/04_heated_cavity.gh) 后，全部网格写入、求解与后处理开关默认关闭。几何与边界由原生 Grasshopper 盒体与 Butterfly-Next 房间及面筛选组件串联而成。

### 参数化构建封闭方腔与房间对象

![参数化方腔盒体与 BF Room Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_01_cavity_room.png)

画布最左侧布置滑块 `Cavity Height (m)`，当前值 `1.00`，可调范围 `0.50` 至 `2.00`。滑块与面板 `0` 接入原生 `Construct Domain` 组件 `Z Dom`，生成竖向区间 `0 To 1.0`。该区间与水平区间面板 `0 To 1.0` 和 `0 To 0.1` 一并接入 `Domain Box` 组件 `Heated Cavity`，分别连入 `Z`、`X` 与 `Y` 端口生成闭合盒体。

闭合盒体连入 `BF Room` 的 `_geo` 端口，面板 `heated_cavity` 接入 `_name_` 端口。`BF Room` 校验体量水密性并按法向识别墙面、底面与顶面。

`faces` 端口输出 `heated_cavity_floor_0`、`heated_cavity_wall_1` 至 `heated_cavity_wall_4` 与 `heated_cavity_roof_5` 六个默认绝热无滑移对象。`room` 端口供下游网格组件引用。调整 `Cavity Height (m)` 滑块会同步改变 $H / L$ 与瑞利数 $Ra \propto H^3$。

下方 Ladybug Tools `XZ` 平面拓扑图标明六个边界面的几何方位、外法向箭头以及内部流体定位点坐标。

![封闭方腔 XZ 平面边界条件与法向筛选拓扑示意图](assets/classic-04-heated-cavity/geom_cavity_xz.svg)

### 按法向级联筛选壁面并赋予热边界与对称边界

![按面法向级联筛选与边界条件赋值 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_02_filter_and_bcs.png)

画布采用四级串联的 `BF Filter Faces` 按外法向依次剥离目标壁面，避免按列表索引手动拆取。

第一条支路 `Hot Wall (-X)` 将 `Room Faces` 接入 `_bf_objs` 端口，面板 `-X` 接入 `normal_dir_` 端口，在默认 `30°` 容差角内筛出左侧热壁 `heated_cavity_wall_4`。

`matched` 端口连入 `BF Set Boundary Condition` 组件 `Set Hot` 的 `_bf_objs` 端口。滑块 `Hot Wall (C)` 当前值 `30.0`、范围 `22.0` 至 `50.0`，接入 `BF Wall` 组件 `Hot 30C` 的 `temperature_c_` 端口，赋予 `303.15 K` 恒温壁面条件。

第二条支路 `Cold Wall (+X)` 接收上一级 `unmatched` 端口输出的剩余五个面，按 `+X` 筛出右侧冷壁 `heated_cavity_wall_2`。滑块 `Cold Wall (C)` 当前值 `20.0` 经 `BF Wall` 组件 `Cold 20C` 与 `Set Cold` 赋予 `293.15 K` 恒温壁面条件。

第三条与第四条支路 `Front (-Y)` 与 `Back (+Y)` 沿 `unmatched` 链条按 `-Y` 和 `+Y` 筛出前后侧面 `heated_cavity_wall_3` 与 `heated_cavity_wall_1`。两者共享 `BF Boundary Condition` 组件 `Symmetry BC`，`_bc_type_` 接入面板 `SymmetryBC`。

经 `Set Front Sym` 与 `Set Back Sym` 赋予对称边界后，第四级 `unmatched` 端口保留顶面 `heated_cavity_roof_5` 与底面 `heated_cavity_floor_0`，维持默认绝热无滑移条件。五组面对象汇入最右侧 `Merge` 组件 `All Faces`。

### 三维轴测边界条件核查

模型接入 `BF Visualize by BC` 可按边界类型核查闭合性与归属。下图为 Ladybug Tools 无头管线导出的三维轴测图，隐藏前侧 `-Y` 对称面实体着色并保留十二条盒体线框。左侧红色内壁为 `30 °C` 热壁，右侧蓝色壁面为 `20 °C` 冷壁，上下浅灰条带为绝热顶底壁面，后侧浅紫平面为 `+Y` 对称面。

![封闭方腔三维轴测边界条件 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/geom_bc_iso.svg)

## 3. 自动贴体网格与模型组装

### 自动网格参数与模型装配

![BF Auto Mesh 与 BF Model 组装 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_03_mesh_and_model.png)

左侧 `BF Auto Mesh` 的 `_domain` 端口接收上游 `BF Room` 输出的 `room`，面板 `0.05` 接入 `cell_size_` 指定目标背景网格尺度。此处初选 `0.05 m` 作为均匀基准粗网格，目的是以约 `3,600` 单元的轻量规模演示 `BF Auto Mesh` 完整建网与浮力求解流程，在合理计算耗时内先还原宏观双区环流与核心温度分层。高瑞利数下毫米级近壁热边界层的欠解析影响及平均努塞尔数偏差将在第 6 节结合实测热流进一步讨论。下方 `Construct Point` 组件 `Fluid Point` 将面板 `0.5`、`0.05`、`0.5` 组合为体心坐标 `(0.5, 0.05, 0.5)`，连入 `loc_in_mesh_` 端口以保留腔体内部流体单元并剔除外部衬垫单元。

`BF Auto Mesh` 在房间六个方向各向外扩展两层背景单元，形成覆盖 `[-0.1, 1.1] × [-0.1, 0.2] × [-0.1, 1.1]` 的外包背景块，划分 `25 × 7 × 25`。`snappyHexMesh` 阶段提取十二条特征棱边执行 1 级边加密与贴体吸附。右侧 `BF Model` 接收展平的 `All Faces` 与 `mesh_settings`，将 `_study_type_` 设为 `indoor`、`_name_` 设为 `04_heated_cavity`。

> [!NOTE]
> 在贴体吸附前的台阶化削切阶段，前后对称面上的初始面元尚未完全共面。若在 `snappyHexMeshDict` 中将对称补丁声明为严格要求共面的 `symmetryPlane`，OpenFOAM v13 会触发非平面错误。本流程将前后对称面映射为宽容型 `symmetry` 补丁，其在平面上与 `symmetryPlane` 的物理边界条件等价。

### 计算网格形态与质量核对

经 ParaView 无头渲染沿展向中面 $y = 0.05\text{ m}$ 切取 `XZ` 平面并开启平行投影 `Surface With Edges`。特征边 1 级加密沿四条外围壁面形成宽约 `0.095 m`、单元尺度约 `0.024 m` 的四层细化带。近壁分辨率为核心区约 `0.048 m` 尺度的两倍，过渡多面体衔接至内部正交六面体核心。

![封闭方腔全截面计算网格 ParaView 无头渲染图](assets/classic-04-heated-cavity/mesh_full.png)

![热壁上拐角局部加密网格特写 ParaView 无头渲染图](assets/classic-04-heated-cavity/mesh_zoom.png)

`checkMesh` 质量指标与六个物理补丁面数统计如下两表所示，全部检查项零失败通过。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `3,590` |
| 六面体单元数 | `3,354` |
| 过渡多面体单元数 | `236` |
| 总面数 | `12,706` |
| 总顶点数 | `5,642` |
| 最大非正交角 | `27.941°` |
| 平均非正交角 | `8.256°` |
| 最大扭曲度 | `1.0194` |
| 最大长宽比 | `1.7309` |
| 最小单元体积 | `6.9397e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 物理角色 | 补丁类型 | 面数 |
| :--- | :---: | :---: | :---: |
| `heated_cavity_wall_4` | 热壁 `30 °C` | `wall` | `168` |
| `heated_cavity_wall_2` | 冷壁 `20 °C` | `wall` | `168` |
| `heated_cavity_floor_0` | 绝热底面 | `wall` | `168` |
| `heated_cavity_roof_5` | 绝热顶面 | `wall` | `168` |
| `heated_cavity_wall_3` | 前对称面 | `symmetry` | `1,124` |
| `heated_cavity_wall_1` | 后对称面 | `symmetry` | `1,209` |

## 4. 浮力求解配置、流态诊断与定量核验

### 求解配方与层流及湍流对照

![湍流模型与室内浮力求解配方 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_04_buoyant_solve.png)

求解阶段由左侧 `BF Turbulence Model` 指定流动模型并连入 `BF Indoor Airflow Recipe` 的 `turbulence_` 端口。`_buoyant_` 开关设为 `True` 以启用 `fluid` 浮力模块与 `incompressiblePerfectGas` 状态方程。

`Iterations` 滑块控制稳态最大迭代步数，`model_` 接入上游 `BF Model`，`Write Only` 与 `Run CFD` 分别控制 `_write_` 与 `run_` 端口。

默认 `.gh` 画布中，`BF Turbulence Model` 预置为 `Laminar`，`Iterations` 为 `800`，`_ref_temp_c_` 留空并默认取 `20.0 °C` 初始化温度。由于本算例瑞利数 $Ra = 1.011 \times 10^9$ 远高于二维稳态层流失稳临界值 $Ra _ {\text{crit}} \approx 1.82 \times 10^8$，纯层流稳态计算在第 800 步仍未收敛。残差停留在 $p _ {\text{rgh}} = 2.40 \times 10^{-2}$ 与 $h = 5.26 \times 10^{-3}$， $|U| _ {\max} = 1.74\text{ m/s}$，腔内平均温度仅由 `20.0 °C` 升至 `20.35 °C`。

本文后续定量统计与流场切片基于高瑞利数转捩湍流配置计算。该配置将 `BF Turbulence Model` 的 `_model_` 设为 `KOmegaSST`，将 `BF Indoor Airflow Recipe` 的 `_ref_temp_c_` 设为冷热壁中值 `25.0`，并将 `Iterations` 设为 `2000`。

> [!NOTE]
> 修正动态压力 $p _ {\text{rgh}}$ 在 `101325 Pa` 基准大气压附近的浮力扰动量级约为 `0.16 Pa`。输出精度设为 `writePrecision 10` 可避免 6 位有效数字舍入抹平压力梯度。

### 收敛结果与全局平衡检验

采用 `KOmegaSST` 配置后，初始残差由第 1 步的 $h = 1.00$、 $k = 1.00$、 $\omega = 6.59 \times 10^{-2}$ 降至第 2000 步的 $h = 1.11 \times 10^{-3}$、 $k = 6.66 \times 10^{-3}$ 与 $\omega = 7.61 \times 10^{-4}$。`BF Indoor Airflow Recipe` 默认将稳态初始残差收敛判据设为 $10^{-4}$，但由于本算例瑞利数 $Ra = 1.011 \times 10^9$ 已超出二维稳态失稳阈值，浮力驱动自然对流在热冷壁薄边界层与转角剪切区存在强非线性耦合，稳态迭代下残差呈现小幅伪瞬态震荡并停留在 $10^{-3}$ 量级平台期，未能自动触发提前停机，最终按 `Iterations = 2000` 上限截断写盘。尽管残差未降至 $10^{-4}$，下文核算表明热冷壁全局能量平衡误差已低于 `0.03%` 且温度与速度场高度满足中心反演对称，说明宏观时均流场已趋于稳定。第 2000 步壁面热通量积分与中线截面抽样结果汇总如下表。

| 物理校验指标 | 数值结果 |
| :--- | :---: |
| 探针温度范围 $T$ | `21.74 °C` 至 `28.26 °C` |
| 探针平均温度 $\bar{T}$ | `24.99 °C` |
| 核心垂直温度梯度 $dT/dz$ | `5.670 K/m` |
| 热壁上升速度峰值 $U _ {z,\max}$ | `+0.0396 m/s` |
| 冷壁下沉速度峰值 $U _ {z,\min}$ | `-0.0386 m/s` |
| 顶面右向射流峰值 $U _ {x,\max}$ | `+0.0270 m/s` |
| 底面左向回流峰值 $U _ {x,\min}$ | `-0.0318 m/s` |
| 动态压力范围 $p _ {\text{rgh}}$ | `101324.88` 至 `101325.04 Pa` |
| 热壁总传热量 $Q _ {\text{hot}}$ | `+0.9319 W` |
| 冷壁总传热量 $Q _ {\text{cold}}$ | `-0.9317 W` |
| 热冷壁平均热流密度 | `+10.872` / `-10.869 W/m²` |
| 热冷壁全局能量平衡相对误差 | `0.0260%` |
| 壁面平均努塞尔数 $\overline{Nu}$ | `42.67` |
| 温度场中心对称平均偏差 | `0.0313 K` |
| 速度场中心对称平均偏差 | `0.00156 m/s` |

热壁输入热量 `+0.9319 W` 与冷壁导出热量 `-0.9317 W` 的全局能量平衡相对误差为 `0.0260%`。上下绝热壁面漏热量级低于 `2.13e-05 W`，不足侧壁传热的万分之零点三。

全场满足中心反演对称性 $T(x, z) - T_m \approx -(T(1-x, 1-z) - T_m)$ 与 $\mathbf{u}(x, z) \approx -\mathbf{u}(1-x, 1-z)$。平均温度偏差为 `0.0313 K`，占 $\Delta T$ 的 `0.31%`。中线 $z = 0.5\text{ m}$ 上热壁近旁上升速度 `+0.0359 m/s` 与冷壁近旁下沉速度 `-0.0358 m/s` 对称。

核心区 $z \in [0.2, 0.8]\text{ m}$ 无量纲垂直分层梯度 $(H/\Delta T)(dT/dz) = 0.567$，落入高瑞利数方腔自然对流核心线性分层梯度典型范围 `0.55` 至 `0.65`。热壁峰值位于 $x = 0.013, z = 0.738$，冷壁峰值位于 $x = 0.988, z = 0.338$，顶面峰值位于 $x = 0.038, z = 0.963$，底面峰值位于 $x = 0.663, z = 0.038$。

## 5. 解耦后置采样与 Ladybug Tools 流场可视化

![XZ 中面探针采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_05_post_and_preview.png)

后处理流程分为规则采样与 Ladybug Tools 视口预览上下两条支路。调整采样密度、切换物理场或更换色标上下界无需重跑流体计算。

### 规则采样支路

上方支路以面板 `0,0.05,0` 连入 `XZ Plane` 的原点 `O`，定位展向中面 $y = 0.05\text{ m}$。该平面连入 `Rectangle` 的 `P` 端口，`X` 与 `Y` 均设为 `0 To 1.0`。矩形经 `Boundary Surfaces` 转换后由 `Mesh Surface` 剖分，`U` 与 `V` 均设为 `40`，共生成 `1,600` 个边长 `0.025 m` 的四边形单元。

网格从 `M` 端口接入 `BF Post Probe Grid` 的 `_geo` 端口，`_name_` 设为 `probe_grid`，多行面板 `U`、`T`、`p_rgh` 接入 `_fields_`。`1,600` 个面心探针连同上游 `BF Indoor Airflow Recipe` 的 `solution` 输出接入 `BF Run PostProcess`。将 `Run Post` 切为 `True` 后独立完成采样并输出 `result_json`。

### 视口预览支路

下方支路将 `result_json` 接入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U`、`T` 与 `p_rgh` 三个选项接入 `_field_` 端口。以摄氏度显示温度时可在 `_field_` 中直接输入 `T_C`。

面板 `1` 连入 `color_mode_` 启用连续平滑着色。该端口支持四种显示模式，分别为 `0` 逐单元分块着色、`1` 共享顶点反距离加权连续着色、`2` 保留精确面心值的连续着色以及 `3` 邻域加权滤波平滑预览。面板 `0` 接入 `LB Color Range` 的 `_index_` 端口选用 Ladybug Tools 默认原生彩虹色带（从深蓝经青黄过渡至深红），输出 `colors` 至 `LB Legend Parameters` 后连入 `legend_par_` 端口。最终 `vis_set` 输出至 `LB Preview VisualizationSet` 在 Rhino 视口渲染 `1,600` 个有效单元。

## 6. 流场切片解读与计算边界

以下三张流场切片图采用与 Grasshopper 画布一致的 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1` 连续着色设置，经 Ladybug Tools 无头导出。左侧红线标示 `30 °C` 热壁，右侧蓝线标示 `20 °C` 冷壁，上下黑线标示绝热壁面。

![温度场 T 切片 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/field_T.svg)

![速度大小流场切片 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/field_U.svg)

![修正动态压力 p_rgh 切片 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/field_p_rgh.svg)

### 双区热结构与顺时针闭环射流

温度场切片呈现高瑞利数自然对流的双区结构。剧烈的水平温度梯度集中于左右两侧厚度不足 `0.05 m` 的薄热边界层内。在水平中线 $z = 0.5\text{ m}$ 上，温度从左壁 `30.0 °C` 经首层探针 `27.17 °C` 在 $x = 0.06\text{ m}$ 处衰减至核心基准温度 `24.96 °C`。中部区域 $x \in [0.06, 0.88]\text{ m}$ 保持水平近恒温，至右侧冷壁边界层再降至 `22.82 °C` 与壁面 `20.0 °C`。

核心区等温线近乎水平铺展。沿竖直中线 $x = 0.5\text{ m}$ 温度从底壁附近 `22.92 °C` 单调升温至顶壁附近 `27.09 °C`，中部斜率稳定在 `5.670 K/m`。

速度切片由紧贴四壁的顺时针闭环壁面射流与中部低速滞止核构成。热空气沿左壁上升并在 $z \approx 0.74\text{ m}$ 处达峰值 `+0.0396 m/s`，冲顶后右转形成顶棚射流，峰值 `+0.0270 m/s`。空气沿右壁冷却下沉并在 $z \approx 0.34\text{ m}$ 处达峰值 `-0.0386 m/s`，触底后向左回流，峰值 `-0.0318 m/s`。方腔中心区域 $x \in [0.15, 0.85]$、 $z \in [0.25, 0.75]$ 流速普遍低于 `0.003 m/s`。展向速度 $|U_y| _ {\max}$ 为 `0.0045 m/s`，表明前后对称面维持了准二维自然对流结构。

### 修正动态压力分布

修正动态压力 $p _ {\text{rgh}}$ 切片中，静水参考压头已被分离。图中 `101324.88 Pa` 至 `101325.04 Pa` 总跨度 `0.1609 Pa` 的空间变化反映了热分层诱发的残余浮力压差。上部热空气较轻、下部冷空气较重，动态压力沿高度自底向顶递减。该量级与核心 `4.2 K` 垂向温差估算的浮力压差 $\Delta\rho _ {\text{core}} g H \approx 0.164\text{ Pa}$ 相近。左上热壁顶角形成局部低压区，右侧冷壁附近形成相对高压区。

> [!NOTE]
> 本算例的计算假设与局限包含两项。第一，默认网格尺寸 `0.05 m` 共 `3,590` 单元，近壁第一层尺度约 `0.024 m`。在 $Ra = 1.011 \times 10^9$ 下真实热边界层为毫米量级，较粗网格低估壁面温度梯度，测得平均努塞尔数 $\overline{Nu} = 42.67$ 低于边界层细网格文献值 `51` 至 `55`。第二，求解仅包含空气对流与导热，未启用表面间长波辐射交换。

## 参考文献

- de Vahl Davis, G. (1983). *Natural convection of air in a square cavity: A bench mark numerical solution*. International Journal for Numerical Methods in Fluids, 3(3), 249–264. DOI: [`10.1002/fld.1650030305`](https://doi.org/10.1002/fld.1650030305).
- Le Quéré, P. (1991). *Accurate solutions to the square thermally driven cavity at high Rayleigh number*. Computers & Fluids, 20(1), 29–41. DOI: [`10.1016/0045-7930(91)90025-D`](https://doi.org/10.1016/0045-7930(91)90025-D).
- Le Quéré, P., & Behnia, M. (1998). *From onset of unsteadiness to chaos in a differentially heated square cavity*. Journal of Fluid Mechanics, 359, 81–107. DOI: [`10.1017/S0022112097008458`](https://doi.org/10.1017/S0022112097008458).

## 相关页面

- [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md)
- [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

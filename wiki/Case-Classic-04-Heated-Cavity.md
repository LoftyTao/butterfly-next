# 封闭热方腔自然对流

封闭方腔没有进出口，左壁加热、右壁冷却，上下壁面绝热，空气在水平温差产生的浮升力驱动下沿热壁上升、沿冷壁下降。稳态热流体分析需要同时检验两项物理与数值条件。其一是全局能量守恒，即热壁输入总热量应与冷壁导出总热量相抵。其二是近壁分辨率，在高瑞利数 $Ra \approx 1.011 \times 10^9$ 下，近壁热边界层特征厚度 $\delta_T \sim H \cdot Ra^{-1/4}$ 仅为数毫米量级，首层网格能否落入这一薄层直接决定壁面温度梯度与绝对传热量的计算精度。

Grasshopper 案例 [`04_heated_cavity.gh`](../examples/grasshopper/classics/04_heated_cavity.gh) 采用双端几何级数加密的二维结构化网格与 `KOmegaSST` 湍流模型，并在第 3、4 节中与归档的 `BF Auto Mesh` 贴体粗网格对照组展开因果对照，揭示粗网格虽满足冷热壁全局收支相抵却因近壁梯度截断而低估传热量的机理。第 5、6 节保留归档对照组的规则采样流程与流场切片，用于阐释双区热分层结构与分辨率差异。将封闭空间拓展至含开口的自然或混合通风时，可参阅 [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md) 与 [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)。

## 1. 物理问题与控制方程

### 腔体几何与热边界条件

计算域为宽 $L = 1.0\text{ m}$、高 $H = 1.0\text{ m}$、展向厚度 $d_y = 0.1\text{ m}$ 的封闭薄腔体，空间范围覆盖 $x \in [0, 1.0]\text{ m}$、 $y \in [0, 0.1]\text{ m}$ 与 $z \in [0, 1.0]\text{ m}$。

左侧竖直热壁位于 $x = 0$，外法向 $-X$，施加恒定壁温 $T_h = 30.0\ ^\circ\text{C} = 303.15\text{ K}$。右侧竖直冷壁位于 $x = 1.0\text{ m}$，外法向 $+X$，施加恒定壁温 $T_c = 20.0\ ^\circ\text{C} = 293.15\text{ K}$。左右壁面温差 $\Delta T = 10.0\text{ K}$，腔体算术平均温度 $T_m = 25.0\ ^\circ\text{C} = 298.15\text{ K}$。

顶面 $z = 1.0\text{ m}$ 与底面 $z = 0$ 保持绝热无滑移。当前画布的二维结构化网格沿 $Y$ 方向仅划分一层单元，位于 $y = 0$ 与 $y = 0.1\text{ m}$ 的前后两面施加 `empty` 边界，严格按二维流动与传热求解。归档的贴体粗网格对照组则保留展向多层单元，前后两面采用 `symmetry` 边界近似准二维状态。

### 变密度浮力控制方程与低马赫数近似

求解器采用 OpenFOAM Foundation v13 的 `fluid` 变密度热浮力模块，状态方程选取 `incompressiblePerfectGas`。

$$\rho(T) = \frac{p_{\text{ref}}}{R_{\text{air}} T}$$

该状态方程将理想气体律中的热力学压力锁定为常数参考大气压 $p_{\text{ref}} = 101325\text{ Pa}$，而非随空间起伏的局部静压 $p(\mathbf{x})$。本算例自由落体特征速度 $U_{\text{ff}} = 0.574\text{ m/s}$，对应马赫数 $Ma \approx 1.7 \times 10^{-3} \ll 0.3$，由声波或动压引起的相对密度扰动仅为 $O(Ma^2) \sim 10^{-6}$ 量级，远小于由 `10.0 K` 温差引起的热膨胀相对密度变化 $\Delta \rho / \rho_m \approx \Delta T / T_m \approx 3.35\%$。`incompressiblePerfectGas` 正是利用这一低马赫数物理近似，滤除高速声波传播带来的时间步长与数值刚性限制，同时在连续性方程、对流输运与重力体积力中完整保留非线性 $\rho \propto 1/T$ 的热浮力密度变化，不依赖小温差 Boussinesq 线性化假设。

重力加速度矢量取 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$。在标准大气压背景下，静水压头 $\rho_m g H \approx 11.6\text{ Pa}$ 较腔内热分层诱发、量级约 `0.16 Pa` 的残余浮力压差高出近两个量级，而绝对静压基准更达 `101325 Pa`。若在同位有限体积网格上直接离散 $-\nabla p + \rho \mathbf{g}$，两个大数相减极易引入显著的静水压离散截断误差与虚假速度振荡。为此求解器引入扣除静水压头后的修正压力 $p_{\text{rgh}} = p - \rho (\mathbf{g} \cdot \mathbf{x})$。由于 $\mathbf{g}$ 为常矢量且 $\nabla(\mathbf{g}\cdot\mathbf{x}) = \mathbf{g}$，压力梯度与重力项精确重组为

$$-\nabla p + \rho \mathbf{g} = -\nabla \left[p_{\text{rgh}} + \rho(\mathbf{g}\cdot\mathbf{x})\right] + \rho \mathbf{g} = -\nabla p_{\text{rgh}} - (\mathbf{g}\cdot\mathbf{x})\nabla \rho$$

由此动量源项仅响应真实密度梯度 $\nabla \rho$，并在无滑移壁面上配合 `fixedFluxPressure` 边界条件使壁面法向压力梯度与局部浮力项精确匹配。稳态连续性方程、动量方程与显焓能量方程写为

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot \left(\Gamma_{h,\text{eff}} \nabla h\right) = \nabla \cdot \left[\left(\frac{\mu}{Pr} + \frac{\mu_t}{Pr_t}\right)\nabla h\right]$$

式中 $\mu_{\text{eff}} = \mu + \mu_t$ 为有效动力黏度（单位 $\text{Pa}\cdot\text{s}$，其中 $\mu_t = \rho \nu_t$），显焓对流项 $\nabla \cdot (\rho \mathbf{u} h)$ 的物理量纲为 $\text{W/m}^3$。能量方程右端的 $\Gamma_{h,\text{eff}} = \frac{\mu}{Pr} + \frac{\mu_t}{Pr_t} = \rho \alpha + \frac{\mu_t}{Pr_t}$ 为**动态有效热扩散率**（单位 $\text{kg/(m}\cdot\text{s)}$），与 OpenFOAM v13 可压缩求解器中 `alphat` 场的量纲 `[1 -1 -1 0 0 0 0]` 严格一致，湍流普朗特数在近壁壁面函数 `compressible::alphatWallFunction` 中默认取 $Pr_t = 0.85$。在定比热容 `hConst` 热力学模型下 $\nabla h = c_p \nabla T$，层流扩散项满足 $\frac{\mu}{Pr}\nabla h = \frac{k_{\text{air}}}{c_p} c_p \nabla T = k_{\text{air}} \nabla T$，其散度量纲同样严格为 $\text{W/m}^3$。应注意区分动态热扩散率 $\Gamma_{h,\text{eff}}$ 与下方物性表中的运动学热扩散率 $\alpha = \nu / Pr$（单位 $\text{m}^2/\text{s}$），二者相差密度因子 $\rho$。

### 物性常数、瑞利数流态与近壁热边界层标度

算例 `constant/physicalProperties` 字典中的空气热物性为分子摩尔质量 $M = 28.97\text{ g/mol}$、空气气体常数 $R_{\text{air}} = 287.00\text{ J/(kg}\cdot\text{K)}$、参考压力 $p_{\text{ref}} = 101325\text{ Pa}$、定压比热容 $c_p = 1005\text{ J/(kg}\cdot\text{K)}$、动力黏度 $\mu = 1.80 \times 10^{-5}\text{ Pa}\cdot\text{s}$、层流普朗特数 $Pr = 0.71$。特征平均温度 $T_m = 298.15\text{ K}$ 下的衍生热物理量汇总如下表。

| 热物性与无量纲参数 | 数值 |
| :--- | :---: |
| 参考密度 $\rho_m$ | `1.1841 kg/m³` |
| 运动黏度 $\nu = \mu / \rho_m$ | `1.520e-05 m²/s` |
| 层流导热系数 $k_{\text{air}} = \mu c_p / Pr$ | `0.02548 W/(m K)` |
| 运动学热扩散率 $\alpha = \nu / Pr$ | `2.141e-05 m²/s` |
| 热膨胀系数 $\beta = 1 / T_m$ | `3.354e-03 K⁻¹` |
| 格拉晓夫数 $Gr = g \beta \Delta T H^3 / \nu^2$ | `1.424e+09` |
| 瑞利数 $Ra = Gr \cdot Pr$ | `1.011e+09` |
| 自由落体特征速度 $U_{\text{ff}} = \sqrt{g \beta \Delta T H}$ | `0.574 m/s` |

无量纲瑞利数 $Ra$ 决定自然对流的流态与传热标度。

$$Ra = \frac{g \beta \Delta T H^3}{\nu \alpha} = \frac{9.81 \times 3.354 \times 10^{-3} \times 10.0 \times 1.0^3}{1.520 \times 10^{-5} \times 2.141 \times 10^{-5}} = 1.011 \times 10^9$$

经典二维方腔基准中，de Vahl Davis（1983）给出 $Ra = 10^3$ 至 $10^6$ 的稳态层流解，Le Quéré（1991）扩展至 $Ra = 10^7$ 与 $10^8$。Le Quéré 与 Behnia（1998）指出空气方腔在 $Ra_{\text{crit}} \approx 1.82 \times 10^8$ 附近发生首次 Hopf 分岔并转入非稳态，在 $Ra \sim 10^9$ 步入转捩与湍流自然对流区。本算例采用建筑尺度 $H = 1.0\text{ m}$ 与温差 $\Delta T = 10\text{ K}$，瑞利数达到 $1.011 \times 10^9$，流场表现为紧贴四壁的薄边界层射流与垂直分层的低速核心区。

根据自然对流边界层标度律，竖直等温壁面的热边界层特征厚度随瑞利数按负四分之一次幂急剧收缩。

$$\delta_T \sim H \cdot Ra^{-1/4} \approx 1.0 \times (1.011 \times 10^9)^{-1/4} \approx 5.6 \times 10^{-3}\text{ m}$$

在 $Ra = 1.011 \times 10^9$ 下，绝大部分横向温降集中在厚度仅数毫米的近壁热边界层内，壁面传热密度 $q_w = -k_{\text{air}} (\partial T / \partial x)_w$ 对贴壁首层单元分辨率具有决定性依赖。若近壁首层网格宽度远大于 $\delta_T$，离散差分将在空间上截断壁面温度梯度并系统性低估总传热量。后文围绕这一标度约束展开结构化近壁加密网格与归档贴体粗网格的对照分析。

## 2. 按法向分配冷热壁与绝热壁

打开米制单位的 Rhino 8 文档并加载 [`04_heated_cavity.gh`](../examples/grasshopper/classics/04_heated_cavity.gh) 后，全部网格写入、求解与后处理开关默认关闭。几何与边界由原生 Grasshopper 盒体与 Butterfly-Next 房间及面筛选组件串联而成。

### 参数化构建封闭方腔与房间对象

![参数化方腔盒体与 BF Room Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_01_cavity_room.png)

画布最左侧布置滑块 `Cavity Height (m)`，当前值 `1.00`，可调范围 `0.50` 至 `2.00`。滑块与面板 `0` 接入原生 `Construct Domain` 组件 `Z Dom`，生成竖向区间 `0 To 1.0`。该区间与水平区间面板 `0 To 1.0` 和 `0 To 0.1` 一并接入 `Domain Box` 组件 `Heated Cavity`，分别连入 `Z`、`X` 与 `Y` 端口生成闭合盒体。

闭合盒体连入 `BF Room` 的 `_geo` 端口，面板 `heated_cavity` 接入 `_name_` 端口。`BF Room` 校验体量水密性并按法向识别墙面、底面与顶面。

`faces` 端口输出四个侧壁、顶面和底面。`room` 接入 `BF Model` 的 `rooms_` 端口，下游按法向分配的六个边界面接入 `faces_` 端口，按标识符替换房间的默认边界。调整 `Cavity Height (m)` 会同步改变高宽比 $H / L$ 与瑞利数 $Ra \propto H^3$，进而改变近壁热边界层厚度 $\delta_T \propto H^{1/4}$。

下方 Ladybug Tools `XZ` 平面拓扑图标明六个边界面的几何方位、外法向箭头以及内部流体定位点坐标。

![封闭方腔 XZ 平面边界条件与法向筛选拓扑示意图](assets/classic-04-heated-cavity/geom_cavity_xz.svg)

### 按法向选择冷热壁与二维边界

![按面法向级联筛选与边界条件赋值 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_02_filter_and_bcs.png)

画布采用四级串联的 `BF Filter Faces` 按外法向依次剥离目标壁面，避免按列表索引手动拆取。图示局部画布保留归档对照组的前后对称面设置，当前画布沿用完全相同的四级法向筛选拓扑，仅将前后两面的 `BF Boundary Condition` 类型切换为 `EmptyBC` 以配合单层二维结构化网格求解。不同建模版本的房间面编号可能存在差异，核对边界归属时始终以法向方向和壁温为准。

第一条支路 `Hot Wall (-X)` 将 `Room Faces` 接入 `_bf_objs` 端口，面板 `-X` 接入 `normal_dir_` 端口，在默认 `30°` 容差角内筛出左侧热壁 `heated_cavity_wall_3`。

`matched` 端口连入 `BF Set Boundary Condition` 组件 `Set Hot` 的 `_bf_objs` 端口。滑块 `Hot Wall (C)` 当前值 `30.0`、范围 `22.0` 至 `50.0`，接入 `BF Wall` 组件 `Hot 30C` 的 `temperature_c_` 端口，赋予 `303.15 K` 恒温壁面条件。

第二条支路 `Cold Wall (+X)` 接收上一级 `unmatched` 端口输出的剩余五个面，按 `+X` 筛出右侧冷壁 `heated_cavity_wall_1`。滑块 `Cold Wall (C)` 当前值 `20.0` 经 `BF Wall` 组件 `Cold 20C` 与 `Set Cold` 赋予 `293.15 K` 恒温壁面条件。

`Front (-Y)` 与 `Back (+Y)` 从其余面中筛出前后两面 `heated_cavity_wall_0` 和 `heated_cavity_wall_2`。它们共享 `BF Boundary Condition`，在当前画布的 `_bc_type_` 端口输入 `EmptyBC`，在归档贴体对照组中则设为对称边界。

`Set Front Empty` 和 `Set Back Empty` 赋予二维边界后，`unmatched` 端口仅保留绝热顶面与底面。五组对象送入 `Merge` 组件 `All Faces`。

### 三维轴测边界条件核查

模型接入 `BF Visualize by BC` 可按边界类型核查闭合性与归属。下图对应归档对称边界方案，隐藏前侧 `-Y` 对称面实体着色并保留十二条盒体线框。左侧红色内壁为 `30 °C` 热壁，右侧蓝色壁面为 `20 °C` 冷壁，上下浅灰条带为绝热顶底壁面，后侧浅紫平面为 `+Y` 对称面。

![封闭方腔三维轴测边界条件 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/geom_bc_iso.svg)

## 3. 近壁热边界层解析与双网格对照

面对 $Ra = 1.011 \times 10^9$ 下仅约 `5.6 mm` 的特征热边界层厚度 $\delta_T$，计算网格在左右热冷壁附近的首层尺度直接决定传热预测精度。下面对照当前画布的双端几何级数结构化加密方案与归档的 `BF Auto Mesh` 贴体粗网格对照组。

### 双端几何级数加密二维结构化网格

当前画布使用 `Box Corners` 从建模所用的 `Domain Box` 提取相对角点 `A` 与 `G`，分别接入 `BF BlockMesh Settings` 的 `_min_pt` 和 `_max_pt` 端口。其 `block_mesh` 输出连入 `BF Mesh Grading`，将 `n_cells_` 设为 `56`、`1`、`56`。`x_` 和 `z_` 端口共用对称的两段分级定义，每段各占该轴一半长度与一半单元数，前半段末首单元宽度比为 `22`，后半段取其倒数 `1/22`。

这种对称双段几何级数加密在左右冷热壁与上下绝热壁四侧同时收紧网格，将贴壁首层单元宽度压缩至约 `2.56 mm`，使首层单元体心距壁面仅约 `1.28 mm`，明确落入 $\delta_T \approx 5.6\text{ mm}$ 的近壁热边界层内部，同时维持核心区平缓过渡。分级后的 `block_mesh` 直接接入 `BF Model` 的 `mesh_settings_` 端口。默认几何生成 `3,136` 个全正交六面体单元，总体积精确等于 `0.1 m³`，最大非正交角为 `0°`，`checkMesh` 零错误通过。展向保持单层单元且前后两面均采用 `EmptyBC` 时，OpenFOAM 严格按二维方程组求解。

### 归档贴体粗网格对照组与形态质量核对

为定量考察首层网格尺度远超 $\delta_T$ 时对自然对流热通量的影响，下方的画布片段、网格截面与质量统计保留了归档的 `BF Auto Mesh` 贴体粗网格对照组。该方案在展向保留多层单元并以 `symmetry` 补丁近似准二维流动。

![BF Auto Mesh 与 BF Model 组装 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_03_mesh_and_model.png)

左侧 `BF Auto Mesh` 的 `_domain` 端口接收上游 `BF Room` 输出的 `room`，面板 `0.05` 接入 `cell_size_` 指定背景网格尺度。下方 `Construct Point` 组件 `Fluid Point` 将面板 `0.5`、`0.05`、`0.5` 组合为体心坐标 `(0.5, 0.05, 0.5)`，连入 `loc_in_mesh_` 端口以保留腔体内部流体单元并剔除外部衬垫单元。

`BF Auto Mesh` 在房间六个方向各向外扩展两层背景单元，形成覆盖 `[-0.1, 1.1] × [-0.1, 0.2] × [-0.1, 1.1]` 的外包背景块，划分 `25 × 7 × 25`。`snappyHexMesh` 阶段提取十二条特征棱边执行 1 级边加密与贴体吸附。右侧 `BF Model` 接收展平的 `All Faces` 与 `mesh_settings`，将 `_study_type_` 设为 `indoor`、`_name_` 设为 `04_heated_cavity`。

> [!NOTE]
> 在贴体吸附前的台阶化削切阶段，前后对称面上的初始面元尚未完全共面。若在 `snappyHexMeshDict` 中将对称补丁声明为严格要求共面的 `symmetryPlane`，OpenFOAM v13 会触发非平面错误。贴体对照组将前后对称面映射为宽容型 `symmetry` 补丁，其在平面上与 `symmetryPlane` 的物理边界条件等价。

经 ParaView 无头渲染沿展向中面 $y = 0.05\text{ m}$ 切取 `XZ` 平面并开启平行投影 `Surface With Edges`。特征边 1 级加密沿四条外围壁面形成宽约 `0.095 m`、首层单元尺度约 `24 mm`（`0.024 m`）的四层细化带，分辨率为核心区约 `0.048 m` 尺度的两倍，经少量过渡多面体衔接至内部正交六面体核心。尽管该网格以约 `3,600` 单元完整还原了宏观双区环流与核心温度分层，但其 `24 mm` 近壁单元仍约为特征热边界层厚度 $\delta_T \approx 5.6\text{ mm}$ 的四倍以上，由此引发的传热欠解析机理将在第 4 节结合热通量数据详细剖析。

![封闭方腔全截面计算网格 ParaView 无头渲染图](assets/classic-04-heated-cavity/mesh_full.png)

![热壁上拐角局部加密网格特写 ParaView 无头渲染图](assets/classic-04-heated-cavity/mesh_zoom.png)

归档贴体对照组的 `checkMesh` 质量指标与六个物理补丁面数统计如下两表所示，全部检查项零失败通过。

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

## 4. 浮力求解配置与双网格热流因果对照

### 近壁加密结构化网格的稳态收敛

本例在建筑尺度高瑞利数工况下采用 `KOmegaSST` 湍流闭合，模型选取与 [OpenFOAM 13 浮力方腔算例](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/fluid/buoyantCavity/constant/momentumTransport)一致，经典低瑞利数层流解不能直接作为此工况的定量目标。当前画布在 `BF Indoor Airflow Recipe` 中将 `_ref_temp_c_` 设为冷热壁中值 `25`，正交结构化网格无需非正交修正因此 `_non_ortho_` 设为 `0`，迭代上限 `Iterations` 设为 `6000`。

开启 `robust_buoyancy_` 端口后，配方针对强热浮力耦合启用 `robust_first_order` 有界一阶迎风格式与更保守的亚松弛策略，速度与显焓松弛因子分别降至 `0.15` 与 `0.16`，修正压力松弛因子设为 `0.25`，湍流输运方程设为 `0.3`，并将线性矩阵绝对容差收紧至 `1e-9`。相较 [OpenFOAM 13 参考算例](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/fluid/buoyantCavity/system/fvSolution) 中压力与焓 `1e-4`、湍流量 `1e-3` 的停机判据，本例要求全部参与判定的方程初始残差均低于 `1e-4`。稳态浮力求解关闭动量预测器 `momentumPredictor no`，速度随压力校正同步更新，因此求解日志不单列速度线性残差。

在该双端加密结构化网格上，求解器于第 `3802` 步全面触发收敛停机，修正压力 $p_{\text{rgh}}$、显焓 $h$、湍动能 $k$ 与比耗散率 $\omega$ 的初始残差分别降至 `9.05e-5`、`4.86e-5`、`9.99e-5` 与 `3.95e-7`。稳态热壁输入总热量 `1.38414 W`，冷壁导出总热量 `1.38662 W`，两者绝对差仅占热壁输入的 `0.18%`，展向中面 `1,600` 个采样点平均温度为 `298.14 K`，热壁近旁上升与冷壁近旁下沉构成对称闭环。对应精确 `0.1 m²` 的热壁面积，该稳态热流折合平均热流密度约 `13.84 W/m²`，壁面平均努塞尔数 $\overline{Nu} = \bar{q}_w L / (k_{\text{air}} \Delta T) \approx 54.3$，与高瑞利数边界层细网格文献区间 `51` 至 `55` 相符。

### 归档贴体粗网格的流态对照与欠解析机理

![湍流模型与室内浮力求解配方 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_04_buoyant_solve.png)

求解配方由左侧 `BF Turbulence Model` 指定闭合模型并连入 `BF Indoor Airflow Recipe` 的 `turbulence_` 端口，`_buoyant_` 设为 `True` 以启用 `fluid` 浮力模块与 `incompressiblePerfectGas` 状态方程。`Iterations` 控制最大迭代步数，`model_` 接入上游 `BF Model`，`Write Only` 与 `Run CFD` 分别控制 `_write_` 与 `run_` 端口。

在归档贴体粗网格上，首先进行了 `Laminar` 试算，将 `Iterations` 设为 `800`，`_ref_temp_c_` 留空按默认 `20.0 °C` 初始化。在 $Ra = 1.011 \times 10^9$ 的高瑞利数流态下，层流稳态迭代至第 `800` 步仍远未收敛，$p_{\text{rgh}}$ 与 $h$ 初始残差停留在 `2.40e-02` 与 `5.26e-03`，最高风速高达 `1.74 m/s`，腔内平均温度仅为 `20.35 °C`。

随后在同一贴体粗网格上关闭 `robust_buoyancy_`，将 `BF Turbulence Model` 切换为 `KOmegaSST`，`_ref_temp_c_` 调整为冷热壁中值 `25.0`，`Iterations` 增至 `2000`。需要指出，这两次试算同时调整了湍流闭合、初始参考温度与迭代上限，若需隔离单一因素影响应先统一其余设置。

> [!NOTE]
> 修正压力 $p_{\text{rgh}}$ 在 `101325 Pa` 基准大气压附近的浮力扰动量级约为 `0.16 Pa`。输出精度设为 `writePrecision 10` 可避免 6 位有效数字舍入抹平压力梯度。

采用 `KOmegaSST` 后，显焓、湍动能与比耗散率初始残差从第 `1` 步的 `1.00`、`1.00`、`6.59e-02` 降至第 `2000` 步的 `1.11e-03`、`6.66e-03` 与 `7.61e-04`，三项仍高于 `1e-4` 阈值并于迭代上限处终止。下表汇总该对照组第 `2000` 步的定量诊断结果，若需评估残余非稳态飘移，还应对比若干相邻写盘步的热通量与核心温度变化。

| 物理校验指标 | 数值结果 |
| :--- | :---: |
| 探针温度范围 $T$ | `21.74 °C` 至 `28.26 °C` |
| 探针平均温度 $\bar{T}$ | `24.99 °C` |
| 核心垂直温度梯度 $dT/dz$ | `5.670 K/m` |
| 热壁上升速度峰值 $U_{z,\max}$ | `+0.0396 m/s` |
| 冷壁下沉速度峰值 $U_{z,\min}$ | `-0.0386 m/s` |
| 顶面右向射流峰值 $U_{x,\max}$ | `+0.0270 m/s` |
| 底面左向回流峰值 $U_{x,\min}$ | `-0.0318 m/s` |
| 修正压力范围 $p_{\text{rgh}}$ | `101324.88` 至 `101325.04 Pa` |
| 热壁总传热量 $Q_{\text{hot}}$ | `+0.9319 W` |
| 冷壁总传热量 $Q_{\text{cold}}$ | `-0.9317 W` |
| 热冷壁平均热流密度 | `+10.872` / `-10.869 W/m²` |
| 热冷壁全局能量平衡相对误差 | `0.0260%` |
| 壁面平均努塞尔数 $\overline{Nu}$ | `42.67` |
| 温度场中心对称平均偏差 | `0.0313 K` |
| 速度场中心对称平均偏差 | `0.00156 m/s` |

对照两组网格的热量数据可以清晰看到近壁分辨率的因果作用。在归档贴体粗网格的第 `2000` 步，热壁输入 `+0.9319 W` 与冷壁导出 `-0.9317 W` 之间的全局能量平衡相对误差低至 `0.0260%`，上下绝热壁漏热不足 `2.13e-05 W`。然而，这一收支平衡仅表明有限体积离散满足全局通量守恒，而不能证明近壁传热已获充分解析。贴体粗网格近壁首层尺度约 `24 mm`，达到热边界层标度 $\delta_T \approx 5.6\text{ mm}$ 的四倍以上，首层单元体心位于距壁面约 `12 mm` 的外层温降平缓区，导致离散差分 $(\partial T / \partial x)_w \approx (T_P - T_w)/\Delta x_P$ 在空间上截断了贴壁陡峭温度梯度。由于冷热两壁几何与网格分布对称，两侧热流密度同时被系统性低估，绝对传热量仅达 `0.932 W`、平均努塞尔数 $\overline{Nu} = \bar{q}_w L / (k_{\text{air}} \Delta T) = 42.67$，明显低于当前双端加密结构化网格的 `1.384 W`（$\overline{Nu} \approx 54.3$）及细网格参考区间 `51` 至 `55`。因此开展高瑞利数封闭腔网格独立性核验时，必须同时监测两壁热流差与 $\overline{Nu}$ 的绝对收敛值。

在宏观流动形态上，归档对照组仍保持良好的中心反演对称性 $T(x, z) - T_m \approx -(T(1-x, 1-z) - T_m)$ 与 $\mathbf{u}(x, z) \approx -\mathbf{u}(1-x, 1-z)$。全场平均温度对称偏差为 `0.0313 K`，占 $\Delta T$ 的 `0.31%`。中线 $z = 0.5\text{ m}$ 上热壁近旁上升速度 `+0.0359 m/s` 与冷壁近旁下沉速度 `-0.0358 m/s` 对称。核心区 $z \in [0.2, 0.8]\text{ m}$ 无量纲垂直分层梯度 $(H/\Delta T)(dT/dz) = 0.567$，落入高瑞利数方腔核心线性分层梯度典型范围 `0.55` 至 `0.65`。热壁速度峰值位于 $x = 0.013, z = 0.738$，冷壁峰值位于 $x = 0.988, z = 0.338$，顶面峰值位于 $x = 0.038, z = 0.963$，底面峰值位于 $x = 0.663, z = 0.038$。

## 5. 方腔中面的温度与速度采样

![XZ 中面探针采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/classic-04-heated-cavity/gh_snippet_05_post_and_preview.png)

后处理流程分为规则采样与 Ladybug Tools 视口预览上下两条支路。调整采样密度、切换物理场或更换色标上下界无需重跑流体计算。

### 规则采样支路

上方支路以面板 `0,0.05,0` 连入 `XZ Plane` 的原点 `O`，定位展向中面 $y = 0.05\text{ m}$。该平面连入 `Rectangle` 的 `P` 端口，`X` 与 `Y` 均设为 `0 To 1.0`。矩形经 `Boundary Surfaces` 转换后由 `Mesh Surface` 剖分，`U` 与 `V` 均设为 `40`，共生成 `1,600` 个边长 `0.025 m` 的四边形单元。

网格从 `M` 端口接入 `BF Post Probe Grid` 的 `_geo` 端口，`_name_` 设为 `probe_grid`，多行面板 `U`、`T`、`p_rgh` 接入 `_fields_`。`1,600` 个面心探针连同上游 `BF Indoor Airflow Recipe` 的 `solution` 输出接入 `BF Run PostProcess`。将 `Run Post` 切为 `True` 后独立完成采样并输出 `result_json`。

### 视口预览支路

下方支路将 `result_json` 接入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U`、`T` 与 `p_rgh` 三个选项接入 `_field_` 端口。以摄氏度显示温度时可在 `_field_` 中直接输入 `T_C`。

面板 `1` 连入 `color_mode_` 启用连续平滑着色。该端口支持四种显示模式，分别为 `0` 逐单元分块着色、`1` 共享顶点反距离加权连续着色、`2` 保留精确面心值的连续着色以及 `3` 邻域加权滤波平滑预览。面板 `0` 接入 `LB Color Range` 的 `_index_` 端口选用 Ladybug Tools 默认原生彩虹色带（从深蓝经青黄过渡至深红），输出 `colors` 至 `LB Legend Parameters` 后连入 `legend_par_` 端口。最终 `vis_set` 输出至 `LB Preview VisualizationSet` 在 Rhino 视口渲染 `1,600` 个有效单元。

## 6. 近壁环流与核心区温度分层

以下三张流场切片取自归档贴体粗网格对照组第 `2000` 步，采用与 Grasshopper 画布一致的 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1` 连续着色设置，经 Ladybug Tools 无头导出。左侧红线标示 `30 °C` 热壁，右侧蓝线标示 `20 °C` 冷壁，上下黑线标示绝热壁面。

![温度场 T 切片 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/field_T.svg)

![速度大小流场切片 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/field_U.svg)

![修正压力 p_rgh 切片 Ladybug Tools 可视化图](assets/classic-04-heated-cavity/field_p_rgh.svg)

### 双区热结构与顺时针闭环射流

温度场切片呈现高瑞利数自然对流的双区结构。剧烈的水平温度梯度集中于左右两侧厚度不足 `0.05 m` 的薄热边界层内。在水平中线 $z = 0.5\text{ m}$ 上，温度从左壁 `30.0 °C` 经首层探针 `27.17 °C` 在 $x = 0.06\text{ m}$ 处衰减至核心基准温度 `24.96 °C`。中部区域 $x \in [0.06, 0.88]\text{ m}$ 保持水平近恒温，至右侧冷壁边界层再降至 `22.82 °C` 与壁面 `20.0 °C`。

核心区等温线近乎水平铺展。沿竖直中线 $x = 0.5\text{ m}$ 温度从底壁附近 `22.92 °C` 单调升温至顶壁附近 `27.09 °C`，中部斜率稳定在 `5.670 K/m`。

速度切片由紧贴四壁的顺时针闭环壁面射流与中部低速滞止核构成。热空气沿左壁上升并在 $z \approx 0.74\text{ m}$ 处达峰值 `+0.0396 m/s`，冲顶后右转形成顶棚射流，峰值 `+0.0270 m/s`。空气沿右壁冷却下沉并在 $z \approx 0.34\text{ m}$ 处达峰值 `-0.0386 m/s`，触底后向左回流，峰值 `-0.0318 m/s`。方腔中心区域 $x \in [0.15, 0.85]$、 $z \in [0.25, 0.75]$ 流速普遍低于 `0.003 m/s`。展向速度 $|U_y|_{\max}$ 为 `0.0045 m/s`，表明前后对称面维持了准二维自然对流结构。

### 修正压力分布

修正压力 $p_{\text{rgh}}$ 切片中，静水参考压头已被分离。图中 `101324.88 Pa` 至 `101325.04 Pa` 总跨度 `0.1609 Pa` 的空间变化反映了热分层诱发的残余浮力压差。上部热空气较轻、下部冷空气较重，修正压力沿高度自底向顶递减。该量级与核心 `4.2 K` 垂向温差估算的浮力压差 $\Delta\rho_{\text{core}} g H \approx 0.164\text{ Pa}$ 相近。左上热壁顶角形成局部低压区，右侧冷壁附近形成相对高压区。

> [!NOTE]
> 本算例的计算假设与局限包含两项。第一，归档贴体对照组采用 `0.05 m` 背景尺度与 `3,590` 单元，近壁第一层约 `24 mm`，远大于 $Ra = 1.011 \times 10^9$ 下 $\delta_T \approx 5.6\text{ mm}$ 的热边界层标度，因此低估壁面温度梯度，测得平均努塞尔数 $\overline{Nu} = 42.67$ 低于当前双端加密结构化网格在 `2.56 mm` 首层下对应的 $\overline{Nu} \approx 54.3$ 及细网格文献区间 `51` 至 `55`。第二，求解仅包含空气对流与导热，未启用表面间长波辐射交换。

## 参考文献

- de Vahl Davis, G. (1983). *Natural convection of air in a square cavity: A bench mark numerical solution*. International Journal for Numerical Methods in Fluids, 3(3), 249–264. DOI: [`10.1002/fld.1650030305`](https://doi.org/10.1002/fld.1650030305).
- Le Quéré, P. (1991). *Accurate solutions to the square thermally driven cavity at high Rayleigh number*. Computers & Fluids, 20(1), 29–41. DOI: [`10.1016/0045-7930(91)90025-D`](https://doi.org/10.1016/0045-7930(91)90025-D).
- Le Quéré, P., & Behnia, M. (1998). *From onset of unsteadiness to chaos in a differentially heated square cavity*. Journal of Fluid Mechanics, 359, 81–107. DOI: [`10.1017/S0022112097008458`](https://doi.org/10.1017/S0022112097008458).

## 相关页面

- [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md)
- [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

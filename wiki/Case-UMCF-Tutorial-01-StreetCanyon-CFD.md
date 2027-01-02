# 街谷纯空气域 CFD 模拟

午夜过后，室外空气已经冷却，街谷的墙面和路面仍然温暖。越过屋顶的风倾向于带动谷内回流，受热空气却沿壁面上升。要分离这两种作用对流场与标量输运的影响，可先给墙面和路面指定恒定温度与水汽比湿，仅在空气域内求解动量、显焓、比湿与湍流输运方程。

在 Grasshopper 中用两栋平行建筑围出对称街谷，沿中轴布置一张竖直剖面。先观察东侧立面附近的垂直速度，判断浮力上升与剪切下冲的竞争格局；再对照温度与水汽分布，检查自暖壁面进入空气的热量与水汽在谷内与尾流中的输运路径。

本文对应仓库中的 Grasshopper 案例 [`examples/grasshopper/umcf_tutorials/01_streetCanyon_CFD.gh`](../examples/grasshopper/umcf_tutorials/01_streetCanyon_CFD.gh)，其算例配置复刻自 `urbanMicroclimateFoam-tutorials` 中的 `streetCanyon_CFD`。

本算例构造的 `28` 块贴体结构化空气网格与逐时气象强迫机制，也是后续多区域耦合教程的共同空气域基线。进入[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)与[街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)时，几何尺度、剖面坐标与气象时序保持一致，便于定量剥离固体蓄放热、长短波辐射及草地蒸散对街谷微气候的逐级贡献。若只需在单一流体域中加入草地源项，可另看[街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md)。

## 1. 街谷构型与控制方程

### 1.1 几何尺度与阻塞率

算例模拟置于开阔大气边界层中的双栋平行矩形街谷。西侧上游建筑 `bldg_west` 占据 $x \in [50, 60]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$。东侧下游建筑 `bldg_east` 占据 $x \in [70, 80]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$。

两栋建筑高度均为 $H = 10.0\text{ m}$，顺风向厚度 `10.0 m`，沿街谷轴向展长 $L = 50.0\text{ m}$。中间围合净宽 $W = 10.0\text{ m}$ 的对称街谷，高宽比 $H/W = 1.0$，长高比 $L/H = 5.0$。较大的展向长高比削弱了两端绕流对中轴面 $y = 125.0\text{ m}$ 的三维端壁干扰。

空气计算域覆盖 $x \in [0, 230]\text{ m}$、 $y \in [0, 250]\text{ m}$、 $z \in [0, 60]\text{ m}$。上游发展段为 $5H = 50.0\text{ m}$，下游尾流段为 $15H = 150.0\text{ m}$。

展向两侧净空各为 $10H = 100.0\text{ m}$，域顶高度为 $6H = 60.0\text{ m}$。建筑迎风投影面积为 `500.0 m²`，横截面积为 `15,000.0 m²`，截面阻塞率为 `3.33%`。该值略高于 COST 732 常规建议的 `3%` 准则，系忠实沿用上游 `urbanMicroclimateFoam-tutorials` 中 `streetCanyon_CFD` 原始 `230 × 250 × 60 m` 计算域尺寸，以保证与官方算例及后续多区域耦合教程之间的横向对照一致性。

### 1.2 边界条件与逐时气象强迫

入口补丁 `inlet` 位于 $x = 0\text{ m}$ 处，气象风向取 `270°`，即正西风沿 $+X$ 方向垂直吹向街谷。

入口施加对数律大气边界层速度与湍流剖面。屋顶高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处风速 $U _ {\text{ref}} = 5.0\text{ m/s}$，粗糙长度 $z_0 = 0.03\text{ m}$，地面高程 $z _ {\text{ground}} = 0.0\text{ m}$。

$$u(z) = \frac{u_\ast}{\kappa}\ln\left(\frac{z + z_0}{z_0}\right), \qquad u_\ast = \frac{\kappa U_{\text{ref}}}{\ln\left((Z_{\text{ref}} + z_0)/z_0\right)}, \qquad k = \frac{u_\ast^2}{\sqrt{C_\mu}}, \qquad \varepsilon(z) = \frac{u_\ast^3}{\kappa(z + z_0)}$$

式中冯卡门常数 $\kappa = 0.41$，湍流常数 $C _ \mu = 0.09$。顶部 `top` 与两侧 `side1`、`side2` 施加自由滑移 `slip` 边界。

出口 `outlet` 位于 $x = 230\text{ m}$，施加参考静压 $p _ {\text{rgh}} = 1.0 \times 10^5\text{ Pa}$ 与 `inletOutlet` 条件。地面 `ground` 施加粗糙壁面函数 `nutkAtmRoughWallFunction` 与零梯度温湿条件。

在未挂载多孔固体域时，`bfUrbanHAM` 仍沿用逐时气象表驱动机制，内置苏黎世夏季晴日 `24` 小时强迫序列。入口气温 `Tambient` 与比湿 `wambient` 通过 `uniformFixedValue` 查表更新。

在初始时刻 $t = 0\text{ s}$，入口环境气温为 `286.56 K`，合 `13.41 °C`，比湿为 `0.007612 kg/kg`。推进至第 `1` 小时末 $t = 3600\text{ s}$ 时，夜间环境气温降至 `285.77 K`，合 `12.62 °C`，比湿降至 `0.007448 kg/kg`。

街谷路面 `air_to_street`、西建筑背风面 `air_to_leeward`、东建筑迎风面 `air_to_windward` 以及建筑其余外墙与屋顶 `buildings` 施加恒定壁面条件。壁温固定为 $T_w = 300.0\text{ K}$，合 `26.85 °C`，比湿固定为 $w_w = 0.00800\text{ kg/kg}$。暖壁面与冷凉夜间来流之间形成 `14.23 K` 温差，在街谷及近壁区激发热浮力混合对流。

> [!NOTE]
> 纯空气域模式使用固定 `300.0 K` 壁面温度与 `0.00800 kg/kg` 壁面比湿，用于单独检验空气动力与热湿输运管线。若需由昼夜辐射收支和墙体蓄放热动态决定表面温湿，可对比[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md) 中的四区域耦合边界设置。

### 1.3 准稳态逐时推进与纯空气域控制方程

在城市街谷尺度下，气流穿越 `10.0 m` 宽街谷的对流特征驻留时间约为 $W/U_{\text{ref}} \sim 2\text{ s}$ 至数十秒量级，远小于 `3600 s` 的宏观气象更新步长，也远小于后续教程中砖墙与地下土壤小时至日级的热湿扩散特征时间。基于这一双时间尺度分离特性，`bfUrbanHAM` 在每个宏观气象小时步 $[t_n, t_{n+1}]$ 内采用准稳态假设，在 $t_{n+1}$ 时刻的气象入口强迫与当前壁面边界条件下，通过稳态 SIMPLE 算法联立求解空气域的质量、动量、显焓 $h$、水汽比湿 $w$ 与标准 $k\text{-}\varepsilon$ 湍流方程。

空气热物性采用不可压理想气体状态方程 `incompressiblePerfectGas`，即 $\rho = p_{\text{ref}} / (R_{\text{air}} T)$，其中参考压力 $p_{\text{ref}} = 10^5\text{ Pa}$、摩尔质量 $M = 28.9\text{ kg/kmol}$、空气气体常数 $R_{\text{air}} \approx 287.7\text{ J/(kg}\cdot\text{K)}$。该模型滤除声波压力扰动，同时保留密度随温度变化引发的热浮力项。输运参数取定压比热 $c_p = 1000\text{ J/(kg}\cdot\text{K)}$、分子动力黏度 $\mu = 1.8 \times 10^{-5}\text{ Pa}\cdot\text{s}$、分子普朗特数 $\text{Pr} = 0.7$。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) + \nabla \cdot \left(\rho \mathbf{u}\frac{\lvert\mathbf{u}\rvert^2}{2}\right) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + \rho(\mathbf{u}\cdot\mathbf{g}), \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot \left(D_{w,\text{eff}}\nabla w\right)$$

上式中修正静压定义为 $p_{\text{rgh}} = p - \rho(\mathbf{g}\cdot\mathbf{x})$，有效动力黏度为 $\mu_{\text{eff}} = \mu + \rho\nu_t$ $[\text{Pa}\cdot\text{s}]$，重力加速度矢量为 $\mathbf{g} = (0,\thinspace 0,\thinspace -9.81)\text{ m/s}^2$。在 `heRhoThermo` 显焓方程中，有效动态热扩散率定义为 $\alpha_{\text{eff}} = \mu/\text{Pr} + \alpha_t = \mu/\text{Pr} + \rho\nu_t/\text{Pr}_t$，量纲为 $\text{kg/(m}\cdot\text{s)}$，其中近壁湍流普朗特数由 `compressible::alphatWallFunction` 取 $\text{Pr}_t = 0.85$；由此对流项 $\nabla\cdot(\rho\mathbf{u} h)$ 与扩散项 $\nabla\cdot(\alpha_{\text{eff}}\nabla h)$ 均严格保持 $\text{W/m}^3$ 量纲一致。动能输运项 $\nabla\cdot(\rho\mathbf{u}\lvert\mathbf{u}\rvert^2/2)$ 与重力做功项 $\rho(\mathbf{u}\cdot\mathbf{g})$ 在源码 `EEqn.H` 中完整保留以维持热力学守恒，在低马赫数街谷风场中远小于显焓对流扩散项。

比湿输运方程中，有效动态水汽扩散率定义为 $D_{w,\text{eff}} = \rho D_m + \rho\nu_t/\text{Sc}_t$，其中空气中水汽分子扩散系数 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$、湍流施密特数 $\text{Sc}_t = 0.7$。$D_{w,\text{eff}}$ 同样具有 $\text{kg/(m}\cdot\text{s)}$ 量纲，与 $\alpha_{\text{eff}}$ 严格对齐，使比湿对流项与扩散项统一于 $\text{kg/(m}^3\cdot\text{s)}$ 量纲。本算例壁面比湿固定在 `0.00800 kg/kg`，与入口来流 `0.007448 kg/kg` 之间存在 $5.52 \times 10^{-4}\text{ kg/kg}$ 的显著边界差，因此直接求解原始比湿 $w$ 即可获得清晰边界层梯度，无需启用入口基准平移；而在后续耦合不透湿壁面算例中，则通过 `humidity_reference_ = auto` 求解相对入口比湿增量以抑制有效数字截断误差。

在第 `1` 小时求解前，准备流程执行静水压力初始化命令 `hydrostatic air 100000 1.2 -9.81`，使初始压强场与垂向密度重力柱保持平衡，避免启动初期出现虚假垂直浮力震荡。

## 2. 用两栋建筑构造街谷空气域

在米制单位 Rhino 8 文档中打开 [`01_streetCanyon_CFD.gh`](../examples/grasshopper/umcf_tutorials/01_streetCanyon_CFD.gh) 后，全部写盘与求解开关默认设为 `False`。第一阶段采用原生 Grasshopper 组件构建两栋联动建筑，经 `BF Room` 与 `BF BlockMesh Settings` 组装为标准 `BF Model`。

![联动屋顶高度滑块、街谷 BF Room 与空气域模型装配 Grasshopper 局部画布](assets/umcf-tutorial-01-streetcanyon-cfd/gh_snippet_01_canyon_rooms_and_model.png)

如上图左侧所示，全局联动滑块 `Roof (m)` 默认设为 `10.0`，取值范围 `6.0` 至 `20.0`。该滑块同时接入上下两个 `Construct Domain` 组件 `Z Dom W` 与 `Z Dom E` 的终点端口，起点端口均由面板输入 `0`，生成垂向区间 `0 To 10`。

上方支路将区间面板 `50 To 60`、`100 To 150` 与 `Z Dom W` 连入名为 `Building West` 的 `Domain Box`。闭合建筑盒送入 `BF Room` 的 `_geo` 端口并命名为 `bldg_west`。

下方支路将 `70 To 80`、`100 To 150` 与 `Z Dom E` 连入名为 `Building East` 的 `Domain Box`，经第二枚 `BF Room` 命名为 `bldg_east`。调整 `Roof (m)` 可同步改变高宽比 $H/W$，并更新 28 块网格分割面与参考高度 $Z _ {\text{ref}}$。

两枚 `BF Room` 的 `room` 输出经 `Merge` 组件 `Canyon Rooms` 合并，接入 `BF Model` 开启 `Flatten` 的 `rooms_` 端口。

下方支路用两枚 `Construct Point` 定义角点 `(0, 0, 0)` 与 `(230, 250, 60)`。连同步长面板 `5.0`，三者接入名为 `Air Domain Mesh` 的 `BF BlockMesh Settings`。输出 `block_mesh` 连至 `BF Model.mesh_settings_`，同时设置 `_study_type_ = umcf` 与 `_name_ = 01_streetCanyon_CFD`。

在 `bfUrbanHAM` 街谷教程模式下，`BF BlockMesh Settings` 主要用于提供空气计算域的起止包围盒坐标。底层网格写出器直接采用面向街谷分块的预设单元数 `nx/ny/nz` 与壁面渐变比，其中上游来流向西建筑加密取 `0.12`，建筑屋顶与街谷内部采用双向加密 `2.5` 与 `0.4`，下游尾流与高空拉伸取 `8.0`，以此向建筑壁面与地面逐级加密至近壁小尺度首层。画布上向 `_cell_size_` 传入的 `5.0` 会被该预设分块参数覆盖，调节网格疏密须通过 `BF UMCF Properties` 上的 `fine_grid_` 开关在标准教学网格与加密网格两套预设之间切换。

### 2.1 三维构型与 28 块贴体共形拓扑

当 `BF Model` 选用 `blockMesh` 后端且包含两栋平行街谷建筑时，`bfUrbanHAM` 写出器读取计算域与两栋 `BF Room` 的轴对齐包围盒坐标。写出器将 `230 m` 乘 `250 m` 乘 `60 m` 空间切分为 `5` 乘 `3` 乘 `2` 共 `30` 个正交笛卡尔子块。剔除西、东两栋建筑占据的 `2` 个实体子块后，形成 `28` 块贴体共形结构化六面体网格。

![街谷纯空气域计算域边界、双栋建筑与中轴纵剖采样框三维轴测图](assets/umcf-tutorial-01-streetcanyon-cfd/geom_bc_iso.svg)

![过街谷中轴面的 28 块结构化分区拓扑与采样切片范围示意图](assets/umcf-tutorial-01-streetcanyon-cfd/geom_section_xz.svg)

在纵剖分区拓扑图中， $X$ 方向由 `0`、`50`、`60`、`70`、`80` 与 `230 m` 划分为 `5` 段。 $Y$ 方向由 `0`、`100`、`150` 与 `250 m` 划分为 `3` 段， $Z$ 方向由 `0`、`10` 与 `60 m` 划分为 `2` 段。默认教学网格模式下，三向每段单元数分别为 `nx = [10, 14, 14, 14, 12]`、`ny = [12, 22, 12]` 与 `nz = [14, 10]`。

网格在近壁面与屋顶高度 `Z = 10 m` 两侧施加双向几何加密渐变率。两处建筑灰块不生成流体单元，暴露壁面经 `createPatch` 汇总为 `buildings`。

街谷底面与两侧立面保留独立的 `air_to_street`、`air_to_leeward` 与 `air_to_windward` 补丁命名，与[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md) 界面保持一致。

## 3. 逐时气象、模拟时长与空气迭代次数

将组装好的街谷模型接到 `BF UMCF Properties`，再分别指定逐时气象、求解器和模拟时长。

![逐时气象强迫与 BF UMCF Properties 参数设置 Grasshopper 局部画布](assets/umcf-tutorial-01-streetcanyon-cfd/gh_snippet_02_weather_and_umcf_props.png)

左侧 `BF UMCF Weather` 集中配置风速、风向与气象偏置。参考风速 `_wind_speed_` 滑块默认设为 `5.0`，范围 `1.0` 至 `12.0 m/s`。气象风向 `_wind_dir_` 设为 `270`，环境气温偏置 `temp_offset_` 默认 `0.0`，范围 `-5.0` 至 `+5.0 K`。当 `epw_file_` 端口悬空时，组件默认采用苏黎世夏季晴日 `24` 小时气象强迫序列。

右侧 `BF UMCF Properties` 汇总上游 `BF Model` 与 `BF UMCF Weather` 输出的 `weather` 对象。五项核心控件配置 `bfUrbanHAM` 的离散与推进参数，包括每小时内部稳态迭代上限 `Air Iterations`、求解后端 `_solver_`、总推进小时数 `Hours (1-24)`、最大固体时间步 `Solid Step (s)` 与网格档位开关 `Fine Grid`。

在 `BF UMCF Properties` 上选择 `_solver_ = bfUrbanHAM`。`_hours_ = 1` 让计算从午夜推进到第一个整点，保存时刻为 `3600 s`。`_end_time_ = 1000` 对应 `Air Iterations`，滑块范围为 `10` 至 `1000`，控制这一小时内空气方程的迭代次数。若要看日出后的街谷，需增加 `Hours`。同一小时内，一旦各空气方程满足残差判据，迭代可提前结束。

`BF Turbulence Model` 选择 `KEpsilon` 与粗糙壁面，并设 `nut_max_coeff_ = 1e6`。`air_scheme_` 选用 `standard_second_order`，动量对流采用 `linearUpwind grad(U)`，显焓对流采用 `limitedLinear 1`，速度与显焓的松弛因子分别为 `0.7` 和 `0.72`。本例 `humidity_reference_` 留空，直接求解原始比湿方程。

画布保留了 `Solid Step (s) = 30` 到 `_max_step_` 的连线，以维持与后续多区域耦合案例一致的组件接口布局；当下一篇接入墙体和路面多孔固体域后，该参数将用于限定固体自适应子步长上限。

`fine_grid_` 默认设为 `False`，对应 `62,032` 单元快速网格。切换为 `True` 后启用 `nx = [30, 34, 34, 34, 29]`、`ny = [37, 52, 37]`、`nz = [34, 30]` 的百万级高密网格。

> [!NOTE]
> 当 `ham_set_` 与 `ham_regions_` 端口保持悬空时，写出器按纯空气单区域模式生成 `bfUrbanHAM` 算例并直接执行空气域求解。接入多孔固体构造后，管线会自动激活固体建网与长短波视角系数辐射预计算。

## 4. 求解执行、网格质量与收敛特征

求解阶段通过 `BF Run UMCF` 编排建网、静水压初始化与主求解，并在下游串联 `BF Check Mesh` 对 `air` 区域执行网格质量审计。

![BF Run UMCF 求解执行与 BF Check Mesh 空气域核查 Grasshopper 局部画布](assets/umcf-tutorial-01-streetcanyon-cfd/gh_snippet_03_run_umcf_and_checkmesh.png)

上游 `UMCF Model` 接入 `BF Run UMCF` 的 `_model` 端口。布尔开关 `Write Case` 与 `Run UMCF` 分别控制 `_write` 与 `run_`。其中 `run_` 需配合 `_write = True` 使用并支持三态控制，传入 `0` 或 `False` 仅写出 OpenFOAM 算例目录，传入 `1` 或 `True` 写盘并启动带实时残差监控窗口的求解进程，传入 `2` 则写盘并在静默后台执行，适合参数化扫描与批处理运行。

两者置为 `True` 后，组件依次执行 `blockMesh -region air`、`createPatch -region air -overwrite`、`hydrostatic air 100000 1.2 -9.81` 与 `bfUrbanHAM`。输出的 `case_dir` 接入右侧 `BF Check Mesh` 的 `_case_dir` 端口，配合 `region_ = air` 与 `Check Mesh` 开关单独核查空气域网格质量。

### 4.1 贴体结构化网格质量核查

以下两张图为 ParaView 无头管线在街谷中轴面 $y = 125.0\text{ m}$ 导出的全计算域 `XZ` 纵剖网格，以及覆盖 $x \in [30, 100]\text{ m}$、 $z \in [0, 25]\text{ m}$ 的近建筑局部放大视图。

![过街谷中轴面的全计算域 28 块结构化 XZ 纵剖网格 ParaView 无头渲染图](assets/umcf-tutorial-01-streetcanyon-cfd/mesh_full.png)

![街谷内部与两栋建筑屋檐墙角双向加密渐变 XZ 纵剖放大网格 ParaView 无头渲染图](assets/umcf-tutorial-01-streetcanyon-cfd/mesh_zoom.png)

28 块贴体共形六面体网格在全计算域内保持正交对齐。水平方向上，上游来流区以渐变比 `0.12` 向西建筑迎风面加密，下游尾流区以渐变比 `8.0` 向出口拉伸。两栋建筑屋顶与街谷内部覆盖 `x` 从 `50` 至 `80 m` 区间，采用对称双向渐变以分辨近壁边界层梯度。

垂向分布上，`z` 处于 `0` 至 `10 m` 区间采用对称双向渐变，加密近地面与屋檐高度 $z = 10\text{ m}$ 处的剪切层。`z` 处于 `10` 至 `60 m` 区间以渐变比 `8.0` 向上拉伸至域顶。

执行 `checkMesh -region air` 后，全部拓扑与几何指标均零告警通过 `Mesh OK`。详细统计及有效边界补丁面数汇总如下两表。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数（纯六面体） | `62,032`（`100%`） |
| 总面数（内部面） | `192,688`（`179,504`） |
| 总顶点数 | `68,731` |
| 最大非正交角 | `0.000°` |
| 平均非正交角 | `0.000°` |
| 最大扭曲度 | `1.649e-13` |
| 最大单元开放度 | `1.611e-16` |
| 最大长宽比 | `66.810` |
| 最小单元体积 | `0.1924 m³` |
| 最大单元体积 | `6,783.0 m³` |
| 总流体体积 | `3.440e+06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet` | `patch` | `1,104` |
| `outlet` | `patch` | `1,104` |
| `top` | `patch` | `2,944` |
| `ground` | `wall` | `2,020` |
| `air_to_street` | `wall` | `308` |
| `air_to_windward` | `wall` | `308` |
| `air_to_leeward` | `wall` | `308` |
| `side1` | `patch` | `1,536` |
| `side2` | `patch` | `1,536` |
| `buildings` | `wall` | `2,016` |

最大非正交角严格等于 `0°`，最大扭曲度处于双精度浮点误差量级 `1.649e-13`，扩散项与压力梯度离散无需额外非正交修正。总流体体积 `3,440,000 m³` 与理论值 $230 \times 250 \times 60 - 2 \times 10 \times 50 \times 10 = 3,440,000\text{ m}^3$ 一致。最大长宽比 `66.81` 仅出现在近地且靠出口的远场拉伸角区。

### 4.2 迭代残差与质量守恒

当前 `.gh` 画布默认配置 `Air Iterations = 1000`、`air_scheme_ = standard_second_order`、速度与显焓松弛因子 `0.7` 与 `0.72` 以及 `nut_max_coeff_ = 1e6`。在该收紧配置下，求解器于首小时第 `303` 步提前满足[街谷空气域参考判据](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/streetCanyon_CFD/system/air/fvSolution)，此时修正静压初始残差降至 `6.80e-5`，低于 `1e-3` 阈值，速度、显焓、比湿与湍流输运方程初始残差均低于 `1e-4`，其中垂向速度为 `5.28e-5`，湍动能为 `9.81e-5`。

下表残差进程、质量守恒审计以及第 `6` 节的全部纵剖切片与分区统计，对应迭代上限设为 `Air Iterations = 120` 时的归档对照记录。该对照算例采用相同的几何、网格与气象输入，差异仅在于单小时内部迭代上限在 `120` 步截断，全流程耗时 `46.05 s`，其中求解器核心 CPU 时间 `21.41 s`，墙钟时间 `26 s`，并正常写出第 `1` 小时末 `3600` 时间目录的完整三维场数据。主要控制方程在第 `1`、`30`、`60` 与 `120` 次内部迭代的初始残差列于下表。

| 求解变量 | 第 1 步残差 | 第 30 步残差 | 第 60 步残差 | 第 120 步残差 |
| :--- | :---: | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `3.05e-03` | `1.87e-03` | `1.26e-03` |
| $U_y$ | `1.00e+00` | `1.63e-02` | `1.02e-02` | `7.64e-03` |
| $U_z$ | `1.00e+00` | `2.21e-02` | `1.39e-02` | `1.11e-02` |
| $p _ {\text{rgh}}$ | `9.27e-01` | `4.14e-02` | `2.89e-02` | `1.49e-02` |
| $h$ | `2.57e-02` | `1.15e-02` | `8.48e-03` | `3.89e-03` |
| $w$ | `1.00e+00` | `3.71e-03` | `1.19e-03` | `4.68e-04` |
| $k$ | `1.00e+00` | `1.48e-02` | `1.39e-02` | `1.97e-03` |
| $\varepsilon$ | `9.65e-01` | `2.90e-03` | `1.73e-03` | `6.59e-04` |

第 `120` 步时，动量分量 $U_x$、显焓 $h$、比湿 $w$ 与湍流耗散率 $\varepsilon$ 初始残差已降至 `4.68e-04` 至 `3.89e-03`。垂向速度 $U_z$ 与压强 $p _ {\text{rgh}}$ 残差仍处于 `1.11e-02` 至 `1.49e-02` 量级。

全计算域进出口质量通量 `phi` 积分校核显示，入口 `inlet` 净流入为 `-103,720.68 kg/s`，出口 `outlet` 净流出为 `+103,720.74 kg/s`。其余 `8` 个滑移面与无滑移壁面通量总和为 `10⁻¹⁵ kg/s` 机器零量级。进出口净质量守恒相对偏差仅 `5.21e-07`，即 `0.000052%`，瞬时全局连续性误差收敛至 `1.58e-08`。

进出口收支核对的是整个风洞。这里更关心谷内的上升气流，而 `U_z` 正是第 `120` 步残差较大的分量。复算时可先保持 `Hours = 1`，采用当前画布的求解设置，再比较同一剖面东侧近墙区域的平均垂直速度。若平均值仍明显变化，先保留流向判断，暂缓比较峰值大小。

## 5. 沿街谷中轴布置纵剖面

第四阶段将探针采样从求解期字典中解耦，支持在求解完成后独立平移切片位置或切换小时步。

![参数化 XZ 纵剖切片生成、BF Probe Series 多时步采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/umcf-tutorial-01-streetcanyon-cfd/gh_snippet_04_post_probe_and_preview.png)

上图上排为原生参数化采样平面构造链。名为 `Slice Origin` 的 `Construct Point` 以面板 `30` 为 `X`、滑块 `Slice Y (m)` 为 `Y`、面板 `0` 为 `Z` 生成原点。`Slice Y (m)` 默认 `125.0`，范围 `100.0` 至 `150.0`。原点接入 `XZ Plane` 建立过街谷中轴的铅垂平面。

`Rectangle` 接受 `0 To 70` 与 `0 To 25` 区间，围成 $x \in [30, 100]\text{ m}$、 $z \in [0, 25]\text{ m}$ 矩形。经 `Boundary Surfaces` 转面后接入名为 `Probe Mesh` 的 `Mesh Surface`，按 `U = 70` 与 `V = 25` 细分为 `1,750` 个 `1.0 m` 四边形单元。

上图下排将 `Probe Mesh` 连入 `BF Post Probe Grid` 的 `_geo` 端口，设 `_name_ = section` 与 `_fields_` 为 `U`、`T`、`w`。

输出的 `probe_cloud` 与 `case_dir` 接入 `BF Probe Series`，`region_` 设为 `air`。开启 `Run Probe` 后对全部已写出小时执行后置 `foamPostProcess -region air` 采样，输出列表 `results`。

原生 `List Item` 配合滑块 `Hour Index` 选帧，范围 `0` 至 `23`，单小时默认取 `0` 对应 `3600 s`。结果接入 `BF Load Probe Result`，下拉列表 `Field` 切换 `Velocity (U)`、`Air Temp (T)` 与 `Humidity (w)`。

面板 `color_mode_ = 1` 开启连续插值着色。`BF Load Probe Result` 的 `color_mode_` 共支持四种着色模式，其中 `0` 为单元常色，按采样网格单元逐格填色，`1` 为连续平滑，经共享角点反距离加权插值，`2` 为格心点模式，保留格心原始采样值的三角扇插值，`3` 为邻域平滑，经邻域加权滤波后再做连续插值。下方 `LB Color Range` 索引 `0` 与 `LB Legend Parameters` 接入 `legend_par_`，经 `LB Preview VisualizationSet` 在 Rhino 视口预览。

## 6. 固定壁温下的上升气流与水汽分布

以下四张过街谷中轴面 $y = 125.0\text{ m}$ 的 `XZ` 纵剖云图覆盖 $x \in [30, 100]\text{ m}$、 $z \in [0, 25]\text{ m}$。图件均对齐画布中的 Ladybug 原生色带索引 `0` 与连续着色模式 `color_mode = 1`，经无头管线正立投影导出。

切片网格共含 `1,750` 个单元中心探针。后置解析器将落入 `bldg_west` 与 `bldg_east` 实体内部的各 `100` 个点位按原始索引置空，在云图中形成白色建筑矩形空腔。其余 `1,550` 个有效流体点对应第 `1` 小时末 $t = 3600\text{ s}$ 的风热湿分布。

![过街谷中轴面的速度幅值与二维面内矢量分布切片图](assets/umcf-tutorial-01-streetcanyon-cfd/field_U.svg)

![过街谷中轴面的流向速度分量 Ux 分布切片图](assets/umcf-tutorial-01-streetcanyon-cfd/field_Ux.svg)

![过街谷中轴面的空气温度 T 分布切片图](assets/umcf-tutorial-01-streetcanyon-cfd/field_T.svg)

![过街谷中轴面的水汽比湿 w 分布切片图](assets/umcf-tutorial-01-streetcanyon-cfd/field_w.svg)

将切片内 `1,550` 个有效流体点划分为上游迎风前区 $x < 50\text{ m},\thinspace z < 10\text{ m}$、街谷内部 $x \in (60, 70)\text{ m},\thinspace z < 10\text{ m}$、下游东建筑尾流区 $x > 80\text{ m},\thinspace z < 10\text{ m}$ 与屋顶上方区 $z > 10\text{ m}$。全切片极值及各分区均值统计如下两表。

| 中轴纵剖面物理量 | 最小值 | 平均值 | 最大值 |
| :--- | :---: | :---: | :---: |
| 三维风速大小 $\lVert\mathbf{U}\rVert$ | `0.055 m/s` | `3.413 m/s` | `6.261 m/s` |
| 流向速度 $U_x$ | `-2.172 m/s` | `2.895 m/s` | `6.218 m/s` |
| 展向速度 $U_y$ | `-0.169 m/s` | `-0.0001 m/s` | `0.045 m/s` |
| 垂向速度 $U_z$ | `-0.652 m/s` | `0.727 m/s` | `2.790 m/s` |
| 空气温度 $T$ | `12.60 °C` | `13.54 °C` | `25.03 °C` |
| 水汽比湿 $w$ | `0.007448 kg/kg` | `0.007476 kg/kg` | `0.007926 kg/kg` |

| 空间分区（有效点数） | 平均 $\lVert\mathbf{U}\rVert$ | 平均 $U_x$ | 平均 $U_z$ | 平均 $T$ | 平均 $w$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 上游迎风区（`200`） | `2.346 m/s` | `+2.185 m/s` | `+0.491 m/s` | `13.14 °C` | `0.007468 kg/kg` |
| 街谷内部（`100`） | `1.844 m/s` | `+0.554 m/s` | `+1.716 m/s` | `14.49 °C` | `0.007509 kg/kg` |
| 街谷底部 $z < 3\text{ m}$（`30`） | `0.925 m/s` | `+0.196 m/s` | `+0.879 m/s` | `14.86 °C` | `0.007519 kg/kg` |
| 下游尾流区（`200`） | `1.164 m/s` | `-0.951 m/s` | `+0.214 m/s` | `14.77 °C` | `0.007512 kg/kg` |
| 屋顶上方区（`1,050`） | `4.194 m/s` | `+3.987 m/s` | `+0.774 m/s` | `13.29 °C` | `0.007467 kg/kg` |

### 6.1 强浮力混合对流对街谷环流的重塑

在等温高宽比 $H/W = 1.0$ 街谷中，屋顶剪切层通常驱动单个封闭的顺时针主涡，表现为东建筑迎风壁下冲与西建筑背风壁上升。本算例第 `1` 小时末环境来流为 `12.62 °C`，固定壁面与路面维持 `26.85 °C`，温差 $\Delta T = 14.23\text{ K}$。

在速度剖面上，沿箭头可追踪到一股贯穿街谷的斜向上升气流。街谷内采样点的平均垂直速度为 `+1.716 m/s`，峰值为 `+2.651 m/s`。

在东建筑迎风侧 $67<x<70\ \mathrm m$ 的区域，平均 $U_z=+1.657\ \mathrm{m/s}$。这里在等温环流中通常对应下冲气流，本例却仍以上升为主。若要检验浮力的作用，可保持来流和几何不变，把固定壁温调至来流温度，再比较同一条垂线上的 $U_z$ 符号。

西建筑背风底角 $z<3\ \mathrm m$ 仍有小范围回流，`4` 个单元满足 $U_x<0$，最低为 `−0.078 m/s`。中轴面上 $U_y$ 均值接近零。若要判断两端开口的影响，还需将剖面向街口平移，观察展向速度的局部分布。

### 6.2 迎风驻点、屋顶分离与下游尾涡

在 `field_Ux.svg` 与 `field_U.svg` 中，西风逼近 `bldg_west` 迎风立面底部时受阻，形成驻点低速区与前缘逆流。上游迎风区最低流向速度为 `-0.931 m/s`。气流越过西建筑前檐后，分离剪切层在两栋建筑屋顶上方形成局部回流泡，屋顶上方最低 $U_x = -0.868\text{ m/s}$。

大尺度逆流结构出现在 `bldg_east` 背风侧下游尾流区 $x \in (80, 100]\text{ m},\thinspace z < 10\text{ m}$。该区 `200` 个流体点中有 `172` 个点为负向流向速度，平均 $U_x$ 为 `-0.951 m/s`。底部回流核心极值为 `-2.172 m/s`，与上方高速剪切层围合成跨度超过 `20 m` 的顺时针尾涡。

### 6.3 气温与比湿羽流的同源分布

空气域内的显焓方程与水汽比湿方程具有相同对流扩散形式，入口与壁面边界也同向施加。入口冷干条件为 `12.62 °C` 与 `0.007448 kg/kg`，壁面暖湿条件为 `26.85 °C` 与 `0.008000 kg/kg`。因此 `field_T.svg` 与 `field_w.svg` 呈现相近的羽流分布形态。

在高速自由流区，气温与比湿基本保持入口环境值。紧贴 `bldg_west` 与 `bldg_east` 屋顶及立面的 `1` 至 `2 m` 边界层内，气温升至 `19 °C` 至 `25 °C`。

街谷内部受热浮力抽吸换气作用，均温为 `14.49 °C`，平均比湿为 `0.007509 kg/kg`。街谷底部均温为 `14.86 °C`，局部最高 `16.10 °C`。风速最低的 `bldg_east` 背风滞止壁面附近发生暖湿空气积聚，形成全切片最高的 `25.03 °C` 高温带与 `0.007926 kg/kg` 高湿核心。

> [!NOTE]
> 当 `Hours (1-24)` 设为 `24` 时，求解器按整点读取苏黎世夏季气象表推进昼夜循环，环境气温在凌晨 `11.5 °C` 至午后 `19.2 °C` 间变化，并可通过 `Hour Index` 滑块逐帧切换已写出的时间步。

## 参考文献

- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).
- Kubilay, A., Allegrini, J., Strebel, D., Zhao, Y., Derome, D., & Carmeliet, J. (2020). *Advancement in urban climate modelling at local scale: Urban heat island mitigation and building cooling demand*. Atmosphere, 11(12), 1313. DOI: [`10.3390/atmos11121313`](https://doi.org/10.3390/atmos11121313).
- Oke, T. R. (1988). *Street design and urban canopy layer climate*. Energy and Buildings, 11(1–3), 103–113. DOI: [`10.1016/0378-7788(88)90026-6`](https://doi.org/10.1016/0378-7788(88)90026-6).
- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.

## 相关页面

- [街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)
- [建筑群 SnappyHexMesh 与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)
- [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 街谷多孔固体热湿耦合与长短波辐射模拟

在[纯空气域街谷](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md)中，墙面可以整夜保持 `26.85 °C`。如果允许墙体向夜空和冷空气散热，临街表面会先冷却，内部温度则随深度逐渐变化。此时除了空气剖面，还需要一条从表面伸入材料内部的测线。

沿用上篇的两栋建筑，在 Grasshopper 中用 `BF HAM Set` 指定构造。组件从空气边界派生 `street`、`leeward` 和 `windward` 三个多孔固体区。把空气域与这三个区域放在同一小时内观察，可以看清壁面散热怎样传入材料，以及更新后的壁温何时反馈给空气。

本文围绕仓库中的 Grasshopper 案例 [`examples/grasshopper/umcf_tutorials/02_streetCanyon_CFDHAM.gh`](../examples/grasshopper/umcf_tutorials/02_streetCanyon_CFDHAM.gh) 展开，对应 `urbanMicroclimateFoam-tutorials` 中的 `streetCanyon_CFDHAM`。

若只关注空气和土壤之间的导热，可对照[多区域共轭传热](Case-UMCF-04-MultiRegion-CHT.md)。本篇进一步跟踪材料内的毛细压力和体积含湿量，为下一篇的[土壤与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)提供铺装对照。

## 1. 四区域街谷构型与控制方程

### 1.1 几何尺度与多孔固体分区

本案例沿用[街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md) 的三维对称街谷几何，并在街谷底面与两侧立面挂载三块多孔固体域。整个系统由流体域 `air` 与固体域 `street`、`leeward`、`windward` 构成。

空气计算域覆盖 $x \in [0, 230]\text{ m}$、 $y \in [0, 250]\text{ m}$、 $z \in [0, 60]\text{ m}$。西侧建筑 `bldg_west` 占据 $x \in [50, 60]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$。

东侧建筑 `bldg_east` 占据 $x \in [70, 80]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$。两楼高 $H = 10.0\text{ m}$、进深 `10.0 m`、展长 $L = 50.0\text{ m}$，围合净宽 $W = 10.0\text{ m}$ 街谷，满足 $H/W = 1.0$ 与 $L/H = 5.0$。

西楼背风墙 `leeward` 占据 $x \in [59.91, 60.0]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$，采用 `0.09 m` 厚 `10` 层 `Hamstad5Brick` 砖墙。

东楼迎风墙 `windward` 占据 $x \in [70.0, 70.09]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$，构造相同。两墙室内面经 $h _ {\text{in}} = 0.405\text{ W/(m}^2\cdot\text{K)}$ 连接恒温 `20.0 °C` 室内空气，合 `293.15 K`。该内表面换热系数显著低于常规室内对流值，原因在于固体网格仅显式建出 `0.09 m` 外叶砖墙而未单独划分内保温层，因此将未建出的内保温热阻与室内表面热阻一并等效折合进 `h_in`，对应总等效热阻 $R = 1/0.405 \approx 2.47\text{ m}^2\cdot\text{K/W}$。

街谷地基 `street` 占据 $x \in [60.0, 70.0]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [-2.0, 0.0]\text{ m}$，总深 `2.00 m`。上层为 `0.10 m` 厚 `Hamstad5Brick`，法向分 `10` 层双向加密；下层为 `1.90 m` 厚 `Soil` 土壤基层，分 `12` 层向上加密。地基底面施加零梯度绝热隔湿条件。

三块多孔固体初始均匀温度设为 $T _ {s,0} = 300.0\text{ K}$，合 `26.85 °C`，初始毛细压力 $p _ {c,0} = -1.0 \times 10^7\text{ Pa}$（即 $-10\text{ MPa}$）。按 Kelvin 方程 $\text{RH} = \exp\left(\frac{p_c}{\rho_l R_v T}\right)$ 换算（取液态水密度 $\rho_l = 1000\text{ kg/m}^3$、水汽气体常数 $R_v = 461.5\text{ J/(kg}\cdot\text{K)}$ 与初始温度 $T = 300.0\text{ K}$），该毛细压力对应约 `93%` 的孔隙初始相对湿度，代表温和潮湿的多孔介质初始含湿状态。各固体表面短波反照率均为 `0.4`，长波发射率均为 `0.9`。干态热物性参数列于下表，非饱和持水曲线 $w_s(p_c)$、液态导湿率 $K_l(p_c)$ 与蒸汽渗透率 $\delta_v(p_c)$ 由求解器内置材料模型实时计算。

| 多孔材料模型 | 所属区域与厚度 | 干密度 $\rho$ | 比热容 $c_p$ | 干导热系数 $\lambda_1$ | 法向网格层数 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `Hamstad5Brick` | `leeward` 与 `windward` `0.09 m` | `1,600 kg/m³` | `1,000 J/(kg K)` | `0.682 W/(m K)` | `10` |
| `Hamstad5Brick` | `street` 上层 `0.10 m` | `1,600 kg/m³` | `1,000 J/(kg K)` | `0.682 W/(m K)` | `10` |
| `Soil` | `street` 下层 `1.90 m` | `1,150 kg/m³` | `650 J/(kg K)` | `1.500 W/(m K)` | `12` |

### 1.2 流体、辐射与多孔固体耦合方程

在流体域 `air` 中，`bfUrbanHAM` 在每个逐时宏观步内求解稳态可压缩浮力 RANS 质量、动量、显焓 $h$、比湿 $w$ 与标准 $k\text{-}\varepsilon$ 湍流方程。热物性采用 `incompressiblePerfectGas`，参考压力 $p _ {\text{ref}} = 10^5\text{ Pa}$。

入口施加风向 `270°` 正西风对数律剖面，参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处风速 $U _ {\text{ref}} = 5.0\text{ m/s}$，粗糙长度 $z_0 = 0.03\text{ m}$。入口气温与比湿随苏黎世夏季 `24` 小时参考气象序列逐时更新。

长波辐射采用基于视角系数的灰体漫辐射模型 `viewFactorSky`，求解空气域全部边界面净长波辐射通量 $q_r$。短波辐射采用 `directAndDiffuse` 模型，结合太阳光线追踪预计算的直射与天空散射视角系数，求解表面吸收短波通量 $q_s$。

在三块多孔固体域内，求解器以毛细压力 $p_c$ 与固体温度 $T_s$ 为主变量，在自适应固体时间步下推进非稳态耦合传热传湿方程（Janssen 等，2007；Kubilay 等，2018）。

$$\frac{\partial w_s}{\partial p_c}\frac{\partial p_c}{\partial t} = \nabla \cdot \left[\left(K_l + \delta_v \frac{p_v}{\rho_l R_v T_s}\right)\nabla p_c + \delta_v \frac{p_v}{\rho_l R_v T_s^2}\left(\rho_l L_v - p_c\right)\nabla T_s\right]$$

$$\left(\rho c_p + c_l w_s\right)\frac{\partial T_s}{\partial t} = \nabla \cdot \left(\lambda(w_s)\nabla T_s\right) + \nabla \cdot \left[L_v \delta_v \nabla p_v + c_l T_s K_l \nabla p_c\right]$$

流固共轭界面含 `air_to_street`、`air_to_leeward` 与 `air_to_windward`。温度边界采用 `CFDHAMfluidTemperatureCoupledMixed` 与 `CFDHAMsolidTemperatureCoupledMixed`，平衡对流、辐射与导热。

无降水无蒸腾条件下，湿边界采用 `CFDHAMfluidMoistureCoupledImpermeable` 与 `CFDHAMsolidMoistureCoupledImpermeable`，保持界面水汽通量连续。

$$-\lambda(w_s)\frac{\partial T_s}{\partial n}\bigg|_{\text{wall}} = h_c \left(T_{\text{air}} - T_s\right) + q_r + q_s$$

## 2. 原生街谷参数化建模

在米制单位 Rhino 8 文档中打开 [`02_streetCanyon_CFDHAM.gh`](../examples/grasshopper/umcf_tutorials/02_streetCanyon_CFDHAM.gh) 后，写出与运行开关默认设为 `False`。第一阶段构建两栋参数化街谷建筑、背景网格包络与标准 `BF Model`，无需手工绘制薄壳砖墙或地下土壤实体。

![街谷参数化建筑、空气网格包络与标准模型装配 Grasshopper 局部画布](assets/umcf-tutorial-02-streetcanyon-cfdham/gh_snippet_01_canyon_rooms_and_model.png)

左上支路中，滑动条 `Roof (m)` 默认 `10.0`，范围 `6.0` 至 `20.0`，驱动两个 `Construct Domain` 的垂向区间。上方名为 `Building West` 的 `Domain Box` 结合 $X \in [50, 60]$ 与 $Y \in [100, 150]$ 生成西楼，经 `BF Room` 命名为 `bldg_west`。

下方名为 `Building East` 的 `Domain Box` 结合 $X \in [70, 80]$ 与 $Y \in [100, 150]$ 生成东楼，命名为 `bldg_east`。调整 `Roof (m)` 可联动更新建筑高度、砖墙高度与 `Zref`。两枚输出经名为 `Canyon Rooms` 的 `Merge` 合并拍平，接入 `BF Model.rooms_`。

左下支路的两枚 `Construct Point` 定义角点 `(0, 0, 0)` 与 `(230, 250, 60)`，连入名为 `Air Domain Mesh` 的 `BF BlockMesh Settings`。面板设 `_cell_size_ = 5.0`，输出 `block_mesh` 接入 `BF Model.mesh_settings_`。模型设 `_study_type_ = umcf` 与 `_name_ = 02_streetCanyon_CFDHAM`。

在 `bfUrbanHAM` 街谷教程模式下，`BF BlockMesh Settings` 仅用于向写出器传递空气计算域外包络坐标。空气网格写出器直接采用面向街谷分块的预设单元数 `nx/ny/nz` 与壁面渐变比（如上游 `0.12`、建筑与街谷双向 `2.5` 与 `0.4` 以及下游与高空拉伸的 `8.0`，用于向建筑壁面与地面逐级加密至近壁小尺度首层），画布上传入的 `_cell_size_ = 5.0` 会被这套预设分块参数覆盖，调节网格疏密须通过 `BF UMCF Properties` 上的 `fine_grid_` 开关在标准与加密两套预设之间切换。

### 2.1 四区域轴测与纵剖拓扑对照

以下两张无头矢量图分别导出三维轴测构型与过街谷中轴 $y = 125.0\text{ m}$ 的 `XZ` 纵剖耦合拓扑，标明各区域包络与后处理采样范围。

![四区域街谷空气域、多孔固体与纵剖采样框三维轴测图](assets/umcf-tutorial-02-streetcanyon-cfdham/geom_bc_iso.svg)

![街谷中轴纵剖面四区域热湿耦合与双层地基结构示意图](assets/umcf-tutorial-02-streetcanyon-cfdham/geom_section_xz.svg)

空气域西侧接收 `270°`、`5.0 m/s` 对数律风场，东侧为定压出流。红色 `leeward` 与 `windward` 为 `0.09 m` 砖墙，背面锚定 `20.0 °C` 室内热边界。

橙褐色双层结构为 $z \in [-2.0, 0.0]\text{ m}$ 的 `street` 固体区，上层 `0.10 m` 烧结砖，下层 `1.90 m` 土壤。蓝色线框标示 $y = 125.0\text{ m}$ 处的 `70` 乘 `25` 采样平面，覆盖 $x \in [30, 100]\text{ m}$、 $z \in [0, 25]\text{ m}$。

## 3. 指定墙体与路面构造和逐时气象

与[街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md) 相比，本案例在几何与气象之上新增一枚 `BF HAM Set` 组件，即可完成多区域热湿构造绑定。

![街谷多孔构造集与逐时气象强迫 Grasshopper 局部画布](assets/umcf-tutorial-02-streetcanyon-cfdham/gh_snippet_02_ham_set_and_weather.png)

左侧昵称为 `StreetCanyon` 的 `BF HAM Set` 留空 `objs_` 端口，输出模型级 `ham_set`。面板 `_preset_` 设为 `StreetCanyon`，自动装配 `0.09 m` 单层 `Hamstad5Brick` 墙体与 `0.10 m` `Hamstad5Brick` 加 `1.90 m` `Soil` 双层街道构造。

两枚面板将 `wall_albedo_` 与 `ground_albedo_` 均设为 `0.4`。滑动条 `Indoor T (C)` 将 `indoor_temp_` 设为 `20.0`，可调范围 `16.0` 至 `28.0 °C`。当需要自定义层厚或材料时，可将 `BF HAM Material` 连入 `wall_mats_` 或 `ground_mats_` 端口覆写预设。

右侧 `BF UMCF Weather` 留空 `epw_file_` 端口，启用内置苏黎世夏季 `24` 小时参考气象序列。序列含逐时气温 `Tambient`、比湿 `wambient`、法向直射辐照度 `IDN`、水平散射辐照度 `Idif` 与太阳位置矢量 `sunPosVector`。三枚滑块将 `_wind_speed_` 设为 `5.0`、`_wind_dir_` 设为 `270`、`temp_offset_` 设为 `0.0`。

在参考日第 `1` 小时区间 `00:00` 至 `01:00`，即 `t = 0` 至 `3600 s`，入口气温由 `13.41 °C` 降至 `12.62 °C`，对应 `286.56 K` 至 `285.77 K`。入口比湿由 `0.007612 kg/kg` 降至 `0.007448 kg/kg`。夜间直射与散射辐照度均为 `0 W/m²`。

> [!NOTE]
> 在苏黎世夏季参考气象表中，太阳直射辐照度自 `05:00` 起升至 `39.6 W/m²`，并于正午 `12:00` 达到 `868.2 W/m²`。第 `1` 小时求解时段处于纯夜间，短波项为零。

## 4. 空气与固体区域的网格和求解顺序

第三阶段由 `BF UMCF Properties` 汇聚模型、气象与构造集并路由至 `bfUrbanHAM`，经 `BF Run UMCF` 执行四区域建网、辐射预计算与耦合求解，再由 `BF Check Mesh` 核查空气域网格质量。

![多区域属性设置、求解启动与空气网格质检 Grasshopper 局部画布](assets/umcf-tutorial-02-streetcanyon-cfdham/gh_snippet_03_umcf_props_and_run.png)

左端 `BF UMCF Properties` 依次接收 `_model`、迭代滑块 `Air Iterations = 1000` 接入 `_end_time_`、`weather_` 与 `ham_set_`。

下方控件设 `_solver_ = bfUrbanHAM`、`_hours_ = 1`、`_max_step_ = 30` 与 `fine_grid_ = False`。组件据此开启多区域标志，并按两栋 `BF Room` 坐标派生 `street`、`leeward` 与 `windward` 三块固体域。

空气域采用粗糙壁面的 `KEpsilon`，`nut_max_coeff_` 输入 `1e6`。`air_scheme_` 选 `standard_second_order`，焓的松弛因子取 `0.72`。将 `humidity_reference_` 设为 `auto` 后，求解器以每小时的入口比湿为基准求解比湿差，热湿耦合和写盘使用实际比湿。

右端 `BF Run UMCF` 接收上游 `model`，由 `Write Case` 与 `Run UMCF` 分别控制 `_write` 与 `run_`。`run_` 需配合 `_write = True` 使用并支持三态控制，取 `0` 或 `False` 仅写出算例目录而不执行求解，取 `1` 或 `True` 写盘并启动带实时残差监控窗口的求解进程，取 `2` 则写盘并在静默后台运行（无终端窗口，适合批处理）。求解后 `case_dir` 接入 `BF Check Mesh`，配合 `region_ = air` 与 `Check Mesh` 开关审计正交性与扭曲度。

### 4.1 四区域结构化网格与共轭界面

开关置为 `True` 后，底层依次完成 `air` 域 `28` 块结构化 `blockMesh` 与 `buildings` 补丁合并、三块固体域 `blockMesh` 与 `topoSet` 材料分区、静水压初始化及辐射预计算。下图为 ParaView 无头管线在 $y = 125.0\text{ m}$ 纵剖面导出的全计算域与街谷局部放大网格。

![过街谷中轴面的空气与地基多区域 XZ 纵剖结构化网格 ParaView 无头渲染图](assets/umcf-tutorial-02-streetcanyon-cfdham/mesh_full.png)

![街谷底部双层铺装土壤与两侧砖墙法向加密局部放大网格 ParaView 无头渲染图](assets/umcf-tutorial-02-streetcanyon-cfdham/mesh_zoom.png)

空气域在街谷内部 $x \in [60, 70]\text{ m}$、 $z \in [0, 10]\text{ m}$ 及两楼周边双向加密，向远场出口与顶部拉伸。放大图中，空气边界层在 $z = 0\text{ m}$ 衔接 `street` 双层地基。

上层 `0.10 m` 砖层分 `10` 层薄网格，下层 `1.90 m` 土壤分 `12` 层由浅向深拉伸。在 $x = 60.0\text{ m}$ 与 $x = 70.0\text{ m}$ 处，`0.09 m` 砖墙 `leeward` 与 `windward` 各沿壁厚分 `10` 层加密。

全部四个区域运行 `checkMesh` 后均为纯正交六面体单元，非正交角为 `0°`，最大扭曲度低于 $2 \times 10^{-13}$，零警告通过。详细指标及共轭界面面数汇总如下两表。

| 区域名称 | 六面体单元数 | 总面数（内部面） | 最大非正交角 | 最大扭曲度 | 最大长宽比 | 区域总体积 | 质检结果 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `air` | `62,032` | `192,688`（`179,504`） | `0°` | `1.65e-13` | `66.81` | `3.44e+06 m³` | 通过 |
| `street` | `7,040` | `22,364`（`19,876`） | `0°` | `9.09e-14` | `291.49` | `1,000 m³` | 通过 |
| `leeward` | `3,200` | `10,340`（`8,860`） | `0°` | `7.28e-14` | `390.37` | `45 m³` | 通过 |
| `windward` | `3,200` | `10,340`（`8,860`） | `0°` | `9.09e-14` | `390.37` | `45 m³` | 通过 |

| 空气侧补丁 | 空气侧面数 | 对接固体区补丁 | 固体侧面数 | 耦合边界类型 |
| :--- | :---: | :--- | :---: | :---: |
| `air_to_street` | `308` | `street_to_air` | `320` | `mappedWall` |
| `air_to_leeward` | `308` | `leeward_to_air` | `320` | `mappedWall` |
| `air_to_windward` | `308` | `windward_to_air` | `320` | `mappedWall` |

空气侧每块街谷内表面由 `14` 乘 `22` 构成 `308` 个耦合面元，固体侧由 `10` 乘 `32` 构成 `320` 个耦合面元。双方几何共面且 `offset (0 0 0)`，通过 `mappedWall` 执行守恒插值。固体区较高的最大长宽比源于 `0.09 m` 砖墙与 `0.10 m` 砖层在法向加密至毫米级，首层半厚约 `2.0 mm` 至 `2.7 mm`，而展向单元宽约 `1.56 m`。

### 4.2 辐射预计算与逐时收敛诊断

建网后管线执行三步辐射预处理。`faceAgglomerate -region air` 读取 `system/air/viewFactorsDict` 中为各补丁设定的自动面聚合上限 `nFacesInCoarsestLevel` 与特征角 `featureAngle = 10°`（远场补丁 `inlet`、`outlet`、`side1`、`side2` 上限各为 `10`，`buildings` 上限为 `100`，`top`、`ground` 及三处耦合界面上限各为 `50`），聚并空气域全部 `10` 个补丁。

在此聚合结果基础上，`viewFactorsGen -region air` 对覆盖全部 `10` 个补丁的 `269` 个长波粗化面元求解长波视角系数矩阵与天空视角系数。`solarRayTracingGen -region air` 仅针对 `ground`、`air_to_street`、`air_to_windward`、`air_to_leeward` 与 `buildings` 五个受照实体补丁自动聚合出的 `200` 个短波粗化面元，沿气象时序表 `constant/sunPosVector` 给出的 `25` 个逐时太阳矢量（对应苏黎世夏季 `24` 小时周期中 `00:00` 至 `24:00` 共 `25` 个整点时段）执行光线追踪，写出 `sunViewCoeff` 与 `skyViewCoeff`。

当前画布首小时在第 303 步满足[原热湿耦合街谷的空气域判据](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/streetCanyon_CFDHAM/system/air/fvSolution)。修正压力初始残差为 `6.80e-5`，低于 `1e-3`。其余空气方程均低于 `1e-4`，其中湍动能为 `9.81e-5`。比湿在首小时保持均匀，比湿差残差为零。用原始比湿方程核对，所有单元的绝对不平衡量之和与入口水汽流量之比为 `2.48e-14`。将模拟时长延长至 3 小时后，第 2 和第 3 小时分别迭代 196 和 183 次。

下表与切片记录原演示结果。该次主求解全流程耗时 `58.97 s`，其中 `bfUrbanHAM` 求解器 CPU 时间 `28.56 s`，墙钟时间 `34 s`。空气域完成 `120` 步稳态 SIMPLE 迭代，各控制方程初始残差列于下表。

| 空气域变量 | 第 1 步残差 | 第 60 步残差 | 第 120 步残差 |
| :--- | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `1.87e-03` | `1.26e-03` |
| $U_y$ | `1.00e+00` | `1.02e-02` | `7.64e-03` |
| $U_z$ | `1.00e+00` | `1.40e-02` | `1.11e-02` |
| $p _ {\text{rgh}}$ | `9.28e-01` | `2.89e-02` | `1.49e-02` |
| $h$ | `2.57e-02` | `8.48e-03` | `3.89e-03` |
| $w$ | `1.00e+00` | `1.35e-02` | `1.39e-02` |
| $k$ | `1.00e+00` | `1.39e-02` | `1.97e-03` |
| $\varepsilon$ | `9.65e-01` | `1.73e-03` | `6.59e-04` |

第 `120` 步空气域局部连续性误差为 `2.71e-07`，全局瞬时误差为 `1.58e-08`。对 `3600/air/phi` 积分校核，入口 `inlet` 共 `1,104` 个面，质量流量 `-103,720.68 kg/s`。出口 `outlet` 共 `1,104` 个面，质量流量 `+103,720.74 kg/s`。净质量不平衡 `+0.053 kg/s`，相对误差 `5.1e-07`，其余壁面与滑移面通量为零。

空气域稳态步完成后，三块固体域由 `t = 0 s` 推进至 `3600 s`。各域以 `dt = 6.0 s` 起步增至 `maxDeltaT = 30.0 s`，共 `125` 子步抵达终点，末步 `25.21 s`。

每子步经 `2` 次 Picard 内迭代将 $p_c$ 与 $T_s$ 最终残差降至 $10^{-11}$ 至 $10^{-15}$ 量级，累计水分守恒误差均小于 $1.1 \times 10^{-6}$。

读记录时要分开空气迭代与固体子步。固体残差描述当前子步内温度和毛细压力方程的求解情况。空气域在第 `120` 步的 `U_z` 与 `p_rgh` 初始残差仍分别为 `1.11e-02` 和 `1.49e-02`。若优先检查气流对壁面的换热，应先增加空气迭代次数，保持固体最大步长不变。

## 5. 在空气区读取逐时纵剖面

第四阶段采用解耦后置采样架构，支持在不重新求解流体与固体的情况下平移切面 `Slice Y (m)`、切换物理场或调整色标范围。

![解耦纵剖采样网格、多时间步探针序列与 Ladybug 预览 Grasshopper 局部画布](assets/umcf-tutorial-02-streetcanyon-cfdham/gh_snippet_04_post_probe_and_preview.png)

上排名为 `Slice Origin` 的 `Construct Point` 由 `X = 30`、滑块 `Slice Y (m) = 125.0` 与 `Z = 0` 定义原点，滑块范围 `100.0` 至 `150.0`。经 `XZ Plane`、`Rectangle` 的 `0 To 70` 与 `0 To 25`、`Boundary Surfaces` 及 `Mesh Surface` 离散为 `1,750` 个 `1.0 m` 采样面元，分段数 `U = 70`、`V = 25`。

下排将 `Probe Mesh` 连入 `BF Post Probe Grid` 的 `_geo` 端口，命名 `_name_ = section`，面板 `_fields_` 指定 `U`、`T`、`w`。`BF Probe Series` 汇入上游 `case_dir` 与 `probe_cloud`，设置 `region_ = air`。开启 `Run Probe` 后针对全部写出小时执行独立 `foamPostProcess` 采样。

输出列表 `results` 经 `List Item` 与 `Hour Index` 选第 `0` 帧 `t = 3600 s`，送入 `BF Load Probe Result`。下拉列表 `Field` 切换 `Velocity (U)`、`Air Temp (T)` 与 `Humidity (w)`，面板 `color_mode_ = 1` 启用连续平滑着色。`color_mode_` 共支持四种模式，依次为 `0` 单元常色、`1` 连续平滑、`2` 格心点与 `3` 邻域平滑。

下方 `LB Color Range` 索引 `0` 与 `LB Legend Parameters` 提供图例，经 `LB Preview VisualizationSet` 完成视口渲染。

## 6. 空气流场与多孔固体热湿响应

### 6.1 空气纵剖流场与纯空气基线对照

以下三张云图对齐画布 `LB Color Range 0` 色带与 `color_mode = 1` 连续插值，经无头管线在 $y = 125.0\text{ m}$ 纵剖面导出。`1,750` 个采样点中有 `1,550` 个有效流体点，两栋建筑内部的 `200` 个点自动置空并叠绘建筑轮廓与红色耦合面。

![街谷中轴纵剖面空气速度幅值与二维矢量分布图](assets/umcf-tutorial-02-streetcanyon-cfdham/field_U.svg)

![街谷中轴纵剖面空气温度分布图](assets/umcf-tutorial-02-streetcanyon-cfdham/field_T.svg)

![街谷中轴纵剖面空气水汽比湿分布图](assets/umcf-tutorial-02-streetcanyon-cfdham/field_w.svg)

`t = 3600 s` 切片内各空间功能区的统计结果列于下表。

| 纵剖空间区域（有效点数） | 平均 $\lvert\mathbf{U}\rvert$ | 最大 $\lvert\mathbf{U}\rvert$ | 平均 $U_x$ | 平均 $T$ | 最高 $T$ | 平均 $w$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 全切片（`1,550`） | `3.413 m/s` | `6.261 m/s` | `+2.895 m/s` | `13.54 °C` | `25.03 °C` | `0.007448 kg/kg` |
| 迎风前区 $x < 50,\thinspace z < 10$（`200`） | `2.346 m/s` | `4.478 m/s` | `+2.185 m/s` | `13.14 °C` | `22.05 °C` | `0.007448 kg/kg` |
| 街谷内部 $60 < x < 70,\thinspace z < 10$（`100`） | `1.844 m/s` | `2.746 m/s` | `+0.554 m/s` | `14.49 °C` | `16.10 °C` | `0.007448 kg/kg` |
| 街谷行人带 $z \le 2\text{ m}$（`20`） | `0.665 m/s` | `1.107 m/s` | `+0.186 m/s` | `15.02 °C` | `16.10 °C` | `0.007448 kg/kg` |
| 屋顶剪切层 $10 \le z \le 14$（`120`） | `1.882 m/s` | `5.801 m/s` | `+1.279 m/s` | `15.25 °C` | `22.69 °C` | `0.007448 kg/kg` |
| 东楼近尾流 $x > 80,\thinspace z < 10$（`200`） | `1.164 m/s` | `2.178 m/s` | `-0.951 m/s` | `14.77 °C` | `25.03 °C` | `0.007448 kg/kg` |

在 `field_U.svg` 中，西风在 $z > 15\text{ m}$ 处抬升至 `6.261 m/s`，越过西楼屋顶形成剪切层。来流 `12.62 °C` 与初始壁温 `26.85 °C` 形成 `14.23 K` 温差，激发向上浮力抽吸，街谷平均 $U_z = +1.716\text{ m/s}$。

行人高度 $z \le 2\text{ m}$ 风速降至均值 `0.665 m/s`，最低 `0.267 m/s`。东楼下游近尾流形成负向回流腔，平均 $U_x = -0.951\text{ m/s}$。

在 `field_T.svg` 中，暖壁面、屋顶与街谷底部形成热边界层。东楼背风侧近尾流风速低、换气慢，出现全切片最高气温 `25.03 °C`。街谷内部均温较来流 `12.62 °C` 升至 `14.49 °C`，行人带升至 `15.02 °C`，最高 `16.10 °C`。

与纯空气算例比较时，有两个初看容易混淆的现象。首小时的空气温度剖面很接近，水汽剖面却已经不同。先从边界条件看水汽，再按求解顺序看温度。

纯空气算例将壁面水汽含量固定在 `0.008 kg/kg`，空气切片的读数从 `0.007448` 到 `0.007926 kg/kg`。本例将耦合面设为 `CFDHAMfluidMoistureCoupledImpermeable`，其余外立面为 `zeroGradient`。没有降雨和蒸腾时，空气中的 `w` 保持在来流值 `0.007448 kg/kg`。固体内部仍可发生水分迁移。

温度变化要按小时内的计算顺序来读。第一个小时开始时，`bfUrbanHAM` 先用 `26.85 °C` 的固体初始表温求解空气与辐射，再固定这一轮的换热系数和辐射通量，推进固体热湿方程至 `3600 s`。于是首帧空气切片仍接近固定壁温算例，固体表层却已降温约 `8 K`。

要观察这次降温对空气的反馈，将 `Hours` 至少设为 `2`，再从 `times` 中确认 `3600 s` 与 `7200 s` 两帧。比较第二小时的空气剖面时，还需核对该小时的来流温度，避免把气象变化也算作墙体冷却的作用。

### 6.2 长波辐射遮蔽与固体内部热湿剖面

在 `t = 3600 s` 夜间 `01:00` 时刻，短波通量 $q_s = 0\text{ W/m}^2$。空旷外围地面 `ground` 平均净长波散热通量为 `-73.48 W/m²`，范围 `-83.08` 至 `-48.55 W/m²`。街谷路面 `air_to_street` 受两侧 `10 m` 建筑遮挡，平均净长波散热降至 `-44.27 W/m²`，范围 `-64.52` 至 `-23.39 W/m²`。

两侧临街砖墙因相互辐射交换与视角遮蔽，`air_to_leeward` 平均净长波散热为 `-35.50 W/m²`，`air_to_windward` 为 `-39.73 W/m²`。直接朝向夜空且保持定温的 `buildings` 补丁平均长波散热达 `-129.83 W/m²`。

下图展示三块多孔固体域在 $y = 125.0\text{ m}$ 截面的真实单元温度分布，色标统一取 `16.0 °C` 至 `27.0 °C`。

![三块多孔固体区域街谷中轴截面内部温度分布图](assets/umcf-tutorial-02-streetcanyon-cfdham/field_solid_T.svg)

三块多孔固体域在 `t = 3600 s` 的温度 $T_s$、毛细压力 $p_c$ 与体积含湿量 $w_s$ 统计列于下表。

| 多孔固体区域 | 耦合表面 $T_s$ 均值（范围） | 背面或深层 $T_s$ 均值 | 全域内部 $T_s$ 均值 | 表面 $p_c$ 均值 | 内部 $w_s$ 范围 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `street` | `18.74 °C`（`16.34` 至 `21.43 °C`） | `26.85 °C`（`z = -2.0 m`） | `25.33 °C` | `-1.014e+07 Pa` | `7.81` 至 `32.36 kg/m³` |
| `leeward` | `18.36 °C`（`16.81` 至 `21.06 °C`） | `25.37 °C`（室内面） | `22.84 °C` | `-1.014e+07 Pa` | `7.81` 至 `7.86 kg/m³` |
| `windward` | `18.49 °C`（`15.74` 至 `20.54 °C`） | `25.41 °C`（室内面） | `22.92 °C` | `-1.014e+07 Pa` | `7.81` 至 `7.86 kg/m³` |

在 `street` 地基中心 $x = 64.5\text{ m}$、 $y = 124.2\text{ m}$ 沿深度方向，首层砖体中心 $z = -0.0027\text{ m}$ 冷却至 `20.58 °C`，`0.10 m` 砖层底部 $z = -0.097\text{ m}$ 回升至 `26.47 °C`。

进入土壤后，降温波在 $z = -0.175\text{ m}$ 衰减至 `26.80 °C`， $z = -0.364\text{ m}$ 以下直至 `-2.00 m` 保持 `26.85 °C`。该剖面对应 `1` 小时约 `0.25 m` 至 `0.35 m` 的热渗透深度。

在砖层与土壤交界面 $z = -0.10\text{ m}$ 两侧，毛细压力保持连续，由 `-1.0019e+07 Pa` 过渡至 `-1.0002e+07 Pa`。由于两种材料孔隙分布不同，体积含湿量 $w_s$ 由 `Hamstad5Brick` 的 `7.86 kg/m³` 阶跃至 `Soil` 的 `32.36 kg/m³`。

在材料界面上，比对 $p_c$ 和 $w_s$ 会得到不同的印象。前者描述水分迁移的驱动力，后者由每种材料各自的持湿曲线换算。同一毛细压力下，砖与土壤可以储存不同质量的水。检查界面时，先定位材料发生变化的深度，再看毛细压力与水分通量是否合理。

在两侧 `0.09 m` 砖墙中，冷却波在 `1` 小时内贯穿整面墙厚。中轴高度 $z = 4.5\text{ m}$ 处，`leeward` 临街首单元 $x = 59.998\text{ m}$ 降至 `20.11 °C`，室内末单元 $x = 59.912\text{ m}$ 降至 `25.65 °C`，跨墙温差 `5.54 K`。`windward` 临街首单元 $x = 70.002\text{ m}$ 降至 `20.39 °C`，室内侧降至 `25.70 °C`。

沿高度方向，墙体上部 $z = 6\text{ m}$ 至 `10 m` 暴露在剪切气流与更大天空视角下，散热强于底部。

`windward` 墙面上缘临街表温最低 `15.74 °C`，`leeward` 最低 `16.81 °C`，在 `field_solid_T.svg` 上部呈现低温带。降温诱发热湿迁移，近界面毛细压力由 `-1.000e+07 Pa` 降至 `-1.016e+07 Pa`，砖表层含湿量回落至 `7.81 kg/m³`。

> [!NOTE]
> 默认 `Hours (1-24) = 1` 仅运行午夜首小时以验证多区域管线。将时长调升至 `12` 或 `24` 小时并结合逐帧 `Hour Index` 后，可观测日出后的短波辐射加热与热滞后过程，详见[街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)。

## 参考文献

- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).
- Janssen, H., Blocken, B., & Carmeliet, J. (2007). *Conservative modelling of the moisture and heat transfer in building components under atmospheric excitation*. International Journal of Heat and Mass Transfer, 50(5–6), 1128–1140. DOI: [`10.1016/j.ijheatmasstransfer.2006.06.048`](https://doi.org/10.1016/j.ijheatmasstransfer.2006.06.048).
- Oke, T. R. (1988). *Street design and urban canopy layer climate*. Energy and Buildings, 11(1–3), 103–113. DOI: [`10.1016/0378-7788(88)90026-6`](https://doi.org/10.1016/0378-7788(88)90026-6).

## 相关页面

- [街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md)
- [街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)
- [多区域空气土壤共轭传热](Case-UMCF-04-MultiRegion-CHT.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 建筑群风环境与双层 HAM 耦合模拟

从规则街谷转向建筑群，最先需要处理的是不同尺度的几何。空气网格要绕过高层转角，穿过狭窄通道。墙体和地面却需要沿表面法向分出厘米级的材料层。若能让两套网格在表面上逐面配对，就可以分别控制街区绕流和材料内部的计算尺度。

本例在 Grasshopper 中读取街区表面网格，先用 `snappyHexMesh` 划分空气域，再通过 `BF HAM Set` 与 `BF HAM Material` 指定墙体和地面构造。求解后沿两条方向读结果。水平切片用来定位角部强风和背风回流，沿表面法向的剖面则用来追踪夜间降温进入了哪一层材料。

本文对应仓库中的 Grasshopper 案例 [`examples/grasshopper/umcf_tutorials/05_windAroundBuildings_CFDHAM.gh`](../examples/grasshopper/umcf_tutorials/05_windAroundBuildings_CFDHAM.gh)，复刻自 `urbanMicroclimateFoam-tutorials` 中的 `windAroundBuildings_CFDHAM`。

下面使用首小时的结果。此时没有太阳短波输入，地面与建筑表面采用隔湿边界。行人高度的水汽场可作为[下一篇加入树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md)时的参照。

本案例承接[街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md) 并延伸至[建筑群局部 HAM 与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md)，风环境几何特征也可与[高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md) 对照。

## 1. 建筑群构型与耦合控制方程

### 1.1 三维街区几何与计算域

算例模拟包含 `25` 栋三维建筑的城市街区在夜间晴空西风下的流固热湿耦合过程。建筑表面由 `buildings_refined.stl` 定义，含 `20,586` 个三角面与 `10,680` 个顶点，分布于 $x \in [8.19, 237.28]\text{ m}$、 $y \in [18.60, 158.66]\text{ m}$，东西跨度 `229.1 m`，南北跨度 `140.1 m`。

街区包含低层裙房 `8.0` 至 `16.0 m`、中层板楼 `20.0` 至 `38.0 m` 及高层塔楼 `40.0` 至 `56.6 m`。最高塔楼位于 $x \in [61.7, 75.8]\text{ m}$、 $y \in [54.6, 73.1]\text{ m}$，高 $H _ {\max} = 56.6\text{ m}$。

西南角另有一栋旋转 `45°` 的 `54.0 m` 塔楼。地面 `ground_refined.stl` 位于 $z = 0.0\text{ m}$，含 `21,329` 个三角面与 `11,094` 个顶点。

空气计算域取 $x \in [-115, 365]\text{ m}$、 $y \in [-120, 300]\text{ m}$、 $z \in [0, 150]\text{ m}$，尺寸 `480 m` 乘 `420 m` 乘 `150 m`。西侧上游约 `123 m` 合 `2.2` 倍 $H _ {\max}$，东侧下游约 `128 m`，南北各约 `139 m`，域顶为 `2.65` 倍 $H _ {\max}$。东西及南北侧域边距约为 `2.2` 至 `2.5` 倍 $H _ {\max}$，域顶高度为 `2.65` 倍 $H _ {\max}$，小于 COST 732 常规建议的上游 `5H`、下游 `15H`、侧向 `5H` 及顶高 `5H` 至 `6H`。本案例沿用上游 `urbanMicroclimateFoam-tutorials` 中 `windAroundBuildings_CFDHAM` 的标准域尺寸以维持基准可比性。上游原始配置在域顶以下 `60 m` 设有高空阻尼混合层，而当前 Grasshopper 画布保留该计算域尺寸并将 `damping_` 留空以取消阻尼混合层，改为启用 `pressure_outlets_` 由逐时气象表给定四周与顶面远场温湿度。开展工程级建筑绕流评估时，仍应检验计算域边距对远场压降与尾流发展的影响。

### 1.2 边界条件与控制方程

西侧入口 `west` 位于 $x = -115\text{ m}$，施加风向 `270°` 正西风对数律大气边界层速度与标准 $k\text{-}\varepsilon$ 湍流剖面。参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处风速 $U _ {\text{ref}} = 5.0\text{ m/s}$，粗糙长度 $z_0 = 0.05\text{ m}$。

$$u(z) = \frac{u_\ast}{\kappa}\ln\left(\frac{z + z_0}{z_0}\right), \qquad u_\ast = \frac{\kappa U_{\text{ref}}}{\ln\left((Z_{\text{ref}} + z_0)/z_0\right)}, \qquad k = \frac{u_\ast^2}{\sqrt{C_\mu}}, \qquad \varepsilon(z) = \frac{u_\ast^3}{\kappa(z + z_0)}$$

`east`、`north` 和 `south` 的速度边界为 `pressureInletOutletVelocity`，修正压力保持 `101325 Pa`。四个侧面使用逐时温湿度表。顶面速度与比湿为 `slip`，温度按同一气象表更新。侧面的热湿条件与[上游温度边界](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/windAroundBuildings_CFDHAM/0/air/T)相符，速度入口仍由画布上的大气边界层参数确定。

地面 `ground` 施加含 $z_0 = 0.05\text{ m}$ 的 `nutkAtmRoughWallFunction`，建筑 `buildings` 施加 `nutkWallFunction`。

入口气温 `Tambient` 与比湿 `wambient` 由苏黎世夏季晴日 `24` 小时气象强迫序列驱动。 $t = 0\text{ s}$ 时气温为 `286.56 K` 合 `13.41 °C`，比湿 `0.007612 kg/kg`。至第 `1` 小时末 $t = 3600\text{ s}$，气温降至 `285.77 K` 合 `12.62 °C`，比湿降至 `0.007448 kg/kg`，夜间直射与散射辐射为零。空气域稳态可压缩流场在 `bfUrbanHAM` 中联立求解连续性、动量、显焓 $h$ 与比湿 $w$ 输运方程。显焓方程的有效热扩散系数 $\alpha_{\text{eff}} = \mu/\text{Pr} + \rho\nu_t/\text{Pr}_t$ 为动态热扩散率，量纲为 $[\text{kg}/(\text{m}\cdot\text{s})]$；比湿输运方程的动态水汽有效扩散率为 $\Gamma_{w,\text{eff}} = \rho(D_m + \nu_t/\text{Sc}_t)$，其中 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$、$\text{Sc}_t = 0.7$，量纲同样为 $[\text{kg}/(\text{m}\cdot\text{s})]$，保证扩散项分别与能量方程 $[\text{W/m}^3]$ 和水汽方程 $[\text{kg}/(\text{m}^3\cdot\text{s})]$ 严格量纲自洽。

两套多孔固体域 `buildings` 与 `ground` 初始温度均为 `300.0 K` 合 `26.85 °C`，初始毛细压强均为 $p_c = -1.0 \times 10^7\text{ Pa}$ 即 $-10\text{ MPa}$。按 Kelvin 方程 $\text{RH} = \exp\left(\frac{p_c}{\rho_l R_v T}\right)$ 在 $T = 300.0\text{ K}$、$\rho_l = 1000\text{ kg/m}^3$、$R_v = 461.5\text{ J/(kg}\cdot\text{K)}$ 下换算，该初始毛细压力对应约 `93%` 的温和潮湿孔隙初态。共轭界面通过 `CFDHAMsolidTemperatureCoupledMixed` 与 `CFDHAMfluidTemperatureCoupledMixed` 混合边界条件平衡对流换热、长波辐射净通量 $q_r$ 与短波太阳辐射通量 $q_s$。长波采用 `viewFactorSky` 模型，发射率 $\varepsilon = 0.9$；短波采用 `directAndDiffuse` 模型，反照率 $\alpha = 0.3$。

$$\left(c_s \rho_s + c_l w_s\right)\frac{\partial T_s}{\partial t} = \nabla \cdot \left(\lambda(w_s)\nabla T_s\right) + L_v \nabla \cdot \left(\delta_v \nabla p_v\right), \qquad \frac{\partial w_s}{\partial p_c}\frac{\partial p_c}{\partial t} = \nabla \cdot \left[\left(K_{\text{rel}} + K_v\right)\nabla p_c + K_{pt}\nabla T_s - K_{\text{rel}}\rho_l \mathbf{g}\right]$$

$$-\lambda_s \left.\frac{\partial T_s}{\partial n}\right|_{\Gamma} = h_c\left(T_{\text{air}} - T_s\right) + q_r + q_s$$

`buildings` 室内背面补丁 `interior` 通过 `CFDHAMsolidTemperatureTransferCoeffInterior` 与 $h _ {\text{in}} = 8.0\text{ W/(m}^2\cdot\text{K)}$ 连接 `22.0 °C` 室内空气，合 `295.15 K`。与[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md) 至[街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md) 中采用 `h_in = 0.405 W/(m² K)` 不同，此处 `8.0 W/(m² K)` 为常规室内表面综合对流辐射换热系数，对应内表面热阻 $R _ {\text{si}} = 0.125\text{ m}^2\cdot\text{K/W}$；原因在于本案例 `0.18 m` 双层复合墙体已在固体网格中显式包含 `0.08 m` `Hamstad5Insulation` 保温层，其导热热阻约 `2.35 m² K/W`，因此无须将保温热阻等效折合进 `h_in`。

`ground` 深 `2.0 m` 的底面 `bottom` 保持地温 `10.0 °C`，合 `283.15 K`。气固界面均采用不透湿边界 `CFDHAMfluidMoistureCoupledImpermeable` 与 `CFDHAMsolidMoistureCoupledImpermeable`。

## 2. 建筑群表面与 snappyHexMesh 设置

在米制单位 Rhino 8 文档打开 [`05_windAroundBuildings_CFDHAM.gh`](../examples/grasshopper/umcf_tutorials/05_windAroundBuildings_CFDHAM.gh) 后，全部写盘与运行开关默认设为 `False`。

第一阶段将原生 Rhino `Mesh` 转换为 `BF Face`，再与 `BF BlockMesh Settings`、`BF SnappyHexMesh Settings` 组装为标准 `BF Model`。

![建筑群原生网格、BF Face、SnappyHexMesh 背景与加密参数及 BF Model 装配 Grasshopper 局部画布](assets/umcf-tutorial-05-windaroundbuildings-cfdham/gh_snippet_01_district_meshes_and_model.png)

顶部支路将预载 `buildings_refined.stl` 的 `Buildings Mesh` 接入名为 `buildings` 的 `BF Face` 端口 `_geo`，设 `_name_ = buildings`、`_type_ = Building`。滑块 `Refinement = 2` 范围 `1` 至 `3`，连入 `_refine_min_`；开关 `Keep Mesh = True` 连入 `_as_mesh_` 保留原生三角网格。

中间支路将预载 `ground_refined.stl` 的 `Ground Mesh` 接入名为 `ground` 的 `BF Face`，设 `_name_ = ground`、`_type_ = Ground` 与 `Keep Ground Mesh = True`。两路输出经 `Merge` 组件 `District Faces` 合并后接入 `BF Model` 开启 `Flatten` 的 `faces_` 端口。

下方支路用两枚 `Construct Point` 定义风洞角点 `(-115, -120, 0)` 与 `(365, 300, 150)`，配合 `Cell Size (m) = 15.0` 范围 `8.0` 至 `25.0` 接入 `BF BlockMesh Settings`，确立 `32 × 28 × 10 = 8,960` 单元背景网格。

其 `block_mesh` 连入 `BF SnappyHexMesh Settings` 的 `block_mesh_` 端口，空气保留点 `LocationInMesh (1, 1, 1)` 接入 `loc_in_mesh_`。输出 `mesh_settings` 连入 `BF Model` 的 `mesh_settings_` 端口，设 `_study_type_ = umcf` 与 `_name_ = 05_windAroundBuildings_CFDHAM`。

### 2.1 三维边界构型与总平面对照

以下两张无头矢量图直接读取 `buildings_refined.stl` 与 `ground_refined.stl` 生成，展示三维轴测边界构型与建筑高度分级总平面。

![三维建筑群计算域、西风来流、高空阻尼层与行人采样面轴测图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/geom_bc_iso.svg)

![建筑群高度分级总平面、行人高度采样框与双层多孔固体构造对照图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/geom_site_plan.svg)

轴测图中西侧蓝框标示 `270°` 西风入口，紫框标示 `z = 90` 至 `150 m` 原阻尼层的位置，绿框标示 `z = 1.5 m` 行人采样区，覆盖 $x \in [0, 250]\text{ m}$、 $y \in [0, 180]\text{ m}$。

总平面图将 `25` 栋建筑分为高层 `40` 至 `56.6 m`、中层 `20` 至 `38 m` 与低层 `8` 至 `16 m`，并标示 `18 cm` 双层墙体与 `2.0 m` 双层地基。

## 3. 双层多孔材料、HAM Set 与逐时气象

本案例通过 `BF HAM Material` 与 `BF HAM Set` 实现无重复几何连线的双层多孔构造配置，并同步设置逐时气象边界。

![双层 BF HAM Material、BF HAM Set（UrbanDistrict 预设）与 BF UMCF Weather Grasshopper 局部画布](assets/umcf-tutorial-05-windaroundbuildings-cfdham/gh_snippet_02_dual_layer_ham_set.png)

上方第一枚名为 `Bldg Layer1 (Brick)` 的 `BF HAM Material` 定义外层砖体，`_name = buildings_layer1`，模型 `Hamstad5Brick`， $\rho = 1600\text{ kg/m}^3$、 $c_p = 1000\text{ J/(kg}\cdot\text{K)}$、 $\lambda_1 = 0.682\text{ W/(m}\cdot\text{K)}$，厚 `0.10 m`，层数 `10`，膨胀比 `1.2`。膨胀比 `1.2` 使挤出层厚由暴露于室外空气的外表面向墙体内侧按几何级数拉宽，以较薄的外侧首层解析外表面昼夜剧烈的温度与毛细压力梯度，同时控制固体总单元数；内层保温材料热扩散较缓，故取均匀膨胀比 `1.0`。

第二枚名为 `Bldg Layer2 (Insul)` 的 `BF HAM Material` 定义内层保温，`_name = buildings_layer2`，模型 `Hamstad5Insulation`， $\rho = 73.9\text{ kg/m}^3$、 $c_p = 1000\text{ J/(kg}\cdot\text{K)}$、 $\lambda_1 = 0.034\text{ W/(m}\cdot\text{K)}$，厚 `0.08 m`，层数 `4`，膨胀比 `1.0`。

两层经 `Merge` 组件 `Wall Layers` 按由外向内顺序接入名为 `District HAM Set` 的 `BF HAM Set` 端口 `wall_mats_`。预设 `_preset_` 设为 `UrbanDistrict`，滑块 `Indoor T (C) = 22.0` 范围 `16.0` 至 `28.0 °C` 接入 `indoor_temp_`。

> [!NOTE]
> `BF HAM Set` 实现模型级默认构造绑定与分层优先级解析。写出器解析每个表面的有效构造时，按显式 `BF HAM Region` 区域覆写、面级 `Face` 构造、房间或体块级 `Room` 构造集、模型级 `BF HAM Set` 四级顺序回落，并在 `roof_construction` 留空时令屋顶自动继承墙体构造。本例未设置局部覆写，所有 `Building` 表面共享同一双层砖墙加保温构造签名，自动归并为单一 `buildings` 固体区，而 `Ground` 表面自动继承 `UrbanDistrict` 预设的 `0.10 m HamstadConcrete` 加 `1.90 m Soil` 派生 `ground` 固体区；若局部建筑或特定补丁绑定了不同构造，写出器会自动按构造签名分组派生独立固体薄壳区。

下方 `BF UMCF Weather` 设 `Wind (m/s) = 5.0`、`Wind Dir (deg) = 270` 与 `Temp Offset (K) = 0.0`。`epw_file_` 悬空时默认调用苏黎世夏季晴日 `24` 小时气象序列。

## 4. 空气贴体网格与固体分层网格

第三阶段由 `BF UMCF Properties` 汇总模型、气象与构造集，交由 `BF Run UMCF` 自动编排多区域建网、辐射预计算与求解，并衔接 `BF Check Mesh` 核查空气域网格。

![BF UMCF Properties 参数设置、BF Run UMCF 求解执行与 BF Check Mesh 核查 Grasshopper 局部画布](assets/umcf-tutorial-05-windaroundbuildings-cfdham/gh_snippet_03_umcf_props_and_run.png)

`BF UMCF Properties` 接收 `_model`、`weather_` 与 `ham_set_`。`_end_time_` 给每小时预留 `2000` 次空气迭代，`_solver_` 指定 `bfUrbanHAM`。默认 `_hours_ = 1` 对应 `3600 s`。

`_max_step_` 为 `100 s`。`damping_` 留空，开启 `pressure_outlets_` 并将 `humidity_reference_` 设为 `auto`。`BF Turbulence Model` 选择 `RealizableKE`，`nut_max_coeff_` 输入 `1e7`。`air_scheme_` 选 `robust_first_order`，动量与焓采用有界迎风格式。较强的数值扩散会影响近建筑尾流与局部峰值。

开关 `Fine Grid` 保持 `False`，启用快速网格档位。此时 `snappyHexMesh` 建筑加密上限取 `base_level + 1` 即 `(2, 3)` 级，固体每层名义挤出层数由写出器自动切半且每层下限保留 `2` 层，使建筑墙体由 `10 + 4 = 14` 层切半为 `5 + 2 = 7` 层、地面由 `6 + 14 = 20` 层切半为 `3 + 7 = 10` 层，在保留双层结构热阻与近表梯度分辨力的前提下将三区域总单元数控制在约 `42.3` 万以便交互式快速求解。开启 `True` 后则恢复完整 `14` 层与 `20` 层挤出及 `(2, 4)` 级高密贴体网格。

相较于前四篇规则街谷教程采用多块正交 `blockMesh` 分别剖分空气与长方体墙地块的建网架构，任意复杂建筑群面临多栋错落体块、旋转塔楼以及壁厚 `0.18 m` 与街区跨度 `480 m` 相差逾三个数量级的极端尺度比，难以用结构化六面体或全三维体网格直接剖分薄砖层。本案例采用非结构贴体网格与法向薄壳挤出解耦架构。下游 `BF Run UMCF` 的 `_write` 控制写盘，`run_` 需配合 `_write = True` 使用并支持三态控制，传入 `0` 或 `False` 仅写出算例目录而不求解，传入 `1` 或 `True` 写盘并启动带实时残差监控窗口的求解进程，传入 `2` 则写盘并在静默后台批处理运行。`Write Case` 与 `Run UMCF` 置为 `True` 后，底层依次调用 `blockMesh`、`surfaceFeatures` 与 `snappyHexMesh -overwrite` 生成六面体主导的非结构空气贴体网格。

随后针对 `buildings` 与 `ground` 各自执行两步 OpenFOAM `extrudeMesh` 法向薄壳挤出。第一层采用 `constructFrom surface` 模式，直接读取与空气域共享几何基底的 `constant/triSurface/buildings.stl` 与 `ground.stl`，通过 `flipNormals true` 与 `linearNormal` 沿表面外法向朝墙体内侧与地下精准挤出带几何膨胀比 `1.2` 的首层纯三棱柱薄壳；第二层采用 `constructFrom mesh` 模式，自第一层背面补丁 `otherSide` 继续沿同一法向挤出内层三棱柱薄壳，使双层材料柱在厚度方向严格一一对应共形堆叠，再由 `topoSet` 依据第二层增量集合 `addedCells_layer2` 精确划分外层与内层材质 `cellZone`。这种法向薄壳挤出架构彻底消除了在三维体网格中强行剖分厘米级砖层所引起的单元畸变，同时让空气域与固体域在重合几何表面上经 `createPatch` 与 `changeDictionary` 绑定容差 `matchTolerance` 为 `0.02` 的 `mappedWall` 耦合对，确保流固交界面每个面元上的对流、辐射与导热热湿通量守恒。最后依次执行 `hydrostatic air 101325 1.2 -9.81`、`faceAgglomerate`、`viewFactorsGen`、`solarRayTracingGen` 与 `bfUrbanHAM`。

### 4.1 三维贴体与双层挤出网格核查

以下两张 ParaView 无头平行投影图分别展示 $z = 1.5\text{ m}$ 水平贴体网格全貌，以及最高塔楼西立面 $y = 64.0\text{ m}$、 $x \in [53, 64]\text{ m}$、 $z \in [-2.0, 3.8]\text{ m}$ 的三区域 `XZ` 衔接特写。

![过行人高度的全计算域 SnappyHexMesh 贴体水平切片网格 ParaView 无头渲染图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/mesh_full.png)

![建筑立面与地面转角处 air 贴体网格、buildings 双层挤出薄壳与 ground 双层基层衔接特写 ParaView 无头渲染图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/mesh_zoom.png)

水平网格呈现三级加密过渡，外围风洞为 `15.0 m`，外扩 `refinementBox` 内为 Level 1 合 `7.5 m`，距建筑 `10 m` 与 `3 m` 内依次为 Level 2 合 `3.75 m` 与 Level 3 合 `1.875 m`。

纵剖特写中，左侧 `air` 网格尺度约 `1.88 m`。右侧 `buildings` 在 $x = 61.7\text{ m}$ 向内挤出 `0.18 m` 共 `7` 层三棱柱，含 `5` 层 `Hamstad5Brick` 与 `2` 层 `Hamstad5Insulation`。下方 `ground` 向下挤出 `2.00 m` 共 `10` 层三棱柱，含 `3` 层 `HamstadConcrete` 与 `7` 层 `Soil`。

三套网格执行 `checkMesh` 均以 `0` 项失败通过 `Mesh OK`，统计与共轭补丁面数列于下两表。

| 检查指标 | `air` 区域 | `buildings` 区域 | `ground` 区域 |
| :--- | :---: | :---: | :---: |
| 总单元数 | `65,791` | `144,102` | `213,290` |
| 单元拓扑组成 | 六面体 `55,499` / 多面体 `9,748` / 棱柱 `544` | `100%` 三棱柱 | `100%` 三棱柱 |
| 总面数（内部面） | `223,265`（`198,466`） | `383,375`（`337,135`） | `559,089`（`507,361`） |
| 总顶点数 | `91,906` | `85,440` | `122,034` |
| 最大非正交角（均值） | `51.31°`（`11.82°`） | `61.03°`（`13.32°`） | `64.70°`（`5.69°`） |
| 最大扭曲度 | `2.139` | `2.673` | `1.021` |
| 最大长宽比 | `4.871` | `230.81` | `171.90` |
| 总区域体积 | `2.999e+07 m³` | `11,573.6 m³` | `384,191.0 m³` |
| 失败检查数 | `0` | `0` | `0` |

| 所属区域 | 补丁名称 | 补丁类型 | 面数 | 对应耦合伙伴 |
| :--- | :--- | :---: | :---: | :---: |
| `air` | `west` / `east` | `patch` | `280` / `280` | 入口 / 出口 |
| `air` | `north` / `south` / `top` | `patch` | `320` / `320` / `896` | 开放侧界 / 顶面 |
| `air` | `buildings` | `mappedWall` | `19,040` | `buildings_to_air` |
| `air` | `ground` | `mappedWall` | `3,663` | `ground_to_air` |
| `buildings` | `buildings_to_air` / `interior` | `mappedWall` / `patch` | `20,586` / `20,586` | `air.buildings` / 室内 |
| `ground` | `ground_to_air` / `bottom` | `mappedWall` / `patch` | `21,329` / `21,329` | `air.ground` / 深层地温 |

固体侧单元数等于表面三角面数乘以挤出层数，即 `20,586 × 7 = 144,102` 与 `21,329 × 10 = 213,290`。空气侧 `buildings` 为 `19,040` 面，`ground` 为 `3,663` 面，双方经 `mappedWall` 容差 `0.02` 自动映射。固体区长宽比 `171.9` 与 `230.8` 来自 `0.013` 至 `0.04 m` 薄导热层与数米平面三角面的尺度比。

### 4.2 辐射预计算、耗时与收敛特性

在非结构建筑群中，空气域建筑与地面壁面细面元总数高达 `22,703` 面。若直接在细面元层面构建长波视角系数矩阵 $F_{ij}$ 并逐对发射可见性光线，矩阵元素规模与计算耗时均随面元数 $N$ 按 $O(N^2)$ 增长，对应逾 $5.15 \times 10^8$ 个元素，超出常规内存与单机求解预算。辐射预处理首先运行 `faceAgglomerate`，依据 `system/viewFactorsDict` 中各补丁的 `nFacesInCoarsestLevel` 聚合上限与特征角阈值 `featureAngle = 10°` 保持棱边不跨转角合并，其中建筑设为 `100`、地面设为 `50`、远场侧面设为 `10`，将全部受照与辐射细面元聚合为 `297` 个长波粗化面元，使长波视角系数矩阵规模从 $O(N_{\text{fine}}^2)$ 降至 $O(N_{\text{coarse}}^2)$ 约 $8.82 \times 10^4$ 个元素，并配合 `viewFactorSky` 稀疏 BiCGStab 迭代求解大幅压缩内存与运行耗时。随后 `solarRayTracingGen` 针对 `241` 个壁面受照粗面，在底层仍沿全部细面元发射太阳射线以保留建筑锐利阴影轮廓，再按细面面积加权汇总至粗化面太阳受照系数 `sunViewCoeff`。

当前画布采用 `Air Iterations = 2000`、`RealizableKE` 湍流模型、`robust_first_order` 离散格式、`pressure_outlets_ = True` 与取消高空阻尼混合层的收敛配置，首小时在第 `530` 步满足[原建筑群算例的空气域判据](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/windAroundBuildings_CFDHAM/system/air/fvSolution)。修正压力初始残差为 `4.81e-4`，低于 `1e-3`，速度各分量、焓、比湿、湍动能和耗散率均低于 `1e-4`，其中湍动能为 `9.99898e-5`。

下文耗时记录、残差收敛表、质量通量审计以及第 `6` 节的行人切片与固体深度剖面取自早期 `60` 步空气迭代上限的历史归档配置，该配置与当前画布在空气迭代上限、湍流模型与远场边界条件上存在差异，引用数据作定量对标时应统一输入条件并以当前画布的 `2000` 步收敛配置为准。在该归档配置下，前处理与第 `1` 小时求解总耗时 `148.28 s`，其中 `surfaceFeatures` 耗时 `0.09 s`，`snappyHexMesh` 耗时 `17.44 s`。`bfUrbanHAM` 的 CPU 时间为 `80.29 s`，实际运行约 `86 s`。空气域执行 `60` 次 SIMPLE 迭代，两个固体区合计记录了 `94` 个自适应子步，步长由 `6.00 s` 增至上限 `100.0 s`，末步截短至 `75.35 s`。各区都从本小时起点推进到 `3600 s`，计算模拟时长时不能把不同区域的时间相加。下表列出该归档配置下空气域的初始残差。

| 求解变量 | 第 1 步残差 | 第 15 步残差 | 第 30 步残差 | 第 60 步残差 |
| :--- | :---: | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `7.67e-03` | `5.39e-03` | `3.63e-03` |
| $U_y$ | `1.00e+00` | `2.83e-02` | `2.04e-02` | `1.84e-02` |
| $U_z$ | `1.00e+00` | `1.95e-02` | `1.96e-02` | `2.36e-02` |
| $p _ {\text{rgh}}$ | `9.35e-01` | `7.23e-02` | `4.86e-02` | `5.98e-02` |
| $h$ | `3.72e-02` | `9.65e-03` | `6.45e-03` | `3.71e-03` |
| $k$ | `1.00e+00` | `3.12e-02` | `2.38e-02` | `9.44e-03` |
| $\varepsilon$ | `9.28e-01` | `3.05e-02` | `1.09e-02` | `3.62e-03` |

第 `60` 步时，流向速度 $U_x$、显焓 $h$ 与耗散率 $\varepsilon$ 初始残差降至 `3.6e-03` 至 `3.7e-03`。横向与垂向速度 $U_y$、 $U_z$ 及压强 $p _ {\text{rgh}}$ 仍位于 `1.8e-02` 至 `6.0e-02` 量级。

固体域采用 `DIC` 预处理共轭梯度法 PCG 迭代 `1` 至 `2` 步收敛，最后一个固体子步结束时 $p_c$ 残差 `1.38e-19`， $T_s$ 残差 `5.59e-16`。

质量通量 `phi` 积分显示，`west` 入流 `-515,498.13 kg/s`，`east` 出流 `+416,951.67 kg/s`，`north` 溢出 `+57,878.35 kg/s`，`south` 溢出 `+40,697.15 kg/s`，`top` 为 `0.00 kg/s`。

总出流 `+515,527.17 kg/s`，净余量 `+29.04 kg/s`，相对入流误差 `5.63e-05` 合 `0.0056%`。瞬时局部与全局连续性误差分别为 `2.48e-06` 与 `9.68e-07`。南北两侧承担约 `19.1%` 的绕流质量排泄。

只累计东侧出口会留下约五分之一的流量缺口。把北、南两侧的出流都加回来，才得到上面的净余量。检查街区风洞时，可以先按补丁列出有符号通量，再逐一确认哪些外边界实际允许空气流出。

## 5. 行人高度的水平切片

第四阶段构建面向 `z = 1.5 m` 行人高度平面的解耦后处理管线，支持自由调整高程或切换小时步。

![参数化 XY 行人高度切片生成、BF Probe Series 采样与 Ladybug Tools 预览 Grasshopper 局部画布](assets/umcf-tutorial-05-windaroundbuildings-cfdham/gh_snippet_04_post_probe_and_preview.png)

上排名为 `Slice Origin` 的 `Construct Point` 接收 `X = 0`、`Y = 0` 与滑块 `Slice Z (m) = 1.5`，范围 `0.5` 至 `20.0 m`。经 `XY Plane`、`Rectangle` 的 `0 To 250` 与 `0 To 180`、`Boundary Surfaces` 及 `Mesh Surface` 离散为 `7,200` 个 `2.5 m` 单元，分段 `U = 100`、`V = 72`。

下排将 `Probe Mesh` 连入 `BF Post Probe Grid` 的 `_geo` 端口，命名 `_name_ = section`，面板 `_fields_` 指定 `U`、`T`、`w`。`BF Probe Series` 接收 `probe_cloud` 与 `case_dir`，设置 `region_ = air`。开启 `Run Probe` 后在约 `17.7 s` 内完成 `7,200` 点采样并输出 `results`。

`List Item` 与 `Hour Index` 选帧送入 `BF Load Probe Result`，范围 `0` 至 `23`，默认取 `0`。下拉列表 `Field` 切换 `Velocity (U)`、`Air Temp (T)` 与 `Humidity (w)`，`color_mode_ = 1` 开启连续平滑着色。其中 `color_mode_` 共支持 `0` 单元常色、`1` 连续平滑、`2` 格心点与 `3` 邻域平滑四种模式。

下方 `LB Color Range` 索引 `0` 与 `LB Legend Parameters` 提供图例，经 `LB Preview VisualizationSet` 预览。

## 6. 街区绕流与双层构造的温湿度剖面

### 6.1 行人高度水平切面分布

以下三张 $z = 1.5\text{ m}$ 水平云图覆盖 $x \in [0, 250]\text{ m}$、 $y \in [0, 180]\text{ m}$，对齐画布色带索引 `0` 与连续模式 `color_mode = 1`。`7,200` 个采样点中落入 `25` 栋建筑内部的 `1,535` 个点按原索引置空留白，其余 `5,665` 个有效流体点对应第 `1` 小时 $t = 3600\text{ s}$。

![行人高度水平切面三维风速幅值分布云图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/field_U.svg)

![行人高度水平切面空气温度分布云图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/field_T.svg)

![行人高度水平切面水汽比湿分布云图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/field_w.svg)

全切片极值及按上游来流区 $x < 25\text{ m}$、核心区 $x \in [25, 225]\text{ m},\thinspace y \in [20, 160]\text{ m}$、南北走廊区 $y < 20\text{ m}$ 或 $y > 160\text{ m}$ 与下游尾流区 $x > 225\text{ m}$ 的分区统计列于下两表。

| 行人高度切片物理量 | 最小值 | 中位数 | 平均值 | 95 分位 | 最大值 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 三维风速大小 $\lVert\mathbf{U}\rVert$ | `0.0002 m/s` | `0.798 m/s` | `1.002 m/s` | `2.393 m/s` | `5.861 m/s` |
| 流向速度 $U_x$ | `-4.000 m/s` | `+0.297 m/s` | `+0.343 m/s` | `+1.742 m/s` | `+4.750 m/s` |
| 横向速度 $U_y$ | `-5.513 m/s` | `-0.038 m/s` | `-0.058 m/s` | `+1.015 m/s` | `+4.567 m/s` |
| 垂向速度 $U_z$ | `-1.414 m/s` | `-0.007 m/s` | `-0.058 m/s` | `+0.237 m/s` | `+0.789 m/s` |
| 空气温度 $T$ | `13.87 °C` | `21.86 °C` | `20.86 °C` | `23.17 °C` | `26.85 °C` |
| 水汽比湿 $w$ | `0.007448 kg/kg` | `0.007448 kg/kg` | `0.007448 kg/kg` | `0.007448 kg/kg` | `0.007448 kg/kg` |

| 空间分区（有效点数） | 平均 $\lVert\mathbf{U}\rVert$ | 最大 $\lVert\mathbf{U}\rVert$ | 平均 $U_x$ | 逆流比例 | 平均 $T$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 上游迎风区（`630`） | `1.304 m/s` | `4.706 m/s` | `+0.738 m/s` | `16.0%` | `20.91 °C` |
| 建筑群核心区（`3,150`） | `1.005 m/s` | `5.861 m/s` | `+0.061 m/s` | `57.2%` | `20.14 °C` |
| 侧向走廊区（`1,600`） | `0.985 m/s` | `4.729 m/s` | `+0.790 m/s` | `10.8%` | `22.19 °C` |
| 东侧下游尾流区（`605`） | `0.798 m/s` | `2.423 m/s` | `+0.582 m/s` | `11.4%` | `21.85 °C` |

西风抵达西缘 `30` 至 `56.6 m` 高层建筑后，在迎风面下洗并在狭管内加速。在 `56.6 m` 塔楼南侧狭管口 $(78.75,\thinspace 53.75)\text{ m}$ 处风速峰值达 `5.861 m/s`，超过参考风速 `5.0 m/s`， $U_x = +4.318\text{ m/s}$、 $U_y = +3.953\text{ m/s}$。西侧裙房前缘马蹄涡回流达 `-4.000 m/s`。

向东进入街区后，建筑形阻耗散动量。全切片 `62.2%` 空间风速低于 `1.0 m/s`，`29.5%` 位于 `1.0` 至 `2.0 m/s`，`5.9%` 位于 `2.0` 至 `3.0 m/s`，仅 `2.4%` 超过 `3.0 m/s`。核心区逆流占比 `57.2%`，平均 $U_x$ 为 `+0.061 m/s`，东侧尾流区均速降至 `0.798 m/s`。

核心区超过一半的点满足 $U_x<0$，而平均 $U_x$ 仍略大于零。回流占比只统计方向，每个点权重相同。分量均值还保留速度大小，少数较强的正向气流可以抵消较多较弱的回流。要判断行人感受到的风速，还应查看速度幅值。

在 `field_T.svg` 中，南北外侧广场紧邻初始 `26.85 °C` 暖地面，均温达 `22.19 °C`。核心区均温较低为 `20.14 °C`，高层将 `12.62 °C` 冷空气下洗至行人高度，中北部高层通道 $(141.25,\thinspace 88.75)\text{ m}$ 处出现最低温 `13.87 °C`。东侧滞止墙角与窄院落最高仍达 `26.85 °C`。

与[街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md) 的固定湿壁面或[街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md) 的草地蒸散不同，本算例界面隔湿且无水汽源汇。

`field_w.svg` 全平面极值跨度仅 `2.0e-08 kg/kg`，稳定于 `0.007448 kg/kg`，为叠加树群蒸腾的[建筑群局部 HAM 与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md) 提供基准。

### 6.2 双层建筑墙体与地面基层实算剖面

从 `3600/buildings` 与 `3600/ground` 提取全部 `20,586` 个建筑柱与 `21,329` 个地面柱的逐层温度 $T_s$ 与含湿量 $w_s$ 剖面，绘制双联对照图并汇总统计。

![建筑双层砖加保温墙体与地面双层混凝土加土壤基层深度温度与含湿剖面实算对照图](assets/umcf-tutorial-05-windaroundbuildings-cfdham/field_ham_profiles.svg)

| 固体区域与深度位置 | 所属材质层 | 温度均值 $T_s$ | 温度空间范围 | 平衡含湿量 $w_s$ |
| :--- | :---: | :---: | :---: | :---: |
| 建筑外表面 `0.000 m` | `buildings_to_air` | `18.88 °C` | `14.15` 至 `24.90 °C` | 气固界面 |
| 建筑第 1 层 `0.007 m` | `Hamstad5Brick` | `19.83 °C` | `15.08` 至 `25.19 °C` | `7.81 kg/m³` |
| 建筑第 3 层 `0.039 m` | `Hamstad5Brick` | `23.41 °C` | `18.86` 至 `26.15 °C` | `7.84 kg/m³` |
| 建筑第 5 层 `0.086 m` | `Hamstad5Brick` | `25.74 °C` | `21.72` 至 `26.64 °C` | `7.86 kg/m³` |
| 建筑第 6 层 `0.120 m` | `Hamstad5Insulation` | `25.91 °C` | `22.23` 至 `26.55 °C` | `38.83 kg/m³` |
| 建筑第 7 层 `0.160 m` | `Hamstad5Insulation` | `24.47 °C` | `22.62` 至 `24.66 °C` | `38.78 kg/m³` |
| 建筑内表面 `0.180 m` | `interior` | `22.45 °C` | `22.19` 至 `22.48 °C` | 室内换热面 |
| 地面表层 `0.000 m` | `ground_to_air` | `17.22 °C` | `15.55` 至 `24.01 °C` | 气固界面 |
| 地面第 1 层 `0.014 m` | `HamstadConcrete` | `19.17 °C` | `17.69` 至 `24.65 °C` | `119.66 kg/m³` |
| 地面第 3 层 `0.080 m` | `HamstadConcrete` | `24.89 °C` | `24.37` 至 `26.33 °C` | `119.66 kg/m³` |
| 地面第 4 层 `0.174 m` | `Soil` | `26.58 °C` | `26.50` 至 `26.78 °C` | `32.36 kg/m³` |
| 地面第 6–8 层 `0.53–1.04 m` | `Soil` | `26.85 °C` | `26.85` 至 `26.85 °C` | `32.36 kg/m³` |
| 地面第 10 层 `1.780 m` | `Soil` | `25.83 °C` | `25.83` 至 `25.83 °C` | `32.36 kg/m³` |
| 地面底边界 `2.000 m` | `bottom` | `10.00 °C` | `10.00` 至 `10.00 °C` | 固定地温面 |

在 `buildings` 区域，外表面均温 `1` 小时内由 `26.85 °C` 降至 `18.88 °C`，极差 `10.75 K`，高空屋顶与迎风面低至 `14.15 °C`，背风巷道墙面维持 `24.90 °C`。

进入导热系数为 `0.034 W/(m K)` 的保温层后，热量向内传递得更慢。距外表面 `0.12 m` 处仍有 `25.91 °C`，室内侧表面为 `22.19` 至 `22.48 °C`。与外表面的 `10.75 K` 极差相比，内表面的极差只有 `0.29 K`。这里比较的是首小时同一时刻不同深度的空间分布。若要测量温度峰值穿过构造的时间，还要追踪多个小时的同一材料柱。

在 `ground` 区域，混凝土表层 $\lambda_1 = 1.35\text{ W/(m}\cdot\text{K)}$ 顶面均温降至 `17.22 °C`，极差 `8.46 K`，遮挡街巷维持 `24.01 °C`。夜间冷却波仅下渗约 `0.34 m`，`d = 0.335 m` 已恢复 `26.84 °C`，`0.53` 至 `1.04 m` 保持初始 `26.85 °C`。

> [!NOTE]
> 在初始毛细压强均为 $p_c = -1.0 \times 10^7\text{ Pa}$ 的条件下，不同多孔材料吸湿曲线差异在 `d = 0.10 m` 界面引发含湿量阶跃。砖体 `7.81` 至 `7.86 kg/m³` 跃升至保温层 `38.80 kg/m³`，混凝土 `119.66 kg/m³` 跃降至土壤 `32.36 kg/m³`。

## 参考文献

- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).
- Kubilay, A., Allegrini, J., Strebel, D., Zhao, Y., Derome, D., & Carmeliet, J. (2020). *Advancement in urban climate modelling at local scale: Urban heat island mitigation and building cooling demand*. Atmosphere, 11(12), 1313. DOI: [`10.3390/atmos11121313`](https://doi.org/10.3390/atmos11121313).
- Allegrini, J., Dorer, V., & Carmeliet, J. (2015). *Influence of morphologies on the microclimate in urban neighbourhoods*. Journal of Wind Engineering and Industrial Aerodynamics, 144, 108–117. DOI: [`10.1016/j.jweia.2015.03.024`](https://doi.org/10.1016/j.jweia.2015.03.024).
- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.

## 相关页面

- [街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)
- [建筑群局部 HAM 与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md)
- [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

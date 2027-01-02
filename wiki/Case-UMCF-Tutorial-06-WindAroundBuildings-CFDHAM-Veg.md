# 建筑群的局部地面构造与树群热湿效应

建筑群中大部分围护结构可以共用一套构造，但地面往往有单独的材料和分层要求。本例保留上一例的建筑墙体，只为地面另设构造，再在合院中加入树群。求解前可以先从各区的材料顺序和网格层数判断局部设置是否生效。

Grasshopper 画布上的三条支路分别承担不同任务。`BF HAM Set` 提供建筑和地面的默认构造，`BF HAM Region` 指定要单独处理的 `ground`，`BF UMCF Vegetation` 定义树冠体积与叶片属性。树冠与空气网格的位置关系决定哪些单元受到阻力与热湿源项的影响。

本文围绕仓库中的 Grasshopper 案例 [`examples/grasshopper/umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh`](../examples/grasshopper/umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh) 展开，对应 `urbanMicroclimateFoam-tutorials` 中的 `windAroundBuildings_CFDHAM_veg`。

解读结果时，将[无树建筑群](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)的首小时作为参考，并在本例中比较行人高度和冠层中部。若要了解树冠如何改变白天短波与夜间长波，可参阅[街谷树冠的昼夜对照](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)。

## 1. 街区构型、局部覆写与树群方程

### 1.1 四区域几何配置

空气计算域尺寸为 $480\text{ m} \times 420\text{ m} \times 150\text{ m}$，覆盖 $x \in [-115, 365]\text{ m}$、 $y \in [-120, 300]\text{ m}$、 $z \in [0, 150]\text{ m}$。

核心区含 `25` 栋建筑，由 `buildings_refined.stl` 定义，共 `20,586` 个三角面，分布于 $x \in [8.19, 237.28]\text{ m}$、 $y \in [18.60, 158.66]\text{ m}$，高度 `8.0 m` 至 `56.56 m`。

内庭院广场 $x \in [91, 115]\text{ m}$、 $y \in [78, 118]\text{ m}$ 内沿四周排布 `12` 株树冠，由 `trees.stl` 定义，共 `11,520` 个三角面。

单株冠宽约 `4.0 m`，底高 `3.0 m`，顶高 `11.0 m`，整体占据 $x \in [94.90, 110.23]\text{ m}$、 $y \in [86.15, 112.66]\text{ m}$、 $z \in [3.00, 11.00]\text{ m}$。

计算系统含四个求解区域。`air` 域由 `snappyHexMesh` 贴合建筑生成非结构空气网格，并经 `topoSet` 的 `surfaceToCell` 与 `setFields` 将闭合树冠 `trees.stl` 体素化映射至空气单元区 `trees` 赋给叶面积密度场 $\text{LAD}(\mathbf{x})$，求解可压缩浮力稳态 RANS、显焓、比湿与冠层源汇项，湍流封闭选用 `RealizableKE`。四个侧面按逐时表设置温湿度，顶面温度也跟随气象更新，迎风入口使用大气边界层剖面，其他侧面按压力确定速度，当前配置取消原上游算例的域顶阻尼混合层。

辐射域 `vegetation` 在同一背景网格上经二次 `snappyHexMesh` 额外贴合 `trees.stl` 外包络形成类型为 `mappedInternal` 的 `air_to_vegetation` 交互补丁，借助 `mappedLeafTemperature` 八叉树最近邻映射空气域树冠叶温 $T_l$，承担全街区长短波辐射计算并将包络净长波积分通量回传至叶片能量平衡。固体域 `buildings` 与 `ground` 分别由 `extrudeMesh` 沿外法向两步挤出 `0.18 m` 与 `2.00 m` 双层三棱柱薄壳网格，求解毛细压力 $p_c$ 与固体温度 $T_s$ 方程。

### 1.2 多孔材料、辐射消光与冠层源汇方程

建筑外墙通过 `BF HAM Set` 选用 `UrbanDistrict` 预设装配双层砖墙保温构造，室内侧经 $h _ {\text{in}} = 8.0\text{ W/(m}^2\cdot\text{K)}$ 连接恒温 `22.0 °C` 室内空气，对应 `295.15 K`。与街谷单层砖墙算例教程 02 至 04 中将未显式建出的保温层热阻折合进 `h_in = 0.405 W/(m² K)` 不同，本算例 `0.18 m` 双层复合墙体已显式包含 `0.08 m` `Hamstad5Insulation` 保温层，因此 `h_in = 8.0 W/(m² K)` 直接采用常规室内表面综合对流辐射换热系数。地面通过 `BF HAM Region` 显式覆写为双层混凝土与土壤构造，底面 $z = -2.0\text{ m}$ 保持深层地温 `10.0 °C`，对应 `283.15 K`。

两块固体初始均匀温度设为 $T _ {s,0} = 300.0\text{ K}$ 合 `26.85 °C`，初始毛细压力 $p _ {c,0} = -1.0 \times 10^7\text{ Pa}$ 即 $-10\text{ MPa}$。由 Kelvin 方程 $\text{RH} = \exp\left(\frac{p_c}{\rho_l R_v T}\right)$ 在 $T = 300.0\text{ K}$、$\rho_l = 1000\text{ kg/m}^3$、$R_v = 461.5\text{ J/(kg}\cdot\text{K)}$ 下换算，该毛细压力对应约 `93%` 的温和潮湿孔隙初态。表面短波反照率为 `0.3`，长波发射率为 `0.9`。四层材料干态热物性及 `Fine Grid = False` 下的挤出层数列于下表。

| 多孔区域与材料层 | 材料模型 | 厚度 | 干密度 $\rho$ | 比热容 $c_p$ | 干导热系数 $\lambda_1$ | 默认挤出层数 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `buildings` 外层 | `Hamstad5Brick` | `0.10 m` | `1,600 kg/m³` | `1,000 J/(kg K)` | `0.682 W/(m K)` | `5`（精细 `10`） |
| `buildings` 内层 | `Hamstad5Insulation` | `0.08 m` | `73.9 kg/m³` | `1,000 J/(kg K)` | `0.034 W/(m K)` | `2`（精细 `4`） |
| `ground` 表层 | `HamstadConcrete` | `0.10 m` | `1,980 kg/m³` | `820 J/(kg K)` | `1.350 W/(m K)` | `3`（精细 `6`） |
| `ground` 基层 | `Soil` | `1.90 m` | `1,150 kg/m³` | `650 J/(kg K)` | `1.500 W/(m K)` | `7`（精细 `14`） |

在 `air` 域树群冠层单元内，叶面积密度 $\text{LAD} = 1.0\text{ m}^2/\text{m}^3$，短波消光系数 $k_c = 0.5$。稳态可压缩空气域的显焓 $h$ $[\text{J/kg}]$ 与比湿 $w$ $[\text{kg/kg}]$ 输运方程采用动态扩散率形式，保持各项量纲严格自洽。

$$\nabla \cdot (\rho \mathbf{u} h) + \nabla \cdot (\rho \mathbf{u} K) = \nabla \cdot \left(\alpha_{\text{eff}} \nabla h\right) + \rho(\mathbf{u} \cdot \mathbf{g}) + S_h$$

$$\nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot \left[\rho\left(D_m + \frac{\nu_t}{\text{Sc}_t}\right)\nabla w\right] + S_w$$

其中有效动态热扩散率 $\alpha_{\text{eff}} = \mu/\text{Pr} + \rho\nu_t/\text{Pr}_t$ 与动态水汽有效扩散率 $\Gamma_{w,\text{eff}} = \rho(D_m + \nu_t/\text{Sc}_t)$ 均具有 $[\text{kg}/(\text{m}\cdot\text{s})]$ 量纲，分子水汽扩散系数 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$，湍流施密特数 $\text{Sc}_t = 0.7$，使显焓方程各项统一于 $[\text{W/m}^3]$、比湿方程各项统一于 $[\text{kg}/(\text{m}^3\cdot\text{s})]$。

`bfUrbanHAM` 采用 `simplifiedVegetation` 多孔冠层模型在动量、能量与水汽方程中施加体积源汇项（Kubilay 等，2018；Manickathan 等，2018）。动量方程附加空气动力学平方阻力汇 $\mathbf{S}_U$ $[\text{N/m}^3]$；在多孔介质冠层 $k\text{-}\varepsilon$ 湍流封闭理论（Sanz，2003；Krayenhoff 等，2015；Manickathan 等，2018）以及 `bfUrbanHAM` 源码库内置的 `porousrealizableKE` 扩展模型中，冠层尾流机械生成与叶片小尺度涡旋短路耗散对应如下 $S_k$ $[\text{kg}/(\text{m}\cdot\text{s}^3)]$ 与 $S_\varepsilon$ $[\text{kg}/(\text{m}\cdot\text{s}^4)]$ 源汇项。

$$\mathbf{S}_U = -\rho C_d\thinspace\text{LAD}\thinspace|\mathbf{u}|\mathbf{u}$$

$$S_k = \rho C_d\thinspace\text{LAD}\left(\beta_p |\mathbf{u}|^3 - \beta_d |\mathbf{u}| k\right), \qquad S_\varepsilon = \rho C_d\thinspace\text{LAD}\left(C_{\varepsilon 4}\beta_p \frac{\varepsilon}{k}|\mathbf{u}|^3 - C_{\varepsilon 5}\beta_d |\mathbf{u}|\varepsilon\right)$$

式中阻力系数 $C_d = 0.2$，尾流湍动能产生系数 $\beta_p = 1.0$，小尺度涡旋加速耗散系数 $\beta_d = 5.1$，耗散率耦合系数 $C_{\varepsilon 4} = 0.9$ 与 $C_{\varepsilon 5} = 0.9$。当前画布在 `BF Turbulence Model` 中选用 `RealizableKE` 以对齐上游标准算例配置，空气域主要通过动量阻力汇 $\mathbf{S}_U$ 诱发的冠层内外速度剪切梯度改变湍流结构，算例 `vegetationProperties` 字典同步保留 $\beta_p = 1.0$ 与 $\beta_d = 5.1$ 供切换 `porousrealizableKE` 时读取。

短波辐射消光由 `calcLAI` 与 `solarRayTracingGen` 联合处理。`calcLAI` 在每个白昼太阳方向上将空气域 `LAD` 场插值到沿太阳矢量对齐的旋转笛卡尔网格，沿入射光路梯形积分叶面积指数 $\text{LAI}(\mathbf{x}', t)$，再依据 Beer-Lambert 定律计算直射短波通量 $q_{r,\text{sw}} = I_{\text{DN}}\exp(-k_c\thinspace\text{LAI})$ 及其沿射线散度 $\nabla \cdot q_{r,\text{sw}} = -\partial q_{r,\text{sw}}/\partial z'$，将冠层单元截留的短波功率密度 $-\nabla \cdot q_{r,\text{sw}}$ $[\text{W/m}^3]$ 写出至 `divqrsw`，并将投射至墙面与地面的树影光学厚度 $k_c\thinspace\text{LAI}_{\text{boundary}}$ 写出至 `kcLAIboundary`。随后 `solarRayTracingGen` 结合细面元太阳可见面积比例 $f_{\text{vis}}$，对朝向太阳的壁面按 $q_{\text{sun,coarse}} = f_{\text{vis}}|\cos\phi|I_{\text{DN}} + (1 - f_{\text{vis}})|\cos\phi|I_{\text{DN}}\exp(-k_c\thinspace\text{LAI}_{\text{boundary}})$ 计算树影折减后的直射短波受照系数。

冠层单元内的叶片能量平衡将体积净辐射 $R_n = -\nabla \cdot q_{r,\text{sw}} + \frac{1}{V_{\text{veg}}}\int_{A_{\text{veg}}} q_r\thinspace\mathrm{d}A$ $[\text{W/m}^3]$ 分配给叶片上下双面对流显热交换 $Q_{\text{sen}}$ $[\text{W/m}^3]$ 与受边界层阻力 $r_a$ 及气孔阻力 $r_s$ 串联控制的单面蒸腾潜热交换 $Q_{\text{lat}} = \lambda E_{\text{veg}}$ $[\text{W/m}^3]$，其中 $R_n$ 由短波截留功率与 `air_to_vegetation` 净长波通量面积分合成，折合至单位叶面积即为 $R_{n,l} = R_n / \text{LAD} = Q_{\text{sen},l} + Q_{\text{lat},l}$ $[\text{W/m}^2]$。

$$R_n = Q_{\text{sen}} + Q_{\text{lat}} = \frac{2\rho_a c_{p,a}\thinspace\text{LAD}}{r_a}\left(T_l - T\right) + H(R_g)\thinspace\frac{n_{\text{evap}}\thinspace\text{LAD}\thinspace\rho_a \lambda}{r_a + r_s}\left(q_{\text{sat}}(T_l) - w\right)$$

$$r_a = C\sqrt{\frac{l}{|\mathbf{u}|}}, \qquad r_s = r_{s,\min}\thinspace f_1(R_g)\thinspace f_2(\text{VPD}), \qquad S_h = Q_{\text{sen}}, \qquad S_w = E_{\text{veg}} = \frac{Q_{\text{lat}}}{\lambda}$$

式中参考空气密度 $\rho_a = 1.225\text{ kg/m}^3$、比热容 $c_{p,a} = 1{,}003.5\text{ J/(kg}\cdot\text{K)}$、汽化潜热 $\lambda = 2.5 \times 10^6\text{ J/kg}$、$C = 131.035\text{ s}^{1/2}/\text{m}$、特征叶宽 $l = 0.1\text{ m}$、蒸腾面数 $n_{\text{evap}} = 1$、最小气孔阻力 $r_{s,\min} = 150\text{ s/m}$。乔木最小气孔阻力 `150 s/m` 低于草地常用的 `200 s/m`，反映水分充足与强日照下阔叶乔木具备更高的叶片最大气孔导度。$r_a$ 与 $r_s$ 随局部风速、单位叶面短波辐照度 $R_g = -\nabla \cdot q_{r,\text{sw}}/\text{LAD}$ 与饱和水汽压差 $\text{VPD}$ 实时更新；夜间 $R_g = 0$ 时生理开关 $H(R_g) = 0$ 使蒸腾归零，白昼日照开启后求解器通过亚松弛叶温子循环求得局部叶片温度 $T_l$，并向空气域同步反馈显热源项 $S_h$ $[\text{W/m}^3]$ 与蒸腾水汽源项 $S_w$ $[\text{kg}/(\text{m}^3\cdot\text{s})]$。

## 2. 街区表面网格与气象边界

在米制单位 Rhino 8 文档中打开 [`06_windAroundBuildings_CFDHAM_veg.gh`](../examples/grasshopper/umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh) 后，全部写盘与运行开关默认设为 `False`。第一阶段接收原生建筑与地形三角网格，配置背景六面体与贴体网格控制，并建立 `BF Model` 与逐时气象对象。

![建筑群原生网格、贴体网格配置、标准模型组装与逐时气象 Grasshopper 局部画布](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/gh_snippet_01_district_meshes_and_model.png)

左上支路中，`Buildings Mesh` 载入 `buildings_refined.stl` 接入名为 `buildings` 的 `BF Face` 端口 `_geo`，设 `_name_ = buildings`、`_type_ = Building`。滑块 `Refinement` 设 `_refine_min_ = 2` 范围 `1` 至 `3`，开关 `Keep Mesh` 设 `_as_mesh_ = True`。

下方 `Ground Mesh` 载入 `ground_refined.stl` 接入名为 `ground` 的 `BF Face`，设 `_name_ = ground`、`_type_ = Ground` 与 `_as_mesh_ = True`。两路输出经 `Merge` 组件 `District Faces` 合并拍平接入 `BF Model` 的 `faces_` 端口。

左下支路两枚 `Construct Point` 定义背景角点 `(-115, -120, 0)` 与 `(365, 300, 150)`，连入 `BF BlockMesh Settings`，滑块 `Cell Size (m)` 设 `_cell_size_ = 15.0` 范围 `8.0` 至 `25.0 m`，对应 `32 × 28 × 10` 背景单元。

`block_mesh` 与内点 `LocationInMesh (1, 1, 1)` 接入 `BF SnappyHexMesh Settings`，输出送入 `BF Model` 的 `mesh_settings_` 端口。模型设 `_study_type_ = umcf` 与 `_name_ = 06_windAroundBuildings_CFDHAM_veg`。

右下角 `BF UMCF Weather` 留空 `epw_file_`，调用苏黎世夏季 `24` 小时气象序列。滑块设 `_wind_speed_ = 5.0 m/s`、`_wind_dir_ = 270°` 与 `temp_offset_ = 0.0 K`。

第 `1` 小时 `00:00` 至 `01:00` 对应 `t = 0` 至 `3600 s`，气温由 `13.41 °C` 降至 `12.62 °C`，合 `286.56 K` 至 `285.77 K`。比湿由 `0.007612` 降至 `0.007448 kg/kg`，夜间辐照度为零。

### 2.1 三维计算域与总平面拓扑

以下两张无头矢量图展示东南轴测构型与核心街区总平面，核对 `25` 栋建筑高差、`12` 株合院树冠位置、西向来流与 `Z = 1.5 m` 行人高度采样框。

![建筑群四区域空气域、多孔地面、25栋建筑与12株合院树群三维轴测图](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/geom_bc_iso.svg)

![街区25栋建筑高度分级、12株合院树群投影与行人高度采样区总平面图](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/geom_site_plan.svg)

合院广场西侧与东侧为 `30.0 m` 板楼，北侧邻接 `38.0 m` 退台塔楼，南侧由 `9.0 m` 裙房开放衔接。中央 `12` 株树冠围成 `3` 列 `5` 行中空矩形林带，冠层高度处于 `3.0` 至 `11.0 m`。蓝色线框标示 `250 m` 乘 `180 m` 行人采样平面，覆盖 $x \in [0, 250]\text{ m}$、 $y \in [0, 180]\text{ m}$。

## 3. 默认墙体、局部地基与树冠设置

第二阶段通过三条独立的水平泳道分别定义默认建筑构造集、显式局部覆写地基与三维树群植被。

![默认建筑构造集、地面显式双层区域覆写与树群植被并行配置 Grasshopper 局部画布](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/gh_snippet_02_ham_override_and_trees.png)

顶部第一泳道为名为 `District HAM Set` 的 `BF HAM Set`，设 `_preset_ = UrbanDistrict` 与 `indoor_temp_ = 22.0 °C`，派生 `0.10 m` `Hamstad5Brick` 加 `0.08 m` `Hamstad5Insulation` 双层墙体。

中间第二泳道演示 `BF HAM Region` 局部覆写。名为 `Gnd Layer1 (Conc)` 的 `BF HAM Material` 设 `_name = ground_layer1`、`_model_ = HamstadConcrete`、`_thickness_ = 0.10`、`n_layers_ = 6`。

名为 `Gnd Layer2 (Soil)` 的 `BF HAM Material` 设 `_name = ground_layer2`、`_model_ = Soil`、`_thickness_ = 1.90`、`n_layers_ = 14`。

两层经 `Merge` 组件 `Gnd Layers` 接入名为 `ground override` 的 `BF HAM Region` 端口 `_materials`，设 `_name = ground`，`_geo` 复用上游 `BF Face` 输出 `faces`。

> [!NOTE]
> 在分层优先级解析中，接入 `ham_regions_` 的显式 `BF HAM Region` 拥有最高优先级，其后依次为面级 `Face` 显式构造、房间或体块级 `Room` 构造集与模型级 `BF HAM Set` 默认构造。本例写出器将 `ground override` 登记为显式覆写区后，自动屏蔽 `UrbanDistrict` 预设的默认地面派生，直接采用中间泳道定义的 `0.10 m` 混凝土加 `1.90 m` 土壤配置执行地面挤出；未被显式覆写的全部建筑立面与屋顶统一继承 `District HAM Set` 中的双层砖墙保温构造签名，并自动合并派生单一 `buildings` 固体薄壳区。

底部第三泳道将载入 `trees.stl` 的 `Trees Mesh` 接入名为 `District Trees` 的 `BF UMCF Vegetation` 端口 `canopy_geo_`。设 `_name_ = trees`、`_kc_ = 0.5`，滑块 `Tree LAD (m2/m3)` 设 `_lad_ = 1.0`，范围 `0.2` 至 `3.0`。输出 `feature` 同时注册多孔阻力与辐射衰减参数。

## 4. 四区域网格与空气、固体迭代记录

第三阶段由 `BF UMCF Properties` 汇集基础模型、气象、默认构造集、局部覆写与树群特征全部五路输入，交由 `BF Run UMCF` 执行全部 `38` 步前处理与耦合求解。

![五路属性设置、求解启动与空气域网格质检 Grasshopper 局部画布](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/gh_snippet_03_umcf_props_and_run.png)

`BF UMCF Properties` 接收 `_model`、树群 `features_`、气象 `weather_`、地面覆写 `ham_regions_` 与构造集 `ham_set_`。[上游运行控制](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/windAroundBuildings_CFDHAM_veg/system/controlDict)给每小时预留 30 次空气迭代。当前画布将 `Air Iterations` 调至 `2000`，为达到原方程判据留出足够迭代次数。

设置 `_solver_ = bfUrbanHAM`、`_hours_ = 1`、`_max_step_ = 100` 与 `Fine Grid = False`。`damping_` 留空，`pressure_outlets_` 打开，`humidity_reference_` 选择 `auto`。`nut_max_coeff_` 设为 `1e7`，`air_scheme_` 选择 `robust_first_order`。有界迎风格式会增加数值扩散，应在采样时核对树冠下方的风速与温度分布。

右侧 `BF Run UMCF` 接收上游 `model`，由 `Write Case` 与 `Run UMCF` 控制写出与运行。其中 `run_` 需配合 `_write = True` 使用并支持三态控制，传入 `0` 或 `False` 仅写盘不求解，传入 `1` 或 `True` 写盘并启动带实时残差监控窗口的求解进程，传入 `2` 则写盘并在静默后台执行。`case_dir` 接入 `BF Check Mesh`，设 `region_ = air` 核查贴体空气网格。

### 4.1 四区域非结构网格与树群单元

开关置为 `True` 后，与结构化正交街谷教程 01 至 04 各自用 `blockMesh` 生成空气与块体固体不同，本非结构建筑群管线依次执行 `blockMesh`、`surfaceFeatures`、`air` 域 `snappyHexMesh` 贴合 `25` 栋建筑、同背景下的 `vegetation` 域二次 `snappyHexMesh` 额外贴合 `trees.stl` 外包络、`buildings` 与 `ground` 各自基于同一表面基底的两步法向 `extrudeMesh` 薄壳挤出与 `topoSet` 材质分区、静水压初始化，以及 `topoSet` 加 `setFields` 对冠层多孔单元的 `LAD = 1.0 m²/m³` 赋值。其中每套固体域第一层经 `constructFrom surface` 沿表面法向挤出外层分级三棱柱薄壳，第二层经 `constructFrom mesh` 自 `otherSide` 继续挤出内层三棱柱，使内外两层材质柱体严格一一对应共形堆叠，避免在三维体网格中直接剖分厘米级砖层带来的畸变，并在重合流固交界面上经容差为 `0.02` 的 `mappedWall` 维持逐面元热湿通量守恒。

以下两张 ParaView 无头渲染图分别展示 $z = 7.0\text{ m}$ 树冠中层水平网格全貌，以及沿 $y = 99.4\text{ m}$ 横穿合院广场的 `XZ` 垂向局部特写。

![街区核心区在树冠中层高度的贴体空气网格与绿色树群多孔单元 ParaView 无头渲染图](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/mesh_full.png)

![沿合院广场中轴纵剖面的树群多孔单元、双层建筑墙体与显式双层地基衔接局部放大网格 ParaView 无头渲染图](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/mesh_zoom.png)

水平全貌图中，背景 `15.0 m` 六面体进入核心包围盒后加密至 `2` 至 `3` 级贴体网格，近壁步长约 `1.88 m`。 $z = 7.0\text{ m}$ 切面上翠绿色高亮 `72` 个树群多孔单元。全空气域 `65,959` 个单元中有 `256` 个单元被 `surfaceToCell` 标记为 `trees` 单元区并赋值为 $\text{LAD} = 1.0\text{ m}^2/\text{m}^3$。

垂向特写图中，左右建筑立面 $x = 90.9\text{ m}$ 与 $x = 114.8\text{ m}$ 紧贴暗红色 `buildings` 双层棱柱墙体，厚 `0.18 m`，含 `5` 层砖体与 `2` 层保温。底部 $z = 0\text{ m}$ 衔接显式覆写的 `ground` 双层地基，总深 `2.00 m`，含 `3` 层浅灰混凝土与 `7` 层暖褐土壤。合院空气域分布 `13` 个垂向截面树群多孔单元。

> [!NOTE]
> 默认粗网格下 `surfaceToCell` 启用了 `includeCut true`，树冠底面 $z = 3.0\text{ m}$ 切穿的底层 `3.75 m` 单元亦被纳入 `trees` 多孔区，使冠下近地空气直接受到拖曳与微弱蒸腾作用。因此，几何图上 `1.5 m` 采样点虽低于树冠底面，其所在空气单元仍可能计入 `trees`。解读冠下流场时，宜将 `1.5 m` 与 `7.0 m` 两张切片叠到网格剖面核对各自穿过的单元；专门研究冠下净空时，应优先细化冠底附近的垂向网格。

全部四个区域通过 `checkMesh` 零失败项检验，指标与共轭补丁统计列于下两表。

| 区域名称 | 单元总数 | 单元类型构成 | 总面数（内部面） | 最大非正交角（均值） | 最大扭曲度 | 最大长宽比 | 区域总体积 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `air` | `65,959` | `55,635` 六面体，`544` 棱柱，`9,780` 多面体 | `223,871`（`199,072`） | `51.31°`（`11.84°`） | `2.14` | `4.87` | `2.999e+07 m³` |
| `vegetation` | `66,254` | `55,998` 六面体，`544` 棱柱，`9,712` 多面体 | `224,969`（`199,660`） | `51.31°`（`11.86°`） | `2.14` | `4.87` | `2.999e+07 m³` |
| `buildings` | `144,102` | `144,102` 纯三棱柱（`7` 层挤出） | `383,375`（`337,135`） | `61.03°`（`13.32°`） | `2.67` | `230.81` | `11,573.6 m³` |
| `ground` | `213,290` | `213,290` 纯三棱柱（`10` 层挤出） | `559,089`（`507,361`） | `64.70°`（`5.69°`） | `1.02` | `171.90` | `384,191.0 m³` |

| 流体或辐射侧补丁 | 面元数量 | 对接区域与补丁 | 对接面数 | 耦合边界类型 |
| :--- | :---: | :---: | :---: | :---: |
| `air / buildings` | `19,040` | `buildings / buildings_to_air` | `20,586` | `mappedWall` |
| `air / ground` | `3,663` | `ground / ground_to_air` | `21,329` | `mappedWall` |
| `vegetation / air_to_vegetation` | `456` | `air`（冠层内部映射） | `256` 单元 | `mappedInternal` |

### 4.2 辐射预处理与四区域收敛诊断

辐射预处理依次执行四步。`vegetation` 辐射域包含 `8` 个补丁共 `25,110` 个细面元，若直接在细面元上构造长波视角系数矩阵并执行两两可见性光线追踪，$O(N^2)$ 复杂度将带来约 $6.30 \times 10^8$ 个矩阵元素。`faceAgglomerate -region vegetation` 依据 `system/vegetation/viewFactorsDict` 的补丁聚合上限与特征角阈值执行粗化，建筑与地面取 `10°` 以保持锐利转角，树冠包络取 `150°` 以允许曲面聚合，将 `25,110` 个细面元归并为 `399` 个粗面元，其中 `buildings` 为 `204` 个，`air_to_vegetation` 为 `102` 个，`ground` 为 `37` 个，`top` 为 `27` 个，四侧远场边界面共 `29` 个。由此长波矩阵元素数由数亿级骤降至约 $1.59 \times 10^5$，配合稀疏 BiCGStab 求解大幅压低内存占用与辐射耗时。

`calcLAI -region air` 在 `2.70 s` 内遍历 `25` 个逐时太阳方向，其中 `05:00` 至 `20:00` 共 `16` 个白昼角穿透 `241` 个冠层粗面积分，夜间角在 `0.5 ms` 内跳过，写出 `kcLAIboundary` 与 `divqrsw`。`viewFactorsGen -region vegetation` 在 `399` 个粗面求解长波视角系数矩阵，`solarRayTracingGen -region vegetation` 在保留细面太阳射线遮挡分辨率的基础上，于 `3` 个壁面与树冠补丁的 `343` 个粗面预计算树影折减直射与散射系数。

当前画布采用 `Air Iterations = 2000`、`RealizableKE`、`robust_first_order`、`pressure_outlets_ = True` 与 `humidity_reference_ = auto`，首小时在第 `614` 步满足[带树建筑群原始判据](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/windAroundBuildings_CFDHAM_veg/system/air/fvSolution)。修正压力初始残差为 `4.38e-4`，低于 `1e-3`，其余空气输运方程均低于 `1e-4`，其中湍动能为 `9.94e-5`，叶温子循环末次相对残差为 `3.87e-6`。保持默认网格和气象序列将 `Hours` 调至 `24`，自零时连续推进至 `86400 s`，全部 `24` 个小时均达标，空气域每小时迭代 `144` 至 `868` 次，合计 `10,593` 次。第 `7` 小时迭代次数最多，横向速度与湍动能在迭代中先波动后回落；逐小时末步的修正压力、横向速度和比湿初始残差最大值分别为 `4.98e-4`、`9.99902e-5` 与 `9.99582e-5`。第 `21` 小时蒸腾停止后，在引入 `humidityDatum` 零差分解验证机制前该小时迭代 `2000` 次比湿初始残差仍停留在 `8.50e-3`，而当前求解器在第 `318` 步即达判据；两次计算写出的各单元比湿一致，`5,665` 个有效测点的平均风速相差约 `0.09%`，单点最大风速差为 `0.126 m/s`，分析局部风速峰值时仍应核查对应位置的迭代稳定性。

下文耗时记录、残差表、质量通量审计以及第 `6` 节的全部流场切片与固体剖面取自早期 `30` 步空气迭代上限的历史归档配置，旨在与上游教程的 `30` 步默认控制设置对照。开展正式定量分析时应以当前画布的 `2000` 步收敛配置运行。在该 `30` 步归档配置下，端到端总耗时 `168.39 s`，其中 `bfUrbanHAM` CPU 时间 `72.88 s`，墙钟时间 `78 s`；前 `10.60 s` 完成 `air` 稳态流场、叶温与辐射更新，后 `62.27 s` 完成两块超 `35` 万单元固体域的非稳态推进。

在 `30` 步 SIMPLE 迭代中，每步调用 `simplifiedVegetation` 子迭代 `6` 至 `8` 次，将叶温 `Tl` 相对残差压至 $7.0 \times 10^{-5}$ 至 $9.6 \times 10^{-5}$。第 `30` 步末各方程最终残差达 $10^{-4}$ 至 $10^{-6}$ 量级，局部连续性误差 `3.58e-06`，全局瞬时误差 `1.40e-06`，但 $p _ {\text{rgh}}$ 的 `4.84e-02` 与 $w$ 的 `8.93e-02` 初始残差仍位于 `1e-2` 量级，属 `30` 步截断上限下的未完全收敛状态。归档记录的空气域残差见下表。

| 空气域变量 | 第 1 步初始残差 | 第 16 步初始残差 | 第 30 步初始残差 | 第 30 步最终残差 |
| :--- | :---: | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `7.48e-03` | `5.37e-03` | `5.44e-06` |
| $U_y$ | `1.00e+00` | `2.65e-02` | `2.04e-02` | `2.05e-05` |
| $U_z$ | `1.00e+00` | `1.92e-02` | `1.96e-02` | `2.85e-05` |
| $p _ {\text{rgh}}$ | `9.35e-01` | `5.81e-02` | `4.84e-02` | `1.89e-04` |
| $h$ | `3.72e-02` | `9.25e-03` | `6.42e-03` | `2.70e-06` |
| $w$ | `1.00e+00` | `1.53e-02` | `8.93e-02` | `2.52e-04` |
| $k$ | `1.00e+00` | `2.98e-02` | `2.38e-02` | `6.82e-05` |
| $\varepsilon$ | `9.28e-01` | `3.12e-02` | `1.10e-02` | `2.22e-05` |

第 `30` 步的 `w` 初始残差为 `8.93e-02`，高于第 `16` 步的 `1.53e-02`。同一步线性求解的最终残差虽降到 `2.52e-04`，仍需检查后续迭代中的变化。下文夜间湿度增量很小，比较树群前后的水汽含量前，应统一空气迭代次数，并核对迎风与背风测点的差值是否稳定。

对 `3600/air/phi` 积分核查，`west` 进气流量 `-515,498.13 kg/s`，`east` 出流 `+391,899.66 kg/s`，`north` 出流 `+63,701.45 kg/s`，`south` 出流 `+59,939.10 kg/s`，总出流 `+515,540.21 kg/s`。`top`、`ground` 与 `buildings` 通量为零。净质量误差 `+42.08 kg/s`，相对进流量为 `8.16e-05`。

两块固体域各自自 `dt = 6.0 s` 递增至 `maxDeltaT = 100.0 s`，经 `47` 个子步抵达 `3600 s`，末步 `75.35 s`，并每隔 `600 s` 刷新一次 `vegetation` 长波换热通量。每子步经 `2` 次 Picard 迭代将 $p_c$ 最终残差降至 `1.38e-19`， $T_s$ 最终残差降至 `5.68e-16`。

## 5. 行人高度与冠层中部的采样

第四阶段采用独立后置采样管线，支持随时调整高度 `Slice Z (m)`、切换场量或更改色标，无需重算主程序。

![解耦行人高度平面采样网格、多时间步探针序列与 Ladybug 预览 Grasshopper 局部画布](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/gh_snippet_04_post_probe_and_preview.png)

上排名为 `Slice Origin` 的 `Construct Point` 由 `X = 0`、`Y = 0` 与滑块 `Slice Z (m) = 1.5` 定义原点，范围 `0.5` 至 `20.0 m`。经 `XY Plane`、`Rectangle` 的 `0 To 250` 与 `0 To 180`、`Boundary Surfaces` 及 `Mesh Surface` 离散为 `7,200` 个 `2.5 m` 面元，分段 `U = 100`、`V = 72`。

下排将 `Probe Mesh` 连入 `BF Post Probe Grid` 的 `_geo` 端口，命名 `_name_ = section`，面板 `_fields_` 列出 `U`、`T`、`w`。`BF Probe Series` 汇入 `case_dir` 与 `probe_cloud`，设 `region_ = air`，开启 `Run Probe` 完成采样。

`7,200` 个探针中心点中，落入 `25` 栋建筑内部的 `1,535` 个点按原索引留白，其余 `5,665` 个有效点写入帧文件。

`List Item` 与 `Hour Index` 选第 `0` 帧 `t = 3600 s` 送入 `BF Load Probe Result`。配合 `Field`、`color_mode_ = 1`、`LB Color Range` 索引 `0` 与 `LB Legend Parameters`，经 `LB Preview VisualizationSet` 预览。其中 `color_mode_` 共支持 `0` 单元常色、`1` 连续平滑、`2` 格心点与 `3` 邻域平滑四种着色模式。

## 6. 树群附近的热湿分布与材料剖面

### 6.1 行人高度与树冠中层空间对比

以下三张云图对齐画布 `LB Color Range 0` 色带与 `color_mode = 1` 连续模式，导出 `Z = 1.5 m` 平面 `5,665` 个有效流体点与 `1,535` 个建筑留白，并叠加 `25` 栋建筑基底轮廓与 `12` 株合院树冠绿色虚线投影圆。

![街区行人高度空气速度幅值分布图与合院树群轮廓叠加](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/field_U.svg)

![街区行人高度空气温度分布图与合院树群轮廓叠加](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/field_T.svg)

![街区行人高度空气水汽比湿分布图与树群蒸腾增湿羽流](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/field_w.svg)

`t = 3600 s` 时各功能分区在 `Z = 1.5 m` 与树冠中层 `Z = 7.0 m` 的统计结果列于下表。

| 空间功能分区（有效点数） | `Z = 1.5 m` 均值 $\lvert\mathbf{U}\rvert$ | `Z = 1.5 m` 均值 $T$ | `Z = 1.5 m` 最大 $w$ | `Z = 7.0 m` 均值 $\lvert\mathbf{U}\rvert$ | `Z = 7.0 m` 均值 $T$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 全采样面（`5,665`） | `1.267 m/s` | `20.65 °C` | `0.00745299 kg/kg` | `2.898 m/s` | `14.39 °C` |
| 西侧迎风前区 $x < 25$（`630`） | `1.367 m/s` | `20.76 °C` | `0.00744764 kg/kg` | `3.585 m/s` | `13.73 °C` |
| 南北开敞通风廊道（`1,600`） | `1.507 m/s` | `22.09 °C` | `0.00744979 kg/kg` | `4.311 m/s` | `14.05 °C` |
| 西南开敞街谷 $x \in [60, 85]$（`119`） | `1.807 m/s` | `20.37 °C` | `0.00744769 kg/kg` | `3.627 m/s` | `14.13 °C` |
| 树群冠层投影正下方（`66`） | `1.052 m/s` | `19.49 °C` | `0.00744768 kg/kg` | `1.472 m/s` | `13.98 °C` |
| 树群下风紧邻区 $x \in (110, 125]$（`48`） | `1.499 m/s` | `17.54 °C` | `0.00744801 kg/kg` | `1.937 m/s` | `14.46 °C` |
| 街区中段背风街巷 $x \in [125, 145]$（`128`） | `0.911 m/s` | `19.36 °C` | `0.00744798 kg/kg` | `1.754 m/s` | `14.40 °C` |
| 东侧建筑群近尾流 $x > 235$（`409`） | `1.012 m/s` | `21.79 °C` | `0.00745271 kg/kg` | `2.922 m/s` | `14.47 °C` |

在 `field_U.svg` 中，西南角高层塔楼间狭管加速使局部风速峰值达 `6.367 m/s`，西南开敞通道均值 `1.807 m/s`。合院树群下方受围合建筑与树冠拖曳叠加作用，行人高度均速降至 `1.052 m/s`，较西南通道衰减 `41.8%`。 $z = 7.0\text{ m}$ 冠层中层均速由开敞廊道 `4.311 m/s` 降至 `1.472 m/s`，降幅 `65.9%`，气流沿南向偏转，平均 $U_y = -0.981\text{ m/s}$。

在 `field_T.svg` 中，第 `1` 小时夜间 `01:00` 行人高度紧贴初始 `26.85 °C` 暖地面，均温 `20.65 °C`，高于 $z = 7.0\text{ m}$ 的 `14.39 °C`。建筑下洗与树冠扰动将高空冷空气卷吸至地面，合院广场均温 `18.77 °C`，树群下风侧降至 `17.54 °C`，较南北开敞廊道 `22.09 °C` 低 `3.3` 至 `4.5 K`。暖建筑背风死角局部最高 `26.84 °C`。

全空气域 `256` 个树冠单元叶温 $T_l$ 均值 `13.97 °C`，合 `287.12 K`，范围 `13.37` 至 `15.79 °C`，与冠层中层气温 `13.98 °C` 接近。夜间短波为零使气孔阻力 $r_s$ 升至均值 `1,718.9 s/m`，范围 `1,662.2` 至 `1,869.0 s/m`，超过最小气孔阻力 `150 s/m` 的 `11` 倍。

迎风区的水汽含量为 `0.00744764 kg/kg`。行人高度与冠层中部的峰值分别为 `0.00745299` 和 `0.00745329 kg/kg`，换算后仅比迎风区高 `0.00535` 和 `0.00565 g/kg`。读湿度图时应先看色标跨度。现有记录能定位这组小幅差异，尚不足以把它全部归因于夜间蒸腾。

对 `3600/vegetation/qr` 通量统计显示，`ground` 平均净长波通量 `-70.35 W/m²`，最大散热 `-105.26 W/m²`。遮蔽处散热缓和至 `-13.22 W/m²`。

`buildings` 均值 `-51.72 W/m²`，范围 `-103.67` 至 `-5.95 W/m²`。`air_to_vegetation` 均值 `+4.42 W/m²`，范围 `-43.62` 至 `+29.28 W/m²`，顶部向夜空失热，底部吸收地面与墙体长波辐射。

### 6.2 双层墙体与显式覆写地基剖面

基于 `3600/buildings` 与 `3600/ground` 全部 `357,392` 个三棱柱单元，下方双联剖面图展示 `t = 3600 s` 沿法向深度的平均温度 $T_s$ 包络带与含湿量 $w_s$ 分布。

![建筑双层保温墙体与显式覆写双层地基在3600秒时的法向温度与含湿量剖面图](assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg/field_ham_profiles.svg)

| 多孔固体区域（构造来源） | 外耦合表面 $T_s$ 均值（范围） | 背面或底面 $T_s$ 均值 | 外层毛细压力 $p_c$ 均值 | 外层含湿量 $w_s$ | 内层或下层含湿量 $w_s$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `buildings`（`BF HAM Set`） | `19.61 °C`（`14.62` 至 `24.72 °C`） | `22.46 °C`（室内面） | `-1.0140e+07 Pa` | `7.82 kg/m³`（砖） | `38.80 kg/m³`（保温） |
| `ground`（`BF HAM Region`） | `17.17 °C`（`15.54` 至 `23.93 °C`） | `10.00 °C`（定温底面） | `-1.0000e+07 Pa` | `119.66 kg/m³`（混凝土） | `32.36 kg/m³`（土壤） |

`buildings` 外表面均温由 `26.85 °C` 降至 `19.61 °C`，开阔屋顶最低 `14.62 °C`，背风院墙保持 `24.72 °C`。

`0.10 m` 砖体 `5` 层温度向内回升为 `20.51 → 22.20 → 23.80 → 25.09 → 25.88 °C`。`0.08 m` 保温层 $\lambda_1 = 0.034\text{ W/(m}\cdot\text{K)}$ 阻断冷浪，两层中心为 `25.25 → 25.23 °C`，内表面均值 `22.46 °C`。

`ground` 外表面均温降至 `17.17 °C`，遮蔽处最暖 `23.93 °C`，远场最冷 `15.54 °C`。`0.10 m` 混凝土 `3` 层由浅至深升至 `19.14 → 22.53 → 24.89 °C`。跨过 $z = -0.10\text{ m}$ 进入 `1.90 m` 土壤 `7` 层后，各单元中心维持在 `26.66 °C` 左右，底面 $z = -2.00\text{ m}$ 固定于 `10.00 °C`。

从地面剖面可数出混凝土 `3` 层、土壤 `7` 层。再回到建筑剖面，最外侧仍为 `5` 层砖，内部是保温层。两处一起核对，才能确认局部设置作用在 `ground` 上，同时保留了 `buildings` 的默认构造。

两套固体的材料交界面毛细压力 $p_c$ 保持连续，建筑砖表层降至 `-1.014e+07 Pa`，交界面过渡至 `-1.001e+07 Pa`；地面维持在 `-1.000e+07 Pa` 附近。体积含湿量 $w_s$ 在界面处随材料特征曲线阶跃，`buildings` 由 `7.82` 至 `7.86 kg/m³` 跃至 `38.80 kg/m³`，`ground` 由 `119.66 kg/m³` 跃至 `32.36 kg/m³`。

> [!NOTE]
> 本页记录只覆盖夜间第一个小时。分析日照条件下的蒸腾时，可把 `Hours` 调到 `12`，用 `times` 确认正午帧，再从同一批树冠单元读取叶温、气孔阻力和水汽含量，和首小时逐项比较。

## 参考文献

- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).
- Manickathan, L., Defraeye, T., Allegrini, J., Derome, D., & Carmeliet, J. (2018). *Parametric study of the influence of environmental factors and tree properties on the transpirative cooling effect of trees*. Agricultural and Forest Meteorology, 248, 259–274. DOI: [`10.1016/j.agrformet.2017.10.014`](https://doi.org/10.1016/j.agrformet.2017.10.014).
- Janssen, H., Blocken, B., & Carmeliet, J. (2007). *Conservative modelling of the moisture and heat transfer in building components under atmospheric excitation*. International Journal of Heat and Mass Transfer, 50(5–6), 1128–1140. DOI: [`10.1016/j.ijheatmasstransfer.2006.06.048`](https://doi.org/10.1016/j.ijheatmasstransfer.2006.06.048).

## 相关页面

- [建筑群 SnappyHexMesh 与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)
- [街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

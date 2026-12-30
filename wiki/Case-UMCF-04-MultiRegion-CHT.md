# 室外空气与土壤多区域共轭传热微气候工作流

城市近地层微气候的热环境演化由空气对流、植被蒸腾以及下垫面土壤导热蓄热共同决定。在单区域室外模拟中，如 [蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)，地表通常简化为固定壁温或指定热通量边界，无法直接求解深层恒温土壤对地表温度的热汇调节作用。

OpenFOAM Foundation v13 的 `foamMultiRun` 多区域框架允许将流体微气候区域与固体导热区域纳入同一算例。Butterfly-Next 在 Grasshopper 画布中把运行 `urbanMicroclimate` 的空气域与运行 `solid` 的地下土壤域装配在一起，通过共形 `coupledTemperature` 交界面实现双向热流耦合。

本文围绕 Grasshopper 案例 [`examples/grasshopper/umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh`](../examples/grasshopper/umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh) 展开。全文依次记录双区域共轭传热控制方程、流体与固体区构建、联合母块拆分机制、双区域网格质检，以及界面热连续性与行人高度微气候结果。若进一步计入多孔固体内的液态水迁移，可参阅 [街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)。

## 1. 物理问题与共轭传热方程

### 计算域几何与热湿边界

本算例由上部空气微气候区域 `air` 与下部地下土壤固体区域 `ground_solid` 垂直叠合构成。联合母块覆盖 $x \in [0, 20]\text{ m}$、 $y \in [0, 8]\text{ m}$ 与 $z \in [-1, 8]\text{ m}$，流固水平交界面位于 $z = 0.0\text{ m}$。上部空气区占据 $z \in [0, 8]\text{ m}$，流体体积 `1,280.0 m³`。下部土壤区占据 $z \in [-1, 0]\text{ m}$，固体体积 `160.0 m³`。

空气区左侧入口 `inlet` 位于 $x = 0\text{ m}$，给定均匀来流速度 $\mathbf{u} _ {\text{in}} = (2.50, 0.00, 0.00)\text{ m/s}$、气温 $T _ {\text{in}} = 303.15\text{ K}$ 即 `30.0 °C` 与初始比湿 $w_0 = 0.010\text{ kg} _ v/\text{kg} _ a$。右侧出口 `outlet` 位于 $x = 20\text{ m}$，采用零表压防回流出口，参考回流温度 `30.0 °C`。顶面 `top` 及前后侧面 `front`、`back` 均设为 `symmetryPlane`。

土壤区采用预设材料 `soil`，密度 $\rho_s = 1{,}600\text{ kg/m}^3$、定容比热容 $C_v = 1{,}100\text{ J/(kg}\cdot\text{K)}$、各向同性导热系数 $\kappa_s = 1.2\text{ W/(m}\cdot\text{K)}$，对应典型中等湿度黏壤土的工程热物性参考值。区域初温为 `24.0 °C`，含 $z = -1.0\text{ m}$ 底面在内的外边界维持 `20.0 °C` 固定低温热汇。

### 空气区域微气候控制方程

稳态多区域求解中，上部 `air` 区域运行 `urbanMicroclimate` 模块，采用 `heRhoThermo`、`incompressiblePerfectGas` 与带大气粗糙壁面处理的标准 $k\text{-}\varepsilon$ 湍流模型。方程组联立求解连续性、动量、显焓 $h$ 与空气水汽比湿 $w$。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + S_{\text{solar}} + S_{\text{lat}}, \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot (D_{\text{eff}} \nabla w) + S_w$$

贴近交界面 `air_to_ground_solid` 的第一层空气单元承受太阳短波加热与草地蒸腾冷却。`solarLoadModel` 将辐照度 $I _ {\text{solar}} = 500.0\text{ W/m}^2$ 按面元面积 $A_i$ 折算为体积热源 $P _ {\text{solar}, i} = I _ {\text{solar}} A_i$，`160 m²` 地表总短波功率为 `80,000 W`。`simpleGrass` 设定草高 $h_g = 0.1\text{ m}$、叶面积指数 $\text{LAI} = 2.0$、土壤含水率 $\theta_s = 0.5$ 与夏季典型草地气孔阻力参考值 $r_s = 200\text{ s/m}$，空气动力学阻力为 $r_a = 131.035\sqrt{h_g / |\mathbf{u} _ c|}$，其中 `131.035` 为基于叶片与冠层层流边界层传质关联式的经验常数（量纲 $\text{s}^{1/2}/\text{m}$）。汽化潜热取 $\lambda = 2.5 \times 10^6\text{ J/kg}$，蒸散公式前沿系数 `0.5` 为有效蒸发面积与单面气孔经验折减因子。

$$h_{cm} = \frac{\rho_a R_a}{p R_v (r_a + r_s)}, \qquad \dot{m}_{v,i} = 0.5\thinspace\theta_s\thinspace\text{LAI}\thinspace h_{cm}\max\big(p_{v,\text{sat}}(T_c) - p_v,\thinspace 0\big)\thinspace A_i, \qquad Q_{\text{lat}, i} = -\lambda \dot{m}_{v,i}$$

### 固体导热与交界面连续条件

下部 `ground_solid` 区域运行 `solid` 模块，采用 `heSolidThermo`、`constIsoSolid` 与 `eConst` 热物性，稳态下求解傅里叶热传导方程。

$$\nabla \cdot (\kappa_s \nabla T_s) = 0$$

在共形配对壁面 `air_to_ground_solid` 与 `ground_solid_to_air` 上， $z = 0\text{ m}$ 处的 `coupledTemperature` 边界条件强制维持两侧温度与法向热流连续。

$$T_{\text{air}}\big|_{z = 0^+} = T_{\text{solid}}\big|_{z = 0^-}, \qquad -\kappa_{\text{eff,air}} \frac{\partial T_{\text{air}}}{\partial z}\Big|_{z = 0^+} = -\kappa_s \frac{\partial T_{\text{solid}}}{\partial z}\Big|_{z = 0^-}$$

离散格式中，界面温度按流体侧热导权重 $K _ {\text{air}}$ 与固体侧权重 $K _ {\text{solid}}$ 调和加权求得。后处理阶段在距地表 `1.5 m` 处依据 Bröde 等（2012）六阶多项式模型计算室外空间 UTCI。行人高度风速按中性大气对数风廓线公式 $\ln((10 + z_0)/z_0) / \ln((1.5 + z_0)/z_0)$ 折算至 `10 m` 参考高度，默认系数 `1.5` 对应开阔草地 $z_0 \approx 0.03\text{ m}$（理论比值约 `1.48`），即 $v _ {10} = \max(0.5,\thinspace 1.5\thinspace v _ {\text{ped}})$，其中 `0.5 m/s` 下限为 Bröde 等（2012）多项式的有效风速下界。相对湿度由比湿换算，平均辐射温度 $\text{MRT} = 42.0\text{ °C}$ 是用于演示室外热舒适评估的人为设定夏季晴日辐射背景值，并非耦合辐射求解所得结果；需要耦合太阳辐射计算空间 `MRT` 时可参阅 [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)。

## 2. 流体边界与土壤固体区构建

### 空气区域外围边界

在米制 Rhino 8 文档中打开 [`UMCF_04_multiRegion_foamMultiRun_CHT.gh`](../examples/grasshopper/umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh) 后，全部运行开关默认关闭。画布第一组 `1 :: Fluid Boundaries & Solid Ground Slab` 并行定义空气区外围五张边界面与地下 `1 m` 土壤固体区。

![空气流体边界与地下土壤固体区 Grasshopper 局部画布](assets/umcf-04-multiregion-cht/gh_snippet_01_air_faces_and_solid_region.png)

左侧三条泳道配置空气外边界。第一泳道调用 `BF Boundary Condition`，设置 `_bc_type_ = VelocityInletBC`、速度面板 `2.50, 0.00, 0.00` 连入 `velocity_`、气温面板 `30.0` 连入 `temperature_c_`，输出接入 `BF Face._bc_`。位于 $x = 0\text{ m}$ 的矩形面接入 `_geo`，`_name_` 设为 `inlet`。

第二泳道配置 `PressureOutletBC`，参考温度 `30.0 °C`，赋给 $x = 20\text{ m}$ 的 `outlet` 矩形面。第三泳道创建 `SymmetryBC`，将顶面与前后侧面三张 Brep 合并接入 `BF Face._geo`，多行面板赋值 `top`、`front` 与 `back`，`_type_` 设为 `Symmetry`。空气底面 $z = 0\text{ m}$ 在多区域网格拆分阶段自动生成 `air_to_ground_solid` 共轭壁面。

### 地下土壤固体区域定义

画布右侧 `BF Solid Region` 声明地下导热实体。面板 `ground_solid` 接入 `_name` 端口，占据 $z \in [-1, 0]\text{ m}$ 的封闭长方体 Brep `Ground Slab (-1..0m)` 接入 `_geo` 端口以提取 SI `cellZone` 包围盒。材料面板 `soil` 接入 `_material_` 端口载入默认土壤物性。

下方参数面板分别设定初温 `_init_temp_c_ = 24.0 °C`、深层固定外温 `outer_temp_c_ = 20.0 °C` 与端口参数 `heat_flux_ = 350.0 W/m²`。需要如实说明的是，`BF Solid Region` 当前将 `heat_flux_` 记录于 `RegionSpec.surface_heat_flux_w_m2` 字段，而在多区域字典写出阶段，交界面 `coupledTemperature` 仅查询 `interface_heat_flux_w_m2`、`heat_flux_w_m2` 或 `qs` 字段，因而当前写出结果为无附加界面热源的连续交界面，实际地表 `500.0 W/m²` 短波热源系通过空气侧 `constant/air/solarLoadProperties` 注入。输出的强类型 `region` 对象传至下游多区域配方组件。

### 三维构型与纵剖拓扑

下方两图由 Ladybug Tools 无头管线导出三维轴测图与过中心面 $y = 4.0\text{ m}$ 的 `XZ` 纵剖图，展示空气风道、采样框、共轭交界面与地下土壤层的叠合关系。

![双区域共轭传热计算域三维轴测边界拓扑图](assets/umcf-04-multiregion-cht/geom_bc_iso.svg)

![中心面 Y 等于 4 米纵剖双区域边界与热质交换拓扑图](assets/umcf-04-multiregion-cht/geom_section_xz.svg)

上部 `20 m` 乘 `8 m` 乘 `8 m` 空气风道左侧入口吹入 `2.5 m/s`、`30 °C` 暖风。琥珀色框为距地 `1.5 m` 的行人采样网 `air_z15`。下部土褐色 `ground_solid` 实体位于翠绿色交界面 `air_to_ground_solid` 下方。交界面同时承担 `500 W/m²` 短波辐射加热、草地蒸腾增湿吸热与向 `20 °C` 土壤底面传导散热。

## 3. 联合母块与多区域配方装配

### 联合母块网格与基础模型

画布第二组 `2 :: Mesh, UMCF and direct multi-region solve` 用单一母块覆盖空气与土壤的并集空间，确保拆分后交界面网格节点共形对齐。

![联合母块背景网格配置与基础模型装配 Grasshopper 局部画布](assets/umcf-04-multiregion-cht/gh_snippet_02_blockmesh_and_model.png)

左侧 `BF BlockMesh Settings` 接收最小角点 `_min_pt = (0, 0, -1)` 与最大角点 `_max_pt = (20, 8, 8)`，各向同性步长 `_cell_size_ = 1.0 m`。网格沿三轴划分为 `20` 乘 `8` 乘 `9` 共 `1,440` 个立方六面体。其中 $z \in [-1, 0]\text{ m}$ 含 `1` 层土壤单元共 `160` 个， $z \in [0, 8]\text{ m}$ 含 `8` 层空气单元共 `1,280` 个，两者在 $z = 0\text{ m}$ 共享重合节点与面片。

右侧 `BF Model` 接收第一组五张空气外边界 `faces_` 与上述 `block_mesh` 配置，设定 `_study_type_ = umcf` 与 `_name_ = umcf_04_cht`，输出基础 CFD 模型。

### 地表特征挂载与多区域配方

![草地蒸散与太阳辐射特征挂载及多区域求解装配 Grasshopper 局部画布](assets/umcf-04-multiregion-cht/gh_snippet_03_umcf_props_and_multiregion.png)

左侧两条并行支路均面向共轭补丁 `air_to_ground_solid`。上方 `BF UMCF Surface Props` 设定 `_land_cover_ = grass`、`_lai_ = 2.0` 与 `_moisture_ = 0.5`，草高保持默认 `0.1 m`。下方 `BF UMCF Surface Props` 设定 `_land_cover_ = solar_load` 与 `_solar_flux_ = 500.0 W/m²`。

两支路经 `Merge` 连入 `BF UMCF Properties.features_`，配合 `_init_humidity_ = 0.010 kg/kg`、`_ref_temp_c_ = 30.0 °C` 与 `_end_time_ = 20.0` 完成空气区字典配置。空气区稳态欠松弛因子沿用 `p_rgh = 0.3` 与其余变量 `0.5` 以稳定浮力及辐射热源耦合迭代；`20` 步上限是为缩短多区域教学示例运行时间而设定的默认演示步数，实际工程模拟应调大迭代上限直至残差收敛至 `1e-4` 量级。

最右侧 `BF MultiRegion Recipe` 汇总装配双区域算例。`_model` 接收携带地表特征的 UMCF 模型，`_solid_regions` 接收 `ground_solid` 固体对象。

右侧参数指定流体区域名 `_fluid_name_ = air`、流体模块 `_fluid_solver_ = urbanMicroclimate`、流体包围盒 `_fluid_box_ = Air Box (0..8m)` 覆盖 `[0, 20] × [0, 8] × [0, 8] m`，以及初温 `_init_temp_c_ = 30.0 °C`、稳态开关 `_steady_ = True` 与总步数 `_end_time_ = 20.0`。

> [!NOTE]
> 在本多区域写出管线中，画布上 `BF Solid Region` 的 `heat_flux_ = 350.0 W/m²` 仅保存在固体区域对象的 `surface_heat_flux_w_m2` 属性中，未映射至交界面 `qs` 条目，空气区与土壤区的 `0/<region>/T` 共轭交界面在当前版本下均写出为无附加界面热源的 `coupledTemperature` 连续边界。实际地表 `500.0 W/m²` 短波热源通过空气侧 `constant/air/solarLoadProperties` 注入近壁层并联动激活 `simpleGrass` 蒸腾模型。

### 自动化分区与求解流程

`BF MultiRegion Recipe` 的 `run_` 端口支持三态控制，`False` 或 `0` 保持待机不求解，`True` 或 `1` 启动带实时残差监控的交互式终端窗口，`2` 为静默后台运行。将 `run_` 设为 `True` 后，组件写出包含 `regionSolvers { air urbanMicroclimate; ground_solid solid; }` 的 OpenFOAM v13 算例。

随后自动执行 `blockMesh` 生成联合母块、`createZones` 划分单元集、`splitMeshRegions -cellZonesOnly -noFields` 拆分为两个共形区域，并对两区分别运行 `checkMesh` 与 `foamMultiRun` 求解。

## 4. 模型检核、共形网格与求解特征

### 检核链路与双区剖面网格

画布第三组 `3 :: Validation and solver status` 与第四组 `4 :: Per-Region CheckMesh, LoadMesh & PostProcess` 前半段负责模型验证、分区网格质检与剖面载入。

![模型验证、双区域独立网格质检与空气切片加载 Grasshopper 局部画布](assets/umcf-04-multiregion-cht/gh_snippet_04_validate_and_dual_checkmesh.png)

左侧 `BF MultiRegion Recipe` 输出的 `model` 分送至 `BF Visualize by BC` 与 `BF Validate Model`，验证开关 `Validate` 置为 `True`。

右侧同一 `case_dir` 引出三条支路。上方两枚 `BF Check Mesh` 的 `region_` 端口分别设为 `air` 与 `ground_solid`，独立审核两套 `polyMesh`。下方 `BF Load Mesh` 将 `region_` 设为 `air`，并接入原点 `(10, 4, 4)`、法向 `(0, -1, 0)` 的纵剖平面 `Slice Y=4`。

下图由 ParaView 无头渲染 `Surface With Edges` 平行投影模式载入 `/air/internalMesh` 与 `/ground_solid/internalMesh` 并沿 $y = 4.0\text{ m}$ 剖切导出。浅蓝单元为空气区，土褐单元为土壤区，翠绿水平线为配对共轭交界面。

![过中心面 Y 等于 4 米的双区域共形网格全剖面 ParaView 渲染图](assets/umcf-04-multiregion-cht/mesh_full.png)

![流固共轭交界面 Z 等于 0 米附近节点共形对齐特写 ParaView 渲染图](assets/umcf-04-multiregion-cht/mesh_zoom.png)

### 网格指标与补丁面数

特写视图显示交界面两侧 `1.0 m` 立方六面体网格竖向边线在 $z = 0\text{ m}$ 处逐一对齐且无悬挂节点。经 `checkMesh -region` 检查，两区全部指标零缺陷通过。双区质量统计与补丁面数汇总如下两表。

| 网格质量指标 | `air` 空气区域 | `ground_solid` 土壤区域 |
| :--- | :---: | :---: |
| 六面体单元数 | `1,280` | `160` |
| 总面数 | `4,224` | `668` |
| 内部面数 | `3,456` | `292` |
| 总顶点数 | `1,701` | `378` |
| 最大与平均非正交角 | `0.000°` | `0.000°` |
| 最大扭曲度 | `5.01e-17` | `5.01e-17` |
| 最大长宽比 | `1.000` | `1.000` |
| 最小单元体积 | `1.000 m³` | `1.000 m³` |
| 失败检查数 | `0` | `0` |

| 所属区域 | 补丁名称 | 补丁类型 | 面数 |
| :--- | :--- | :---: | :---: |
| `air` | `inlet` | `patch` | `64` |
| `air` | `outlet` | `patch` | `64` |
| `air` | `front` 与 `back` | `symmetryPlane` | 各 `160` |
| `air` | `top` | `symmetryPlane` | `160` |
| `air` | `air_to_ground_solid` | `mappedWall` | `160` |
| `ground_solid` | `inlet` 与 `outlet` | `patch` | 各 `8` |
| `ground_solid` | `front` 与 `back` | `symmetryPlane` | 各 `20` |
| `ground_solid` | `ground` | `wall` | `160` |
| `ground_solid` | `ground_solid_to_air` | `mappedWall` | `160` |

### 子模型激活与残差演变

在 `EndTime = 20` 步设定下，`foamMultiRun` 总耗时约 `7.52 s`，核心求解 CPU 时间 `0.24 s`。

日志确认 `air` 区域加载了总短波功率 `80,000 W` 的 `solarLoadModel metadata` 与 `grassModel simpleGrass`，后者总潜热吸收 `-17,786.7 W`，总水汽释放速率 `0.007115 kg/s`。各变量在第 `1`、`10` 与 `20` 步的初始残差见下表。

| 求解变量 | 所属区域 | 第 1 步残差 | 第 10 步残差 | 第 20 步残差 |
| :--- | :---: | :---: | :---: | :---: |
| $U_x$ | `air` | `1.00e+00` | `1.65e-01` | `1.50e-01` |
| $U_y$ | `air` | `1.00e+00` | `2.56e-01` | `1.25e-01` |
| $U_z$ | `air` | `1.00e+00` | `3.07e-01` | `3.44e-01` |
| $p _ {\text{rgh}}$ | `air` | `8.08e-01` | `2.91e-01` | `5.13e-01` |
| $h$ | `air` | `1.00e+00` | `3.62e-02` | `1.72e-02` |
| $w$ | `air` | `1.00e+00` | `3.24e-02` | `1.73e-02` |
| $k$ | `air` | `1.00e+00` | `1.15e-01` | `4.95e-02` |
| $\varepsilon$ | `air` | `4.96e-01` | `1.22e-01` | `3.55e-02` |
| $e$ | `ground_solid` | `1.00e+00` | `3.52e-02` | `1.26e-02` |

第 `20` 步 `air` 区域质量通量 `phi` 积分显示，入口 `inlet` 流量为 `-186.33472 kg/s`，出口 `outlet` 流量为 `+186.33437 kg/s`，净差 `-0.00035 kg/s`，相对守恒误差 `0.00019%`。热量、水汽与固体内能残差降至 `1.26e-02` 至 `1.73e-02` 量级。

## 5. 解耦空气区后处理与预览

### 区域探针与结果加载

画布第四组后半段面向 `air` 区域执行解耦采样，提取距地表 `1.5 m` 行人高度的速度、气温与比湿场。

![解耦空气区后处理采样与空间 UTCI 预览 Grasshopper 局部画布](assets/umcf-04-multiregion-cht/gh_snippet_05_post_utci_preview.png)

上排将 $z = 1.50\text{ m}$ 处的规则网格 `Air Slice z=1.5` 接入 `BF Post Probe Grid` 的 `_geo` 端口。采样网覆盖 $x \in [2.0, 18.0]\text{ m}$ 与 $y \in [1.5, 6.5]\text{ m}$，规格 `32` 乘 `10`，含 `320` 个边长 `0.5 m` 的面元。标识 `_name_` 设为 `air_z15`，字段面板填入 `U`、`T` 与 `w` 接入 `_fields_`。

生成的 `probe_cloud` 连入 `BF Run PostProcess` 的 `samplers_` 端口，`solution` 接入 `_case_dir`，端口 `region_` 设为 `air` 以触发 `foamPostProcess -region air`。

`BF Load Probe Result` 读取 `result_json`，下拉列表 `Field` 切换速度、气温与比湿，面板 `0.33` 连入 `vector_scale_` 端口控制箭头比例。该组件的 `color_mode_` 端口支持 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波四种显示模式，本算例采用 `1` 以平滑展示流场与温度梯度。

### 共享色标与热舒适切换

下排值列表 `Colors` 选中索引 `1` 对应的 `Nuanced` 连续色带（区别于索引 `0` 的 `Original` 色带），经 `LB Color Range` 与 `LB Legend Parameters` 生成统一色标 `leg_par`。`BF Spatial UTCI` 读取 `BF Load Probe Result.result`，将 `_mrt_c_` 设为人为设定的辐射背景值 `42.0 °C`，风速折算系数保持默认 `1.5`，逐点计算相对湿度与空间 UTCI。

原生 `Stream Filter` 标签为 `Layer`，在 `Show` 控制下切换图层并送入 `LB Preview VisualizationSet`，配合 `LB Legend 2D Parameters` 与 `Metric` 列表输出视口图像。

## 6. 共轭界面特征与行人高度微气候

### 双区域温度场与界面连续性

以下四张云图均采用 `Nuanced` 色带与连续顶点插值模式 `color_mode = 1`。首先展示过中心面 $y = 4.0\text{ m}$、纵跨 $z \in [-1.0, 8.0]\text{ m}$ 的空气与土壤合并共轭温度纵剖图。

![中心面 Y 等于 4 米跨空气与土壤双区域共轭温度场纵剖云图](assets/umcf-04-multiregion-cht/field_T_cht_xz.svg)

下部 `ground_solid` 土壤层内，温度由底面 `20.0 °C` 热汇向上升至 $z = 0\text{ m}$ 交界面的 `27.63 °C` 至 `29.66 °C`。左右两端 $x = 0\text{ m}$ 与 $x = 20\text{ m}$ 附近受侧面 `20.0 °C` 固定外温影响形成二维角部低温区。

上部 `air` 空气层内，交界面温度低于 `30.0 °C` 来流。但 `80,000 W` 短波功率扣除 `-17,786.7 W` 草地蒸腾潜热冷却与 `1,778.9 W` 土壤向下导热后，仍有约 `60.4 kW` 净显热进入近地空气层。在 $z = 0.5\text{ m}$ 至 `2.5 m` 间形成沿流向增厚的热边界层，最高气温达 `32.39 °C`。

对 `air_to_ground_solid` 与 `ground_solid_to_air` 上 `160` 组配对共形面元进行核对，第 `20` 步两侧界面温差的区域均值仅 `0.020 K`。上游至中游 $x \in [0.5, 5.5]\text{ m}$ 差异低于 `0.001 K`，最大偏差 `0.079 K` 位于出口端 $x = 19.5\text{ m}$。

调和权重因子 `valueFraction` 均值分别为空气侧 `0.3422` 与土壤侧 `0.6578`，两者互补之和为 `1.0000`，对应近壁空气湍流有效热导率约为土壤导热系数的 `1.92` 倍。

| 流向位置 $x$ | 土壤中心 $T_s$ | 界面 $T _ {\text{solid}}$ | 界面 $T _ {\text{air}}$ | 空气 $z = 0.5\text{ m}$ 气温 | 土壤导热 $q_s$ |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `0.5 m` | `22.73 °C` | `27.63 °C` | `27.63 °C` | `30.13 °C` | `11.77 W/m²` |
| `2.5 m` | `24.09 °C` | `28.27 °C` | `28.27 °C` | `30.38 °C` | `10.02 W/m²` |
| `5.5 m` | `24.30 °C` | `28.59 °C` | `28.60 °C` | `30.76 °C` | `10.31 W/m²` |
| `9.5 m` | `24.51 °C` | `29.02 °C` | `29.04 °C` | `31.30 °C` | `10.82 W/m²` |
| `14.5 m` | `24.76 °C` | `29.55 °C` | `29.54 °C` | `32.12 °C` | `11.49 W/m²` |
| `19.5 m` | `23.23 °C` | `29.09 °C` | `29.02 °C` | `32.34 °C` | `14.06 W/m²` |

| 高度 $z$ | 所属区域 | $x = 2.5\text{ m}$ 温度 | $x = 10.5\text{ m}$ 温度 | $x = 17.5\text{ m}$ 温度 |
| :---: | :---: | :---: | :---: | :---: |
| `-1.0 m` | 土壤底面 | `20.00 °C` | `20.00 °C` | `20.00 °C` |
| `-0.5 m` | `ground_solid` | `24.09 °C` | `24.57 °C` | `24.74 °C` |
| `0.0 m` | 共轭交界面 | `28.27 °C` | `29.15 °C` | `29.60 °C` |
| `0.5 m` | `air` 近壁层 | `30.38 °C` | `31.46 °C` | `32.36 °C` |
| `1.5 m` | `air` 行人高度 | `30.01 °C` | `30.33 °C` | `30.39 °C` |
| `2.5 m` | `air` 中下层 | `30.00 °C` | `30.10 °C` | `30.12 °C` |
| `4.5 m` | `air` 中高层 | `30.00 °C` | `30.02 °C` | `30.04 °C` |
| `7.5 m` | `air` 顶层 | `30.00 °C` | `30.01 °C` | `30.04 °C` |

全交界面土壤顶部向下导热通量在 `10.02 W/m²` 至 `14.14 W/m²` 之间，均值 `11.12 W/m²`，总导入功率 `1,778.9 W`。土壤底面 $z = -1.0\text{ m}$ 向下导出的平均热通量为 `10.38 W/m²`，总导出功率 `1,660.4 W`，两端流量差为 `6.7%`。

### 行人高度切片与沿程统计

以下三图为 `air_z15` 探针网在 $z = 1.50\text{ m}$ 高度上的气温、比湿与空间 UTCI 水平切片图，覆盖 $x \in [2, 18]\text{ m}$ 与 $y \in [1.5, 6.5]\text{ m}$ 共 `320` 点，气流自左向右流过。

![行人高度 Z 等于 1.5 米空气温度 T 水平切片图](assets/umcf-04-multiregion-cht/field_T_z15.svg)

![行人高度 Z 等于 1.5 米水汽比湿 w 水平切片图](assets/umcf-04-multiregion-cht/field_w_z15.svg)

![行人高度 Z 等于 1.5 米空间 UTCI 热舒适水平切片图](assets/umcf-04-multiregion-cht/field_UTCI_z15.svg)

全平面 `320` 点以及上游 $x \in [2, 7]\text{ m}$、中游 $x \in (7, 13]\text{ m}$ 与下游 $x \in (13, 18]\text{ m}$ 三个沿程区段的统计汇总如下两表。

| 行人高度物理量 | 最小值 | 平均值 | 最大值 |
| :--- | :---: | :---: | :---: |
| 风速大小 $\lVert\mathbf{U}\rVert$ | `2.188 m/s` | `2.408 m/s` | `2.520 m/s` |
| 空气温度 $T$ | `30.043 °C` | `30.387 °C` | `30.705 °C` |
| 水汽比湿 $w$ | `0.010005 kg/kg` | `0.010049 kg/kg` | `0.010088 kg/kg` |
| 相对湿度 $\text{RH}$ | `36.57%` | `37.10%` | `37.68%` |
| 空间 $\text{UTCI}$ | `30.11 °C` | `30.56 °C` | `31.11 °C` |

| 沿程区段 | 点数 | 平均 $\lVert\mathbf{U}\rVert$ | 平均 $T$ | 平均 $w$ | 平均 $\text{RH}$ | 平均 $\text{UTCI}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 上游区 | `100` | `2.512 m/s` | `30.097 °C` | `0.010012 kg/kg` | `37.59%` | `30.15 °C` |
| 中游区 | `120` | `2.460 m/s` | `30.403 °C` | `0.010051 kg/kg` | `37.08%` | `30.50 °C` |
| 下游区 | `100` | `2.240 m/s` | `30.659 °C` | `0.010082 kg/kg` | `36.65%` | `31.04 °C` |

### 温湿分布与 UTCI 沿程演化

太阳短波与草地蒸腾释放的热量和水汽经湍流扩散输运至 `1.5 m` 高度。沿流向气温由上游均值 `30.097 °C` 升至下游峰值 `30.705 °C`，比湿由 `0.010005 kg/kg` 累积至 `0.010088 kg/kg`。贴地近壁层 $z = 0.5\text{ m}$ 处比湿升至 `0.010302 kg/kg`。

在出口附近 $x \in [16, 18]\text{ m}$ 处，气温与比湿较 $x \approx 15\text{ m}$ 峰值略微回落，原因在于底部 `ground_solid` 受右侧 `20.0 °C` 固定外温冷却并叠加出口抽吸效应。升温引起饱和水汽压增幅大于水汽分压增幅，相对湿度沿程由 `37.59%` 缓降至 `36.65%`。

粗糙边界层持续消耗动量，行人高度风速由上游均值 `2.512 m/s` 衰减至下游 `2.240 m/s`。风速降低叠加下游气温升高 `0.56 °C`，使 `MRT = 42.0 °C` 背景下的 UTCI 由上游 `30.11 °C` 单调升至下游 `31.11 °C`，沿程增幅 `1.00 °C`。按 UTCI 热应激十级分类，全部 `320` 个采样点均处于 `26 °C` 至 `32 °C` 的 `Moderate Heat Stress` 区间。

> [!NOTE]
> 本算例采用 `1.0 m` 各向同性背景网格，地下土壤层在垂向上仅含 `1` 层单元，以线性分段近似导热温度梯度。稳态求解总步数为教学演示默认值 `20` 步。第 `20` 步时热量、水汽与固体内能残差位于 `1.26e-02` 至 `1.73e-02` 量级，空气速度与压力残差仍位于 `1.25e-01` 至 `5.13e-01` 量级，实际工程计算应调大迭代步数直至各区域残差收敛至 `1e-4` 量级。土壤模型为纯导热固体，未包含多孔介质液态水迁移与相变潜热过程。

## 参考文献

- Bröde, P., Fiala, D., Błażejczyk, K., Holmér, I., Jendritzky, G., Kampmann, B., Tinz, B., & Havenith, G. (2012). *Deriving the operational procedure for the Universal Thermal Climate Index (UTCI)*. International Journal of Biometeorology, 56(3), 481–494. DOI: [`10.1007/s00484-011-0454-1`](https://doi.org/10.1007/s00484-011-0454-1).
- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).
- OpenFOAM Foundation. (2025). *OpenFOAM v13 User Guide: Multi-region Conjugate Heat Transfer (`foamMultiRun` and `coupledTemperature`)*. OpenFOAM Foundation Ltd.

## 相关页面

- [蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)
- [街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

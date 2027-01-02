# 案例总览

本页按物理专题汇总全部 38 组 Grasshopper 案例文件、对应手册页面与底层求解器。初次使用时可先阅读对应文档导言以明确核验目标与物理前提，再下载同行画布运行。表中状态列仅反映文档编写完成情况；具体算例达到的物理时刻、收敛审计结果、网格局限与可比指标均在各篇结果分析中单独说明。

全部画布说明见[案例目录](../examples/grasshopper/README.md)，页面、画布与图件目录的机器可读映射维护在[案例注册表](case_registry.json)中。

## 通道与绕流基准

本组五项二维基准均使用 `BF Extruded Mesh` 将平面四边形网格沿展向挤出单层。建议先由 `benchmark-04` 核对充分发展直通道的抛物线速度剖面与沿程运动压降，再在 `benchmark-05` 中检验变截面收缩通道的连续性守恒与喉部加速。关注钝体受力与尾流特性时，可由 `benchmark-01` 起步，在 `benchmark-03` 中改变截面几何，或在 `benchmark-02` 中提高雷诺数并依据升力时程测定涡脱落周期。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `benchmark-01` | [`benchmarks/01_cylinder_steady.gh`](../examples/grasshopper/benchmarks/01_cylinder_steady.gh) | [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) | `incompressibleFluid` | 已完成 |
| `benchmark-02` | [`benchmarks/02_cylinder_shedding.gh`](../examples/grasshopper/benchmarks/02_cylinder_shedding.gh) | [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md) | `incompressibleFluid` | 已完成 |
| `benchmark-03` | [`benchmarks/03_square_post.gh`](../examples/grasshopper/benchmarks/03_square_post.gh) | [稳态方柱绕流](Case-Benchmark-03-Square-Post.md) | `incompressibleFluid` | 已完成 |
| `benchmark-04` | [`benchmarks/04_plane_poiseuille.gh`](../examples/grasshopper/benchmarks/04_plane_poiseuille.gh) | [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md) | `incompressibleFluid` | 已完成 |
| `benchmark-05` | [`benchmarks/05_constricted_duct.gh`](../examples/grasshopper/benchmarks/05_constricted_duct.gh) | [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md) | `incompressibleFluid` | 已完成 |

## 经典 CFD 流场

本组覆盖建筑与通风工程中六类典型流动机理。`classic-01` 与 `classic-02` 均包含边界层分离与回流结构，前者依据近壁速度换向定位台阶再附点，后者通过多组高度剖面辨识顶棚贴附射流与室内主回流。`classic-03` 在三维弯管横截面上解析离心力诱导的二次流；`classic-04` 与 `classic-06` 分别研究封闭空腔自然对流与开口中庭浮力混合对流；`classic-05` 则将观测面置于行人高度，评估高层建筑群周边的下洗与加速效应。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `classic-01` | [`classics/01_backward_step.gh`](../examples/grasshopper/classics/01_backward_step.gh) | [二维后向台阶流动](Case-Classic-01-Backward-Step.md) | `incompressibleFluid` | 已完成 |
| `classic-02` | [`classics/02_annex20_slot.gh`](../examples/grasshopper/classics/02_annex20_slot.gh) | [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md) | `incompressibleFluid` | 已完成 |
| `classic-03` | [`classics/03_square_elbow.gh`](../examples/grasshopper/classics/03_square_elbow.gh) | [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md) | `incompressibleFluid` | 已完成 |
| `classic-04` | [`classics/04_heated_cavity.gh`](../examples/grasshopper/classics/04_heated_cavity.gh) | [封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md) | `fluid` | 已完成 |
| `classic-05` | [`classics/05_tower_district.gh`](../examples/grasshopper/classics/05_tower_district.gh) | [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md) | `incompressibleFluid` | 已完成 |
| `classic-06` | [`classics/06_roof_lantern.gh`](../examples/grasshopper/classics/06_roof_lantern.gh) | [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md) | `fluid` | 已完成 |

## 综合工作流

本组演示从单一流场走向气候统计与多软件耦合的端到端流程。`workflow-01` 与 `workflow-04` 依次展示如何由单风向风洞绕流风速比过渡至结合逐时风玫瑰频率的多风向行人风舒适度评估。`workflow-02` 与 `workflow-03` 分别读取 EnergyPlus 逐面壁温与 Radiance 短波辐照度，呈现外部建筑性能模拟结果按表面与时刻映射至 CFD 边界的耦合机制。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `workflow-01` | [`01_outdoor_wind_tunnel_and_lawson.gh`](../examples/grasshopper/01_outdoor_wind_tunnel_and_lawson.gh) | [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md) | `incompressibleFluid` | 已完成 |
| `workflow-02` | [`02_indoor_carbonfly_co2_and_hb_energy.gh`](../examples/grasshopper/02_indoor_carbonfly_co2_and_hb_energy.gh) | [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md) | `multicomponentFluid` | 已完成 |
| `workflow-03` | [`03_outdoor_umcf_microclimate_and_radiance.gh`](../examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh) | [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md) | `urbanMicroclimate` | 已完成 |
| `workflow-04` | [`04_wind_rose_pedestrian_comfort.gh`](../examples/grasshopper/04_wind_rose_pedestrian_comfort.gh) | [多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md) | `incompressibleFluid` | 已完成 |

## Carbonfly 室内通风与热舒适

本组围绕 OpenFOAM Foundation v13 `multicomponentFluid` 展开室内 $\mathrm{CO_2}$ 扩散与热舒适建模。`carbonfly-01` 与 `carbonfly-02` 的 a、b 两组分别对照瞬态稀释过程与稳态平衡状态。自然通风算例中，`carbonfly-03a` 允许单一窗面按浮力与压力场自动形成双向进排流，`carbonfly-03b` 预先划分固定进排风区，`carbonfly-03c` 则将窗外空气包围盒一并纳入计算域，选用前应先明确窗面流向是由求解器求得还是由边界条件指定。

`carbonfly-04` 在同一流场上对照清醒与睡眠双节点热舒适模型，`carbonfly-05` 解析正弦周期呼吸相位与口部通量，`carbonfly-06` 与 `carbonfly-09` 分别考察制冷分体空调与等温落地风扇两类室内闭式再循环边界。已有求解目录时，`carbonfly-07` 针对 `carbonfly-03a` 执行多监测点时序与七套 IAQ 标准评估，`carbonfly-08` 针对 `carbonfly-01a` 提取垂直切片热力图与分级统计，两份后处理画布对应不同的房间几何与算例目录。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `carbonfly-01a` | [`carbonfly/01a_simple_mech_vent_transient.gh`](../examples/grasshopper/carbonfly/01a_simple_mech_vent_transient.gh) | [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-01b` | [`carbonfly/01b_simple_mech_vent_steadystate.gh`](../examples/grasshopper/carbonfly/01b_simple_mech_vent_steadystate.gh) | [机械通风混合室稳态求解](Case-Carbonfly-01b-Mech-Vent-Steady.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-02a` | [`carbonfly/02a_simple_mech_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/02a_simple_mech_vent_human_lod0_transient.gh) | [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-02b` | [`carbonfly/02b_simple_mech_vent_human_lod0_steadystate.gh`](../examples/grasshopper/carbonfly/02b_simple_mech_vent_human_lod0_steadystate.gh) | [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-03a` | [`carbonfly/03a_simple_nat_vent_human_lod0_transient.gh`](../examples/grasshopper/carbonfly/03a_simple_nat_vent_human_lod0_transient.gh) | [自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-03b` | [`carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh`](../examples/grasshopper/carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh) | [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-03c` | [`carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh`](../examples/grasshopper/carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh) | [单侧平开窗与室外包围盒](Case-Carbonfly-03c-Nat-Vent-BoundingBox.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-04` | [`carbonfly/04_thermal_comfort_Gagge_two_node_model.gh`](../examples/grasshopper/carbonfly/04_thermal_comfort_Gagge_two_node_model.gh) | [双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-05` | [`carbonfly/05_dynamic_respiration.gh`](../examples/grasshopper/carbonfly/05_dynamic_respiration.gh) | [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-06` | [`carbonfly/06_split_ac_recirc_transient.gh`](../examples/grasshopper/carbonfly/06_split_ac_recirc_transient.gh) | [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md) | `multicomponentFluid` | 已完成 |
| `carbonfly-07` | [`carbonfly/07_postprocessing_points.gh`](../examples/grasshopper/carbonfly/07_postprocessing_points.gh) | [多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md) | `foamPostProcess` | 已完成 |
| `carbonfly-08` | [`carbonfly/08_postprocessing_heatmap.gh`](../examples/grasshopper/carbonfly/08_postprocessing_heatmap.gh) | [垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md) | `foamPostProcess` | 已完成 |
| `carbonfly-09` | [`carbonfly/09_fan_recirc_transient.gh`](../examples/grasshopper/carbonfly/09_fan_recirc_transient.gh) | [落地扇等温等浓度回流](Case-Carbonfly-09-Fan-Recirc-Transient.md) | `multicomponentFluid` | 已完成 |

## UMCF 微气候与多区域传热

前三项案例均采用单空气域 `urbanMicroclimate` 求解器，依次在街谷中引入草地蒸散与太阳辐射热源、三维树冠阻力与蒸散，并在蓝绿庭院内计算行人高度的空间 UTCI。若需显式求解地下土壤内部的温度梯度与交界面热流传递，`umcf-04` 改用 `foamMultiRun` 将空气域与土壤固体域分区联立求解，并在耦合法向交界面上核验温度连续性与传热方向。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `umcf-01` | [`umcf/UMCF_01_streetCanyon_CFD_grass.gh`](../examples/grasshopper/umcf/UMCF_01_streetCanyon_CFD_grass.gh) | [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md) | `urbanMicroclimate` | 已完成 |
| `umcf-02` | [`umcf/UMCF_02_streetCanyon_vegetation.gh`](../examples/grasshopper/umcf/UMCF_02_streetCanyon_vegetation.gh) | [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md) | `urbanMicroclimate` | 已完成 |
| `umcf-03` | [`umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh`](../examples/grasshopper/umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh) | [蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md) | `urbanMicroclimate` | 已完成 |
| `umcf-04` | [`umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh`](../examples/grasshopper/umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh) | [多区域空气土壤共轭传热](Case-UMCF-04-MultiRegion-CHT.md) | `foamMultiRun` | 已完成 |

## UMCF 官方教程复刻

本组遵循 `urbanMicroclimateFoam-tutorials` 的递进教学体系，在 OpenFOAM Foundation v13 上调用 `bfUrbanHAM` 执行 24 小时气象强迫模拟。`umcf-tut-01` 至 `umcf-tut-04` 从固定壁温纯空气域逐步引入多孔建筑围护与地面热湿耦合、草地蒸散以及 Room 级构造与树冠植被；`umcf-tut-05` 与 `umcf-tut-06` 转向基于 `snappyHexMesh` 的建筑群网格，演示批量指定热湿构造、单独覆写地面材料及叠加树群植被。比较昼夜热湿响应时，须先核对两份结果对应相同的气象强迫时刻。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `umcf-tut-01` | [`umcf_tutorials/01_streetCanyon_CFD.gh`](../examples/grasshopper/umcf_tutorials/01_streetCanyon_CFD.gh) | [街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md) | `bfUrbanHAM` | 已完成 |
| `umcf-tut-02` | [`umcf_tutorials/02_streetCanyon_CFDHAM.gh`](../examples/grasshopper/umcf_tutorials/02_streetCanyon_CFDHAM.gh) | [街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md) | `bfUrbanHAM` | 已完成 |
| `umcf-tut-03` | [`umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh`](../examples/grasshopper/umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh) | [街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md) | `bfUrbanHAM` | 已完成 |
| `umcf-tut-04` | [`umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh`](../examples/grasshopper/umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh) | [街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md) | `bfUrbanHAM` | 已完成 |
| `umcf-tut-05` | [`umcf_tutorials/05_windAroundBuildings_CFDHAM.gh`](../examples/grasshopper/umcf_tutorials/05_windAroundBuildings_CFDHAM.gh) | [建筑群 SnappyHexMesh 与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md) | `bfUrbanHAM` | 已完成 |
| `umcf-tut-06` | [`umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh`](../examples/grasshopper/umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh) | [建筑群局部 HAM 与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md) | `bfUrbanHAM` | 已完成 |

## 相关页面

- [手册首页](Home.md)
- [建模与核验方法](Guide-Methodology.md)

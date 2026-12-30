# 案例总览

本页按物理场景分类索引 [`examples/grasshopper/`](../examples/grasshopper/README.md) 中的全部 Grasshopper 案例及其对应的文档页面、求解器类型与编写状态。全部条目的结构化元数据同步维护于 [`case_registry.json`](case_registry.json)。

## 通道与绕流基准

本组案例采用原生 Grasshopper 二维分块四边形网格与 `BF Extruded Mesh` 单层挤出工作流，面向低雷诺数层流槽道、钝体稳态绕流、周期脱涡卡门涡街以及曲壁收缩管道问题，便于将升阻力系数、Strouhal 数与速度剖面同解析解或文献基准对照。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `benchmark-01` | [`benchmarks/01_cylinder_steady.gh`](../examples/grasshopper/benchmarks/01_cylinder_steady.gh) | [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) | `incompressibleFluid` | 已完成 |
| `benchmark-02` | [`benchmarks/02_cylinder_shedding.gh`](../examples/grasshopper/benchmarks/02_cylinder_shedding.gh) | [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md) | `incompressibleFluid` | 已完成 |
| `benchmark-03` | [`benchmarks/03_square_post.gh`](../examples/grasshopper/benchmarks/03_square_post.gh) | [稳态方柱绕流](Case-Benchmark-03-Square-Post.md) | `incompressibleFluid` | 已完成 |
| `benchmark-04` | [`benchmarks/04_plane_poiseuille.gh`](../examples/grasshopper/benchmarks/04_plane_poiseuille.gh) | [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md) | `incompressibleFluid` | 已完成 |
| `benchmark-05` | [`benchmarks/05_constricted_duct.gh`](../examples/grasshopper/benchmarks/05_constricted_duct.gh) | [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md) | `incompressibleFluid` | 已完成 |

## 经典 CFD 流场

本组案例涵盖分离再附、槽口贴附射流、三维弯管二次流、封闭热方腔自然对流、高层街区行人风环境与天窗中庭混合对流六类代表性流动现象，依次引入湍流闭合、三维网格加密与热浮力求解。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `classic-01` | [`classics/01_backward_step.gh`](../examples/grasshopper/classics/01_backward_step.gh) | [二维后向台阶流动](Case-Classic-01-Backward-Step.md) | `incompressibleFluid` | 已完成 |
| `classic-02` | [`classics/02_annex20_slot.gh`](../examples/grasshopper/classics/02_annex20_slot.gh) | [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md) | `incompressibleFluid` | 已完成 |
| `classic-03` | [`classics/03_square_elbow.gh`](../examples/grasshopper/classics/03_square_elbow.gh) | [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md) | `incompressibleFluid` | 已完成 |
| `classic-04` | [`classics/04_heated_cavity.gh`](../examples/grasshopper/classics/04_heated_cavity.gh) | [封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md) | `fluid` | 已完成 |
| `classic-05` | [`classics/05_tower_district.gh`](../examples/grasshopper/classics/05_tower_district.gh) | [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md) | `incompressibleFluid` | 已完成 |
| `classic-06` | [`classics/06_roof_lantern.gh`](../examples/grasshopper/classics/06_roof_lantern.gh) | [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md) | `fluid` | 已完成 |

## 综合工作流

本组案例将流体仿真与 Ladybug Tools 生态的其他分析引擎衔接起来，展示室外风洞与 Lawson 舒适度评估、室内 Carbonfly 与 EnergyPlus `.sql` 壁温耦合、室外 UMCF 与 Radiance 短波辐射耦合以及多风向圆形风洞风玫瑰分析。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `workflow-01` | [`01_outdoor_wind_tunnel_and_lawson.gh`](../examples/grasshopper/01_outdoor_wind_tunnel_and_lawson.gh) | [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md) | `incompressibleFluid` | 已完成 |
| `workflow-02` | [`02_indoor_carbonfly_co2_and_hb_energy.gh`](../examples/grasshopper/02_indoor_carbonfly_co2_and_hb_energy.gh) | [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md) | `multicomponentFluid` | 已完成 |
| `workflow-03` | [`03_outdoor_umcf_microclimate_and_radiance.gh`](../examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh) | [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md) | `urbanMicroclimate` | 已完成 |
| `workflow-04` | [`04_wind_rose_pedestrian_comfort.gh`](../examples/grasshopper/04_wind_rose_pedestrian_comfort.gh) | [多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md) | `incompressibleFluid` | 已完成 |

## Carbonfly 室内通风与热舒适

本组案例围绕 OpenFOAM Foundation v13 的 `multicomponentFluid` 求解器展开，覆盖机械通风、自然通风与室外包围盒、LOD0 参数化人体、周期正弦呼吸、分体空调与落地扇回流映射、双节点清醒与睡眠热舒适以及独立的监测点与切片热力图后处理。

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

本组案例基于本地编译的 `liburbanMicroclimate.so` 与 OpenFOAM v13 `foamMultiRun`，分别考察街谷草地蒸散、树冠阻力和潜热交换、蓝绿庭院空间 UTCI 分布以及空气与土壤双区域共轭传热。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `umcf-01` | [`umcf/UMCF_01_streetCanyon_CFD_grass.gh`](../examples/grasshopper/umcf/UMCF_01_streetCanyon_CFD_grass.gh) | [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md) | `urbanMicroclimate` | 已完成 |
| `umcf-02` | [`umcf/UMCF_02_streetCanyon_vegetation.gh`](../examples/grasshopper/umcf/UMCF_02_streetCanyon_vegetation.gh) | [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md) | `urbanMicroclimate` | 已完成 |
| `umcf-03` | [`umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh`](../examples/grasshopper/umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh) | [蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md) | `urbanMicroclimate` | 已完成 |
| `umcf-04` | [`umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh`](../examples/grasshopper/umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh) | [多区域空气土壤共轭传热](Case-UMCF-04-MultiRegion-CHT.md) | `foamMultiRun` | 已完成 |

## UMCF 官方教程复刻

本组案例复刻 `urbanMicroclimateFoam-tutorials` 的阶梯教学序列，调用移植至 OpenFOAM Foundation v13 的 `bfUrbanHAM`，由纯空气域街谷逐步引入多孔墙地热湿耦合、草地蒸散、`calcLAI` 体积树冠、建筑群 `snappyHexMesh` 以及局部 HAM 区域覆盖。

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

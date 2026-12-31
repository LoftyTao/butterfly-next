# 案例总览

每一行把 Grasshopper 文件和对应文章放在一起。初次使用可先打开文档，对照导言选择要观察的物理量，再下载同一行的画布。表中状态表示文章编写进度。计算达到的时刻、收敛情况、网格局限与可比较的量均见各篇的结果分析。

全部画布见[案例目录](../examples/grasshopper/README.md)，页面与文件的对应关系记录在[案例注册表](case_registry.json)中。

## 通道与绕流基准

先用 `04` 的抛物线剖面和压降核对直通道，随后在 `05` 缩小通流面积，检查喉部平均速度。若关心障碍物受力，可从 `01` 出发，在 `03` 改变截面形状，或在 `02` 提高雷诺数并记录升力周期。五个案例均用 `BF Extruded Mesh` 将平面四边形网格挤出一层。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `benchmark-01` | [`benchmarks/01_cylinder_steady.gh`](../examples/grasshopper/benchmarks/01_cylinder_steady.gh) | [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) | `incompressibleFluid` | 已完成 |
| `benchmark-02` | [`benchmarks/02_cylinder_shedding.gh`](../examples/grasshopper/benchmarks/02_cylinder_shedding.gh) | [非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md) | `incompressibleFluid` | 已完成 |
| `benchmark-03` | [`benchmarks/03_square_post.gh`](../examples/grasshopper/benchmarks/03_square_post.gh) | [稳态方柱绕流](Case-Benchmark-03-Square-Post.md) | `incompressibleFluid` | 已完成 |
| `benchmark-04` | [`benchmarks/04_plane_poiseuille.gh`](../examples/grasshopper/benchmarks/04_plane_poiseuille.gh) | [平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md) | `incompressibleFluid` | 已完成 |
| `benchmark-05` | [`benchmarks/05_constricted_duct.gh`](../examples/grasshopper/benchmarks/05_constricted_duct.gh) | [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md) | `incompressibleFluid` | 已完成 |

## 经典 CFD 流场

台阶和槽口送风都形成回流，前者用近壁速度换向定位再附点，后者用不同高度的速度剖面辨认射流和回流。方弯管需要观察横截面内的速度分量。热方腔和天窗中庭分别展示封闭与开口空间内的浮力效应，高层街区则将观察面移到行人高度。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `classic-01` | [`classics/01_backward_step.gh`](../examples/grasshopper/classics/01_backward_step.gh) | [二维后向台阶流动](Case-Classic-01-Backward-Step.md) | `incompressibleFluid` | 已完成 |
| `classic-02` | [`classics/02_annex20_slot.gh`](../examples/grasshopper/classics/02_annex20_slot.gh) | [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md) | `incompressibleFluid` | 已完成 |
| `classic-03` | [`classics/03_square_elbow.gh`](../examples/grasshopper/classics/03_square_elbow.gh) | [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md) | `incompressibleFluid` | 已完成 |
| `classic-04` | [`classics/04_heated_cavity.gh`](../examples/grasshopper/classics/04_heated_cavity.gh) | [封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md) | `fluid` | 已完成 |
| `classic-05` | [`classics/05_tower_district.gh`](../examples/grasshopper/classics/05_tower_district.gh) | [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md) | `incompressibleFluid` | 已完成 |
| `classic-06` | [`classics/06_roof_lantern.gh`](../examples/grasshopper/classics/06_roof_lantern.gh) | [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md) | `fluid` | 已完成 |

## 综合工作流

`01` 和 `04` 讨论如何从单一来流下的风速分布走向多风向舒适度统计。`02` 和 `03` 分别读取 EnergyPlus 壁温与 Radiance 短波辐射，适合对照外部结果如何按表面和时刻传给 CFD 模型。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `workflow-01` | [`01_outdoor_wind_tunnel_and_lawson.gh`](../examples/grasshopper/01_outdoor_wind_tunnel_and_lawson.gh) | [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md) | `incompressibleFluid` | 已完成 |
| `workflow-02` | [`02_indoor_carbonfly_co2_and_hb_energy.gh`](../examples/grasshopper/02_indoor_carbonfly_co2_and_hb_energy.gh) | [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md) | `multicomponentFluid` | 已完成 |
| `workflow-03` | [`03_outdoor_umcf_microclimate_and_radiance.gh`](../examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh) | [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md) | `urbanMicroclimate` | 已完成 |
| `workflow-04` | [`04_wind_rose_pedestrian_comfort.gh`](../examples/grasshopper/04_wind_rose_pedestrian_comfort.gh) | [多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md) | `incompressibleFluid` | 已完成 |

## Carbonfly 室内通风与热舒适

`01` 与 `02` 的 a、b 两篇分别研究随时间变化的过程和稳态平衡。`03a` 允许同一窗面双向换气，`03b` 预先划分进排风区，`03c` 将窗外空气也纳入计算域。选择时先确定窗面流向应由模型求出，还是由边界条件给定。

`04` 将同一流场送入两类热舒适模型，`05` 追踪一个呼吸周期，`06` 与 `09` 分别考察空调和风扇如何重新分配室内空气。已有解算目录时，`07` 读取 `03a` 的测点时序，`08` 读取 `01a` 的切片。两份后处理画布使用不同的房间。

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

前两篇在街谷中分别引入草地和树冠，第三篇在庭院内计算行人高度的 UTCI。三者均使用 `urbanMicroclimate`。需要求解地下温度梯度时，第四篇用 `foamMultiRun` 将空气与土壤分区，并在交界面核对传热方向。

| 编号 | Grasshopper 文件 | 文档页面 | 求解器 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| `umcf-01` | [`umcf/UMCF_01_streetCanyon_CFD_grass.gh`](../examples/grasshopper/umcf/UMCF_01_streetCanyon_CFD_grass.gh) | [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md) | `urbanMicroclimate` | 已完成 |
| `umcf-02` | [`umcf/UMCF_02_streetCanyon_vegetation.gh`](../examples/grasshopper/umcf/UMCF_02_streetCanyon_vegetation.gh) | [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md) | `urbanMicroclimate` | 已完成 |
| `umcf-03` | [`umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh`](../examples/grasshopper/umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh) | [蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md) | `urbanMicroclimate` | 已完成 |
| `umcf-04` | [`umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh`](../examples/grasshopper/umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh) | [多区域空气土壤共轭传热](Case-UMCF-04-MultiRegion-CHT.md) | `foamMultiRun` | 已完成 |

## UMCF 官方教程复刻

本组沿用 `urbanMicroclimateFoam-tutorials` 的教学顺序，在 OpenFOAM Foundation v13 上运行 `bfUrbanHAM`。`01` 至 `04` 从固定壁温逐步过渡到墙地热湿耦合、草地和体积树冠。`05` 与 `06` 转向建筑群，展示如何批量指定构造并单独覆写地面。比较昼夜差异时，先确认两份结果对应同一气象时刻。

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

# Grasshopper 案例

本目录及子目录提供 38 个 `.gh` 案例。使用前请在米制 Rhino 8 文档中安装 Ladybug Tools 与 [Butterfly-Next 的 70 个 Grasshopper 组件](../../packages/butterfly-grasshopper/README.md)。

## 约定

- 我们仅使用原生 Grasshopper、Butterfly-Next 与 Ladybug Tools 组件搭建案例，并附 `Scribble` 分组注释。
- 全部网格、求解与后处理开关默认设为 `False`。

## 运行流程

1. 在米制 Rhino 8 文档中打开目标 `.gh` 文件。
2. 按画布 `Scribble` 分组从左到右检查几何、边界、网格、求解与后处理接线。
3. 执行计算前通过 `BF Check WSL Env` 确认 WSL2 OpenFOAM Foundation v13 可用；UMCF 与 `bfUrbanHAM` 案例需预先构建对应求解器。随后启用运行开关。
4. 通过 `BF Run PostProcess` / `BF Probe Series` 与 `BF Load Probe Result` 结合 `LB Preview VisualizationSet` 查看结果。

计算完成后，对照[案例收敛判据与来源](../openfoam/convergence.md)检查日志。稳态案例需要核对各方程的初始残差，逐时热湿耦合案例需要逐个气象小时检查。瞬态脱涡案例另需检查时间步与周期响应。

## 案例索引

### 综合工作流

共 4 个案例：

| 文件 | 内容 |
| :--- | :--- |
| [`01_outdoor_wind_tunnel_and_lawson.gh`](01_outdoor_wind_tunnel_and_lawson.gh) | 室外风洞、切面/探针后处理与行人风舒适度 |
| [`02_indoor_carbonfly_co2_and_hb_energy.gh`](02_indoor_carbonfly_co2_and_hb_energy.gh) | 室内 Carbonfly CO₂ 扩散、热舒适与 HB-Energy `.sql` 耦合 |
| [`03_outdoor_umcf_microclimate_and_radiance.gh`](03_outdoor_umcf_microclimate_and_radiance.gh) | 室外 UMCF 微气候、建筑加密网格与 HB-Radiance 耦合 |
| [`04_wind_rose_pedestrian_comfort.gh`](04_wind_rose_pedestrian_comfort.gh) | 圆形风洞多风向风玫瑰与 Lawson / NEN 8100 年度行人风舒适度 |

### Carbonfly 室内 CO₂ 与热舒适

共 13 个案例，详情见 [carbonfly/README.md](carbonfly/README.md)。

| 文件 | 场景 |
| :--- | :--- |
| [`carbonfly/01a_simple_mech_vent_transient.gh`](carbonfly/01a_simple_mech_vent_transient.gh) | 机械通风混合室与中央热体，瞬态 0–300 s |
| [`carbonfly/01b_simple_mech_vent_steadystate.gh`](carbonfly/01b_simple_mech_vent_steadystate.gh) | 机械通风混合室与中央热体，稳态 2000 步 |
| [`carbonfly/02a_simple_mech_vent_human_lod0_transient.gh`](carbonfly/02a_simple_mech_vent_human_lod0_transient.gh) | 机械通风房间与 LOD0 人体，瞬态 0–300 s |
| [`carbonfly/02b_simple_mech_vent_human_lod0_steadystate.gh`](carbonfly/02b_simple_mech_vent_human_lod0_steadystate.gh) | 机械通风房间与 LOD0 人体，稳态 2000 步 |
| [`carbonfly/03a_simple_nat_vent_human_lod0_transient.gh`](carbonfly/03a_simple_nat_vent_human_lod0_transient.gh) | 自然通风动态开窗与 LOD0 人体，瞬态 0–300 s |
| [`carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh`](carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh) | 自然通风上下分区窗与 LOD0 人体，稳态 5000 步 |
| [`carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh`](carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh) | 单侧 36° 平开窗、室外包围盒与 LOD0 人体，瞬态 0–600 s |
| [`carbonfly/04_thermal_comfort_Gagge_two_node_model.gh`](carbonfly/04_thermal_comfort_Gagge_two_node_model.gh) | 双人体与 Gagge 清醒及 Yan 2022 睡眠双节点舒适度 |
| [`carbonfly/05_dynamic_respiration.gh`](carbonfly/05_dynamic_respiration.gh) | 12 bpm 正弦周期人体呼吸，瞬态 0–120 s |
| [`carbonfly/06_split_ac_recirc_transient.gh`](carbonfly/06_split_ac_recirc_transient.gh) | 分体空调回流映射、门底缝与动态呼吸，瞬态 0–180 s |
| [`carbonfly/07_postprocessing_points.gh`](carbonfly/07_postprocessing_points.gh) | 多监测点时序后处理与 7 套 IAQ 评估，对接 `03a` |
| [`carbonfly/08_postprocessing_heatmap.gh`](carbonfly/08_postprocessing_heatmap.gh) | 垂直切片热力图、风速矢量与 EN 16798-1 分级，对接 `01a` |
| [`carbonfly/09_fan_recirc_transient.gh`](carbonfly/09_fan_recirc_transient.gh) | 落地扇等温等浓度回流、门底缝与动态呼吸，瞬态 0–180 s |

### UMCF 室外微气候与多区域 CHT

共 4 个案例：

| 文件 | 场景 |
| :--- | :--- |
| [`umcf/UMCF_01_streetCanyon_CFD_grass.gh`](umcf/UMCF_01_streetCanyon_CFD_grass.gh) | 街谷草地微气候与太阳辐射热源 |
| [`umcf/UMCF_02_streetCanyon_vegetation.gh`](umcf/UMCF_02_streetCanyon_vegetation.gh) | 街谷树冠阻力与蒸散 |
| [`umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh`](umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh) | 蓝绿庭院与室外空间 UTCI |
| [`umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh`](umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh) | `foamMultiRun` 空气与土壤双区域共轭传热 |

### 通道与绕流基准

共 5 个案例，详情见 [benchmarks/README.md](benchmarks/README.md)。

- [`benchmarks/01_cylinder_steady.gh`](benchmarks/01_cylinder_steady.gh)：稳态圆柱绕流 Re 20
- [`benchmarks/02_cylinder_shedding.gh`](benchmarks/02_cylinder_shedding.gh)：非稳态圆柱脱涡 Re 100
- [`benchmarks/03_square_post.gh`](benchmarks/03_square_post.gh)：稳态方柱绕流 Re 20
- [`benchmarks/04_plane_poiseuille.gh`](benchmarks/04_plane_poiseuille.gh)：平行板抛物线入口
- [`benchmarks/05_constricted_duct.gh`](benchmarks/05_constricted_duct.gh)：弧壁收缩通道

### 经典流场

共 6 个案例，详情见 [classics/README.md](classics/README.md)。

- [`classics/01_backward_step.gh`](classics/01_backward_step.gh)：后向台阶
- [`classics/02_annex20_slot.gh`](classics/02_annex20_slot.gh)：IEA Annex 20 槽口送风
- [`classics/03_square_elbow.gh`](classics/03_square_elbow.gh)：90° 方弯管
- [`classics/04_heated_cavity.gh`](classics/04_heated_cavity.gh)：封闭热方腔自然对流
- [`classics/05_tower_district.gh`](classics/05_tower_district.gh)：高层街区行人风
- [`classics/06_roof_lantern.gh`](classics/06_roof_lantern.gh)：天窗中庭混合对流

### UMCF 官方教程复刻

共 6 个案例，详情见 [umcf_tutorials/README.md](umcf_tutorials/README.md)。

- [`umcf_tutorials/01_streetCanyon_CFD.gh`](umcf_tutorials/01_streetCanyon_CFD.gh)
- [`umcf_tutorials/02_streetCanyon_CFDHAM.gh`](umcf_tutorials/02_streetCanyon_CFDHAM.gh)
- [`umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh`](umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh)
- [`umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh`](umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh)
- [`umcf_tutorials/05_windAroundBuildings_CFDHAM.gh`](umcf_tutorials/05_windAroundBuildings_CFDHAM.gh)
- [`umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh`](umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh)

案例由 [`tools/example_builder/build_native_examples.py`](../../tools/example_builder/README.md) 生成，仅作流程模板。工程项目须独立完成网格无关性验证、收敛评估与实测标定。

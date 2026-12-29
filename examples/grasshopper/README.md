# Butterfly-Next 的 31 个 Grasshopper 案例

本目录及子目录提供 **31 个原生 Grasshopper 案例（`.gh`）**。打开前请使用米制 Rhino 8 文档，并确保已安装 **Ladybug Tools** 与本仓库的 [70 个 Grasshopper 组件](../../packages/butterfly-grasshopper/README.md)（统一位于 `Butterfly` 标签页）。

## 设计原则

- **纯原生组件构建**：全部 31 个 `.gh` 文件均由原生 Grasshopper 组件、最新版 Butterfly-Next 组件与 Ladybug Tools 组件组成，并附有清晰的 `Scribble` 流程注释。
- **零冗余载荷**：不包含任何预计算内嵌结果、原始 OpenFOAM 字典 JSON 文本或自定义 Python 建模/解析脚本。
- **安全打开**：所有网格生成、求解与后处理运行开关默认设为 `False`，打开文件不会触发任何重型计算或 WSL 子进程。

## 使用步骤

1. 在 Rhino 8 中打开米制文档，加载任一 `.gh` 文件。
2. 按画布上的 `Scribble` 分组注释从左到右浏览几何、边界/材料、网格、配方、求解与后处理链路。
3. 需要实算时，先确认 WSL2 OpenFOAM Foundation v13 环境就绪（`BF Check WSL Env`），再将对应运行开关拨为 `True`（`UMCF` / `bfUrbanHAM` 案例需预先准备对应求解器）。
4. 计算完成后使用 `BF Run PostProcess` / `BF Probe Series` 与 `BF Load Probe Result` 结合 Ladybug `LB Preview VisualizationSet` 查看结果。

---

## 案例总览（共 31 个）

### 1. 综合工作流（4 个）

| 文件 | 工作流 |
| :--- | :--- |
| [`01_outdoor_wind_tunnel_and_lawson.gh`](01_outdoor_wind_tunnel_and_lawson.gh) | 室外风洞、解耦切面/探针后处理与行人风舒适度 |
| [`02_indoor_carbonfly_co2_and_hb_energy.gh`](02_indoor_carbonfly_co2_and_hb_energy.gh) | 室内 Carbonfly CO₂ 扩散、热舒适与可选 HB-Energy `.sql` 耦合 |
| [`03_outdoor_umcf_microclimate_and_radiance.gh`](03_outdoor_umcf_microclimate_and_radiance.gh) | 室外 UMCF 微气候、建筑加密网格与可选 HB-Radiance 耦合 |
| [`04_wind_rose_pedestrian_comfort.gh`](04_wind_rose_pedestrian_comfort.gh) | 圆形风洞多风向风玫瑰求解与年度行人风舒适度（Lawson / NEN 8100） |

### 2. Carbonfly 室内 CO₂ 与热舒适（6 个）

| 文件 | 场景 |
| :--- | :--- |
| [`carbonfly/CF_01_mech_vent_mixing_room.gh`](carbonfly/CF_01_mech_vent_mixing_room.gh) | 机械通风混合室 CO₂ 与热舒适 |
| [`carbonfly/CF_02_mech_vent_manikin_lod0_gagge.gh`](carbonfly/CF_02_mech_vent_manikin_lod0_gagge.gh) | 机械通风房间 + LOD0 人体模型 + Gagge 双节点舒适 |
| [`carbonfly/CF_03_nat_vent_dynamic_window_probes.gh`](carbonfly/CF_03_nat_vent_dynamic_window_probes.gh) | 自然通风动态开窗与呼吸高度探针 |
| [`carbonfly/CF_04_dynamic_sinusoidal_respiration.gh`](carbonfly/CF_04_dynamic_sinusoidal_respiration.gh) | 正弦周期性人体呼吸羽流 |
| [`carbonfly/CF_05_split_ac_recirculation.gh`](carbonfly/CF_05_split_ac_recirculation.gh) | 分体式空调送回风映射回流 |
| [`carbonfly/CF_06_fan_recirculation.gh`](carbonfly/CF_06_fan_recirculation.gh) | 风机回流与人体呼吸区域 CO₂ 分布 |

### 3. UMCF 室外微气候与多区域 CHT（4 个）

| 文件 | 场景 |
| :--- | :--- |
| [`umcf/UMCF_01_streetCanyon_CFD_grass.gh`](umcf/UMCF_01_streetCanyon_CFD_grass.gh) | 街谷草地微气候与太阳辐射热源 |
| [`umcf/UMCF_02_streetCanyon_vegetation.gh`](umcf/UMCF_02_streetCanyon_vegetation.gh) | 街谷树冠植被阻力与蒸散 |
| [`umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh`](umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh) | 蓝绿庭院（水体、草地、日照、树冠）与室外空间 UTCI |
| [`umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh`](umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh) | `foamMultiRun` 空气与土壤双区域共轭传热（CHT） |

### 4. 通道与绕流基准（5 个）

详见 [benchmarks/README.md](benchmarks/README.md)：

- [`benchmarks/01_cylinder_steady.gh`](benchmarks/01_cylinder_steady.gh)（稳态圆柱绕流 Re 20）
- [`benchmarks/02_cylinder_shedding.gh`](benchmarks/02_cylinder_shedding.gh)（非稳态圆柱脱涡 Re 100）
- [`benchmarks/03_square_post.gh`](benchmarks/03_square_post.gh)（稳态方柱绕流 Re 20）
- [`benchmarks/04_plane_poiseuille.gh`](benchmarks/04_plane_poiseuille.gh)（平行板抛物线入口）
- [`benchmarks/05_constricted_duct.gh`](benchmarks/05_constricted_duct.gh)（弧壁收缩通道）

### 5. 六组经典流场（6 个）

详见 [classics/README.md](classics/README.md)：

- [`classics/01_backward_step.gh`](classics/01_backward_step.gh)（后向台阶）
- [`classics/02_annex20_slot.gh`](classics/02_annex20_slot.gh)（IEA Annex 20 槽口送风）
- [`classics/03_square_elbow.gh`](classics/03_square_elbow.gh)（90° 方弯管）
- [`classics/04_heated_cavity.gh`](classics/04_heated_cavity.gh)（封闭热方腔自然对流）
- [`classics/05_tower_district.gh`](classics/05_tower_district.gh)（高层街区行人风）
- [`classics/06_roof_lantern.gh`](classics/06_roof_lantern.gh)（天窗中庭混合对流）

### 6. UMCF 官方教程复刻（6 个）

详见 [umcf_tutorials/README.md](umcf_tutorials/README.md)：

- [`umcf_tutorials/01_streetCanyon_CFD.gh`](umcf_tutorials/01_streetCanyon_CFD.gh)
- [`umcf_tutorials/02_streetCanyon_CFDHAM.gh`](umcf_tutorials/02_streetCanyon_CFDHAM.gh)
- [`umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh`](umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh)
- [`umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh`](umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh)
- [`umcf_tutorials/05_windAroundBuildings_CFDHAM.gh`](umcf_tutorials/05_windAroundBuildings_CFDHAM.gh)
- [`umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh`](umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh)

---

## 相关说明

- 案例由维护脚本 [`tools/example_builder/build_native_examples.py`](../../tools/example_builder/README.md) 生成，仅作流程模板与教学演示。
- 工程项目请结合自身边界条件独立完成网格无关性验证、残差收敛评估与实测标定。

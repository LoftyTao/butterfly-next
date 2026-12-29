# Carbonfly 室内 CFD 案例（13 个）

本目录收集了 13 份与 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly/tree/main/examples) 同名对齐的室内 CFD 案例。案例由原生 Grasshopper、Butterfly-Next 与 Ladybug Tools 组件构成，并在 WSL2 `Ubuntu-24.04` / OpenFOAM Foundation v13（`foamRun -solver multicomponentFluid`）上通过 `checkMesh` 与求解/后处理验证。

上游参考：Carbonfly（Qirui Huang、Anna Langenbeck、Jérôme Frisch、Christoph van Treeck，RWTH Aachen University E3D，LGPL-3.0，`doi:10.1016/j.softx.2026.102580`）与 `pythermalcomfort`（Federico Tartarini，MIT）。

## 案例列表

| # | 文件名 | 求解模式 | 几何、边界与后处理 |
| :-: | :--- | :--- | :--- |
| 01a | [`01a_simple_mech_vent_transient.gh`](01a_simple_mech_vent_transient.gh) | 瞬态 0–300 s | 3×3×3 m 机械通风室、顶部送回风（0.5 m/s, 10 °C, 400 ppm）、中央热体（31.85 °C）、`BF Probe Series` 时序切片 |
| 01b | [`01b_simple_mech_vent_steadystate.gh`](01b_simple_mech_vent_steadystate.gh) | 稳态 2000 步 | 同 `01a` 几何与边界，稳态切片、7 套 IAQ 与 Gagge 舒适度 |
| 02a | [`02a_simple_mech_vent_human_lod0_transient.gh`](02a_simple_mech_vent_human_lod0_transient.gh) | 瞬态 0–300 s | 3.5×3.5×3 m 房间、顶部送风（0.2 m/s, 20 °C）、LOD0 人体（稳态呼气 7.2 L/min, 46000 ppm, 34.7/36.0 °C） |
| 02b | [`02b_simple_mech_vent_human_lod0_steadystate.gh`](02b_simple_mech_vent_human_lod0_steadystate.gh) | 稳态 2000 步 | 同 `02a` 几何与边界，稳态求解与后置切片 |
| 03a | [`03a_simple_nat_vent_human_lod0_transient.gh`](03a_simple_nat_vent_human_lod0_transient.gh) | 瞬态 0–300 s | 3.5×3.5×3 m 房间、南向动态开窗（`OpeningBC`: `pressureInletOutletVelocity`, 12 °C / 400 ppm）、LOD0 人体 |
| 03b | [`03b_simple_nat_vent_human_lod0_steadystate.gh`](03b_simple_nat_vent_human_lod0_steadystate.gh) | 稳态 5000 步 | 3.5×3.5×3 m 房间、上下双分区窗（`window_bottom` 进风 0.01 m/s 12 °C，`window_top` 排风）、LOD0 人体 |
| 03c | [`03c_simple_nat_vent_human_lod0_boundingbox.gh`](03c_simple_nat_vent_human_lod0_boundingbox.gh) | 瞬态 0–600 s | 7×14×7.5 m 室外包围盒（0.1 m/s, 12 °C）、0.2 m 厚墙房间、36° 单侧平开窗、`BF Refinement Region`、LOD0 人体 |
| 04 | [`04_thermal_comfort_Gagge_two_node_model.gh`](04_thermal_comfort_Gagge_two_node_model.gh) | 瞬态 0–600 s | 4×4×3 m 房间、卧姿睡眠人体（33.67/37.03 °C）与坐姿 LOD0 人体（34.44/36.89 °C），并行计算 Gagge 与 Yan (2022) 睡眠模型 |
| 05 | [`05_dynamic_respiration.gh`](05_dynamic_respiration.gh) | 瞬态 0–120 s | 4×4×3 m 房间、`flowRateInletVelocity` 正弦呼吸（12 bpm, 7.2 L/min, 46667 ppm） |
| 06 | [`06_split_ac_recirc_transient.gh`](06_split_ac_recirc_transient.gh) | 瞬态 0–180 s | 4×4×3 m 房间、分体空调机箱与 `outletMappedUniformInlet` 回流（18 °C）、门底缝与动态呼吸 |
| 07 | [`07_postprocessing_points.gh`](07_postprocessing_points.gh) | 后处理（对接 `03a`） | 3 个测点 `(1.000, 0.821, 1.000)`、`(2.546, 2.425, 1.000)`、`(1.522, 1.611, 2.496)` 的时序采样、7 套 IAQ 与 `Text Tag 3D` |
| 08 | [`08_postprocessing_heatmap.gh`](08_postprocessing_heatmap.gh) | 后处理（对接 `01a`） | `YZ` 切片（`X=1.5 m` 参数化）时序采样、矢量图、7 套 IAQ/Gagge 与 EN 16798-1（400–1600 ppm）热力图 |
| 09 | [`09_fan_recirc_transient.gh`](09_fan_recirc_transient.gh) | 瞬态 0–180 s | 4×4×3 m 房间、落地扇机身与 `fan_supply`/`fan_return` 等温等浓度回流（1.5 m/s）、门底缝与动态呼吸 |

## 说明

1. 打开时仅启用 `BF Validate Model` 与 `BF Visualize by BC`，网格、求解与后处理开关均为 `False`。
2. 画布使用米制单位。OF13 `multicomponentFluid` 求解 `CO2` 质量分数（`kg_CO2/kg_mix`），下游 `BF Carbonfly IAQ Comfort` 设置 `co2_unit_ = mass_fraction` 自动换算为 ppmv，支持 `EN`、`LEHB`、`SS`、`HK`、`UBA`、`DOSH`、`NBR`。
3. 案例由 [`tools/example_builder/build_native_examples.py`](../../../tools/example_builder/build_native_examples.py) 的 `build_all_carbonfly()` 生成。

返回 [Grasshopper 案例索引](../README.md)。

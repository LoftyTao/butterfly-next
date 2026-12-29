# 通道与绕流基准案例（5 个）

本目录提供 5 个由原生 Grasshopper、Butterfly-Next 与 Ladybug Tools 组件搭建的 `.gh` 基准案例，运行开关默认关闭。

## 案例列表

| 文件 | 物理问题 | 关键设置 |
| :--- | :--- | :--- |
| [`01_cylinder_steady.gh`](01_cylinder_steady.gh) | 稳态圆柱绕流（Re 20） | `BF Extruded Mesh`、`BF Edge Boundary`、`BF Edge Grading`、`BF Incompressible Recipe`、`BF Force Coefficients` |
| [`02_cylinder_shedding.gh`](02_cylinder_shedding.gh) | 非稳态圆柱脱涡（Re 100） | 正值 `time_step_`、`BF Read Forces`（启用 `periodic_` 统计周期与 Strouhal 数） |
| [`03_square_post.gh`](03_square_post.gh) | 稳态方柱绕流（Re 20） | 同 `01`，障碍物为方柱截面 |
| [`04_plane_poiseuille.gh`](04_plane_poiseuille.gh) | 平行板层流通道（抛物线入口） | `Rectangle` / `Mesh Surface`、`BF Velocity Profile`、`BF Extruded Mesh` |
| [`05_constricted_duct.gh`](05_constricted_duct.gh) | 弧壁收缩通道 | `Arc 3Pt` 曲壁、分段线性 `BF Velocity Profile`、`BF Extruded Mesh` |

## 流程

1. 使用 `Rectangle`、`Arc 3Pt`、`Edge Surface` 或 `Mesh Surface` 生成米制共面四边形网格与边界曲线（块方向一致）。
2. 将 `BF Inlet`（可选 `BF Velocity Profile`）、`BF Wall`、`BF Outlet` 接入 `BF Edge Boundary`。
3. 通过 `BF Edge Grading` 指定分段与首尾格宽比，由 `BF Extruded Mesh` 生成单层挤出（前后 `empty`）面与 `mesh_settings`。
4. 接入 `BF Model` → `BF Incompressible Recipe`（稳态留空 `time_step_`，非稳态填正值）。求解后使用 `BF Post Probe Grid` → `BF Probe Series` → `BF Load Probe Result` 或 `BF Read Forces` 提取结果。

## Python SDK 生成脚本

[`examples/openfoam/channel_inputs.py`](../../openfoam/channel_inputs.py) 调用 [`tools/example_builder/channel.py`](../../../tools/example_builder/channel.py) 生成 `.bfjson` 与采样请求：

```powershell
$py = ".\.venv\Scripts\python.exe"
$work = Join-Path $env:TEMP ("bf-channel-" + [guid]::NewGuid())
& $py -B examples/openfoam/channel_inputs.py $work --shape circle --mean 0.2
& $py -m butterfly openfoam solve-model "$work/model.bfjson" -o "$work/case" --ui cli
& $py -m butterfly openfoam probe-series "$work/probe.json" -o "$work/series" --ui cli
```

`--shape` 可选 `open`、`circle`、`square`、`duct`；其余选项包括 `--mean`、`--nu`、`--contraction`、`--step`、`--end`、`--divisions AROUND RADIAL WAKE`。

## 参考文献

- Schäfer, M., & Turek, S. (1996). *Benchmark Computations of Laminar Flow Around a Cylinder*. Notes on Numerical Fluid Mechanics, Vol. 52. DOI: [`10.1007/978-3-322-89849-4_39`](https://doi.org/10.1007/978-3-322-89849-4_39).

返回 [Grasshopper 案例索引](../README.md)。

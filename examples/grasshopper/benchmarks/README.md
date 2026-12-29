# 通道与绕流基准案例（5 个）

本目录的 5 个 `.gh` 文件均使用**原生 Grasshopper 几何组件**、**Butterfly-Next 组件**与 **Ladybug Tools 可视化组件**搭建，附带 `Scribble` 注释说明。文件不含任何预计算内嵌结果或自定义 Python 脚本，所有运行开关默认关闭。

## 案例列表

| 文件 | 物理问题 | 关键组件与设置 |
| :--- | :--- | :--- |
| [`01_cylinder_steady.gh`](01_cylinder_steady.gh) | 稳态圆柱绕流（Re 20） | `BF Extruded Mesh` + `BF Edge Boundary` + `BF Edge Grading` + `BF Incompressible Recipe` + `BF Force Coefficients` |
| [`02_cylinder_shedding.gh`](02_cylinder_shedding.gh) | 非稳态圆柱周期脱涡（Re 100） | 正值时间步的 `BF Incompressible Recipe` + `BF Read Forces`（启用 `periodic_` 统计周期与 Strouhal 数） |
| [`03_square_post.gh`](03_square_post.gh) | 稳态方柱绕流（Re 20） | 同 01 拓扑，障碍物替换为方柱截面，对比钝体阻力与尾迹 |
| [`04_plane_poiseuille.gh`](04_plane_poiseuille.gh) | 平行板层流通道（抛物线入口） | 原生 `Rectangle` / `Mesh Surface` + `BF Velocity Profile` + `BF Extruded Mesh` |
| [`05_constricted_duct.gh`](05_constricted_duct.gh) | 弧壁收缩通道 | 原生 `Arc 3Pt` 曲壁 + 分段线性 `BF Velocity Profile` + `BF Extruded Mesh` |

## 通用建模流程

1. **几何与分块**：使用原生 `Rectangle`、`Arc 3Pt`、`Edge Surface` 或 `Mesh Surface` 生成共面四边形网格与外边界曲线（米制单位，块方向一致）。
2. **边界与速度剖面**：用 `BF Inlet`（可叠加 `BF Velocity Profile`）、`BF Wall`、`BF Outlet` 接入 `BF Edge Boundary`。
3. **网格分级与挤出**：用 `BF Edge Grading` 指定分段数与首尾格宽比，交由 `BF Extruded Mesh` 生成单层挤出（前后为 `empty`）面列表与 `mesh_settings`。
4. **求解与后处理**：接入 `BF Model` → `BF Incompressible Recipe`（稳态留空 `time_step_`，非稳态给定正值）。完成后使用 `BF Post Probe Grid` → `BF Probe Series` → `BF Load Probe Result` 或 `BF Read Forces` 查看流场与受力曲线。

## 使用 Python SDK 生成同类算例

[`examples/openfoam/channel_inputs.py`](../../openfoam/channel_inputs.py) 使用共享几何辅助模块 [`tools/example_builder/channel.py`](../../../tools/example_builder/channel.py) 生成普通 `.bfjson` 与独立采样请求：

```powershell
$py = ".\.venv\Scripts\python.exe"
$work = Join-Path $env:TEMP ("bf-channel-" + [guid]::NewGuid())
& $py -B examples/openfoam/channel_inputs.py $work --shape circle --mean 0.2
& $py -m butterfly openfoam solve-model "$work/model.bfjson" -o "$work/case" --ui cli
& $py -m butterfly openfoam probe-series "$work/probe.json" -o "$work/series" --ui cli
```

`--shape` 支持 `open`、`circle`、`square`、`duct`，可选 `--mean`、`--nu`、`--contraction`、`--step`、`--end` 与 `--divisions AROUND RADIAL WAKE`。

## 参考文献

- Schäfer, M., & Turek, S. (1996). *Benchmark Computations of Laminar Flow Around a Cylinder*. Notes on Numerical Fluid Mechanics, Vol. 52. DOI: [`10.1007/978-3-322-89849-4_39`](https://doi.org/10.1007/978-3-322-89849-4_39).

返回 [Grasshopper 案例总览](../README.md)。

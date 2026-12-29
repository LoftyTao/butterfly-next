# butterfly-openfoam

`butterfly-next` 的 OpenFOAM 扩展包，主目标为 **OpenFOAM Foundation v13**，同时兼容 ESI（v2406 / v2412）方言。

## 核心功能

- **字典解析与方言适配**：OpenFOAM 字典 AST、格式化与解析器（`foamfile`），以及 Foundation v13 / ESI 双语法适配器（`dialect`）。
- **WSL2 执行与监控**：通过登录 Shell（`wsl -d Ubuntu-24.04 -- bash -lc`）调度 OpenFOAM，支持 Linux `ext4` 暂存（`wsl`）、算例生命周期与步骤管理（`workflow`、`case_steps`）以及纯 Python 实时残差 TUI 监控（`tui`、`monitor`）。
- **网格管线与纯 Python 检查**：`blockMesh`、`surfaceFeatures`、`snappyHexMesh`、`sector_mesh`（圆柱多风向扇区网格）、`planar`（二维挤出网格）与 `checkMesh` 报告解析（`meshing`、`checkmesh_parser`）；纯 Python ASCII / `.gz` `polyMesh` 加载与平面切片（`polymesh`，零 WSL2 依赖）。
- **算例写出与多区域 CHT**：统一 `butterfly.Model` 转 OpenFOAM 算例写出器（`writer`）与 `foamMultiRun` 多区域共轭传热支持（`multiregion`）。
- **解耦后置处理**：基于 `foamPostProcess -func` 的探针、切面与流线采样及解析（`postprocess`、`postprocess_parser`），严格保持出界/固体内点位 1:1 `NaN`/`None` 索引对齐。
- **自动扩展与 CLI**：通过 `_extend_butterfly.py` 挂载至 `model.properties.openfoam`，并提供 `butterfly openfoam` 子命令组。

## CLI

先在仓库根目录运行[室外风环境模型](../../README.md#室外风环境模型)的 Python 代码。以下命令沿用同一份模型和测点。检查环境和生成网格需要 WSL2 和 OpenFOAM Foundation 13。

<!-- example:openfoam -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam check-env
.\.venv\Scripts\python.exe -m butterfly openfoam write ./runs/urban_wind_demo/urban_wind_demo.bfjson --case-dir ./runs/of_case
.\.venv\Scripts\python.exe -m butterfly openfoam mesh ./runs/of_case --backend snappyHexMesh --stage --ui cli
```

网格生成后，可直接读取 `log.checkMesh` 和 `constant/polyMesh`，导出检查报告与 1.5 m 水平切片。

<!-- example:mesh-inspect -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam check-mesh ./runs/of_case --parse-log-only -f ./runs/checkmesh.json
.\.venv\Scripts\python.exe -m butterfly openfoam load-mesh ./runs/of_case --slice-origin 0,0,1.5 --slice-normal 0,0,1 -f ./runs/mesh_preview.json
```

确认 `checkmesh.json` 中的 `quality.passed` 为 `true` 后，用 WSL2 运行求解与采样。

<!-- example:openfoam-solve -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam run ./runs/of_case --solver incompressibleFluid --potential-init --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly openfoam postprocess ./runs/of_case --model-file ./runs/urban_wind_demo/urban_wind_demo.bfjson --stage -f ./runs/wind_results.json
```

除上述核心命令外，还提供 `solve-model`、`probe-series`、`write-multiregion`、`run-multiregion`、`run-case` 与 `solve-ham`。

## 致谢与许可证

感谢 **OpenFOAM Foundation** 提供的 **OpenFOAM v13**。本包采用 **AGPL-3.0-or-later** 许可证。

# butterfly-openfoam

本包是 `butterfly-next` 的 OpenFOAM 扩展，面向 OpenFOAM Foundation v13，常规单域算例兼顾 ESI v2406 / v2412 方言。

## 模块范围

- **字典与方言**：`foamfile` 提供字典 AST、读写与解析，`dialect` 负责 Foundation v13 与 ESI 语法适配。
- **WSL2 执行与监控**：`wsl` 经登录 Shell `wsl -d Ubuntu-24.04 -- bash -lc` 调度 OpenFOAM 并支持 `ext4` 暂存；`workflow` 与 `case_steps` 管理算例步骤；`tui` 与 `monitor` 提供纯 Python 残差监控。
- **网格与检查**：`meshing` 与 `checkmesh_parser` 覆盖 `blockMesh`、`surfaceFeatures`、`snappyHexMesh`、`sector_mesh` 圆柱扇区网格、`planar` 二维挤出网格与 `checkMesh` 解析；`polymesh` 提供可离线运行的纯 Python ASCII / `.gz` `polyMesh` 加载与切片。
- **算例写出与 CHT**：`writer` 将 `butterfly.Model` 写出为 OpenFOAM 算例；`multiregion` 支持 `foamMultiRun` 多区域共轭传热。
- **后置采样**：`postprocess` 与 `postprocess_parser` 基于 `foamPostProcess -func` 完成探针、切面与流线采样及解析，出界或固体内点位按 1:1 索引输出 `NaN`/`None`。
- **扩展与 CLI**：经 `_extend_butterfly.py` 注册 `model.properties.openfoam`，提供 `butterfly openfoam` 子命令组。

## CLI

先运行根目录[室外风环境模型](../../README.md#室外风环境模型)代码。环境检查、网格生成、求解与采样需要 WSL2 与 OpenFOAM Foundation v13。

<!-- example:openfoam -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam check-env
.\.venv\Scripts\python.exe -m butterfly openfoam write ./runs/urban_wind_demo/urban_wind_demo.bfjson --case-dir ./runs/of_case
.\.venv\Scripts\python.exe -m butterfly openfoam mesh ./runs/of_case --backend snappyHexMesh --stage --ui cli
```

读取 `log.checkMesh` 与 `constant/polyMesh`，导出检查报告和 1.5 m 水平切片：

<!-- example:mesh-inspect -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam check-mesh ./runs/of_case --parse-log-only -f ./runs/checkmesh.json
.\.venv\Scripts\python.exe -m butterfly openfoam load-mesh ./runs/of_case --slice-origin 0,0,1.5 --slice-normal 0,0,1 -f ./runs/mesh_preview.json
```

确认 `checkmesh.json` 中 `quality.passed` 为 `true` 后执行求解与采样：

<!-- example:openfoam-solve -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam run ./runs/of_case --solver incompressibleFluid --potential-init --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly openfoam postprocess ./runs/of_case --model-file ./runs/urban_wind_demo/urban_wind_demo.bfjson --stage -f ./runs/wind_results.json
```

其余子命令：`solve-model`、`probe-series`、`write-multiregion`、`run-multiregion`、`run-case`、`solve-ham`。

## 来源与许可

依赖 OpenFOAM Foundation v13。许可证：AGPL-3.0-or-later。

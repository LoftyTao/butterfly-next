# butterfly-umcf

`butterfly-next` 的城市微气候扩展包，支持 **OpenFOAM Foundation v13** 上的 `foamRun -solver urbanMicroclimate`（`liburbanMicroclimate.so`）、参数化多区域热湿耦合 `bfUrbanHAM`、多风向风玫瑰行人舒适度（Lawson LDDC / NEN 8100）与室外空间 UTCI。

## 核心功能

- **自动发现扩展**：在 `butterfly-core` 对象上注册 `model.properties.umcf`、`surface.properties.umcf` 与 `zone.properties.umcf`，与 `butterfly_schema.umcf` 严格对齐。
- **单域 `urbanMicroclimate` 写出与执行**（`writer`）：生成 `system/{controlDict, fvSchemes, fvSolution, fvConstraints, blockMeshDict}`、基础场 `0/{U, p, p_rgh, T, w, k, epsilon|omega, nut, alphat}` 与 `constant/{waterSurfaceProperties, grassProperties, soilMaterialProperties, solarLoadProperties, vegetationProperties}`，支持 `calcLAI` 与 `solarRayTracingGen` 预处理钩子。
- **参数化热湿耦合 `bfUrbanHAM` 写出**（`ham`）：直接从纯 Python `ladybug-geometry`（`Polyface3D` / `Mesh3D` / `Face3D` / `Point3D`）、多孔材料层与气象数据（内置苏黎世夏季 24 小时气象或 Ladybug EPW / 逐时序列）生成完整 OF13 多区域热湿耦合算例。构建说明见 [UMCF 热湿耦合说明](../../examples/openfoam/umcf/README.md)。
- **多风向风玫瑰与室外舒适度**（`windrose`、`study`）：支持零重划分圆柱扇区网格或按方向旋转风洞、EPW 风频分箱、速度比聚合（Lawson LDDC / NEN 8100）、比湿 `w -> RH%` 换算与室外 UTCI 计算。

## CLI

从仓库根目录生成水面通道输入并写出算例。求解前按 [butterfly-solvers](../butterfly-solvers/README.md) 构建微气候模块，用 `check-solver` 核对实际加载路径。该通道不含植被，不启用 `--calc-lai`。

```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly umcf write ./runs/umcf_demo.bfjson --case-dir ./runs/umcf_case
```

<!-- example:umcf-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly umcf run ./runs/umcf_case --stage --ui cli
```

完整子命令：`write`、`run`、`run-ham`、`calc-lai`、`wind-rose`、`wind-study`、`sample-wind`、`pack-wind`、`check-solver`。

## 致谢与许可证

感谢 **Aytac Kubilay** 等及 **ETH Zurich / Empa** 贡献者开发的 [`urbanMicroclimateFoam`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam) 与 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials)，以及 **OpenFOAM Foundation**（OpenFOAM v13）。本包采用 **AGPL-3.0-or-later** 许可证。

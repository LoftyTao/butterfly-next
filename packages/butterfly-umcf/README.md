# butterfly-umcf

本包是 `butterfly-next` 的城市微气候扩展，支持 OpenFOAM Foundation v13 上的 `foamRun -solver urbanMicroclimate`、`liburbanMicroclimate.so`、多区域热湿耦合 `bfUrbanHAM`、Lawson LDDC / NEN 8100 多风向风玫瑰行人舒适度及室外 UTCI。

## 模块范围

- **扩展注册**：挂载 `model.properties.umcf`、`surface.properties.umcf` 与 `zone.properties.umcf`，与 `butterfly_schema.umcf` 对齐。
- **单域写出与执行**：`writer` 生成 `system/{controlDict, fvSchemes, fvSolution, fvConstraints, blockMeshDict}`、初始场 `0/{U, p, p_rgh, T, w, k, epsilon|omega, nut, alphat}` 与 `constant/{waterSurfaceProperties, grassProperties, soilMaterialProperties, solarLoadProperties, vegetationProperties}`，支持 `calcLAI` 与 `solarRayTracingGen`。
- **多区域热湿耦合写出**：`ham` 从 `ladybug-geometry`、多孔材料层与气象数据生成 `bfUrbanHAM` 算例，气象输入支持内置苏黎世夏季 24 小时气象、EPW 或逐时序列。构建方式见 [UMCF 热湿耦合说明](../../examples/openfoam/umcf/README.md)。
- **风玫瑰与室外舒适度**：`windrose` 与 `study` 支持圆柱扇区网格或按方向旋转风洞、EPW 风频分箱、Lawson LDDC / NEN 8100 速度比聚合、比湿 `w -> RH%` 换算及室外 UTCI。

## CLI

求解前按 [butterfly-solvers](../butterfly-solvers/README.md) 构建微气候模块，并用 `check-solver` 核对路径。

```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly umcf write ./runs/umcf_demo.bfjson --case-dir ./runs/umcf_case
```

<!-- example:umcf-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly umcf run ./runs/umcf_case --stage --ui cli
```

子命令列表：`write`、`run`、`run-ham`、`calc-lai`、`wind-rose`、`wind-study`、`sample-wind`、`pack-wind`、`check-solver`。

## 来源与许可

参考 ETH Zurich / Empa 的 Aytac Kubilay 等维护的 [`urbanMicroclimateFoam`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam) 与 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials)，以及 OpenFOAM Foundation v13。许可证：AGPL-3.0-or-later。

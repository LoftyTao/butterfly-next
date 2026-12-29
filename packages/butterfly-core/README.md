# butterfly-core

本包是 `butterfly-next` 的核心领域库，导入名为 `butterfly`，遵循 Ladybug Tools Core SDK 规范。我们保持其为纯 Python 实现，以同时兼容 IronPython 2.7 与 CPython 3.12。

## 模块范围

- **领域模型**：`Model`、`Face` / `BoundarySurface`、`Room` / `Zone`、`RefinementRegion`、`ExtrudedLayout`，几何对象基于 `ladybug-geometry` 的 `Polyface3D`、`Mesh3D`、`Face3D` 与 `Point3D`。
- **边界与配方**：`WallBC`、`VelocityInletBC`、`PressureOutletBC`、`ABLInletBC`、`HVACInletBC`、`EmptyBC`、`CoupledThermalBC`、`VelocityProfile`、`OutdoorWindRecipe`、`IndoorAirflowRecipe`、`ForceCoefficients`。
- **网格与风洞**：`WindTunnelBuilder`、`MeshSettings`、`BlockMeshSettings`、`SnappyHexMeshSettings`。
- **后处理与评估**：`ProbeCloud`、`CuttingPlane`、`PostProcessSettings`、`ProbeResult`、`WindComfortResult`、`comfort`、`iaq`、`forces`、`resultio`。
- **扩展与 CLI**：`extensionutil` 通过 `_extend_butterfly.py` 动态加载扩展包，提供 `python -m butterfly` 入口。

## CLI

先运行 [quickstart.py](../../examples/openfoam/quickstart.py) 生成输入文件：

<!-- example:core -->
```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly info
.\.venv\Scripts\python.exe -m butterfly validate ./runs/classroom.bfjson
.\.venv\Scripts\python.exe -m butterfly translate from-hbjson ./runs/office.hbjson -f ./runs/office.bfjson
```

## 来源与许可

架构基于 Ladybug Tools 的 `ladybug-tools/butterfly`、`honeybee-core` 与 `ladybug-geometry`。许可证：AGPL-3.0-or-later。

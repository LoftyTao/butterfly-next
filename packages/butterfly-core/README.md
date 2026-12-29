# butterfly-core

`butterfly-next` 的纯 Python 核心 CFD 领域库（导入名 `butterfly`），遵循 **Ladybug Tools Core SDK** 规范，保持零 Rhino / Grasshopper、零 Pydantic、零 NumPy/VTK 运行时依赖，兼容 IronPython 2.7 与 CPython 3.12。

## 核心模块

- **几何与领域模型**：`Model`、`Face` / `BoundarySurface`、`Room` / `Zone`、`RefinementRegion`、`ExtrudedLayout`（基于纯 Python `ladybug-geometry`：`Polyface3D` / `Mesh3D` / `Face3D` / `Point3D`）。
- **边界条件与求解配方**：`WallBC`、`VelocityInletBC`、`PressureOutletBC`、`ABLInletBC`、`HVACInletBC`、`EmptyBC`、`CoupledThermalBC`、`VelocityProfile`、`OutdoorWindRecipe`、`IndoorAirflowRecipe`、`ForceCoefficients`。
- **网格与风洞**：`WindTunnelBuilder`、`MeshSettings`、`BlockMeshSettings`、`SnappyHexMeshSettings`。
- **后处理与评估**：`ProbeCloud`、`CuttingPlane`、`PostProcessSettings`、`ProbeResult`、`WindComfortResult`、`comfort`、`iaq`、`forces`、`resultio`。
- **扩展加载与 CLI**：通过 `extensionutil` 动态发现并加载已安装扩展（`_extend_butterfly.py`），提供根命令 `python -m butterfly`。

## CLI

在仓库根目录执行 [快速开始中的输入生成脚本](../../examples/openfoam/quickstart.py)，然后运行以下命令。

<!-- example:core -->
```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly info
.\.venv\Scripts\python.exe -m butterfly validate ./runs/classroom.bfjson
.\.venv\Scripts\python.exe -m butterfly translate from-hbjson ./runs/office.hbjson -f ./runs/office.bfjson
```

## 致谢与许可证

遵循 **Ladybug Tools**（`ladybug-tools/butterfly`、`honeybee-core`、`ladybug-geometry`）Core SDK 架构约定，采用 **AGPL-3.0-or-later** 许可证。

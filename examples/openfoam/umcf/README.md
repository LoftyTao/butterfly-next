# UMCF 热湿耦合（`bfUrbanHAM`）与 OpenFOAM Foundation v13

[6 个 Grasshopper UMCF 官方教程复刻](../../grasshopper/umcf_tutorials/README.md) 与本目录的 Python 示例 [`plans.py`](plans.py) 均基于**标准 `butterfly.model.Model`（`.bfjson`）+ `butterfly-umcf` 协同架构**，共用 [`butterfly_umcf.ham`](../../../packages/butterfly-umcf/butterfly_umcf/ham.py) 参数化写出器。由于多区域多孔材料热湿耦合需要毛细压力、含水量、长短波辐射及独立植被域，本项目将上游 `urbanMicroclimateFoam` 移植适配至 **OpenFOAM Foundation v13**（求解器名 `bfUrbanHAM`），并与单域 `foamRun -solver urbanMicroclimate` 统一收口于 `BF UMCF Properties` → `BF Run UMCF` 及 `butterfly umcf` CLI。

## 构建 `bfUrbanHAM` 求解器

按[根目录安装说明](../../../README.md)重建 Python 环境并准备 WSL2、OpenFOAM Foundation 13、wmake 和编译工具。在仓库根目录执行以下命令。

```powershell
.\.venv\Scripts\python.exe -m butterfly_solvers --jobs 4
.\.venv\Scripts\python.exe -m butterfly_solvers --check
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

[butterfly-solvers](../../../packages/butterfly-solvers/README.md) 包含移植后的源码，默认构建至 WSL 的 `~/.local/share/butterfly-solvers/of13`，已有安装时只需检查。

## 目录内容

- [`plans.py`](plans.py)：基于标准 `butterfly.model.Model` + `butterfly_umcf.properties`（`UMCFWeatherConfig`、`HAMMaterialLayer`、`HAMRegionConfig`、`HAMCouplingSettings`、`GrassProperties`、`VegetationProperties`）的 6 个参数化教程构建脚本，输出严格通过 `butterfly-schema` 校验的 `.bfjson`。
- `inputs/`：建筑群案例所需的 STL 几何输入（`buildings_refined.stl`、`ground_refined.stl`、`trees.stl`）。

## Python CLI 快速运行

```powershell
$py = ".\.venv\Scripts\python.exe"
$work = Join-Path $env:TEMP ("ham-" + [guid]::NewGuid())
New-Item -ItemType Directory $work | Out-Null

# 生成标准 Butterfly .bfjson 模型（支持 --hours 1..24 与 --fine）
& $py examples/openfoam/umcf/plans.py streetCanyon_CFDHAM_grass "$work/model.bfjson" --hours 1

# 统一经 butterfly umcf run-ham 写出、分区建网、辐射/LAI 预处理并求解（可加 --action write 或 --action prepare）
& $py -m butterfly umcf run-ham "$work/model.bfjson" -o "$work/case" --ui cli
```

可选教程名称：`streetCanyon_CFD`、`streetCanyon_CFDHAM`、`streetCanyon_CFDHAM_grass`、`streetCanyon_CFDHAM_veg`、`windAroundBuildings_CFDHAM`、`windAroundBuildings_CFDHAM_veg`。

## 致谢

几何、材料与气象参考自 **OpenFOAM-BuildingPhysics** 的 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/tree/1e6d81393103d2cf3d0b5658ca484d986906a591)；求解器移植基于 **Aytac Kubilay** 等（ETH Zurich / Empa）维护的 [`urbanMicroclimateFoam`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam/tree/5da4b3a5efce8e94cf5284a234bd83196ca3556e)。请保留上游开源许可与致谢。

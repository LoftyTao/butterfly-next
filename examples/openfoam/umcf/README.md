# UMCF 热湿耦合（`bfUrbanHAM`）

[6 个 Grasshopper UMCF 教程](../../grasshopper/umcf_tutorials/README.md)与 [`plans.py`](plans.py) 共用 `butterfly.model.Model`（`.bfjson`）与 [`butterfly_umcf.ham`](../../../packages/butterfly-umcf/butterfly_umcf/ham.py) 写出器。对于多区域多孔材料热湿耦合，本项目采用移植至 OpenFOAM Foundation v13 的 `bfUrbanHAM`，并与单域 `foamRun -solver urbanMicroclimate` 统一通过 `BF UMCF Properties` → `BF Run UMCF` 及 `butterfly umcf` CLI 调用。

## 构建 `bfUrbanHAM`

环境要求见[根目录 README](../../../README.md)。在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -m butterfly_solvers --jobs 4
.\.venv\Scripts\python.exe -m butterfly_solvers --check
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

源码位于 [butterfly-solvers](../../../packages/butterfly-solvers/README.md)，默认安装至 WSL `~/.local/share/butterfly-solvers/of13`。

## 目录内容

- [`plans.py`](plans.py)：6 个教程的 `.bfjson` 生成脚本，输出通过 `butterfly-schema` 校验。
- `inputs/`：建筑群案例所需的 STL 文件（`buildings_refined.stl`、`ground_refined.stl`、`trees.stl`）。

## CLI 运行

```powershell
$py = ".\.venv\Scripts\python.exe"
$work = Join-Path $env:TEMP ("ham-" + [guid]::NewGuid())
New-Item -ItemType Directory $work | Out-Null

# 生成 .bfjson（支持 --hours 1..24 与 --fine）
& $py examples/openfoam/umcf/plans.py streetCanyon_CFDHAM_grass "$work/model.bfjson" --hours 1

# 写出、分区建网、预处理并求解（支持 --action write 或 --action prepare）
& $py -m butterfly umcf run-ham "$work/model.bfjson" -o "$work/case" --ui cli
```

可选教程名：`streetCanyon_CFD`、`streetCanyon_CFDHAM`、`streetCanyon_CFDHAM_grass`、`streetCanyon_CFDHAM_veg`、`windAroundBuildings_CFDHAM`、`windAroundBuildings_CFDHAM_veg`。

## 上游来源

几何、材料与气象参考 [OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/tree/1e6d81393103d2cf3d0b5658ca484d986906a591)；求解器移植基于 Aytac Kubilay 等（ETH Zurich / Empa）维护的 [urbanMicroclimateFoam](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam/tree/5da4b3a5efce8e94cf5284a234bd83196ca3556e)。

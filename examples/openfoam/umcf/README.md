# UMCF 热湿耦合

[6 个 Grasshopper UMCF 教程](../../grasshopper/umcf_tutorials/README.md)与 [`plans.py`](plans.py) 共用 `butterfly.model.Model` 对应的 `.bfjson` 模型与 [`butterfly_umcf.ham`](../../../packages/butterfly-umcf/butterfly_umcf/ham.py) 写出器。对于多区域多孔材料热湿耦合，本项目采用移植至 OpenFOAM Foundation v13 的 `bfUrbanHAM`，并与单域 `foamRun -solver urbanMicroclimate` 统一通过 `BF UMCF Properties` → `BF Run UMCF` 及 `butterfly umcf` CLI 调用。

## 构建 `bfUrbanHAM`

环境要求见[根目录 README](../../../README.md)。在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -m butterfly_solvers --jobs 4
.\.venv\Scripts\python.exe -m butterfly_solvers --check
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

源码位于 [butterfly-solvers](../../../packages/butterfly-solvers/README.md)，默认安装至 WSL `~/.local/share/butterfly-solvers/of13`。

开启 `humidityReferencePatch` 的案例需要用当前源码重新构建 `bfUrbanHAM` 和 `liburbanMicroclimate.so`。已有安装可用 `--prefix` 构建到新目录，再按[求解器说明](../../../packages/butterfly-solvers/README.md)选择该目录。启用后，求解日志会输出 `w physical L1 defect / supply`。旧二进制文件可能直接忽略新关键字。

## 空气域收敛判据

六个教程沿用固定上游版本的[街谷空气域](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/streetCanyon_CFD/system/air/fvSolution)和[建筑群空气域](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/windAroundBuildings_CFDHAM_veg/system/air/fvSolution)判据。每个气象小时分别检查 `p_rgh < 1e-3`，速度各分量、焓、比湿、湍动能和耗散率的初始残差分别低于 `1e-4`。植被模型另行检查叶温的相对残差。固体热湿子步和线性求解器有各自的误差控制。

街谷每小时最多迭代 1000 次，建筑群最多 2000 次。带树建筑群的[上游算例](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/windAroundBuildings_CFDHAM_veg/system/controlDict)只给了 30 次空气迭代。这里为它保留与无树建筑群相同的迭代预算。用 `--iterations` 指定短流程时，请按实际残差判断每个小时是否达标。

建筑群使用 realizable k-ε 模型和有界迎风格式。入口风速来自大气边界层剖面，其余侧面采用压力驱动的速度边界。四个侧面的温湿度和顶面的温度跟随逐时气象，取消边缘速度混合。上述条件与原教程读取外部风场的做法有区别。比较热舒适或行人风速时，还需单独核对风场、网格和离散格式的影响。

## 目录内容

- [`plans.py`](plans.py)：6 个教程的 `.bfjson` 生成脚本，输出通过 `butterfly-schema` 校验。
- `inputs/`：建筑群案例所需的 STL 文件，包括 `buildings_refined.stl`、`ground_refined.stl` 与 `trees.stl`。

## CLI 运行

```powershell
$py = ".\.venv\Scripts\python.exe"
$work = Join-Path $env:TEMP ("ham-" + [guid]::NewGuid())
New-Item -ItemType Directory $work | Out-Null

# 生成 .bfjson，支持 --hours 1..24 与 --fine
& $py examples/openfoam/umcf/plans.py streetCanyon_CFDHAM_grass "$work/model.bfjson" --hours 1

# 写出、分区建网、预处理并求解，支持 --action write 或 --action prepare
& $py -m butterfly umcf run-ham "$work/model.bfjson" -o "$work/case" --ui cli
```

可选教程名：`streetCanyon_CFD`、`streetCanyon_CFDHAM`、`streetCanyon_CFDHAM_grass`、`streetCanyon_CFDHAM_veg`、`windAroundBuildings_CFDHAM`、`windAroundBuildings_CFDHAM_veg`。

## 上游来源

几何、材料与气象参考 [OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/tree/1e6d81393103d2cf3d0b5658ca484d986906a591)；求解器移植基于 ETH Zurich / Empa 的 Aytac Kubilay 等维护的 [urbanMicroclimateFoam](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam/tree/5da4b3a5efce8e94cf5284a234bd83196ca3556e)。

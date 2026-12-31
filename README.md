# Butterfly-Next

本项目面向 Ladybug Tools Core SDK、WSL2 OpenFOAM Foundation v13 与 Rhino 8 / Grasshopper，重构了 `ladybug-tools/butterfly`。我们以纯 Python `.bfjson` 领域模型与 Pydantic v2 Schema 为核心，支持 OpenFOAM Foundation v13 及常规单域算例的 ESI 方言、后置 `foamPostProcess` 采样、Carbonfly `multicomponentFluid` 室内多组分 CO₂ 与热舒适、urbanMicroclimateFoam（以下简称 UMCF）单域与多区域热湿耦合 `bfUrbanHAM` / `foamMultiRun`，以及 Honeybee-Energy / Honeybee-Radiance 数据耦合。

[环境配置](#环境要求与安装) · [用户手册](https://github.com/LoftyTao/butterfly-next/wiki) · [Grasshopper 案例](examples/grasshopper/README.md) · [Grasshopper 组件](packages/butterfly-grasshopper/README.md) · [UMCF 热湿耦合案例](examples/openfoam/umcf/README.md) · [求解器构建](packages/butterfly-solvers/README.md)

## 架构

```mermaid
flowchart TB
    subgraph GH["Grasshopper 插件层：Butterfly 标签页 70 组件"]
        BFGH["butterfly-grasshopper<br/>10 面板 · ladybug-rhino 桥接 + CPython CLI 桥接 + .ghuser 构建"]
    end

    subgraph CLI["Schema 与 CLI 层：CPython 3"]
        BFSCHEMA["butterfly-schema<br/>Pydantic v2 · OpenAPI 3.0.2 · JSON Schema"]
        BFCLI["butterfly CLI<br/>info / validate / translate / openfoam / carbonfly / umcf / honeybee"]
    end

    subgraph EXT["SDK 扩展层：_extend_butterfly.py 自动发现"]
        BFOF["butterfly-openfoam<br/>OF13/ESI 字典读写 · WSL2 执行 · polyMesh 切片 · checkMesh · foamPostProcess"]
        BFCF["butterfly-carbonfly<br/>multicomponentFluid · P1 辐射 · LOD0 人体 · 7 套 IAQ 标准 · Gagge 双节点"]
        BFUMCF["butterfly-umcf<br/>urbanMicroclimate · bfUrbanHAM · 风玫瑰 · 室外 UTCI"]
        BFHB["butterfly-honeybee<br/>HB Model 转换 · EnergyPlus .sql · Radiance .ill/.res"]
    end

    subgraph CORE["核心层：纯 Python"]
        BFCORE["butterfly-core<br/>Model · Face/BoundarySurface · Room/Zone · WindTunnelBuilder · ProbeCloud · Comfort · IAQ"]
    end

    GH --> BFCORE
    GH -. "CPython 3 CLI" .-> BFCLI
    BFCLI --> EXT
    BFCLI --> BFSCHEMA
    EXT --> BFCORE
    BFOF -. "wsl -d Ubuntu-24.04 -- bash -lc" .-> WSL["WSL2 Linux<br/>OpenFOAM v13 · liburbanMicroclimate.so · bfUrbanHAM"]
    BFCF --> BFOF
    BFS["butterfly-solvers<br/>OF13 C++ 源码与构建"] -. "wmake" .-> WSL
    BFUMCF --> BFOF
    BFHB --> BFCORE
```

在设计上，本项目遵循以下约定：

- **几何表示**：核心层与扩展层使用 `ladybug-geometry` 的 `Polyface3D`、`Mesh3D`、`Face3D` 与 `Point3D`；Grasshopper 层通过 `ladybug-rhino` 与 Rhino 几何转换。
- **后置采样**：探针与切面统一由 `foamPostProcess -func` 提取；出界或固体内点位保持 1:1 索引对齐并输出 `NaN`/`None`。
- **网格检查**：内置 ASCII 与 `.gz` 格式 `polyMesh` 解析、平面切片与 `checkMesh` 失败集解析，可离线运行。
- **运行时兼容**：`butterfly-core` 与 `butterfly-grasshopper` 兼容 IronPython 2.7 与 CPython 3.12；求解与校验经 CLI 桥接调用 CPython 3。

## 仓库结构

`packages/` 下包含 8 个独立 `pyproject.toml` 管理的包，在 `.venv` 中以 editable 模式安装：

| 包目录 | 导入名 | 自动发现 | 职责 |
| :--- | :--- | :---: | :--- |
| [`butterfly-core`](packages/butterfly-core/README.md) | `butterfly` | 核心 | 领域模型、风洞构建、探针与结果结构、舒适度与 IAQ、`_extend_butterfly` 加载器与根 CLI |
| [`butterfly-schema`](packages/butterfly-schema/README.md) | `butterfly_schema` | 否 | Pydantic v2 `extra='forbid'` 校验、`.bfjson` 校验、OpenAPI 3.0.2 / JSON Schema 导出 |
| [`butterfly-openfoam`](packages/butterfly-openfoam/README.md) | `butterfly_openfoam` | 是 | OpenFOAM v13 / ESI 字典读写、WSL2 执行与 `ext4` 暂存、网格解析切片、`foamMultiRun`、`foamPostProcess`、TUI 监控 |
| [`butterfly-solvers`](packages/butterfly-solvers/README.md) | `butterfly_solvers` | 否 | OF13 `urbanMicroclimate`、`bfUrbanHAM` 及配套预处理工具 C++ 源码与构建入口 |
| [`butterfly-carbonfly`](packages/butterfly-carbonfly/README.md) | `butterfly_carbonfly` | 是 | 室内多组分 `air`+`CO2`、P1 辐射、LOD0 人体、生理与自然通风公式、7 套 IAQ 标准、Gagge 双节点热舒适 |
| [`butterfly-umcf`](packages/butterfly-umcf/README.md) | `butterfly_umcf` | 是 | `urbanMicroclimate` 与 `bfUrbanHAM` 算例写出、`calcLAI`、风玫瑰与室外 UTCI |
| [`butterfly-honeybee`](packages/butterfly-honeybee/README.md) | `butterfly_honeybee` | 是 | `HB Model -> BF Model` 转换、EnergyPlus `.sql` 与 Radiance `.ill`/`.res` 耦合、空间 PMV/PPD/DR 与 UTCI |
| [`butterfly-grasshopper`](packages/butterfly-grasshopper/README.md) | `butterfly_grasshopper` | 否 | `Butterfly` 标签页 10 个面板、70 个组件、桥接与工具模块、组件目录与 `.ghuser` 构建安装器 |

## 环境要求与安装

### 1. Python 环境

在仓库根目录执行以下命令，通过 [requirements.txt](requirements.txt) 安装 8 个本地包及 CPython 3.12 固定版本依赖：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m butterfly info
```

`butterfly info` 应输出 `butterfly_carbonfly`、`butterfly_honeybee`、`butterfly_openfoam` 与 `butterfly_umcf`。使用 Grasshopper 需另行安装 Rhino 8 与 Ladybug Tools。仅建模、写出字典或运行离线测试时可跳过 WSL2 配置。

### 2. WSL2 与 OpenFOAM Foundation v13

我们在 Windows 下默认通过 WSL2 发行版 `Ubuntu-24.04` 调度位于 `/opt/openfoam13` 的 OpenFOAM Foundation v13。常规单域算例兼容 ESI v2406 / v2412 方言；`foamMultiRun` 与 Carbonfly 依赖 OpenFOAM Foundation v13；UMCF 另需执行步骤 5。

#### 步骤 1：安装 WSL2 与 `Ubuntu-24.04`

需要已启用虚拟化的 Windows 10 Build 19041+ 或 Windows 11。在管理员 PowerShell 中执行：

```powershell
wsl --install -d Ubuntu-24.04
wsl --list --verbose
wsl --set-version Ubuntu-24.04 2
wsl -d Ubuntu-24.04 -- echo ok
```

如需限制 WSL2 资源以缓解 `ERROR_NO_SYSTEM_RESOURCES`，可编辑 `%USERPROFILE%\.wslconfig` 并执行 `wsl --shutdown`：

```ini
[wsl2]
memory=16GB
processors=8
swap=8GB
```

#### 步骤 2：安装 OpenFOAM Foundation v13

在 `Ubuntu-24.04` 终端中配置官方源并安装，参见 [OpenFOAM 13 Ubuntu 安装说明](https://openfoam.org/download/13-ubuntu/)：

```bash
sudo mkdir -p /usr/share/keyrings
wget -O- https://dl.openfoam.org/gpg.key | gpg --dearmor | sudo tee /usr/share/keyrings/openfoam.gpg > /dev/null
echo "deb [signed-by=/usr/share/keyrings/openfoam.gpg] http://dl.openfoam.org/ubuntu $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/openfoam13.list
sudo apt-get update
sudo apt-get install -y openfoam13
sudo apt-get install -y build-essential git python3
```

`build-essential`、`git` 与 `python3` 用于 `dynamicCode` 编译及可选的 UMCF / `bfUrbanHAM` 构建。

#### 步骤 3：配置登录 Shell

执行器统一以登录 Shell `wsl -d Ubuntu-24.04 --exec bash -lc "..."` 调用 OpenFOAM。在 WSL2 中执行：

```bash
echo 'source /opt/openfoam13/etc/bashrc' >> ~/.bashrc
echo 'source /opt/openfoam13/etc/bashrc' >> ~/.profile
source /opt/openfoam13/etc/bashrc
```

在 PowerShell 中校验：

```powershell
wsl -d Ubuntu-24.04 --exec bash -lc 'echo WM_PROJECT_VERSION=$WM_PROJECT_VERSION && which foamRun blockMesh snappyHexMesh foamPostProcess mpirun'
```

#### 步骤 4：环境自检

```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam check-env
.\.venv\Scripts\python.exe -m butterfly carbonfly check-solver
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

`openfoam check-env` 正常返回值包含 `"wsl_available": true`、`"openfoam_available": true`、`"openfoam_version": "13"` 与 `"dialect": "foundation_v13"`。Grasshopper 中可用 `3 :: Serialize` 面板的 `BF Check WSL Env` 执行相同检查。

#### 步骤 5：构建 UMCF 求解器

仅使用 UMCF 扩展时需要此步骤。[butterfly-solvers](packages/butterfly-solvers/README.md) 已包含 `liburbanMicroclimate.so`、`bfUrbanHAM`、`calcLAI` 与 `solarRayTracingGen` 源码。在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -m butterfly_solvers --jobs 4
.\.venv\Scripts\python.exe -m butterfly_solvers --check
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

构建产物默认安装至 WSL `~/.local/share/butterfly-solvers/of13`，调用 OF13 时自动加载。详见[求解器构建说明](packages/butterfly-solvers/README.md)与[热湿耦合案例](examples/openfoam/umcf/README.md)。

#### 默认配置与常见问题

默认配置见 [`packages/butterfly-core/butterfly/config.json`](packages/butterfly-core/butterfly/config.json)：`wsl_distro: "Ubuntu-24.04"`、`openfoam_dialect: "foundation_v13"`、`openfoam_bashrc: "/opt/openfoam13/etc/bashrc"`、`linux_work_root: "~/OpenFOAM/butterfly_runs"`。

- 非默认发行版或 ESI 路径如 `/usr/lib/openfoam/openfoam2412/etc/bashrc`，可通过 CLI `--distro` / `--bashrc`、SDK `WSLConfig` 或 `config.json` 覆盖。
- CLI 默认启用 `--stage`，将算例复制到 WSL `ext4` 暂存目录运行后回传结果，避免 `/mnt/*` 9P I/O 损耗；调试时可用 `--no-stage`。手动清理暂存目录前确认进程已退出且结果已回传。

| 报错 / 现象 | 常见原因 | 处理方式 |
| :--- | :--- | :--- |
| `WSL2 DISTRO NOT FOUND` | 未安装 `Ubuntu-24.04` 或名称不符 | 运行 `wsl --list --verbose` 核对名称，安装或指定 `--distro` |
| `OPENFOAM ENV ERROR` / `command not found` | 未安装 `openfoam13` 或 `bashrc` 路径错误 | 检查 `/opt/openfoam13/etc/bashrc`，完成步骤 2–3 |
| `WSL2 LAUNCHER ERROR` / 无响应 | WSL2 实例异常 | 执行 `wsl --shutdown` 后重试 `wsl -d Ubuntu-24.04 -- echo ok` |
| `ERROR_NO_SYSTEM_RESOURCES` | 可用内存不足 | 在 `%USERPROFILE%\.wslconfig` 限制 `memory` 并执行 `wsl --shutdown` |
| `cfMesh (cartesianMesh) not installed` | 未安装可选依赖 `cfMesh` | 可忽略；默认使用 `blockMesh` + `snappyHexMesh` |

### 3. Grasshopper 插件安装

在已安装 Rhino 8 与 Ladybug Tools 的环境中，于仓库根目录执行：

```powershell
# 预览将要创建的链接与安装目标
.\.venv\Scripts\butterfly-grasshopper-install.exe

# 确认 can_apply 为 true 后安装 Python 链接与全部 70 个 .ghuser 组件
.\.venv\Scripts\butterfly-grasshopper-install.exe --apply
```

执行完成后启动或重启 Rhino 8 与 Grasshopper，顶部功能区将出现 `Butterfly` 标签页与 10 个面板。该命令同时完成三项工作：为 `butterfly` 与 `butterfly_grasshopper` 创建 NTFS Junction 并写入 `butterfly_next_dev.pth`、将随包分发的 70 个 `.ghuser` 复制至 `%APPDATA%\Grasshopper\UserObjects\butterfly_next\butterfly\` 并记录 `butterfly_next_objects.json` 清单，以及在必要时将目标库路径追加至 Rhino 8 IronPython 搜索路径。

安装器在 Windows 上默认写入 `%APPDATA%\McNeel\Rhinoceros\8.0\scripts`；若检测到用户目录存在完整的 `%USERPROFILE%\ladybug_tools\python\python.exe`，则写入 `%USERPROFILE%\ladybug_tools\python\Lib\site-packages` 并自动检查 Rhino 8 IronPython 搜索路径。遇到文件或目录冲突时，安装器在写入前退出，详见[安装说明](packages/butterfly-grasshopper/README.md#安装与构建-ghuser)。当前版本使用 Grasshopper 默认图标。

普通用户只需完成上述命令即可使用全部组件。修改组件源码后如需从源码重新编译 `.ghuser` 并热刷新代理，先在 Rhino 8 中打开 Grasshopper，再执行安装器输出的 `rhino_export_script`，或在 Rhino 8 Python 环境中运行 `build_all_user_objects(register_proxies=True, clean_legacy=True, sync_package_dir=True)`。若 Grasshopper 无法定位 `.venv`，可设置环境变量 `BUTTERFLY_PYTHON_EXE` 指向 `.venv\Scripts\python.exe`。

## 快速开始

### 室外风环境模型

在仓库根目录使用 `.venv` Python 运行。代码构建 10 m × 10 m × 10 m 建筑，西风沿 +X 方向，1.5 m 高处布置 3 个测点与水平切面，结果写入 `runs/`。重跑前请使用空目录。

<!-- example:wind -->
```python
from ladybug_geometry.geometry3d.polyface import Polyface3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import WallBC
from butterfly.mesh import MeshSettings, SnappyHexMeshSettings, WindTunnelBuilder
from butterfly.model import Model
from butterfly.probe import CuttingPlane, PostProcessSettings, ProbeCloud
from butterfly.solver import OutdoorWindRecipe, RealizableKE
from butterfly.surface import BoundarySurface

building = [
    BoundarySurface('building_{}'.format(i), face, WallBC(),
                    surface_type='Building', refinement_level=(1, 1))
    for i, face in enumerate(Polyface3D.from_box(10, 10, 10).faces)
]
wind = WindTunnelBuilder(building, wind_speed=5.0, wind_direction_deg=270.0)
domain = wind.build_rectangular_domain()
height = wind.ground_z + 1.5
probes = ProbeCloud.from_points(
    'pedestrian_line', [Point3D(x, 5, height) for x in (-5, 15, 25)], fields=('U', 'p'))
plane = CuttingPlane('slice_z15', origin=Point3D(0, 0, height), fields=('U', 'p'))
model = Model(
    'urban_wind_demo', surfaces=domain['surfaces'] + building,
    mesh_settings=MeshSettings(
        backend='snappyHexMesh', block_mesh=domain['block_mesh'],
        snappy_hex_mesh=SnappyHexMeshSettings(location_in_mesh=domain['location_in_mesh']),
    ),
    solver_settings=OutdoorWindRecipe(
        wind_speed=5.0, wind_direction_deg=270.0,
        turbulence_model=RealizableKE('atm_rough_wall', nut_max_coeff=1e7),
    ).to_solver_settings(),
    post_process=PostProcessSettings(probe_clouds=[probes], cutting_planes=[plane]),
    study_type='outdoor',
)
print(model.to_bfjson('./runs/urban_wind_demo'))
```

仅需 Python 环境即可校验模型并写出 OpenFOAM 字典：

<!-- example:wind-write -->
```powershell
.\.venv\Scripts\python.exe -m butterfly_schema validate ./runs/urban_wind_demo/urban_wind_demo.bfjson
.\.venv\Scripts\python.exe -m butterfly openfoam write ./runs/urban_wind_demo/urban_wind_demo.bfjson --case-dir ./runs/of_case
```

### 网格、求解与后处理

以下步骤需要 WSL2 与 OpenFOAM Foundation v13。确认网格报告中 `passed` 为 `true` 后执行求解。

<!-- example:wind-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam mesh ./runs/of_case --backend snappyHexMesh --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly openfoam run ./runs/of_case --solver incompressibleFluid --potential-init --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly openfoam postprocess ./runs/of_case --model-file ./runs/urban_wind_demo/urban_wind_demo.bfjson --stage -f ./runs/wind_results.json
```

`runs/wind_results.json` 中 `probe_results.pedestrian_line.fields` 的 `U`、`p` 各含 3 个有效值，`surface_results` 含 1 个非空切面。工程计算需另行进行收敛与网格独立性验证。

### 扩展示例输入与离线转换

[quickstart.py](examples/openfoam/quickstart.py) 生成教室、水面通道与 Honeybee 办公室模型至 `runs/`：

<!-- example:inputs -->
```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
```

<!-- example:extensions-write -->
```powershell
.\.venv\Scripts\python.exe -m butterfly carbonfly write ./runs/classroom.bfjson --case-dir ./runs/classroom_cf
.\.venv\Scripts\python.exe -m butterfly umcf write ./runs/umcf_demo.bfjson --case-dir ./runs/umcf_case
.\.venv\Scripts\python.exe -m butterfly honeybee from-hbjson ./runs/office.hbjson --mode indoor -f ./runs/office.bfjson
```

### Carbonfly 通风与舒适度

使用标准 OpenFOAM Foundation v13。示例教室采用 500 ppm 等温送风并关闭辐射模型，两个测点的 CO₂ 浓度应接近送风值：

<!-- example:carbonfly-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly carbonfly run ./runs/classroom_cf --mesh --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly carbonfly postprocess ./runs/classroom_cf --points-json '[[2.5,1.0,1.2],[2.5,2.5,1.2]]' --standard EN --comfort -f ./runs/classroom_results.json
```

Carbonfly 依据模型设置选择数值方案。动态呼吸可显式选用 `transient-robust`，使用前需[构建可选库](packages/butterfly-solvers/README.md)。方案选择和收敛判读见 [Wiki 建模与核验方法](wiki/Guide-Methodology.md)与[动态呼吸案例](wiki/Case-Carbonfly-05-Dynamic-Respiration.md)。

### UMCF 水面通道

需先完成步骤 5 构建微气候求解器。完成后核对 `result_time` 目录下的 `U`、`T`、`w` 场文件：

<!-- example:umcf-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly umcf run ./runs/umcf_case --stage --ui cli
```

## Grasshopper 插件与案例

70 个组件统一置于 `Butterfly` 标签页的 10 个面板 `0 :: Create` 至 `9 :: Coupling & Comfort` 中，详情见[组件列表](packages/butterfly-grasshopper/README.md)。

[`examples/grasshopper/`](examples/grasshopper/README.md) 提供 38 个 `.gh` 案例，包括综合案例 4 个、Carbonfly 13 个、UMCF/CHT 4 个、通道基准 5 个、经典流场 6 个和 UMCF 教程 6 个。案例仅使用原生 Grasshopper、Butterfly-Next 与 Ladybug Tools 组件，所有运行开关默认关闭。

## 测试与验证

[test_readme_examples.py](tests/test_readme_examples.py) 提取本仓库 README 中的示例并在临时目录执行；`not wsl_live` 覆盖离线流程，`wsl_live` 覆盖 WSL2 实机求解。[GitHub Actions](.github/workflows/quickstart.yml) 在 Windows 上运行离线测试。

```powershell
# README 示例测试
.\.venv\Scripts\python.exe -m pytest -q tests/test_readme_examples.py -m "not wsl_live"
.\.venv\Scripts\python.exe -m pytest -q tests/test_readme_examples.py -m wsl_live

# 全仓离线回归
.\.venv\Scripts\pytest.exe -q -m "not wsl_live"

# IronPython 2.7 兼容与 GH 组件 AST 守卫
.\.venv\Scripts\pytest.exe -q tests\test_ironpython_compat.py packages\butterfly-grasshopper\tests\test_components_ast_and_conventions.py
```

## 致谢与引用

本项目在设计、实现或数据上参考了以下开源项目与文献：

- **Ladybug Tools**：`ladybug-tools/butterfly`、`honeybee-core`、`ladybug-geometry`、`ladybug-rhino`、`ladybug-display`，提供 Core SDK 架构与插件扩展约定。
- **Carbonfly**：[GitHub: `RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly)，LGPL-3.0；作者为 RWTH Aachen University E3D 的 Qirui Huang、Anna Langenbeck、Jérôme Frisch 与 Christoph van Treeck。
  - Huang, Q., Langenbeck, A., Frisch, J., & van Treeck, C. (2026). *Carbonfly: An open-source Grasshopper plugin for indoor CO₂ dispersion and thermal comfort CFD simulation*. SoftwareX. DOI: [`10.1016/j.softx.2026.102580`](https://doi.org/10.1016/j.softx.2026.102580).
  - Zenodo: [`10.5281/zenodo.17117827`](https://doi.org/10.5281/zenodo.17117827).
- **`pythermalcomfort`**：[GitHub: `CenterForTheBuiltEnvironment/pythermalcomfort`](https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort)，MIT，Federico Tartarini。`butterfly-carbonfly` 中的 Gagge 清醒与睡眠双节点热舒适模型依据其算法实现。
  - Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
  - Yan, S., Xiong, J., Kim, J., & de Dear, R. (2022). *Adapting the Gagge two-node model for sleeping thermal environments*. Building and Environment.
- **OpenFOAM Foundation**：OpenFOAM v13 中的 `foamRun`、`multicomponentFluid`、`foamMultiRun`、`foamPostProcess`、`snappyHexMesh` 与 `checkMesh`。
- **urbanMicroclimateFoam**：ETH Zurich / Empa 的 Aytac Kubilay 等维护的 [`OpenFOAM-BuildingPhysics/urbanMicroclimateFoam`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam) 与 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials)。

## 许可证

Python SDK 与 Grasshopper 扩展采用 [AGPL-3.0-or-later](LICENSE)。[`butterfly-solvers`](packages/butterfly-solvers/README.md) 采用 [GPL-3.0-or-later](packages/butterfly-solvers/LICENSE)，上游文件保留原版权与许可声明。

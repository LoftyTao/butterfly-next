# Butterfly-Next

面向 **Ladybug Tools Core SDK** 架构、**WSL2 OpenFOAM Foundation v13** 与 **Rhino 8 / Grasshopper** 的现代化 CFD 与微气候仿真平台。

`butterfly-next` 对 `ladybug-tools/butterfly` 进行了完整重构：以纯 Python 的 `.bfjson` 领域模型与 Pydantic v2 Schema 为核心，原生支持 **WSL2 OpenFOAM Foundation v13**（兼顾 ESI 方言）、解耦后置 `foamPostProcess` 探针采样、**Carbonfly** 室内多组分 CO₂ 与热舒适（`multicomponentFluid`）、**urbanMicroclimateFoam (UMCF)** 城市微气候与多区域热湿耦合（`bfUrbanHAM` / `foamMultiRun`）、以及与 **Honeybee-Energy / Honeybee-Radiance** 的无缝耦合。

[WSL2 与 OpenFOAM 配置](#2-wsl2-与-openfoam-foundation-v13-配置) · [31 个 Grasshopper 案例](examples/grasshopper/README.md) · [Grasshopper 组件列表](packages/butterfly-grasshopper/README.md) · [UMCF 热湿耦合案例](examples/openfoam/umcf/README.md) · [求解器构建说明](packages/butterfly-solvers/README.md)

---

## 架构概览

```mermaid
flowchart TB
    subgraph GH["Grasshopper 插件层（Butterfly 标签页 · 70 个组件）"]
        BFGH["butterfly-grasshopper<br/>10 个面板 · 从建模到后处理<br/>ladybug-rhino 几何桥接 + CPython CLI 桥接 + .ghuser 构建"]
    end

    subgraph CLI["Schema 与统一 CLI 层（CPython 3）"]
        BFSCHEMA["butterfly-schema<br/>Pydantic v2 + OpenAPI 3.0.2 + JSON Schema"]
        BFCLI["butterfly CLI (click)<br/>info / validate / translate / openfoam / carbonfly / umcf / honeybee"]
    end

    subgraph EXT["自动发现 SDK 扩展层（_extend_butterfly.py）"]
        BFOF["butterfly-openfoam<br/>OF v13 / ESI 字典写出、WSL2 执行器、polyMesh 切片、checkMesh、foamPostProcess"]
        BFCF["butterfly-carbonfly<br/>multicomponentFluid (air+CO2)、P1 辐射、LOD0 人体、7 套 IAQ 标准、Gagge 双节点舒适"]
        BFUMCF["butterfly-umcf<br/>urbanMicroclimate、bfUrbanHAM、风玫瑰与室外 UTCI"]
        BFHB["butterfly-honeybee<br/>HB Model 转换、EnergyPlus .sql 与 Radiance .ill/.res 耦合"]
    end

    subgraph CORE["纯 Python 核心层（零 Rhino / OpenFOAM / Pydantic 依赖）"]
        BFCORE["butterfly-core (import butterfly)<br/>Model、Face/BoundarySurface、Room/Zone、WindTunnelBuilder、ProbeCloud、Comfort、IAQ"]
    end

    GH --> BFCORE
    GH -. "CPython 3 CLI bridge" .-> BFCLI
    BFCLI --> EXT
    BFCLI --> BFSCHEMA
    EXT --> BFCORE
    BFOF -. "wsl -d Ubuntu-24.04 -- bash -lc" .-> WSL["WSL2 Linux<br/>OpenFOAM Foundation v13 + liburbanMicroclimate.so + bfUrbanHAM"]
    BFCF --> BFOF
    BFS["butterfly-solvers<br/>OF13 C++ 源码与构建工具"] -. "wmake" .-> WSL
    BFUMCF --> BFOF
    BFHB --> BFCORE
```

### 核心设计范式

- **标准 Ladybug Tools 几何范式**：核心层与扩展包统一使用纯 Python 的 **`ladybug-geometry`**（`Polyface3D` / `Mesh3D` / `Face3D` / `Point3D`），可在无 Rhino / Grasshopper 的环境中独立完成建模、网格配置与仿真；Grasshopper 组件通过 **`ladybug-rhino`** 将原生 Rhino 几何（`Box` / `Brep` / `Mesh` / `Point3d`）桥接到同一几何表示。
- **解耦后置探针采样**：采样探针与切面不写入求解期 `system/controlDict`，统一通过后置 `foamPostProcess -func` 提取，并保持出界或固体内点位的 1:1 索引对齐（输出 `NaN`/`None`）。
- **纯 Python `polyMesh` 检验与可视化**：内置 ASCII / `.gz` `polyMesh` 解析器、精确平面切片器与 `checkMesh` 失败集可视化，无需依赖 WSL2 即可检查网格。
- **双运行时兼容**：`butterfly-core` 与 `butterfly-grasshopper` 保持 IronPython 2.7 / CPython 3.12 双兼容，重型计算通过 CLI 桥接透明调度 CPython 3。

---

## 8 包 Monorepo 结构

所有包均位于 [`packages/`](packages) 下，采用独立 `pyproject.toml` 管理（统一 editable 安装于本仓库 `.venv`）：

| 包目录 | 导入名 | 自动发现 | 职责 |
| :--- | :--- | :---: | :--- |
| [`butterfly-core`](packages/butterfly-core/README.md) | `butterfly` | 核心 | 纯 Python CFD 领域模型、风洞构建、探针与结果结构、舒适度与 IAQ 计算、`_extend_butterfly` 加载器与根 CLI |
| [`butterfly-schema`](packages/butterfly-schema/README.md) | `butterfly_schema` | Core 跳过 | Pydantic v2 严格校验（`extra='forbid'`）、`.bfjson` 校验与 OpenAPI 3.0.2 / JSON Schema 导出 |
| [`butterfly-openfoam`](packages/butterfly-openfoam/README.md) | `butterfly_openfoam` | 是 | OpenFOAM Foundation v13（主）/ ESI 字典读写、WSL2 执行器与 `ext4` 暂存、`snappyHexMesh`/`checkMesh`/`polyMesh` 解析切片、`foamMultiRun`、`foamPostProcess` 与纯 Python 实时 TUI 监控 |
| [`butterfly-solvers`](packages/butterfly-solvers/README.md) | `butterfly_solvers` | Core 跳过 | OF13 单域 `urbanMicroclimate`、多区域 `bfUrbanHAM` 及配套工具的 C++ 源码和独立构建入口 |
| [`butterfly-carbonfly`](packages/butterfly-carbonfly/README.md) | `butterfly_carbonfly` | 是 | 室内 CFD 一级 SDK 扩展：OF13 `multicomponentFluid`（`air` + `CO2`）、P1 辐射、LOD0 人体模型、生理与自然通风公式、7 套国际 IAQ 标准、纯 Python Gagge 双节点热舒适 |
| [`butterfly-umcf`](packages/butterfly-umcf/README.md) | `butterfly_umcf` | 是 | 室外微气候 `urbanMicroclimate` 与热湿耦合 `bfUrbanHAM` 算例写出、`calcLAI`、多风向风玫瑰与室外 UTCI |
| [`butterfly-honeybee`](packages/butterfly-honeybee/README.md) | `butterfly_honeybee` | 是 | `HB Model -> BF Model` 转换、EnergyPlus `.sql` 边界耦合、Radiance `.ill`/`.res` 辐射耦合、空间 PMV/PPD/DR 与 UTCI |
| [`butterfly-grasshopper`](packages/butterfly-grasshopper/README.md) | `butterfly_grasshopper` | Core 跳过 | `Butterfly` 标签页下的 10 个面板、70 个 GH 组件、桥接层、`visutil`/`umcfutil`/`carbonflyutil`/`hamutil`、组件目录与 `.ghuser` 构建安装器 |

---

## 环境要求与安装

### 1. Python 开发环境（Windows `.venv`）

在仓库根目录打开 PowerShell。使用 [requirements.txt](requirements.txt) 一次安装八个本地包、Honeybee Energy / Radiance、Grasshopper 脚本所需的 Python 库和测试依赖。文件固定了 Windows 上 CPython 3.12 的依赖版本，已包含开发安装和扩展发现需要的参数。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m butterfly info
```

`butterfly info` 应列出 `butterfly_carbonfly`、`butterfly_honeybee`、`butterfly_openfoam` 和 `butterfly_umcf`。Python 安装过程不启动 WSL 或编译 C++。使用 Grasshopper 还需自行安装 Rhino 8 和 Ladybug Tools。仅使用建模、字典写出或离线测试时，可跳过以下求解环境配置。

### 2. WSL2 与 OpenFOAM Foundation v13 配置

`butterfly-next` 在 Windows 上通过 **WSL2** 调度 OpenFOAM，默认目标环境为 **`Ubuntu-24.04`** 与 **OpenFOAM Foundation v13**（安装于 `/opt/openfoam13`）。

> **版本选型提示**：OpenFOAM 存在两个主要发行分支——**OpenFOAM Foundation**（[`openfoam.org`](https://openfoam.org/)，如 `v13`，位于 `/opt/openfoam13`）与 **OpenFOAM ESI**（[`openfoam.com`](https://www.openfoam.com/)，如 `v2406`/`v2412`，位于 `/usr/lib/openfoam/...`）。
> - **强烈推荐安装 OpenFOAM Foundation v13 + `Ubuntu-24.04`**，可直接运行常规 CFD、多区域 CHT（`foamMultiRun`）与 **Carbonfly**（`multicomponentFluid`）。**UMCF** 需额外执行步骤 5。
> - 常规单域 CFD 写出器同时兼容 ESI（`v2406`/`v2412`）方言，但 Carbonfly 多组分与 UMCF 求解器依赖 OpenFOAM Foundation v13。

#### 步骤 1：安装并验证 WSL2（`Ubuntu-24.04`）

需要 Windows 10（Build 19041+）或 Windows 11，并已在 BIOS/系统中开启虚拟化。以**管理员身份**打开 PowerShell 执行：

```powershell
# 安装 WSL2 与 Ubuntu-24.04（首次安装后按提示重启并创建 Linux 用户名与密码）
wsl --install -d Ubuntu-24.04

# 确认发行版名称为 Ubuntu-24.04 且 VERSION 为 2
wsl --list --verbose

# 若 VERSION 显示为 1，请升级到 WSL2
wsl --set-version Ubuntu-24.04 2

# 验证 Windows -> WSL2 连通性（应输出 ok）
wsl -d Ubuntu-24.04 -- echo ok
```

> **可选：配置 WSL2 内存与 CPU 限额**  
> 大网格求解或宿主机内存紧张（出现 `ERROR_NO_SYSTEM_RESOURCES`）时，可在 Windows 用户目录创建或编辑 `%USERPROFILE%\.wslconfig`，例如：
>
> ```ini
> [wsl2]
> memory=16GB
> processors=8
> swap=8GB
> ```
>
> 保存后在 PowerShell 运行 `wsl --shutdown` 使配置生效。

#### 步骤 2：在 WSL2 中安装 OpenFOAM Foundation v13

进入 `Ubuntu-24.04` 终端（`wsl -d Ubuntu-24.04`），添加 **OpenFOAM Foundation（`openfoam.org`）** 官方 APT 仓库并安装 `openfoam13`（参阅 [OpenFOAM 13 Ubuntu 官方说明](https://openfoam.org/download/13-ubuntu/)）：

```bash
# 1. 导入 OpenFOAM Foundation 官方 GPG 公钥
sudo mkdir -p /usr/share/keyrings
wget -O- https://dl.openfoam.org/gpg.key | gpg --dearmor | sudo tee /usr/share/keyrings/openfoam.gpg > /dev/null

# 2. 添加 Ubuntu 24.04 (noble) 软件源
echo "deb [signed-by=/usr/share/keyrings/openfoam.gpg] http://dl.openfoam.org/ubuntu $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/openfoam13.list

# 3. 更新索引并安装 OpenFOAM Foundation v13（含 OpenMPI 与基础求解工具）
sudo apt-get update
sudo apt-get install -y openfoam13

# 4. 建议安装编译与工具依赖（供热物性 dynamicCode JIT 编译及可选 UMCF/bfUrbanHAM 构建使用）
sudo apt-get install -y build-essential git python3
```

#### 步骤 3：配置登录 Shell 自动加载 OpenFOAM 环境

`butterfly-next` 通过登录 Shell（`wsl -d Ubuntu-24.04 --exec bash -lc "..."`）执行全部 OpenFOAM 命令，以保证 `WM_PROJECT`、`foamRun`、`$FOAM_USER_LIBBIN` 与 `$FOAM_USER_APPBIN` 正确加载。在 WSL2 终端中将环境脚本写入 `~/.bashrc` 与 `~/.profile`：

```bash
echo 'source /opt/openfoam13/etc/bashrc' >> ~/.bashrc
echo 'source /opt/openfoam13/etc/bashrc' >> ~/.profile
source /opt/openfoam13/etc/bashrc
```

回到 Windows PowerShell 验证登录 Shell 是否能正确找到核心工具：

```powershell
wsl -d Ubuntu-24.04 --exec bash -lc 'echo WM_PROJECT_VERSION=$WM_PROJECT_VERSION && which foamRun blockMesh snappyHexMesh foamPostProcess mpirun'
```

#### 步骤 4：使用 Butterfly CLI / Grasshopper 验证环境

在仓库根目录 PowerShell 运行环境自检：

```powershell
# 检查 WSL2、OpenFOAM 版本/方言、CPU 核数与核心可执行文件
.\.venv\Scripts\python.exe -m butterfly openfoam check-env

# 检查 Carbonfly 多组分求解器（foamRun + multicomponentFluid，标准 openfoam13 即内置）
.\.venv\Scripts\python.exe -m butterfly carbonfly check-solver

# 检查 UMCF 微气候求解器与预处理工具（未编译扩展时仅提示缺失，不影响常规/Carbonfly 仿真）
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

- 正常配置后，`butterfly openfoam check-env` 应返回 `"wsl_available": true`、`"openfoam_available": true`、`"openfoam_version": "13"` 及 `"dialect": "foundation_v13"`。
- 在 Grasshopper 中，也可直接放置 `3 :: Serialize` 面板的 **`BF Check WSL Env`** 组件（支持 `_distro_`、`_bashrc_` 与 `_check`）完成可视化自检。

#### 步骤 5（可选）：配置 UMCF 城市微气候求解器

常规风环境、室内通风、多区域共轭传热（`foamMultiRun`）与 **Carbonfly** 室内 CO₂ / 热舒适均只需标准 `openfoam13`，无需额外编译。仅当使用 **UMCF** 城市微气候扩展时按需配置：

[butterfly-solvers](packages/butterfly-solvers/README.md) 随仓库提供单域 `liburbanMicroclimate.so`、多区域 `bfUrbanHAM`、`calcLAI` 和 `solarRayTracingGen` 的源代码。构建时无需获取其他源码仓库。在 Windows 的仓库根目录执行以下命令。

```powershell
.\.venv\Scripts\python.exe -m butterfly_solvers --jobs 4
.\.venv\Scripts\python.exe -m butterfly_solvers --check
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

产物位于 WSL 的 `~/.local/share/butterfly-solvers/of13`。已有安装时直接执行 `--check`。Butterfly 在调用 OF13 时自动加载该目录，无需修改系统库或登录脚本。若曾配置过单域库路径，请核对 `lib_urban_microclimate` 指向的文件。详见[求解器构建说明](packages/butterfly-solvers/README.md)和[热湿耦合案例](examples/openfoam/umcf/README.md)。

#### 默认路径、自定义配置与常见问题排查

- **默认配置**：[`packages/butterfly-core/butterfly/config.json`](packages/butterfly-core/butterfly/config.json) 默认使用 `wsl_distro: "Ubuntu-24.04"`、`openfoam_dialect: "foundation_v13"`、`openfoam_bashrc: "/opt/openfoam13/etc/bashrc"`、`linux_work_root: "~/OpenFOAM/butterfly_runs"`。
  - 若使用其他 WSL 发行版名称或 ESI 路径（如 `/usr/lib/openfoam/openfoam2412/etc/bashrc`），可在 CLI 中传入 `--distro <名称>` / `--bashrc <路径>`，在 Python SDK 中传入 `WSLConfig(distro=..., openfoam_bashrc=...)`，或在 Grasshopper 的 `BF Check WSL Env` 与 `config.json` 中调整。建议优先保持发行版命名为 `Ubuntu-24.04` 以免除各处手动指定。
- **Linux `ext4` 暂存目录**：命令行默认启用 `--stage`（将 Windows 算例复制至 WSL2 原生 `ext4` 目录 `~/OpenFOAM/butterfly_runs/` 运行后再回传结果），可显著规避 `/mnt/c`、`/mnt/d` 的 9P 跨系统 I/O 性能瓶颈；排错时可使用 `--no-stage`。手动清理前请核对算例目录，确认进程已结束、结果已回传。
- **常见问题速查**：

  | 现象 / 报错关键词 | 常见原因 | 处理建议 |
  | :--- | :--- | :--- |
  | `WSL2 DISTRO NOT FOUND` / 找不到分发 | 未安装 `Ubuntu-24.04` 或发行版名称不同 | 运行 `wsl --list --verbose` 核对名称，按步骤 1 安装或通过 `--distro` 指定 |
  | `OPENFOAM ENV ERROR` / `command not found` | 未安装 `openfoam13` 或 `bashrc` 路径错误 | 运行 `wsl -d Ubuntu-24.04 -- ls -l /opt/openfoam13/etc/bashrc`，按步骤 2–3 安装并写入 `~/.bashrc` 与 `~/.profile` |
  | `WSL2 LAUNCHER ERROR` / 长时间无响应 | WSL2 虚拟机服务卡死 | 在 PowerShell 执行 `wsl --shutdown` 后重新测试 `wsl -d Ubuntu-24.04 -- echo ok` |
  | `ERROR_NO_SYSTEM_RESOURCES` / 内存不足 | 宿主机可用内存不足以分配 WSL2 VM | 在 `%USERPROFILE%\.wslconfig` 中限制 `memory`，执行 `wsl --shutdown` 后重试 |
  | `cfMesh (cartesianMesh) not installed` 提示 | 未安装可选的 `cfMesh` | 仅为提示信息，默认 `blockMesh` + `snappyHexMesh` 即可运行全部内置工作流 |

### 3. Grasshopper 开发安装与 `.ghuser` 构建

```powershell
# 预览将要创建的链接（不修改系统文件）
.\.venv\Scripts\butterfly-grasshopper-install.exe

# 确认预览中 can_apply 为 true，再创建开发链接
.\.venv\Scripts\butterfly-grasshopper-install.exe --apply

# 检查组件目录元数据（可加 -o 导出 JSON）
.\.venv\Scripts\butterfly-grasshopper-catalog.exe
```

开发链接需要完整的八包源码目录。若 `conflicts` 列出其他安装、重定向目录或修改过的 `.pth`，安装器会在写入前停止。请先核对并备份冲突项，或按[安装说明](packages/butterfly-grasshopper/README.md#安装与构建-ghuser)选择独立目录。

当前版本沿用 Grasshopper 默认图标。安装用户对象前，请确认 Rhino 的 IronPython 搜索路径包含 `%USERPROFILE%\ladybug_tools\python\Lib\site-packages`。

在 Rhino 8 的 Python 环境（ScriptEditor / GhPython）中构建并热刷新全部 70 个 `.ghuser` 组件：

```python
from butterfly_grasshopper.ghuser_builder import build_all_user_objects
build_all_user_objects(register_proxies=True, clean_legacy=True)
```

构建器通过 `butterfly_next_objects.json` 记录文件归属。`clean_legacy=True` 仅清理清单中已退役且内容未改的文件。同名自建文件和手工改过的组件会保留，出现冲突时请先核对提示的路径。

> 若将仓库克隆到其他目录导致 Grasshopper 无法自动定位 `.venv`，可设置 Windows 环境变量 `BUTTERFLY_PYTHON_EXE` 指向本仓库的 `.venv\Scripts\python.exe`。

---

## 快速开始

### 室外风环境模型

完成 Python 安装后，在仓库根目录使用 `.venv` 的 Python 运行下方代码。它从地面创建一栋 10 m × 10 m × 10 m 的封闭建筑，西风沿 +X 方向吹过建筑。三个行人测点和水平切面均在地面以上 1.5 m。示例写入 `runs/`，重跑时请使用空的算例目录，避免混用旧结果。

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

回到仓库根目录的 PowerShell。校验模型、写出字典无需 WSL 或 Rhino。

<!-- example:wind-write -->
```powershell
.\.venv\Scripts\python.exe -m butterfly_schema validate ./runs/urban_wind_demo/urban_wind_demo.bfjson
.\.venv\Scripts\python.exe -m butterfly openfoam write ./runs/urban_wind_demo/urban_wind_demo.bfjson --case-dir ./runs/of_case
```

### 网格、求解与后处理

以下步骤需要 WSL2 和 OpenFOAM Foundation 13。确认网格报告中的 `passed` 为 `true` 后再求解。

<!-- example:wind-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly openfoam mesh ./runs/of_case --backend snappyHexMesh --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly openfoam run ./runs/of_case --solver incompressibleFluid --potential-init --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly openfoam postprocess ./runs/of_case --model-file ./runs/urban_wind_demo/urban_wind_demo.bfjson --stage -f ./runs/wind_results.json
```

打开 `runs/wind_results.json`，检查 `probe_results.pedestrian_line.fields` 下的 `U` 和 `p` 各含三个有效值，`surface_results` 含一个非空切面。这套粗网格用于熟悉流程，工程分析应另做收敛和网格独立性验证。

### 扩展示例输入与离线转换

[输入生成脚本](examples/openfoam/quickstart.py) 创建教室、水面通道和 Honeybee 办公室模型。以下命令可独立于风环境示例运行，生成的文件位于 `runs/`。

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

标准 OF13 即可运行。这个空教室采用等温送风，关闭辐射模型，送风浓度为 500 ppm，两个测点的 CO₂ 浓度应接近送风值。采样点按 JSON 数组传入。

<!-- example:carbonfly-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly carbonfly run ./runs/classroom_cf --mesh --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly carbonfly postprocess ./runs/classroom_cf --points-json '[[2.5,1.0,1.2],[2.5,2.5,1.2]]' --standard EN --comfort -f ./runs/classroom_results.json
```

### UMCF 水面通道

先按步骤 5 编译微气候求解器。这个单域短算例不含植被，无需运行 `calcLAI`。核对 `result_time` 对应的结果目录中有 `U`、`T` 和 `w`。

<!-- example:umcf-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly umcf run ./runs/umcf_case --stage --ui cli
```

---

## Grasshopper 插件与 31 个原生案例

全部 **70 个组件**都在 `Butterfly` 标签页中，按工作流从左到右排列成 10 个面板。前四个面板（`0 :: Create` 到 `3 :: Serialize`）用于创建、查看、整理和读写模型。后六个面板（`4 :: Domain & Mesh` 到 `9 :: Coupling & Comfort`）用于划分网格、配置配方和微气候参数、运行模拟、后处理及舒适度分析。

查看[各面板的组件列表](packages/butterfly-grasshopper/README.md)。

[`examples/grasshopper/`](examples/grasshopper/README.md) 下的 **31 个 `.gh` 案例**（4 个综合案例、6 个 Carbonfly、4 个 UMCF/CHT、5 个通道基准、6 个经典流场、6 个 UMCF 官方教程复刻）均采用纯原生 Grasshopper + Butterfly-Next + Ladybug Tools 组件搭建，配备 `Scribble` 流程说明，**不含任何预计算内嵌结果、原始字典 JSON 文本或自定义 Python 建模/解析脚本**，且所有求解、网格与后处理开关默认关闭，可安全打开与按需实算。

---

## 测试与验证

[README 自动化测试](tests/test_readme_examples.py)从文档中提取代码与命令，在临时工作目录中运行。离线检查覆盖建模、BFJSON 校验、字典写出、Honeybee 转换和 CLI 参数。实机检查还会验证风洞收敛、三个行人测点和切面、教室 CO₂ 与舒适度，以及水面通道结果场。运行实机组前需完成 WSL2、OpenFOAM 13 和微气候模块的安装。

[GitHub Actions](.github/workflows/quickstart.yml) 在 Windows 上从 `requirements.txt` 重建环境，运行 README、安装器和兼容性离线测试。WSL2 实机组留给已配置求解器的本机。

```powershell
# 只检查 README 示例
.\.venv\Scripts\python.exe -m pytest -q tests/test_readme_examples.py -m "not wsl_live"
.\.venv\Scripts\python.exe -m pytest -q tests/test_readme_examples.py -m wsl_live

# 全仓离线回归（跳过 WSL2 实机求解）
.\.venv\Scripts\pytest.exe -q -m "not wsl_live"

# IronPython 2.7 兼容与 GH 组件 AST 规范守卫
.\.venv\Scripts\pytest.exe -q tests\test_ironpython_compat.py packages\butterfly-grasshopper\tests\test_components_ast_and_conventions.py
```

---

## 包与示例文档

- [31 个原生 Grasshopper 案例](examples/grasshopper/README.md)
- [UMCF 热湿耦合案例](examples/openfoam/umcf/README.md)
- [Grasshopper 插件与组件列表](packages/butterfly-grasshopper/README.md)
- [OpenFOAM Foundation 13 微气候求解器源码与构建](packages/butterfly-solvers/README.md)

---

## 致谢与引用

`butterfly-next` 的研发基于多个优秀开源项目与学术成果，在此谨致以诚挚感谢：

- **Ladybug Tools**：感谢 **Ladybug Tools** 团队及社区维护的 `ladybug-tools/butterfly`、`honeybee-core`、`ladybug-geometry`、`ladybug-rhino`、`ladybug-display` 等开源生态，其 Core SDK 架构与插件扩展约定是本项目的直接基础。
- **Carbonfly（RWTH Aachen University — E3D）**：衷心感谢 **Carbonfly**（[GitHub: `RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly)，LGPL-3.0）及其作者 **Qirui Huang**、**Anna Langenbeck**、**Jérôme Frisch**、**Christoph van Treeck**（Institute of Energy Efficiency and Sustainable Building, E3D, RWTH Aachen University）：
  - SoftwareX (2026): Huang, Q., Langenbeck, A., Frisch, J., & van Treeck, C. (2026). *Carbonfly: An open-source Grasshopper plugin for indoor CO₂ dispersion and thermal comfort CFD simulation*. **SoftwareX**, DOI: [`10.1016/j.softx.2026.102580`](https://doi.org/10.1016/j.softx.2026.102580).
  - Zenodo Archive: DOI: [`10.5281/zenodo.17117827`](https://doi.org/10.5281/zenodo.17117827).
- **`pythermalcomfort`**：感谢 **Federico Tartarini** 开发的 **`pythermalcomfort`**（[GitHub: `CenterForTheBuiltEnvironment/pythermalcomfort`](https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort)，MIT License），`butterfly-carbonfly` 中的纯 Python Gagge 双节点热舒适模型（清醒与睡眠）基于其算法实现：
  - Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
  - Yan, S., Xiong, J., Kim, J., & de Dear, R. (2022). *Adapting the Gagge two-node model for sleeping thermal environments*. Building and Environment.
- **OpenFOAM Foundation**：感谢 **OpenFOAM Foundation** 开源的 **OpenFOAM v13**（`foamRun`、`multicomponentFluid`、`foamMultiRun`、`foamPostProcess`、`snappyHexMesh`、`checkMesh`）。
- **urbanMicroclimateFoam (UMCF)**：感谢 **Aytac Kubilay** 等及 **ETH Zurich / Empa** 贡献者维护的 [`OpenFOAM-BuildingPhysics/urbanMicroclimateFoam`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam) 与 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials)。

---

## 许可证

Python SDK 和 Grasshopper 扩展采用 [AGPL-3.0-or-later](LICENSE)。[butterfly-solvers](packages/butterfly-solvers/README.md) 中的 OpenFOAM 源码和构建工具采用 [GPL-3.0-or-later](packages/butterfly-solvers/LICENSE)，各上游文件保留原有版权及许可声明。

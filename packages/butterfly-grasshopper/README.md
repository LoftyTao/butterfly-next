# butterfly-grasshopper

本包是 `butterfly-next` 的 Rhino 8 / Grasshopper 插件。我们将全部 70 个组件统一置于 `Butterfly` 标签页的 10 个面板中；组件源码兼容 IronPython 2.7 与 CPython 3，经 `ladybug-rhino` 桥接 Rhino 几何与 `ladybug-geometry`，经 `bridge.py` 将校验、WSL2 求解与耦合计算调度至 CPython 3。

[Grasshopper 案例](../../examples/grasshopper/README.md) · [根目录安装说明](../../README.md)

## 组件布局

| `SubCategory` 面板 | 数量 | 组件 |
| :--- | :---: | :--- |
| `0 :: Create` | 13 | `BF Face`、`BF Room`、`BF Model`、`BF Wall`、`BF Inlet`、`BF Outlet`、`BF Boundary Condition`、`BF ABL Inlet`、`BF HVAC Inlet`、`BF From HB Model`、`BF Carbonfly Manikin`、`BF Edge Boundary`、`BF Velocity Profile` |
| `1 :: Visualize` | 3 | `BF Visualize by BC`、`BF Visualize by Type`、`BF Label Faces` |
| `2 :: Organize` | 5 | `BF Deconstruct Model`、`BF Faces by BC`、`BF Faces by Type`、`BF Filter Faces`、`BF Set Boundary Condition` |
| `3 :: Serialize` | 4 | `BF Validate Model`、`BF Dump BFJSON`、`BF Load BFJSON`、`BF Check WSL Env` |
| `4 :: Domain & Mesh` | 8 | `BF Wind Tunnel`、`BF Auto Mesh`、`BF Mesh Grading`、`BF BlockMesh Settings`、`BF SnappyHexMesh Settings`、`BF Refinement Region`、`BF Edge Grading`、`BF Extruded Mesh` |
| `5 :: Recipes` | 10 | `BF Outdoor Wind Recipe`、`BF Indoor Airflow Recipe`、`BF Turbulence Model`、`BF Wind Rose`、`BF Carbonfly Properties`、`BF Solid Region`、`BF MultiRegion Recipe`、`BF Incompressible Recipe`、`BF Force Coefficients`、`BF Case Recipe` |
| `6 :: UMCF Microclimate` | 7 | `BF UMCF Properties`、`BF UMCF Surface Props`、`BF UMCF Vegetation`、`BF UMCF Weather`、`BF HAM Material`、`BF HAM Region`、`BF HAM Set` |
| `7 :: Simulate` | 8 | `BF Run Mesh`、`BF Check Mesh`、`BF Run OpenFOAM`、`BF Run UMCF`、`BF Run Carbonfly`、`BF Run PostProcess`、`BF Case Steps`、`BF Case Value` |
| `8 :: Post-Process` | 6 | `BF Post Probe Grid`、`BF Cutting Plane`、`BF Load Probe Result`、`BF Load Mesh`、`BF Probe Series`、`BF Read Forces` |
| `9 :: Coupling & Comfort` | 6 | `BF Apply HB Energy SQL`、`BF Apply HB Radiance`、`BF Indoor Comfort`、`BF Lawson Wind Comfort`、`BF Spatial UTCI`、`BF Carbonfly IAQ Comfort` |

## 接线约定

- **模型组装**：`BF Room` 接入 `BF Model.rooms_`，非房间体接入 `non_room_zones_`，独立边界面接入 `faces_`。
- **二维与通道网格**：`BF Edge Boundary` 与 `BF Edge Grading` 接入 `BF Extruded Mesh`，输出面列表与网格设置至 `BF Model`。
- **UMCF + HAM**：同一 `BF Model` 下，将 `BF UMCF Weather`、`BF UMCF Surface Props`、`BF UMCF Vegetation`、支持 `Model` / `Room` / `Face` 三级继承的 `BF HAM Set` 及可选 `BF HAM Material` / `BF HAM Region` 汇总至 `BF UMCF Properties` → `BF Run UMCF`，自动路由至 `bfUrbanHAM` 或 `foamRun -solver urbanMicroclimate`。
- 将 `BF Carbonfly Properties` 的模型接入 `BF Run Carbonfly`。留空 `_numerics_` 自动选择方案。动态呼吸可选 `transient-robust`，需先[构建可选库](../butterfly-solvers/README.md)。`_manikin_mesh_` 设为 `fine` 后需重新划网。求解后按 [Wiki 中的收敛判据](../../wiki/Guide-Methodology.md)查看 `report`。
- **后置采样**：求解输出的 `solution` 或算例目录接入 `BF Run PostProcess` / `BF Probe Series`，独立传入探针网格或切面，经 `BF Load Probe Result` 显示。

## 安装与构建 `.ghuser`

先按[根目录说明](../../README.md)安装 [requirements.txt](../../requirements.txt) 并在 Rhino 8 安装 Ladybug Tools。当前使用默认图标；SVG 约定见 [ICONS.md](butterfly_grasshopper/ICONS.md)。

```powershell
# 预览安装计划
.\.venv\Scripts\butterfly-grasshopper-install.exe

# 确认 can_apply 为 true 后创建 NTFS Junction、写入 .pth 并安装 70 个 .ghuser
.\.venv\Scripts\butterfly-grasshopper-install.exe --apply

# 检查组件目录，加 -o 可导出 JSON
.\.venv\Scripts\butterfly-grasshopper-catalog.exe
```

安装器需在完整 8 包源码目录运行，完成后启动或重启 Rhino 8 与 Grasshopper 即可加载全部 70 个组件。本包在 `butterfly/user_objects/` 内随附与组件源码同步的预构建 `.ghuser`，`--apply` 会将其事务性安装至 `%APPDATA%\Grasshopper\UserObjects\butterfly_next\butterfly\`，并在 `butterfly_next\butterfly_next_objects.json` 记录相对路径与 SHA-256，请保留该文件。

- **Python 挂载路径**：Windows 下默认安装至 `%APPDATA%\McNeel\Rhinoceros\8.0\scripts`；若存在完整的 `%USERPROFILE%\ladybug_tools\python\python.exe`，则安装至 `%USERPROFILE%\ladybug_tools\python\Lib\site-packages`，并在缺失时将其追加至 Rhino 8 IronPython 搜索路径。
- **冲突保护与清理**：预览输出 `junctions` 与 `conflicts`，存在冲突时返回码为 1。已有匹配联接、相同内容的 `.ghuser` 与同一仓库的 7 包清单可直接复用或升级；其他安装占用、目录链接、自定义 `.pth` 或手工修改过的同名 `.ghuser` 会阻止写入。退役且未修改的旧组件按清单自动清理，手工修改过的退役文件保留于 `preserved_legacy`。
- **共存安装与可选参数**：可使用 `--site-packages`、`--user-objects-dir` 指定独立目录，或使用 `--skip-user-objects`、`--skip-search-paths` 跳过对应步骤。同一 Rhino 会话内不要同时加载两份同名组件。

### 修改源码后重建 `.ghuser`

仅在修改 `src/*.py` 组件源码后需要重新编译 `.ghuser`。在 Rhino 8 中启动 Grasshopper，运行安装器输出的 `rhino_export_script`，或在 Rhino 8 Python 环境中执行：

```python
from butterfly_grasshopper.ghuser_builder import build_all_user_objects
build_all_user_objects(register_proxies=True, clean_legacy=True, sync_package_dir=True)
```

- `sync_package_dir=True` 会同时更新包内 `butterfly/user_objects/*.ghuser`，保持源码与分发文件一致。
- `clean_legacy=True` 仅删除清单内未修改的退役文件；未登记文件保留，已修改退役文件列于 `preserved_legacy`。设为 `False` 可保留全部退役文件。
- 遇到同名自建组件、已修改组件或其他目录注册的同名代理时构建中止；生成或注册失败时回滚本次替换的文件与代理。
- 刷新组件时禁止调用 `ComponentServer.LoadExternalFiles(True)`，否则会触发 Grasshopper 内置组件冲突弹窗。

## 辅助模块

- `bridge.py`：IronPython 2.7 / CPython 3 CLI 桥接与 UTF-8 JSON I/O。
- `visutil.py` / `displaymesh.py`：`VisualizationSet` 与 Rhino 视口预览构建。
- `umcfutil.py` / `carbonflyutil.py` / `hamutil.py`：IronPython 兼容的微气候、CO₂ 与热湿耦合辅助函数。
- `manifest.py`：纯 Python AST 组件目录提取器。
- `ghuser_builder.py` / `install.py`：`.ghuser` 构建器与 NTFS Junction 安装器。

## 来源与许可

参考 Ladybug Tools 的 `ladybug-rhino`、`ladybug-display`、`honeybee` 与 `butterfly`。许可证：AGPL-3.0-or-later。

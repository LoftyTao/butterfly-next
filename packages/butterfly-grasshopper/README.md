# butterfly-grasshopper

本包是 `butterfly-next` 的 Rhino 8 / Grasshopper 插件。我们将全部 70 个组件统一置于 `Butterfly` 标签页的 10 个面板中；组件源码兼容 IronPython 2.7 与 CPython 3，经 `ladybug-rhino` 桥接 Rhino 几何与 `ladybug-geometry`，经 `bridge.py` 将校验、WSL2 求解与耦合计算调度至 CPython 3。

[Grasshopper 案例（38）](../../examples/grasshopper/README.md) · [根目录安装说明](../../README.md)

## 组件布局

| 面板（`SubCategory`） | 数量 | 组件 |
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
- **UMCF + HAM**：同一 `BF Model` 下，将 `BF UMCF Weather`、`BF UMCF Surface Props`、`BF UMCF Vegetation`、`BF HAM Set`（`Model` / `Room` / `Face` 三级继承）及可选 `BF HAM Material` / `BF HAM Region` 汇总至 `BF UMCF Properties` → `BF Run UMCF`，自动路由至 `bfUrbanHAM` 或 `foamRun -solver urbanMicroclimate`。
- **后置采样**：求解输出（`solution` 或算例目录）接入 `BF Run PostProcess` / `BF Probe Series`，独立传入探针网格或切面，经 `BF Load Probe Result` 显示。

## 安装与构建 `.ghuser`

先按[根目录说明](../../README.md)安装 [requirements.txt](../../requirements.txt) 并在 Rhino 8 安装 Ladybug Tools。当前使用默认图标；SVG 约定见 [ICONS.md](butterfly_grasshopper/ICONS.md)。

```powershell
# 预览开发链接
.\.venv\Scripts\butterfly-grasshopper-install.exe

# 确认 can_apply 为 true 后创建 NTFS Junction 与 .pth
.\.venv\Scripts\butterfly-grasshopper-install.exe --apply

# 检查组件目录（可加 -o 导出 JSON）
.\.venv\Scripts\butterfly-grasshopper-catalog.exe
```

安装器需在完整 8 包源码目录运行。预览输出 `junctions` 与 `conflicts`，存在冲突时返回码为 1。已有匹配联接可直接复用，同一仓库的 7 包清单可升级至 8 包；其他安装占用、目录链接或自定义 `.pth` 会阻止写入。

共存安装可使用 `--site-packages` 与 `--user-objects-dir` 指定独立目录（先预览，再加 `--apply`），将新 `site-packages` 加入 Rhino 搜索路径，并执行安装器输出的 `rhino_export_script`。同一 Rhino 会话内不要同时加载两份同名组件。

在 Rhino 8 Python 环境中生成并刷新全部 70 个 `.ghuser`：

```python
from butterfly_grasshopper.ghuser_builder import build_all_user_objects
build_all_user_objects(register_proxies=True, clean_legacy=True)
```

默认输出至 `UserObjects\butterfly_next\butterfly\`，校验通过后在 `butterfly_next\butterfly_next_objects.json` 记录相对路径与 SHA-256（需保留该文件）。

- 首次升级仅接管忽略实例 GUID 后内容一致的同名旧组件。
- 遇到同名自建组件、已修改组件或其他目录注册的同名代理时构建中止，需先备份核对并解决冲突。
- `clean_legacy=True` 仅删除清单内未修改的退役文件；未登记文件保留，已修改退役文件列于 `preserved_legacy`。设为 `False` 可保留全部退役文件。
- 生成或注册失败时尝试回滚本次替换的文件与代理；已保存 `.gh` 文件保留原有内嵌脚本与接线。

刷新组件时禁止调用 `ComponentServer.LoadExternalFiles(True)`，否则会触发 Grasshopper 内置组件冲突弹窗。

## 辅助模块

- `bridge.py`：IronPython 2.7 / CPython 3 CLI 桥接与 UTF-8 JSON I/O。
- `visutil.py` / `displaymesh.py`：`VisualizationSet` 与 Rhino 视口预览构建。
- `umcfutil.py` / `carbonflyutil.py` / `hamutil.py`：IronPython 兼容的微气候、CO₂ 与热湿耦合辅助函数。
- `manifest.py`：纯 Python AST 组件目录提取器。
- `ghuser_builder.py` / `install.py`：`.ghuser` 构建器与 NTFS Junction 安装器。

## 来源与许可

参考 Ladybug Tools（`ladybug-rhino`、`ladybug-display`、`honeybee`、`butterfly`）。许可证：AGPL-3.0-or-later。

# butterfly-grasshopper

`butterfly-next` 的 Rhino 8 / Grasshopper 插件包，全部 **70 个组件**位于 `Butterfly` 标签页的 10 个面板中。组件源码同时兼容 IronPython 2.7 与 CPython 3，通过 `ladybug-rhino` 将原生 Rhino 几何（`Box` / `Brep` / `Mesh` / `Point3d`）桥接为纯 Python `ladybug-geometry` 对象，并通过 `bridge.py` 将重型计算（校验、WSL2 OpenFOAM v13、Carbonfly、UMCF、`bfUrbanHAM`、EnergyPlus `.sql` 耦合等）透明调度至 CPython 3。

[31 个原生 Grasshopper 案例](../../examples/grasshopper/README.md) · [根目录安装说明](../../README.md)

## `Butterfly` 标签页的组件布局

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

## 常用接线约定

- **模型组装**：将 `BF Room` 的输出接入 `BF Model.rooms_`，非房间体积区域接入 `non_room_zones_`，独立边界面接入 `faces_`。
- **二维与通道网格**：使用 `BF Edge Boundary` 与 `BF Edge Grading` 定义边界与分段，由 `BF Extruded Mesh` 输出面和网格设置接入 `BF Model`。
- **UMCF + HAM 协同微气候**：基于同一 `BF Model`，使用 `BF UMCF Weather`、`BF UMCF Surface Props`（草地/水体/土壤/太阳辐射）、`BF UMCF Vegetation`（树冠植被）、`BF HAM Set`（`Model`/`Room`/`Face` 三级 HAM 构造集，零重复几何连线）与 `BF HAM Material` / `BF HAM Region`（显式多孔固体覆盖），统一经 `BF UMCF Properties` → `BF Run UMCF` 自动路由至 `bfUrbanHAM` 或 `foamRun -solver urbanMicroclimate`。
- **解耦后置采样**：将求解组件的 `solution` 或算例目录接入 `BF Run PostProcess` / `BF Probe Series`，独立传入探针网格或切面，再用 `BF Load Probe Result` 显示。

## 安装与构建 `.ghuser`

先按[根目录安装说明](../../README.md)安装 [requirements.txt](../../requirements.txt) 中的依赖，并在 Rhino 8 中安装 Ladybug Tools。当前使用默认图标。后续添加原创 SVG 可参考[图标约定](butterfly_grasshopper/ICONS.md)。

```powershell
# 预览开发链接（不修改系统文件）
.\.venv\Scripts\butterfly-grasshopper-install.exe

# 确认 can_apply 为 true 后应用 IronPython 2.7 NTFS Junction 和 CPython 3 .pth 链接
.\.venv\Scripts\butterfly-grasshopper-install.exe --apply

# 检查组件目录元数据（可加 -o 导出 JSON）
.\.venv\Scripts\butterfly-grasshopper-catalog.exe
```

开发安装从完整的八包源码目录运行。预览会列出 `junctions` 和 `conflicts`，有冲突时退出码为 1。应用前会同时检查两个联接、`butterfly_next_dev.pth` 和目标目录。已有的正确联接可复用，同一仓库的七包路径清单可升级到八包。其他安装占用的路径、目录链接或自定义 `.pth` 会阻止写入。

如需共存，可通过 `--site-packages` 和 `--user-objects-dir` 指定独立目录，先预览再用相同参数加 `--apply`。将独立的 `site-packages` 加到 Rhino 搜索路径，并在 Rhino 中运行安装器返回的 `rhino_export_script`，使构建器采用指定的目标目录。请避免在一个会话中加载两份同名组件。

在 Rhino 8 Python 环境中生成并刷新全部 70 个 `.ghuser` 用户对象：

```python
from butterfly_grasshopper.ghuser_builder import build_all_user_objects
build_all_user_objects(register_proxies=True, clean_legacy=True)
```

默认写入 `UserObjects\butterfly_next\butterfly\`。构建器先生成全部组件，再核对目标与注册代理，成功后在 `butterfly_next` 下保存 `butterfly_next_objects.json`，记录相对路径和 SHA-256。请保留该清单。

- 首次升级时，只有与新导出内容一致的同名旧组件才会被接管。比较时忽略 Grasshopper 自动分配的实例 GUID。
- 遇到同名自建组件、已修改的在用组件或其他目录注册的同名代理，构建会停止。先备份并核对提示的文件，保留需要的自定义版本，然后排除命名冲突并重试。
- `clean_legacy=True` 只清理已登记、未被修改的退役文件。未登记的 `BF *.ghuser` 和旧版文件夹保留。已修改的退役文件列入 `preserved_legacy`。设置 `clean_legacy=False` 可保留全部退役文件。
- 生成或注册失败时会尝试恢复本次替换的文件和代理。已经保存的 `.gh` 文件保留原有内嵌脚本和接线。

> 刷新组件时请勿调用 `ComponentServer.LoadExternalFiles(True)`，以免触发 Grasshopper 内置组件冲突弹窗。

## 辅助模块

- `bridge.py`：IronPython 2.7 / CPython 3 CLI 桥接与 UTF-8 JSON I/O。
- `visutil.py` / `displaymesh.py`：`VisualizationSet` 与 Rhino 视口预览构建。
- `umcfutil.py` / `carbonflyutil.py` / `hamutil.py`：IronPython 兼容的微气候、室内 CO₂ 与参数化热湿耦合辅助模块。
- `manifest.py`：无 Rhino 依赖的静态 AST 组件目录提取器。
- `ghuser_builder.py` / `install.py`：`.ghuser` 构建器与用户目录 NTFS Junction 安装器。

## 致谢与许可证

感谢 **Ladybug Tools**（`ladybug-rhino`、`ladybug-display`、`honeybee`、`butterfly`）。本包采用 **AGPL-3.0-or-later** 许可证。

# Wiki 图像生成工具

本目录包含用于生成 [`wiki/`](../../wiki/Home.md) 图件的无头脚本。几何边界轴测图与流场切片图通过 Ladybug Tools 的 `VisualizationSet.to_svg` 无头导出，计算网格图通过 ParaView 无头渲染，Grasshopper 局部教学画布图通过 Rhino 8 导出。

## 发布用户手册

在主仓库的 [`wiki/`](../../wiki/Home.md) 中维护 Markdown、图件和 [案例注册表](../../wiki/case_registry.json)，正文沿用仓库相对路径。推送手册、Grasshopper 案例或发布脚本至 `main` 后，[同步工作流](../../.github/workflows/sync-wiki.yml) 自动更新 [GitHub Wiki](https://github.com/LoftyTao/butterfly-next/wiki)。也可以在 Actions 中选择 `Sync GitHub Wiki` 并从 `main` 手动运行。

[`publish.py`](publish.py) 将页面间的链接转为 Wiki 地址，将图件、案例下载和源码链接固定到本次发布对应的主仓库提交。独立 Wiki 仓库只需保存生成的 Markdown。直接在 GitHub 编辑手册页面的改动会在下次同步时被覆盖。删除源页面后，同步脚本只清理带有生成标记的旧页面。

在新仓库中首次使用时，先在 GitHub Wiki 创建并保存 `Home` 首页，使工作流能够克隆独立的 Wiki 仓库。

## 脚本说明

| 脚本 | 运行环境 | 用途 |
| :--- | :--- | :--- |
| [`render_data_ladybug.py`](render_data_ladybug.py) | 仓库 `.venv` Python 3.12 | 通过 `geometry` 子命令导出轴测边界着色 SVG，通过 `field` 子命令按 Grasshopper 色标配置导出流场切片 SVG |
| [`render_mesh_paraview.py`](render_mesh_paraview.py) | 仓库 `.venv` 调用 ParaView | 通过 Windows `pvpython.exe --force-offscreen-rendering` 或 WSL2 `xvfb-run -a pvpython` 无头渲染 OpenFOAM 网格切面 PNG |
| [`capture_gh_snippets.py`](capture_gh_snippets.py) | Rhino 8 CPython | 按叙事节点构造端口水平对齐、无跨区飞线的紧凑局部 Grasshopper 画布图 |
| [`capture_gh_segments.py`](capture_gh_segments.py) | Rhino 8 CPython | 提供 `GH_Canvas.GenerateHiResImage` 多瓦片无损拼接与 `.gh` 阶段卡片导出能力 |

## 调用示例

```powershell
# 导出轴测几何边界着色 SVG（对齐 BF Visualize by BC）
.\.venv\Scripts\python.exe tools/wiki_builder/render_data_ladybug.py geometry <model.bfjson> wiki/assets/<case>/geom_bc_iso.svg --view SE

# 导出 O-Grid 平面边界曲线与加密引导边标注 SVG
.\.venv\Scripts\python.exe tools/wiki_builder/render_data_ladybug.py channel-topology wiki/assets/<case> --shape circle

# 使用 ParaView 无头导出计算网格图
.\.venv\Scripts\python.exe tools/wiki_builder/render_mesh_paraview.py <case_dir> wiki/assets/<case>/mesh_full.png --plane XY --width 1600 --height 440

# 按 Grasshopper 配置无头导出流场切片 SVG
.\.venv\Scripts\python.exe tools/wiki_builder/render_data_ladybug.py field <frame_json> wiki/assets/<case>/field_U.svg --field U --colorset 0 --color-mode 1
```

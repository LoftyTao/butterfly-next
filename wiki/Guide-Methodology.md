# 建模与核验方法

计算流体力学算例能够运行结束，仅表示求解器未触发程序异常，并不等同于几何抽象、网格质量与数值结果可靠。本手册以 Grasshopper 为核心叙事语境，按物理方程、画布组件搭建、网格检验、收敛核对与流场分析的顺序组织各篇案例。

## 案例文章的组织方式

每篇案例文章均以技术导言开篇，说明物理问题背景、流动特征与 Grasshopper 建模主线。随后给出控制方程、边界条件与无量纲数计算，明确画布参数对应的物理含义。

画布搭建部分按阶段拆分为多张平直紧凑的局部画布图，避免整张大画布截图产生跨段飞线与文字过小的问题。每张局部截图紧跟正文段落，说明原生 Grasshopper 组件、Ladybug Tools 组件与 Butterfly-Next 组件的输入参数、端口连接方向以及下游数据传递。

在网格与求解完成后，文章结合图件与定量数据核对算例结果。核对项涵盖几何闭合与边界归属、`checkMesh` 网格指标与补丁面数、残差收敛历程、进出口通量守恒，以及与文献基准或解析解的定量对比。

## 可视化图件与画布截图来源

手册中的图件均由 [`tools/wiki_builder/`](../tools/wiki_builder/README.md) 中的无头脚本基于真实算例生成，按用途分为四类。

### Grasshopper 局部画布图

画布图由 [capture_gh_snippets.py](../tools/wiki_builder/capture_gh_snippets.py) 在 Rhino 8 中导出。脚本按输入端口水平对齐排布核心组件，消除连线遮挡，并通过多瓦片无损拼接输出高清 PNG。

### 几何与边界轴测图

几何图由 [render_data_ladybug.py](../tools/wiki_builder/render_data_ladybug.py) 的 `geometry` 子命令生成。脚本复用与 `BF Visualize by BC` 同源的 `faces_by_bc_to_vis_set` 接口构建 Ladybug Tools `VisualizationSet`，再通过 `VisualizationSet.to_svg` 导出轴测矢量 SVG。

### 计算网格图

网格图由 [render_mesh_paraview.py](../tools/wiki_builder/render_mesh_paraview.py) 驱动 ParaView 无头渲染生成。脚本通过 `OpenFOAMReader` 直接读取算例的 `constant/polyMesh`，在平行投影与 `Surface With Edges` 模式下输出全域及局部加密区 PNG。

### 流场切片图

流场图由 [render_data_ladybug.py](../tools/wiki_builder/render_data_ladybug.py) 的 `field` 子命令生成。脚本调用与 `BF Load Probe Result` 一致的 `probe_result_to_vis_set` 逻辑，沿用对应画布中的 `LB Color Range` 色带索引、`LB Legend Parameters` 与 `color_mode_` 参数导出矢量 SVG。

## 文档一致性检查

仓库中的 [tests/test_wiki_verification.py](../tests/test_wiki_verification.py) 在离线测试中自动校验案例注册表与 `.gh` 文件映射、站内链接与图件路径有效性、反引号内 `BF *` 组件名与官方目录一致性，以及文章行文与表格格式。

## 相关页面

- [手册首页](Home.md)
- [案例总览](Case-Index.md)

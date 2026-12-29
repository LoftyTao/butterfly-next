# 六组经典 CFD 案例

本目录提供 6 个经典室内外 CFD 教学案例，全部由**原生 Grasshopper 几何组件**、**Butterfly-Next 组件**与 **Ladybug Tools 可视化组件**构成，配备 `Scribble` 步骤说明。文件不含任何预计算内嵌结果、HTML 对照页或自定义 Python 脚本，运行开关默认关闭。

## 案例列表

| 文件 | 物理问题 | 核心关注点 | 参考文献 |
| :--- | :--- | :--- | :--- |
| [`01_backward_step.gh`](01_backward_step.gh) | 二维后向台阶 | 扩张后分离回流区（`Ux < 0`）与近壁分段网格 | [OpenFOAM v13 Backward Step](https://doc.cfd.direct/openfoam/user-guide-v13/backwardstep) |
| [`02_annex20_slot.gh`](02_annex20_slot.gh) | IEA Annex 20 槽口送风 | 顶部贴附射流与回风口高度对室内流型的影响 | [Aalborg University Annex 20](https://vbn.aau.dk/ws/portalfiles/portal/14933747/Simulation_with_Different_Turbulence_Models_in_an_Annex_20_Room_Benchmark_Test_Using_Ansys_CFX_11.0#page=5) |
| [`03_square_elbow.gh`](03_square_elbow.gh) | 三维 90° 方弯管 | 弯道内外侧运动压力差与横断面二次流 | [Taylor et al., NASA 1982](https://ntrs.nasa.gov/citations/19820061245) |
| [`04_heated_cavity.gh`](04_heated_cavity.gh) | 封闭热方腔自然对流 | 温差驱动浮力循环与双侧近壁加密网格 | [de Vahl Davis, 1983](https://onlinelibrary.wiley.com/doi/10.1002/fld.1650030305) |
| [`05_tower_district.gh`](05_tower_district.gh) | 高层街区行人风 | `BF Wind Tunnel` + `BF Auto Mesh` 贴体加密与 1.5 m 行人风速 | [AIJ Case D](https://zenodo.org/records/15402669) |
| [`06_roof_lantern.gh`](06_roof_lantern.gh) | 天窗中庭混合对流 | 低位送风、顶部散热与高位排风形成的温度分层 | [MIT Atrium Study](https://dspace.mit.edu/entities/publication/abde0782-aa8e-4c0b-b492-437ca2aaa8b8) |

## 操作说明

1. 在米制 Rhino 8 文档中打开任一 `.gh` 文件，按 `Scribble` 标题从左到右浏览建模、边界、网格、求解与后处理分组。
2. 调整画布滑块可实时修改几何与边界参数。
3. 确认 WSL2 OpenFOAM Foundation v13 环境就绪后，开启求解开关即可运行并查看结果。
4. 仅调整探针密度、插值方式或切面位置时，无需重算流场，通过 `BF Run PostProcess` / `BF Probe Series` 与 `BF Load Probe Result` 独立采样即可。

返回 [Grasshopper 案例总览](../README.md)。

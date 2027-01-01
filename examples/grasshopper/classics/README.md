# 经典 CFD 案例

本目录提供 6 个由原生 Grasshopper、Butterfly-Next 与 Ladybug Tools 组件搭建的经典 CFD 案例，运行开关默认关闭。

## 案例列表

| 文件 | 物理问题 | 关注点 | 参考文献 |
| :--- | :--- | :--- | :--- |
| [`01_backward_step.gh`](01_backward_step.gh) | 二维后向台阶 | `Ux < 0` 分离回流区与近壁分段网格 | [OpenFOAM v13 Backward Step](https://doc.cfd.direct/openfoam/user-guide-v13/backwardstep) |
| [`02_annex20_slot.gh`](02_annex20_slot.gh) | IEA Annex 20 槽口送风 | 贴附射流与回风高度对流型的影响 | [Aalborg University Annex 20](https://vbn.aau.dk/ws/portalfiles/portal/14933747/Simulation_with_Different_Turbulence_Models_in_an_Annex_20_Room_Benchmark_Test_Using_Ansys_CFX_11.0#page=5) |
| [`03_square_elbow.gh`](03_square_elbow.gh) | 三维 90° 方弯管 | 弯道压力差与横断面二次流 | [Taylor et al., NASA 1982](https://ntrs.nasa.gov/citations/19820061245) |
| [`04_heated_cavity.gh`](04_heated_cavity.gh) | 封闭热方腔自然对流 | 二维近壁加密与浮力驱动的湍流循环 | [OpenFOAM 13 buoyantCavity](https://github.com/OpenFOAM/OpenFOAM-13/tree/master/tutorials/fluid/buoyantCavity) |
| [`05_tower_district.gh`](05_tower_district.gh) | 高层街区行人风 | `BF Wind Tunnel`、`BF Auto Mesh` 与 1.5 m 行人风速 | [AIJ Case D](https://zenodo.org/records/15402669) |
| [`06_roof_lantern.gh`](06_roof_lantern.gh) | 天窗中庭混合对流 | 低位送风、顶部散热与高位排风形成的温度分层 | [MIT Atrium Study](https://dspace.mit.edu/entities/publication/abde0782-aa8e-4c0b-b492-437ca2aaa8b8) |

## 说明

1. 在米制 Rhino 8 文档中打开目标文件，按 `Scribble` 分组检查建模、边界、网格、求解与后处理接线。
2. 几何与边界参数通过画布滑块调整。
3. 确认 WSL2 OpenFOAM Foundation v13 可用后启用求解开关。
4. 调整探针密度、插值或切面位置时，直接使用 `BF Run PostProcess` / `BF Probe Series` 与 `BF Load Probe Result` 重新采样。

热方腔的默认高度为 1 m，温差为 10 K，瑞利数约为 `1e9`。本例采用 `KOmegaSST` 和展向单层网格。[de Vahl Davis 的层流基准](https://onlinelibrary.wiley.com/doi/10.1002/fld.1650030305)覆盖 `1e3` 至 `1e6`，不能直接用于验证当前工况的传热量。网格、判据与两壁热流的核对方法见[热方腔说明](../../../wiki/Case-Classic-04-Heated-Cavity.md)。

返回 [Grasshopper 案例索引](../README.md)。

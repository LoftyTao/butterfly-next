# 案例收敛判据与来源

在 Grasshopper 中运行[示例](../grasshopper/README.md)后，可对照写出的 `system/fvSolution` 和求解日志判断稳态迭代能否结束。多区域算例把字典放在各自的 `system/<区域名>/` 目录。以下判据用于非 Carbonfly 案例。Carbonfly 保留自己的方程和停止条件。

## 判据如何选取

复刻教程以对应算例的 `residualControl` 为准。同类 OpenFOAM 教程提供的是数值设置参照，几何、网格和工况仍以各案例为准。实验报告和解析解提供物理量的对照值。缺少对应的 OpenFOAM 字典时，沿用案例原有的残差目标。

| 案例 | 参考依据 | 画布采用的判据 |
| --- | --- | --- |
| [6 个逐时热湿教程](../grasshopper/umcf_tutorials/README.md) | [街谷](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/streetCanyon_CFD/system/air/fvSolution)、[建筑群](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/windAroundBuildings_CFDHAM_veg/system/air/fvSolution)及其对应变体 | 每个气象小时的空气域 `p_rgh < 1e-3`，速度、焓、比湿、湍动能和耗散率各低于 `1e-4`。树冠算例另查叶温相对残差 `1e-4`。 |
| 室外风洞、风玫瑰、高层街区 | 同类 [windAroundBuildings](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/incompressibleFluid/windAroundBuildings/system/fvSolution) | `p`、`U` 和湍流量各低于 `1e-4`。逐个风向核对。 |
| 空气与土壤共轭传热 | 同类 circuitBoardCooling 的[流体区](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/multiRegion/CHT/circuitBoardCooling/system/fluid/fvSolution)和[固体区](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/multiRegion/CHT/circuitBoardCooling/system/baffle3D/fvSolution) | 空气 `U`、`h` 和固体 `e` 各低于 `1e-4`，空气 `k`、`epsilon` 各低于 `5e-3`。另外检查 `p_rgh`、`w` 和界面热流。 |
| 后向台阶 | 同类 [pitzDailySteady](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/incompressibleFluid/pitzDailySteady/system/fvSolution) 的压力为 `1e-2`，速度与湍流量为 `1e-3` | 保留较严的 `1e-4`。 |
| 方弯管、热方腔 | 同类 [squareBendLiqSteady](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/fluid/squareBendLiqSteady/system/fvSolution) 和 [buoyantCavity](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/fluid/buoyantCavity/system/fvSolution) 的湍流量为 `1e-3` | 保留各参与判定的方程低于 `1e-4`。热方腔采用二维湍流模型，适用范围见[方腔说明](../../wiki/Case-Classic-04-Heated-Cavity.md)。 |
| Annex 20 送风、天窗中庭、单区域微气候与辐射、草地、树冠、蓝绿庭院和水面通道 | 项目原有目标 | 各参与判定的方程低于 `1e-4`，包括实际求解的能量、比湿和湍流方程。 |
| 稳态圆柱、方柱、平行板和收缩通道 | 项目原有层流目标 | `p < 1e-6`，有求解记录的速度分量低于 `1e-7`。另用解析解或力系数检查结果。 |

## 如何读日志

1. 在每个外迭代内，对每个参与判定的场取第一次线性求解的 `Initial residual`，速度取已求解分量的最大值。线性求解的 `tolerance`、`relTol` 和 `Final residual` 描述单次方程求解的精度。它们不能代替外迭代判据。
2. 对照 `solution converged in` 与剩余迭代预算。封闭热方腔和天窗中庭关闭了动量预测器，速度由压力校正更新，日志没有独立速度残差。应同时查看速度剖面和热量收支。
3. 使用 `bfUrbanHAM` 时按 `air region solution ended in` 切分每个小时，核查结束前的各场残差。触及 `maxFluidIteration` 后仍可继续固体子步。默认模拟时长为一小时，增加 `Hours` 后需逐时复查。[逐时教程说明](umcf/README.md)列出了迭代上限与求解器构建方法。
4. 启用 `humidityReferencePatch` 时，用入口比湿差求解稳态输运。写盘的 `w` 和热湿耦合仍使用绝对比湿。可用 `w physical L1 defect / supply` 检查原始方程在当前迭代开始时的不平衡量。入口水汽流量接近零时，这个比值不适合作为精度指标。
5. 对瞬态圆柱脱涡，按实际模拟时间、时间步、连续性和力系数的周期响应判断。稳态残差达标也不能替代网格敏感性、进出流量和实验测点的核对。

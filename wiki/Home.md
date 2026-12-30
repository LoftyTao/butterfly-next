# Butterfly-Next 用户手册

本手册随 `butterfly-next` 主仓库维护于 [`wiki/`](./) 目录。文档以 Grasshopper 为主要使用语境，涵盖流体建模、边界设定、网格控密、求解控制与结果可视化流程。

## 手册结构与导航

手册由方法说明与专题案例两部分构成。

[建模与核验方法](Guide-Methodology.md) 说明了案例文章的组织结构、Grasshopper 局部画布拆解方式，以及几何、网格与流场图件的生成管线。[案例总览](Case-Index.md) 按六个专题目录索引仓库中的全部 Grasshopper 案例。

通道与绕流基准系列从 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 起步，覆盖层流槽道、钝体稳态绕流与周期脱涡。经典 CFD 流场系列包括 [二维后向台阶流动](Case-Classic-01-Backward-Step.md)、[封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md) 与 [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md) 等典型流动。

综合工作流系列展示流体计算与 Ladybug Tools 生态的衔接，包括 [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md)、[室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)、[室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md) 与 [多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md)。

室内多组分与热舒适系列围绕 Carbonfly 模块展开，从 [机械通风混合室瞬态求解](Case-Carbonfly-01a-Mech-Vent-Transient.md) 到 [双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md) 覆盖机械通风、自然通风、人体呼气与设备回流。

室外微气候与多区域热湿耦合系列涵盖 [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md)、[蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)、[街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md) 与 [建筑群局部 HAM 与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md) 等算例。

## 仓库相关入口

- 环境安装与插件配置见 [根目录说明](../README.md)
- Grasshopper 案例文件索引见 [案例目录说明](../examples/grasshopper/README.md)
- 组件清单与 `.ghuser` 构建流程见 [butterfly-grasshopper 说明](../packages/butterfly-grasshopper/README.md)
- 本地微气候与热湿耦合求解器编译见 [butterfly-solvers 说明](../packages/butterfly-solvers/README.md)

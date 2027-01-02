# Butterfly-Next 用户手册

本手册以可编辑的 Grasshopper 案例为主线，系统说明如何使用 Butterfly-Next 在 Rhino 8 与 OpenFOAM Foundation v13 之间建立气流、传热、室内污染物输运与室外微气候仿真。每篇案例均从物理问题与控制前提切入，先由边界输入推导可独立检验的解析量或守恒关系，再沿画布完成几何边界绑定、网格划分与求解配置，最后结合数值统计与切片图件核对物理预期。

## 首次运行基准案例

请先按照[环境与插件安装说明](../README.md)完成 Python 环境、WSL2 OpenFOAM v13 与 Grasshopper 插件部署，并在 Rhino 8 中新建以米为单位的文档。打开[平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)及对应的 Grasshopper 文件，先保持写盘与求解开关关闭，沿画布依次识别设定平均流速的滑块、定义抛物线入口剖面的组件以及沿程采样截面。

在常物性、不可压缩、等温且充分发展的平面层流条件下，通道中线速度等于截面平均流速的 `1.5` 倍。代入平均流速 `0.20 m/s` 可预期中线峰值为 `0.30 m/s`，同时沿程运动压力按定常梯度线性下降。求解完成后，先核对中线流速，再检查全截面速度剖面与沿程压降。[建模与核验方法](Guide-Methodology.md)以该案例为基础，进一步阐述如何区分计算网格空间离散误差与后处理探针采样偏差。

## 按物理问题选择案例

[案例总览](Case-Index.md)按物理专题汇总全部案例文档、Grasshopper 画布路径与对应求解器。学习时可先从机理明确的经典流动入手，再通过对照单一边界或几何条件的变化来理解物理响应。

### 流动分离、回流与周期脱涡

[稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md)通过尾流中心线速度换向位置量取定常回流区长度，[后向台阶流动](Case-Classic-01-Backward-Step.md)以近壁流向速度过零点测定分离剪切层的再附距离。提高来流雷诺数进入非稳态涡脱落区后，[非稳态圆柱脱涡](Case-Benchmark-02-Cylinder-Shedding.md)依据连续升力时程的相邻峰值测定脱落周期与 Strouhal 数。

### 室内通风稀释、呼吸输运与热舒适

[无室内排放的机械通风瞬态算例](Case-Carbonfly-01a-Mech-Vent-Transient.md)由换气时间常数检验全室稀释速率，[机械通风与人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)与[正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)进一步区分口部通量、局部呼吸区浓度峰值与三维全室体均浓度。已有求解结果目录时，可直接运行[多监测点时序与 IAQ 评估](Case-Carbonfly-07-Postprocessing-Points.md)、[垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md)，并通过[双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)对比清醒与睡眠生理模型。

### 浮力对流与建筑性能模拟单向耦合

[封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md)展示冷热端壁温差驱动的浮力环流结构。面对实际建筑热环境边界，[室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)从 EnergyPlus 结果读取逐面壁温，[室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)则从 Radiance 结果导入地表短波辐照度，实现外部热光边界向 CFD 模型的单向映射。

### 街区绕流与行人高度风舒适度

[高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md)解析塔楼迎风面下洗与转角加速区。面向气候统计评估，[室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md)将局部风速比换算为年度超限时数与舒适度等级，[多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md)进一步结合逐时来向频率完成多风向合成评估。

### 城市微气候与多区域热湿耦合

[街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md)由地表水汽通量核算蒸散潜热冷却，[蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)综合行人高度的气温、湿度、风速与辐射评估室外热舒适。若需显式求解建筑围护与地层的瞬态热湿蓄放，可从[街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md)起步，依次引入[多孔固体热湿耦合](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)、[土壤与草地蒸散](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)及[树冠植被](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)，最终扩展至[建筑群局部 HAM 与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md)。

## 仓库相关入口

- 环境安装与插件配置见 [根目录说明](../README.md)
- Grasshopper 案例文件索引见 [案例目录说明](../examples/grasshopper/README.md)
- 组件清单与 `.ghuser` 构建流程见 [butterfly-grasshopper 说明](../packages/butterfly-grasshopper/README.md)
- 微气候、热湿耦合求解器与 Carbonfly 可选库的构建见 [butterfly-solvers 说明](../packages/butterfly-solvers/README.md)
- 本手册源文件维护于主仓库 [`wiki/`](./) 目录

# Butterfly-Next 用户手册

本手册从可编辑的 Grasshopper 案例出发，介绍如何用 Butterfly-Next 计算和分析气流。每篇从一个具体问题开始，先说明可以从输入条件预期什么，再沿画布设置边界、生成网格和求解，最后用数值与图件检查预期是否成立。

## 第一次运行案例

先按[环境与插件安装说明](../README.md)完成配置，在 Rhino 8 中新建以米为单位的文档。打开[平行板层流通道](Case-Benchmark-04-Plane-Poiseuille.md)及文中的 Grasshopper 文件，先保持求解开关关闭。沿画布找到给定平均流速的滑块、生成抛物线的入口组件和下游采样截面。

把平均流速 `0.20 m/s` 乘以 `1.5`，得到充分发展层流的中线速度 `0.30 m/s`。求解后先看中线附近的数值，再检查整个剖面和沿程压降。[建模与核验方法](Guide-Methodology.md)用这个例子说明，为什么同一次求解在单元中心和探针位置会给出略有差别的结果。

## 按问题选择案例

[案例总览](Case-Index.md)按专题列出文章、画布下载链接和求解器。阅读时可先选一个熟悉的流动，再看改变其中一项条件会怎样影响结果。

### 回流与周期脱涡

[稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md)从尾流中速度换向的位置量出回流长度。[后向台阶](Case-Classic-01-Backward-Step.md)用相似的方法估算气流重新贴近底面的位置。提高圆柱来流速度后，[非稳态脱涡](Case-Benchmark-02-Cylinder-Shedding.md)改用升力时程测量周期。

### 房间通风与人员感受

从[无排放房间的稀释过程](Case-Carbonfly-01a-Mech-Vent-Transient.md)估算换气时间，再用[持续呼气的人体](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)和[动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)区分口部流量、局部浓度与全室平均值。已有计算结果时，可以直接学习[多点时序](Case-Carbonfly-07-Postprocessing-Points.md)、[垂直切片](Case-Carbonfly-08-Postprocessing-Heatmap.md)与[清醒和睡眠热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)。

### 建筑表面与外部环境

[热方腔](Case-Classic-04-Heated-Cavity.md)用两面温度不同的墙驱动空气环流。实际建筑的热边界可由其他模拟提供。[室内联算](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)从 EnergyPlus 读取壁温，[室外联算](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)从 Radiance 读取短波辐照度。

### 街区风速与行人舒适度

[高层街区](Case-Classic-05-Tower-District.md)展示塔楼转角处的下洗与加速。[单风向风洞](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md)把局部风速换算为年度超限时数，[多风向风玫瑰](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md)进一步考虑逐小时的来向。

### 地表与植被的热湿作用

[街谷草地](Case-UMCF-01-StreetCanyon-Grass.md)从水汽释放率估算蒸散冷却功率，[蓝绿庭院](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)综合行人高度的温度、湿度与风速分析 UTCI。若要追踪地表温度的来源，可从[纯空气域街谷](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md)开始，逐步加入[多孔墙体和地面](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)、[草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)与[树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)，最后应用到[建筑群与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md)。

## 仓库相关入口

- 环境安装与插件配置见 [根目录说明](../README.md)
- Grasshopper 案例文件索引见 [案例目录说明](../examples/grasshopper/README.md)
- 组件清单与 `.ghuser` 构建流程见 [butterfly-grasshopper 说明](../packages/butterfly-grasshopper/README.md)
- 微气候、热湿耦合求解器与 Carbonfly 可选库的构建见 [butterfly-solvers 说明](../packages/butterfly-solvers/README.md)
- 手册源文件维护在主仓库的 [`wiki/`](./) 目录

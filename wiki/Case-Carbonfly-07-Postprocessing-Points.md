# 多点浓度时序与室内空气品质评估

坐在窗边的人一定最先感受到新风吗？本例在同一高度放置两个测点，一个靠近窗户却偏离窗洞，另一个离窗更远却位于冷气流经过的区域。第三个测点放在窗楣上方，用来观察低位空气更新时，上部的 CO₂ 是否仍在积聚。

本文围绕独立后处理案例 [`examples/grasshopper/carbonfly/07_postprocessing_points.gh`](../examples/grasshopper/carbonfly/07_postprocessing_points.gh) 展开，对应开源项目 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly) 的第七个官方示例。该项目源自亚琛工业大学能源效率与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D)。

在 Grasshopper 中，`BF Probe Series` 从已保存的流场提取三个测点的时序。改变坐标时重新采样，切换空气品质标准时则沿用原来的采样值。热舒适评估见[双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)。需要同时观察整张剖面时，可参考[垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md)。

## 1. 采样原理、测点布局与上游网格尺度

### 上游算例与点插值机制

`Solved Case Dir` 应指向已完成的[自然通风动态开窗](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)算例目录 `03a_simple_nat_vent_human_lod0_transient`。本页记录取自早期归档计算，当时窗洞采用零参考总压开口且人体设为 `15 bpm` 正弦呼吸，而当前 `03a` 画布默认采用静水压开口与恒定呼气。基于新算例重新采样时，下文测点坐标与解耦读图流程保持不变，具体跨越时刻与浓度幅值将随上游边界条件同步更新。

房间尺寸为 $3.5 \times 3.5 \times 3.0\text{ m}$。南墙 $y = 0$ 开设宽 $1.4\text{ m}$、高 $1.2\text{ m}$ 的双向开口窗，占据 $x \in [1.2, 2.6]\text{ m}$ 与 $z \in [1.1, 2.3]\text{ m}$，室外空气为 $12.0\text{ °C}$ 与 $400\text{ ppm}$。

室内 $(2.0, 2.2, 0.2)\text{ m}$ 处放置面向南窗、方位角 $180^\circ$ 的坐姿 LOD0 人体，躯干恒温 $34.7\text{ °C}$。嘴部高程 $z = 1.11\text{ m}$，早期计算以 $15\text{ bpm}$ 正弦呼出 $36.0\text{ °C}$、 $46,000\text{ ppm}$ 气体。

房间初始静止气温 $26.85\text{ °C}$，初始 $\text{CO} _ 2$ 浓度 $1,000\text{ ppm}$，围护壁面恒温 $22.0\text{ °C}$。求解器在 $0$ 至 $300\text{ s}$ 间约每 $5\text{ s}$ 写出 `60` 个正时刻目录，计入初始场 `0 s` 共 `61` 帧。

后处理管线在求解完成后独立运行，绝不向求解期 `system/controlDict` 写入采样点表，而是生成 `system/bfPostProbes` 函数对象字典并调用 `foamPostProcess -func bfPostProbes`，以 `sets` 模块的 `points` 点云类型与 `raw` 格式对已落盘时间目录执行按需插值。采样器默认采用 `cellPoint` 插值格式，亦支持 `cell`、`cellPointFace` 与 `pointMVC`。定位查询点 $\mathbf{x}_p$ 所属宿主单元 $c$ 后，`cellPoint` 利用单元中心值与反距离加权重构的网格顶点值，在包含 $\mathbf{x}_p$ 的局部子四面体上执行线性重心插值，避免单元中心常值取值 `cell` 引起的空间阶梯跳变。

$$\phi(\mathbf{x}_p) = \sum_{k=1}^{4} \lambda_k(\mathbf{x}_p)\, \phi_k, \qquad \sum_{k=1}^{4} \lambda_k(\mathbf{x}_p) = 1, \qquad \lambda_k(\mathbf{x}_p) \ge 0$$

式中 $\lambda_k(\mathbf{x}_p)$ 为查询点在局部子四面体内的重心坐标权重。当查询点落入计算域外或人体实体内部时，OpenFOAM `sets` 会在输出文件中省略该点。解析器据此构建容差 $\epsilon = 10^{-3}\text{ m}$ 的空间网格哈希索引，并采用唯一最近归属匹配，防止紧贴固壁内侧的查询点误借邻近流体点的读数。所有域外、固体内部或非有限采样点均严格保持原始输入序号 $i \in \{0, \dots, N - 1\}$ 并在结果数组中置空为 `NaN` 或 `None`，确保下游时序对照与三维标签顺序不发生错位。

求解器落盘的 `CO2` 场为质量分数 $Y_{\text{CO}_2}$。后处理组件按干空气摩尔质量 $M_{\text{air}} = 28.9647\text{ g/mol}$ 与二氧化碳摩尔质量 $M_{\text{CO}_2} = 44.01\text{ g/mol}$ 换算为体积分数浓度 $C_{\text{ppm}}$，并对超出 $[0, 1]$ 质量分数范围或非有限的异常值置空为 `None` 且发出显式告警，不做静默截断。

$$C_{\text{ppm}} = \frac{Y_{\text{CO}_2} / M_{\text{CO}_2}}{Y_{\text{CO}_2} / M_{\text{CO}_2} + (1 - Y_{\text{CO}_2}) / M_{\text{air}}} \times 10^6$$

记有效流体点索引集合为 $\mathcal{V}_{\text{valid}} = \{i \in \{0, \dots, N - 1\} \mid C_i \in [0, 10^6]\text{ 且有限}\}$，有效点数 $N_{\text{valid}} = \lvert \mathcal{V}_{\text{valid}} \rvert$。在任意室内空气品质标准 $S$ 下，各等级占比均严格在有效流体点集 $\mathcal{V}_{\text{valid}}$ 上归一化，均值、线性插值 `95` 分位数与最大值亦仅统计有效流体点。

$$f_k = \frac{100\%}{N_{\text{valid}}} \sum_{i \in \mathcal{V}_{\text{valid}}} \mathbf{1}\!\left[\text{cat}_S(C_i, C_{\text{out}}) = k\right]$$

### 三点空间布局与几何对照

本案例沿用上游 `RWTH-E3D/carbonfly` 示例规定的三个精确空间监测点坐标，分别对应单侧自然通风房间内低位近入口、人体活动区呼吸带与高位近回风滞留层三类典型流动分区。`P1(1.000, 0.821, 1.000)` 位于坐姿呼吸高度 $z = 1.000\text{ m}$ 的西南低位近入口区，处在南窗西缘外侧 $0.20\text{ m}$ 处，平面距窗中心 $1.22\text{ m}$、距人体中心 $1.70\text{ m}$，用于监测非射流直射区的近窗下层稀释过程。

`P2(2.546, 2.425, 1.000)` 同样位于 $z = 1.000\text{ m}$ 呼吸带高度，处于坐姿人体活动区后方偏东侧。其水平距人体中心 $0.59\text{ m}$、距窗中心 $2.51\text{ m}$，位于南窗宽幅投射带内，用于捕捉沿地板北进并在北墙折返的冷空气重力流与人员周边空气品质。

`P3(1.522, 1.611, 2.496)` 位于房间中上部 $z = 2.496\text{ m}$，高出窗楣 $0.196\text{ m}$，距天花板 $0.504\text{ m}$，代表暖空气与人体上升热羽流汇集的高位近回风滞留层测点。以下两张 Ladybug Tools 无头拓扑图分别以西南轴测视角及平面加立面投影呈现三点与南窗、中性面 $z_n \approx 1.68\text{ m}$ 及人体的几何关系。

![参考房间 03a 与三个三维监测点空间位置轴测图](assets/carbonfly-07-postprocessing-points/geom_probes_iso.svg)

![三个监测点 XY 平面布局与 YZ 立面高度分区对照图](assets/carbonfly-07-postprocessing-points/geom_probes_top.svg)

### 上游贴体网格与局部尺度

上游网格共包含 `22,911` 个流体单元，其中六面体 `20,190` 个、过渡多面体 `2,721` 个。总面数 `75,864`，顶点 `30,439` 个，最大非正交角 `39.58°`，平均非正交角 `9.22°`，最大扭曲度 `2.203`，最大长宽比 `4.113`，网格质量检查零失败。

以下两张 ParaView 离屏渲染图分别沿 $Z = 1.000\text{ m}$ 水平剖面和 $X = 1.522\text{ m}$ 垂直剖面展示测点周边单元形态。水平剖面同时穿过 `P1`、`P2` 与人体躯干，垂直剖面穿过 `P3`、南墙窗洞与顶棚加密带。

![Z 等于 1.000 米水平剖面全室网格与 P1 及 P2 周边加密形态 ParaView 渲染图](assets/carbonfly-07-postprocessing-points/mesh_full.png)

![X 等于 1.522 米垂直局部剖面南窗与顶棚加密带及 P3 局部网格 ParaView 渲染图](assets/carbonfly-07-postprocessing-points/mesh_zoom.png)

读取上游 `constant/polyMesh` 拓扑并反查宿主单元，得到如下局部网格尺度统计。

| 监测点 | 空间坐标 $x, y, z$ | 宿主单元形态 | 单元包围盒尺寸 | 等效尺度 $h _ {\text{eq}}$ | 加密层级 | 距单元中心 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `P1` | `(1.000, 0.821, 1.000)` | 六面体 6 面 | `0.272 × 0.272 × 0.277 m` | `0.274 m` | `0 级核心区` | `0.141 m` |
| `P2` | `(2.546, 2.425, 1.000)` | 过渡多面体 9 面 | `0.136 × 0.136 × 0.138 m` | `0.137 m` | `1 级人体过渡带` | `0.098 m` |
| `P3` | `(1.522, 1.611, 2.496)` | 六面体 6 面 | `0.136 × 0.136 × 0.138 m` | `0.137 m` | `1 级顶棚加密带` | `0.080 m` |

三个测点均位于有效流体域内部，无壁面截断或固体遮挡。`P1` 位于 `0.274 m` 尺度的背景六面体中，`P2` 与 `P3` 均处于 `0.137 m` 尺度的 `1` 级加密单元中。

## 2. 参考房间线框与三点探针云

在米制单位 Rhino 8 文档中打开 [`07_postprocessing_points.gh`](../examples/grasshopper/carbonfly/07_postprocessing_points.gh)。画布专注于解耦后处理与指标评估流程，按四段水平泳道组织，所有运行开关默认关闭。

![参考房间线框与三个三维监测点探针云构建 Grasshopper 局部画布](assets/carbonfly-07-postprocessing-points/gh_snippet_01_ref_room_and_points.png)

第一段包含两条平行泳道。上方泳道通过 `Domain Box` 节点 `Ref Room 03a` 接收三向区间 `0 To 3.5`、`0 To 3.5` 与 `0 To 3.0`，生成与 [自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md) 等大的参考实体。

输出 `B` 连入 `BF Room` 节点 `Room Context` 的 `_geo` 端口，`_name_` 为 `room_03a_ref`，再连入 `BF Visualize by BC` 节点 `Room Preview` 生成定位线框。

下方泳道使用 `Construct Point` 节点 `Probe P1`、`Probe P2` 与 `Probe P3` 构造监测点，坐标分别为 `1.000, 0.821, 1.000`、`2.546, 2.425, 1.000` 与 `1.522, 1.611, 2.496`。

三条输出汇入 `Merge` 节点 `Probe Points`，按 `0`、`1`、`2` 顺序接入 `BF Post Probe Grid` 节点 `Point Probes` 的 `_geo` 端口。

`_name_` 接入 `monitoring_points`，多行面板 `T`、`CO2`、`U` 接入 `_fields_`。`_interp_` 保持默认，自动采用 `cellPoint` 插值，输出 `probe_cloud` 对象。

## 3. 从求解目录提取测点时序

![解耦时序点采样与时间帧选择 Grasshopper 局部画布](assets/carbonfly-07-postprocessing-points/gh_snippet_02_probe_series_time.png)

第二段由 `BF Probe Series` 与原生 `List Item` 节点 `Select Time` 串联组成。`Solved Case Dir` 面板指向 `03a_simple_nat_vent_human_lod0_transient` 并连入 `_case_dir`。

第一段的 `probe_cloud` 连入 `_probe_cloud`，开关 `Run Probes` 连入 `run_`。传入 `True` 或 `1` 启动交互监控，传入 `2` 执行静默批处理采样。

`times_` 保持默认时，`BF Probe Series` 自动扫描全部正数写盘时间目录并跳过 `0` 时刻初始场，对应 `4.97 s` 至 `300.01 s` 共 `60` 帧。单次调用批量完成 `foamPostProcess` 采样后，各帧 JSON 路径按升序自 `results` 输出，真实物理时刻自 `times` 输出。

将 `results` 接入 `List Item` 的 `L`，`Time Frame` 滑块接入 `i`。再用同一滑块从 `times` 中取出对应时刻，放在数值面板旁。原滑块上限为 `60`，若列表只有 `60` 帧，末帧索引应为 `59`。此时索引 `0` 对应约 `4.97 s`，初始场需单独选取。

## 4. 物理量读取与舒适度并行评估

![多点物理量读取与 IAQ 及 Gagge 双节点热舒适评估 Grasshopper 局部画布](assets/carbonfly-07-postprocessing-points/gh_snippet_03_fields_and_iaq_comfort.png)

第三段将 `Select Time` 输出的当前帧并行送入两条支路。上方支路使用 `BF Load Probe Result`，`_probe_result` 承接单帧结果，下拉列表 `Field` 接入 `_field_`，可在 `"CO2"`、`"T_C"` 与 `"U"` 三项间切换。`values` 输出接入 `Point Values` 面板，按 `P1`、`P2`、`P3` 顺序列出数值，同时向第四段输出 `vis_set`。

下方支路使用 `BF Carbonfly IAQ Comfort`，昵称设为 `Point IAQ & Gagge`。`_probe_result` 承接当前帧，下拉列表 `IAQ Standard` 接入 `_iaq_std_`，支持 `"EN"`、`"LEHB"`、`"SS"`、`"HK"`、`"UBA"`、`"DOSH"` 与 `"NBR"` 七套标准切换。

标量面板沿端口平齐接入。室外基准 `_outdoor_co2_` 设为 `400`，相对湿度 `_rh_` 设为 `50.0`，代谢率 `_met_` 设为 `1.2`，服装热阻 `_clo_` 设为 `0.5`，`co2_unit_` 指定为 `mass_fraction`。组件按摩尔质量关系将 $Y _ {\text{CO} _ 2}$ 换算为体积分数 $\text{ppmv}$，默认采用坐姿 `sitting` 并将平均辐射温度取为局部空气温度。

基于 Gagge 等人 (1971, 1986) 的双节点热生理模型，组件逐点求解 `SET`、`PMV_Gagge`、皮肤温度 $T _ {\text{skin}}$ 与核心温度 $T _ {\text{core}}$。右侧面板 `IAQ Categories` 与 `CO2 (ppm)` 分别承接 `iaq_categories` 与 `co2_ppm` 端口。

## 5. 三维视口标签与图层预览

![三维数值标签、共享色标与 Ladybug Tools 图层切换 Grasshopper 局部画布](assets/carbonfly-07-postprocessing-points/gh_snippet_04_3d_tags_and_preview.png)

第四段将数值列表映射回三维空间，包含三条功能通道。顶部通道通过原生 `Format` 节点 `Point Label` 组合 `co2_ppm` 与 `iaq_categories`，将取整后的浓度与分级名称拼接为读数文本。字符串自 `T` 端口连入 `Text Tag 3D` 节点 `3D Labels`，配合 `Probe Points` 坐标与字高面板 `0.18` 在三个测点处绘制悬浮标签。字高 `0.18 m` 依据本案 `3.5 m × 3.5 m × 3.0 m` 的房间尺度设定，使视口读数清晰可辨且不发生相互遮挡。

底部通道通过 `LB Color Range` 索引 `0` 连接 `LB Legend Parameters` 的 `colors_` 端口。输出的 `leg_par` 回传第三段两个分析组件的 `legend_par_` 端口，保持一致色标体系。

中部通道使用 `Stream Filter` 节点 `Layer` 搭配 `Preview Layer` 下拉列表，索引 `0` 为 `Room Preview`、`1` 为 `Point CFD Field`、`2` 为 `Point IAQ / SET`，输出连入 `LB Preview VisualizationSet`。

## 6. 三个测点的响应先后与分级变化

下表把初始场和之后保存的 `60` 帧合并，从中选出七个时刻。末帧是 `300.013 s`。比较同一时刻的三个测点时，先读温度与风速，再看 CO₂ 是否随冷空气到达而下降。

| 物理时刻 | 测点 | 气温 $T$ | $\text{CO} _ 2$ 浓度 | 质量分数 $Y _ {\text{CO} _ 2}$ | 风速 $\lvert \mathbf{U} \rvert$ | `SET` | `PMV` | `EN 16798-1` 分级 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.00 s` | `P1` | `26.85 °C` | `1,000.0 ppm` | `1.519e-3` | `0.0000 m/s` | `26.13 °C` | `+0.75` | `Category II` |
| `0.00 s` | `P2` | `26.85 °C` | `1,000.0 ppm` | `1.519e-3` | `0.0000 m/s` | `26.13 °C` | `+0.75` | `Category II` |
| `0.00 s` | `P3` | `26.85 °C` | `1,000.0 ppm` | `1.519e-3` | `0.0000 m/s` | `26.13 °C` | `+0.75` | `Category II` |
| `30.00 s` | `P1` | `25.47 °C` | `996.6 ppm` | `1.513e-3` | `0.0859 m/s` | `24.75 °C` | `+0.41` | `Category II` |
| `30.00 s` | `P2` | `24.40 °C` | `944.4 ppm` | `1.434e-3` | `0.1173 m/s` | `23.69 °C` | `+0.15` | `Category I` |
| `30.00 s` | `P3` | `26.24 °C` | `998.4 ppm` | `1.516e-3` | `0.0991 m/s` | `25.52 °C` | `+0.60` | `Category II` |
| `59.99 s` | `P1` | `24.32 °C` | `960.7 ppm` | `1.459e-3` | `0.0212 m/s` | `23.61 °C` | `+0.13` | `Category II` |
| `59.99 s` | `P2` | `23.76 °C` | `940.8 ppm` | `1.429e-3` | `0.0558 m/s` | `23.06 °C` | `-0.00` | `Category I` |
| `59.99 s` | `P3` | `25.12 °C` | `1,082.8 ppm` | `1.644e-3` | `0.0851 m/s` | `24.40 °C` | `+0.32` | `Category II` |
| `120.02 s` | `P1` | `22.67 °C` | `876.9 ppm` | `1.332e-3` | `0.0267 m/s` | `21.98 °C` | `-0.25` | `Category I` |
| `120.02 s` | `P2` | `22.76 °C` | `904.1 ppm` | `1.373e-3` | `0.0372 m/s` | `22.07 °C` | `-0.23` | `Category I` |
| `120.02 s` | `P3` | `23.73 °C` | `970.3 ppm` | `1.474e-3` | `0.0432 m/s` | `23.02 °C` | `-0.01` | `Category II` |
| `180.00 s` | `P1` | `21.99 °C` | `834.7 ppm` | `1.268e-3` | `0.0232 m/s` | `21.29 °C` | `-0.30` | `Category I` |
| `180.00 s` | `P2` | `21.96 °C` | `851.3 ppm` | `1.293e-3` | `0.0548 m/s` | `21.26 °C` | `-0.30` | `Category I` |
| `180.00 s` | `P3` | `22.91 °C` | `940.5 ppm` | `1.428e-3` | `0.0164 m/s` | `22.22 °C` | `-0.20` | `Category I` |
| `240.01 s` | `P1` | `21.69 °C` | `808.6 ppm` | `1.228e-3` | `0.0177 m/s` | `20.98 °C` | `-0.32` | `Category I` |
| `240.01 s` | `P2` | `21.56 °C` | `795.0 ppm` | `1.207e-3` | `0.0597 m/s` | `20.85 °C` | `-0.34` | `Category I` |
| `240.01 s` | `P3` | `22.45 °C` | `927.6 ppm` | `1.409e-3` | `0.0151 m/s` | `21.76 °C` | `-0.26` | `Category I` |
| `300.01 s` | `P1` | `21.52 °C` | `784.7 ppm` | `1.192e-3` | `0.0177 m/s` | `20.81 °C` | `-0.34` | `Category I` |
| `300.01 s` | `P2` | `21.40 °C` | `765.8 ppm` | `1.163e-3` | `0.0650 m/s` | `20.68 °C` | `-0.35` | `Category I` |
| `300.01 s` | `P3` | `22.18 °C` | `912.2 ppm` | `1.385e-3` | `0.0183 m/s` | `21.49 °C` | `-0.28` | `Category I` |

以下三图经 Ladybug Tools 无头导出，分别呈现二氧化碳时序演化、空气温度时序演化与末帧 $t = 300\text{ s}$ 三点着色及读数标注。

![零至三百秒三个监测点二氧化碳浓度时序演化与 IAQ 阈值对照图](assets/carbonfly-07-postprocessing-points/field_timeseries_co2.svg)

![零至三百秒三个监测点空气温度时序演化对照图](assets/carbonfly-07-postprocessing-points/field_timeseries_T.svg)

![末帧 t 等于 300 秒三个监测点二氧化碳着色与三维读数标注图](assets/carbonfly-07-postprocessing-points/field_points_t300.svg)

### 首次进入一类与持续保持一类

以室外 `400 ppm` 为基准，本例 `EN` 一类的浓度上限为 `950 ppm`。下表分开记录第一次跨过阈值，以及从哪一帧起后续采样值都满足阈值。两帧之间的跨越时刻可用相邻读数线性估算，

$$t_* \approx t_i+(t_{i+1}-t_i)\frac{C_*-C_i}{C_{i+1}-C_i}.$$

只对确实跨过阈值 $C_*$ 的相邻帧使用这个式子。`27.3 s` 等小数时刻是估计值，原始流场约每 `5 s` 保存一次。判断能否持续保持时，仍按实际保存帧检查。

| 三百秒统计指标 | `P1` 近窗西南下层 | `P2` 人体后侧活动区 | `P3` 高位暖回风层 |
| :--- | :---: | :---: | :---: |
| 气温总降幅 $\Delta T$ | `5.33 K` | `5.45 K` | `4.67 K` |
| $\text{CO} _ 2$ 全程峰值与时刻 | `1,000.0 ppm`, `0.0 s` | `1,000.0 ppm`, `0.0 s` | `1,082.8 ppm`, `60.0 s` |
| $\text{CO} _ 2$ 三百秒净降幅 | `215.3 ppm` | `234.2 ppm` | `87.8 ppm` |
| 首次达 `EN` 一类 `<= 950 ppm` | `70.0 s` | `27.3 s` | `144.5 s` |
| 后续帧均为 `EN` 一类的起点 | `70.0 s` | `75.0 s` | `145.0 s` |
| 达 `HK EPD` 卓越级 `<= 800 ppm` | `261.7 s` | `234.2 s` | `三百秒内未达标` |
| 全程最大风速与时刻 | `0.1051 m/s`, `40.0 s` | `0.1369 m/s`, `20.0 s` | `0.0991 m/s`, `30.0 s` |
| 全程平均风速幅值 | `0.0300 m/s` | `0.0601 m/s` | `0.0344 m/s` |

`P2` 横坐标 $x = 2.546\text{ m}$ 位于南窗宽度 $[1.2, 2.6]\text{ m}$ 内。自窗台下坠的冷流沿地板北进并在北墙与人体附近折返，使 `P2` 在 $t = 20.0\text{ s}$ 达到最高流速 `0.1369 m/s`，此时 $U_z = +0.0921\text{ m/s}$。

`P2` 约在 `27.3 s` 首次降到 `950 ppm`，到 `30.0 s` 已为 `944.4 ppm`，气温为 `24.40 °C`。同一帧，离窗更近的 `P1` 仍为 `996.6 ppm`。

从 `50 s` 到 `70 s`，`P2` 的浓度又回到 `952.2` 至 `954.8 ppm`。直到 `75 s` 这一帧起，后续读数才一直低于 `950 ppm`，比 `P1` 晚约 `5 s`。按首次跨越比较，`P2` 较早。按后续各帧都保持一类比较，顺序反了。该点全程平均风速 `0.0601 m/s`，约为 `P1` 的两倍，末帧为 `765.8 ppm` 与 `21.40 °C`。

`P1` 虽平面接近南墙 $y = 0.821\text{ m}$，但 $x = 1.000\text{ m}$ 位于窗洞西缘外侧，不在下坠射流正下方。其前 `30 s` 浓度微降至 `996.6 ppm`，随冷空气层自地板抬升而单调下降，于 `70.0 s` 稳定低于 `950 ppm`，于 `261.7 s` 低于 `800 ppm`。末帧气温 `21.52 °C`，浓度 `784.7 ppm`，风速 `0.0177 m/s`。

`P3` 位于 $z = 2.496\text{ m}$，高于窗楣 $z = 2.30\text{ m}$。室外新风需先清扫下半室，再将含碳暖空气推升经窗洞上部外排。开窗初期人体上升热羽流与 $46,000\text{ ppm}$ 呼气在 $t = 45$ 至 `75 s` 间扫过房间中上部，`P3` 浓度在 $t = 60.0\text{ s}$ 升至 `1,082.8 ppm`，短暂超出 `1,000 ppm`。

`P3` 约在 `144.5 s` 首次进入一类，对应的下一保存帧为 `145.0 s`，比 `P2` 持续保持一类的起点晚约 `70 s`。到末帧，`P3` 浓度仍为 `912.2 ppm`，气温为 `22.18 °C`。只在坐姿高度布点，会漏掉上部空间先升高、再缓慢回落的过程。

### 末帧 IAQ 分级与 Gagge 热舒适

`BF Carbonfly IAQ Comfort` 内置的七套国际二氧化碳空气品质标准按判定依据分为两类。第一类以相对室外基准浓度增量 $\Delta C = C - C_{\text{out}}$ 划分，包含欧盟 `EN 16798-1:2019`、新加坡 `SS 554:2016` 与巴西 `ABNT NBR 16401-3:2008 / NBR 17037:2023`，其等效绝对浓度上限随室外背景值 $C_{\text{out}}$ 线性平移。第二类以室内绝对体积浓度 $C$ 划分，包含日本 `LEHB`、中国香港 `HK EPD`、德国 `UBA 2008` 与马来西亚 `DOSH ICOP 2010`，其分档界线固定不变。

各标准在临界点上的不等式开闭区间必须严格区分。`EN` 四档依次为 $\Delta C \le 550$、$550 < \Delta C \le 800$、$800 < \Delta C \le 1350$ 与 $\Delta C > 1350\text{ ppm}$；`SS` 与 `NBR` 均以 $\Delta C \le 700\text{ ppm}$ 为 `Acceptable`、$\Delta C > 700\text{ ppm}$ 为 `Unacceptable`。绝对浓度标准中，`LEHB` 与 `DOSH` 均采用闭区间上限 $C \le 1000\text{ ppm}$ 为 `Acceptable`、$C > 1000\text{ ppm}$ 为 `Unacceptable`；`HK EPD` 以 $C \le 800\text{ ppm}$ 为 `Excellent Class`、$800 < C \le 1000\text{ ppm}$ 为 `Good Class`、$C > 1000\text{ ppm}$ 为 `Unacceptable`；德国 `UBA` 则对首档采用严格开区间 $C < 1000\text{ ppm}$ 为 `Hygienically safe`、闭区间 $1000 \le C \le 2000\text{ ppm}$ 为 `Hygienically conspicuous`、$C > 2000\text{ ppm}$ 为 `Hygienically unacceptable`。因此，本例初始背景浓度恰好为 $1000.0\text{ ppm}$ 时，在 `LEHB` 与 `DOSH` 下属于 `Acceptable`，在 `HK EPD` 下属于 `Good Class`，而在 `UBA` 下已落入 `Hygienically conspicuous`。

末帧 $t = 300.01\text{ s}$ 下，以室外基准 `400 ppm` 对全部 `3` 个有效流体点核验七套国际标准，结果如下表。

| IAQ 标准体系 | 判定依据与开闭区间 ppm | `P1`, `784.7 ppm` | `P2`, `765.8 ppm` | `P3`, `912.2 ppm` |
| :--- | :---: | :---: | :---: | :---: |
| `EN 16798-1` EU | $\Delta C \le 550$, $(550, 800]$, $(800, 1350]$, $> 1350$ | `Category I` | `Category I` | `Category I` |
| `LEHB` 日本建筑卫生法 | $C \le 1000$, $> 1000$ | `Acceptable` | `Acceptable` | `Acceptable` |
| `SS 554` SG | $\Delta C \le 700$, $> 700$ | `Acceptable` | `Acceptable` | `Acceptable` |
| `HK EPD` | $C \le 800$, $(800, 1000]$, $> 1000$ | `Excellent Class` | `Excellent Class` | `Good Class` |
| `UBA` DE | $C < 1000$, $[1000, 2000]$, $> 2000$ | `Hygienically safe` | `Hygienically safe` | `Hygienically safe` |
| `DOSH` MY | $C \le 1000$, $> 1000$ | `Acceptable` | `Acceptable` | `Acceptable` |
| `NBR` BR | $\Delta C \le 700$, $> 700$ | `Acceptable` | `Acceptable` | `Acceptable` |

三点在 `EN 16798-1`、`LEHB`、`SS 554`、`UBA`、`DOSH` 与 `NBR` 六套标准中均为最高等级。香港 `HK EPD` 卓越级上限为 $800\text{ ppm}$，`P1` 与 `P2` 达到 `Excellent Class`，占比 `66.67%`；`P3` 处于 `Good Class`，占比 `33.33%`。

同步由 Gagge 双节点模型在 `1.2 met`、`0.5 clo`、`50.0%` 相对湿度与坐姿条件下计算的末帧指标如下。

| 监测点 | 气温 $T$ | 风速 $\lvert \mathbf{U} \rvert$ | 标准有效温度 `SET` | 双节点 `PMV` | 皮肤温度 $T _ {\text{skin}}$ | 核心温度 $T _ {\text{core}}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `P1` | `21.52 °C` | `0.0177 m/s` | `20.81 °C` | `-0.34` | `32.59 °C` | `36.85 °C` |
| `P2` | `21.40 °C` | `0.0650 m/s` | `20.68 °C` | `-0.35` | `32.52 °C` | `36.85 °C` |
| `P3` | `22.18 °C` | `0.0183 m/s` | `21.49 °C` | `-0.28` | `33.02 °C` | `36.86 °C` |

初始时刻三点均为 `SET = 26.13 °C`、`PMV = +0.75`、`T_skin = 34.19 °C` 与 `T_core = 36.88 °C`。

末帧三点 `SET` 降至 `20.68` 至 `21.49 °C`，`PMV` 为 `-0.35` 至 `-0.28`，皮肤温度回落 `1.2` 至 `1.7 K`，核心温度保持 `36.85` 至 `36.86 °C`。三点末帧风速均低于最小对流风速下限 `0.10 m/s`，避开了南窗下坠气流核心最高约 `0.32 m/s` 的流速区。该 `0.10 m/s` 下限源自 Gagge 双节点模型在自然对流与强迫对流切换处的低风速保护，程序令有效风速 $v_{\text{eff}} = \max(\lvert \mathbf{u} \rvert, 0.10)\text{ m/s}$，用以防止静风区域内强迫对流换热系数趋零并保持皮肤最大润湿度经验式处于有效定义域内。

> [!NOTE]
> `BF Carbonfly IAQ Comfort` 在默认未接入 `_mrt_c_` 端口时以局部采样空气温度近似平均辐射温度。此外，本页时序曲线来自 `22,911` 个单元、未设置近壁棱柱层的早期归档网格，求解写盘间隔约 `5 s`，大于 `15 bpm` 正弦呼吸的 `4 s` 周期。解耦后处理可随时增加空间测点密度，但若需分辨单次呼吸周期的峰值与相位，必须在求解前缩短写盘间隔并重新求解。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow for Grasshopper and OpenFOAM* (`RWTH-E3D/carbonfly`). [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings addressing indoor air quality, thermal environment, lighting and acoustics*.
- Gagge, A. P., Stolwijk, J. A. J., & Nishi, Y. (1971). An effective temperature scale based on a simple model of human physiological regulatory response. *ASHRAE Transactions*, 77(1), 247–262.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). A standard predictive index of human response to the thermal environment. *ASHRAE Transactions*, 92(2B), 709–731.
- Umweltbundesamt (2008). Gesundheitliche Bewertung von Kohlendioxid in der Innenraumluft. *Bundesgesundheitsblatt — Gesundheitsforschung — Gesundheitsschutz*, 51(11), 1358–1369.
- Enterprise Singapore (2016). *SS 554:2016 Code of Practice for Indoor Air Quality for Air-Conditioned Buildings*.
- Hong Kong Environmental Protection Department (2019). *Guidance Notes for the Management of Indoor Air Quality in Offices and Public Places*.
- Department of Occupational Safety and Health Malaysia (2010). *Industry Code of Practice on Indoor Air Quality (ICOP IAQ 2010)*.
- ABNT (2023). *NBR 17037:2023 Qualidade do ar interior em ambientes não residenciais climatizados artificialmente — Padrões referenciais*.

## 相关页面

- [自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)
- [双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)
- [分体空调回流映射](Case-Carbonfly-06-Split-AC-Recirc-Transient.md)
- [垂直切片热力图与分级](Case-Carbonfly-08-Postprocessing-Heatmap.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 从 Honeybee Energy 壁温到 Carbonfly 室内气流与 CO₂ 分布

北京夏季午后，办公间的空调把室温维持在 `24 °C`，南向玻璃内表面却可达到 `30.28 °C`。在 CFD 模型中，玻璃附近的空气会受到这项温差的影响。如果给所有围护面统一指定室温，窗边这部分浮力驱动就会消失。

在 Grasshopper 案例 [`02_indoor_carbonfly_co2_and_hb_energy.gh`](../examples/grasshopper/02_indoor_carbonfly_co2_and_hb_energy.gh) 中，Honeybee Energy 先求出设计周内各围护面的温度。画布从中选取一个小时，把室内侧表面温度交给 Carbonfly 作为固定边界，送风口和人体仍由各自的组件控制。随后分别在穿过口部的竖向剖面和坐姿呼吸高度的水平面上读取浓度与热舒适指标。

## 1. 物理问题与控制方程

### 办公间几何、通风口与人员呼吸源

算例研究一座净尺寸为 $4.0 \times 4.0 \times 3.0\text{ m}$ 的南向单区办公间，空间范围覆盖 $x \in [0.0, 4.0]\text{ m}$、 $y \in [0.0, 4.0]\text{ m}$ 与 $z \in [0.0, 3.0]\text{ m}$，建筑空腔容积为 $48.0\text{ m}^3$。南向围护墙 $y = 0.0\text{ m}$ 上开设一扇宽 $2.8\text{ m}$、高 $1.5\text{ m}$ 的固定采光外窗 `south_window`，覆盖 $x \in [0.6, 3.4]\text{ m}$、 $z \in [0.9, 2.4]\text{ m}$，窗面积为 $4.2\text{ m}^2$，南向窗墙比为 `35%`。

机械通风采用符合常规办公吊顶尺度的局部散流器与回风口，从顶棚 $z = 3.0\text{ m}$ 平面挖除两处边长 `0.4 m` 的正方形开孔，面积均为 $0.16\text{ m}^2$。冷风送风口 `hvac_supply` 布置于靠近南窗区域的 $x \in [1.8, 2.2]\text{ m}$、 $y \in [0.6, 1.0]\text{ m}$，以垂直向下风速 $U_z = -0.35\text{ m/s}$ 送入温度 $19.0\thinspace^\circ\text{C}$、二氧化碳浓度 `400 ppm` 的空调新风，送风体积流量为 $Q _ {\text{sup}} = 0.16 \times 0.35 = 0.056\text{ m}^3/\text{s}$ 即 `56.0 L/s`，对应房间换气次数 `4.2 ACH`。回风口 `hvac_return` 位于北侧 $x \in [1.8, 2.2]\text{ m}$、 $y \in [3.0, 3.4]\text{ m}$，施加零参考表压与防回流出口边界 `PressureOutletBC`。

室内人员热源与二氧化碳源由 `BF Carbonfly Manikin` 生成的坐姿 LOD0 水密人体 `occupant_1` 承担，脚底中心位于 $(2.0, 2.0, 0.0)\text{ m}$ 并面向南侧外窗即 `-Y` 方向。人体肩宽 `0.40 m`、坐姿总高 `1.35 m`、体重 `70.0 kg`，Du Bois 体表面积为 `1.5312 m²`，躯干九个外表面维持 `34.0 °C` 恒温壁面边界以激发自然对流热羽流，该温度对应夏季薄衣轻办公状态下人体的常规平均皮肤与衣表等效温度。口鼻局部补丁 `occupant_1_mouth` 中心位于呼吸高度 $z = 1.18\text{ m}$，活动等级采用 `light` 轻度办公水平，其未缩放基准口部截面积为 $1.2 \times 10^{-4}\text{ m}^2$（区别于 Carbonfly 独立案例中常选用的 `heavy` 等级基准面积 $2.5 \times 10^{-4}\text{ m}^2$），肺通气量取 $\dot{V} _ E = 7.2\text{ L/min}$。在保持呼气体积流量守恒的前提下，按 `mouth_scale = 8.0` 将口部几何截面积放大 `8` 倍至 $A_m = 9.6 \times 10^{-4}\text{ m}^2$ 以保证贴体网格完整分辨，对应质量守恒呼气速度由下式决定，呼气温度取 `36.0 °C`，呼出二氧化碳浓度取 `38,000 ppm`（约 `3.8%` 体积分数，为成人轻办公呼出气体的常规生理参考值）。

$$U_m = \frac{\dot{V}_E}{60000\thinspace A_m} = \frac{7.2}{60000 \times 9.6 \times 10^{-4}} = 0.125\text{ m/s}$$

### 围护热耦合与多组分浮力辐射控制方程

上游 Honeybee Energy 按北京 TMYx 气象文件与 ASHRAE `2019::MediumOffice::ClosedOffice` 办公作息，在 IdealAir 空调维持室内空气 `24.0 °C` 制冷设定点的条件下，模拟 7 月 15 日至 7 月 21 日夏季设计周，并提取 7 月 21 日 15 时即 `HOY = 4839` 的逐面内表面温度写入 CFD 壁面边界。按平年日历核算，1 月至 6 月及 7 月前 20 日合计 `201` 个整天共 $201 \times 24 = 4{,}824$ 小时，叠加 7 月 21 日第 `15` 时恰好等于 `4839`。

流体求解采用 OpenFOAM Foundation v13 原生多组分可压缩浮力求解器 `foamRun -solver multicomponentFluid`，联立求解空气与二氧化碳两组分质量分数 $Y _ {\text{CO} _ 2}$、动量、显焓 $h$、`RNGkEpsilon` 湍流模型以及 P1 热辐射输运方程。其中 $\rho$ 为由理想气体状态方程决定的混合气体密度， $\mathbf{g}$ 为重力加速度， $G$ 为入射辐射通量， $a$ 为吸收系数。

$$\nabla \cdot (\rho \mathbf{u}) = 0, \qquad \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \boldsymbol{\tau}_{\text{eff}}$$

$$\nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left(\rho D_{\text{eff}} \nabla Y_{\text{CO}_2}\right)$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + a(G - 4\sigma T^4), \qquad -\nabla \cdot \left(\frac{1}{3a}\nabla G\right) = a(4\sigma T^4 - G)$$

### 空气品质与 Gagge 双节点热舒适评价

后处理通过 `BF Carbonfly IAQ Comfort` 将多组分质量分数 $Y _ {\text{CO} _ 2}$ 按空气与二氧化碳摩尔质量比换算为体积分数浓度 $\text{ppm} _ v$，并依据 EN 16798-1 标准以室内外浓度差 $\Delta C = C - C _ {\text{out}}$ 划分四级室内空气品质，室外基准浓度取 $C _ {\text{out}} = 400\text{ ppm}$。 $\Delta C \le 550\text{ ppm}$ 对应 `Category I`， $550 < \Delta C \le 800\text{ ppm}$ 对应 `Category II`， $800 < \Delta C \le 1350\text{ ppm}$ 对应 `Category III`， $\Delta C > 1350\text{ ppm}$ 对应 `Category IV`。

热舒适方面，组件同步执行 Gagge 双节点人体热调节模型，在静坐代谢率 `1.2 met`、夏季办公服装热阻 `0.5 clo` 与相对湿度 `50%` 条件下，结合 CFD 逐点风速与气温求解核心体温 $T _ {\text{core}}$、皮肤温度 $T _ {\text{skin}}$、标准有效温度 $\text{SET}$ 与 Gagge 预测平均投票数 $\text{PMV} _ {\text{Gagge}}$。其他室内多组分与瞬态呼吸案例参见 [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md) 与 [12 bpm 正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)。

## 2. Honeybee Energy 建筑热模型与能耗模拟

打开米制单位的 Rhino 8 文档并加载 [`02_indoor_carbonfly_co2_and_hb_energy.gh`](../examples/grasshopper/02_indoor_carbonfly_co2_and_hb_energy.gh)，全部能耗、求解与后处理开关默认保持关闭，打开后可直接预览完整建筑与人体几何并验证模型拓扑零错误。画布第一阶段使用官方 Ladybug Tools 与 HB-Energy 组件建立建筑热模型并输出 `eplusout.sql`。

![Honeybee Energy 办公间热模型与 EnergyPlus 模拟局部画布](assets/workflow-02-indoor-carbonfly-hb-energy/gh_snippet_01_hb_energy_sim.png)

画布左上角由原生 `Domain Box` 生成覆盖 $[0, 4] \times [0, 4] \times [0, 3]\text{ m}$ 的闭合房间体块 `Office Box`，连入 `HB Room from Solid` 的 `_geo` 端口。面板 `office_room` 接入 `_name_`，面板 `2019::MediumOffice::ClosedOffice` 接入 `_program_` 赋予典型独立办公室人员、照明、设备内热源及空调温控设定，开关 `Conditioned = True` 接入 `conditioned_` 启用理想空调系统。

下方南向采光窗由原生 `XZ Plane`、`Rectangle` 与 `Boundary Surfaces` 在 $y = 0.0\text{ m}$ 平面构建 $x \in [0.6, 3.4]\text{ m}$、 $z \in [0.9, 2.4]\text{ m}$ 的矩形窗面，连入 `HB Aperture` 的 `_geo` 端口，命名 `south_window` 并将 `operable_` 设为 `False` 表示空调季闭窗运行。随后 `HB Add Subface` 将窗体嵌入南墙并送入 `HB Model` 封装为 `office_hb_energy`。

中下方三条输出开关 `Zone Energy`、`Comfort Out` 与 `Surface Temp` 全部置为 `True` 接入 `HB Simulation Output`，确保 EnergyPlus 在结果数据库中完整写出 `Surface Inside Face Temperature` 与 `Zone Mean Air Temperature`。`LB Analysis Period` 设定 7 月 15 日至 7 月 21 日夏季设计周并与 `sim_output` 一同汇入 `HB Simulation Parameter`。右侧 `HB Model to OSM` 接收 `HB Model`、北京 TMYx 气象文件路径 `Beijing EPW` 与模拟参数 `sim_par`，将 `Write OSM` 与 `Run EnergyPlus` 切换为 `True` 后即可在约 `0.6 s` 内完成 EnergyPlus 计算并从 `sql` 端口输出 `eplusout.sql`。

## 3. 围护结构转换、吊顶送回风口与 LOD0 呼吸人体

画布第二阶段将同一座 Honeybee 建筑模型无损转换为 CFD 围护面，在吊顶挖除局部送回风口并置入坐姿人体，从几何尺度上保证建筑围护、空调末端与人员呼吸源严格对应。

![Honeybee 转 Butterfly 围护、吊顶送回风口与 LOD0 人体局部画布](assets/workflow-02-indoor-carbonfly-hb-energy/gh_snippet_02_ceiling_hvac_manikin.png)

上方支路将阶段 1 的 `HB Model` 接入 `BF From HB Model` 的 `_hb_model` 端口，`_mode_` 设为 `indoor`，`_operable_open_` 设为 `False`。组件按穿孔宿主面规则拆解出六面围护结构与南窗 `south_window`，保留全部 Honeybee 原始标识符。经 `BF Deconstruct Model` 提取面列表后，`BF Filter Faces` 沿 `normal_dir_ = +Z` 将顶棚面分离至 `matched`，其余六面含穿孔南墙、南窗、地面与三面侧墙直接进入 `unmatched`。

为在不破坏 EnergyPlus 标识符映射的前提下在顶棚开设风口，画布将 `matched` 送入 `BF Label Faces` 且 `_attribute_ = identifier`，把动态读取出的顶棚标识符 `label_text` 直接连入穿孔顶棚 `BF Face` 的 `_name_` 端口。如此一来，由原生 `Rectangle` 与 `Boundary Surfaces` 挖除两处 `0.4 × 0.4 m` 孔洞后的新顶棚面仍保持与 EnergyPlus 内部一致的表面标识。

中下方两条独立支路分别装配空调末端与人体呼吸源。送风口支路使用 `BF HVAC Inlet` 设定 `_role_ = supply`、竖向向下送风速度 `(0, 0, -0.35) m/s`、送风温度 `19.0 °C` 与新风二氧化碳 `400 ppm`，经 `BF Face` 赋予 `hvac_supply` 补丁名与 `(2, 3)` 表面加密级。回风口支路对称设置 `_role_ = return` 并赋予 `hvac_return` 与 `(2, 3)` 加密级。右侧 `BF Carbonfly Manikin` 在 `(2.0, 2.0, 0.0) m` 处生成朝向 `-Y`（`180.0°`）的坐姿人体 `occupant_1`，体表 `34.0 °C`、呼气量 `7.2 L/min`、口部缩放 `8.0`、呼气 `36.0 °C` 与 `38,000 ppm` 二氧化碳，直接输出九面躯干与一张口部补丁，与围护面、穿孔顶棚及送回风口汇入原生 `Merge` 组成完整面集 `All Faces`。

### 三维边界构型与中心剖面拓扑

下方轴测剖切图经 Ladybug Tools 无头管线导出，东侧 `+X` 墙面转为线框以呈现室内空间。图中可见吊顶蓝色 `hvac_supply` 与红色 `hvac_return` 局部风口、南墙采光窗轮廓、中央坐姿人体，以及位于 $x = 2.0\text{ m}$ 的蓝色竖向中心剖面线与 $z = 1.18\text{ m}$ 的青色坐姿呼吸带水平切面。

![办公间三维边界条件、吊顶风口与坐姿人体轴测图](assets/workflow-02-indoor-carbonfly-hb-energy/geom_bc_iso.svg)

竖向中心剖面 $x = 2.0\text{ m}$ 的二维拓扑图清晰标注了从左侧南窗 $y = 0.0\text{ m}$ 至右侧北墙 $y = 4.0\text{ m}$ 的尺度与边界热流位置，包括 `30.28 °C` 南向采光窗、顶部 `19.0 °C` 冷风送风口与回风口、`27.61 °C` 地面、`34.0 °C` 坐姿人体以及与 `z = 1.18 m` 呼吸带齐平的紫色口部呼吸补丁。

![中心竖向剖面几何尺度、热边界与呼吸带位置拓扑图](assets/workflow-02-indoor-carbonfly-hb-energy/geom_room_plan.svg)

## 4. 将 EnergyPlus 壁温传给室内模型

![贴体网格组装、EnergyPlus SQL 耦合与 Carbonfly 多组分配置局部画布](assets/workflow-02-indoor-carbonfly-hb-energy/gh_snippet_03_model_sql_carbonfly.png)

左侧由 `BF BlockMesh Settings` 构建覆盖 $[-0.25, 4.25] \times [-0.25, 4.25] \times [-0.25, 3.25]\text{ m}$、背景单元尺寸 `0.25 m` 的外扩背景盒，连入 `BF SnappyHexMesh Settings` 并以房间内部点 `(0.5, 2.0, 1.5) m` 作为保留域定位点，启用 4 核并行建网。加密尺度分工上，表面加密面向吊顶送回风口与人体躯干外包络，将贴壁尺度控制在约 `0.1 m` 量级（`(2, 3)` 级对应约 `0.0625` 至 `0.125 m`）以分辨风口射流剪切层与人体热羽流外形；针对人体呼吸带与口部紧邻区的体加密及高阶局部细化进一步压缩至 `0.05 m` 及以下尺度（口部 `(4, 5)` 级），从而在控制总单元规模的同时准确捕捉剧烈的二氧化碳浓度梯度。`BF Model` 汇总 `All Faces` 与贴体网格设置，输出研究类型为 `indoor` 的 `indoor_carbonfly_hb_energy` 模型。

将 `HB Model to OSM` 的 `sql` 输出接入 `BF Apply HB Energy SQL` 的 `_sql_file`。`_hoy_ = 4839` 指向 7 月 21 日 15 时，`_side_ = inside` 选择室内侧表面温度。保持 `_apply_airflow_ = False`，让 `BF HVAC Inlet` 继续控制吊顶散流器的速度。

`Apply SQL` 关闭时，模型直接通过组件，适合检查几何。打开后，先从 `report` 核对时刻、表面侧别和匹配数量，再按名称检查下表中的七个围护面。若缺少南窗，优先检查能耗模型是否输出内表面温度，以及转换后是否保留了 `south_window` 标识。

| 围护补丁标识符 | 表面语义类型 | EnergyPlus 内表面温度 |
| :--- | :--- | :---: |
| `south_window` | `Window` | `30.28 °C` |
| `office_room_Top` | `Roof` | `28.35 °C` |
| `office_room_Right` | `Wall` | `28.09 °C` |
| `office_room_Left` | `Wall` | `27.72 °C` |
| `office_room_Front` | `Wall` | `27.61 °C` |
| `office_room_Bottom` | `Floor` | `27.61 °C` |
| `office_room_Back` | `Wall` | `27.60 °C` |

在这一小时，南窗比热区空气高 `6.28 K`，屋顶内表面高 `4.35 K`。这两处温差可用来核对壁温传递。改变 `_hoy_` 后，应重新应用 SQL 并在新的算例目录中求解。切换下游切片的帧索引，只会读取已有 CFD 结果。

耦合完成的模型直接送入 `BF Carbonfly Properties`。组件设定 `_sim_mode_ = steady`、`_solver_mode_ = multicomponent`、室内初始背景二氧化碳 `400 ppm`、初始气温 `24.0 °C`，开启 P1 辐射 `_radiation_ = True` 与 `RNGkEpsilon` 湍流模型。画布的 `_end_time_ = 800` 表示迭代上限，`_write_int_ = 200` 表示每 200 步保存一次流场。

## 5. 模型检核、网格质量与多组分稳态求解

![模型校验、Carbonfly 求解执行、网格检查与解耦采样局部画布](assets/workflow-02-indoor-carbonfly-hb-energy/gh_snippet_04_validate_solve_probe.png)

把已经应用壁温的 `Carbonfly Model` 同时接到 `BF Validate Model` 和 `BF Run Carbonfly`。确认模型通过检查后，先打开 `Write Case`，核对 `report` 中的求解方案，再打开 `Run Solver`。建网后将 `case_dir` 接到 `BF Check Mesh`，计算完成后将 `solution` 接到 `BF Run PostProcess`。

### 贴体计算网格质量

以下两张 ParaView 无头渲染图沿竖向中心剖面 $x = 2.0\text{ m}$ 以 `Surface With Edges` 平行投影导出。全房间剖面清晰展示出 `0.25 m` 背景单元向吊顶送回风口 `(2, 3)` 级加密区及人体躯干 `(2, 3)` 级加密区的平顺过渡；局部放大图进一步确认口部 `(4, 5)` 级加密完整保留了 `occupant_1_mouth` 补丁且周围过渡多面体无畸变。

![中心竖向剖面全房间贴体计算网格 ParaView 无头渲染图](assets/workflow-02-indoor-carbonfly-hb-energy/mesh_full.png)

![坐姿人体躯干与口部局部加密网格放大 ParaView 无头渲染图](assets/workflow-02-indoor-carbonfly-hb-energy/mesh_zoom.png)

`checkMesh` 质量统计与主要边界补丁面数见下两表。流体域总容积 `47.892 m³` 精确等于 `48.0 m³` 房间容积扣除 `0.108 m³` 坐姿人体占据体积，全部几何与拓扑检查项均通过，失败检查数为 `0`。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `30,377` |
| 六面体单元数 | `27,164` |
| 过渡多面体单元数 | `3,213` |
| 总面数 | `100,075` |
| 内部面数 | `90,821` |
| 总顶点数 | `39,757` |
| 最大非正交角 | `31.48°` |
| 平均非正交角 | `8.76°` |
| 最大扭曲度 | `0.367` |
| 最大长宽比 | `1.828` |
| 流体域总容积 | `47.892 m³` |
| 失败检查数 | `0` |

| 关键补丁名称 | 物理边界条件 | OpenFOAM 补丁类型 | 面数 |
| :--- | :--- | :---: | :---: |
| `south_window` | `WallBC` 30.28 °C | `wall` | `264` |
| `office_room_Top` | `WallBC` 28.35 °C | `wall` | `1,504` |
| `office_room_Bottom` | `WallBC` 27.61 °C | `wall` | `1,684` |
| `office_room_Back` | `WallBC` 27.60 °C | `wall` | `828` |
| `office_room_Front` | `WallBC` 27.61 °C | `wall` | `1,092` |
| `office_room_Left` | `WallBC` 27.72 °C | `wall` | `1,095` |
| `office_room_Right` | `WallBC` 28.09 °C | `wall` | `1,095` |
| `hvac_supply` | `VelocityInletBC` -0.35 m/s | `patch` | `36` |
| `hvac_return` | `PressureOutletBC` 0 Pa | `patch` | `36` |
| `occupant_1_mouth` | `HumanRespirationBC` 38000 ppm | `patch` | `2` |
| `occupant_1_body_*` | `WallBC` 34.00 °C 合计九面 | `wall` | `1,618` |

### 多组分求解残差演变

采用 [`steady-staged` 分阶段方案](Guide-Methodology.md)时，先检查 `BF Apply HB Energy SQL` 的输出，确认目标时刻的内表面温度已传给围护面。将 `BF Carbonfly Properties` 的 `_end_time_` 调至 5,000，`_delta_t_` 设为 1，再把 `steady-staged` 接入 `BF Run Carbonfly` 的 `_numerics_`。预热和第二阶段共用这个迭代上限。未应用 SQL 的预览模型具有不同的热边界。

下表及后续切片来自早期 800 步计算。第 800 步的 `p_rgh` 初始残差为 `1.37e-02`，高于当前 `1e-5` 的目标。这组结果用于说明热边界传递与后处理，评估稳态浓度前需另行确认收敛。

| 求解变量 | 第 10 步残差 | 第 200 步残差 | 第 400 步残差 | 第 800 步残差 |
| :--- | :---: | :---: | :---: | :---: |
| $U_x$ | `6.29e-02` | `1.94e-02` | `7.85e-03` | `3.57e-03` |
| $U_y$ | `6.26e-02` | `1.79e-02` | `7.54e-03` | `3.14e-03` |
| $U_z$ | `1.35e-01` | `1.66e-02` | `7.43e-03` | `4.87e-03` |
| $p _ {\text{rgh}}$ | `3.96e-01` | `7.17e-02` | `3.74e-02` | `1.37e-02` |
| $h$ | `4.32e-02` | `1.53e-02` | `1.08e-02` | `6.78e-03` |
| $Y _ {\text{CO} _ 2}$ | `7.16e-02` | `1.47e-02` | `1.20e-03` | `1.45e-03` |
| $G$ | `6.94e-03` | `6.82e-04` | `8.47e-04` | `1.17e-03` |
| $k$ | `5.99e-02` | `2.22e-02` | `1.26e-02` | `8.14e-03` |
| $\varepsilon$ | `5.96e-02` | `1.27e-02` | `5.42e-03` | `3.23e-03` |

## 6. 竖向呼气羽流与水平呼吸带

![流场加载、Carbonfly IAQ 与 Gagge 热舒适及视口预览局部画布](assets/workflow-02-indoor-carbonfly-hb-energy/gh_snippet_05_iaq_comfort_preview.png)

后处理阶段通过 `BF Post Probe Grid` 与 `BF Run PostProcess` 独立提取 `U`、`T` 与 `CO2` 组分场，无需将大量探针写入求解期控制字典。画布内置两张可经 `Stream Filter` 自由切换的采样网格，分别为贯穿南窗、送回风口与坐姿人体口部的竖向中心剖面 $x = 2.0\text{ m}$（`40 × 30` 共 `1,200` 点，扣除人体内部遮挡后有效点 `1,174` 个）以及坐姿呼吸带水平切面 $z = 1.18\text{ m}$（`32 × 32` 共 `1,024` 点，扣除人体截断后有效点 `1,016` 个）。

下游 `BF Load Probe Result` 支持在速度矢量、摄氏气温与二氧化碳质量分数间切换，其 `color_mode_` 端口提供 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波四种显示模式（本算例采用 `1` 以平滑展示室内羽流梯度）。`BF Carbonfly IAQ Comfort` 读取同一 `result_json` 并按 `co2_unit_ = mass_fraction`、`EN` 标准与静坐姿态计算逐点 `CO2_ppm`、`SET`、`PMV_Gagge`、`T_skin_C` 与 `T_core_C`。两侧共享 `LB Color Range` 索引 `1` 对应的 `Nuanced` 连续色带（区别于索引 `0` 的 `Original` 色带），经 `Stream Filter` 与 `LB Preview VisualizationSet` 在边界预览、流场切片与空气品质舒适度图层间切换。两张采样切面的关键物理量统计见下表。

| 采样切片与物理量 | 最小值 | 平均值 | 95 分位或最大值 |
| :--- | :---: | :---: | :---: |
| 中心竖向剖面风速 $\lVert\mathbf{U}\rVert$ | `0.0064 m/s` | `0.1490 m/s` | `0.4420 m/s` |
| 中心竖向剖面气温 $T_a$ | `19.05 °C` | `25.93 °C` | `32.88 °C` |
| 中心竖向剖面二氧化碳 $C$ | `399.7 ppm` | `416.8 ppm` | `457.1 / 2718.8 ppm` |
| 呼吸带水平面风速 $\lVert\mathbf{U}\rVert$ | `0.0014 m/s` | `0.1053 m/s` | `0.2763 m/s` |
| 呼吸带水平面气温 $T_a$ | `24.72 °C` | `26.00 °C` | `26.80 °C` |
| 呼吸带水平面二氧化碳 $C$ | `399.6 ppm` | `407.3 ppm` | `425.7 / 812.9 ppm` |
| 呼吸带 Gagge 标准有效温度 $\text{SET}$ | `23.41 °C` | `25.27 °C` | `26.07 °C` |
| 呼吸带 Gagge $\text{PMV} _ {\text{Gagge}}$ | `+0.10` | `+0.54` | `+0.74` |

### 竖向中心剖面流场、热分层与二氧化碳呼气羽流

以下三张竖向中心剖面图（左端 $y = 0\text{ m}$ 为南向采光窗，右端 $y = 4\text{ m}$ 为北墙，底部 $z = 0\text{ m}$ 为地面，顶部 $z = 3\text{ m}$ 为顶棚）采用与画布一致的 `Nuanced` 色带、连续插值与外置三维图例无头导出，坐姿人体实体占据的 `26` 个置空单元留白显示。

![中心竖向剖面速度分布与冷风下沉射流可视化图](assets/workflow-02-indoor-carbonfly-hb-energy/field_U.svg)

速度切片图直观呈现了冷风下沉射流与热羽流的耦合结构。`19.0 °C` 空调冷风自顶部左侧 `hvac_supply` 以 `0.35 m/s` 垂直下吹，在负浮力加速作用下于射流核心达到 `0.4420 m/s` 峰值，冲抵靠近南窗的地板附近后沿底面向房间中部铺展并形成大尺度顺时针回流涡，最终汇入顶部右侧 `hvac_return` 回风口。人体前方形成低速滞止区，全剖面平均风速为 `0.1490 m/s`，符合办公人员无吹风感要求。

![中心竖向剖面空气温度分布与热羽流可视化图](assets/workflow-02-indoor-carbonfly-hb-energy/field_T.svg)

温度切片图清晰展示了 EnergyPlus 非均匀围护热边界与局部冷风、人体热源的平衡关系。顶部左侧蓝紫色区域清晰勾勒出 `19.05 °C` 的空调冷风射流，贴近左端 `30.28 °C` 南向玻璃窗与顶棚区域维持 `26.5 °C` 至 `28.5 °C` 的暖壁边界层，而中央 `34.0 °C` 坐姿人体头顶上方形成显著的局地高温热羽流（峰值 `32.88 °C`），全剖面均温为 `25.93 °C`。

![中心竖向剖面人员呼气二氧化碳羽流分布可视化图](assets/workflow-02-indoor-carbonfly-hb-energy/field_CO2.svg)

竖向剖面穿过 `occupant_1_mouth`，高浓度呼气沿体表热羽流向前上方抬升。图例上限为 `1,200 ppm`，口部附近采样峰值却达到 `2,718.8 ppm`，需要从数值输出读取。剖面均值为 `416.8 ppm`，95 分位为 `457.1 ppm`。按 `EN 16798-1` 分级，该剖面有效点中一类占 `99.74%`，三类和四类分别占 `0.09%` 与 `0.17%`。

### 坐姿呼吸带 Gagge 双节点热舒适分布

![坐姿呼吸带水平切面 Gagge 标准有效温度 SET 可视化图](assets/workflow-02-indoor-carbonfly-hb-energy/field_SET.svg)

换到 $z=1.18\ \mathrm m$ 的水平面，`1,016` 个有效点均属于一类，均值为 `407.3 ppm`，最高为 `812.9 ppm`。这张切片与竖向剖面覆盖的点不同，局部峰值相差很大。若要考察呼吸区暴露，可在口部附近增加不同高度的测点，避免把单张水平面的分级推广到整个房间。

水平面上的平均核心温度为 `36.87 °C`，平均皮肤温度为 `34.04 °C`。`SET` 范围为 `23.41` 至 `26.07 °C`，均值为 `25.27 °C`。`PMV_Gagge` 范围为 `+0.10` 至 `+0.74`，均值为 `+0.54`。南侧冷射流下冲区较凉，西北角和人体热羽流附近偏暖。若要单独判断非均匀壁温的影响，可固定风口、人体与网格，再与统一壁温的收敛结果逐点比较。

## 参考文献

- Persily, A., & de Jonge, L. (2017). *Carbon dioxide generation rates for building occupants*. Indoor Air, 27(5), 868–879. DOI: [`10.1111/ina.12383`](https://doi.org/10.1111/ina.12383).
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
- Yakhot, V., Orszag, S. A., Thangam, S., Gatski, T. B., & Speziale, C. G. (1992). *Development of turbulence models for shear flows by a double expansion technique*. Physics of Fluids A, 4(7), 1510–1520. DOI: [`10.1063/1.858424`](https://doi.org/10.1063/1.858424).
- EN 16798-1:2019. *Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings*. European Committee for Standardization.
- ASHRAE Standard 55-2020. *Thermal Environmental Conditions for Human Occupancy*. American Society of Heating, Refrigerating and Air-Conditioning Engineers.

## 相关页面

- [室外 UMCF 微气候与 Honeybee Radiance 耦合工作流](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)
- [机械通风与 LOD0 人体稳态求解](Case-Carbonfly-02b-Mech-Vent-Human-Steady.md)
- [双人体 Gagge 清醒与 Yan 2022 睡眠双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

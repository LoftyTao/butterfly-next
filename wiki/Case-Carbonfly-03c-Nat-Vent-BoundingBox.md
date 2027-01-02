# 单侧 36 度平开窗与室外包围盒自然通风瞬态求解

将平开窗向内旋转 $36^\circ$，窗外的冷空气会从哪一侧绕过窗扇，入室后又会落到哪里？要观察这条路径，需要把窗扇两侧的空气都纳入计算域。在 Grasshopper 中，房间厚墙和旋转窗扇构成固壁，窗洞把室内外空气连成一个流体域。

[双分区窗](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)指定了下窗进风速度，[动态窗](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)把室外条件直接施加在窗面。本例把来流边界移到建筑以南的包围盒上。读结果时，要把穿过整个包围盒的风量与穿过窗洞的风量分开。

本文以 Grasshopper 案例 [`examples/grasshopper/carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh`](../examples/grasshopper/carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh) 为对象。

该算例参考亚琛工业大学 E3D 研究所开源项目 `RWTH-E3D/carbonfly` 的包围盒示例，机构全称为 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building。构型呼应 Wang et al. (2017) 的研究。全文记录几何建模、局部加密网格、600 s 瞬态多组分求解以及跨室内外切片的空气品质与热舒适评估过程。

## 1. 室外来流与室内浮力

### 室内外一体化计算域

外部流场包围盒覆盖 $x \in [-1.75, 5.25]\text{ m}$、 $y \in [-7.0, 7.0]\text{ m}$ 与 $z \in [0.0, 7.5]\text{ m}$。其总尺寸为 $7.0\text{ m} \times 14.0\text{ m} \times 7.5\text{ m}$，名义总容积为 $735.0\text{ m}^3$。南侧迎风入口 `boundingBoxIn` 位于 $y = -7.0\text{ m}$，在 OpenFOAM Foundation v13 中由 `VelocityInletBC` 映射为速度 `fixedValue` $\mathbf{u} _ {\text{in}} = (0, 0.1, 0)\text{ m/s}$、温度 `fixedValue` $T _ {\text{out}} = 12.0\thinspace^\circ\text{C}$ 即 $285.15\text{ K}$、二氧化碳 `fixedValue` $400\text{ ppm}$ 与修正压力 `fixedFluxPressure`。北侧出口 `boundingBoxOut` 位于 $y = 7.0\text{ m}$，绑定 `PressureOutletBC`，在当前默认 `transient-v13` 配置下对速度写入 `pressureInletOutletVelocity`、对 `p_rgh` 写入 `prghUniformDensityHydrostaticPressure`，在 `standard` 配置下则对速度写入 `inletOutlet`、对 `p_rgh` 写入零表压 `fixedValue`。东、西、地面与顶面四面外盒壁面维持 $12.0\thinspace^\circ\text{C}$ 恒温无滑移边界。

包围盒中部设置壁厚 $0.20\text{ m}$ 的实体房间壳体 `wall`。其外轮廓为 $[-0.20, 3.70] \times [-0.20, 3.70] \times [0.0, 3.20]\text{ m}$，室内净空腔为 $[0.0, 3.50] \times [0.0, 3.50] \times [0.20, 3.00]\text{ m}$，名义室内容积为 $34.30\text{ m}^3$。南墙开设净宽 $1.40\text{ m}$、净高 $1.20\text{ m}$ 的矩形窗洞，范围为 $x \in [1.20, 2.60]\text{ m}$ 与 $z \in [1.10, 2.30]\text{ m}$，开口面积为 $1.68\text{ m}^2$。

窗洞内侧布置厚 $0.08\text{ m}$ 的平开窗扇 `window`。初始包络为 $[1.28, 2.52] \times [0.10, 0.18] \times [1.18, 2.22]\text{ m}$，四周保留 $0.08\text{ m}$ 间隙以免贴体网格畸变。窗扇绕西侧铰链轴 $(1.28, 0.14, 1.18)$ 沿 $+Z$ 轴向室内旋转开启 $36^\circ$，该中等开启度沿用上游 `RWTH-E3D/carbonfly` 示例并呼应 Wang et al. (2017) 的平开窗研究，兼顾有效换气截面积与窗扇导流遮挡效应。厚墙壳体与窗扇表面均维持 $T _ {\text{wall}} = 22.0\thinspace^\circ\text{C}$ 即 $295.15\text{ K}$ 等温无滑移边界，P1 辐射表面发射率与介质吸收系数 $\kappa$ 均取 Carbonfly 默认简化数值 $0.98$，用于室内灰体表面热辐射耦合近似，并不代表干燥洁净空气的真实红外吸收系数。

将计算域边界由窗洞平面外推至远场室外包围盒，并显式建出 $0.20\text{ m}$ 厚墙洞口与 $36^\circ$ 旋转窗扇实体，具有明确的流体力学优势。相较于[动态开窗](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)在窗面直接施加压力边界和[双分区窗](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)在窗面人为指定进风速度与分区高程，本构型中的窗洞不再是外边界，而是室内外连续流体域的内部通道。室外来流在建筑南立面形成的滞止压力分布、气流绕过厚墙洞口与 $36^\circ$ 窗扇时发生的动量偏转、流线收缩导致的缩脉系数即 vena contracta、窗扇后缘涡脱落以及入室冷重力流与外排暖羽流之间的湍流剪切混合，均不再依赖经验孔口流量系数 $C_d$ 或预设中性面高程，而是由室内外全域可压缩 Navier-Stokes、能量与组分方程直接耦合求解得出。

### 人体边界与初始条件

室内距南窗 $2.20\text{ m}$ 处放置坐姿 LOD0 呼吸人体 `occupant_1`。足底基点为 $(2.0, 2.2, 0.25)\text{ m}$，高出地板 $z = 0.20\text{ m}$ 处 $0.05\text{ m}$。肩宽为 $0.34\text{ m}$，胸厚为 $0.17\text{ m}$，总高为 $1.08\text{ m}$，头顶至口中心距为 $0.17\text{ m}$。朝向角为 $180^\circ$，面朝 $-Y$ 方向正对南窗。

体表温度维持 $34.7\thinspace^\circ\text{C}$ 即 $307.85\text{ K}$。人体组件选用 `heavy` 活动等级以取得较大的未缩放基准口面积 $2.5 \times 10^{-4}\text{ m}^2$，放大 `10` 倍后达 $0.0025\text{ m}^2$ 便于体网格稳定解析口腔射流。分钟通气量同时显式覆写为静息典型值 $7.2\text{ L/min}$ 即 $1.2 \times 10^{-4}\text{ m}^3/\text{s}$，对应名义质量守恒呼气速度 $0.048\text{ m/s}$，下游热舒适评估另按办公静坐代谢率 `met = 1.2` 独立设定。呼气温度为 $36.0\thinspace^\circ\text{C}$，二氧化碳浓度为 $46,000\text{ ppm}$。扣除厚墙 $14.036\text{ m}^3$、窗扇 $0.1032\text{ m}^3$ 与人体 $0.0624\text{ m}^3$ 后，理论流体总容积为 $720.7984\text{ m}^3$，其中室内有效流体容积为 $34.1344\text{ m}^3$。

初始时刻 $t = 0\text{ s}$ 全域空气静止。初始温度为 $T_0 = 26.85\thinspace^\circ\text{C}$ 即 $300.0\text{ K}$，初始二氧化碳浓度为 $C_0 = 1000\text{ ppm}$。结合建筑高度 $H_b = 3.2\text{ m}$、来流风速 $0.1\text{ m/s}$ 与初始温差 $\Delta T = 14.85\text{ K}$，理查森数估算如下。

$$\text{Ri} = \frac{g \beta \Delta T H_b}{U_{\text{in}}^2} \approx \frac{9.81 \times (1/293) \times 14.85 \times 3.2}{0.1^2} \approx 1.59 \times 10^2 \gg 1$$

### 瞬态多组分控制方程

计算域处于强浮力主导的混合自然通风区。OpenFOAM Foundation v13 的 `multicomponentFluid` 求解器在 Carbonfly 默认工程参考绝对压力 $p _ {\text{ref}} = 100{,}000\text{ Pa}$ 下联立求解可压缩连续性、RNG $k\text{-}\varepsilon$ 雷诺平均动量、显焓能量、二元理想气体组分输运与 P1 辐射方程。

$$\frac{\partial \rho}{\partial t} + \nabla \cdot (\rho \mathbf{u}) = 0$$

$$\frac{\partial (\rho \mathbf{u})}{\partial t} + \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\frac{\partial (\rho h)}{\partial t} + \nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot \left[\left(\alpha + \frac{\mu_t}{Pr_t}\right)\nabla h\right] + \kappa (G - 4\sigma T^4)$$

$$\frac{\partial (\rho Y_{\text{CO}_2})}{\partial t} + \nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{Sc_t}\right) \nabla Y_{\text{CO}_2}\right]$$

$$-\nabla \cdot \left(\frac{1}{3\kappa}\nabla G\right) = \kappa \left(4\sigma T^4 - G\right)$$

上述方程量纲严格一致。连续性与组分方程各项单位均为 $\text{kg/(m}^3\cdot\text{s)}$，动量方程各项单位为 $\text{N/m}^3$，显焓与 P1 辐射方程各项单位均为 $\text{W/m}^3$。式中 $p _ {\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$，层流动力热扩散系数 $\alpha = \lambda / c_p$ 与 $\mu_t / Pr_t$ 同具 $\text{kg/(m}\cdot\text{s)}$ 量纲，$\rho D _ {\text{CO} _ 2}$ 与 $\mu_t / Sc_t$ 亦同具 $\text{kg/(m}\cdot\text{s)}$ 量纲，湍流施密特数 $Sc_t = 0.7$，湍流普朗特数 $Pr_t = 0.85$，Stefan-Boltzmann 常数 $\sigma = 5.670374419 \times 10^{-8}\text{ W/(m}^2\cdot\text{K}^4)$。后处理按 $M _ {\text{air}} = 28.9647\text{ g/mol}$ 与 $M _ {\text{CO} _ 2} = 44.01\text{ g/mol}$ 将质量分数 $Y _ {\text{CO} _ 2}$ 换算为体积分数浓度 $\text{ppmv}$。

$$C_{\text{ppm}} = \frac{Y_{\text{CO}_2} / M_{\text{CO}_2}}{Y_{\text{CO}_2} / M_{\text{CO}_2} + (1 - Y_{\text{CO}_2}) / M_{\text{air}}} \times 10^6$$

## 2. 外部包围盒、厚墙与平开窗扇

在米制单位 Rhino 8 中打开 [`03c_simple_nat_vent_human_lod0_boundingbox.gh`](../examples/grasshopper/carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh)。所有运行开关默认保持关闭，第一至第五阶段按水平泳道展开。

### 室外包围盒与厚墙实体房间

![室外包围盒边界与厚墙实体房间壳体 Grasshopper 局部画布](assets/carbonfly-03c-nat-vent-boundingbox/gh_snippet_01_bbox_and_thick_shell.png)

顶部泳道定义南侧迎风入口 `boundingBoxIn`。`XZ Plane` 在 $y = -7.0\text{ m}$ 处创建覆盖 $[-1.75, 5.25] \times [0.0, 7.5]\text{ m}$ 的矩形。滑块 `Wind (m/s)` 取值 `0.10`，经 `Unit Y` 产生沿 $+Y$ 的来流矢量并接入 `BF HVAC Inlet`。该组件 `_role_` 设为 `supply`，`_supply_temp_c_` 设为 `12.0`，`co2_ppm_` 设为 `400`，随后连入 `BF Face` 并设 `_name_` 为 `boundingBoxIn`、`_type_` 为 `Inlet`。

第二条泳道在 $y = 7.0\text{ m}$ 构造等尺寸北侧出口 `boundingBoxOut`。曲面绑定零表压 `BF Outlet`，并经 `BF Face` 标记为 `Outlet`。第三条泳道合并西、东、地面与顶面四块外盒矩形，送入名为 `boundingBox` 的 `BF Face` 并接入 `12.0` 摄氏度 `BF Wall`。组件按顺序拆分为 `boundingBox_0` 至 `boundingBox_3` 四个补丁。外盒六面与背景网格重合，生成表面网格时仅导出墙壳、窗扇与人体即可连通室内外流场。

下方泳道通过布尔运算生成水密厚墙房间壳体。三个 `Domain Box` 分别定义外包盒 `Room Outer` `[-0.20, 3.70]×[-0.20, 3.70]×[0.0, 3.20]`、内腔 `Room Interior` `[0.0, 3.5]×[0.0, 3.5]×[0.20, 3.0]` 与窗洞切割盒 `Window Opening` `[1.2, 2.6]×[-0.35, 0.35]×[1.1, 2.3]`。

内腔与窗洞盒经 `Merge` 与 `Solid Union` 合并，再由 `Solid Difference` 从外包盒减去，输出 `Hollow Room Shell`。该壳体接入 `BF Face`，设 `_name_` 为 `wall`，`_bc_` 接 `22.0` 摄氏度 `BF Wall`，加密层级为 `1` 至 `2`，并将 `_as_mesh_` 设为 `True` 保持单一补丁。

### 36 度平开窗扇、加密盒与 LOD0 人体

![36 度平开窗扇、房间局部加密盒与 LOD0 人体 Grasshopper 局部画布](assets/carbonfly-03c-nat-vent-boundingbox/gh_snippet_02_casement_and_manikin.png)

上方泳道构造可调角度平开窗扇。`Domain Box` 生成未开启窗扇 `Casement Leaf` `[1.28, 2.52]×[0.10, 0.18]×[1.18, 2.22]`。滑块 `Casement Angle (deg)` 默认 `36`，沿用上游示例中等开启角以兼顾进排风通量与窗扇导流遮挡，范围 `5` 至 `90` 度，经 `Multiplication` 乘以角度转弧度换算因子 `0.01745329` 即 $\pi / 180$。

配合铰链点 `1.28, 0.14, 1.18` 与 `Unit Z` 轴送入 `Rotate 3D`，输出向内敞开 $36^\circ$ 的 `Open Casement`。窗扇接入名为 `window` 的 `BF Face`，复用 `Room Wall 22C` 边界，表面加密为 `2` 至 `3` 级，且保持 `Single Patch = True`。

中部泳道使用 `Domain Box` 建立覆盖房间与窗口近场的局部加密盒 `Room Refine Box`，范围为 `[-0.6, 4.2]×[-1.6, 4.2]×[0.0, 3.8]`。该盒向外包络厚墙体、南侧 $y \in [-1.6, -0.2]\text{ m}$ 窗外迎风近场及高出屋顶至 $z = 3.8\text{ m}$ 的热羽流过渡区，保证室内外穿窗交换流场具备均匀过渡分辨率。几何接入 `BF Refinement Region`，`_name_` 设为 `room_zone`，`_level` 设为 `1`。该加密区将外围 $0.40\text{ m}$ 背景单元细分至 $0.20\text{ m}$。

下方泳道通过 `BF Carbonfly Manikin` 生成坐姿呼吸人体。`Construct Point` 给定基点 `(2.0, 2.2, 0.25)`，面板依次传入 `_name_ = occupant_1`、`_width_ = 0.34`、`_height_ = 1.08`、`_stv_height_ = 0.17`、`_activity_ = heavy`、`_breath_rate_ = 7.2` 与 `_mouth_scale_ = 10.0`。

其余参数为 `_angle_ = 180.0`、`_body_temp_c_ = 34.7`、`_exhale_temp_c_ = 36.0`、`_exhale_co2_ = 46000`、`_transient_ = False` 与 `_weight_kg_ = 60.0`。当前画布保持恒定呼气，改变频率不会开启正弦呼吸。右侧六通道 `Merge` 汇集全部几何，共输出 `18` 个独立边界补丁。

> [!NOTE]
> `BF Carbonfly Manikin` 生成的九块体表壁面默认赋予 `2` 至 `3` 级加密，总面积为 `1.2147 m²`，与 Du Bois 体表面积 `1.2199 m²` 接近。口部补丁 `occupant_1_mouth` 自动赋予 `4` 至 `5` 级加密以防止贴体网格吞并。

### 三维轴测与纵剖面拓扑

下游 `BF Visualize by BC` 用于建网前的边界归属预检。下方两张 Ladybug Tools 无头导出图分别展示三维轴测剖切边界与 $X = 2.0\text{ m}$ 纵剖面尺寸拓扑。图中标示了 $7.0 \times 14.0 \times 7.5\text{ m}$ 外盒、绿色一级加密盒 `room_zone`、 $0.20\text{ m}$ 厚墙房间、橙色 $36^\circ$ 平开窗扇、朝南人体及紫色 $7.5 \times 4.0\text{ m}$ 采样切片框。

![单侧平开窗与室外包围盒三维轴测边界条件 Ladybug Tools 可视化图](assets/carbonfly-03c-nat-vent-boundingbox/geom_bc_iso.svg)

![X 等于 2.0 米室内外耦合垂直剖面尺寸与边界拓扑 Ladybug Tools 示意图](assets/carbonfly-03c-nat-vent-boundingbox/geom_section_yz.svg)

## 3. 计算网格与多组分求解配置

![显式背景网格、局部加密、模型装配与 Carbonfly 多组分属性 Grasshopper 局部画布](assets/carbonfly-03c-nat-vent-boundingbox/gh_snippet_03_blockmesh_refine_cfprops.png)

### 显式背景网格与属性装配

由于计算域显式包含室外包围盒，第二阶段改用 `BF BlockMesh Settings` 精确匹配外盒边界。`Box Min` 设为 `-1.75, -7.0, 0.0`，`Box Max` 设为 `5.25, 7.0, 7.5`，`_cell_size_` 面板设为 `0.40`，构建 `18 × 35 × 19` 的初始六面体网格。

`block_mesh` 接入 `BF SnappyHexMesh Settings`。流体保留点 `Inside Point` 置于西侧开阔室内空气域 `(0.6, 2.1, 1.5)`，远离人体与厚墙体，并经开启的窗洞连通室外空气域，一次保留室内外全部流体单元并剔除固体体积。`_n_procs_` 设为 `4`。

`BF Model` 在展平的 `faces_` 端口汇入全部 `18` 个补丁，在 `mesh_settings_` 端口接入贴体设置，在 `refinements_` 端口接入 `Room Zone Refine` 一级加密盒。`_study_type_` 设为 `indoor`，`_name_` 设为 `03c_simple_nat_vent_human_lod0_boundingbox`。模型向下连入 `BF Visualize by BC`，向右连入 `BF Carbonfly Properties`。

`BF Carbonfly Properties` 中 `_sim_mode_` 设为 `transient` 以启用 PIMPLE 瞬态求解。`_amb_co2_ppm_` 设为 `1000.0`，`_amb_temp_c_` 设为 `26.85`，`P1 Radiation` 设为 `True`，`_turbulence_` 设为 `RNGkEpsilon`。

`End Time` 设为 600 秒，`_delta_t_` 输入 0.05 秒，`_write_int_` 设为 10 秒。按当前默认设置，求解时的步长上限为 0.005 秒，目标最大库朗数为 0.5。

### 网格分级形态与质量核查

ParaView 平行投影无头渲染以 `Surface With Edges` 模式导出两张剖面网格。全图位于 $X = 2.0\text{ m}$ 纵剖面，局部放大图位于 $Z = 1.24\text{ m}$ 水平剖面。水平剖面同时穿过南墙窗洞、 $36^\circ$ 开启窗扇中下部与人体上躯干及口部加密区。

![X 等于 2.0 米室内外全包围盒纵剖贴体网格 ParaView 无头渲染图](assets/carbonfly-03c-nat-vent-boundingbox/mesh_full.png)

![Z 等于 1.24 米水平剖面南窗洞、36 度平开窗扇与人体局部加密网格 ParaView 放大图](assets/carbonfly-03c-nat-vent-boundingbox/mesh_zoom.png)

室外远场维持 $0.40\text{ m}$ 零级六面体单元。进入 `room_zone` 加密盒即 $y \in [-1.6, 4.2]\text{ m}$、 $z \in [0.0, 3.8]\text{ m}$ 后细化为 $0.20\text{ m}$ 一级单元。靠近厚墙壳体过渡至 $0.10\text{ m}$ 二级单元。 $Z = 1.24\text{ m}$ 放大图显示 $0.08\text{ m}$ 窗扇周围分布二至三级细密网格，最小边长约 $0.05\text{ m}$。人体前脸口部周围逐级细化至四至五级，边长约 $0.0125\text{ m}$。`checkMesh` 指标与十八个补丁面数汇总如下。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总网格单元数 | `76,218` |
| 室内流体区域单元数 | `31,481` |
| 六面体单元数 | `69,873` |
| 多面体过渡单元数 | `5,763` |
| 三棱柱与退化四面体单元数 | `582` |
| 总面数 | `246,014` |
| 总顶点数 | `93,791` |
| 全域流体总体积 | `720.7944 m³` |
| 室内流体有效体积 | `34.1202 m³` |
| 最大非正交角 | `53.351°` |
| 平均非正交角 | `8.201°` |
| 最大扭曲度 | `2.9738` |
| 最大长宽比 | `4.3620` |
| 最小单元体积 | `3.2862e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 对应几何 | 补丁类型 | 面数 |
| :--- | :--- | :---: | :---: |
| `boundingBoxIn` | 南侧室外迎风入口 $y = -7.0\text{ m}$ | `patch` | `342` |
| `boundingBoxOut` | 北侧室外背风出口 $y = 7.0\text{ m}$ | `patch` | `342` |
| `boundingBox_0` | 西侧外盒壁面 $x = -1.75\text{ m}$ | `wall` | `665` |
| `boundingBox_1` | 东侧外盒壁面 $x = 5.25\text{ m}$ | `wall` | `665` |
| `boundingBox_2` | 室外地面 $z = 0.0\text{ m}$ | `wall` | `1,359` |
| `boundingBox_3` | 外盒顶面 $z = 7.5\text{ m}$ | `wall` | `630` |
| `wall` | 0.20 m 厚墙实体房间壳体 | `wall` | `12,934` |
| `window` | 36 度开启单侧平开窗扇 | `wall` | `1,029` |
| `occupant_1_body_*` | 人体 9 块躯干壁面合计 | `wall` | `626` |
| `occupant_1_mouth` | 人体口部呼吸补丁 | `patch` | `6` |

网格检查全部通过且零警告。全域流体体积 `720.7944 m³` 与理论值 `720.7984 m³` 相差 `0.0006%`。室内流体体积 `34.1202 m³` 与理论值 `34.1344 m³` 相差 `0.04%`。`18` 个补丁完整保留，倾斜窗扇含 `1,029` 个贴体面，口部含 `6` 个边界单元。最大非正交角 `53.351°` 与最大扭曲度 `2.9738` 均在可稳定求解范围内。

## 4. 外盒通量与房间空气的置换过程

![模型校验、Carbonfly 瞬态求解与网格质量检查 Grasshopper 局部画布](assets/carbonfly-03c-nat-vent-boundingbox/gh_snippet_04_validate_and_run_cf.png)

### 瞬态推进与通量平衡

`BF Validate Model` 先检查边界与属性。依次打开 `BF Run Carbonfly` 的 `Write Case` 和 `Run Solver`。建网后将 `case_dir` 连接到 `BF Check Mesh` 和 `BF Load Mesh`，检查 `wall`、`window` 与 `occupant_1_mouth`。特别留意 `window` 对应的倾斜窗扇，在局部网格中确认窗扇边缘与墙体之间仍有空气通道。

本例当前默认方案为 `transient-v13`，已在启动阶段核查写出字典与初始化，其背风出口采用 `prghUniformDensityHydrostaticPressure` 与 `pressureInletOutletVelocity`，步长上限为 `0.005 s`、目标最大库朗数 `0.5`，恒定呼气口采用 `flowRateInletVelocity`。下文的 600 秒时序与图件来自早期 `76,218` 单元 `standard` 归档算例，背风出口采用零表压 `fixedValue` 与 `inletOutlet`，呼吸口采用 `15 bpm` 正弦呼吸，每步执行两轮外校正并放宽库朗数限制，步长最高达到 `0.400 s`，局部峰值库朗数达到 `9.54`，经 `1,798` 步推进至 `599.96 s`。比较开口流量时须同步核对压力出口类型、时间步长、口部通量模式与窗扇周围局部网格。

末步各方程初始残差分别为 $U_x = 2.40 \times 10^{-3}$、 $U_y = 1.05 \times 10^{-3}$、 $U_z = 1.44 \times 10^{-3}$、 $\text{CO} _ 2 = 4.18 \times 10^{-4}$、 $h = 7.09 \times 10^{-4}$、 $G = 3.06 \times 10^{-4}$、 $k = 1.53 \times 10^{-4}$ 与 $\varepsilon = 1.10 \times 10^{-4}$。连续性全局误差为 $-2.46 \times 10^{-10}$，累计误差为 $1.07 \times 10^{-4}$。

在 $t = 599.96\text{ s}$ 对 `18` 个补丁作质量通量积分。`boundingBoxIn` 净进流为 `-6.412427 kg/s`，与截面 $52.5\text{ m}^2$、风速 $0.1\text{ m/s}$、密度约 $1.221\text{ kg/m}^3$ 乘积一致。`boundingBoxOut` 排出为 `+6.412086 kg/s`，`occupant_1_mouth` 质量通量为 `+3.16e-05 kg/s`，其余 `15` 个固壁通量为零。包围盒进出口相对误差为 `0.0053%`，计入口部源后的全域净相对误差为 `0.0048%`。

由入口面积和速度算出的 $52.5\times0.1=5.25\ \mathrm{m^3/s}$ 包括从建筑两侧和屋顶绕行的空气。要估计房间换气次数，应在窗洞净开口上取法向速度，按方向分别积分，再用进入室内的体积流量除以室内净容积。直接用外盒入口流量代入，会把绕流也计入房间通风。

### 时间序列演化特征

下表汇总九个代表时刻的三维室内体均值，以及 $X = 2.0\text{ m}$ 切片内三处子区的均值。室内区为 $y \in [0, 3.5]\text{ m}$ 与 $z \in [0.2, 3.0]\text{ m}$，含 `146` 点。室外迎风区为 $y < -0.2\text{ m}$，含 `176` 点。北侧背风与屋顶上方区含 `101` 点。

| 时刻 s | 3D 室内体均 T °C | 3D 室内体均 CO₂ ppm | 切片室内均值 T °C | 切片室内均值 CO₂ ppm | 切片迎风区均值 T °C | 切片尾流区均值 T °C |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0.0` | `26.85` | `1000.0` | `26.85` | `1000.0` | `26.61` | `26.77` |
| `30.1` | `24.96` | `973.0` | `24.43` | `977.1` | `18.50` | `22.09` |
| `60.1` | `22.27` | `855.8` | `22.20` | `877.4` | `16.83` | `20.56` |
| `119.9` | `20.12` | `701.6` | `20.03` | `729.8` | `15.30` | `18.30` |
| `179.9` | `19.30` | `598.0` | `19.20` | `636.5` | `14.81` | `17.10` |
| `240.0` | `19.01` | `531.2` | `18.91` | `569.0` | `14.79` | `16.69` |
| `299.9` | `18.95` | `492.2` | `18.80` | `528.6` | `14.88` | `16.73` |
| `420.0` | `18.98` | `460.4` | `18.87` | `484.8` | `14.92` | `16.70` |
| `600.0` | `19.01` | `452.8` | `18.89` | `475.3` | `14.94` | `16.70` |

演化过程分为三个阶段。`0` 至 `30 s` 为冷重力流推进期。入口 `12.0 °C` 空气需沿地面行进约 `6.8 m` 才到达南立面。迎风区切片均温在前 `30 s` 内从 `26.61 °C` 降至 `18.50 °C`，降幅 `8.11 °C`。室内体均二氧化碳仅下降 `27.0 ppm`，初期降温主要源于 `22 °C` 壁面冷却与窗口热交换。

`30` 至 `240 s` 为双向热压交换与快速稀释期。室外冷流抵达窗台后从窗洞下半部绕过 $36^\circ$ 窗扇入室，较暖空气由上部排出。室内体均温度从 `24.96 °C` 降至 `19.01 °C`，体均浓度从 `973.0 ppm` 降至 `531.2 ppm`。切片平面 $X = 2.0\text{ m}$ 穿过人体呼气轴线，切片室内均浓度系统性高于全室体均值约 `22` 至 `38 ppm`，末帧为 `475.3 ppm` 对比 `452.8 ppm`。

`240 s` 以后，室内平均气温在 `300 s` 附近降至 `18.95 °C`，随后回到 `19.01 °C`。`480 s` 至 `600 s`，室内平均浓度又下降 `3.1 ppm`，末帧为 `452.8 ppm`。这些均值变化趋缓，窗洞附近的双向交换与口部的周期起伏仍在继续。

## 5. 穿过窗扇的室内外连续剖面

![跨室内外垂直切片时序采样、IAQ 与 Gagge 热舒适及 Ladybug 预览 Grasshopper 局部画布](assets/carbonfly-03c-nat-vent-boundingbox/gh_snippet_05_post_iaq_preview.png)

后处理与求解阶段解耦，修改切片坐标、切换时间帧或变更标准均无须重算。上半泳道中，滑块 `Slice X (m)` 默认 `2.0` 以穿过窗洞与人体中轴，范围 `0.2` 至 `3.3`，与面板 `-3.0` 和 `0.0` 组成原点 `(2.0, -3.0, 0.0)`。原点驱动 `YZ Plane` 与 `Rectangle` 生成 `0 To 7.5` 乘 `0 To 4.0` 的跨界切片框，覆盖 $y \in [-3.0, 4.5]\text{ m}$ 与 $z \in [0.0, 4.0]\text{ m}$，在同一剖面同时涵盖南侧 $y \in [-3.0, -0.2]\text{ m}$ 室外迎风近场、窗洞双向置换区、$y \in [0.0, 3.5]\text{ m}$ 室内全纵深以及北侧背风与屋顶上方尾流区。

曲面经 `Boundary Surfaces` 与 `Mesh Surface` 剖分为 `U = 30`、`V = 16` 共 `480` 个单元，边长 `0.25 m` 与 `room_zone` 一级体网格 `0.20 m` 尺度匹配，兼顾穿窗流场解析度与 60 帧批量采样速度。网格送入 `BF Post Probe Grid`，设 `_name_` 为 `cf_slice`，`_fields_` 为 `CO2`、`T` 与 `U`。

探针网格与 `solution` 接入 `BF Probe Series`，开启 `Run Post` 输出全部时刻序列。落入固体内部的 `57` 个中心点按原索引置空，包括厚墙与楼板内 `49` 点、平开窗扇内 `4` 点及人体内 `4` 点。其余 `423` 个有效流体点包含室内 `146` 点、迎风区 `176` 点与背风及屋顶上方 `101` 点。通过 `List Item` 与 `Frame Index` 滑块可定位至末帧 $t = 599.96\text{ s}$。

下半泳道将选定帧并行分流。`BF Load Probe Result` 在 `CO2`、`T_C` 与 `U` 间切换并设 `color_mode_ = 1`，其中 `0` 至 `3` 分别对应单元常色、连续平滑插值、格心点保留与邻域平滑显示。`BF Carbonfly IAQ Comfort` 设 `co2_unit_ = mass_fraction` 与 `_outdoor_co2_ = 400`，依据值列表 `IAQ Standard` 切换七套标准。

热舒适同时调用纯 Python Gagge 双节点模型，参数为 `_rh_ = 50.0`、`_met_ = 1.2`、`_clo_ = 0.5` 与 `_position_ = sitting`。共享的 `LB Color Range` 索引 `0` 与 `LB Legend Parameters` 统一采用 Ladybug 默认 `Original` 蓝绿黄红渐变色带。最右侧 `Stream Filter`、`IAQ / Comfort Metric` 与 `LB Preview VisualizationSet` 控制图层切换。

## 6. 窗洞双向交换与室内空气品质

### 统计汇总与切片可视化

下表列出 $t = 599.96\text{ s}$ 时室内 `146` 点与跨界全切片 `423` 点的物理场及热舒适统计。下方四张 $X = 2.0\text{ m}$ 垂直切片对齐画布 `LB Color Range` 索引 `0` 与 `color_mode_ = 1`，叠加厚墙、 $36^\circ$ 窗扇截面与人体轮廓。

| 末帧指标 $t = 599.96\text{ s}$ | 室内最小 | 室内均值 | 室内最大 | 全切片最小 | 全切片均值 | 全切片最大 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 空气温度 `T` °C | `12.80` | `18.89` | `21.25` | `12.18` | `16.73` | `21.25` |
| 二氧化碳浓度 `CO2` ppm | `429.5` | `475.3` | `2,356.1` | `417.8` | `600.4` | `2,356.1` |
| 风速幅值 `U` m/s | `0.012` | `0.095` | `0.446` | `0.012` | `0.254` | `0.749` |
| 标准有效温度 `SET` °C | `9.49` | `17.99` | `20.53` | `7.34` | `14.96` | `20.53` |
| Gagge `PMV` | `-1.94` | `-0.67` | `-0.36` | `-2.22` | `-1.09` | `-0.36` |
| 皮肤温度 `T_skin` °C | `27.98` | `31.16` | `32.43` | `27.38` | `29.90` | `32.43` |
| 核心温度 `T_core` °C | `36.80` | `36.84` | `36.85` | `36.78` | `36.82` | `36.85` |

![末帧 600 秒跨室内外空气温度垂直切片 Ladybug Tools 可视化图](assets/carbonfly-03c-nat-vent-boundingbox/field_T.svg)

![末帧 600 秒跨室内外二氧化碳浓度垂直切片 Ladybug Tools 可视化图](assets/carbonfly-03c-nat-vent-boundingbox/field_CO2.svg)

![末帧 600 秒跨室内外风速幅值垂直切片 Ladybug Tools 可视化图](assets/carbonfly-03c-nat-vent-boundingbox/field_U.svg)

![末帧 600 秒跨室内外 Gagge 标准有效温度 SET 垂直切片 Ladybug Tools 可视化图](assets/carbonfly-03c-nat-vent-boundingbox/field_SET.svg)

温度与风速切片展示了窗洞处的双向浮力置换。南侧入口风速为 `0.10 m/s`。因 `12.0 °C` 冷空气负浮力作用，近地面加速形成贴地重力流，迎风峰值风速为 `0.749 m/s`，最低温度为 `12.18 °C`。气流撞击南墙后分为两股。主股沿墙爬升越过 `22.0 °C` 屋顶，屋面迎风角风速为 `0.50` 至 `0.62 m/s`。另一股经窗洞下部 $z \in [1.1, 1.7]\text{ m}$ 入室。

受向内 $36^\circ$ 开启窗扇的导流遮挡，入室冷流偏折向下滑向地板。窗下地板区风速为 `0.22` 至 `0.45 m/s`，温度降至 `12.80` 至 `16.0 °C`。室内中上部暖空气维持 `19.5` 至 `21.25 °C`，沿窗洞上缘 $z \in [1.9, 2.3]\text{ m}$ 向外排出，构成下进上出的双层流型。受窗扇阻隔，室内占用区平均风速为 `0.095 m/s`。

二氧化碳切片呈室内稀释与室外分层并存格局。室内除口前呼气羽流核心峰值达 `2,356.1 ppm` 外，其余主体区域稀释至 `430` 至 `510 ppm`，室内第 95 百分位数为 `530.6 ppm`。室外贴地冷流核心为 `418` 至 `460 ppm`。室外 $z > 2.2\text{ m}$ 上空保留了初始 `26.85 °C`、`1000 ppm` 的较暖空气团，迎风区均值 `675.3 ppm`，背风及屋顶上方均值 `650.7 ppm`。

同一帧有三个不同的浓度均值。室内三维单元按体积加权为 `452.8 ppm`，只取剖面内的 `146` 个室内点为 `475.3 ppm`，纳入室外空气后全部 `423` 个有效点为 `600.4 ppm`。若要比较窗扇角度对室内空气品质的影响，应保持室内统计范围一致，避免把室外初始空气的置换过程算进去。

### 国际 IAQ 分级与热舒适分布

下表列出室内 `146` 个有效流体点在七套标准下的分级统计，室外基准为 `400 ppm`。

| 国际空气品质标准 | 最优等级室内占比 | 次优等级室内占比 | 不达标室内占比 |
| :--- | :---: | :---: | :---: |
| 欧洲 CEN/EN 16798-1:2019 | `99.32%` Category I | `0.00%` Category II | `0.68%` Category IV |
| 日本 LEHB 建筑卫生法 | `99.32%` Acceptable | 无中间级 | `0.68%` Unacceptable |
| 新加坡 SS 554:2016 | `99.32%` Acceptable | 无中间级 | `0.68%` Unacceptable |
| 香港 HK EPD 室内空气指引 | `97.95%` Excellent | `1.37%` Good | `0.68%` Unacceptable |
| 德国 UBA 2008 卫生指引 | `99.32%` Safe | `0.00%` Conspicuous | `0.68%` Unacceptable |
| 马来西亚 DOSH ICOP 2010 | `99.32%` Acceptable | 无中间级 | `0.68%` Unacceptable |
| 巴西 ABNT NBR 16401-3 | `99.32%` Acceptable | 无中间级 | `0.68%` Unacceptable |

`146` 个室内点中有 `145` 点即 `99.32%` 在 EN 16798-1、LEHB、SS 554、UBA、DOSH 与 NBR 标准下达到最高等级。在门槛 `800 ppm` 的 HK EPD 下，`97.95%` 达到 Excellent，`1.37%` 达到 Good。唯一的超标点占 `0.68%`，位于人体口部呼出核心 `2,356.1 ppm` 处。

室内核心活动区气温为 `19.0` 至 `21.2 °C`，平均 `SET` 为 `17.99 °C`，平均 `PMV` 为 `-0.67`，第 95 百分位 `SET` 为 `20.23 °C`。紧贴窗台下方及窗扇边缘的冷流下沉区受 `13` 至 `15 °C` 低温与 `0.30` 至 `0.45 m/s` 局地气流叠加影响，局部 `SET` 降至 `9.49 °C`，`PMV` 为 `-1.94`，皮肤温度为 `27.98 °C`。

> [!NOTE]
> 本算例的计算假设如下。计算采用单一 `76,218` 单元 `snappyHexMesh` 网格且未添加壁面棱柱边界层，未开展网格与时间步独立性对比。初始场在包含室外包围盒在内的全域均赋为 `26.85 °C` 与 `1000 ppm`，使室外上空在 `0.1 m/s` 低风速下保留了暖分层气团。`BF Carbonfly IAQ Comfort` 默认以局部空气温度近似平均辐射温度。早期计算的末帧位于吸气尾段，口部通量与当前恒定呼气算例不同。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow (`RWTH-E3D/carbonfly`)*. [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Wang, J., Wang, S., Zhang, T., & Battaglia, F. (2017). *Assessment of single-sided natural ventilation driven by buoyancy forces through variable window configurations*. Energy and Buildings, 139, 762–779.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A Standard Predictive Index of Human Response to the Thermal Environment*. ASHRAE Transactions, Vol. 92, Part 2B, pp. 709–731.
- European Committee for Standardization (2019). *EN 16798-1:2019 Energy Performance of Buildings — Ventilation for Buildings — Part 1: Indoor Environmental Input Parameters for Design and Assessment of Energy Performance of Buildings*.

## 相关页面

- [自然通风动态开窗瞬态求解](Case-Carbonfly-03a-Nat-Vent-Human-Transient.md)
- [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 机械通风与 LOD0 人体稳态求解

在[无排放房间](Case-Carbonfly-01b-Mech-Vent-Steady.md)中，稳态 CO₂ 浓度可以直接与送风浓度比较。加入一名持续呼气的人体后，回风还要带走口部排入的 CO₂。此时即使送风和回风的空气质量流率已经接近，组分收支仍可能相差很大。

本文以 Grasshopper 案例 [`examples/grasshopper/carbonfly/02b_simple_mech_vent_human_lod0_steadystate.gh`](../examples/grasshopper/carbonfly/02b_simple_mech_vent_human_lod0_steadystate.gh) 为对象。

该算例对应亚琛工业大学能源效率与可持续建筑研究所 RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D) 开源项目 [`RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly) 的含人体机械通风稳态基准。

沿 Grasshopper 画布分别追踪送风口、口部和回风口。先估算充分混合时的排风浓度，再核对三个边界的积分通量，最后用穿过人体的剖面观察呼吸带与全室均值的差异。房间浓度随时间的变化见[机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)。

## 1. 持续呼气时的排风浓度估算

### 1.1 计算域与人体呼吸参数

计算域为长 $L_x = 3.5\text{ m}$、宽 $L_y = 3.5\text{ m}$、高 $H = 3.0\text{ m}$ 的房间，覆盖 $[0, 3.5] \times [0, 3.5] \times [0, 3.0]\text{ m}^3$，总容积 $V _ {\text{room}} = 36.75\text{ m}^3$。天花板平面 $z = 3.0\text{ m}$ 沿 $X \in [1.75, 2.45]\text{ m}$ 对称开设两处 $0.70 \times 0.70 = 0.49\text{ m}^2$ 的方形风口。送风口 `inlet` 位于 $y \in [0.35, 1.05]\text{ m}$，回风口 `outlet` 位于 $y \in [2.10, 2.80]\text{ m}$。

坐姿简化人体 LOD0 Manikin 的脚部基准点位于 $(2.0, 2.2, 0.2)\text{ m}$。`BF Carbonfly Manikin` 默认面向站姿成人设定肩宽 $0.40\text{ m}$、身高 $1.70\text{ m}$、体表温度 $34.0\ ^\circ\text{C}$ 与呼气浓度 $38{,}000\text{ ppm}$；本例画布对照上游 `RWTH-E3D/carbonfly` 稳态基准覆写为坐姿人体参数，肩宽 $W = 0.34\text{ m}$，胸厚由代码按 $D = \max(0.05, 0.5W)$ 自动取为 $0.17\text{ m}$，总高 $h = 1.08\text{ m}$，占据 $x \in [1.83, 2.17]\text{ m}$、 $y \in [2.115, 2.285]\text{ m}$、 $z \in [0.20, 1.28]\text{ m}$。绕 $Z$ 轴旋转 $180^\circ$ 后，面部正对 $-Y$ 方向。人体固体体积 $V _ {\text{body}} = 0.06242\text{ m}^3$，扣除后有效空气容积为 $V _ {\text{air}} = 36.6876\text{ m}^3$。

体重取 $m_b = 60.0\text{ kg}$，按 Du Bois 体表面积经验式得到参考面积 $1.2199\text{ m}^2$，与棱柱外表面积扣除口部后九面水密几何总面积 $1.2147\text{ m}^2$ 高度吻合。

$$\text{BSA} = 0.007184 \cdot H_{\text{cm}}^{0.725} \cdot m_b^{0.425} = 1.2199\text{ m}^2$$

口部中心距头顶垂直距离 `stv_height` 为 $0.17\text{ m}$，世界坐标为 $(2.0, 2.115, 1.11)\text{ m}$。在 `BF Carbonfly Manikin` 中，`light`、`medium`、`heavy` 三档活动等级对应的未缩放基准口面积分别为 $1.2 \times 10^{-4}\text{ m}^2$、$1.8 \times 10^{-4}\text{ m}^2$ 与 $2.5 \times 10^{-4}\text{ m}^2$。模型选取 `heavy` 等级并设缩放系数 `mouth_scale = 10.0`，将矩形口孔按 `1.5` 宽高比放大至目标面积 $A_m = 2.50 \times 10^{-3}\text{ m}^2$，即宽 $61.2\text{ mm}$、高 $40.8\text{ mm}$，由前胸四块无重叠矩形面围绕封装，以确保体网格稳定解析口腔射流。

肺分钟通气量显式覆写为静息典型值 $\dot{V} _ {\text{exh}} = 7.2\text{ L/min} = 1.20 \times 10^{-4}\text{ m}^3/\text{s}$ 并保持流量守恒，由此折算平均呼气风速 $U _ {\text{mouth}} = \dot{V} _ {\text{exh}} / A_m = 0.0480\text{ m/s}$，口部入口湍流强度与混合长度分别取 `0.1` 与 `0.015 m`；下游热舒适评估则另按办公静坐代谢率 `met = 1.2` 独立设定。口部沿 $(0, -1, 0)$ 呼出 $36.0\ ^\circ\text{C}$、即 $309.15\text{ K}$ 及体积分数 $C _ {\text{exh}} = 46{,}000\text{ ppm}$ 的气体，九面体表维持 $34.7\ ^\circ\text{C}$、即 $307.85\text{ K}$ 恒温无滑移边界。

### 1.2 控制方程、全局组分平衡与排污效率

室内空气由干空气 $M _ {\text{air}} = 28.9647\text{ kg/kmol}$、$c _ {p,\text{air}} = 1005\text{ J/(kg K)}$ 与二氧化碳 $M _ {\text{CO} _ 2} = 44.01\text{ kg/kmol}$、$c _ {p,\text{CO} _ 2} = 844\text{ J/(kg K)}$ 构成二元理想气体混合物，热物性参考绝对压力采用 Carbonfly 默认工程基准 $p _ {\text{ref}} = 100{,}000\text{ Pa}$，区别于海平面标准大气压 $101{,}325\text{ Pa}$，动力黏度遵循 Sutherland 公式。OpenFOAM Foundation v13 `multicomponentFluid` 在稳态 RANS 框架下联立 RNG $k\text{-}\varepsilon$ 湍流与 P1 辐射模型求解连续性、动量、显焓与动能耦合能量、二氧化碳质量分数、理想气体状态方程及入射辐射 $G$ 输运方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u} \mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x}) \nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) + \nabla \cdot (\rho \mathbf{u} K) = \nabla \cdot \left[\left(\alpha + \frac{\mu_t}{Pr_t}\right)\nabla h\right] + \rho \mathbf{u} \cdot \mathbf{g} + S_{\text{rad}}$$

$$\nabla \cdot (\rho \mathbf{u} Y_{\text{CO}_2}) = \nabla \cdot \left[\left(\rho D_{\text{CO}_2} + \frac{\mu_t}{Sc_t}\right)\nabla Y_{\text{CO}_2}\right]$$

$$\rho = \frac{p}{R_u T \left(Y_{\text{CO}_2}/M_{\text{CO}_2} + (1 - Y_{\text{CO}_2})/M_{\text{air}}\right)}$$

$$-\nabla \cdot \left(\frac{1}{3\kappa}\nabla G\right) = \kappa (4\sigma T^4 - G), \qquad S_{\text{rad}} = \kappa (G - 4\sigma T^4)$$

式中 $p _ {\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$，重力加速度 $\mathbf{g} = (0, 0, -9.81)\text{ m/s}^2$，通用气体常数 $R_u = 8314.46\text{ J/(kmol K)}$，Stefan-Boltzmann 常数 $\sigma = 5.67037 \times 10^{-8}\text{ W/(m}^2\text{ K}^4\text{)}$，$K = \frac{1}{2}\lvert\mathbf{u}\rvert^2$ 为比动能。能量方程中的有效热扩散率 $\alpha + \mu_t / Pr_t$ 与组分方程中的有效质量扩散率 $\rho D _ {\text{CO} _ 2} + \mu_t / Sc_t$ 均采用质量基动态扩散率量纲 $\text{kg/(m}\cdot\text{s)}$，湍流普朗特数 $Pr_t = 0.85$，湍流施密特数 $Sc_t = 0.7$。P1 辐射模块沿用 Carbonfly 默认简化参数，壁面 Marshak 发射率设为 $0.98$ 且介质吸收系数 $\kappa$ 设为 $0.98\text{ m}^{-1}$，用于灰体表面辐射换热近似，并不代表干燥洁净空气的真实红外吸收系数。

质量分数与体积浓度按摩尔质量加权换算。送风 $400\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{in}} = 6.0765 \times 10^{-4}$，初始场 $1{,}000\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,0} = 1.5186 \times 10^{-3}$，口部呼气 $46{,}000\text{ ppm}$ 对应 $Y _ {\text{CO} _ 2,\text{mouth}} = 6.8263 \times 10^{-2}$。

$$Y_{\text{CO}_2} = \frac{x_{\text{CO}_2} M_{\text{CO}_2}}{x_{\text{CO}_2} M_{\text{CO}_2} + (1 - x_{\text{CO}_2}) M_{\text{air}}}, \qquad x_{\text{CO}_2} = C_{\text{ppm}} \times 10^{-6}$$

送风口以 $\mathbf{u} _ {\text{in}} = (0, 0, -0.2)\text{ m/s}$ 送入 $20.0\ ^\circ\text{C}$、即 $293.15\text{ K}$ 的 $400\text{ ppm}$ 新风，名义风量 $\dot{V} _ {\text{sup}} = 0.49 \times 0.2 = 0.098\text{ m}^3/\text{s}$，换气次数 $9.62\text{ ACH}$，标称时间常数 $\tau_n = V _ {\text{air}} / \dot{V} _ {\text{sup}} \approx 374.4\text{ s}$。六面围护壁面设为 $22.0\ ^\circ\text{C}$、即 $295.15\text{ K}$，回风口为零参考表压 $p _ {\text{rgh}} = 0\text{ Pa}$。

在忽略呼吸气流与新风温差密差的常密度简化假设下，单区体积平衡给出近似排风浓度 $C _ {\infty,\text{vol}} = C _ {\text{sup}} + \dot{V} _ {\text{exh}} C _ {\text{exh}} / \dot{V} _ {\text{sup}} = 456.33\text{ ppm}$；计入呼气体积流量对总排风量的贡献后为 $C _ {\infty,\text{net}} = (\dot{V} _ {\text{sup}} C _ {\text{sup}} + \dot{V} _ {\text{exh}} C _ {\text{exh}}) / (\dot{V} _ {\text{sup}} + \dot{V} _ {\text{exh}}) = 455.77\text{ ppm}$。在严格的可压缩稳态多组分控制体中，全部开放边界必须满足全局质量守恒与二氧化碳质量通量平衡，忽略充分对流进出口上的扩散项后，排风口质量流量加权平衡质量分数 $Y _ {\text{out,bulk}}$ 由边界输入唯一确定。

$$\dot{m}_{\text{in}} + \dot{m}_{\text{mouth}} = \dot{m}_{\text{out}}, \qquad Y_{\text{out,bulk}} = \frac{\dot{m}_{\text{in}} Y_{\text{in}} + \dot{m}_{\text{mouth}} Y_{\text{mouth}}}{\dot{m}_{\text{in}} + \dot{m}_{\text{mouth}}}$$

将本例离散网格上的入口与口部质量流量及对应质量分数代入上式，得到稳态平衡质量分数 $Y _ {\text{out,bulk}} = 6.9072 \times 10^{-4}$，折算体积浓度为 $C _ {\text{out,bulk}} = 454.70\text{ ppm}$。该值略低于等温体积平衡的 $455.77\text{ ppm}$，物理根源在于 $36.0\ ^\circ\text{C}$ 温暖呼出气体的密度 $1.1536\text{ kg/m}^3$ 与摩尔密度 $p / (R_u T)$ 低于 $20.0\ ^\circ\text{C}$ 较冷送风的对应值。

在真正收敛的稳态解中，排风口流量加权平均浓度 $C _ {\text{out,bulk}}$ 仅由全局质量与组分守恒决定，与室内流型无关；而房间体积加权平均浓度 $\bar{C} _ {\text{room}} = \frac{1}{V _ {\text{air}}} \int _ {V _ {\text{air}}} C\,\mathrm{d}V$ 则直接受气流组织支配。两者相对送风背景的比值定义了通风排污效率 $\varepsilon_c$。

$$\varepsilon_c = \frac{C_{\text{out,bulk}} - C_{\text{sup}}}{\bar{C}_{\text{room}} - C_{\text{sup}}}$$

当室内完全均匀混合时 $\bar{C} _ {\text{room}} = C _ {\text{out,bulk}}$，故 $\varepsilon_c = 1$；当热羽流与置换气流将高浓度污染团优先导入回风口使 $\bar{C} _ {\text{room}} < C _ {\text{out,bulk}}$ 时，$\varepsilon_c > 1$；若发生送回风短路或局部涡旋滞留导致污染团滞留室内，则 $\varepsilon_c < 1$。唯有在稳态边界组分通量收支闭合的前提下，排污效率 $\varepsilon_c$ 才具有严格的物理评价意义。

## 2. 开洞房间与简化人体搭建

在米制单位的 Rhino 8 文档中打开 [`02b_simple_mech_vent_human_lod0_steadystate.gh`](../examples/grasshopper/carbonfly/02b_simple_mech_vent_human_lod0_steadystate.gh)。写盘与计算开关默认关闭，仅模型校验开关默认开启。

### 2.1 房间包络与天花板暖通边界

![房间包络、围护壁面与天花板送回风边界 Grasshopper 局部画布](assets/carbonfly-02b-mech-vent-human-steady/gh_snippet_01_room_and_hvac.png)

最上方泳道由 `Domain Box` 接收区间 `0 To 3.5`、`0 To 3.5` 与 `0 To 3.0` 构造包络盒，接入 `BF Room` 的 `_geo` 端口，面板 `room_env` 接入 `_name_`。地板、四面侧墙与经 `Boundary Surfaces` 挖除双风口孔洞的天花板汇总为六面 `Room Walls (6)`。

第二条泳道将 `Room Walls (6)` 接入 `BF Face`，`_name_` 设为 `wall`，自动展开为 `wall_0` 至 `wall_5`。面板 `22.0` 接入 `BF Wall` 并连入 `_bc_`，加密范围 `_refine_min_` 与 `_refine_max_` 设为 `1` 与 `2`。

第三条泳道配置顶送风口。滑块 `U_in (m/s)` 取值 `-0.20`，范围 `-1.50` 至 `-0.05`，经 `Unit Z` 输出矢量 `(0, 0, -0.2)` 连入 `BF HVAC Inlet`。`_role_` 设为 `supply`，`_supply_temp_c_` 设为 `20.0`，`co2_ppm_` 设为 `400`，入口湍流强度 $I$ 与混合长度 $l$ 保留默认 `0.08` 与 `0.05 m` 以表征室内小型风口特征尺度，底层按 $k = 1.5(UI)^2$ 与 $\varepsilon = C_\mu^{3/4} k^{3/2} / l$ 换算入口湍流边界，其中 $C_\mu = 0.09$。

生成边界与 `Inlet Patch`、`_name_ = inlet`、`_type_ = Inlet` 及 `2` 至 `3` 级加密接入 `BF Face`。第四条泳道设 `_role_ = return`，构建零表压防回流 `PressureOutletBC` 并绑定至 `outlet`，加密等级 `2` 至 `3`。

### 2.2 参数化 LOD0 人体补丁

![参数化 LOD0 人体与面部呼吸边界 Grasshopper 局部画布](assets/carbonfly-02b-mech-vent-human-steady/gh_snippet_02_lod0_manikin.png)

`BF Carbonfly Manikin` 以纯参数方式生成九面水密躯干与一片嘴部补丁。左侧 `Construct Point` 坐标 `2.0`、`2.2`、`0.2` 接入 `_base_pt_`。

其余输入依次为 `_name_ = occupant_1`、`_width_ = 0.34`、`_height_ = 1.08`、`_stv_height_ = 0.17`、`_activity_ = heavy`、`_breath_rate_ = 7.2`、`_mouth_scale_ = 10.0` 与 `_angle_ = 180.0`。

热学与呼吸参数设为 `_body_temp_c_ = 34.7`、`_exhale_temp_c_ = 36.0`、`_exhale_co2_ = 46000` 及 `_weight_kg_ = 60.0`。布尔开关 `Sinusoidal Breath` 设为 `False` 连入 `_transient_`，启用定常呼气。

组件自动为躯干赋予 `(2, 3)` 加密层级，为嘴部赋予 `(4, 5)` 加密层级。右侧 `Merge` 汇合 `wall faces`、`inlet face`、`outlet face` 与人体十张面片，构成 `18` 个物理补丁。

### 2.3 三维边界拓扑与中轴剖面

`BF Visualize by BC` 在建网前按边界类型着色。下方两张 Ladybug Tools 无头导出图分别展示三维轴测视角与过人体中轴 $X = 2.0\text{ m}$ 的 `YZ` 垂直剖面，标明了送风口、坐姿人体朝向、呼气方向与正上方回风口的空间位置。

![含 LOD0 人体机械通风房间边界条件三维轴测 Ladybug Tools 拓扑图](assets/carbonfly-02b-mech-vent-human-steady/geom_bc_iso.svg)

![X 等于 2.0 米过人体中轴 YZ 垂直剖面尺寸与边界条件示意图](assets/carbonfly-02b-mech-vent-human-steady/geom_section_yz.svg)

## 3. 分级贴体网格与稳态配置

![自动背景网格、四核贴体设置与稳态 Carbonfly 属性 Grasshopper 局部画布](assets/carbonfly-02b-mech-vent-human-steady/gh_snippet_03_mesh_model_steady_cf.png)

### 3.1 背景网格与稳态属性

`BF Auto Mesh` 接收 `Mesh Envelope` 与背景单元尺寸 `0.28`，六向各外扩两层缓冲单元，生成覆盖 $[-0.56, 4.06] \times [-0.56, 4.06] \times [-0.56, 3.56]\text{ m}^3$ 的 `17` 乘 `17` 乘 `15` 六面体背景域。`Construct Point` 坐标 `0.597`、`1.5`、`1.5` 沿用上游 `RWTH-E3D/carbonfly` 示例室内的自由流体域内部定位点，避开人体与全部围护壁面，作为 `Inside Point` 接入 `loc_in_mesh_` 以指示 `snappyHexMesh` 保留空气域。

`BF SnappyHexMesh Settings` 的 `_n_procs_` 设为 `4`，开启阶梯切割与表面吸附，关闭棱柱层，相邻加密缓冲 `3` 格，特征角 `150°`。

`BF Model` 接收展平的 `All Faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `02b_simple_mech_vent_human_lod0_steadystate`，规范化标识为 `bf_02b_simple_mech_vent_human_lod0_steadystate`。

把 `BF Carbonfly Properties` 的 `_sim_mode_` 设为 `steady`。人体端保持恒定呼气，使口部的速度、温度和组分边界与求取定常解的目标一致。

其余参数为 `_amb_co2_ppm_ = 1000.0`、`_amb_temp_c_ = 26.85`、`P1 Radiation = True`、`_turbulence_ = RNGkEpsilon`、`End Time = 2000`、`_delta_t_ = 1.0` 与 `_write_int_ = 100`。`BF Model` 的 `model` 输出端另行连入 `BF Visualize by BC`。

### 3.2 贴体网格形态与补丁统计

四核并行 `snappyHexMesh` 耗时 `6.31 s` 完成建网。以下 ParaView 无头渲染图展示 $X = 2.0\text{ m}$ 剖面全室网格与嘴部放大区。躯干与风口处为 `2` 至 `3` 级加密，面部前方 $z = 1.11\text{ m}$ 处为 `(4, 5)` 级加密，将 `61 mm × 41 mm` 嘴部开口离散为 `8` 个网格面。

![X 等于 2.0 米过人体中轴 YZ 剖面全室网格 ParaView 无头渲染图](assets/carbonfly-02b-mech-vent-human-steady/mesh_full.png)

![LOD0 人体头部与嘴部呼气开口局部四至五级加密网格 ParaView 放大图](assets/carbonfly-02b-mech-vent-human-steady/mesh_zoom.png)

`checkMesh` 检验零失败，流体域总体积 `36.6876 m³` 与理论净容积一致。质量指标与全部 `18` 个补丁统计见下两表。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `22,414` |
| 六面体单元数 | `19,718` |
| 过渡多面体单元数 | `2,696` |
| 总面数 | `74,298` |
| 总顶点数 | `29,874` |
| 最大非正交角 | `39.58°` |
| 平均非正交角 | `9.27°` |
| 最大扭曲度 | `2.203` |
| 最大长宽比 | `4.113` |
| 最小单元体积 | `1.8273e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 | 网格面积 |
| :--- | :---: | :---: | :---: |
| `wall_0` 地板 | `wall` | `1,063` | `12.2500 m²` |
| `wall_1` 至 `wall_4` 四面侧墙各面 | `wall` | `848` | `10.5000 m²` |
| `wall_5` 开洞天花板 | `wall` | `1,060` | `11.2739 m²` |
| `inlet` 顶部送风口 | `patch` | `110` | `0.4891 m²` |
| `outlet` 顶部回风口 | `patch` | `100` | `0.4870 m²` |
| `occupant_1_body_front_bottom` | `wall` | `288` | `0.3025 m²` |
| `occupant_1_body_front_top` | `wall` | `85` | `0.0507 m²` |
| `occupant_1_body_front_left` | `wall` | `11` | `0.0055 m²` |
| `occupant_1_body_front_right` | `wall` | `13` | `0.0056 m²` |
| `occupant_1_body_back` | `wall` | `321` | `0.3671 m²` |
| `occupant_1_body_left` | `wall` | `124` | `0.1832 m²` |
| `occupant_1_body_right` | `wall` | `191` | `0.1836 m²` |
| `occupant_1_body_top` | `wall` | `65` | `0.0581 m²` |
| `occupant_1_body_bottom` | `wall` | `50` | `0.0578 m²` |
| `occupant_1_mouth` 嘴部呼气口 | `patch` | `8` | `0.00258 m²` |

九面躯干合计 `1,148` 面、总面积 `1.2141 m²`，与几何面积 `1.2147 m²` 相差 `0.05%`。嘴部补丁保留 `8` 面、面积 `0.002580 m²`，与目标面积 `0.002500 m²` 相差 `3.2%`。

## 4. 空气与 CO₂ 的边界收支

![模型校验、Carbonfly 求解调度与网格质量检查 Grasshopper 局部画布](assets/carbonfly-02b-mech-vent-human-steady/gh_snippet_04_validate_and_run_cf.png)

### 4.1 求解过程与残差变化

将 `CF Model` 分别接入 `BF Validate Model` 与 `BF Run Carbonfly`。先检查几何闭合性、补丁命名与模型属性，再开启 `Write Case`。`Run Mesh` 与 `Stage ext4` 保持开启。从 `case_dir` 连接 `BF Check Mesh` 和 `BF Load Mesh`，建网后核对三个开放边界。

本例包含人体持续呼气源与高梯度热羽流。若直接以高阶对流格式从静止初场起步，浮力射流与微小口部加密区易出现数值振荡，而全程采用一阶迎风则会过度耗散呼气羽流梯度。为获得严格满足 `1e-5` 收敛标准的稳态解，可按[建模与核验方法](Guide-Methodology.md)编译可选求解库 `libbfCarbonflySteady.so`，将 `BF Run Carbonfly` 的 `_numerics_` 设为 `steady-staged`，并在 `BF Carbonfly Properties` 中保持 `_delta_t_ = 1`、将整型 `_end_time_` 提高至 `5000` 以覆盖两阶段共享迭代预算。

`steady-staged` 分两阶段在同套网格与并行分区内自动接续执行。第一阶段为 `warm` 预热阶段，全部对流项均采用有界一阶迎风 `bounded Gauss upwind`，配合 `GAMG` 压力求解器与 $10^{-12}$ 容差、光滑壁面函数 `cfSmoothEpsilonWallFunction`、在法向口部网格面上严格保持 `7.2 L/min` 体积流量的 `flowRateInletVelocity` 以及静压出口 `prghUniformDensityHydrostaticPressure`，迭代至全部 9 个受检场初始残差低于 `1e-4` 后写盘并记录切换步。第二阶段为 `refine` 高阶精化阶段，从预热写盘步自动重启，将 `div(phi,Yi_h)` 切换为 `Gauss multivariateIndependent`，对二氧化碳与显焓启用带 `cellLimited Gauss linear 1` 梯度限制的二阶有界格式 `linearUpwind grad(CO2)` 与 `linearUpwind grad(h)`，对空气组分采用 `limitedLinear01 1` 并将 `CO2` 方程松弛因子调整为 `0.62`，在剩余迭代预算内继续推进至全部 9 个受检场初始残差收敛至 `1e-5` 以下。确认写出目录和方案后，开启 `Run Solver` 观察交互监控窗口，或向 `run_` 输入 `2` 静默求解，并在 `report` 中核对预热切换步与最终收敛停机步。

本节下表与第 6 节全部图件对应单阶段 `standard` 方案在 2,000 步固定迭代上限处截取的参照数据集，该算例在口部采用 `fixedValue` 固定流速 `0.0480 m/s` 并以单阶段 `limitedLinear01 1` 格式运行至迭代上限。表内第 2,000 步多项方程初始残差仍位于 `1e-3` 至 `1e-2` 量级，未达到 `1e-5` 稳态收敛判据，因此这组数值反映的是固定步数上限处的未收敛中间状态，不可直接当作稳态平衡浓度使用。

| 物理场方程 | 初始步残差 | 第 2,000 步残差 |
| :--- | :---: | :---: |
| 速度 $U_x$ | `1.00e+00` | `3.68e-03` |
| 速度 $U_y$ | `1.00e+00` | `3.43e-03` |
| 速度 $U_z$ | `1.00e+00` | `2.97e-03` |
| 修正压力 $p _ {\text{rgh}}$ | `8.63e-01` | `1.26e-02` |
| 显焓 $h$ | `1.00e+00` | `2.10e-03` |
| 组分 $\text{CO} _ 2$ | `1.00e+00` | `2.60e-03` |
| 辐射强度 $G$ | `1.00e+00` | `3.96e-04` |
| 湍动能 $k$ | `1.00e+00` | `4.32e-03` |
| 耗散率 $\varepsilon$ | `9.96e-01` | `1.60e-03` |

### 4.2 通量积分与箱式平衡对照

第 `2,000` 步三个开放边界补丁的通量积分结果如下。

| 核验指标 | 送风口 `inlet` | 嘴部 `occupant_1_mouth` | 回风口 `outlet` | 守恒偏差或对照 |
| :--- | :---: | :---: | :---: | :---: |
| 质量流量 $\dot{m}$ | `0.116229 kg/s` | `0.000143 kg/s` | `0.116599 kg/s` | `0.195%` |
| 质量加权平均温度 | `20.00 °C` | `36.00 °C` | `22.11 °C` | `+2.11 K` |
| 面积加权平均温度 | `20.00 °C` | `36.00 °C` | `22.13 °C` | `+2.13 K` |
| 面积平均密度 $\rho$ | `1.1882 kg/m³` | `1.1536 kg/m³` | `1.1798 kg/m³` | `-0.71%` |
| 质量加权 $\text{CO} _ 2$ | `400.00 ppm` | `46,000.00 ppm` | `662.49 ppm` | 较箱式 `+207.8 ppm` |
| 面积加权 $\text{CO} _ 2$ | `400.00 ppm` | `46,000.00 ppm` | `665.46 ppm` | 较箱式 `+210.8 ppm` |
| $\text{CO} _ 2$ 质量通量 | `7.0626e-05 kg/s` | `9.7542e-06 kg/s` | `1.1733e-04 kg/s` | 净排出 `+45.97%` |
| 反向回流面数 | `0 / 110` | `0 / 8` | `0 / 100` | 全部单向通过 |

按全局质量守恒 $\dot{m} _ {\text{in}} + \dot{m} _ {\text{mouth}} = \dot{m} _ {\text{out}}$ 核对，送风与口部总流入质量流量为 `0.116372 kg/s`，回风出流为 `0.116599 kg/s`，相对偏差 `0.195%`，且回风口全部 `100` 个面均保持单向出流。注意 `standard` 方案在离散面积为 `0.002580 m²` 的口部补丁上施加定常流速 `0.0480 m/s`，乘以呼气密度 `1.1536 kg/m³` 得 `0.000143 kg/s`，较理论几何面积对应流量略高 `3.2%`，而 `steady-staged` 采用 `flowRateInletVelocity` 可在离散面上严格锁定目标体积流量。全室体平均气温为 `21.83 °C`，回风质量加权均温为 `22.11 °C`，按定压比热容 `1005 J/(kg K)` 计算，通风带走净显热负荷约 `247 W`。

再按全局二氧化碳质量通量平衡核对。送风与呼气两项输入对流通量之和为 $7.0626 \times 10^{-5} + 9.7542 \times 10^{-6} = 8.0380 \times 10^{-5}\text{ kg/s}$，由 1.2 节公式决定的稳态理论排风浓度应为 $C _ {\text{out,bulk}} = 454.70\text{ ppm}$。但第 2,000 步回风口实际带出的二氧化碳质量通量为 `1.1733e-04 kg/s`，高出总输入 `45.97%`，回风质量流量加权平均浓度 `662.49 ppm` 与面积加权平均浓度 `665.46 ppm` 均比理论平衡值高出约 `208` 至 `211 ppm`，表明初始 `1,000 ppm` 背景存量尚未清洗完毕。这直接印证了空气总质量流量偏差低至 `0.195%` 时，组分质量收支仍可能存在显著不平衡。

> [!NOTE]
> 稳态伪时间步迭代次数不能换算为真实物理通风时间。在该 2,000 步未收敛参照场中，全室体平均浓度 `615.49 ppm` 低于回风质量流量加权平均浓度 `662.49 ppm`，对应瞬时比值 $\varepsilon_c = (C _ {\text{out,bulk}} - C _ {\text{sup}}) / (\bar{C} _ {\text{room}} - C _ {\text{sup}}) = 1.22$，仅定性体现人体热羽流向顶部回风口定向排污的空间趋势。严格意义上的稳态通风排污效率必须在 `steady-staged` 收敛至 `1e-5` 且排风口质量流量加权浓度闭合至 `454.70 ppm` 后再行评定，并同步计入固定浓度边界上的扩散通量贡献。

## 5. 人体中轴切片与分区统计

![稳态解耦切片后处理、IAQ、Gagge 热舒适与视口切换 Grasshopper 局部画布](assets/carbonfly-02b-mech-vent-human-steady/gh_snippet_05_steady_post_iaq_preview.png)

后处理模块独立于上游求解。上方泳道由 `Slice X (m)` 默认 `2.00 m` 驱动 `Construct Point`、`YZ Plane`、`Rectangle` 区间 `0 To 3.5` 乘 `0 To 3.0`、`Boundary Surfaces` 与 `Mesh Surface` 参数 `U = 24`、`V = 24`，构造 `576` 格点规则网格接入 `BF Post Probe Grid`。`_name_` 设为 `cf_slice`，`_fields_` 为 `CO2`、`T`、`U`。

不同于 [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md) 采用 `BF Probe Series` 按帧回放，本算例将 `solution` 与 `probe_cloud` 直接接入 `BF Run PostProcess`，开启 `Run Post` 提取第 `2,000` 步终态结果。落入人体内部的 `8` 个面心位于 $Y = 2.260\text{ m}$、 $Z = 0.313$ 至 $1.188\text{ m}$，保持原索引置空，其余 `568` 个流体点返回有效值。

下方两条支路共享左侧 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`，前者对应 Ladybug 默认 `Original` 蓝绿黄红渐变色带。上方 `BF Load Probe Result` 配合 `CFD Field` 切换 `CO2 (mass frac)`、`Air Temp (C)` 与 `Velocity (U)`，`color_mode_` 设为 `1` 以启用连续平滑插值，该端口支持 `0` 单元常色、`1` 连续平滑插值、`2` 格心点保留与 `3` 邻域平滑显示四种模式。

下方 `BF Carbonfly IAQ Comfort` 设 `co2_unit_ = mass_fraction`，结合 `IAQ Standard` 切换七套国际标准，并在 `_outdoor_co2_ = 400`、相对湿度 `50.0%`、代谢率 `1.2 met`、服装热阻 `0.5 clo` 与 `sitting` 条件下计算 Gagge 双节点指标。右侧 `Stream Filter` 与 `LB Preview VisualizationSet` 切换边界着色、物理切片与派生指标。

## 6. 第 2,000 步的呼吸带与全室切片

### 6.1 呼气羽流、呼吸带分层与舒适统计

以下四张 $X = 2.0\text{ m}$ 处的 `YZ` 垂直切片图按 `LB Color Range` 索引 `0` 与连续着色模式无头导出。横轴 $Y \in [0, 3.5]\text{ m}$，纵轴 $Z \in [0, 3.0]\text{ m}$。顶部左蓝右红分别为送风口与回风口，中下部黑框为人体轮廓，左侧紫段为嘴部，框内白色竖条为置空的 `8` 个固体探针单元。由于紧贴口部的极少数近场单元峰值高达 `19,311.1 ppm` 与 `34.46 °C`，而全切片 `P95` 仅为 `716.0 ppm`、`22.50 °C` 与 `21.82 °C`，故将 $\text{CO} _ 2$、气温与 `SET` 色标上限分别截断在 `1,200 ppm`、`25.0 °C` 与 `24.0 °C`。该组上限既完整覆盖人员活动区的主体空间梯度与 `EN 16798-1` 第二类 `1,200 ppm` 门槛，又避免口部高浓高温极值压缩全场背景色阶，风速区间则保持完整 `0.00` 至 `0.32 m/s`。

![X 等于 2.0 米 YZ 切片稳态二氧化碳浓度场 Ladybug Tools 可视化图](assets/carbonfly-02b-mech-vent-human-steady/field_CO2.svg)

![X 等于 2.0 米 YZ 切片稳态空气温度场 Ladybug Tools 可视化图](assets/carbonfly-02b-mech-vent-human-steady/field_T.svg)

![X 等于 2.0 米 YZ 切片稳态风速幅值场 Ladybug Tools 可视化图](assets/carbonfly-02b-mech-vent-human-steady/field_U.svg)

![X 等于 2.0 米 YZ 切片稳态 Gagge 标准有效温度 SET 可视化图](assets/carbonfly-02b-mech-vent-human-steady/field_SET.svg)

左侧 $Y \in [0.35, 1.05]\text{ m}$ 处，`20.0 °C`、`400 ppm` 新风射流受负浮力加速，在 $Y = 0.51\text{ m}$、 $Z = 1.69\text{ m}$ 达到峰值风速 `0.317 m/s`，下冲分速度 `U_z = -0.312 m/s`。射流撞地后沿 `+Y` 方向贴地铺展，将 `400` 至 `560 ppm` 新鲜空气输运至人体脚下。

右侧人体周围由浮力主导。缩放后呼气初速仅 `0.048 m/s`，`36.0 °C` 呼气与 `34.7 °C` 体表引发的正浮力使气流迅速上偏并汇入热羽流。人体上方羽流区上升分速度最高达 `U_z = +0.189 m/s`，回风吸流段达 `+0.226 m/s`，气流由顶部回风口排出。

沿面部前方 $Y = 2.115\text{ m}$ 垂向线上，浓度随高度急剧衰减。 $Z = 1.188\text{ m}$ 处为 `19,311.1 ppm` 与 `34.46 °C`， $Z = 1.312\text{ m}$ 为 `6,360.3 ppm` 与 `25.60 °C`， $Z = 1.438\text{ m}$ 为 `2,494.8 ppm` 与 `23.82 °C`， $Z = 1.562\text{ m}$ 为 `1,354.8 ppm` 与 `23.28 °C`， $Z = 1.688\text{ m}$ 为 `982.5 ppm` 与 `23.04 °C`， $Z = 1.938\text{ m}$ 为 `829.9 ppm` 与 `22.82 °C`。

局域上升羽流使呼吸带 $0.8 \le Z \le 1.5\text{ m}$ 均值达 `794.6 ppm`，而全切片 `P95` 浓度仅为 `716.0 ppm`。全切片 `568` 点、活动区 $0.1 \le Z \le 1.8\text{ m}$ 的 `304` 点与呼吸带 `140` 点的统计如下。

| 评估指标 | 切片最小值 | 切片均值 | 切片最大值 | 切片 P95 | 活动区均值 | 呼吸带均值 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 空气温度 $T$ | `20.01 °C` | `22.01 °C` | `34.46 °C` | `22.50 °C` | `22.23 °C` | `22.23 °C` |
| 风速幅值 $\lvert \mathbf{U} \rvert$ | `0.002 m/s` | `0.127 m/s` | `0.317 m/s` | `0.263 m/s` | `0.124 m/s` | `0.129 m/s` |
| 二氧化碳 $\text{CO} _ 2$ | `400.0 ppm` | `655.6 ppm` | `19,311.1 ppm` | `716.0 ppm` | `695.9 ppm` | `794.6 ppm` |
| 标准有效温度 `SET` | `18.81 °C` | `21.25 °C` | `33.91 °C` | `21.82 °C` | `21.48 °C` | `21.45 °C` |
| 双节点 `PMV` | `-0.54` | `-0.27` | `+2.75` | `-0.26` | `-0.22` | `-0.22` |
| 皮肤温度 $T _ {\text{skin}}$ | `31.47 °C` | `32.78 °C` | `35.44 °C` | `33.24 °C` | `32.84 °C` | `32.83 °C` |
| 核心温度 $T _ {\text{core}}$ | `36.85 °C` | `36.85 °C` | `37.01 °C` | `36.86 °C` | `36.86 °C` | `36.86 °C` |

七套国际 IAQ 标准对 `568` 个有效切片点的分级占比见下表。超标点仅位于嘴部上方 `4` 个近场羽流核心格点，占 `0.70%`。

| IAQ 标准体系 | 最优等级占比 | 次级达标占比 | 超标或末级占比 |
| :--- | :---: | :---: | :---: |
| `EN 16798-1 (EU)` | `Category I` `98.94%` | `Cat. II+III` `0.53%` | `Cat. IV` `0.53%` |
| `LEHB (JP)` | `Acceptable` `99.30%` | 不适用 | `Unacceptable` `0.70%` |
| `SS 554 (SG)` | `Acceptable` `99.30%` | 不适用 | `Unacceptable` `0.70%` |
| `HK EPD` | `Excellent Class` `98.06%` | `Good Class` `1.23%` | `Unacceptable` `0.70%` |
| `UBA (DE)` | `Hygienically safe` `99.30%` | `Conspicuous` `0.18%` | `Unacceptable` `0.53%` |
| `DOSH (MY)` | `Acceptable` `99.30%` | 不适用 | `Unacceptable` `0.70%` |
| `NBR (BR)` | `Acceptable` `99.30%` | 不适用 | `Unacceptable` `0.70%` |

在 `1.2 met`、`0.5 clo` 与 `50%` 相对湿度条件下，全切片平均 `SET` 为 `21.25 °C`、`PMV = -0.27`。活动区与呼吸带平均 `SET` 分别为 `21.48 °C` 与 `21.45 °C`，`PMV = -0.22`。左侧送风射流下冲区风速在 `0.25` 至 `0.32 m/s`，`SET` 降至 `18.81` 至 `20.2 °C`，`PMV = -0.54`。体表边界层与呼气核心采样到 `34.46 °C` 空气，局部 `SET` 为 `33.91 °C`，`PMV = +2.75`。

同系列扩展包括 [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)、[双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md) 与 [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)。

### 6.2 计算假设与边界限制

本算例基于 `22,414` 单元单一贴体网格运行，未开展多套加密网格的独立性检验，且围护壁面与人体体表均未生成棱柱边界层，近壁对流换热由标准壁面函数估算。

LOD0 人体采用九面体几何与 `10` 倍缩放嘴部面积，呼气平均初速降至 $U _ {\text{mouth}} = 0.0480\text{ m/s}$，因此近口气流较真实高速口腔射流更早受正浮力主导向上偏转，模型主要表征房间尺度的热羽流卷吸与呼吸带宏观分层。

第 4 节与第 6 节的流场切片与排污效率数值取自 `standard` 2,000 步固定上限参照数据集，用于示范排风口流量加权浓度、房间体均浓度与送风背景浓度的组合核验方法；获取严格收支闭合的稳态结果应切换至 `steady-staged` 方案并放宽迭代上限。若需追踪开机后的瞬态浓度衰减，见 [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)；若需分辨吸气与呼气交替相位，见 [正弦周期动态呼吸](Case-Carbonfly-05-Dynamic-Respiration.md)。

## 参考文献

- RWTH Aachen University, Institute of Energy Efficiency and Sustainable Building (E3D). *Carbonfly Open-Source Indoor CFD Workflow for Grasshopper and OpenFOAM* (`RWTH-E3D/carbonfly`). [`https://github.com/RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly).
- Du Bois, D., & Du Bois, E. F. (1916). A formula to estimate the approximate surface area if height and weight be known. *Archives of Internal Medicine*, 17(6), 863–871.
- Gupta, J. K., Lin, C. H., & Chen, Q. (2010). Characterizing exhaled airflow from breathing and talking. *Indoor Air*, 20(1), 31–39.
- CEN (2019). *EN 16798-1:2019 Energy performance of buildings — Ventilation for buildings — Part 1: Indoor environmental input parameters for design and assessment of energy performance of buildings addressing indoor air quality, thermal environment, lighting and acoustics*.
- Gagge, A. P., Stolwijk, J. A. J., & Nishi, Y. (1971). An effective temperature scale based on a simple model of human physiological regulatory response. *ASHRAE Transactions*, 77(1), 247–262.
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). A standard predictive index of human response to the thermal environment. *ASHRAE Transactions*, 92(2B), 709–731.

## 相关页面

- [机械通风混合室稳态求解](Case-Carbonfly-01b-Mech-Vent-Steady.md)
- [机械通风与 LOD0 人体瞬态求解](Case-Carbonfly-02a-Mech-Vent-Human-Transient.md)
- [自然通风双分区窗稳态求解](Case-Carbonfly-03b-Nat-Vent-Human-Steady.md)
- [双人体 Gagge 双节点热舒适](Case-Carbonfly-04-Gagge-Two-Node-Comfort.md)
- [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)
- [案例总览](Case-Index.md)

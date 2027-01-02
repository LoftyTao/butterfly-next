# 多风向圆形风洞与年度行人风舒适度

广场上风速最高的转角，未必是一年中最常出现强风的位置。一个来流方向可以在楼间形成强烈加速，但它在气象年中可能很少出现。要判断行人在哪些位置频繁遇到强风，既要知道每个方向下的局部风速，也要保留逐小时的风速与来向。

Grasshopper 案例 [`04_wind_rose_pedestrian_comfort.gh`](../examples/grasshopper/04_wind_rose_pedestrian_comfort.gh) 在三栋建筑周围建立十六边形风洞。八个方向共用一套计算网格和同一组行人测点。先用各方向的最大值定位容易加速的转角，再引入上海虹桥典型气象年，分别按 Lawson LDDC 和 NEN 8100 分级。

## 1. 物理模型与年度风舒适度评估原理

### 场地布局与圆形单网格风洞

场地内布置三栋建筑构成具有南北开口与中央庭院的半围合广场。西楼 `west` 宽 6 m、深 10 m、高 6 m，占据 $[-10, -4] \times [-5, 5] \times [0, 6]\text{ m}$。东楼 `east` 宽 6 m、深 10 m、高 8 m，占据 $[4, 10] \times [-3, 7] \times [0, 8]\text{ m}$。

北楼 `north` 宽 7 m、深 5 m、高 5 m，占据 $[-5, 2] \times [9, 14] \times [0, 5]\text{ m}$。建筑群总体包围盒为 $[-10, 10] \times [-5, 14] \times [0, 8]\text{ m}$，最高建筑高度 $H _ {\max} = 8.0\text{ m}$。

依据 COST 732 与 AIJ 准则，`WindTunnelBuilder` 的圆形单网格模式以建筑群水平包围盒中心 $(0.0, 4.5, 0.0)\text{ m}$ 为圆心。域半径取建筑群外接半对角线加十五倍最高建筑高度（`downwind_factor = 15.0`），总高度取六倍最高建筑高度（`top_factor = 5.0`），使任意来流方位下的下游尾流发展段均不小于 $15 H_{\max}$ 且上游段亦远超 $5 H_{\max}$。

$$R = \frac{1}{2}\sqrt{\Delta x^2 + \Delta y^2} + 15 H_{\max} = 13.793 + 120.0 = 133.79\text{ m}, \qquad H = 6 H_{\max} = 48.0\text{ m}$$

按建筑群总包围盒 $20\text{ m} \times 19\text{ m} \times 8\text{ m}$ 的最大外接对角宽度 $\sqrt{20^2 + 19^2} = 27.59\text{ m}$ 与最高建筑高度 $8.0\text{ m}$ 保守估算，最大迎风外包络投影面积为 $220.7\text{ m}^2$，相对于圆形风洞直径横截面积 $2R \times H = 267.59 \times 48.0 = 12{,}844\text{ m}^2$，阻塞率保守上界为 `1.72%`，实际三栋独立建筑在任意方位下的净投影阻塞率更低，严格满足 COST 732 不超过 `3%` 的阻塞率上限。

圆柱外周均匀划分为 16 个竖直平面扇区补丁，编号为 `sector_011` 至 `sector_349`。顶面设为对称平面 `top`，底面设为粗糙无滑移地面 `ground`。风向角 $\theta$ 以正北 $+Y$ 为 $0^\circ$ 并顺时针递增，水平流动方向单位矢量为 $\mathbf{e}_f = (-\sin\theta, -\cos\theta, 0)$。

当外周扇区外法向单位矢量 $\mathbf{n}_k$ 满足 $\mathbf{n}_k \cdot \mathbf{e}_f < 0$ 时，该扇区设为迎风大气边界层入口，其余扇区设为背风零静压出口。全部八个方位 $0^\circ$、$45^\circ$、$90^\circ$、$135^\circ$、$180^\circ$、$225^\circ$、$270^\circ$ 与 $315^\circ$ 均由 8 个入口扇区与 8 个出口扇区组成，无需重建网格或旋转坐标系。

### 控制方程与大气边界层来流

空气流动采用常物性、等温、不可压缩定常雷诺平均 Navier-Stokes 方程即 RANS，结合 Realizable $k\text{-}\varepsilon$ 湍流模型与大气粗糙壁面函数 `atmNutkWallFunction`（$z_0 = 0.1\text{ m}$）求解。

迎风扇区施加 Richards 与 Hoxey 1993 年提出的中性大气边界层对数剖面，对应 OpenFOAM Foundation v13 中的 `atmBoundaryLayerInletVelocity`、`atmBoundaryLayerInletK` 与 `atmBoundaryLayerInletEpsilon` 边界条件。参考高度 $Z_{\text{ref}} = 10.0\text{ m}$ 处参考风速 $U_{\text{ref,in}} = 5.0\text{ m/s}$，粗糙长度 $z_0 = 0.1\text{ m}$，冯卡门常数 $\kappa = 0.41$，模型常数 $C_\mu = 0.09$。

$$u_* = \frac{\kappa U_{\text{ref,in}}}{\ln\left((Z_{\text{ref}} + z_0)/z_0\right)}, \qquad U(z) = \frac{u_*}{\kappa}\ln\left(\frac{z + z_0}{z_0}\right), \qquad k = \frac{u_*^2}{\sqrt{C_\mu}}, \qquad \varepsilon(z) = \frac{u_*^3}{\kappa (z + z_0)}$$

代入本案参数算得摩阻风速 $u_* = 0.4442\text{ m/s}$，平衡湍动能 $k = 0.658\text{ m}^2/\text{s}^2$，参考高度处的湍流耗散率 $\varepsilon(10\text{ m}) = 0.0212\text{ m}^2/\text{s}^3$。无建筑干扰背景下，行人高度 $z = 1.5\text{ m}$ 处的理论对数律风速为 `3.004 m/s`。单风向矩形风洞对比流程见 [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md)，高层街区基准算例见 [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md)。

### 从局部风速放大比到双标准年超限概率的数学链条

年度行人风舒适度评估将多风向定常 CFD 流场与 8,760 小时气象站序列通过四步严格耦合。第一步，在高雷诺数钝体绕流雷诺数无关假设下，提取采样点 $\mathbf{x}$ 在第 $j \in \{1, \dots, M\}$ 个模拟风向 $\theta_j$（本例 $M = 8$）下的三维合速度幅值 $|\mathbf{u}_j(\mathbf{x})|$，除以该风洞入口参考风速 $U_{\text{ref,in}}$，得到无量纲局部风速放大比（Speed-up Ratio）。

$$\gamma_j(\mathbf{x}) = \frac{|\mathbf{u}_j(\mathbf{x})|}{U_{\text{ref,in}}}$$

第二步，`BF Lawson Wind Comfort` 接收整套多风向研究结果并读取场地参考高度 $Z_{\text{ref}} = 10.0\text{ m}$ 与粗糙长度 $z_0 = 0.1\text{ m}$，对 EPW 8,760 小时序列逐时筛选有效记录（要求 $0 \le U_{\text{met}} < 999\text{ m/s}$ 且 $0^\circ \le \theta_{\text{met}} \le 360^\circ$，自动剔除 `999` 缺失编码）。由于气象站观测点通常位于开阔场地（默认 $z_{\text{met}} = 10.0\text{ m}$、$z_{0,\text{met}} = 0.03\text{ m}$），组件先沿气象站对数风廓线将观测风速 $U_{\text{met}}(t)$ 外推至混合层高度 $z_b = 60.0\text{ m}$，再沿场地上游对数风廓线折算回场地参考高度 $Z_{\text{ref}}$。记 $L(z, a) = \ln\bigl((z + a)/a\bigr)$，则场地上游参考风速为下式。

$$U_{\text{site}}(t) = U_{\text{met}}(t)\,\frac{L(z_b, z_{0,\text{met}})}{L(z_{\text{met}}, z_{0,\text{met}})}\,\frac{L(Z_{\text{ref}}, z_0)}{L(z_b, z_0)}$$

代入本案参数后，由开阔气象站换算至城郊场地的风速折减系数为 `0.9433`。

第三步，对每个有效小时 $t \in \mathcal{T}_{\text{valid}}$，按最小圆周夹角将气象来向 $\theta_{\text{met}}(t)$ 归并至最邻近的模拟扇区索引 $j(t)$，进而重构该小时点 $\mathbf{x}$ 的局部行人风速 $U(\mathbf{x}, t)$。

$$j(t) = \arg\min_{j \in \{1,\dots,M\}} \left|\bigl((\theta_{\text{met}}(t) - \theta_j + 180^\circ) \bmod 360^\circ\bigr) - 180^\circ\right|, \qquad U(\mathbf{x}, t) = \gamma_{j(t)}(\mathbf{x})\,U_{\text{site}}(t)$$

第四步，统计全年有效小时集合（总数 $N_{\text{valid}}$，包含静风小时以确保分母完整）中局部风速严格超过阈值 $U_{\text{thr}}$ 的时间比例，得到年超限概率。源码实现中先按最邻近扇区将有效小时归并排序为 $M$ 组 $S_j$，再对每组通过二分查找精确计数 $U_{\text{site}} \cdot \gamma_j(\mathbf{x}) > U_{\text{thr}}$ 的小时数，在数学上与逐小时求和完全等价。

$$P\bigl(U(\mathbf{x}) > U_{\text{thr}}\bigr) = \frac{1}{N_{\text{valid}}} \sum_{j=1}^{M} \sum_{t \in S_j} \mathbf{1}\!\left\{\gamma_j(\mathbf{x})\,U_{\text{site}}(t) > U_{\text{thr}}\right\}$$

例如，当某小时气象来向为 `130°` 时，八个模拟方位中圆周夹角最小的是 `135°`（夹角 `5°`）。若某测点在 `135°` 下的放大比为 `0.785`，该小时气象站观测风速为 `6.0 m/s`，则场地参考风速为 $6.0 \times 0.9433 \approx 5.66\text{ m/s}$，该点局部行人风速约为 $5.66 \times 0.785 \approx 4.44\text{ m/s}$。该小时计入 $U > 4\text{ m/s}$ 超限次数，不计入 $U > 5\text{ m/s}$ 超限次数。

在得到各阈值年超限概率后，组件支持 Lawson LDDC 与荷兰 NEN 8100 两套标准的精确分级判据。

Lawson LDDC（2001）以 `5%` 年超限概率为统一门槛，按风速阈值 `4`、`6`、`8`、`10 m/s` 由低至高依次判定五级舒适度。满足 $P(U > 4\text{ m/s}) < 5\%$ 划为 `Sitting` 久坐等级；否则若满足 $P(U > 6\text{ m/s}) < 5\%$ 划为 `Standing` 站立等级；否则若满足 $P(U > 8\text{ m/s}) < 5\%$ 划为 `Strolling` 漫步等级；否则若满足 $P(U > 10\text{ m/s}) < 5\%$ 划为 `BusinessWalking` 快速通行等级；当 $P(U > 10\text{ m/s}) \ge 5\%$ 时划为 `Uncomfortable` 不舒适等级。强风安全风险则独立按 $P(U > 15\text{ m/s}) > 0.025\%$（即 `0.00025`，全年约超过 `2.19` 小时）触发 `safety_exceeded` 告警。

荷兰 NEN 8100（2006）围绕单一舒适度阈值 `5 m/s` 的年超限概率划分五个连续左闭右开区间。Grade `A` 对应 $P(U > 5\text{ m/s}) < 2.5\%$，适宜各类停留与通行活动；Grade `B` 对应 $2.5\% \le P(U > 5\text{ m/s}) < 5.0\%$，适宜短时停留与漫步；Grade `C` 对应 $5.0\% \le P(U > 5\text{ m/s}) < 10.0\%$，适宜一般步行通行；Grade `D` 对应 $10.0\% \le P(U > 5\text{ m/s}) < 20.0\%$，仅宜快速穿越；Grade `E` 对应 $P(U > 5\text{ m/s}) \ge 20.0\%$，属恶劣风环境。针对 `15 m/s` 危险风速，NEN 8100 规定年超限概率低于 `0.05%` 为无危险风险，介于 `0.05%` 至 `0.30%` 为有限危险风险，达到或超过 `0.30%` 为显著危险风险；`WindComfortResult` 将有限风险下界 $P(U > 15\text{ m/s}) > 0.05\%$（即 `0.0005`，全年约超过 `4.38` 小时）设为 `safety_exceeded` 强风安全告警阈值。

## 2. 广场建筑与十六边形圆形风洞搭建

在米制单位的 Rhino 8 中打开 [`04_wind_rose_pedestrian_comfort.gh`](../examples/grasshopper/04_wind_rose_pedestrian_comfort.gh)，全部求解与后处理开关默认保持关闭。

### 建筑转换与圆形风洞定义

![广场建筑转换与十六边形圆形风洞 Grasshopper 局部画布](assets/workflow-04-wind-rose-pedestrian-comfort/gh_snippet_01_buildings_and_tunnel.png)

左上支路将三栋建筑网格容器 `Buildings` 接入 `BF Face` 的 `_geo` 端口。多行列表面板写入 `west`、`east` 与 `north` 连入 `_name_`，面板 `Building` 接入 `_type_`。

面板 `2` 与 `3` 分别连入 `_refine_min_` 与 `_refine_max_`，建筑表面执行 2 级至 3 级加密。布尔开关 `As Mesh` 设为 `True` 接入 `_as_mesh_`，每栋封闭体量保留为单一完整网格补丁。

`BF Outdoor Wind Recipe` 的 `_wind_speed_`、`_ref_height_`、`_z0_` 分别接入 `5`、`10` 和 `0.1`，`_end_time_` 为各方向预留 `1000` 步。`BF Turbulence Model` 选择 `RealizableKE`、`atm_rough_wall` 和 `nut_max_coeff_ = 1e6`。将 `momentum_relaxation_` 设为 `0.45` 可减弱斜向来流时的速度振荡，同时保留二阶动量对流格式。

`nut_max_coeff_` 改变湍流耗散率的下界。对于 [Realizable k-ε 模型](https://cpp.openfoam.org/v13/realizableKE_8C_source.html)，实际湍流黏度还与局部速度梯度有关。比较不同设置的结果时需重新核对尾流区的风速。

> [!NOTE]
> `BF Outdoor Wind Recipe` 其余端口维持默认，启用 Realizable $k\text{-}\varepsilon$ 模型、大气粗糙壁面函数与 `potentialFoam` 初始化，采用 OpenFOAM Foundation v13 字典格式。

右侧 `BF Wind Tunnel` 在 `_faces` 接收 `BF Face` 的 `faces`，在 `wind_` 接收 `recipe`。布尔开关 `Cylindrical` 设为 `True` 接入 `_cylindrical_`，面板 `16` 与 `4.0` 分别接入 `_n_sectors_` 与 `_cell_size_`。

组件生成半径 133.79 m、高度 48.0 m 的十六边形圆形风洞，输出 21 个边界对象 `faces`、`block_mesh` 及位于 $(0.0, 4.5, 28.0)\text{ m}$ 的种子点 `loc_in_mesh`。

### 几何构型与八方位拓扑

下方两张 Ladybug Tools 无头可视化图件呈现几何与边界的空间关系。轴测图展示十六边形圆形风洞在 $0^\circ$ 北风下的外周划分，北侧 8 个蓝色扇区为入口，南侧 8 个红色扇区为出口，居中为三栋建筑、橙色二级加密盒与青色行人采样平面。

![十六边形圆形风洞与核心广场边界条件轴测 Ladybug Tools 图](assets/workflow-04-wind-rose-pedestrian-comfort/geom_bc_iso.svg)

俯视总平图放大至核心广场区域，标注三栋建筑平面位置与尺寸、40 m 乘 36 m 的 `Study area` 加密盒、36 m 乘 32 m 的 `Plaza grid` 采样网格及环绕场地的八个来流风向方位。

![广场建筑布局加密区与八风向方位总平 Ladybug Tools 图](assets/workflow-04-wind-rose-pedestrian-comfort/geom_site_plan.svg)

## 3. 共享体网格控制与模型组装

![共享网格控制局部加密盒与模型组装 Grasshopper 局部画布](assets/workflow-04-wind-rose-pedestrian-comfort/gh_snippet_02_mesh_and_model.png)

左上角 `BF SnappyHexMesh Settings` 组装建网参数。`BF Wind Tunnel` 的 `block_mesh` 与 `loc_in_mesh` 分别接入 `block_mesh_` 与 `loc_in_mesh_`。面板 `2` 接入 `_cells_between_`，将相邻加密层级间的缓冲单元数设为 2。`_castellated_` 与 `_snap_` 默认开启，`_add_layers_` 保持关闭。

左下角 `BF Refinement Region` 添加核心广场体加密盒。包含 $[-20, -16, -0.4]\text{ m}$ 至 $[20, 20, 6.2]\text{ m}$ 包围盒的容器 `Study area` 接入 `_geo`，面板 `2` 接入 `_level`，面板 `study_area` 接入 `_name_`，`_mode_` 保持默认 `inside`。

相对 `4.0 m` 基础背景网格，二级体加密将 40 m 乘 36 m 广场及 $z \le 6.2\text{ m}$ 空间细化至约 `1.0 m`，三栋建筑表面叠加最高 3 级加密细化至约 `0.5 m`。

右侧 `BF Model` 完成模型装配。`faces_`、`refinements_`、`mesh_settings_` 与 `solver_settings_` 分别接入上游对应输出，面板 `wind_plaza` 接入 `_name_`，组件推断研究类型为 `outdoor` 并输出完整模型。

### O-Grid 共享网格形态与质量核对

底层网格生成器围绕方形核心构造十六块辐射状共形六面体环带作为背景网格，再叠加 `snappyHexMesh` 体加密与贴体捕捉。以下两张 ParaView 无头渲染图展示 $z = 1.5\text{ m}$ 水平剖面的全风洞环带与建筑周边加密细节。外围 16 个扇区对称排布，广场中心由 4 m 背景网格经 2 层缓冲过渡至 1 m 二级加密区，建筑外墙贴合为 0.5 m 细密单元。

![十六边形圆形风洞全域水平剖面计算网格 ParaView 无头渲染图](assets/workflow-04-wind-rose-pedestrian-comfort/mesh_full.png)

![三栋广场建筑与二级加密区水平剖面贴体网格局部放大 ParaView 渲染图](assets/workflow-04-wind-rose-pedestrian-comfort/mesh_zoom.png)

共享体网格仅在首个 $0^\circ$ 风向生成并经 `checkMesh` 检验，其余七个风向复用同一份 `polyMesh` 拓扑。质量指标与 21 个边界补丁面数汇总如下表，全部检查项零失败，16 个外周扇区补丁面数均为 96 面。

| 网格质量指标 | 共享网格实测值 |
| :--- | :---: |
| 总单元数 | `56,213` |
| 六面体单元数 | `53,600` |
| 棱柱与多面体单元数 | `56` 与 `2,557` |
| 总面数 | `178,027` |
| 总顶点数 | `65,879` |
| 最大非正交角 | `43.18°` |
| 平均非正交角 | `8.92°` |
| 最大扭曲度 | `1.106` |
| 最大长宽比 | `3.007` |
| 最小单元体积 | `0.05587 m³` |
| 失败检查数 | `0` |

| 边界补丁分组 | 补丁类型 | 面数统计 |
| :--- | :---: | :---: |
| 16 个扇区 `sector_011` 至 `sector_349` | `patch` | 每扇区 `96` 面，共 `1,536` 面 |
| `ground` | `wall` | `4,967` |
| `top` | `symmetryPlane` | `3,328` |
| `west` | `wall` | `876` |
| `east` | `wall` | `1,036` |
| `north` | `wall` | `587` |

## 4. 八风向风玫瑰校验与批量求解

![八风向风玫瑰模型校验与批量求解 Grasshopper 局部画布](assets/workflow-04-wind-rose-pedestrian-comfort/gh_snippet_03_wind_rose_solve.png)

左侧 `BF Wind Rose` 挂载多风向研究属性。上游 `BF Model` 接入 `model_`，多行面板 `0`、`45`、`90`、`135`、`180`、`225`、`270`、`315` 接入 `directions_`，开关 `Cylindrical` 设为 `True` 接入 `_cylindrical_`。

> [!NOTE]
> `BF Wind Rose` 的 `_ref_speed_`、`_ref_height_` 与 `_z0_` 保持留空，自动从大气边界层入口继承 $U _ {\text{ref}} = 5.0\text{ m/s}$、 $Z _ {\text{ref}} = 10.0\text{ m}$ 与 $z_0 = 0.1\text{ m}$。

右上方 `BF Validate Model` 接收 `BF Wind Rose.model` 与开启的开关 `Validate`，执行几何与补丁标识检查、CFD 就绪性检查、闭合性诊断与模式校验，返回 `valid = True` 且无错误或警告。

`BF Run OpenFOAM` 接收同一份模型，`Write` 和 `Run Study` 默认关闭。开启求解后，各风向使用同一组[建筑绕流判据](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/incompressibleFluid/windAroundBuildings/system/fvSolution)，分别检查压力、速度各分量与湍流量的初始残差是否低于 `1e-4`。改变模型参数后，应使用与新设置相符的风向结果重新采样。

当前配置从 `0°` 起按 `45°` 递增，八个方向依次在第 `481`、`589`、`511`、`508`、`475`、`675`、`475` 和 `726` 步停机。下表及后文的风速和舒适度图仍采用原配置每个方向 240 步的短算记录，便于检查早停对各个方向的影响。

| 来流风向 | 复用共享网格 | 终态残差 $U_x$ | 终态残差 $p$ | 全局连续性误差 | 均值 $U _ {xy}$ | 峰值 $U _ {xy}$ | 最大放大系数 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0°` 北 | 否 | `8.15e-06` | `7.40e-05` | `1.86e-11` | `1.83 m/s` | `3.47 m/s` | `0.700` |
| `45°` 东北 | 是 | `1.06e-04` | `1.14e-02` | `6.08e-09` | `1.66 m/s` | `3.74 m/s` | `0.763` |
| `90°` 东 | 是 | `1.99e-06` | `3.35e-04` | `6.61e-10` | `1.65 m/s` | `3.23 m/s` | `0.667` |
| `135°` 东南 | 是 | `5.27e-06` | `6.14e-04` | `-2.37e-09` | `1.87 m/s` | `3.90 m/s` | `0.785` |
| `180°` 南 | 是 | `1.09e-06` | `1.29e-05` | `1.65e-11` | `1.90 m/s` | `3.61 m/s` | `0.726` |
| `225°` 西南 | 是 | `2.98e-06` | `5.64e-04` | `8.72e-10` | `2.07 m/s` | `3.80 m/s` | `0.763` |
| `270°` 西 | 是 | `3.35e-07` | `2.70e-05` | `1.49e-10` | `1.47 m/s` | `3.21 m/s` | `0.648` |
| `315°` 西北 | 是 | `4.27e-06` | `5.88e-04` | `1.68e-09` | `1.89 m/s` | `3.61 m/s` | `0.722` |

除首个 `0°` 工况新建网格外，其余七个方向均返回 `mesh_reused = True`。八个方向的终态全局连续性误差都在 $10^{-11}$ 至 $10^{-9}$ 量级，压力残差却相差明显。第 `240` 步，`45°` 东北风的压力残差为 `1.14e-02`，其余方向为 `1.29e-05` 至 `6.14e-04`。

按当前配置重算东北风时，先在东楼和北楼转角处对照行人高度风速，再用全部方向的更新结果重算年度分级。单个方向的残差无法说明偏差来自局部非稳态、网格还是迭代次数。

四个斜向方位 $45^\circ$、 $135^\circ$、 $225^\circ$ 与 $315^\circ$ 均出现更高的转角与通道风速。其中 $135^\circ$ 东南风峰值最高为 `3.90 m/s`，合风速为 `3.93 m/s`，放大系数达 `0.785`，约为无建筑背景理论风速 `3.00 m/s` 的 1.30 倍。

## 5. 各风向的行人风速与逐点最大值

![行人高度探针采样与多风向结果检视 Grasshopper 局部画布](assets/workflow-04-wind-rose-pedestrian-comfort/gh_snippet_04_probe_and_explore.png)

探针提取与字段切换同求解器完全解耦。左侧将覆盖 $[-18, -14]\text{ m}$ 至 $[18, 18]\text{ m}$ 的网格 `Plaza grid` 接入 `BF Post Probe Grid` 的 `_geo`，尺寸为 36 m 乘 32 m，含 1,152 个 1 m 乘 1 m 单元。

面板 `pedestrian` 接入 `_name_`，多行面板 `U` 与 `p` 接入 `_fields_`，面板 `1.5` 接入 `_offset_` 将采样面抬升至 $z = 1.5\text{ m}$。

网格无需预先挖除建筑轮廓。组件在 1,152 个单元中心生成采样云，将落入建筑内的 155 个探针按原索引置空，对应西楼 60 m²、东楼 60 m² 与北楼 35 m² 占地，有效流体点共 997 个。

中间 `BF Run PostProcess` 从 `_case_dir` 接收 `Wind Study Solution`，从 `samplers_` 接收 `probe_cloud`，开启 `Run Post` 后一次对全部八个风向采样并输出 `result_json`。

右侧 `BF Load Probe Result` 读取 `result_json`。值列表 `Field` 接入 `_field_`，在 `Uxy`、`U`、`VAF` 与 `p` 间切换。值列表 `Direction` 接入 `direction_`，可在 `0°` 至 `315°` 单风向与 `max`、`mean`、`min`、`max_direction` 间切换。

面板 `0.23` 接入 `vector_scale_` 叠加风速矢量，将 `3.90 m/s` 峰值风速对应的箭头显示长度控制在约 `0.9 m`，与 `1.0 m` 探针网格间距协调且避免狭管加速区箭头重叠。该组件的 `color_mode_` 端口支持 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波四种着色模式，本算例采用 `1`。下方 `LB Color Range` 接收索引 `1` 选用 `Nuanced` 连续色带（区别于索引 `0` 的 `Original` 色带），经 `LB Legend Parameters` 接入 `legend_par_`，默认开启的 `shared_scale_` 统一 `0.00` 至 `3.90 m/s` 色标上下界。

### 单风向流态与八风向包络分布

以下两张切片图采用与画布一致的 `Nuanced` 色带、`color_mode_ = 1` 连续插值与共享 `0.00` 至 `3.90 m/s` 图例无头导出，灰色轮廓块对应三栋建筑置空区。

![北风零度方向行人高度水平风速与矢量流场切片 Ladybug Tools 图](assets/workflow-04-wind-rose-pedestrian-comfort/field_Uxy_0deg.svg)

$0^\circ$ 正北风切片图中，来流撞击北楼 `north` 迎风立面后向东西分流。东侧绕流在东楼 `east` 东北拐角与东侧走廊形成高速射流带，水平风速升至 `3.47 m/s`。西楼 `west` 与东楼 `east` 间中央通道出现中速气流。两栋主楼南侧背风区及北楼南墙后方形成低速回流滞止区，水平风速降至 `0.05` 至 `0.80 m/s`。

![八风向包络最大行人高度水平风速空间分布 Ladybug Tools 图](assets/workflow-04-wind-rose-pedestrian-comfort/field_Uxy_max.svg)

`direction_ = "max"` 包络最大风速图中，997 个有效点的包络最大水平风速均值为 `2.95 m/s`，跨风向均值场均值为 `1.79 m/s`。最高值 `3.90 m/s` 位于西楼东北角外侧中央狭管处 $(-3.5, 3.5, 1.5)\text{ m}$，主导风向为 $135^\circ$ 东南风。东楼东北角、东南角与东侧通道同样出现超过 `3.40 m/s` 的连续高风速区。

按各点最不利风速统计主导风向， $135^\circ$ 东南风主导 192 个点，占比 19.3%。 $225^\circ$ 西南风主导 190 个点，占比 19.1%。 $45^\circ$ 东北风主导 146 个点，占比 14.6%。 $315^\circ$ 西北风主导 132 个点，占比 13.2%。四个斜向方位合计主导 66.2% 的有效广场区域。

这里的 `19.3%` 表示东南风在 `997` 个有效点中的 `192` 个点产生了该点的最大风速。它描述峰值分布的范围。东南风在全年出现的频率则要从气象记录统计。将逐点最大值直接用于全年，会让每个小时都采用该点最不利的方向。

正交方位 $90^\circ$、 $0^\circ$、 $180^\circ$ 与 $270^\circ$ 分别主导 121、104、83 与 29 个点。错列布局对正交来流形成遮挡，斜向来流则沿建筑间斜向廊道贯穿并诱发拐角分离加速。

## 6. 年度超限概率与两套舒适度分级

![年度风舒适度评估与视图切换预览 Grasshopper 局部画布](assets/workflow-04-wind-rose-pedestrian-comfort/gh_snippet_05_annual_lawson_preview.png)

`BF Lawson Wind Comfort` 将八风向放大系数与典型气象年数据耦合。上游 `result_json` 接入 `_probe_results`，自动继承八个有序风向与参考风速 $5.0\text{ m/s}$。上海虹桥典型气象年文件 `CHN_SH_Shanghai-Hongqiao.Intl.AP.583670_TMYx.2004-2018.epw` 接入 `_epw_file`。

把完整的多风向结果传给舒适度组件，保留角度和探针的原始次序。`direction_ = "max"` 用来观察包络图。若各方向单独取样，应保证点位坐标和列表顺序完全一致，建筑内部的空值也保留原有位置。

值列表 `Standard` 接入 `_standard_`，在 `lawson_lddc` 与 `nen8100` 间切换。值列表 `Metric` 接入 `metric_`，在 `category`、`exceedance` 与 `exceed_15` 间切换。

右侧 `Stream Filter` 由 `Preview Layer` 驱动闸门 `G`，在 `0` 号采样流场集与 `1` 号年度舒适度集间切换并送入 `LB Preview VisualizationSet`。

### 气象年风玫瑰与双标准分级结果

上海虹桥典型气象年含 8,760 小时记录，转换后低于 `0.1 m/s` 的静风共 304 小时，占比 3.47%。经混合层对数律转换至场地粗糙度 $z_0 = 0.1\text{ m}$ 后，全年主导风向呈东亚季风双峰分布。

冬季偏北风 $0^\circ$ 占比 21.63%，场地均速 `4.28 m/s`，峰值 `13.21 m/s`。夏季东南风 $135^\circ$ 占比 20.71%，场地均速 `3.71 m/s`。

其余方位依次为 $90^\circ$ 占 13.16%、 $180^\circ$ 占 11.55%、 $45^\circ$ 占 10.06%、 $315^\circ$ 占 9.63%、 $270^\circ$ 占 5.03% 与 $225^\circ$ 占 4.75%。高频 $135^\circ$ 东南风与本场地最强狭管加速方位重合。

以下两张切片图展示 997 个有效广场采样点在 Lawson LDDC 与 NEN 8100 标准下的年度分级分布，面积占比与极值超限概率见下表。

![上海虹桥气象年 Lawson LDDC 年度行人风舒适度空间分布 Ladybug Tools 图](assets/workflow-04-wind-rose-pedestrian-comfort/field_lawson_lddc.svg)

![上海虹桥气象年 NEN 8100 年度行人风舒适度空间分布 Ladybug Tools 图](assets/workflow-04-wind-rose-pedestrian-comfort/field_nen8100.svg)

| 评价标准与指标 | 分级或统计项 | 有效点数 | 有效广场占比 |
| :--- | :--- | :---: | :---: |
| Lawson LDDC 分级 | `Sitting` 且 $P(U > 4\text{ m/s}) < 5\%$ | `984` | `98.70%` |
| Lawson LDDC 分级 | `Standing` 且 $P(U > 6\text{ m/s}) < 5\%$ | `13` | `1.30%` |
| Lawson LDDC 分级 | `Strolling`、`BusinessWalking`、`Uncomfortable` | `0` | `0.00%` |
| Lawson LDDC 极值 | 最大 $P(U > 4\text{ m/s})$ 与 $P(U > 6\text{ m/s})$ | `8.162%` 与 `1.096%` | 安全超标 `0` 点 |
| NEN 8100 分级 | Grade `A` 且 $P(U > 5\text{ m/s}) < 2.5\%$ | `993` | `99.60%` |
| NEN 8100 分级 | Grade `B` 且 $2.5\% \le P(U > 5\text{ m/s}) < 5\%$ | `4` | `0.40%` |
| NEN 8100 分级 | Grade `C`、`D`、`E` | `0` | `0.00%` |
| NEN 8100 极值 | 最大 $P(U > 5\text{ m/s})$ 与 $P(U > 15\text{ m/s})$ | `3.311%` 与 `0.000%` | 安全超标 `0` 点 |

两套标准的高风速热点位置一致。Lawson LDDC 下 98.70% 的区域达到 `Sitting` 等级，仅 13 个单元占 1.30% 落入 `Standing` 等级，分布于东楼东北角与东侧走廊 9 格、西楼东北角 2 格与东楼西南角 2 格，最大 $4\text{ m/s}$ 超限概率为 `8.162%`。

NEN 8100 以 $5\text{ m/s}$ 为首档判据，容许超限 `2.5%`。仅东楼东北角及东侧外缘 4 个单元占 0.40% 落入 Grade `B`，峰值为 `3.311%`，其余 99.60% 区域处于 Grade `A`。两套标准下，997 个有效点超过 $15\text{ m/s}$ 强风安全阈值的年超限概率均为 `0.000%`，低于 Lawson LDDC `0.025%` 与 NEN 8100 `0.05%` 安全风险告警门槛。

> [!NOTE]
> 本案例采用八个均匀风向，方位步长为 $45^\circ$，图示对照组每个方向执行 240 步定常 RANS 迭代。计算基于时均风速放大系数与最邻近扇区映射，未计入扇区间角度插值、瞬态阵风脉动及近壁附面层网格。

## 参考文献

- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.
- Richards, P. J., & Hoxey, R. P. (1993). *Appropriate Boundary Conditions for Computational Wind Engineering Models Using the k-ε Turbulence Model*. Journal of Wind Engineering and Industrial Aerodynamics, 46–47, 145–153. DOI: [`10.1016/0167-6105(93)90124-7`](https://doi.org/10.1016/0167-6105(93)90124-7).
- Lawson, T. V. (2001). *Building Aerodynamics*. Imperial College Press, London.
- Nederlands Normalisatie-instituut (2006). *NEN 8100:2006 — Wind Comfort and Wind Danger in the Built Environment*. Delft, Netherlands.

## 相关页面

- [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md)
- [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 室外风洞与 Lawson 行人风舒适度评估

一座 `8 m` 高的建筑置于西风中，迎风面前形成减速区，两个转角外侧却出现狭长的加速带。如果在这里布置座椅，既要知道哪些点风速高，还要知道这些点在一年中有多少时间超过选定的风速阈值。

本例先用一个正西风工况求出建筑对局部风速的影响，再将全年逐时风速按同一组系数换算。这个简化保留了气象年中风速的起伏，全年各小时都沿用西风下的空间分布。需要考虑来流转向时，可接着阅读[多风向圆形风洞](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md)。

在 Grasshopper 案例 [`01_outdoor_wind_tunnel_and_lawson.gh`](../examples/grasshopper/01_outdoor_wind_tunnel_and_lawson.gh) 中，沿 `BF Wind Tunnel` 的参考风速输入追踪到 `BF Lawson Wind Comfort`，可以看清从定常风场到年度分级的换算过程。风洞布置参考 COST 732 与 AIJ 指南。

## 1. 物理问题与大气边界层控制方程

### 建筑尺度与矩形计算域

研究对象为平面尺寸 $6\text{ m} \times 6\text{ m}$、高 $H = 8\text{ m}$ 的单体建筑。体量占据 $x \in [-3, 3]\text{ m}$、 $y \in [-3, 3]\text{ m}$ 与 $z \in [0, 8]\text{ m}$。

来流设定为西风，对应气象风向角 $270^\circ$，沿 $+X$ 方向吹拂。参考高度取 $Z _ {\text{ref}} = 10.0\text{ m}$，参考风速为 $U _ {\text{ref}} = 6.0\text{ m/s}$。地面气动粗糙度长度取 $z_0 = 0.1\text{ m}$，对应郊区低矮建筑与开阔绿地地表。

依据 COST 732 与 AIJ 室外风工程指南，`WindTunnelBuilder` 在计算域四周预留充足缓冲距离以避免人工边界干扰建筑绕流。默认迎风段取 $5H = 40\text{ m}$，背风尾流段取 $15H = 120\text{ m}$，两侧横风向各留 $5H = 40\text{ m}$，顶部在屋面以上留出 $5H = 40\text{ m}$，计算域总高为 $6H = 48\text{ m}$。

轴对齐矩形风洞覆盖 $x \in [-43, 123]\text{ m}$、$y \in [-43, 43]\text{ m}$ 与 $z \in [0, 48]\text{ m}$，总尺度为 $166\text{ m} \times 86\text{ m} \times 48\text{ m}$。

建筑迎风投影面积为 $A_{\text{proj}} = 6 \times 8 = 48\text{ m}^2$，风洞横截面积为 $A_{\text{dom}} = 86 \times 48 = 4{,}128\text{ m}^2$，阻塞率 $B = A_{\text{proj}} / A_{\text{dom}} = 1.16\%$，低于 COST 732 规定的 `3%` 上限。在常规多栋或宽体建筑场景中，若默认 `5H` 侧向留白仍导致阻塞率超过 `3%`，`WindTunnelBuilder` 会按 $W_{\text{req}} = A_{\text{proj}} / (0.03 H_{\text{dom}})$ 自动加宽横风向缓冲距离以满足阻塞率约束。

### 控制方程与边界条件

空气视为等温、不可压缩定常湍流流体，运动黏度 $\nu = 1.5 \times 10^{-5}\text{ m}^2/\text{s}$。连续性与动量方程采用 Menter $k\text{-}\omega$ SST 双方程湍流模型封闭，其中 $p$ 为除以空气密度后的运动学压力，量纲为 $\text{m}^2/\text{s}^2$，湍流运动黏度 $\nu_t$ 量纲为 $\text{m}^2/\text{s}$。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nabla \cdot \left[(\nu + \nu_t)\left(\nabla\mathbf{u} + (\nabla\mathbf{u})^T\right)\right]$$

入口截面 $x = -43\text{ m}$ 施加 Richards 与 Hoxey 提出的中性大气边界层对数律入口剖面。取冯卡门常数 $\kappa = 0.41$、湍流模型常数 $C_\mu = 0.09$，摩阻风速 $u_*$ 由参考高度 $Z_{\text{ref}}$ 处的参考风速 $U_{\text{ref}}$ 与地表粗糙度长度 $z_0$ 唯一确定，平衡大气边界层的平均风速、湍动能 $k$、湍流耗散率 $\varepsilon$ 及比耗散率 $\omega$ 满足以下关系。

$$u_* = \frac{\kappa U_{\text{ref}}}{\ln\left((Z_{\text{ref}} + z_0)/z_0\right)}, \qquad U(z) = \frac{u_*}{\kappa}\ln\left(\frac{z + z_0}{z_0}\right)$$

$$k = \frac{u_*^2}{\sqrt{C_\mu}}, \qquad \varepsilon(z) = \frac{u_*^3}{\kappa (z + z_0)}, \qquad \omega(z) = \frac{u_*}{\sqrt{C_\mu}\,\kappa (z + z_0)}$$

代入 $U_{\text{ref}} = 6.0\text{ m/s}$、$Z_{\text{ref}} = 10.0\text{ m}$ 与 $z_0 = 0.1\text{ m}$，算得摩阻风速 $u_* = 0.5330\text{ m/s}$，入口在行人高度 $z = 1.5\text{ m}$ 处的理论对数律风速为 `3.605 m/s`，平衡湍动能 $k = 0.947\text{ m}^2/\text{s}^2$。在 OpenFOAM Foundation v13 与 `KOmegaSST` 配置下，入口速度与湍动能分别由 `atmBoundaryLayerInletVelocity` 和 `atmBoundaryLayerInletK` 施加；因 Foundation v13 未内置 `atmBoundaryLayerInletOmega`，比耗散率 $\omega$ 在入口处施加对应参考高度 $Z_{\text{ref}}$ 的平衡常值 `fixedValue`，取 $\omega(Z_{\text{ref}}) = 0.429\text{ s}^{-1}$。若切换至 $k\text{-}\varepsilon$ 系列模型，则由 `atmBoundaryLayerInletEpsilon` 施加随高度变化的 $\varepsilon(z)$ 剖面。

出口截面 $x = 123\text{ m}$ 施加零参考静压与防回流 `inletOutlet` 条件。风洞顶部与南北两侧壁面施加对称滑移边界 `symmetryPlane`。地面施加粗糙度长度 $z_0 = 0.1\text{ m}$ 的大气粗糙无滑移壁面函数 `atmNutkWallFunction`，建筑外表面施加光滑无滑移壁面条件。

### 风速放大比与年度超限概率判据

在高雷诺数钝体绕流假设下，空间任意采样点 $\mathbf{x}$ 在第 $j$ 个模拟来流扇区下的无量纲局部风速放大比（Speed-up Ratio，画布记为 `VAF`）定义为该点三维速度矢量幅值与风洞入口参考风速 $U_{\text{ref,in}}$ 之比。

$$\gamma_j(\mathbf{x}) = \frac{|\mathbf{u}_j(\mathbf{x})|}{U_{\text{ref,in}}}$$

在完整的多风向年度评估框架中，`BF Lawson Wind Comfort` 需将气象站 EPW 全年 8,760 小时风速风向序列与各扇区放大比耦合。程序首先剔除风速超出 $[0, 999)\text{ m/s}$ 或风向超出 $[0^\circ, 360^\circ]$ 的缺失记录，随后利用 60 m 混合高度对数律将开阔气象站 10 m 观测风速 $U_{\text{met}}(t)$ 按粗糙度变换至场地上游参考高度风速 $U_{\text{site}}(t)$，再按最小圆周夹角将每小时风向归并至最邻近模拟扇区 $j(t)$，重构逐时局部风速 $U(\mathbf{x}, t) = \gamma_{j(t)}(\mathbf{x})\,U_{\text{site}}(t)$。需要特别区分的是，当本例直接传入单风向 `270°` 的独立 `ProbeResult` 而未绑定多风向研究元数据时，组件假定气象站观测风速即作为参考来流输入且全时段沿用同一放大比场，直接计算 $U(\mathbf{x}, t) = \gamma_{270^\circ}(\mathbf{x})\,U_{\text{met}}(t)$。

设点 $\mathbf{x}$ 参与统计的全年有效气象小时集合为 $\mathcal{T}_{\text{valid}}$，总数为 $N_{\text{valid}}$，则该点风速严格超过给定阈值 $U_{\text{thr}}$ 的年超越概率定义为下式。

$$P\bigl(U(\mathbf{x}) > U_{\text{thr}}\bigr) = \frac{1}{N_{\text{valid}}} \sum_{t \in \mathcal{T}_{\text{valid}}} \mathbf{1}\!\left\{U(\mathbf{x}, t) > U_{\text{thr}}\right\}$$

以固定测点为例，若 $\gamma_{270^\circ}(\mathbf{x}) = 0.8$，只有气象风速严格超过 `5 m/s` 时，该点局部风速才会超过 `4 m/s`。将满足严格大于条件的小时数除以 $N_{\text{valid}}$，即得该点在该阈值下的年超越概率。

`BF Lawson Wind Comfort` 默认执行 Lawson LDDC 2001 舒适度与安全双判据。舒适度以 `5%` 年超越概率为统一门槛，按风速阈值由低至高依次归类。满足 $P(U > 4\text{ m/s}) < 5\%$ 划为 `Sitting` 久坐等级；否则若满足 $P(U > 6\text{ m/s}) < 5\%$ 划为 `Standing` 站立等级；否则若满足 $P(U > 8\text{ m/s}) < 5\%$ 划为 `Strolling` 漫步等级；否则若满足 $P(U > 10\text{ m/s}) < 5\%$ 划为 `BusinessWalking` 快速通行等级；当 $P(U > 10\text{ m/s}) \ge 5\%$ 时划为 `Uncomfortable` 不舒适等级。强风安全风险则独立按 $P(U > 15\text{ m/s}) > 0.025\%$ 判定，对应全年强风超限约 `2.19` 小时，超限时将 `safety_exceeded` 置为真。本案单风向框架的多方位扩展及混合层粗糙度变换细节见 [多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md)，高层街区对标算例见 [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md)。

## 2. 建筑几何与局部加密盒搭建

打开米制单位的 Rhino 8 文档并加载 [`01_outdoor_wind_tunnel_and_lawson.gh`](../examples/grasshopper/01_outdoor_wind_tunnel_and_lawson.gh)。加载后全部网格、求解与后处理开关默认保持关闭，画布按从左到右的泳道结构排布。

### 参数化生成单体建筑与二级加密盒

![建筑体量与二级加密盒 Grasshopper 局部画布](assets/workflow-01-outdoor-wind-tunnel-lawson/gh_snippet_01_building_and_refine.png)

画布第一阶段利用两个共享基底平面的原生 `Center Box` 同步驱动目标建筑体量与近场加密区域。滑块 `BldgHalfZ (m)` 当前值为 `4.0`，范围 1.0 至 30.0，控制体量半高。该滑块先经 `Construct Point` 的 `Z` 端口定位中心点 `(0, 0, 4.0)`，再送入 `XY Plane` 建立距地面 4 m 的中心基准面，使两个盒体底面精确贴合地面 $z = 0$。

上方支路将共享基准面接入建筑 `Center Box` 的 `B` 端口。滑块 `BldgHalfXY (m)` 当前值为 `3.0`，范围 1.0 至 20.0，同时连入 `X` 与 `Y` 端口。`BldgHalfZ (m)` 连入 `Z` 端口，生成 `6 m` 乘 `6 m` 乘 `8 m` 的建筑体量。

生成的盒体接入 `BF Face` 的 `_geo` 端口，面板 `urban_building` 连入 `_name_` 端口。保持默认 `WallBC` 无滑移设置的 `BF Boundary Condition` 输出 `bc` 连入 `_bc_` 端口。`BF Face` 将六面体拆分为底面、屋面与四面外墙共六张带独立补丁名称的蝴蝶面。

下方支路将同一基准面接入加密盒 `Center Box` 的 `B` 端口。滑块 `RefineHalf (m)` 当前值为 `8.0`，范围 2.0 至 40.0，连入 `X` 与 `Y` 端口，沿用 `BldgHalfZ (m)` 作为 `Z` 半高。该盒体覆盖 $x \in [-8, 8]\text{ m}$、 $y \in [-8, 8]\text{ m}$ 与 $z \in [0, 8]\text{ m}$，尺寸为 `16 m` 乘 `16 m` 乘 `8 m`。

加密盒连入 `BF Refinement Region` 的 `_geo` 端口，整型滑块 `RefineLevel` 当前值为 `2`，范围 1 至 4，连入 `_level` 端口。`_mode_` 保持默认 `inside`，网格生成器在盒体内部对背景单元执行两级八叉树细分，建筑周边与近尾迹网格尺寸由 `2.0 m` 加密至 `0.5 m`。

### 三维风洞边界与平面采样拓扑

下方的 Ladybug Tools 三维轴测边界图展示 `166 m` 乘 `86 m` 乘 `48 m` 矩形风洞外壳的空间嵌套关系。图中西侧蓝色面为大气边界层速度入口，东侧红色面为零压出口，中央深色体量为建筑，橙色线框为二级加密盒，青色平面为抬升至 $z = 1.5\text{ m}$ 的行人采样网格。

![室外风洞边界、建筑与加密盒三维轴测 Ladybug Tools 可视化图](assets/workflow-01-outdoor-wind-tunnel-lawson/geom_bc_iso.svg)

下方的平面拓扑图以俯视视角标注建筑与采样核心区。图中包含 `6 m` 乘 `6 m` 建筑轮廓、`16 m` 乘 `16 m` 二级加密盒范围、`34 m` 乘 `20 m` 行人采样网格及迎风侧 `x = -9 m` 处均匀分布的 `17` 个流线种子点。采样网格共含 `680` 个 `1 m` 乘 `1 m` 四边形单元，与后文采样器输入一一对应。

![建筑、局部加密盒、行人采样网格与流线种子平面拓扑图](assets/workflow-01-outdoor-wind-tunnel-lawson/geom_site_plan.svg)

## 3. 共享风环境配方、自动风洞与网格控制

在风场参数分别录入各个组件的旧式流程中，风速、风向角与粗糙度容易出现前后不一致。本案例通过 `BF Outdoor Wind Recipe` 输出共享 `recipe` 对象，统一驱动上下游全部风场组件。

![共享风场配方、自动风洞与贴体网格设置 Grasshopper 局部画布](assets/workflow-01-outdoor-wind-tunnel-lawson/gh_snippet_02_wind_tunnel_mesh.png)

滑块 `WindSpeed (m/s)` 当前值为 `6.0`，范围 1.0 至 20.0，连入 `BF Outdoor Wind Recipe` 的 `_wind_speed_` 端口。面板 `270` 连入 `_wind_dir_` 端口。保持默认 `KOmegaSST` 配置的 `BF Turbulence Model` 输出 `turbulence` 连入 `turbulence_` 端口。

滑块 `EndTime` 的当前上限为 `500`，连入 `_end_time_`。`BF Turbulence Model` 选择 `KOmegaSST`，在 `nut_max_coeff_` 接入 `1e6`。该参数限制湍流黏度与分子黏度的比值，可能改变尾流中的湍流输运。`recipe` 保存风场与粗糙度，`solver_settings` 保存迭代与松弛设置。

> [!NOTE]
> `BF Outdoor Wind Recipe` 其余可选端口保持默认值，参考高度取 $Z _ {\text{ref}} = 10.0\text{ m}$，地表粗糙度取 $z_0 = 0.1\text{ m}$，默认启用 `potentialFoam` 势流初始化与 OpenFOAM Foundation v13 语法。

中央的 `BF Wind Tunnel` 在 `_faces` 端口接收建筑表面列表，在 `_cell_size_` 端口接收滑块 `CellSize (m)`，在 `wind_` 端口接入 `recipe`。`CellSize (m)` 当前值为 `2.0`，范围 0.5 至 10.0。

组件依据建筑最大高度 $H = 8.0\text{ m}$ 自动计算 `5H / 15H / 5H / 6H` 矩形风洞外包络并核算阻塞率。它将建筑面与六张风洞外边界合并输出至 `faces`，并输出 `83` 乘 `43` 乘 `24` 共 `85,656` 个单元的背景 `block_mesh` 设定，同时给出位于建筑上方自由流体中的内部选域点 `loc_in_mesh`，坐标为 `(0, 0, 28.0)`。

右侧的 `BF SnappyHexMesh Settings` 接收 `block_mesh` 与 `loc_in_mesh`。组件保持默认三阶段贴体网格参数，开启 `castellated` 切割与 `snap` 表面吸附，关闭附面层挤出，其中特征边提取夹角 `includedAngle` 取 `150°`、`snappyHexMesh` 特征识别角 `resolveFeatureAngle` 取 `30°`，加密级间缓冲层数 `nCellsBetweenLevels` 取 `3`。`includedAngle = 150°` 控制 `surfaceFeatures` 对建筑棱线特征边的显式提取，`resolveFeatureAngle = 30°` 用于在切割与吸附阶段识别锐角表面并保留建筑直角边缘，`nCellsBetweenLevels = 3` 确保相邻加密级别之间至少保留 `3` 层同尺度过渡单元以控制非正交角。打包后的 `mesh_settings` 对象送往模型组装阶段。

## 4. 模型组装、网格质量与稳态求解

### 模型组装与并行控制支路

![模型组装、风向登记、验证与求解 Grasshopper 局部画布](assets/workflow-01-outdoor-wind-tunnel-lawson/gh_snippet_03_model_validate_solve.png)

画布左侧的 `BF Model` 汇集全部上游建模结果。`faces_` 接入 `BF Wind Tunnel` 输出的十二张边界与建筑表面，`refinements_` 接入 `BF Refinement Region` 的二级加密盒。

`mesh_settings_` 接入 `BF SnappyHexMesh Settings` 输出，`solver_settings_` 接入 `BF Outdoor Wind Recipe` 的求解设定，面板 `outdoor_wind_demo` 连入 `_name_`。组件识别模型含大气边界层入口后将其设为 `outdoor` 研究类型，输出完整的 `model` 对象。

下游分出四条并行功能支路。最上方 `BF Wind Rose` 接收 `model`、风向面板 `270` 与共享 `recipe`，将单风向角度登记为 `directions` 列表送往舒适度评估。

第二行接入 `BF Visualize by BC` 与 `BF Validate Model`，配合默认开启的 `Validate?` 开关及画布中的 `BF Label Faces`、`BF Dump BFJSON`、`BF Load BFJSON` 与 `BF Check WSL Env`，核对边界归属、模型合法性与求解环境状态。

第三行 `BF Run Mesh` 由独立开关 `Run Mesh?` 控制，可单独生成并核查计算网格。第四行 `BF Run OpenFOAM` 由 `Run study` 开关驱动，自动完成算例写出、贴体网格生成与稳态求解。该组件的 `run_` 端口支持三态控制，`0` 或 `False` 表示仅写出算例文件而不求解，`1` 或 `True` 表示弹出带实时残差曲线与按键控制的交互式终端监控窗口，`2` 表示无窗口静默后台执行以适配批量参数化运行。

### 计算网格形态与质量统计

以下两张 ParaView 无头渲染图采用 `Surface With Edges` 平行投影模式导出，分别展示中心纵剖面 $y = 0$ 全风洞网格与行人高度水平剖面 $z = 1.5\text{ m}$ 建筑周边放大图。

![全风洞中心纵剖面计算网格 ParaView 无头渲染图](assets/workflow-01-outdoor-wind-tunnel-lawson/mesh_full.png)

![行人高度建筑周边二级加密网格局部放大 ParaView 无头渲染图](assets/workflow-01-outdoor-wind-tunnel-lawson/mesh_zoom.png)

中心纵剖面图中，均匀 `2.0 m` 背景六面体覆盖上游 `40 m` 来流发展段与下游 `120 m` 尾流恢复段，建筑周边形成二级加密核心与一级过渡层。在 $z = 1.5\text{ m}$ 放大图中，`16 m` 乘 `16 m` 二级加密区内的 `0.5 m` 网格经三层缓冲单元过渡至 `1.0 m` 一级环带与 `2.0 m` 外场网格，建筑四面外墙棱角贴合完整。

对应的 `checkMesh` 质量统计与边界面数如下表所示。全部网格拓扑与几何检查均无失败项，最大非正交角为 `29.06°`，最大扭曲度为 `0.3518`，最大长宽比为 `1.2225`。建筑底面 `urban_building_0` 与地面 $z = 0$ 共面，切割流体域后由屋面与四面外墙共五张外露补丁 `912` 个面构成建筑壁面。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `102,917` |
| 六面体单元数 | `101,576` |
| 多面体过渡单元数 | `1,341` |
| 总面数 | `318,098` |
| 总顶点数 | `112,469` |
| 最大非正交角 | `29.06°` |
| 平均非正交角 | `3.22°` |
| 最大扭曲度 | `0.3518` |
| 最大长宽比 | `1.2225` |
| 最小单元体积 | `0.1101 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet_xmin` | `patch` | `1,032` |
| `outlet_xmax` | `patch` | `1,032` |
| `side_ymin` | `symmetryPlane` | `1,992` |
| `side_ymax` | `symmetryPlane` | `1,992` |
| `ground` | `wall` | `4,544` |
| `top` | `symmetryPlane` | `3,569` |
| `urban_building_1` 屋面 | `wall` | `144` |
| `urban_building_2` 至 `5` 外墙 | `wall` | `4 × 192` |

### 求解收敛性与质量流量守恒

`Run study` 开启后先运行 `potentialFoam`，再由 `incompressibleFluid` 求解。参照 [OpenFOAM 13 建筑绕流算例](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/incompressibleFluid/windAroundBuildings/system/fvSolution)，压力、速度分量、湍动能和比耗散率的初始残差均需低于 `1e-4`。当前配置在第 277 步停机。以下保留原配置 200 步的结果和切片，用于说明当时的风场与取样方式。

至第 200 步，各物理场最终残差为 `Ux = 1.32e-05`、`Uy = 3.54e-04`、`Uz = 2.18e-04`、`p = 9.45e-04`、`k = 2.80e-05` 与 `omega = 2.82e-03`，压力末次非正交修正残差为 `8.91e-05`。

对第 200 步面通量场积分核查，西侧入口总体积流量为 `-27,896.6027 m³/s`，东侧出口总体积流量为 `+27,896.6057 m³/s`。地面、顶面与两侧对称面通量为零，进出口质量流量守恒相对误差为 `1.10e-05%`。

## 5. 行人平面、流线与 Lawson 分级

本案例将全部后处理采样与舒适度计算解耦在求解之后。调整采样高度、增减流线种子或切换色带时，无需重新执行流体求解。

### 规则行人网格与剖面流线双采样器

![规则行人网格与剖面流线双采样器 Grasshopper 局部画布](assets/workflow-01-outdoor-wind-tunnel-lawson/gh_snippet_04_dual_samplers.png)

左侧两条并行支路分别构造两类互补的采样查询。上方支路将覆盖 $x \in [-12, 22]\text{ m}$、 $y \in [-10, 10]\text{ m}$ 的底面四边形网格 `Pedestrian grid` 接入 `BF Post Probe Grid` 的 `_geo` 端口，该网格含 `34` 乘 `20` 共 `680` 个单元。

滑块 `PedestrianZ (m)` 当前值为 `1.5`，范围 0.5 至 10.0，接入 `_offset_` 端口。组件沿法向将所有单元面心抬升至 $z = 1.5\text{ m}$ 行人高度，保持默认名称 `probe_grid`、采样字段 `U` 与 `p` 及 `cellPoint` 插值格式。落入中央 `6 m` 乘 `6 m` 建筑内部的 `36` 个网格单元无需手工挖洞，提取时按原索引置空，使剩余 `644` 个有效流体点与底面网格索引对齐。

下方支路利用 `BF Cutting Plane` 同时配置水平切面与三维流线追踪。面板 `plane_and_streamlines` 接入 `_kind_` 端口，面板 `cutting_plane` 接入 `_name_` 端口，由 `PedestrianZ (m)` 驱动的原点 `(0, 0, 1.5)` 接入 `_origin_` 端口，法向默认 `+Z`。

左下角 `Construct Point` 结合面板 `-9`、多行面板 `-8` 至 `8` 共 17 项与 `1.5`，在建筑迎风侧 $x = -9\text{ m}$ 处生成 17 个等距流线种子点并接入 `seed_points_` 端口。流线采用默认双向积分 `both` 与最大步数 `1000` 追踪绕流轨迹。

两路采样定义经原生 `Merge` 汇合后送入 `BF Run PostProcess` 的 `samplers_` 端口。`_case_dir` 接收上游 `BF Run OpenFOAM` 输出的 `solution` 句柄，`_run` 与 `Run study` 联动。

执行后统一产出 `result_json`，内含 `probe_grid` 的 `680` 个点、`cutting_plane` 的 `4,792` 个顶点与 `4,844` 个单元，以及 `cutting_plane_lines` 的 `17` 条轨迹共 `10,062` 个轨迹点。

### 交互式流场切换与 Lawson LDDC 计算

![交互式流场探索、Lawson 舒适度与 Ladybug 预览 Grasshopper 局部画布](assets/workflow-01-outdoor-wind-tunnel-lawson/gh_snippet_05_lawson_and_preview.png)

`BF Load Probe Result` 从 `_probe_result` 接收 `result_json`，无需重算即可切换视图。值列表 `Sample` 在 `Probes` 对应的 `probe_grid`、`Section` 对应的 `cutting_plane` 与 `Streamlines` 对应的 `cutting_plane_lines` 间切换。值列表 `Field` 在 `U`、默认选中的 `Uxy`、`p` 与 `VAF` 间切换。

面板 `0.2` 接入 `vector_scale_` 端口叠加风速矢量箭头，使 `5 m/s` 级高风速区对应的箭头长度保持在约 `1.0 m` 的网格间距尺度内，避免在角部加速带出现密集重叠。该组件的 `color_mode_` 端口支持四种显示模式，分别为 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波，本算例采用 `1` 以平滑展示流场梯度。参考风速滑块 `6.0` 接入 `ref_speed_` 端口用于归一化计算 `VAF`。

左侧色标链条将默认索引 `1` 对应的 `Nuanced` 连续色带（区别于索引 `0` 的 `Original` 色带）连入 `LB Color Range` 的 `_index_` 端口，经 `LB Legend Parameters` 送入 `legend_par_`。右侧 `LB Preview VisualizationSet` 同时接收 `vis_set` 与 `context` 建筑体块图层，配合 `LB Legend 2D Parameters` 输出二维图例。

下方支路将 `BF Load Probe Result` 输出的 `result` 接入 `BF Lawson Wind Comfort` 的 `_probe_results` 端口。`BF Wind Rose` 输出的 `270°` 列表 `directions` 接入 `_directions` 端口，参考风速 `6.0` 接入 `_u_ref_` 端口。

这里的 `6.0` 应与生成入口剖面时采用的 `10 m` 高度参考风速一致。接入单个方向时，组件会提示全年使用同一 CFD 场。若要增加风向，每个方向都应有与之对应的流场，探针坐标与列表顺序也须一致。

> [!NOTE]
> 向 `_epw_file` 接入目标场地的 `.epw` 全年气象文件后，`BF Lawson Wind Comfort` 按默认 `lawson_lddc` 准则统计 `4`、`6`、`8`、`10` 与 `15 m/s` 阈值下的年超越概率，以 `5%` 划分舒适度五级并以 `0.025%` 判定 `15 m/s` 强风安全风险，输出 `categories`、`safety_exceeded` 与 `vis_set`。

## 6. 转角加速与年度超限时数

### 行人高度流场切片解读

以下三张 $z = 1.5\text{ m}$ 切片图采用与画布一致的 `Nuanced` 色带、连续顶点插值 `color_mode = 1` 与右侧外置 3D 图例导出。中央灰白色方框标出建筑平面轮廓，内部 `36` 个采样点已置空。

![行人高度水平风速与速度矢量流场切片 Ladybug Tools 可视化图](assets/workflow-01-outdoor-wind-tunnel-lawson/field_Uxy.svg)

![行人高度风速放大系数 VAF 切片 Ladybug Tools 可视化图](assets/workflow-01-outdoor-wind-tunnel-lawson/field_VAF.svg)

![行人高度运动学压力切片 Ladybug Tools 可视化图](assets/workflow-01-outdoor-wind-tunnel-lawson/field_p.svg)

上游未受扰动区满足 $x \le -11\text{ m}$ 且 $|y| \ge 7\text{ m}$，平均水平风速为 `3.263 m/s`。该值低于入口理论对数律风速 `3.605 m/s`，反映了来流沿 `40 m` 粗糙地面发展时的近壁边界层调整。气流接近建筑西立面时减速，在迎风驻点附近形成正压峰，采样最大值 `+8.951 m²/s²` 位于 `(-3.5, -0.5, 1.5)`。

气流绕过建筑前角时加速，运动压力最低为 `−8.374 m²/s²`，位于 `(−2.5, 3.5, 1.5) m`。水平风速峰值为 `5.141 m/s`，相对于上游同高度的 `3.263 m/s`，加速比约为 `1.58`。这个比值说明转角处相对行人高度来流加速了多少。

全风速峰值为 `5.258 m/s`，位于 `(−0.5, −5.5, 1.5) m`。按舒适度支路的定义，$\gamma_{\max}=5.258/6.0\approx0.8763$。因此，转角处相对上游明显加速，`VAF` 仍可小于 `1`。两种比较采用的速度分量和参考高度不同。

建筑背风侧形成双涡回流尾迹，速度矢量在中心线附近反向指向背风墙面。沿中心线 $|y| \le 1.0\text{ m}$ 检索 $U_x < 0$ 区域，回流区延伸至 $x = 16.5\text{ m}$，尾迹长度约 `13.5 m` 即 `1.69 H`，落在孤立方体绕流常见的 `1.5 H` 至 `2.0 H` 区间内。

尾迹再附着点 `(17.5, 0.5, 1.5)` 处水平风速降至全场最低值 `0.125 m/s`，对应 `VAF = 0.0215`。`cutting_plane_lines` 中的 17 条三维流线记录了中轴来流分叉、绕角加速与尾迹后收拢的空间路径。

| 行人高度采样物理量 $z = 1.5\text{ m}$ | 最小值 | 平均值 | 最大值 | 有效点数 |
| :--- | :---: | :---: | :---: | :---: |
| 水平风速 `Uxy`，m/s | `0.125` | `2.919` | `5.141` | `644` |
| 全风速 `U`，m/s | `0.129` | `2.966` | `5.258` | `644` |
| 风速放大系数 `VAF` | `0.0215` | `0.4944` | `0.8763` | `644` |
| 运动学压力 `p`，m²/s² | `-8.374` | `-1.159` | `+8.951` | `644` |

### Lawson LDDC 行人风舒适度分区

本案例将科罗拉多州 Golden NREL 典型气象年数据 `USA_CO_Golden-NREL.724666_TMY3.epw` 与上述 `270°` 单风向放大系数场耦合。该气象文件共含 `8,760` 小时记录，年均风速为 `3.96 m/s`。下方切片图采用五级离散色标展示空间分区。

![Lawson LDDC 行人风舒适度分区 Ladybug Tools 可视化图](assets/workflow-01-outdoor-wind-tunnel-lawson/field_lawson.svg)

| Lawson LDDC 等级 | 舒适度阈值条件 | 有效单元数 | 有效面积占比 |
| :--- | :---: | :---: | :---: |
| `Sitting` 久坐 | $P(U > 4\text{ m/s}) < 5\%$ | `280` | `43.48%` |
| `Standing` 站立 | $P(U > 6\text{ m/s}) < 5\%$ | `288` | `44.72%` |
| `Strolling` 漫步 | $P(U > 8\text{ m/s}) < 5\%$ | `76` | `11.80%` |
| `BusinessWalking` 快速通行 | $P(U > 10\text{ m/s}) < 5\%$ | `0` | `0.00%` |
| `Uncomfortable` 不舒适 | $P(U > 10\text{ m/s}) \ge 5\%$ | `0` | `0.00%` |

迎风减速口袋与背风回流尾迹带的风速放大比偏低。共有 `280` 个网格单元达到 `Sitting` 等级，占有效区域的 `43.48%`。开阔来流区与远尾迹恢复区共 `288` 个单元落入 `Standing` 等级，占比 `44.72%`。

这里的 `43.48%` 表示 `280 / 644` 个有效采样点被划为 `Sitting`。第 1 节的 `5%` 则是在每一个点上单独统计的年超限时间比例。前者的分母是点数，后者的分母是有效气象小时数。

建筑南北两侧角部加速翼内共 `76` 个单元处于 `Strolling` 等级，占比 `11.80%`。全部 `644` 个有效采样点中，`BusinessWalking` 与 `Uncomfortable` 单元数均为 `0`，满足 $P(U > 15\text{ m/s}) > 0.025\%$ 强风安全风险判据的点位数亦为 `0`。

> [!NOTE]
> 原配置归档至第 200 步时，`omega` 与 `p` 残差分别为 `2.82e-3` 和 `9.45e-4`。当前配置在第 277 步满足残差判据后，仍须留意三项物理与数值边界。近壁未挤出附面层网格，全年 8,760 小时风速直接沿用气象站观测值并单向映射至 `270°` 西风放大比场，且尚未开展多套网格独立性对比。

## 参考文献

- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.
- Tominaga, Y., Mochida, A., Yoshie, R., Kataoka, H., Nozu, T., Yoshikawa, M., & Shirasawa, T. (2008). *AIJ guidelines for practical applications of CFD to pedestrian wind environment around buildings*. Journal of Wind Engineering and Industrial Aerodynamics, 96(10–11), 1749–1761. DOI: [`10.1016/j.jweia.2008.02.058`](https://doi.org/10.1016/j.jweia.2008.02.058).
- Lawson, T. V. (2001). *Building Aerodynamics*. Imperial College Press, London (LDDC Pedestrian Wind Comfort Criteria).
- Menter, F. R. (1994). *Two-equation eddy-viscosity turbulence models for engineering applications*. AIAA Journal, 32(8), 1598–1605. DOI: [`10.2514/3.12149`](https://doi.org/10.2514/3.12149).

## 相关页面

- [高层街区行人风 AIJ Case D](Case-Classic-05-Tower-District.md)
- [多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

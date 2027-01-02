# 三维 90 度方弯管二次流

气流沿三维 90 度方弯管转向时，核心高速流体的离心惯性力在外弯凹壁与内弯凸壁之间建立径向静压梯度。在上下端壁低速边界层内，离心力骤降而径向压差依然存在，由此触发的受力失衡驱动近端壁流体由外弯流向内弯，迫使截面中心高速流体向外弯偏移，在横截面内闭合形成一对关于对称面反向旋转的 Dean 二次流涡。

在 Grasshopper 案例 [`03_square_elbow.gh`](../examples/grasshopper/classics/03_square_elbow.gh) 中，画布先经单轨扫掠构建等截面方弯管并完成稳态 RANS 求解，再沿水平中平面观察内外弯压差与主流迁移，继而在垂直于出口轴线的横截面上分离横向二次流矢量，最后按进出口流量加权总压差核算全程总压损失系数。同类内部流动可参阅 [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md) 与 [二维后向台阶流动](Case-Classic-01-Backward-Step.md)。

## 1. 物理问题与控制方程

### 弯管几何、无量纲数与 Dean 二次流机理

计算域为等截面三维 90 度方形弯管，截面边长 $D = 1.0\text{ m}$，截面积 $A = D^2 = 1.0\text{ m}^2$，湿周 $P_w = 4D = 4.0\text{ m}$，对应水力直径 $D_h = 4A / P_w = D = 1.0\text{ m}$。中心线由三段切向连续轨迹拼接而成，包含长 $L_1 = 2.0\text{ m}$ 的水平入口直段、曲率半径 $R_c = 2.3\text{ m}$ 的 90 度圆弧弯道与长 $L_2 = 2.0\text{ m}$ 的竖直出口直段。

弯道圆心位于 $C = (2.0, 2.3, 0)\text{ m}$。面向流体一侧，内弯凸壁半径为 $R_i = R_c - D/2 = 1.8\text{ m}$，外弯凹壁半径为 $R_o = R_c + D/2 = 2.8\text{ m}$，中心线总长度 $L_{\text{tot}} = 4.0 + \frac{\pi}{2} R_c \approx 7.613\text{ m}$。曲率半径比 $R_c / D_h = 2.3$（对应无量纲曲率 $D_h / (2 R_c) \approx 0.2174$），与 Taylor、Whitelaw 和 Yianneskis（1982）激光多普勒测速实验中的 90 度方形弯管保持一致。

工质取标准工况常物性等温不可压缩空气，运动黏度 $\nu = 1.5 \times 10^{-5}\text{ m}^2/\text{s}$。入口截面 $x = 0$ 施加均匀来流速度 $\mathbf{U}_0 = (1.2, 0, 0)\text{ m/s}$，出口截面 $y = 4.3\text{ m}$ 给定零参考运动静压 $p = 0$，管壁施加无滑移边界条件。雷诺数与表征曲率离心驱动强度的 Dean 数定义如下。

$$Re = \frac{U_0 D_h}{\nu} = \frac{1.2 \times 1.0}{1.5 \times 10^{-5}} = 8.0 \times 10^4$$

$$De = Re \sqrt{\frac{D_h}{2 R_c}} = 8.0 \times 10^4 \times \sqrt{\frac{1.0}{4.6}} \approx 3.73 \times 10^4$$

式中 Dean 数沿用 Dean（1927）以水力半径 $D_h / 2$ 对曲率半径 $R_c$ 无量纲化的标准定义，其物理意义等价于惯性力与离心力几何均值同黏性力之比（与部分文献中采用 $Re\sqrt{D_h / R_c}$ 的定义相差 $\sqrt{2}$ 倍）。

以弯道圆心 $C$ 建立柱坐标系 $(r, \theta, z)$，令 $u_\theta$ 表示沿弯道切向的周向速度。在水平中平面 $z = 0$ 附近的高速主流核心区，流体沿弯曲流线运动产生指向外弯的单位体积离心惯性力 $\rho u_\theta^2 / r$，由外弯凹壁高压与内弯凸壁低压之间的径向静压梯度平衡，即 $\partial p_{\text{static}} / \partial r \approx \rho u_\theta^2 / r$（运动压力形式为 $\partial p / \partial r \approx u_\theta^2 / r$）。在紧贴上下端壁 $z \to \pm D/2$ 的薄边界层内，法向压力梯度近似为零，主流建立的径向静压梯度 $\partial p_{\text{static}} / \partial r > 0$ 几乎无衰减地透射至端壁边界层。然而受无滑移壁面摩阻制约，端壁边界层内周向速度 $u_\theta$ 远低于核心区，局部离心力 $\rho u_\theta^2 / r$ 急剧衰减，无法抵消指向内弯的径向压差力 $-\partial p_{\text{static}} / \partial r$。正是这一近端壁径向受力失衡驱动上下端壁低动量流体由外弯凹壁流向内弯凸壁，进而在封闭方截面内经连续性约束迫使中平面高速核心流体向外弯凹壁偏移，在外壁上下分流并在内壁中面汇流折返，闭合形成关于 $z = 0$ 对称的反向旋转 Dean 二次流涡对。

### 控制方程、截面总压与损失系数定义

在 $Re = 8.0 \times 10^4$ 下，管内处于充分发展湍流区。画布选用稳态不可压缩雷诺平均 Navier-Stokes 方程配合 Boussinesq 涡黏假设与标准 $k\text{-}\varepsilon$ 双方程模型闭合求解。式中 $p = p_{\text{static}} / \rho$ 为运动学静压（单位 $\text{m}^2/\text{s}^2$，已吸收各向同性湍流法向应力 $\frac{2}{3} k$），$\nu_t = C_\mu k^2 / \varepsilon$ 为湍流涡黏度。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nabla \cdot \left[(\nu + \nu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right)\right]$$

入口截面沿用 `BF Inlet` 默认湍流强度 $I = 0.05$、模型常数 $C_\mu = 0.09$ 与混合长度 $l = 0.10\text{ m}$，由此算得入口湍动能 $k_{\text{in}} = \frac{3}{2}(U_0 I)^2 = 1.5 \times (1.2 \times 0.05)^2 = 5.4 \times 10^{-3}\text{ m}^2/\text{s}^2$，入口耗散率 $\varepsilon_{\text{in}} = C_\mu^{3/4} k_{\text{in}}^{3/2} / l = 6.52 \times 10^{-4}\text{ m}^2/\text{s}^3$。固壁近壁区通过 `kqRWallFunction`、`epsilonWallFunction` 与 `nutkWallFunction` 衔接对数律边界层，出口截面施加零参考运动静压 $p = 0$ 及 `inletOutlet` 回流截断边界。

在不可压缩运动压力体系下，局部运动学总压定义为运动学静压与运动学动压之和 $p_t = p + \frac{1}{2}\vert\mathbf{u}\vert^2$，量纲统一为 $\text{m}^2/\text{s}^2$。对任一法向为 $\mathbf{n}$、体积流量为 $Q = \int_S (\mathbf{u}\cdot\mathbf{n})\,\mathrm{d}A$、截面平均流速为 $U_b = Q / A$ 的横截面 $S$，表征单位质量流量机械能的流量加权平均运动总压 $\bar{p}_t$ 与动能修正系数 $\alpha$ 定义如下。

$$\bar{p}_t = \frac{1}{Q}\int_S \left(p + \frac{1}{2}\vert\mathbf{u}\vert^2\right)(\mathbf{u}\cdot\mathbf{n})\,\mathrm{d}A = \bar{p}_Q + \alpha \frac{1}{2} U_b^2, \qquad \alpha = \frac{1}{A U_b^3}\int_S \vert\mathbf{u}\vert^2 (\mathbf{u}\cdot\mathbf{n})\,\mathrm{d}A$$

以入口参考运动动压 $q_0 = \frac{1}{2} U_0^2 = 0.72\text{ m}^2/\text{s}^2$ 作为无量纲归一化基准，分别定义弯道内外壁径向压差系数 $\Delta C_p$、内弯壁面逆压恢复系数 $C_{p,\text{rec}}$、进出口静压降系数 $K_s$ 与全程总压损失系数 $K_L$。

$$\Delta C_p = \frac{p_{\text{outer}} - p_{\text{inner}}}{q_0}, \qquad C_{p,\text{rec}} = \frac{p_{\text{out}} - p_{\text{inner,min}}}{q_0}, \qquad K_L = \frac{\bar{p}_{t,\text{in}} - \bar{p}_{t,\text{out}}}{q_0} = K_s + \alpha_{\text{in}} - \alpha_{\text{out}}$$

按无黏准一维离心平衡近似，流体绕弯道旋转所需的径向运动压差量级为 $\Delta p \approx U_0^2 D_h / R_c$，对应无量纲径向压差系数 $\Delta C_p \approx 2 D_h / R_c \approx 0.87$。

## 2. 在 Grasshopper 中参数化扫掠弯管与分配边界

打开米制单位的 Rhino 8 文档并加载 [`03_square_elbow.gh`](../examples/grasshopper/classics/03_square_elbow.gh) 后，全部写出、求解与后处理开关默认关闭。画布按从左至右顺序完成三维弯管构造与三补丁边界划分。

### 中心线轨迹与单轨扫掠建模

![中心线轨迹与方形截面扫掠 Grasshopper 局部画布](assets/classic-03-square-elbow/gh_snippet_01_centerline_sweep.png)

弯管几何先建立切向连续的三段式中心线，再沿中心线扫掠出开口方形管壁。画布左侧五个坐标面板定义中心线控制点，分别是入口起点 $P_0 = (0, 0, 0)$、弯道起点 $P_1 = (2.0, 0, 0)$、45 度圆弧中点 $P _ {\text{mid}} = (3.626, 0.674, 0)$、弯道终点 $P_2 = (4.3, 2.3, 0)$ 与出口终点 $P_3 = (4.3, 4.3, 0)$。其中 45 度圆弧中点由圆心 $C = (2.0, 2.3, 0)$ 与曲率半径 $R_c = 2.3\text{ m}$ 沿东南 45 度方向展开求得，即 $(2.0 + 2.3\sin 45^\circ,\; 2.3 - 2.3\cos 45^\circ,\; 0) \approx (3.626,\; 0.674,\; 0)$。

上方三条支路依次调用原生 `Line`、`Arc 3Pt` 与 `Line`，对应节点名 `Inlet Leg`、`90 deg Bend` 与 `Outlet Leg`。三段曲线经 `Merge` 组件 `Rail Parts` 汇合，送入 `Join Curves` 组件 `Centerline` 拼接为连续轨迹。

下方支路以 $P_0 = (0, 0, 0)$ 为原点构造 `YZ Plane`，接入 `Rectangle` 组件 `Section 1x1 m` 的 `P` 端口。`X` 与 `Y` 端口均接入 `-0.5 To 0.5`，生成居中的 `1 m` 乘 `1 m` 方形轮廓线。

`Centerline` 的输出 `C` 接入原生 `Sweep1` 组件 `Elbow Tube` 的 `R` 端口，`Section 1x1 m` 的输出 `R` 接入 `S` 端口。扫掠生成两端开口、四面平滑连续的三维弯管壁面 Brep，为下游单独建立进出口平面盖板留出接口。

下方 Ladybug Tools 俯视几何拓扑图标注了五个控制点、圆心 $C$、内外弯半径 $R_i$ 与 $R_o$、入口宽度 $D = 1.0\text{ m}$ 以及内部流场参考点 `Fluid Point (1.0, 0.0, 0.0)`。

![三维方弯管中心线与几何参数俯视拓扑图](assets/classic-03-square-elbow/geom_centerline_top.svg)

### 单补丁曲壁与进出口盖板边界绑定

![管壁单补丁与进出口平面盖板边界绑定 Grasshopper 局部画布](assets/classic-03-square-elbow/gh_snippet_02_caps_and_bcs.png)

画布通过三条并行的 `BF Face` 支路定义管壁、入口与出口，并在最右侧经 `Merge` 组件 `All Faces` 汇总。

第一条支路将 `Elbow Tube` 接入 `BF Face` 组件 `elbow_wall` 的 `_geo` 端口，文本面板 `elbow_wall` 接入 `_name_`，`_bc_` 留空以采用默认无滑移壁面条件。布尔开关 `Single Patch` 设为 `True` 并接入 `_as_mesh_` 端口。

> [!NOTE]
> 开启 `_as_mesh_` 后，`BF Face` 将扫掠曲面的全部直段与弧段统一三角化为单一 `Mesh3D` 补丁，避免把弯曲 Brep 拆解为多个碎片平面，从而使 OpenFOAM 边界字典中仅保留唯一的 `elbow_wall` 墙面补丁。

第二条支路复用轮廓线 `Section 1x1 m`，经 `Boundary Surfaces` 组件 `Inlet Cap` 生成位于 $x = 0$ 的正方形盖板，接入 `BF Face` 组件 `inlet` 的 `_geo` 端口。

数值面板 `1.2` 经 `Unit X` 组件 `U_in` 生成沿 $+X$ 方向的 `1.2 m/s` 速度矢量，接入 `BF Inlet` 的 `_velocity` 端口。输出 `bc` 连入 `_bc_` 端口，面板 `inlet` 连入 `_name_` 端口。

第三条支路以面板 `4.3,4.3,0` 为原点建立 `XZ Plane`，经 `Rectangle` 与 `Boundary Surfaces` 生成位于 $y = 4.3\text{ m}$ 的正方形出口盖板 `Outlet Cap`。矩形 `X` 与 `Y` 均设为 `-0.5 To 0.5`。出口保持零参考静压，默认设置的 `BF Outlet` 将 `bc` 接入 `BF Face` 组件 `outlet` 的 `_bc_` 端口。三个 `BF Face` 输出经 `All Faces` 合并为三补丁闭合表面集。

### 轴测边界条件核查

将组装后的模型送入 `BF Visualize by BC` 可按边界类型核查法向闭合性与补丁归属。下图为西北轴测视角的 Ladybug Tools 边界着色图，呈现右侧蓝色速度入口盖板 `inlet`、左侧红色压力出口盖板 `outlet` 以及中间黄褐色连续弯曲管壁 `elbow_wall`。

![三维 90 度方弯管边界条件轴测 Ladybug Tools 可视化图](assets/classic-03-square-elbow/geom_bc_iso.svg)

## 3. 贴体自动网格划分与模型组装

### 包围盒与自动网格配置

![封闭包围盒与自动贴体网格模型组装 Grasshopper 局部画布](assets/classic-03-square-elbow/gh_snippet_03_mesh_and_model.png)

弯管在 $XY$ 平面呈 L 形弯曲，画布采用 `BF Auto Mesh` 驱动背景 `blockMesh` 与 `snappyHexMesh` 贴体裁切流程。左侧将开口的 `Elbow Tube` 送入原生 `Cap Holes` 封闭为实体 Brep，命名为 `Elbow Envelope`。实体再接入 `BF Room` 组件 `Mesh Envelope` 的 `_geo` 端口并命名 `square_elbow_env`。

该 `BF Room` 仅向 `BF Auto Mesh` 提供弯管三维外接包围盒 $[0, 4.8] \times [-0.5, 4.3] \times [-0.5, 0.5]\text{ m}$。实际参与求解的几何边界由三补丁 `All Faces` 承担。

`BF Auto Mesh` 的 `_domain` 端口接收 `BF Room` 输出的 `room`，`cell_size_` 端口接入面板 `0.12`。选用 `0.12 m` 背景单元尺度可使宽 `1.0 m` 的方形截面核心区跨越约 `8` 个网格单元，再配合 `snappyHexMesh` 在曲壁与棱边处施加的局部边加密，可在约 `1.2` 万单元的轻量化规模内捕捉弯道离心压差与二次流双涡形态。组件在六个方向各外扩两层背景单元，生成覆盖 $[-0.24, 5.04] \times [-0.74, 4.54] \times [-0.74, 0.74]\text{ m}$、网格数为 `45` 乘 `45` 乘 `13` 的均匀背景网格。下方三个面板 `1.0`、`0.0`、`0.0` 经 `Construct Point` 构造入口直段中心线上的内部点 `Fluid Point (1.0, 0.0, 0.0)` 并接入 `loc_in_mesh_` 端口。

> [!NOTE]
> 对于 L 形或 U 形等非凸流道，外接包围盒的几何中心往往落于管道外部。显式指定位于流道内部的 `Fluid Point`，是保证 `snappyHexMesh` 保留流体域并剔除外部死区单元的必要条件。

右侧 `BF Model` 接收拍平后的 `All Faces` 接入 `faces_`，接收 `mesh_settings` 接入 `mesh_settings_`。两个文本面板将 `_study_type_` 设为 `indoor`、`_name_` 设为 `03_square_elbow`，完成计算模型组装。

### 贴体网格形态与质量评估

经 ParaView 无头渲染在水平对称面 $z = 0$ 处切片，渲染采用 `Surface With Edges` 平行投影模式。直管段核心保持规整的正交六面体单元。圆弧内外壁处，`snappyHexMesh` 将背景六面体裁切并贴合至光滑曲线边界，过渡区生成少量棱柱与多面体单元，进出口端面四角存在局部加密。

![水平对称面全弯管贴体计算网格 ParaView 无头渲染图](assets/classic-03-square-elbow/mesh_full.png)

![90 度弯道曲壁贴体网格局部放大 ParaView 无头渲染图](assets/classic-03-square-elbow/mesh_zoom.png)

`checkMesh` 质量检查与边界补丁统计如下两表所示。最终网格包含 `11,969` 个体单元，六面体占比 83.4%，多面体占比 13.1%。总流体体积 `7.61227 m³` 与理论解析体积 $7.61283\text{ m}^3$ 的误差不足 `0.01%`，全部检查项零失败通过。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总网格单元数 | `11,969` |
| 六面体单元数 | `9,988` |
| 多面体与棱柱单元数 | `1,981` |
| 总面数 | `40,472` |
| 总顶点数 | `16,952` |
| 计算域总体积 | `7.61227 m³` |
| 最大非正交角 | `43.997°` |
| 平均非正交角 | `9.267°` |
| 最大扭曲度 | `1.961` |
| 最大长宽比 | `4.125` |
| 最小单元体积 | `4.290e-05 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `elbow_wall` | `wall` | `5,551` |
| `inlet` | `patch` | `231` |
| `outlet` | `patch` | `231` |

## 4. 湍流配置、稳态求解与水力指标核对

### 湍流闭包与求解设定

![标准 k-epsilon 湍流模型与室内气流稳态求解 Grasshopper 局部画布](assets/classic-03-square-elbow/gh_snippet_04_rans_solve.png)

求解阶段由 `BF Turbulence Model` 与 `BF Indoor Airflow Recipe` 协同完成。左侧文本面板 `KEpsilon` 接入 `BF Turbulence Model` 的 `_model_` 端口，输出标准 $k\text{-}\varepsilon$ 湍流闭包对象至 `BF Indoor Airflow Recipe` 的 `turbulence_` 端口。

中央 `BF Indoor Airflow Recipe` 的 `_buoyant_` 端口接布尔开关 `Buoyant` 并设为 `False`，后台调用稳态 SIMPLE 算法求解 `incompressibleFluid`。

滑块 `Iterations` 默认 `700`，范围 `50` 至 `2000`，接入 `_end_time_` 设定最大迭代步数。上游 `BF Model` 接入 `model_` 端口。底部 `Write Only` 与 `Run CFD` 默认关闭，分别连入 `_write_` 与 `run_` 端口，右侧 `Solver Report` 输出求解状态。

> [!NOTE]
> 网格最大非正交角约为 `44°`。`BF Indoor Airflow Recipe` 在 `_non_ortho_` 留空时默认启用 `1` 次非正交压力修正，用以控制弯曲单元上的非正交扩散误差。

### 迭代收敛与水力指标

将 `Run CFD` 设为 `True` 后，求解器执行贴体建网、网格质量校验与稳态湍流迭代。残差从第 5 步的 $U_x = 9.99 \times 10^{-2}$、 $U_y = 1.23 \times 10^{-1}$、 $U_z = 1.05 \times 10^{-1}$、 $p = 1.43 \times 10^{-1}$ 与 $k = 1.57 \times 10^{-1}$ 单调下降。至第 `134` 步全部初始残差低于收敛阈值，终态值分别为 $U_x = 1.88 \times 10^{-6}$、 $U_y = 2.34 \times 10^{-6}$、 $U_z = 3.97 \times 10^{-5}$、 $p = 9.74 \times 10^{-5}$、 $k = 4.78 \times 10^{-6}$ 与 $\varepsilon = 1.59 \times 10^{-6}$。单核求解耗时约 `8.0 s`。

第 134 步进出口补丁与弯道截面的通量积分结果汇总如下表。

| 物理指标 | 计算数值 | 物理或文献参照 |
| :--- | :---: | :---: |
| 入口体积流量 $Q_{\text{in}}$ | `1.1999998 m³/s` | 理论设定 `1.2000 m³/s` |
| 出口体积流量 $Q_{\text{out}}$ | `1.2000002 m³/s` | 相对守恒误差 `0.000037%` |
| 弯道最大内外壁压差 $\Delta p_{\text{wall}}$ | `0.7137 m²/s²` | 位于约 `32°` 转角截面 |
| 最大径向压差系数 $\Delta C_p$ | `0.9912` | 无黏估算 $2D_h/R_c \approx 0.87$ |
| 内弯壁面压力恢复系数 $C_{p,\text{rec}}$ | `0.4494` | 内弯低压谷 `-0.3236 m²/s²` |
| 进出口静压降系数 $K_s$ | `0.2665` | 入口平均静压 `0.1918 m²/s²` |
| 出口动能修正系数 $\alpha_{\text{out}}$ | `1.1089` | 入口均匀来流为 `1.0000` |
| 全程总压损失系数 $K_L$ | `0.1575` | 含直管摩擦与弯头局部损失 |
| 90 度出口最大横向二次速度比 | `21.92%` | 截面均值占来流 `10.73%` |
| 下游出口端壁最大回流速度比 | `13.76%` | 对称双涡稳定持续至出口 |

进出口体积流量相对误差为 `3.67e-05%`。进出口截面积相等且截面平均流速几乎不变，但出口截面的高速区因离心迁移与二次流畸变偏向外弯与上下双核，使截面动能通量相对均匀来流明显抬升，出口动能修正系数 $\alpha_{\text{out}}$ 增至 `1.1089`。按入口参考运动动压 $q_0 = 0.72\text{ m}^2/\text{s}^2$ 归一化，从静压降系数中扣除出口畸变剖面多携带的动能通量，即得全程总压损失系数。

$$K_L = K_s + \alpha_{\text{in}} - \alpha_{\text{out}} = 0.2665 + 1.0000 - 1.1089 = 0.1576$$

由表中舍入数值复算所得 `0.1576` 与原始边界面通量直接积分值 `0.1575` 仅在末位相差 `0.0001`。对照 Idelchik（2007）水力阻力手册，在 $R_c / D_h = 2.3$、$Re \approx 8 \times 10^4$ 下，光滑 90 度方弯管的纯弯头局部损失系数约为 `0.13` 至 `0.18`，计入上下游直管沿程摩阻后的整段管路总压损失系数估计约为 `0.25` 至 `0.32`。本算例全程计算值 `0.1575` 显著低于计入直管摩阻的参考区间，其物理与数值成因见下文网格加密敏感性分析。若需从全程结果中严格分离纯弯头局部损失，应在相同网格尺度与壁面函数配置下计算等中心线长度（$L_{\text{tot}} \approx 7.613\text{ m}$）直方管的沿程压降并予以扣除。

## 5. 弯管中平面采样与流场显示

与稳态求解解耦的后处理链路支持独立调整采样分辨率、切片平面高度或色标参数，无需重算流体方程。

### 构造中平面采样网格与解耦提取

![中平面采样网格构造与解耦后处理提取 Grasshopper 局部画布](assets/classic-03-square-elbow/gh_snippet_05_probe_sampling.png)

画布左侧以面板 `0,-0.6,0` 为原点创建 `XY Plane`，位于水平对称中面 $z = 0$。该平面连入 `Rectangle` 的 `P` 端口，`X` 与 `Y` 端口均输入 `0 To 5.0`，画出覆盖 $x \in [0, 5.0]\text{ m}$ 与 $y \in [-0.6, 4.4]\text{ m}$ 的 `5.0 m` 乘 `5.0 m` 正方形区域。由于弯管实际平面包围盒为 $x \in [0, 4.8]\text{ m}$、$y \in [-0.5, 4.3]\text{ m}$，该原点偏移与边长取值可在四周保留 `0.1 m` 至 `0.2 m` 的外扩裕量，确保完整覆盖弯管水平全平面且不截断近壁采样点。平面经 `Boundary Surfaces` 转换后接入 `Mesh Surface` 组件 `Probe Mesh`，`U` 与 `V` 均设为 `60`，剖分为 `3,600` 个边长 `0.0833 m` 的正方形采样格。

采样网格从 `M` 端口接入 `BF Post Probe Grid` 的 `_geo` 端口，面板 `probe_grid` 接入 `_name_`，多行面板 `U` 与 `p` 接入 `_fields_`。`3,600` 个面心探针中共有 `1,098` 个落于流体域内部，其余 `2,502` 个域外探针保留原始数组索引并置空。

上游求解组件输出的 `solution` 接入 `BF Run PostProcess` 的 `_case_dir` 端口，`probe_cloud` 接入 `samplers_` 端口。将 `Run Post` 切为 `True` 后独立完成速度场与压力场提取，经 `result_json` 输出结构化结果文件。

### 装配 Ladybug Tools 视口预览

![流场字段切换与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/classic-03-square-elbow/gh_snippet_06_ladybug_preview.png)

预览环节将 `result_json` 接入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U` 与 `p` 选项接入 `_field_` 端口，面板 `1` 接入 `color_mode_` 启用连续平滑着色。该端口支持四种显示模式，分别为 `0` 逐单元分块着色、`1` 共享顶点反距离加权连续着色、`2` 保留精确面心值的连续着色以及 `3` 邻域加权滤波平滑预览。

色标支路以面板 `0` 接入 `LB Color Range` 选用 Ladybug Tools 默认原生彩虹色带，经 `LB Legend Parameters` 将 `leg_par` 连入 `legend_par_` 端口。`vis_set` 输出至 `LB Preview VisualizationSet`，剔除外部 `2,502` 个置空格点并在 Rhino 视口渲染云图。

## 6. 内外弯压差与出口二次流

以下两张水平对称面 $z = 0$ 流场切片图采用与画布一致的 `LB Color Range` 索引 `0` 与 `color_mode_ = 1` 连续着色方案，经 Ladybug Tools 无头管线导出。

![水平对称面速度大小分布 Ladybug Tools 可视化图](assets/classic-03-square-elbow/field_U.svg)

![水平对称面运动学压力分布 Ladybug Tools 可视化图](assets/classic-03-square-elbow/field_p.svg)

### 主通道速度迁移与内外壁离心压差

在运动学压力切片图中，入口直段 $x < 1.5\text{ m}$ 处压力分布均匀，接近入口平均静压 `0.1918 m²/s²`。临近弯道入口 $x \approx 1.8\text{ m}$ 处流线受曲率约束，外弯壁面压力抬升并在弯道前中部达到峰值 `+0.3981 m²/s²`。近壁监测线峰值为 `+0.4061 m²/s²`。内弯壁面因流体加速转向形成深蓝色低压谷 `-0.3379 m²/s²`。

在约 `32°` 转角截面上，外弯与内弯之间的离心压差达到最大值 `0.7137 m²/s²`，对应 $\Delta C_p = 0.9912$。进入出口直段 $y > 2.3\text{ m}$ 后，外弯高压流体释放势能向下游加速，内弯低压区面临逆压梯度并平滑回升至零参考压，对应内弯逆压恢复系数 $C _ {p,\text{rec}} = 0.4494$。

在速度大小切片图中，弯道前半段内弯顺压梯度驱动流体加速，中平面峰值流速达到 `1.478 m/s`，约为来流速度的 1.23 倍，位于 $(3.71, 1.19, 0)\text{ m}$ 附近。进入弯道后半段与出口直段后，内弯逆压梯度叠加来自上下端壁的低动量边界层流体，在内壁一侧形成低速滞缓带。高速主流核心受离心力作用移向外弯壁面 $x \approx 4.2$ 至 $4.6\text{ m}$ 区域并持续至出口截面。

### 横截面 Dean 二次流双涡定量特征

为解析横截面内的二次环流结构，后处理在弯道出口 $y = 2.3\text{ m}$ 与下游直段 $y = 4.25\text{ m}$ 处建立 `XZ Plane` 采样面。由于入口段沿 $+X$ 方向而出口直段沿 $+Y$ 方向，出口横截面上的 $U_y$ 为轴向主流分量，需将速度矢量投影至截面平面并仅提取横向分量 $(U_x, U_z)$，才能避免高幅值主流淹没二次流矢量；若在弯道圆弧段内部切片，则应使采样平面法向随局部中心线切向旋转。

在弯道 `45°` 截面上，中平面 $\vert z \vert < 0.15\text{ m}$ 径向速度均值为 `+0.0274 m/s`，指向外弯凹壁；上下端壁附近 $\vert z \vert > 0.35\text{ m}$ 径向速度反号为 `-0.0186 m/s`，指向内弯凸壁，直接印证了近端壁离心力与径向压力梯度失衡驱动的反向输运机制。

在 90 度弯道出口 $y = 2.3\text{ m}$ 处，截面最大横向速度 $\sqrt{U_x^2 + U_z^2}$ 达到 `0.2631 m/s`，占来流速度的 `21.92%`，截面平均横向速度占来流的 `10.73%`。上下半区主流速度分布保持良好对称性，$z > 0$ 与 $z < 0$ 均值分别为 `1.0839 m/s` 与 `1.0820 m/s`，相对偏差仅为 `0.17%`。

下图展示下游出口横截面 $y = 4.25\text{ m}$ 上的横向二次速度幅值云图与速度矢量。横轴自左向右由内弯凸壁 $x = 3.8\text{ m}$ 指向外弯凹壁 $x = 4.8\text{ m}$，纵轴覆盖 $z \in [-0.5, +0.5]\text{ m}$。

![出口横截面 Dean 二次流双涡速度云图与矢量 Ladybug Tools 可视化图](assets/classic-03-square-elbow/field_secondary_cross.svg)

图中存在一对关于 $z = 0$ 对称的反向旋转二次涡。中平面核心区流体沿 $+X$ 方向流向外弯凹壁，平均 $U_x = +0.0440\text{ m/s}$。流体到达外弯壁面后向上下两端分流，紧贴顶底端壁向内弯折返，上下端壁带平均 $U_x$ 分别为 `-0.0791 m/s` 与 `-0.0807 m/s`，峰值达 `-0.1651 m/s`，占来流速度的 `13.76%`。两股近端壁回流在内弯壁面上下两侧汇流并折向中平面，将低动量边界层流体抽吸并堆积至内弯中面，使主流轴向速度 $U_y$ 在 $z = \pm 0.25\text{ m}$ 附近形成双高速核，均值 `1.184 m/s` 高于中平面 $z = 0$ 的 `1.118 m/s`。该 C 形轴向速度畸变特征与 Taylor 等人（1982）在 $R_c/D_h = 2.3$ 方形弯管实验中的观测相符。

### 网格加密敏感性与湍流模型局限

当前默认算例采用 `0.12 m` 背景单元尺度，总网格数为 `11,969` 单元，方形截面核心区跨越约 `8` 至 `9` 格，且四面管壁尚未生长近壁棱柱边界层。在 $Re = 8.0 \times 10^4$ 下，按光滑管经验摩阻系数估算摩擦速度 $u_\tau \approx 0.058\text{ m/s}$，首层近壁单元中心距壁约 `0.03 m` 至 `0.06 m`，对应 $y^+ \approx 116$ 至 `232`。虽然该范围落在壁面函数对数律区间内，但端壁边界层与壁面剪切应力在粗糙截面网格上解析不足，截面内的数值耗散同时削弱了涡核能量与壁面摩阻积分，是造成全程总压损失系数 $K_L = 0.1575$ 低于计入直管摩阻估计区间 `0.25` 至 `0.32` 的主要原因。

不同物理观测量对网格加密的敏感程度存在明显分层。由核心流线曲率主导的最大径向压差系数 $\Delta C_p$（`0.9912`）近似服从无黏离心平衡，对网格加密的敏感度较低；而依赖壁面剪切积分与边界层低动量流体抽吸强度的全程总压损失系数 $K_L$、出口动能修正系数 $\alpha_{\text{out}}$（`1.1089`）以及近端壁二次速度峰值比（弯道出口 `21.92%`、下游出口 `13.76%`）则对截面网格密度与近壁层解析度高度敏感。

在 Grasshopper 中开展网格独立性检验时，应保持几何轨迹、边界条件及采样截面坐标不变，在 `BF Auto Mesh` 中逐级缩小 `cell_size_`（例如由 `0.12 m` 加密至 `0.08 m` 与 `0.05 m`），并通过 `BF SnappyHexMesh Settings` 开启近壁棱柱边界层使壁面首层稳定落在 $30 \le y^+ \le 100$，同步追踪 $\Delta C_p$、$K_L$、$\alpha_{\text{out}}$ 与二次速度峰值的渐近收敛趋势。此外，标准 $k\text{-}\varepsilon$ 模型的各向同性涡黏假设对强流线曲率与内弯逆压分离的响应偏弱，也无法复现直方管四角处的普朗特第二类二次角涡；如需进一步提升弯道内壁边界层与总压损失预测精度，可在网格加密后切换至 `KOmegaSST` 或雷诺应力模型进行对照。

## 参考文献

- Taylor, A. M. K. P., Whitelaw, J. H., & Yianneskis, M. (1982). *Curved Ducts With Strong Secondary Motion: Velocity Measurements of Developing Laminar and Turbulent Flow*. Journal of Fluids Engineering, 104(3), 350–359. DOI: [`10.1115/1.3241850`](https://doi.org/10.1115/1.3241850).
- Dean, W. R. (1927). *Note on the Motion of Fluid in a Curved Pipe*. The London, Edinburgh, and Dublin Philosophical Magazine and Journal of Science, 4(20), 208–223. DOI: [`10.1080/14786440708564324`](https://doi.org/10.1080/14786440708564324).
- Idelchik, I. E. (2007). *Handbook of Hydraulic Resistance* (4th ed.). Begell House.

## 相关页面

- [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md)
- [二维后向台阶流动](Case-Classic-01-Backward-Step.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

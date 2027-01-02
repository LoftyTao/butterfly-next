# IEA Annex 20 槽口贴顶射流房间

空气自西墙顶部紧贴天花板的窄缝水平射入房间，在柯恩达效应低压吸附作用下贴附顶棚向右扩展并不断卷吸周围室内空气。气流撞击对侧东墙后转为下冲贴壁流，一部分经东墙底部排风口排出，其余沿地板折返送风侧，围成贯通全室的大尺度顺时针主回流。核验此类混合通风构型时，需同时检验顶棚贴壁射流的核心速度衰减、半厚度展宽以及近地人员活动区的回流强度。

Grasshopper 案例 [`02_annex20_slot.gh`](../examples/grasshopper/classics/02_annex20_slot.gh) 复现 Nielsen（1990）定义的 IEA Annex 20 等温二维房间基准构型。画布在完成槽口二级局部加密与稳态 RANS 求解后，沿距送风墙一倍和两倍房间高度的两条基准垂线提取流向速度剖面，分别评估上部贴顶射流与下部回流区的预测精度。

同类室内射流与通风案例见 [机械通风混合室稳态求解](Case-Carbonfly-01b-Mech-Vent-Steady.md) 与 [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md)。

## 1. 物理问题与控制方程

### 计算域与槽口几何

遵循 Nielsen（1990）的 IEA Annex 20 二维基准几何规范，房间纵剖面长 $L = 9.0\text{ m}$、高 $H = 3.0\text{ m}$，长高比满足 $L/H = 3.0$。原三维实验风洞室宽为 $3.0\text{ m}$，基准规范抽取中平面二维流动特征；本算例在三维有限体积框架下沿展向取薄片厚度 $W = 0.2\text{ m}$，计算域覆盖 $x \in [0, 9.0]\text{ m}$、$y \in [0, 0.2]\text{ m}$ 与 $z \in [0, 3.0]\text{ m}$，并在前后侧面 $y = 0$ 与 $y = 0.2\text{ m}$ 施加对称边界条件以抑制展向二次流动。

西墙顶部紧贴天花板开设窄缝送风口 `inlet`，槽口高度 $h_0 = 0.168\text{ m}$，满足 $h_0 / H = 0.056$，对应 $z \in [2.832, 3.0]\text{ m}$。东墙底部紧贴地面开设排风口 `outlet`，开口高度 $t = 0.48\text{ m}$，满足 $t / H = 0.16$，对应 $z \in [0, 0.48]\text{ m}$。西墙下段 $z \in [0, 2.832]\text{ m}$、东墙上段 $z \in [0.48, 3.0]\text{ m}$ 以及天花板与地板构成四片无滑移不透风围护壁面。

![IEA Annex 20 房间 XZ 纵剖面尺寸与边界拓扑示意图](assets/classic-02-annex20-slot/geom_profile_xz.svg)

### 雷诺数、控制方程与入口湍流闭合

送风狭缝给定沿 $+X$ 方向的均匀送风速度 $U_0 = 0.455\text{ m/s}$。工质取常物性等温不可压缩空气，Butterfly 默认运动黏度为 $\nu = 1.5 \times 10^{-5}\text{ m}^2/\text{s}$。以送风槽口高度 $h_0$ 与送风风速 $U_0$ 定义的入口雷诺数如下。

$$Re_0 = \frac{U_0 h_0}{\nu} = \frac{0.455 \times 0.168}{1.5 \times 10^{-5}} = 5096$$

Nielsen（1990）规范取常温空气运动黏度约 $1.53 \times 10^{-5}\text{ m}^2/\text{s}$，对应基准槽口雷诺数 $Re_0 = 5000$。本算例取值与之偏差低于 `2%`，同样处于充分发展的湍流贴壁射流区。

等温稳态不可压缩流场满足雷诺平均连续性与动量方程。基于 Boussinesq 涡黏假设，雷诺应力张量表示为 $-\overline{\mathbf{u}' \otimes \mathbf{u}'} = 2\nu_t \mathbf{S} - \frac{2}{3} k \mathbf{I}$，其中应变率张量 $\mathbf{S} = \frac{1}{2}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right)$，各向同性法向应力项 $\frac{2}{3} k \mathbf{I}$ 并入有效运动压力 $p$（单位 $\text{m}^2/\text{s}^2$）。在如下控制方程中，对流项 $(\mathbf{u}\cdot\nabla)\mathbf{u}$、运动压力梯度项 $-\nabla p$ 与有效黏性扩散项量纲均统一为 $\text{m}/\text{s}^2$，运动黏度 $\nu$ 与湍流涡黏度 $\nu_t$ 量纲均为 $\text{m}^2/\text{s}$。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nabla \cdot \left[(\nu + \nu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right)\right]$$

案例选用 Menter（1994）的 $k\text{-}\omega$ SST 双方程湍流模型封闭涡黏度，通过剪切应力输运限幅关系 $\nu_t = a_1 k / \max(a_1 \omega, S F_2)$ 抑制逆压梯度区的涡黏度高估，并借由混合函数 $F_1$ 在近壁区采用对壁面剪切敏感的 $k\text{-}\omega$ 形式、在核心回流区过渡为对自由来流不敏感的 $k\text{-}\varepsilon$ 形式。固壁面施加无滑移条件 $\mathbf{u} = \mathbf{0}$，并分别配置 `kqRWallFunction`、`omegaWallFunction` 与 `nutkWallFunction` 衔接近壁黏性底层与对数律层；排风口 `outlet` 施加零参考运动静压 $p = 0$，对速度与湍流量采用 `inletOutlet` 回流截断边界。

在 `BF Inlet` 保持默认入口湍流参数（湍流强度 $I = 0.05$、混合长度 $l = 0.10\text{ m}$、常数 $C_\mu = 0.09$）时，算例写出器按如下量纲自洽关系计算入口湍动能 $k_{\text{in}}$、耗散率 $\varepsilon_{\text{in}}$ 与比耗散率 $\omega_{\text{in}}$。

$$k_{\text{in}} = \frac{3}{2}(U_0 I)^2 = 1.5 \times (0.455 \times 0.05)^2 \approx 7.76 \times 10^{-4}\text{ m}^2/\text{s}^2$$

$$\varepsilon_{\text{in}} = \frac{C_\mu^{3/4} k_{\text{in}}^{3/2}}{l} \approx 3.55 \times 10^{-5}\text{ m}^2/\text{s}^3, \qquad \omega_{\text{in}} = \frac{\sqrt{k_{\text{in}}}}{C_\mu^{1/4} l} = \frac{\varepsilon_{\text{in}}}{C_\mu k_{\text{in}}} \approx 0.509\text{ s}^{-1}$$

上述三者满足 $[k_{\text{in}}] = \text{m}^2/\text{s}^2$、$[\varepsilon_{\text{in}}] = \text{m}^2/\text{s}^3$、$[\omega_{\text{in}}] = \text{s}^{-1}$ 且 $[k_{\text{in}}/\omega_{\text{in}}] = \text{m}^2/\text{s}$ 的严格量纲自洽；启用 `KOmegaSST` 时分别将 $k_{\text{in}}$ 与 $\omega_{\text{in}}$ 写入 `0/k` 与 `0/omega` 入口固定值（切换为 $k\text{-}\varepsilon$ 类模型时则将 $\varepsilon_{\text{in}}$ 写入 `0/epsilon`）。作为对照，Nielsen（1990）规范推荐取入口湍流度 $I = 0.04$ 与槽口尺度 $l_0 = h_0 / 10 = 0.0168\text{ m}$，对应 $k_0 = 4.97 \times 10^{-4}\text{ m}^2/\text{s}^2$、$\varepsilon_0 = k_0^{3/2} / l_0 \approx 6.59 \times 10^{-4}\text{ m}^2/\text{s}^3$。相比基准处的小尺度设定，当前画布采用的默认混合长度 $l = 0.10\text{ m}$ 赋予入口更大的初始涡黏比 $\nu_{t,\text{in}}/\nu \approx 102$，这是判读下游射流展宽与近地回流偏差时需留意的上游条件差异。

## 2. 在 Grasshopper 中搭建水密房间与局部加密槽口

在米制单位的 Rhino 8 文档中打开 [`02_annex20_slot.gh`](../examples/grasshopper/classics/02_annex20_slot.gh) 后，全部网格与求解开关默认处于关闭状态。画布几何阶段全部采用原生 Grasshopper 组件生成包围盒与八块无重叠平面边界面，再交由 `BF Room` 与 `BF Face` 赋予物理边界与局部细化层级。

### 构建背景域包围盒与四面无滑移壁面

![背景域包围盒与四面无滑移壁面 Grasshopper 局部画布](assets/classic-02-annex20-slot/gh_snippet_01_room_walls.png)

如上图上方支路所示，原生 `Domain Box` 接收三个区间面板 `0 To 9.0`、`0 To 0.2` 与 `0 To 3.0`，生成贴合房间外廓的闭合长方体 `Domain Envelope`。长方体连入 `BF Room` 的 `_geo` 端口，`_name_` 面板设为 `annex20_env`。

> [!NOTE]
> 本案例中 `BF Room` 仅作为下游 `BF Auto Mesh` 的外廓尺寸参考源，用于推导背景块网格范围。该组件不接入 `BF Model` 的 `rooms_` 端口，以免与手动拆分的八块无重叠边界面发生几何重合。

下方支路构建四块不透风无滑移壁面。以地板 `Floor` 为例，面板 `0,0,0` 接入 `XY Plane` 的原点 `O`。`Rectangle` 以 `0 To 9.0` 与 `0 To 0.2` 分别接入 `X` 与 `Y` 端口生成矩形线框，再经 `Boundary Surfaces` 转化为平面曲面。

位于 $z = 3.0\text{ m}$ 的天花板 `Ceiling` 采用相同方式构造。西墙下段 `West Lower` 位于 $x = 0, z \in [0, 2.832]\text{ m}$，东墙上段 `East Upper` 位于 $x = 9.0, z \in [0.48, 3.0]\text{ m}$，均由 `YZ Plane` 生成。四块壁面汇入原生 `Merge` 组件 `Wall Geos` 后连入 `BF Face` 的 `_geo` 端口。`_name_` 设为 `wall`，`_bc_` 留空以采用默认无滑移条件 `WallBC(no_slip=True)`，按输入顺序派生 `wall_0` 至 `wall_3` 四个补丁。

### 配置前后对称面与两级加密送回风槽口

![前后对称面与加密送回风槽口 Grasshopper 局部画布](assets/classic-02-annex20-slot/gh_snippet_02_slots_and_symmetry.png)

另外三条平行支路分别构建前后对称面、顶槽送风口与下侧回风口，并与四面墙体一同汇入右侧 `Merge` 组件 `All Faces`。

第二条支路将位于 $y = 0$ 与 $y = 0.2\text{ m}$ 的两块 `9.0 m` 乘 `3.0 m` 的 `XZ Plane` 平面合并为 `Symmetry Geos`，接入 `BF Face` 的 `_geo` 端口并命名 `symmetry`。左侧面板 `symmetry` 连入 `BF Boundary Condition` 的 `_bc_type_` 端口，输出对称边界对象 `bc` 接入 `_bc_` 端口，生成 `symmetry_0` 与 `symmetry_1` 两个对称面补丁。

第三条支路将西墙顶部窄缝 `Inlet Slot` 接入 `BF Face` 的 `_geo` 端口并命名 `inlet`，其位置覆盖 $x = 0, y \in [0, 0.2]\text{ m}, z \in [2.832, 3.0]\text{ m}$。面板 `0.455` 经原生 `Unit X` 转换为矢量 `(0.455, 0, 0)`，连入 `BF Inlet` 的 `_velocity` 端口并把输出 `bc` 接入 `_bc_`。

送风槽高度 `0.168 m` 仅略大于背景网格尺寸 `0.12 m`。若不加局部细化，槽口高度方向仅能剖分为 1 至 2 层单元，难以分辨初始剪切层。因此该支路在 `_refine_min_` 与 `_refine_max_` 两个端口同时填入 `2`，指示贴体网格器执行两级八叉树细化，将槽口处单元边长收缩至约 `0.03 m`。

第四条支路构建东墙底部回风口 `Outlet Slot`，位置覆盖 $x = 9.0, y \in [0, 0.2]\text{ m}, z \in [0, 0.48]\text{ m}$。`_name_` 设为 `outlet`，`_bc_` 接入默认零参考静压的 `BF Outlet` 输出 `bc`。`_refine_min_` 与 `_refine_max_` 同样设为 `2`，用于分辨回风口附近的流动转折与压力恢复。

### 三维轴测边界着色核查

将八个水密面片连入 `BF Visualize by BC` 可在三维视口按边界类型核对闭合性。下图为 Ladybug Tools 无头管线导出的轴测边界着色图。图中隐藏了前侧 $y = 0$ 对称面并仅保留外轮廓线框。左上角为蓝色窄缝送风口，右下角为红色下侧回风口，其余四块暖褐色面为无滑移壁面，后侧浅灰色面为对称背板。

![IEA Annex 20 房间边界条件轴测 Ladybug Tools 可视化图](assets/classic-02-annex20-slot/geom_bc_iso.svg)

## 3. 自动贴体网格设置与模型组装

### 自动网格参数与模型装配

![自动网格设置与模型组装 Grasshopper 局部画布](assets/classic-02-annex20-slot/gh_snippet_03_mesh_and_model.png)

画布左侧的 `BF Auto Mesh` 负责背景块网格尺寸计算与贴体保留点配置。其 `_domain` 端口接收第一阶段 `BF Room` 输出的房间包围盒 `Mesh Envelope`，`cell_size_` 端口接入面板 `0.12`。组件在房间外廓四周各扩展两层 `0.12 m` 背景单元，覆盖 `(-0.24, -0.24, -0.24)` 至 `(9.24, 0.44, 3.24)`，网格分段为 `79` 乘 `6` 乘 `30`。

下方由三个面板 `4.5`、`0.1` 与 `1.5` 经原生 `Construct Point` 构造房间几何中心 `Fluid Point (4.5, 0.1, 1.5)`。该点接入 `loc_in_mesh_` 端口，用于在贴体裁剪后保留房间内部流体区域并剔除外围冗余背景单元。

右侧的 `BF Model` 将几何与网格设置打包。`faces_` 端口接入扁平化后的 `All Faces`，共 8 个水密 `BF Face` 对象。`mesh_settings_` 端口接收 `BF Auto Mesh` 输出的贴体网格配置，`_study_type_` 设为 `indoor`，`_name_` 设为 `02_annex20_slot`。

### 计算网格形态与质量检验

生成网格后，通过 ParaView 无头渲染在展向中面 $y = 0.1\text{ m}$ 作 XZ 纵剖切面，采用平行投影 `Surface With Edges` 模式检查网格形态。室内核心区保持规整的 `0.12 m` 正交六面体网格，四周壁面特征边附近形成一级过渡细化层，左上角送风槽与右下角回风口表面过渡至二级细化层。

![全房间 XZ 纵剖计算网格 ParaView 无头渲染图](assets/classic-02-annex20-slot/mesh_full.png)

放大观察覆盖 $x \in [0, 2.2]\text{ m}, z \in [2.0, 3.0]\text{ m}$ 的西墙顶槽区域。`0.12 m` 背景单元经由 `0.06 m` 一级过渡层细化为贴近 `inlet` 槽口的 `0.03 m` 二级单元。整个 `0.168 m` 槽口高度上分布 6 层单元。

![西墙顶槽送风口局部二级加密网格 ParaView 无头渲染图](assets/classic-02-annex20-slot/mesh_zoom.png)

网格质量统计与八个边界补丁面数如下两表所示。全部拓扑与几何检验零失败通过，八个物理补丁完整保留。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `9,969` |
| 六面体单元数 | `9,520` |
| 多面体过渡单元数 | `449` |
| 总面数 | `34,699` |
| 总顶点数 | `15,084` |
| 最大非正交角 | `33.072°` |
| 平均非正交角 | `7.491°` |
| 最大扭曲度 | `0.9879` |
| 最大长宽比 | `2.6751` |
| 最小单元体积 | `7.9451e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 物理角色 | 补丁类型 | 面数 |
| :--- | :---: | :---: | :---: |
| `wall_0` | 地板 | `wall` | `622` |
| `wall_1` | 天花板 | `wall` | `622` |
| `wall_2` | 西墙下段 | `wall` | `202` |
| `wall_3` | 东墙上段 | `wall` | `176` |
| `symmetry_0` | 前对称面 | `symmetry` | `3,222` |
| `symmetry_1` | 后对称面 | `symmetry` | `3,222` |
| `inlet` | 顶槽送风口 | `patch` | `36` |
| `outlet` | 下侧回风口 | `patch` | `102` |

送风口 `inlet` 面积 `0.0336 m²` 分配了 `36` 个网格面，沿高度与宽度各 6 层。回风口 `outlet` 面积 `0.096 m²` 分配了 `102` 个网格面。Grasshopper 画布可接入 `BF Check Mesh` 组件核查上述指标。

## 4. 湍流配方配置与稳态求解

### 求解配方设置

![湍流模型与室内气流求解配方 Grasshopper 局部画布](assets/classic-02-annex20-slot/gh_snippet_04_sst_solve.png)

求解阶段由 `BF Turbulence Model` 与 `BF Indoor Airflow Recipe` 两个组件驱动。左侧面板 `KOmegaSST` 连入 `BF Turbulence Model` 的 `_model_` 端口，其余壁面函数与系数保持默认。输出经 `turbulence` 端口连入 `BF Indoor Airflow Recipe` 的 `turbulence_` 端口。

在 `BF Indoor Airflow Recipe` 中，`_buoyant_` 接入默认关闭的布尔开关 `Buoyant`，使求解器工作在等温不可压缩稳态模式并调用 `incompressibleFluid` SIMPLE 算法。

将 `BF Model` 接入 `model_`，把 `Iterations` 滑块接入 `_end_time_`。滑块范围为 `50` 至 `2000`，默认上限为 `2000` 步。`Write Only` 与 `Run CFD` 初始均关闭。

### 残差收敛、通量守恒与归档数据对应关系

在当前画布的 `9,969` 单元网格与逐面对称边界配置下，`BF Indoor Airflow Recipe` 对速度、压力与湍流量统一施加 `1e-4` 的初始残差判据。默认迭代上限设为 `2000` 步时，求解器在第 `1755` 步达到全部方程的收敛判据，此时压力初始残差降至 `9.92e-5`。为便于剖析室内封闭回流算例中制约收敛的压力修正环节，下表残差记录、本节通量积分以及下文第五节与第六节所呈现的切片图件和基准垂线剖面，均统一对应同一网格与边界条件下的第 `1000` 步归档算例快照。

| 物理量 | 第 5 步初始残差 | 第 1000 步初始残差 | 第 1000 步最终残差 |
| :--- | :---: | :---: | :---: |
| 流向速度 $U_x$ | `6.02e-02` | `3.17e-05` | `9.06e-07` |
| 展向速度 $U_y$ | `1.92e-01` | `6.36e-05` | `1.35e-06` |
| 竖向速度 $U_z$ | `1.62e-01` | `9.34e-05` | `2.14e-06` |
| 运动压力 $p$ | `5.29e-01` | `9.76e-04` | `3.04e-05` |
| 湍动能 $k$ | `1.74e-01` | `1.09e-04` | `5.07e-06` |
| 比耗散率 $\omega$ | `7.71e-02` | `2.97e-05` | `1.16e-06` |

从表中可见，第 `1000` 步时三个速度分量与 $\omega$ 的初始残差均已低于 `1e-4`，湍动能 $k$ 处于 `1.09e-04`，而运动压力 $p$ 的初始残差为 `9.76e-04`（同一步线性求解终态残差为 `3.04e-05`），压力方程成为驱动后续迭代至第 `1755` 步的控制环节。对画布执行完整 `2000` 步上限复算后，可在相同的两条基准垂线坐标上对比第 `1000` 步归档剖面与第 `1755` 步停机剖面的峰值和换向高度差异。

对第 `1000` 步归档流场执行边界面通量积分检验，送风口 `inlet` 体积流量为 `0.01528800 m³/s`，与理论值 $U_0 h_0 W = 0.455 \times 0.168 \times 0.2 = 0.01528800\text{ m}^3/\text{s}$ 吻合。回风口 `outlet` 体积流量为 `0.01528785 m³/s`，质量流量守恒相对误差为 `0.0010%`，全局连续性误差为 `-2.45e-08`。近送风口截面 $x = 0.015\text{ m}$ 平均运动静压为 `0.013464 m²/s²`，相对出口压降约 `0.0135 m²/s²`，折合静压约 `0.016 Pa`。

## 5. 房间中面采样与速度显示

### 中面探针云构建

![解耦后置采样与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/classic-02-annex20-slot/gh_snippet_05_post_and_preview.png)

后处理采样与求解过程解耦，修改切片位置、网格密度或配色方案无需重新求解。

画布由原点 `0,0.1,0` 的 `XZ Plane` 配合 `Rectangle`、`Boundary Surfaces` 与 `Mesh Surface` 构造 `Probe Mesh`。矩形域为 `0 To 9.0` 与 `0 To 3.0`，分段设为 `U = 90` 与 `V = 30`，共生成 `2,700` 个 `0.1 m` 乘 `0.1 m` 的单元，位于 $y = 0.1\text{ m}$。

采样网格接入 `BF Post Probe Grid` 的 `_geo` 端口，`_name_` 设为 `probe_grid`，`_fields_` 通过多行面板指定 `U` 与 `p`。组件在 `2,700` 个网格面心生成探针云 `probe_cloud`。

### 后置提取与色标预览

`BF Run PostProcess` 从 `BF Indoor Airflow Recipe` 的 `solution` 端口接收算例上下文并接入 `_case_dir`，从 `BF Post Probe Grid` 接收 `probe_cloud` 接入 `samplers_`。将 `Run Post` 布尔开关切为 `True` 后，组件默认针对最新写盘步独立执行采样并输出 `result_json`（本文归档图件与剖面对应第 `1000` 步快照，沿当前画布复算至第 `1755` 步停机时则自动读取第 `1755` 步结果）。

`BF Load Probe Result` 的 `_probe_result` 接收 `result_json`。值列表 `Field` 提供 `U` 与 `p` 选项连入 `_field_` 端口。面板 `1` 接入 `color_mode_` 启用连续顶点插值平滑着色。该端口共提供四种显示模式，分别为 `0` 逐单元分块着色、`1` 共享顶点反距离加权连续着色、`2` 保留精确面心值的连续着色以及 `3` 邻域加权滤波平滑预览。

色标支路由面板 `0` 驱动 `LB Color Range`，索引 `0` 对应 Ladybug Tools 默认原生彩虹色带（自深蓝经青黄过渡至深红），经 `LB Legend Parameters` 输出 `leg_par` 接入 `legend_par_` 端口。`vis_set` 送入 `LB Preview VisualizationSet` 在 Rhino 视口渲染，全部 `2,700` 个面心探针有效率达 100%。

## 6. 两条垂线上的送风射流与近地回流

### 贴顶射流与主回流涡结构

以下三张流场切片图采用与画布一致的 `LB Color Range` 索引 `0`、连续 3D 外置图例与 `color_mode_ = 1` 连续着色模式，经 Ladybug Tools 无头导出。切片呈现展向中面 $y = 0.1\text{ m}$ 处的速度幅值、流向速度分量与运动学压力分布。切片最大展向分速度为 `0.00133 m/s`，约为主流送风风速的 `0.29%`，表明对称面边界维持了准二维平面流动。

![速度幅值流场切片 Ladybug Tools 可视化图](assets/classic-02-annex20-slot/field_U.svg)

![流向速度分量流场切片 Ladybug Tools 可视化图](assets/classic-02-annex20-slot/field_Ux.svg)

![运动学压力流场切片 Ladybug Tools 可视化图](assets/classic-02-annex20-slot/field_p.svg)

空气以 `0.455 m/s` 从西墙顶槽水平射出后，射流下侧自由剪切层持续卷吸房间静止空气，而上侧受不透风天花板阻隔无法从上方补气。这种非对称卷吸在射流核心与顶棚之间建立指向天花板的横向静压差，使射流在柯恩达效应低压吸附作用下紧贴天花板向右输运。采样网格最高速度 `0.4492 m/s` 位于送风口近邻 `(0.05, 2.95) m`。沿程动量交换使射流厚度线性增宽，射流核心最大速度则随输运距离逐步衰减，呈现二维湍流贴壁射流典型的近 $x^{-1/2}$ 衰减趋势。

抵达东墙后，贴顶射流动能受垂直墙面阻挡转化为驻点静压，在 `(8.95, 2.35) m` 附近形成全场最高静压 `0.031169 m²/s²`，迫使射流向下偏转形成沿东墙下冲的贴壁气流。下冲气流抵达东墙底部后在次级高压区发生分流，一部分进入零参考压排风口 `outlet` 并快速降压排出，其余气流沿地板向左折返形成贯通人员活动区的负向回流层，中面切片网格上最负流向速度为 `-0.1877 m/s`。该回流在西墙附近抬升并重新被顶棚射流下缘卷吸，围成覆盖全室的大尺度顺时针主回流涡。

经流函数 $\psi(x, z) = \int_0^z U_x \thinspace dz$ 积分定位，顺时针主回流涡心位于 $(x_c, z_c) = (6.05\text{ m}, 1.35\text{ m})$，对应无量纲坐标 $x/H = 2.02$、$z/H = 0.45$。该处速度接近零（$U_x = -0.0017\text{ m/s}$、$U_z = 0.0001\text{ m/s}$），表现为向东墙偏置的非对称主涡，其位置与运动学压力切片中的低压槽核心（全场最低静压 `0.004444 m²/s²`，位于 `(6.05, 1.45) m`）高度吻合。流向速度图左下角的正向浅绿区对应西墙与地板交角处的小尺度弱二次反向角涡。

### IEA Annex 20 基准垂线定量核对

针对上述第 `1000` 步归档流场，在 $x = 3.0\text{ m}$（$x/H = 1$）与 $x = 6.0\text{ m}$（$x/H = 2$）两条基准检验垂线上布置 `120` 点精细垂向探针。提取量包括贴顶射流无量纲峰值速度 $U_{\max}/U_0$、距天花板测量的射流半厚度 $\delta_{0.5}/H$、流向速度换向高度 $z_0/H$ 以及底部人员活动区最大回流比 $\vert U_{rm} \vert / U_0$，与 Nielsen（1990）特征范围对照如下。

| 检验截面与特征指标 | 第 1000 步归档值 | 文献基准范围 |
| :--- | :---: | :---: |
| $x/H = 1$ 贴顶射流峰值 $U_{\max}/U_0$ | `0.7645` | `0.75` 至 `0.82` |
| $x/H = 1$ 射流半厚度 $\delta_{0.5}/H$ | `0.0979` | 约 `0.09` 至 `0.11` |
| $x/H = 1$ 速度换向高度 $z_0/H$ | `0.5297` | 约 `0.50` 至 `0.55` |
| $x/H = 1$ 底部回流比 $\vert U_{rm} \vert / U_0$ | `0.1918` | 约 `0.18` 至 `0.25` |
| $x/H = 2$ 贴顶射流峰值 $U_{\max}/U_0$ | `0.6409` | `0.55` 至 `0.65` |
| $x/H = 2$ 射流半厚度 $\delta_{0.5}/H$ | `0.1912` | 约 `0.17` 至 `0.21` |
| $x/H = 2$ 底部回流比 $\vert U_{rm} \vert / U_0$ | `0.4083` | `0.25` 至 `0.35` |
| 主回流涡心无量纲位置 $(x_c/H, z_c/H)$ | `(2.02, 0.45)` | 东偏中下区 |
| 进出口质量流量相对误差 | `0.0010%` | 趋近于零 |

沿 $x/H = 1$ 与 $x/H = 2$ 两条垂线自顶棚向下考察 $U_x / U_0$，上部贴壁射流正峰由 `0.7645` 衰减至 `0.6409`，射流半厚度 $\delta_{0.5}$ 由 `0.2936 m` 增宽至 `0.5737 m`。两截面间距 `3.0 m`，对应射流半厚度平均增长率 $\mathrm{d}\delta_{0.5}/\mathrm{d}x = (0.5737 - 0.2936) / 3.0 \approx 0.093$，与二维湍流贴壁射流经典展宽率 `0.07` 至 `0.10` 一致，上部射流峰值、展宽与换向高度均落在 Nielsen（1990）参考区间内。

沿 $x/H = 2$ 垂线继续向下，在地板上方 $z = 0.055\text{ m}$ 处读出反向速度峰值，其幅值与送风速度之比为 `0.4083`，高于参考范围 `0.25` 至 `0.35`（若仅查看合速度幅值则无法区分流向正负）。该局部偏高主要源于三项可追踪的数值与建模差异，分别是归档剖面取自压力初始残差尚处 `9.76e-04` 的第 `1000` 步而非第 `1755` 步收敛停机态、`9,969` 单元基础网格在地板与顶棚处未生长棱柱边界层以及 `BF Inlet` 默认混合长度 $l = 0.10\text{ m}$ 相对基准 $l_0 = 0.0168\text{ m}$ 引入了更高的入口涡黏度。开展进一步定量校核时，宜先基于画布第 `1755` 步收敛解在同一垂线坐标复读回流峰值，再依次对齐入口湍流尺度并加密地板与顶棚近壁网格。

> [!NOTE]
> 本算例的计算模型与网格假设包含三项边界说明。第一，默认网格总数 `9,969` 单元在槽口执行了二级加密，但四面固壁尚未添加近壁棱柱边界层，也未执行系统网格独立性加密。第二，算例按等温不可压缩流场建模，与 IEA Annex 20 等温基准一致。第三，贴体切割后前后对称面单元法向存在微小起伏，底层因此选用逐面法向处理的通用 `symmetry` 补丁类型。

关于室内剪切分离与回流再附着的基础流动对比，可参阅 [二维后向台阶流动](Case-Classic-01-Backward-Step.md)。引入热源与浮力效应的室内混合对流算例见 [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md)。

## 参考文献

- Nielsen, P. V. (1990). *Specification of a Two-Dimensional Test Case* (IEA Annex 20 Technical Report, Energy Conservation in Buildings and Community Systems). Department of Building Technology and Structural Engineering, Aalborg University, ISSN 0902-7513 R9040.
- Menter, F. R. (1994). *Two-Equation Eddy-Viscosity Turbulence Models for Engineering Applications*. AIAA Journal, 32(8), 1598–1605. DOI [`10.2514/3.12149`](https://doi.org/10.2514/3.12149).

## 相关页面

- [二维后向台阶流动](Case-Classic-01-Backward-Step.md)
- [天窗中庭混合对流](Case-Classic-06-Roof-Lantern.md)
- [机械通风混合室稳态求解](Case-Carbonfly-01b-Mech-Vent-Steady.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 天窗中庭混合对流

冷空气从中庭西侧低位风口水平送入，先沿热地板前进，随后在东墙附近上升，最后从屋顶天窗排出。低位入口给定了速度，地板加热又使空气获得浮力。要区分这两种作用，可以沿射流路径看速度转向，再用送排风温差估算空气带走的热量。

在 Grasshopper 案例 [`06_roof_lantern.gh`](../examples/grasshopper/classics/06_roof_lantern.gh) 中，`BF Indoor Airflow Recipe` 同时处理入口动量与浮力。由于进风速度固定，本例适合研究给定风量下的排热路径。若要预测自然通风量，还需让开口流量随压差变化。

相关纯自然对流与强制等温送风基准见 [封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md) 与 [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md)，建筑热环境耦合案例见 [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)。

## 1. 物理问题与控制方程

### 计算域几何与热力边界

计算域为宽 $L = 12.0\text{ m}$、主中庭高 $H = 4.0\text{ m}$ 且顶部中央凸起屋顶天窗的倒 T 型空间。主中庭覆盖 $x \in [0, 12.0]\text{ m}$ 与 $z \in [0, 4.0]\text{ m}$。屋顶天窗位于 $x \in [4.0, 8.0]\text{ m}$ 与 $z \in [4.0, 6.5]\text{ m}$，宽 $L _ {\text{lan}} = 4.0\text{ m}$、高 $H _ {\text{lan}} = 2.5\text{ m}$，总高度 $H _ {\text{tot}} = 6.5\text{ m}$。模型沿 $Y$ 方向取薄片厚度 $W = 0.4\text{ m}$，前后四片 $XZ$ 平面施加对称边界，理论流体体积为 $23.2\text{ m}^3$。

![天窗中庭 XZ 纵剖几何尺寸与边界拓扑示意图](assets/classic-06-roof-lantern/geom_profile_xz.svg)

整片中庭地板 $z = 0$ 维持恒定壁温 $T_w = 30.0\ ^\circ\text{C} = 303.15\text{ K}$。其余八片主中庭与天窗围护墙体设为绝热无滑移壁面。西墙底部 $x = 0, z \in [0, 0.6]\text{ m}$ 开设低位进风口 `inlet`，中心高度 $z _ {\text{in}} = 0.3\text{ m}$，以均匀水平风速 $U_0 = 0.5\text{ m/s}$ 送入 $T_0 = 20.0\ ^\circ\text{C} = 293.15\text{ K}$ 新风。

天窗东侧上部 $x = 8.0\text{ m}, z \in [5.2, 6.0]\text{ m}$ 开设高位排风口 `outlet`，中心高度 $z _ {\text{out}} = 5.6\text{ m}$，施加零表压参考边界，对应静态参考大气压 $p _ {\text{ref}} = 101325\text{ Pa}$。进排风口中心高差为 $\Delta z = z _ {\text{out}} - z _ {\text{in}} = 5.3\text{ m}$。

### 阿基米德数与浮力控制方程

取参考温度 $T_0 = 293.15\text{ K}$ 下热膨胀系数 $\beta = 1 / T_0 = 3.411 \times 10^{-3}\text{ K}^{-1}$、特征温差 $\Delta T = T_w - T_0 = 10.0\text{ K}$ 与重力加速度 $g = 9.81\text{ m/s}^2$。空气动力黏度 $\mu = 1.8 \times 10^{-5}\text{ Pa}\cdot\text{s}$，参考密度 $\rho_0 = 1.2043\text{ kg/m}^3$。按进风槽高度 $h _ {\text{in}} = 0.6\text{ m}$、主中庭高度 $H = 4.0\text{ m}$ 与高低开口高差 $\Delta z = 5.3\text{ m}$ 计算阿基米德数与入口雷诺数如下。

$$Re_{\text{in}} = \frac{\rho_0 U_0 h_{\text{in}}}{\mu} = \frac{1.2043 \times 0.5 \times 0.6}{1.8 \times 10^{-5}} \approx 2.01 \times 10^4$$

$$Ar_h = \frac{g \beta \Delta T h_{\text{in}}}{U_0^2} = 0.803, \qquad Ar_H = \frac{g \beta \Delta T H}{U_0^2} = 5.354, \qquad Ar_{\Delta z} = \frac{g \beta \Delta T \Delta z}{U_0^2} = 7.094$$

在进风口局部尺度 $Ar_h = 0.803 \sim O(1)$，水平射流动量与热浮力处于同一量级，冷空气沿地面向中庭深处推进。在主中庭高度与天窗高差尺度 $Ar_H = 5.354$、 $Ar _ {\Delta z} = 7.094$ 均大于 1，竖向输运与天窗排风由浮力占优。

求解器调用 OpenFOAM Foundation v13 稳态可压缩浮力流体模块 `fluid`，状态方程为 `incompressiblePerfectGas`，即 $\rho = p _ {\text{ref}} / (R _ {\text{air}} T)$，其中 $c_p = 1005\text{ J/(kg}\cdot\text{K)}$、 $Pr = 0.71$。引入去除静水压头后的修正压力 $p _ {\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$，并结合 Realizable $k\text{-}\varepsilon$ 湍流闭合求解以下方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u} \mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[(\mu + \mu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot \left[\left(\frac{\mu}{Pr} + \frac{\mu_t}{Pr_t}\right)\nabla h\right]$$

能量方程中湍流普朗特数默认取 $Pr_t = 0.85$，与近壁湍流热扩散率壁面函数 `compressible::alphatWallFunction` 中的默认参数保持一致。动量方程中的 $-(\mathbf{g} \cdot \mathbf{x})\nabla \rho$ 项直接将地板加热引起的密度梯度转化为竖向浮升力，不依赖小温差 Boussinesq 线性化假设。

## 2. 在 Grasshopper 中搭建水密天窗中庭与边界

在米制单位的 Rhino 8 文档中打开 [`06_roof_lantern.gh`](../examples/grasshopper/classics/06_roof_lantern.gh) 后，全部网格、求解与后处理开关默认关闭。画布通过原生 `XY Plane`、`YZ Plane`、`XZ Plane`、`Rectangle` 与 `Boundary Surfaces` 逐片构造 15 块无重叠平面曲面，避免双长方体布尔拼接在 $z = 4.0\text{ m}$ 交界处产生内部隔面或重影。

### 构建 30 °C 热地板与八片绝热围护墙体

![热地板与八片绝热围护墙体参数化构建 Grasshopper 局部画布](assets/classic-06-roof-lantern/gh_snippet_01_atrium_floor_walls.png)

上方支路将原点面板 `0,0,0` 接入 `XY Plane` 的 `O` 端口，配合 `0 To 12.0` 与 `0 To 0.4` 经 `Rectangle` 与 `Boundary Surfaces` 生成热地板 `Warm Floor`。

曲面送入 `BF Face` 的 `_geo` 端口并命名 `floor`。滑块 `Floor Temp (C)` 默认值 `30.0`、范围 `22.0` 至 `45.0`，接入 `BF Wall` 的 `temperature_c_` 端口，输出 `Warm Floor BC` 连入 `_bc_` 端口。

下方支路按相同原生构面方式生成八片绝热墙体，经 `Merge` 组件 `Atrium Walls` 汇入 `BF Face` 的 `_geo` 端口并命名 `atrium_wall`。`_bc_` 留空以采用默认绝热无滑移条件，自动派生 `atrium_wall_0` 至 `atrium_wall_7`。各壁面空间区间如下表所示。

| 控件名称 | 所在平面 | 覆盖区间 |
| :--- | :---: | :---: |
| `Roof West` | $z = 4.0\text{ m}$ | $x \in [0, 4.0]\text{ m}$ |
| `Roof East` | $z = 4.0\text{ m}$ | $x \in [8.0, 12.0]\text{ m}$ |
| `Lantern Roof` | $z = 6.5\text{ m}$ | $x \in [4.0, 8.0]\text{ m}$ |
| `West Upper` | $x = 0$ | $z \in [0.6, 4.0]\text{ m}$ |
| `East Wall` | $x = 12.0\text{ m}$ | $z \in [0, 4.0]\text{ m}$ |
| `Lantern West` | $x = 4.0\text{ m}$ | $z \in [4.0, 6.5]\text{ m}$ |
| `Lantern East Low` | $x = 8.0\text{ m}$ | $z \in [4.0, 5.2]\text{ m}$ |
| `Lantern East Top` | $x = 8.0\text{ m}$ | $z \in [6.0, 6.5]\text{ m}$ |

### 配置前后对称面与局部加密进排风口

![前后对称面与局部加密进排风口绑定 Grasshopper 局部画布](assets/classic-06-roof-lantern/gh_snippet_02_openings_and_symmetry.png)

三条平行支路绑定对称面、进风口与排风口，并与 `Floor Face` 和 `Wall Faces` 一同汇入右侧 `Merge` 组件 `All Faces`。

顶部支路将主中庭前后两侧 $12.0 \times 4.0\text{ m}$ 与天窗前后两侧 $4.0 \times 2.5\text{ m}$ 共四片 `XZ Plane` 平面合并为 `Symmetry Geos (4)`，位于 $y = 0$ 与 $y = 0.4\text{ m}$。曲面接入 `BF Face` 并命名 `symmetry`。面板 `symmetry` 接入 `BF Boundary Condition` 的 `_bc_type_` 端口，输出 `bc` 连入 `_bc_`，生成 `symmetry_0` 至 `symmetry_3`。

中间支路将西墙底部的 `Low Inlet` 平面接入 `BF Face` 并命名 `inlet`，范围覆盖 $x = 0, y \in [0, 0.4], z \in [0, 0.6]\text{ m}$。面板 `0.5` 经 `Unit X` 转为矢量 `(0.5, 0, 0)` 连入 `BF Inlet` 的 `_velocity` 端口，面板 `20.0` 连入 `_temperature_c_` 端口，输出 `bc` 接入 `_bc_`。

> [!NOTE]
> `0.6 m` 高的进风口在 `0.25 m` 背景网格上仅跨越两层单元。因此进风口与排风口支路均在 `_refine_min_` 与 `_refine_max_` 端口填入 `1` 与 `2` 以启用局部加密。

底部支路将天窗东侧 `Lantern Outlet` 平面命名为 `outlet`，范围覆盖 $x = 8.0, y \in [0, 0.4], z \in [5.2, 6.0]\text{ m}$。`_bc_` 接入默认零表压与防回流保护的 `BF Outlet` 输出 `bc`，`_refine_min_` 与 `_refine_max_` 同样填入 `1` 与 `2`。

### 三维轴测边界着色核查

`All Faces` 汇总的 15 片表面接入 `BF Visualize by BC` 可按边界类型核查闭合性。下图为 Ladybug Tools 无头管线导出的西南轴测图，隐藏前侧 $y = 0$ 两片对称面并以紫色线框勾勒前缘。图中呈现底面橙色 `30.0 °C` 热地板、西侧底层蓝色进风口、天窗东侧高位红色排风口与八片浅灰绝热墙体。

![天窗中庭边界条件三维轴测 Ladybug Tools 可视化图](assets/classic-06-roof-lantern/geom_bc_iso.svg)

## 3. 自动贴体网格设置与模型组装

### 自动网格参数与模型装配

![包围盒、自动贴体网格配置与 BF Model 组装 Grasshopper 局部画布](assets/classic-06-roof-lantern/gh_snippet_03_mesh_and_model.png)

画布左侧以原生 `Domain Box` 配合区间面板 `0 To 12.0`、`0 To 0.4` 与 `0 To 6.5` 建立外包络盒 `Domain Envelope`。体量接入 `BF Room` 的 `_geo` 端口并命名 `atrium_env`，生成参考包络 `Mesh Envelope`。该 `BF Room` 仅接入 `BF Auto Mesh` 的 `_domain` 端口，不接入右侧 `BF Model` 的 `rooms_` 端口，以避免与 15 片手工边界面重叠。

`BF Auto Mesh` 的 `cell_size_` 端口接入面板 `0.25`。组件在各方向外扩两层背景网格裕量，覆盖 `(-0.5, -0.5, -0.5)` 至 `(12.5, 0.9, 7.0)`，分段数为 `52` 乘 `6` 乘 `30`。下方 `Construct Point` 构造主中庭核心点 `Fluid Point (6.0, 0.2, 2.0)` 接入 `loc_in_mesh_` 端口，用于保留倒 T 型内部流体区域并剔除天窗左右两侧屋顶外部单元。

右侧 `BF Model` 接收拉平后的 `All Faces` 与 `mesh_settings`，将 `_study_type_` 设为 `indoor`、`_name_` 设为 `06_roof_lantern`，生成标准标识 `bf_06_roof_lantern`。

### 计算网格形态与质量检验

经 ParaView 无头渲染在 $y = 0.18\text{ m}$ 处作 $XZ$ 纵剖切面，采用平行投影 `Surface With Edges` 模式。核心流体区保持整齐的 `0.25 m` 正交六面体单元，壁面与直角特征边过渡至 `0.125 m` 一级细化层，底端进风口与天窗高位排风口周边进一步过渡至局部细化单元。天窗两侧屋顶外部背景单元被完整裁除。

![天窗中庭全计算域 XZ 纵剖网格 ParaView 无头渲染图](assets/classic-06-roof-lantern/mesh_full.png)

放大观察覆盖 $x \in [3.8, 8.6]\text{ m}, z \in [3.55, 6.6]\text{ m}$ 的天窗竖井与高位排风口周边。主中庭屋顶与天窗交接的内凹拐角网格过渡连续，东壁排风口 `outlet` 高度 $z \in [5.2, 6.0]\text{ m}$ 上分布多层细化单元。

![屋顶天窗与高位排风口局部加密网格 ParaView 无头渲染图](assets/classic-06-roof-lantern/mesh_zoom.png)

`BF Check Mesh` 核验结果显示 `Mesh OK`，15 个边界补丁保持单一连通，统计如下两表。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `6,434` |
| 六面体单元数 | `6,152` |
| 多面体过渡单元数 | `282` |
| 总面数 | `22,256` |
| 总顶点数 | `9,611` |
| 最大非正交角 | `27.596°` |
| 平均非正交角 | `7.682°` |
| 最大扭曲度 | `0.8085` |
| 最大长宽比 | `2.1251` |
| 最小单元体积 | `5.3335e-04 m³` |
| 标准检查失败数 | `0` |

| 补丁名称 | 物理角色 | 补丁类型 | 面数 |
| :--- | :---: | :---: | :---: |
| `floor` | 热地板 | `wall` | `380` |
| `atrium_wall_0` | 西屋顶 | `wall` | `126` |
| `atrium_wall_1` | 东屋顶 | `wall` | `126` |
| `atrium_wall_2` | 天窗顶板 | `wall` | `124` |
| `atrium_wall_3` | 西墙上段 | `wall` | `106` |
| `atrium_wall_4` | 东墙全高 | `wall` | `124` |
| `atrium_wall_5` | 天窗西壁 | `wall` | `78` |
| `atrium_wall_6` | 天窗东壁下段 | `wall` | `40` |
| `atrium_wall_7` | 天窗东壁上段 | `wall` | `14` |
| `symmetry_0` 与 `symmetry_1` | 主中庭前后 | `symmetry` | 各 `1,493` |
| `symmetry_2` 与 `symmetry_3` | 天窗前后 | `symmetry` | 各 `428` |
| `inlet` | 低位进风口 | `patch` | `18` |
| `outlet` | 天窗高位排风口 | `patch` | `24` |

## 4. Realizable k-epsilon 浮力配方与稳态求解

### 浮力配方配置

![RealizableKE 湍流闭合与开启热压浮力的室内气流配方 Grasshopper 局部画布](assets/classic-06-roof-lantern/gh_snippet_04_buoyant_solve.png)

面板 `RealizableKE` 接入 `BF Turbulence Model` 的 `_model_` 端口，选用 Shih 等人（1995）提出的可实现 $k\text{-}\varepsilon$ 湍流模型，输出 `turbulence` 连入 `BF Indoor Airflow Recipe` 的 `turbulence_` 端口。

顶部 `Buoyant` 布尔开关设为 `True` 并接入 `_buoyant_` 端口，配方切换至底层 `fluid` 求解器、`incompressiblePerfectGas` 状态方程、稳态 PIMPLE 耦合与修正压力 $p _ {\text{rgh}}$。

默认参考室内气温 `_ref_temp_c_` 为 `20.0 °C` 即 `293.15 K`。与完全封闭且无进排风的 [封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md) 选用冷热壁中值 `25.0 °C` 不同，本算例为持续引入 `20.0 °C` 室外冷新风的开放通风空间，以室外环境参考温度初始化全场可使室内初始密度与入口来流密度 $\rho_0 = 1.2043\text{ kg/m}^3$ 保持一致，避免入口边界处出现非物理初始浮力阶跃。滑块 `Iterations` 当前设为 `3500`，接入 `_end_time_` 端口。`model_` 接收上游 `BF Model`，`Write Only` 与 `Run CFD` 默认关闭。

### 迭代记录、质量收支与显热排出

打开 `Run CFD` 后，求解器依次建网、检查网格并进行浮力耦合迭代。稳态配方关闭动量预测器，松弛因子取 `p_rgh = 0.7`、`U = 0.3`、`h = 0.3`，湍流输运方程 `k` 与 `epsilon` 取 `0.7`。较小的速度和焓松弛因子限制了每轮温度变化经密度与浮力反馈给速度场的幅度。当前画布在第 2940 步达到 `1e-4` 判据，修正压力、焓、湍动能和耗散率初始残差分别为 `9.99e-5`、`7.58e-5`、`6.27e-5` 和 `3.47e-5`。关闭动量预测器时，速度随压力校正更新，日志没有独立的速度线性求解残差。

下表及后文的排热量与切片沿用 800 步短算。该步的全局连续性误差已低至 `2.88e-9`，同一采样面上的平均速度在第 800 步与第 2940 步仍分别为 `0.1594 m/s` 和 `0.1451 m/s`。使用这些排热量时应同时说明取样步。

| 物理量 | 第 5 步初始残差 | 第 800 步初始残差 | 第 800 步最终残差 |
| :--- | :---: | :---: | :---: |
| 显焓 $h$ | `7.78e-02` | `1.32e-03` | `4.41e-05` |
| 修正压力 $p _ {\text{rgh}}$ | `1.22e-01` | `4.27e-04` | `3.78e-06` |
| 湍动能 $k$ | `1.30e-01` | `4.34e-04` | `3.72e-05` |
| 湍流耗散率 $\varepsilon$ | `4.13e-02` | `5.09e-04` | `3.95e-05` |

第 800 步进出口积分结果显示，入口 `inlet` 质量流量为 `0.16306735 kg/s`，天窗出口 `outlet` 质量流量为 `0.16306743 kg/s`，守恒相对误差为 `0.000048%`。入口温度恒为 `20.000 °C`，密度 `1.2043 kg/m³`。出口面积加权平均温度为 `20.466 °C`，净温升 `+0.466 K`，密度降至 `1.2024 kg/m³`。

面积平均使每平方米出口具有相同权重。计算排热功率时，速度较大的区域在同一时间内排出更多空气，应按质量流率加权。天窗排风温度按这种方法得到 `20.458 °C`，比面积平均值低 `0.008 K`。以入口温度为基准，

$$\dot Q=\dot m c_p(T_{\mathrm{out}}-T_{\mathrm{in}})\approx0.163067\times1005\times0.458\ \mathrm W\approx75\ \mathrm W.$$

按原始数据计算为 `75.02 W`。地板补丁平均对流热流密度约为 `13.44 W/m²`，平均对流换热系数约为 `1.39 W/(m² K)`。全域体积平均气温为 `20.282 °C`，低于排风温度。直接用全域均温代替排风温度，会低估天窗带走的显热。

## 5. 中庭与天窗的纵剖面采样

![XZ 纵剖面规则探针采样与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/classic-06-roof-lantern/gh_snippet_05_post_and_preview.png)

### 规则探针网格与域外留空

上方行由原点面板 `0,0.2,0` 接入 `XZ Plane`，驱动 `Rectangle` 按 `0 To 12.0` 与 `0 To 6.5` 覆盖倒 T 型外包络。矩形经 `Boundary Surfaces` 转换后由 `Mesh Surface` 按 `U = 60` 与 `V = 32` 剖分为 `1,920` 个单元，尺寸 `0.20 m` 乘 `0.203 m`。该分段比例与中庭包络 `12.0 m` 乘 `6.5 m` 的长高比相匹配，生成的约 `0.2 m` 近似正方形采样步长略细于 `0.25 m` 背景计算网格，可在 `0.6 m` 进风口与 `0.8 m` 排风口高度方向布置 `3` 至 `4` 层采样点以清晰捕捉贴地冷射流与天窗上升热羽流。

网格接入 `BF Post Probe Grid` 的 `_geo` 端口，`_name_` 设为 `probe_grid`，多行面板 `U`、`T` 与 `p_rgh` 接入 `_fields_`，在展向中面 $y = 0.2\text{ m}$ 生成 `probe_cloud`。落于 $z > 4.0\text{ m}$ 且 $x \notin [4.0, 8.0]\text{ m}$ 域外的 `480` 个面心在后置提取时自动按原索引置空，倒 T 型内部 `1,440` 个流体点位有效率达 `100%`。

### 提取与视口预览

上游 `solution` 输出接入 `BF Run PostProcess` 的 `_case_dir` 端口，`probe_cloud` 接入 `samplers_` 端口，将 `Run Post` 切为 `True` 后输出 `result_json`。

下方链条将 `result_json` 接入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U`、`T` 与 `p_rgh` 切换项连入 `_field_`，面板 `1` 接入 `color_mode_` 启用连续平滑着色。该端口支持四种显示模式，分别为 `0` 逐单元分块着色、`1` 共享顶点反距离加权连续着色、`2` 保留精确面心值的连续着色以及 `3` 邻域加权滤波平滑预览。面板 `0` 经 `LB Color Range`（索引 `0` 对应默认原生彩虹色带）与 `LB Legend Parameters` 连入 `legend_par_`，输出 `VisualizationSet` 至 `LB Preview VisualizationSet`。

## 6. 从低位进风口到天窗的气流路径

以下三张 $XZ$ 纵剖流场云图采用与 Grasshopper 画布一致的 `LB Color Range` 索引 `0`、默认外置 3D 连续图例与 `color_mode_ = 1` 连续着色设置，经 Ladybug Tools 无头管线导出。天窗外侧屋顶上方的 `480` 个域外置空探针自动留白。

温度切片单位为摄氏度 $T\ (^\circ\text{C})$。修正压力切片以出口参考大气压 $p _ {\text{ref}} = 101325\text{ Pa}$ 为零点呈现相对修正压力 $\Delta p _ {\text{rgh}} = p _ {\text{rgh}} - 101325\text{ Pa}$。全切片最大展向分速度为 $|U_y| _ {\max} = 0.00106\text{ m/s}$，约为入口风速的 `0.21%`，前后对称面维持准二维剖面流动。

![天窗中庭温度场切片 Ladybug Tools 可视化图](assets/classic-06-roof-lantern/field_T.svg)

![天窗中庭速度幅值切片 Ladybug Tools 可视化图](assets/classic-06-roof-lantern/field_U.svg)

![天窗中庭相对修正压力切片 Ladybug Tools 可视化图](assets/classic-06-roof-lantern/field_p_rgh.svg)

### 贴地冷射流、东墙上升热羽流与天窗拔风路径

冷新风以 `0.50 m/s`、`20.00 °C` 从西墙底部进风口水平射入，在 $Ar_h = 0.803$ 动量主导下贴附 `30.0 °C` 热地板向东推进。入口近邻最大流向速度 $U _ {x,\max} = 0.4964\text{ m/s}$，地板近壁层 $z < 0.3\text{ m}$ 水平平均流速保持 `0.399 m/s`。冷射流沿程吸热，温度由入口近邻 `20.42 °C` 升至东墙底角 `(11.70, 0.10) m` 处的探针最高温 `22.265 °C`。

贴地射流抵达 $x = 12.0\text{ m}$ 东墙后向上偏折，叠加浮升力形成沿东墙上升的热羽流，在 `(11.90, 2.13) m` 处达最高上升速度 $U _ {z,\max} = 0.3652\text{ m/s}$。羽流撞击东侧屋顶 $z = 4.0\text{ m}$ 后左转回扫至中央天窗，绕过东南天窗内凹拐角 `(8.0, 4.0) m` 时加速。全场最高合速度 $|\mathbf{u}| _ {\max} = 0.4965\text{ m/s}$ 位于 `(7.50, 3.96) m`，最大负向水平速度 $U _ {x,\min} = -0.4674\text{ m/s}$。

温暖羽流沿天窗竖井右半侧上升，天窗内最大上升速度 $U_z = 0.333\text{ m/s}$，并向右拐出天窗东侧高位排风口，出口补丁平均流速矢量为 `(0.354, 0.000, -0.061) m/s`。中庭西半部中上区及天窗左上角处于弱回流低速区，构成逆时针室内环流。

### 垂向温度分层与分区热流特征

下表汇总五个代表性功能区的温度与风速统计结果。

| 空间功能分区 | 有效探针数 | 平均温度 (°C) | 温度区间 (°C) | 平均风速 (m/s) | 峰值风速 (m/s) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 地板近壁层 $z < 0.3\text{ m}$ | `60` | `21.341` | `20.423` 至 `22.265` | `0.399` | `0.460` |
| 人员活动区 $z \le 1.8\text{ m}$ | `540` | `20.309` | `20.001` 至 `22.265` | `0.230` | `0.496` |
| 主中庭上区 $1.8 < z \le 4.0\text{ m}$ | `660` | `20.296` | `20.068` 至 `20.824` | `0.120` | `0.496` |
| 屋顶天窗竖井 $4.0 < z \le 6.5\text{ m}$ | `240` | `20.355` | `20.107` 至 `20.799` | `0.110` | `0.456` |
| 天窗排风近区 $x \ge 7.5\text{ m}$ | `12` | `20.463` | `20.334` 至 `20.592` | `0.273` | `0.369` |

去除贴近热地板的单层热边界层 $z = 0.102\text{ m}$ 后，从 $z = 0.91\text{ m}$ 水平均值 `20.154 °C` 向上呈现平滑正向分层。 $z = 2.13\text{ m}$ 处为 `20.215 °C`， $z = 3.76\text{ m}$ 处为 `20.403 °C`，天窗喉部 $z = 4.16\text{ m}$ 处达峰值 `20.446 °C`，最终经均温 `20.466 °C` 的高位排风口排热。

### 修正压力与进出口压差

切片中的 $p_{\mathrm{rgh}}$ 已扣除静水压头。它与由速度计算的动压 $\rho U^2/2$ 含义不同。前者可以在同一参考值下比较各处压力，后者只取决于密度与速度大小。图上最高点与最低点的差值也不同于进出口之间的压差。

贴地冷射流撞击东墙底角时，在 `(11.90, 0.30) m` 处形成全场最高驻点修正压力 `+0.2682 Pa`。东墙上升羽流冲击东侧屋顶拐角处形成次级正压区。气流绕过东南天窗内凹拐角急转向上时，在 `(7.50, 4.57) m` 处形成最低修正压力 `-0.0465 Pa`，全场跨度 `0.3147 Pa`。关键守恒与热力学指标汇总如下表。

| 核验指标 | 计算结果 | 物理特征说明 |
| :--- | :---: | :--- |
| 入口与出口质量流量 | `0.163067 kg/s` | 质量守恒相对误差 `0.000048%` |
| 排风净温升 $\Delta T _ {\text{out}}$ | `+0.458 K` | 入口 `20.000 °C` 升至出口 `20.458 °C` |
| 中庭净显热排热功率 $\dot{Q}$ | `75.02 W` | 地板平均对流热流约 `13.44 W/m²` |
| 入口至出口修正压差 $\Delta p _ {\text{rgh,in}}$ | `+0.1994 Pa` | 与动压头 `0.151 Pa` 及热压同量级 |
| 天窗外侧域外置空探针数 | `480 / 1,920` | 位于屋顶外虚空区且索引零错位 |

> [!NOTE]
> 本算例的计算假设与局限包含四项。第一，薄展向厚度 $W = 0.4\text{ m}$ 配合 `cell_size_ = 0.25 m` 自动裁剪时展向仅两层单元。前后对称面采用通用 `symmetry` 补丁以避免阶梯面报错，网格边界覆盖 $y \in [-0.033, 0.433]\text{ m}$，总体积 `27.06 m³` 大于几何名义值 `23.2 m³`。第二，计算仅含对流传热与浮力效应，未开启表面间长波辐射换热。第三，`incompressiblePerfectGas` 模式下 $p _ {\text{rgh}}$ 围绕 `101325 Pa` 仅有约 `0.3 Pa` 起伏，需要至少 8 至 10 位输出有效数字以保留空间梯度。第四，进风口固定为 `0.5 m/s`，属于强制辅助混合对流设定。

## 参考文献

- Shih, T.-H., Liou, W. W., Shabbir, A., Yang, Z., & Zhu, J. (1995). *A New* $k\text{-}\epsilon$ *Eddy Viscosity Model for High Reynolds Number Turbulent Flows*. Computers & Fluids, 24(3), 227–238. DOI [`10.1016/0045-7930(94)00032-T`](https://doi.org/10.1016/0045-7930(94)00032-T).
- Linden, P. F. (1999). *The Fluid Mechanics of Natural Ventilation*. Annual Review of Fluid Mechanics, 31, 201–238. DOI [`10.1146/annurev.fluid.31.1.201`](https://doi.org/10.1146/annurev.fluid.31.1.201).

## 相关页面

- [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md)
- [封闭热方腔自然对流](Case-Classic-04-Heated-Cavity.md)
- [室内 Carbonfly 与 Honeybee Energy 耦合](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

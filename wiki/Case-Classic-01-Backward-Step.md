# 二维后向台阶流动

气流越过后向台阶后，通道高度突然翻倍。上方主流继续向前，台阶背后的近壁气流却向上游返回。要从切片上量出回流区的长度，关键是找到近壁流向速度从负值变回正值的位置。涡心、低压区和这处换向点通常分布在不同位置。

在 Grasshopper 案例 [`01_backward_step.gh`](../examples/grasshopper/classics/01_backward_step.gh) 中，先用台阶高度和台阶前缘位置建立测量坐标，再沿扩张段底面上方的两条水平线读速度。最后用压力恢复曲线检查回流区下游的变化。对弧形通道和弯管的比较见[弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md)与[三维方弯管](Case-Classic-03-Square-Elbow.md)。

## 1. 物理问题与控制方程

### 计算域几何与雷诺数

计算域为总长 $L = 24.0\text{ m}$、最大高度 $H = 2.0\text{ m}$ 的直角突扩通道。上游入口段覆盖 $x \in [0, 4.0]\text{ m}$ 与 $z \in [1.0, 2.0]\text{ m}$，入口高度 $h _ {\text{in}} = 1.0\text{ m}$。

在 $x = 4.0\text{ m}$ 处底面向下突降台阶高度 $h = 1.0\text{ m}$，扩张比 $ER = H / h _ {\text{in}} = 2.0$。下游扩张段覆盖 $x \in [4.0, 24.0]\text{ m}$ 与 $z \in [0, 2.0]\text{ m}$，长度达到 $20h$，为回流再附着与速度剖面重整提供发展距离。通道沿 $Y$ 方向取薄片厚度 $\Delta y = 0.2\text{ m}$，前后两侧面施加对称边界条件以模拟二维展向均匀流动。

工质为常物性、等温、不可压缩标准空气，运动黏度 $\nu = 1.5 \times 10^{-5}\text{ m}^2/\text{s}$。入口截面 $x = 0$ 给定沿 $+X$ 方向的均匀来流 $U_0 = 2.0\text{ m/s}$。以台阶高度 $h$ 定义的雷诺数如下。

$$Re_h = \frac{U_0 h}{\nu} = \frac{2.0 \times 1.0}{1.5 \times 10^{-5}} \approx 1.33 \times 10^5$$

### 稳态 RANS 与标准 k-epsilon 方程

流动处于充分发展的高雷诺数湍流区。画布采用稳态雷诺平均 Navier-Stokes 方程配合标准 $k\text{-}\varepsilon$ 两方程湍流闭合求解。式中 $p$ 为除以密度后的运动压力，单位 $\text{m}^2/\text{s}^2$， $\nu_t = C _ \mu k^2 / \varepsilon$ 为湍流涡黏度。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nabla \cdot \left[(\nu + \nu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right)\right]$$

湍动能 $k$ 与湍流耗散率 $\varepsilon$ 满足标准稳态输运方程。模型常数为 $C _ \mu = 0.09$、 $C _ {\varepsilon 1} = 1.44$、 $C _ {\varepsilon 2} = 1.92$、 $\sigma_k = 1.0$ 与 $\sigma _ \varepsilon = 1.3$。

$$\nabla \cdot (\mathbf{u} k) = \nabla \cdot \left[\left(\nu + \frac{\nu_t}{\sigma_k}\right)\nabla k\right] + P_k - \varepsilon$$

$$\nabla \cdot (\mathbf{u} \varepsilon) = \nabla \cdot \left[\left(\nu + \frac{\nu_t}{\sigma_\varepsilon}\right)\nabla \varepsilon\right] + C_{\varepsilon 1}\frac{\varepsilon}{k}P_k - C_{\varepsilon 2}\frac{\varepsilon^2}{k}$$

### 边界条件与特征无量纲量

入口截面默认采用 5% 湍流强度估算来流湍动能 $k _ {\text{in}} = \frac{3}{2}(U_0 I)^2 = 0.015\text{ m}^2/\text{s}^2$，并按标准混合长度公式 $\varepsilon _ {\text{in}} = C _ \mu^{3/4} k _ {\text{in}}^{3/2} / l$（其中 $C _ \mu = 0.09$、默认混合长度 $l = 0.10\text{ m}$）推算入口耗散率 $\varepsilon _ {\text{in}} = 3.02 \times 10^{-3}\text{ m}^2/\text{s}^3$。出口截面 $x = 24.0\text{ m}$ 施加零参考运动压力 $p = 0$，并启用入口出口混合压力控制以处理局部回流。

顶板、入口底面、竖直台阶壁面与扩张底面均施加无滑移条件 $\mathbf{u} = \mathbf{0}$ 与标准壁面函数。沿扩张底面近壁处，流向速度 $U_x$ 从负值首次转为正值的水平位置定义为再附着点 $x_r$，无量纲再附着长度记为 $x_r / h = (x _ {\text{reattach}} - 4.0) / h$。压力恢复系数以入口动压归一化为 $C_p = (p - p _ {\text{ref}}) / (\frac{1}{2}U_0^2)$。

## 2. 在 Grasshopper 中搭建水密台阶通道与边界

打开米制单位的 Rhino 8 文档并加载 [`01_backward_step.gh`](../examples/grasshopper/classics/01_backward_step.gh) 后，全部网格、求解与后处理开关默认处于关闭状态。案例通过原生 Grasshopper 平面矩形曲面逐面拼装水密台阶通道，避免布尔并集产生冗余共面或缝隙，同时使各物理壁面按功能归组。

### 通道平面拓扑与特征尺寸对照

下图经 Ladybug Tools 无头矢量管线呈现通道在 $XZ$ 纵剖面上的几何分区、四组物理边界归属、主要特征尺寸以及内部流体采样点 `Fluid Point (10.0, 0.1, 1.0)`。左侧浅灰阴影区域表示覆盖 $x \in [0, 4.0]\text{ m}$ 与 $z \in [0, 1.0]\text{ m}$ 的台阶实体块。蓝色加粗边为入口，红色加粗边为出口，深色边框对应四片无滑移壁面。

![后向台阶通道 XZ 纵剖几何与边界拓扑示意图](assets/classic-01-backward-step/geom_profile_xz.svg)

### 参数化构建四片无滑移壁面

![四片无滑移壁面参数化构建 Grasshopper 局部画布](assets/classic-01-backward-step/gh_snippet_01_step_geometry.png)

画布左上角设置四条平行的原生平面构面支路生成台阶通道的全部固壁。第一行将坐标面板 `0,0,2.0` 接入 `XY Plane` 的 `O` 端口，配合域面板 `0 To 24.0` 与 `0 To 0.2` 接入 `Rectangle` 的 `X` 与 `Y` 端口，经 `Boundary Surfaces` 生成全长顶板 `Ceiling`。

第二行在 `0,0,1.0` 处以同样方式构造宽 `4.0 m`、厚 `0.2 m` 的入口底板 `Inlet Floor`。第三行改用 `YZ Plane` 置于 `4.0,0,0.0`，以 `0 To 0.2` 和 `0 To 1.0` 生成高 $1.0\text{ m}$ 的竖直台阶立面 `Step Wall`。

第四行在 `4.0,0,0.0` 处通过 `XY Plane` 配合 `0 To 20.0` 与 `0 To 0.2` 构造扩张段底板 `Expansion Floor`。

四片曲面从 `S` 端口汇入原生 `Merge` 组件 `Wall Geos` 的 `D1` 至 `D4` 端口。输出连入 `BF Face` 的 `_geo` 端口，`_name_` 端口接入面板 `step_wall`。由于 `_bc_` 留空，`BF Face` 默认为四片曲面赋予无滑移壁面边界，并按顺序派生 `step_wall_0` 至 `step_wall_3` 四个唯一补丁标识。

### 绑定入口、出口与对称边界并汇总全部表面

![入口、出口与对称边界分配 Grasshopper 局部画布](assets/classic-01-backward-step/gh_snippet_02_boundaries.png)

其余三组边界沿用相同的 `Plane`、`Rectangle` 与 `Boundary Surfaces` 原生构面方式，分别接入独立的 `BF Face` 组件绑定物理条件。顶部支路构建位于 $x = 0, z \in [1.0, 2.0]$ 的入口面 `Inlet Face`。面板 `2.0` 经原生 `Unit X` 转为来流矢量 `(2.0, 0, 0)`，连入 `BF Inlet` 的 `_velocity` 端口。输出 `bc` 接至 `BF Face` 的 `_bc_` 端口并命名 `inlet`。

中间支路将位于 $x = 24.0, z \in [0, 2.0]$ 的出口面 `Outlet Face` 与默认零参考压的 `BF Outlet` 绑定，命名 `outlet`。

底部支路将前后两侧共四片 $XZ$ 平面汇入 `Symmetry Geos` 并送入 `BF Face`。这些平面分别对应入口段与扩张段在 $y = 0$ 与 $y = 0.2\text{ m}$ 处的盖板。面板 `symmetry` 接入 `BF Boundary Condition` 的 `_bc_type_` 端口，输出对称边界对象连至 `_bc_`，命名 `symmetry` 并派生 `symmetry_0` 至 `symmetry_3`。四组 `BF Face` 输出经最右侧 `Merge` 组件 `All Faces` 汇总为十片闭合表面。

`symmetry` 逐面处理法向，可用于贴体后存在轻微起伏的面。`SymmetryBC` 仍使用要求整个补丁共面的 `symmetryPlane`，适用于严格平面。

### 轴测边界着色核查

将组装后的表面接入 `BF Visualize by BC` 可在三维视口按边界类型核查几何闭合性与边界归属。下图为 Ladybug Tools 无头管线导出的东南轴测图。图中隐藏了前侧 $y = 0$ 的两片对称面并以紫色轮廓线勾勒前缘，展现左侧蓝色入口、右侧红色出口、四片无滑移壁面以及后侧对称背板的衔接关系。

![后向台阶几何与边界条件轴测 Ladybug Tools 可视化图](assets/classic-01-backward-step/geom_bc_iso.svg)

## 3. 自动背景网格、贴体裁剪与模型组装

### 自动网格参数与模型装配

![包围盒、自动网格配置与 BF Model 组装 Grasshopper 局部画布](assets/classic-01-backward-step/gh_snippet_03_mesh_and_model.png)

本案例采用背景笛卡尔块网格配合贴体特征加密的自动建网流程。如上图左侧所示，原生 `Domain Box` 构造覆盖整条通道外包络的长方体 `Domain Envelope`，三组域面板设为 `0 To 24.0`、`0 To 0.2` 与 `0.0 To 2.0`。该体量接入 `BF Room` 的 `_geo` 端口并命名 `step_duct_env`，形成仅提供外边界尺寸信息的网格参考包络 `Mesh Envelope`。

`BF Room` 的 `room` 端口接入 `BF Auto Mesh` 的 `_domain` 端口。组件在通道外侧各方向外扩两层背景网格裕量，覆盖 $[-0.3, 24.3] \times [-0.3, 0.5] \times [-0.3, 2.3]\text{ m}$。面板 `0.15` 接入 `cell_size_` 端口，设定基础单元尺度 `0.15 m`，对应背景网格划分 `(165, 6, 18)`。

> [!NOTE]
> 台阶通道呈非凸 L 形，包围盒几何中心可能靠近边界或落入固体区。画布通过 `Construct Point` 构造明确位于扩张段流体核心区的坐标点 `(10.0, 0.1, 1.0)` 并命名为 `Fluid Point`，接入 `loc_in_mesh_` 端口以保留内部流体网格并剔除台阶实体与外部背景单元。

右侧 `BF Model` 将拉平后的 `All Faces` 接入 `faces_` 端口，将 `BF Auto Mesh` 输出的 `mesh_settings` 接入 `mesh_settings_` 端口。两个文本面板分别将 `_study_type_` 设为 `indoor`、`_name_` 设为 `01_backward_step`。组件自动规范化标识为 OpenFOAM 兼容名称 `bf_01_backward_step`。

### 计算网格形态与质量核对

执行背景块生成、表面特征提取与贴体裁剪后，通过 ParaView 无头渲染在 $y = 0.05\text{ m}$ 纵剖面上切片检查网格。渲染采用 `Surface With Edges` 平行投影模式。所有壁面边缘与台阶直角特征线周围均自动施加一级加密，台阶拐角、入口顶底壁面与扩张底面近壁单元尺度由 `0.15 m` 加密至约 `0.075 m`。核心主流区保持规整的笛卡尔六面体单元。

![全通道 XZ 纵剖计算网格 ParaView 无头渲染图](assets/classic-01-backward-step/mesh_full.png)

![台阶拐角局部加密区 ParaView 无头渲染图](assets/classic-01-backward-step/mesh_zoom.png)

网格经 `BF Check Mesh` 核验几何与拓扑质量。十个边界补丁均保持单一连通，全部几何检查项零失败通过，统计如下两表所示。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `11,535` |
| 六面体单元数 | `10,734` |
| 多面体过渡单元数 | `801` |
| 总面数 | `41,604` |
| 总顶点数 | `19,049` |
| 最大非正交角 | `37.00°` |
| 平均非正交角 | `10.49°` |
| 最大扭曲度 | `3.7846` |
| 最大长宽比 | `6.4328` |
| 最小单元体积 | `5.8658e-05 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `step_wall_0` | `wall` | `964` |
| `step_wall_1` | `wall` | `109` |
| `step_wall_2` | `wall` | `26` |
| `step_wall_3` | `wall` | `804` |
| `symmetry_0` | `symmetry` | `720` |
| `symmetry_1` | `symmetry` | `4,565` |
| `symmetry_2` | `symmetry` | `617` |
| `symmetry_3` | `symmetry` | `3,634` |
| `inlet` | `patch` | `28` |
| `outlet` | `patch` | `56` |

## 4. 标准 k-epsilon 湍流闭合与稳态求解

### 求解配方与控制参数

![标准 k-epsilon 湍流模型与室内气流直接求解 Grasshopper 局部画布](assets/classic-01-backward-step/gh_snippet_04_rans_solve.png)

求解阶段由 `BF Turbulence Model` 与 `BF Indoor Airflow Recipe` 两个核心组件完成装配。如上图左侧所示，面板 `KEpsilon` 接入 `BF Turbulence Model` 的 `_model_` 端口，选用标准 $k\text{-}\varepsilon$ 两方程 RANS 闭合及默认标准壁面函数。输出 `turbulence` 对象连入右侧 `BF Indoor Airflow Recipe` 的 `turbulence_` 端口。

在 `BF Indoor Airflow Recipe` 上，顶部 `Buoyant` 布尔开关保持 `False` 接入 `_buoyant_` 端口，配方选用等温不可压缩稳态求解器 `incompressibleFluid` 及 SIMPLE 算法。滑块 `Iterations` 当前设为 `800`，可调范围 `50` 至 `2000`，接入 `_end_time_` 端口作为最大迭代上限。

[OpenFOAM 13 后向台阶教程](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/incompressibleFluid/pitzDailySteady/system/fvSolution)对压力使用 `1e-2`，对速度和湍流量使用 `1e-3`。本例的几何和网格与该教程有差别。修正对称边界后，第 291 步已满足该组条件，画布保留更严的 `1e-4` 并在第 407 步停机。

> [!NOTE]
> `BF Indoor Airflow Recipe` 默认将各物理量初始残差收敛阈值设为 $10^{-4}$，压力松弛因子取 `0.3`，速度与湍流量松弛因子取 `0.7`。在 SIMPLE 稳态压力速度解耦迭代中，压力修正场对分离回流区扰动更为敏感，对压力施加强欠松弛（`0.3`）可抑制迭代过冲与发散，而对动量与湍流输运方程采用相对温和的欠松弛（`0.7`）可在保障稳定的同时加快整体收敛。上游 `BF Model` 接入 `model_` 端口，底部由 `Write Only` 与 `Run CFD` 分别控制 `_write_` 与 `run_` 端口。

### 迭代收敛与质量守恒

保持 `_write_` 留空或设为 `True`，并将 `Run CFD` 设为 `True` 后，组件串联完成网格生成、质量检查与稳态迭代。整数 `1` 用于开启终端交互监控，整数 `2` 用于后台静默运行。

计算中各场初始残差从第 5 步起平稳单调下降，第 5 步残差为 $U_x = 9.40 \times 10^{-2}$、 $U_z = 1.22 \times 10^{-1}$、 $p = 5.54 \times 10^{-2}$、 $k = 1.82 \times 10^{-1}$、 $\varepsilon = 2.11 \times 10^{-1}$。于第 407 步全部初始残差低于 $10^{-4}$ 并自动停止写盘，总求解耗时约 16.8 秒。

终态初始残差为 $U_x = 8.30 \times 10^{-6}$、 $U_y = 4.49 \times 10^{-5}$、 $U_z = 2.91 \times 10^{-5}$、 $p = 9.75 \times 10^{-5}$、 $k = 5.29 \times 10^{-5}$、 $\varepsilon = 2.70 \times 10^{-5}$，全局连续性误差为 $-8.44 \times 10^{-8}$。对第 407 步进出口面通量进行三维积分，入口体积流量为 `0.3333334 m³/s`，出口体积流量为 `0.3333324 m³/s`，质量守恒相对误差为 `0.000315%`。

## 5. 台阶中面采样与速度矢量显示

### 构造中面探针网格

![解耦后置探针采样与 Ladybug Tools 可视化 Grasshopper 局部画布](assets/classic-01-backward-step/gh_snippet_05_post_and_preview.png)

后处理采样与求解过程完全解耦，变更切片密度、增减物理场或切换色标范围无需重算流场。画布以原点 `0,0.1,0` 构造位于通道展向中面的 `XZ Plane`。通过 `Rectangle` 配合 `0 To 24` 与 `0 To 2` 画出覆盖全长与全高的矩形。

矩形经 `Boundary Surfaces` 与 `Mesh Surface` 剖分为规则四边形网格。`Mesh Surface` 输入面板设为 `U = 120` 与 `V = 20`，共生成 2,400 个尺寸为 `0.2 m` 乘 `0.1 m` 的单元，输出 `Probe Mesh (120x20)`。该分辨率结合了台阶通道 `24.0 m` 乘 `2.0 m` 的狭长几何比例，在垂向保持 `0.1 m` 级间距（沿台阶高度划分 `10` 层）以清晰呈现剪切层与近壁回流速度梯度，同时在流向将总采样点数控制在轻量化范围内。

### 解耦提取与视口渲染

采样网格接入 `BF Post Probe Grid` 的 `_geo` 端口，面板 `probe_grid` 接入 `_name_`，多行面板 `U` 与 `p` 接入 `_fields_`，生成面心探针云 `probe_cloud`。落入左侧实体台阶区域的 200 个探针位于 $x \in [0, 4.0]\text{ m}$ 与 $z \in [0, 1.0]\text{ m}$ 范围内。后置提取时这些探针在对应索引位置自动留空，仅对通道内部 2,200 个有效流体单元赋值。

上游 `BF Indoor Airflow Recipe` 的 `solution` 输出接入 `BF Run PostProcess` 的 `_case_dir` 端口，`probe_cloud` 接入 `samplers_` 端口。将 `Run Post` 开关切为 `True` 后独立完成采样，从 `result_json` 端口输出结构化结果文件。

右侧可视化链条将 `result_json` 接入 `BF Load Probe Result` 的 `_probe_result` 端口。下拉值列表 `Field` 提供 `U` 与 `p` 选项接入 `_field_` 端口，面板 `1` 接入 `color_mode_` 启用连续平滑着色。该端口支持四种显示模式，分别为 `0` 逐单元分块着色、`1` 共享顶点反距离加权连续着色、`2` 保留精确面心值的连续着色以及 `3` 邻域加权滤波平滑预览。

色标支路由面板 `0` 接入 `LB Color Range` 的 `_index_` 端口，选用 Ladybug Tools 默认的原生彩虹色带（从深蓝经青黄过渡至深红），经 `LB Legend Parameters` 输出 `leg_par` 连入 `legend_par_` 端口。最终生成的 `VisualizationSet` 送入 `LB Preview VisualizationSet` 在 Rhino 视口呈现云图。

## 6. 再附位置与底面压力恢复

### 切片云图与主回流涡形态

以下三张 $XZ$ 纵剖流场云图采用与 Grasshopper 画布一致的 `LB Color Range` 索引 `0`、外置连续图例与 `color_mode_ = 1` 设置，经 Ladybug Tools 无头管线导出。左侧台阶实体对应的 200 个空白采样单元勾勒出突扩轮廓。除画布默认的合速度幅值 $|\mathbf{u}|$ 与运动压力 $p$ 外，本文补充由速度矢量场 $X$ 分量绘制的流向速度 $U_x$ 云图以标示负速回流区范围。

![速度幅值流场切片 Ladybug Tools 可视化图](assets/classic-01-backward-step/field_U.svg)

![流向速度 Ux 切片与回流区 Ladybug Tools 可视化图](assets/classic-01-backward-step/field_Ux.svg)

![运动压力流场切片 Ladybug Tools 可视化图](assets/classic-01-backward-step/field_p.svg)

在速度幅值与流向速度切片图中，均匀来流沿入口段推进并在 $x = 4.0\text{ m}$ 台阶上缘发生分离。高速主流射流沿通道上半区向下游扩展，剪切层在湍流掺混作用下逐步加厚并向底面偏折。台阶背风侧形成由深蓝色负值区标示的主回流涡。

在 $120 \times 20$ 探针网格上测得最大回流速度为 `U_x = -0.3895 m/s`，位于 $x = 5.7\text{ m}, z = 0.15\text{ m}$。沿 $x'/h = 2$ 精细垂向剖面测得最大回流速度达到 `-0.4312 m/s`，约 `-0.216 U_0`，位于 $z = 0.075\text{ m}$。该结果落在湍流后向台阶典型的 `20%` 至 `25%` 负速回流强度范围内。

### 再附着长度与压力恢复校验

壁面满足无滑移条件，壁面上的速度处处为零。再附位置可由壁面剪切应力换向确定。使用本例的速度探针时，可在底面上方取一条足够靠近壁面的线，用流向速度的过零点近似定位。

在 $z=0.025\ \mathrm m$ 处沿流向每隔 `0.05 m` 采样一次。取回流区末端相邻的两个点，满足 $U_{x,i}<0$、$U_{x,i+1}>0$，在两点之间做线性插值，

$$x_0=x_i-\frac{U_{x,i}}{U_{x,i+1}-U_{x,i}}(x_{i+1}-x_i),\qquad \frac{x_r}{h}=\frac{x_0-x_{\mathrm{step}}}{h}.$$

本例 $x_0=10.01\ \mathrm m$，台阶位于 $x_{\mathrm{step}}=4.0\ \mathrm m$，台阶高度 $h=1.0\ \mathrm m$，得到 $x_r/h=6.01$。将采样线抬到 `0.05 m`，读数变为 `5.89`。两者相差 `0.12`，反映近壁采样高度对这个估计值的影响。

Kim 等人（1978）在扩张比 `1.5` 下测得 $x_r/h\approx7.0\pm0.5$。Driver 与 Seegmiller（1985）在扩张比 `1.125`、$Re_h=3.75\times10^4$ 下测得约 `6.26`。本例扩张比为 `2.0`。这些实验可以帮助判断再附长度的量级。要计算同一工况下的预测误差，还需对齐扩张比、入口边界层与再附位置的判定方法。

下表汇总台阶下游 $x'/h = 2, 4, 6, 10, 15$ 五个代表性纵截面的垂向速度剖面极值与截面平均运动压力演化过程。数据记录了剪切层减速扩散、近壁回流衰减、 $x'/h = 6$ 处近壁流速归零再附着以及下游边界层恢复为正向槽道流的过程。

| 下游无量纲位置 $x'/h$ | 截面坐标 $x$ (m) | 最小流向速度 $U _ {x,\min}$ (m/s) | 最大流向速度 $U _ {x,\max}$ (m/s) | 截面平均运动压力 $p _ {\text{avg}}$ (m²/s²) |
| :---: | :---: | :---: | :---: | :---: |
| `2.0` | `6.0` | `-0.4312` | `+1.6901` | `-0.0421` |
| `4.0` | `8.0` | `-0.2180` | `+1.5366` | `+0.1810` |
| `6.0` | `10.0` | `-0.0004` | `+1.4020` | `+0.3348` |
| `10.0` | `14.0` | `+0.1232` | `+1.1378` | `+0.4601` |
| `15.0` | `19.0` | `+0.2039` | `+0.9088` | `+0.5070` |

在运动压力切片图中，高速射流脱离台阶上缘时在分离角附近形成低压槽。全切片最低压力为 `-0.3694 m²/s²`，底面近壁最低压力为 `-0.0987 m²/s²`，位于 $x = 5.15\text{ m}$。主流沿突扩截面减速并向底面再附着，动压逐步转化为静压并形成逆压梯度压力恢复区。

沿扩张底面近壁压力持续抬升，在 $x = 20.0\text{ m}$ 即 $x'/h = 16.0$ 处达到峰值 `+0.5106 m²/s²`。底面净压力恢复 $\Delta p _ {\text{rec}} = 0.6093\text{ m}^2/\text{s}^2$，对应压力恢复系数 $\Delta C_p = \Delta p _ {\text{rec}} / (\frac{1}{2}U_0^2) = 0.305$。对于扩张比 $ER = 2.0$ 的无黏理想 Borda-Carnot 突扩，理论极限压力恢复系数为 $C _ {p,\text{BC}} = \frac{2}{ER}(1 - \frac{1}{ER}) = 0.50$。受壁面剪切摩阻与剪切层湍流耗散影响，本算例数值低于该理想值。核心校验指标汇总如下。

| 校验指标 | 本算例计算值 | 文献与理论参照 |
| :--- | :---: | :---: |
| 再附着长度 $x_r / h$ | `6.01` | 标准 $k\text{-}\varepsilon$ 约 `5.2` 至 `6.0` |
| 回流区最大负向流速 $U _ {x,\min} / U_0$ | `-0.216` | 经典湍流回流约 `-0.20` 至 `-0.25` |
| 底面压力恢复系数 $\Delta C_p$ | `0.305` | 低于理想 Borda-Carnot 极限 `0.50` |
| 进出口三维流量相对误差 | `0.000315%` | 应趋近于零 |

> [!NOTE]
> 展向名义厚度为 `0.20 m`，用 `0.15 m` 背景网格裁剪后只有两层单元。前后 `symmetry` 面在中段略向外鼓，网格体积 `10.54 m³` 比几何体积 `8.80 m³` 大约 `19.8%`。出口前 $x=23$ 至 $24\ \mathrm m$ 的截面重新收窄，解读这一段的静压回落时应对照实际网格。进一步比较湍流模型之前，宜先减小展向几何偏差，并在相同的采样高度复核再附长度。

与本案例内部突扩分离机制相关的其他流动构型，包括钝体尾迹分离案例 [稳态方柱绕流](Case-Benchmark-03-Square-Post.md) 以及室内射流再附着案例 [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md)。

## 参考文献

- Kim, J., Kline, S. J., & Johnston, J. P. (1978). *Investigation of Separation and Reattachment of a Turbulent Shear Layer: Flow Over a Backward-Facing Step*. Report MD-37, Thermosciences Division, Department of Mechanical Engineering, Stanford University.
- Driver, D. M., & Seegmiller, H. L. (1985). *Features of a Reattaching Turbulent Shear Layer in Divergent Channel Flow*. AIAA Journal, 23(2), 163–171. DOI: [`10.2514/3.8890`](https://doi.org/10.2514/3.8890).

## 相关页面

- [稳态方柱绕流](Case-Benchmark-03-Square-Post.md)
- [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md)
- [IEA Annex 20 槽口送风](Case-Classic-02-Annex20-Slot.md)
- [三维 90 度方弯管二次流](Case-Classic-03-Square-Elbow.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

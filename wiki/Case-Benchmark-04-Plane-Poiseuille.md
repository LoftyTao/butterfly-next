# 平行板层流 Poiseuille 流动

两块平行板之间的充分发展层流有一个便于核对的特征。流体沿程不断损失压力，速度剖面却保持不变。沿流向的压力梯度恰好平衡壁面黏性剪切，因此可以从同一组输入独立计算速度、压降与涡量。

在 Grasshopper 案例 [`04_plane_poiseuille.gh`](../examples/grasshopper/benchmarks/04_plane_poiseuille.gh) 中，入口直接给定抛物线。先用平均速度确定抛物线系数，再沿通道比较中段和出口剖面。最后分别从边界通量和规则探针估计流量，考察取样方式会带来多大差别。

## 1. 物理问题与解析解推导

### 计算域与边界补丁

计算域为长 $L = 4.0\text{ m}$、高 $H = 0.4\text{ m}$ 的二维矩形直通道，覆盖 $x \in [0, 4.0]\text{ m}$ 与 $y \in [0, 0.4]\text{ m}$。流体取常物性、等温、不可压缩牛顿流体，运动黏度 $\nu = 1.0 \times 10^{-3}\text{ m}^2/\text{s}$。

> [!NOTE]
> 平面区域沿 $Z$ 向单层挤出厚度 $d_z = 0.01\text{ m}$，前后两面自动赋予 `empty` 边界以屏蔽展向梯度，整个计算域包含 `inlet`、`outlet`、`walls` 与 `frontAndBack` 四个边界补丁。

### 封闭解析解

在稳态充分发展平行流动中， $u_y = 0$ 且 $\partial u_x / \partial x = 0$，连续性方程自动满足。动量方程退化为压力梯度与黏性扩散项的常微分平衡方程，其中 $p$ 为运动压力，单位为 $\text{m}^2/\text{s}^2$。

$$\frac{\partial p}{\partial y} = 0, \qquad \nu \frac{d^2 u_x}{d y^2} = \frac{dp}{dx} = \text{const}$$

在上下固壁 $y = 0$ 与 $y = H$ 施加无滑移条件 $u_x(0) = u_x(H) = 0$，沿 $y$ 方向两次积分可得对称抛物线 $u_x(y) = 4U_{\max}\frac{y}{H}\left(1 - \frac{y}{H}\right)$。结合截面平均流速定义 $\bar{U} = \frac{1}{H}\int_0^H u_x(y)\thinspace dy = \frac{2}{3}U_{\max} = 0.2\text{ m/s}$（即 $U_{\max} = 1.5\bar{U}$），展开得到速度、峰值速度、压力梯度与通道总压降的解析表达式。

$$u_x(y) = 6\bar{U}\frac{y}{H}\left(1 - \frac{y}{H}\right) = \bar{U}\left(0 + \frac{6}{H}y - \frac{6}{H^2}y^2\right) = \bar{U}\left(15.0\thinspace y - 37.5\thinspace y^2\right) = 3.0\thinspace y - 7.5\thinspace y^2$$

$$U_{\max} = u_x\left(\frac{H}{2}\right) = \frac{3}{2}\bar{U} = 0.30\text{ m/s}$$

$$\frac{dp}{dx} = -\frac{12\nu\bar{U}}{H^2} = -\frac{12 \times 0.001 \times 0.2}{0.4^2} = -0.015\text{ m/s}^2, \qquad \Delta p = -\frac{dp}{dx}L = 0.060\text{ m}^2/\text{s}^2$$

出口截面 $x = L = 4.0\text{ m}$ 设定参考运动压力 $p(L) = 0$，因此沿程分布满足 $p(x) = 0.015\thinspace(4.0 - x)$，入口理论压力为 $0.060\text{ m}^2/\text{s}^2$。对速度场求旋度，展向涡量 $\omega_z$ 呈严格线性反对称分布，上下壁面处达到极值 $\mp 3.0\text{ s}^{-1}$，中线 $y = 0.2\text{ m}$ 处为零。

$$\omega_z(y) = \frac{\partial u_y}{\partial x} - \frac{\partial u_x}{\partial y} = -6\bar{U}\left(\frac{1}{H} - \frac{2y}{H^2}\right) = -3.0 + 15.0\thinspace y$$

按通道高度计算的雷诺数为 $Re_H = \bar{U}H/\nu = 80$，按水力直径 $D_h = 2H = 0.8\text{ m}$ 计算则为 $Re _ {D_h} = 160$，远低于转捩临界值。入口 $x = 0$ 直接施加充分发展抛物线剖面，理想状态下全通道各截面速度分布保持一致，理论单宽体积流量为 $Q = \bar{U}H = 0.080\text{ m}^2/\text{s}$。

## 2. 参数化通道几何与边界条件搭建

在米制单位 Rhino 8 环境中打开 [`04_plane_poiseuille.gh`](../examples/grasshopper/benchmarks/04_plane_poiseuille.gh) 后，全部写盘、求解与后处理开关默认关闭。本案例不依赖静态预存网格，全部几何由原生 Grasshopper 组件实时驱动，这一点与使用多块 O-Grid 拓扑的 [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md) 不同。

### 全原生矩形通道与四条边提取

![原生参数化矩形通道与边提取 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_01_channel_geometry.png)

滑块 `Length (m)` 当前值为 `4.0`，范围 2.0 至 8.0，接入 `Rectangle` 节点 `Channel Rect` 的 `X` 端口。滑块 `Height (m)` 当前值为 `0.4`，范围 0.2 至 1.0，接入 `Y` 端口。输出的矩形轮廓经 `Boundary Surfaces` 节点 `Channel Quad` 转化为平面四边形曲面。

`Channel Quad` 的 `S` 输出连入 `Deconstruct Brep` 的 `B` 端口，拆解出逆时针排列的四条边列表 `E`。

右侧四个并行 `List Item` 分别以索引 `0`、`2`、`1` 与 `3` 提取底边 `Bottom`、顶边 `Top`、出口边 `Outlet` 与入口边 `Inlet`，位置为 $y = 0$、 $y = 0.4\text{ m}$、 $x = 4.0\text{ m}$ 与 $x = 0$。底边与顶边经 `Merge` 节点 `Wall Edges` 合并。

下图标出了 `Channel Quad` 的四条边。沿底壁设置流向分段，沿入口设置高度方向的分段，厚度则由后续挤出单独控制。

![平行板通道平面拓扑与四条边界边标注图](assets/benchmark-04-plane-poiseuille/geom_edges_top.svg)

### 抛物线入口与三组边界绑定

![抛物线速度入口与三组边界绑定 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_02_parabola_boundaries.png)

三条并行 `BF Edge Boundary` 支路完成物理条件绑定。第一条将 `Wall Edges`、文本面板 `walls` 与默认无滑移 `BF Wall` 的 `bc` 输出绑定。第二条将 `Outlet`、面板 `outlet` 与零参考压 `BF Outlet` 绑定。

第三条入口支路通过 `BF Velocity Profile` 将基准速度矢量与空间剖面多项式解耦，这样在同一通道高度 $H$ 下调节雷诺数或平均流速时无需重新计算多项式系数，在含障碍物绕流案例中基准速度矢量还可直接复用于升阻力归一化。面板 `0.2` 连入原生 `Unit X` 节点 `U_in` 的 `F` 端口，生成 `(0.2, 0, 0)` 接入 `BF Inlet` 的 `_velocity` 端口，等温工况下 `_temperature_c_` 留空。随后 `BF Inlet` 的 `bc` 输出连入 `BF Velocity Profile` 的 `_inlet` 端口，原生 `Unit Y` 节点 `Profile Axis` 连入 `_axis` 端口。

多行面板 `Parabola Poly` 提供二次多项式的三个升幂系数 `0`、`15.0` 与 `-37.5`，分别对应 $c_0 = 0$、 $c_1 = 6/0.4$ 与 $c_2 = -6/0.4^2$，接入 `_factors` 端口。在米制坐标 $y$ 下，多项式求值结果 $f(y) = c_0 + c_1 y + c_2 y^2$ 是无量纲速度倍率，而三个升幂系数本身的量纲依次为 $1$、 $\text{m}^{-1}$ 与 $\text{m}^{-2}$。

> [!NOTE]
> `positions_` 与 `origin_` 保持留空，表示以 $y = 0$ 为原点启用解析多项式模式并按升幂系数解析。若改变通道高度 `Height (m)`，`Parabola Poly` 中的一次项与二次项系数须按 $6/H$ 与 $-6/H^2$ 同步匹配，否则截面平均流速不再等于 `U_in`。

写出算例时，`BF Velocity Profile` 自动将三个升幂系数与 `(0.2, 0, 0)` 相乘，生成 OpenFOAM `fixedProfile`（`polynomial`）抛物线入口边界，再经第三个 `BF Edge Boundary` 与 `Inlet` 绑定为 `inlet`。三条支路输出汇总至原生 `Merge` 得到 `Boundaries`。

### 轴测几何与边界核查

经 `BF Visualize by BC` 与 Ladybug Tools `VisualizationSet.to_svg` 导出的轴测边界着色图如下所示，完整呈现长 `4.0 m`、高 `0.4 m`、厚 `0.01 m` 的平行板流道，前后为 `empty` 盖板，四周入口、出口与壁面无缺漏或错位。

![几何与边界条件轴测 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/geom_bc_iso.svg)

## 3. 二维结构化挤出网格与模型组装

### 均匀分段与挤出建模

单块矩形直通道无几何拐角或障碍物，采用正交均匀笛卡尔结构网格即可离散求解。

![流向与高度方向的网格划分及挤出建模 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_03_grading_model.png)

上游 `Channel Quad` 经原生 `Mesh Surface` 节点 `Quad Mesh` 转化为单块四边形网格，`U` 与 `V` 均设为 `1`，连入 `BF Extruded Mesh` 的 `_quads` 端口。

下方两条 `BF Edge Grading` 支路控制分辨率。`Stream Grade` 将 `Bottom` 接入 `_edges`，滑块 `Stream Cells` 当前值 `110`、范围 20 至 200，接入 `_count`。`Span Grade` 将 `Inlet` 接入 `_edges`，滑块 `Span Cells` 当前值 `41`、范围 10 至 100，接入 `_count`。

两条支路的 `ratio_` 均留空，默认等间距拉伸比 `1.0`，经 `Merge` 节点 `Gradings` 连入 `BF Extruded Mesh` 的 `grading_` 端口。

> [!NOTE]
> 画布上 `Span Cells` 沿入口边计数，对应两板之间的 $Y$ 方向。取奇数 `41` 格时，第 `21` 行单元中心恰好位于 $y=0.20\ \mathrm m$，可直接与理论峰值比较。展向 $Z$ 只挤出一层。

`BF Extruded Mesh` 的 `_boundaries` 接收 `Boundaries`，`_cell_size` 接入回退尺寸 `0.05`，`_depth` 接入单层厚度 `0.01`。`_cell_size` 是 `BF Extruded Mesh` 的必填兜底参数，用于为未被 `BF Edge Grading` 指定的拓扑带按最长边除以该尺寸向上取整自动分段。本算例单块矩形的底边与入口边均已由 `Stream Grade` 与 `Span Grade` 显式覆盖，因此 `0.05` 被完全覆盖而不改变单元数，仅在用户断开某条引导支路时作为回退尺度生效。

组件生成 $110 \times 41 = 4,510$ 个六面体单元并自动设置前后 `empty` 面。最右侧 `BF Model` 接收 `faces` 与 `mesh_settings`，`_study_type_` 设为 `indoor`，`_name_` 设为 `04_plane_poiseuille`。

### 网格形态与 `checkMesh` 统计

ParaView 无头渲染 `Surface With Edges` 平行投影视图如下，网格线严格平行于 $X$ 轴与 $Y$ 轴，单元尺寸均一。

![全通道 110 乘 41 结构化网格 ParaView 无头渲染图](assets/benchmark-04-plane-poiseuille/mesh_full.png)

![入口段局部结构化网格特写 ParaView 无头渲染图](assets/benchmark-04-plane-poiseuille/mesh_zoom.png)

下表给出 `checkMesh` 质量指标与边界面数统计。最大与平均非正交角均为 `0.0°`，最大扭曲度处于舍入零量级。流向尺寸 $\Delta x = 4.0/110 = 0.03636\text{ m}$ 与高度方向尺寸 $\Delta y = 0.4/41 = 0.009756\text{ m}$ 之比等于表中报告的最大长宽比 `3.7273`。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 六面体单元数 | `4,510` |
| 总面数 | `18,191` |
| 总顶点数 | `9,324` |
| 最大非正交角 | `0.0°` |
| 平均非正交角 | `0.0°` |
| 最大扭曲度 | `1.22e-13` |
| 最大长宽比 | `3.7273` |
| 最小单元体积 | `3.5477e-06 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet` | `patch` | `41` |
| `outlet` | `patch` | `41` |
| `walls` | `wall` | `220` |
| `frontAndBack` | `empty` | `9,020` |

## 4. 稳态层流求解与解析解对照

![不可压缩稳态层流求解 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_04_laminar_solve.png)

### 求解配置与收敛过程

核心组件 `BF Incompressible Recipe` 接收上游 `BF Model`，运动黏度面板 `0.001` 接入 `_nu_`，滑块 `Iterations` 当前值 `800`、范围 50 至 2000，接入 `_end_time_`。

`time_step_`、`interval_`、`keep_`、`turbulence_` 与 `forces_` 均留空，按稳态层流 SIMPLE 算法运行并保留终态结果。底部 `Write Only` 与 `Run CFD` 分别接入 `_write_` 与 `run_`，支持写盘与求解分离（`_write_ = True` 且 `run_ = False` 时仅写出算例字典而不求解，`_write_ = False` 则同时阻断写盘与求解；`run_` 支持 `False`/`0` 待机、`True`/`1` 交互式监控控制台运行与 `2` 静默后台运行），右侧 `Solver Report` 展示执行摘要。

`Run CFD` 切为 `True` 后执行 800 步迭代。初始残差由第 5 步的 $U_x = 5.67 \times 10^{-2}$、 $U_y = 1.81 \times 10^{-1}$ 与 $p = 5.78 \times 10^{-2}$ 下降。

第 200 步降至 $U_x = 1.36 \times 10^{-5}$ 与 $p = 8.56 \times 10^{-6}$，第 400 步降至 $U_x = 1.68 \times 10^{-8}$ 与 $p = 1.28 \times 10^{-8}$。

第 800 步终态残差为 $U_x = 2.40 \times 10^{-11}$、 $U_y = 4.87 \times 10^{-7}$ 与 $p = 1.01 \times 10^{-8}$，全局连续性误差为 $1.39 \times 10^{-12}$。

### 与 Poiseuille 解析解的定量误差

下表汇总第 800 步数值解在 `80` 乘 `20` 规则探针切片及 `110` 乘 `41` 原始单元中心上的对比结果。

| 对比物理量 | 理论解析值 | 数值结果 | 误差指标 |
| :--- | :---: | :---: | :---: |
| 中段截面中线流速 $u_x(H/2)$（计算网格） | `0.300000 m/s` | `0.299911 m/s` | 相对偏差 `0.030%` |
| 中段截面速度剖面（探针 $x = 2.025\text{ m}$） | $6\bar{U}\frac{y}{H}(1-\frac{y}{H})$ | 最大差 `2.21e-04 m/s` | $L_2$ 误差 `0.0711%` |
| 出口截面速度剖面（探针 $x = 3.975\text{ m}$） | $6\bar{U}\frac{y}{H}(1-\frac{y}{H})$ | 最大差 `2.22e-04 m/s` | $L_2$ 误差 `0.0712%` |
| 计算网格截面速度剖面（中段与出口） | $6\bar{U}\frac{y}{H}(1-\frac{y}{H})$ | 最大差 `1.65e-04 m/s` | $L_2$ 误差 `0.0363%` |
| 流向压力梯度 $dp/dx$ | `-0.015000 m/s²` | `-0.014987 m/s²` | 相对误差 `0.0840%` |
| 通道总压降 $\Delta p$ | `0.060000 m²/s²` | `0.059950 m²/s²` | 相对误差 `0.0840%` |
| 中段与出口涡量剖面 $\omega_z(y)$ | $-6\bar{U}(\frac{1}{H}-\frac{2y}{H^2})$ | 最大差 `2.55e-03 s⁻¹` | $L_2$ 误差 `0.0891%` |
| 单宽流量与解析积分对照 | `0.080000 m²/s` | `0.080024 m²/s` | 相对偏差 `0.0297%` |

中段与出口探针速度剖面的 $L_2$ 相对误差均约 `0.071%`，原始计算网格中心上的 $L_2$ 误差为 `0.036%`，全通道横向速度最大值仅 `5.00e-05 m/s`。对 80 列探针断面平均压力作最小二乘线性回归，拟合斜率 `-0.014987 m/s²` 相对理论值 `-0.015000 m/s²` 的误差为 `0.0840%`，决定系数 $R^2 = 0.9999995$，截面内横向压力极差中位数为 `2.56e-09 m²/s²`。

在涡量方面，`80` 乘 `20` 规则探针网格距壁面最近的两行面心位于 $y = 0.01\text{ m}$ 与 $y = 0.39\text{ m}$，对应理论值 $\mp 2.85000\text{ s}^{-1}$。中段与出口实测极值为 $\mp 2.84745\text{ s}^{-1}$ 与 $\mp 2.84746\text{ s}^{-1}$， $L_2$ 相对误差为 `0.0891%`。

### 进出口流量相等时为何仍有积分偏差

直接累加入口和出口各 `41` 个面的通量，两端单宽流量按所示精度均为 `0.08002380 m²/s`，彼此相差约 `7.5e-08%`。这个差值检查流量在通道内是否守恒。若同连续抛物线的积分 `0.08000000 m²/s` 比较，则两端都高出约 `0.0297%`。

这项偏差可以从入口的离散方式直接算出。把高度 $H$ 等分为 $N$ 段，格宽为 $\Delta y=H/N$。对每段用中点速度代表全段，二次抛物线向下弯曲，中点值略高于段平均值。对全部小段求和得到

$$Q_N-Q=\frac{H\,\Delta y^2}{24}\left\lvert\frac{\mathrm d^2u_x}{\mathrm dy^2}\right\rvert=\frac{Q}{2N^2},\qquad Q=\bar U H.$$

代入 $N=41$ 得到 `2.38e-05 m²/s`，与上面的差值相符。将 `Span Cells` 从 `41` 调到 `82`，这项积分偏差应缩小到原来的四分之一。此时计算网格变成偶数层，核对中线速度时要注意两排中心都偏离中线。

按 `80` 乘 `20` 规则探针面心作中点积分时，近入口列 $x = 0.025\text{ m}$ 为 `0.079890 m²/s`，中段与近出口列均为 `0.080042 m²/s`，断面相对偏差为 `0.1905%`。

探针的两列端点都在流体内部，速度还经过插值。用这些点重建剖面适合检查形状，核对求解器的通量守恒则应采用物理边界上的面积分。

## 5. 沿通道布置剖面探针

![规则采样网格后置提取与 Ladybug Tools 预览 Grasshopper 局部画布](assets/benchmark-04-plane-poiseuille/gh_snippet_05_post_and_preview.png)

后处理划分为上方采样提取与下方视口预览两条链条，修改显示字段、色带或探针密度均无需重算。

上方链条中，面板 `0,0,0.005` 接入 `XY Plane` 原点 `O`，定位至展向中面 $z = 0.005\text{ m}$。经 `Rectangle` 范围 `0 To 4.0` 与 `0 To 0.4`、`Boundary Surfaces` 及 `Mesh Surface` 参数 `U = 80` 和 `V = 20`，生成 1,600 个 `0.05 m` 乘 `0.02 m` 规则单元。通道全长 `4.0 m`、高 `0.4 m`（几何长高比 10 比 1），速度与涡量的主要梯度集中在展向 $y$，而沿流向 $x$ 仅存在平缓线性压降；选用 4 比 1 的 `U = 80` 与 `V = 20` 采样分段可在较窄高度方向分配更密的 `0.02 m` 物理间距以解析抛物线剖面，同时以轻量的 1,600 个探针点完整捕捉全段线性压降。

网格接入 `BF Post Probe Grid` 的 `_geo` 端口，配合 `probe_grid` 与字段 `U`、`p`、`omegaZ` 生成 `probe_cloud`。`case_dir` 与 `probe_cloud` 接入 `BF Probe Series`，其 `run_` 端口支持 `False`/`0`（待机）、`True`/`1`（交互式控制台提取）与 `2`（静默后台提取），`Run Post` 切为 `True` 后输出 1,600 个有效探针结果 `results`。

下方链条中，`results` 接入 `List Item` 的 `L` 端口，滑块 `Frame` 默认取 `0` 并连入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U`、`p` 与 `omegaZ` 选项接入 `_field_`，面板 `1` 接入 `color_mode_`。`color_mode_` 提供 `0`（单元常色）、`1`（连续平滑）、`2`（格心点着色）与 `3`（邻域平滑）四种着色模式，本案选 `1` 以平滑展示连续速度、压力与线性涡量分布且不对原始值施加邻域滤波。

`LB Color Range` 索引 `0`（Ladybug Tools 内置默认彩虹色带）经 `LB Legend Parameters` 连入 `legend_par_`，输出 `VisualizationSet` 至 `LB Preview VisualizationSet` 呈现于 Rhino 视口。

## 6. 速度、压力与涡量的沿程变化

以下三张切片图采用 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1`，经 Ladybug Tools `VisualizationSet.to_svg` 无头导出。

![速度大小流场切片 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/field_U.svg)

![运动压力流场切片 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/field_p.svg)

![展向涡量流场切片 Ladybug Tools 可视化图](assets/benchmark-04-plane-poiseuille/field_omegaZ.svg)

### 速度场分布

速度色带呈平行于壁面的水平条纹并关于中线 $y = 0.20\text{ m}$ 对称。近壁采样层 $y = 0.01\text{ m}$ 与 $0.39\text{ m}$ 速度为 `0.029 m/s`。

因高度方向有 `20` 行探针，最靠近中线的两行面心位于 $y = 0.19\text{ m}$ 与 $0.21\text{ m}$，解析值为 `0.29925 m/s`，采样核心区读数为 `0.299 m/s`。自 $x = 0$ 至 $x = 4.0\text{ m}$ 色带边界平直无畸变。

### 压力场与展向涡量

等压线呈垂直于流向的竖直色带。压力由入口近端 $x = 0.025\text{ m}$ 处最大值 `0.0597 m²/s²` 沿 $+X$ 线性过渡至出口近端 $x = 3.975\text{ m}$ 处 `0.0004 m²/s²`，对应解析值分别为 `0.059625 m²/s²` 与 `0.000375 m²/s²`。同一截面内压力沿 $y$ 保持一致。

展向涡量下半部为负值，近底壁采样层为 `-2.85 s⁻¹`。上半部为正值，近顶壁采样层为 `+2.85 s⁻¹`。通道中线附近形成零涡量带。涡量仅随 $y$ 线性变化且沿 $x$ 恒定，与解析导数一致。

## 7. 计算假设与局限

> [!NOTE]
> 本案例在入口直接施加充分发展抛物线速度剖面，且 `BF Incompressible Recipe` 的 `turbulence_` 端口留空以按层流求解。该设定不涉及入口边界层发展段长度 $L_e \approx 0.05\thinspace Re_H H$ 的演化过程，也不适用于超过转捩临界雷诺数的流动状态。

同样采用纯原生参数化建模并引入变截面收缩扩张的通道算例见 [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md)。

## 参考文献

- White, F. M. (2006). *Viscous Fluid Flow* (3rd ed.). McGraw-Hill, New York, Chapter 3, pp. 114–120.
- Batchelor, G. K. (1967). *An Introduction to Fluid Dynamics*. Cambridge University Press, Section 4.2, pp. 179–186.

## 相关页面

- [稳态圆柱绕流](Case-Benchmark-01-Cylinder-Steady.md)
- [弧壁收缩通道](Case-Benchmark-05-Constricted-Duct.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

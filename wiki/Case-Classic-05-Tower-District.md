# 高层街区行人风环境

独立高层塔楼插入低层或中层建筑群后，高空强风撞击塔楼迎风立面并在驻点高压驱动下沿立面向下倾泻，到达地面后绕过迎风转角并挤入楼间狭管通道。塔楼背风面形成低速回流尾迹，迎风角与窄街谷入口却往往出现高于未扰动来流风速的局部强风区。因此评估行人风环境时，不能仅看整片街区的平均风速，而必须以同高度未扰动来流为基准，通过局部风速比 $U / U_{\text{ref}}$ 同步识别转角强风核与尾迹静风区。

Grasshopper 案例 [`05_tower_district.gh`](../examples/grasshopper/classics/05_tower_district.gh) 面向日本建筑学会（AIJ）Case D 所代表的高层插建街区构型，采用中性大气边界层入口与 Realizable $k\text{-}\varepsilon$ 湍流模型，系统量化主塔下洗绕流、南北非对称通道狭管加速以及背风尾迹分布。年度多风向与舒适度分级流程见 [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md)、[多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md) 与 [建筑群 SnappyHexMesh 与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)。

## 1. 物理问题与控制方程

### 街区布局与通道尺度

研究街区由一栋中心高层主塔与四栋环绕的多层建筑组成，全部立于平坦地面 $z = 0$。中心主塔沿 $X$ 轴长 $16\text{ m}$、沿 $Y$ 轴宽 $10\text{ m}$、高 $H_{\max} = 48\text{ m}$，默认旋转角为 $0^\circ$，迎风正面宽度为 $10\text{ m}$。

主塔西侧与东侧各留出 $8\text{ m}$ 宽的南北向交叉街道，南侧与北侧分别留出 $5\text{ m}$ 与 $7\text{ m}$ 宽的东西向通道。周边四栋多层建筑高度分别为西南 $18\text{ m}$、东南 $22\text{ m}$、西北 $16\text{ m}$ 与东北 $20\text{ m}$。主塔高度为周边建筑的 2.2 至 3.0 倍，构成典型的 AIJ Case D 高低错落插建形态，南窄北宽的非对称通道布局用于对照不同收缩宽度下的狭管加速效应。

### 控制方程与大气边界层入口平衡关系

室外行人风环境为常温、不可压缩、高雷诺数三维湍流。稳态雷诺平均 Navier-Stokes 框架下的质量与动量方程如下。式中 $\mathbf{u}$ 为时均速度矢量， $p$ 为运动学压力（单位 $\text{m}^2/\text{s}^2$）， $\nu = 1.5 \times 10^{-5}\text{ m}^2/\text{s}$ 为空气运动黏度， $\nu_t$ 为湍流涡黏度。

$$\nabla \cdot \mathbf{u} = 0$$

$$(\mathbf{u} \cdot \nabla)\mathbf{u} = -\nabla p + \nabla \cdot \left[(\nu + \nu_t)\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T\right)\right]$$

西侧入口施加 Richards 与 Hoxey（1993）中性大气边界层对数风速剖面及相容的湍动能 $k$ 与耗散率 $\varepsilon$ 分布。气象来流方向为 $270^\circ$，即正西风沿 $+X$ 方向吹送。参考高度 $Z_{\text{ref}} = 10.0\text{ m}$ 处风速 $U_{\text{ref}} = 5.0\text{ m/s}$，地表空气动力学粗糙度长度 $z_0 = 0.10\text{ m}$，卡门常数 $\kappa = 0.41$，模型常数 $C_\mu = 0.09$。

$$u^\ast = \frac{\kappa U_{\text{ref}}}{\ln\left(\frac{Z_{\text{ref}} + z_0}{z_0}\right)} = 0.4442\text{ m/s}$$

$$U(z) = \frac{u^\ast}{\kappa}\ln\left(\frac{z - z_{\text{ground}} + z_0}{z_0}\right), \qquad k(z) = \frac{(u^\ast)^2}{\sqrt{C_\mu}}, \qquad \varepsilon(z) = \frac{(u^\ast)^3}{\kappa (z - z_{\text{ground}} + z_0)}$$

这组边界表达式满足水平均匀中性近地层的解析平衡关系。在对数风剖面下，速度垂向剪切率为 $\frac{dU}{dz} = \frac{u^\ast}{\kappa (z - z_{\text{ground}} + z_0)}$，涡黏度为 $\nu_t = C_\mu \frac{k^2}{\varepsilon} = \kappa u^\ast (z - z_{\text{ground}} + z_0)$，由此沿高度任意位置均精确满足湍流剪切应力恒定 $\nu_t \frac{dU}{dz} = (u^\ast)^2$ 以及湍动能生成率与耗散率的局部平衡

$$P_k = \nu_t \left(\frac{dU}{dz}\right)^2 = \kappa u^\ast (z - z_{\text{ground}} + z_0)\left[\frac{u^\ast}{\kappa (z - z_{\text{ground}} + z_0)}\right]^2 = \frac{(u^\ast)^3}{\kappa (z - z_{\text{ground}} + z_0)} = \varepsilon(z)$$

配合地面采用相同粗糙度长度 $z_0 = 0.10\text{ m}$ 的粗糙壁面函数 `nutkAtmRoughWallFunction`，来流剖面能够在 $5 H_{\max} = 240\text{ m}$ 的上游发展段内保持水平自持，避免抵达街区前出现非物理的速度畸变或湍流衰减。日本建筑学会风洞基准试验中常采用幂律风剖面 $U(z)/U_{\text{ref}} = (z / Z_{\text{ref}})^{\alpha_p}$ 表征近地风廓线；在 $z = 1.5\text{ m}$ 至主塔顶高 $z = 48.0\text{ m}$ 区间内，本例 $z_0 = 0.10\text{ m}$ 对数律的垂向风速梯度等效于郊区至城市边缘地貌的幂律指数 $\alpha_p \approx 0.20$ 至 $0.25$，而在 OpenFOAM 中选用 Richards 与 Hoxey 对数律能够与 $k\text{-}\varepsilon$ 方程及粗糙壁面律精确闭合。

代入 $u^\ast = 0.4442\text{ m/s}$、 $\kappa = 0.41$、 $z_0 = 0.10\text{ m}$ 与 $C_\mu = 0.09$，入口来流湍动能沿高度恒为 $k_{\text{in}} \approx 0.658\text{ m}^2/\text{s}^2$，在参考高度 $Z_{\text{ref}} = 10.0\text{ m}$ 处耗散率 $\varepsilon(10.0\text{ m}) \approx 2.12 \times 10^{-2}\text{ m}^2/\text{s}^3$，在行人呼吸带高度 $z = 1.5\text{ m}$ 处 $\varepsilon(1.5\text{ m}) \approx 1.34 \times 10^{-1}\text{ m}^2/\text{s}^3$。未扰动行人高度参考风速为 $U_{\text{ref}}(1.5\text{ m}) = 3.0038\text{ m/s}$，而主塔顶部高度 $z = 48.0\text{ m}$ 处未扰动风速达 $U(48.0\text{ m}) \approx 6.69\text{ m/s}$。后处理定义行人高度无量纲风速比 $K = U / U_{\text{ref}} = |\mathbf{u}(x, y, 1.5)| / U_{\text{ref}}(1.5\text{ m})$，使 $K > 1$ 直接标识由建筑群扰动引起的局部加速效应。

### 下洗角部加速机理与标准 k-epsilon 模型的理论局限

高层插建街区在行人高度产生 $K > 1$ 的显著风速放大，源于竖向风剪切驱动的下洗气流（downwash）与迎风角剪切分离加速（corner stream）的耦合作用。由于大气边界层风速随高度单调增长，主塔顶部高度来流动压头约为行人高度的 $(6.69 / 3.00)^2 \approx 5$ 倍，使主塔迎风立面在约 $0.7 H_{\max}$ 至 $0.8 H_{\max}$ 高度处形成最强驻点高压带，该高度远高于周边 $16\text{ m}$ 至 $22\text{ m}$ 建筑屋顶，而下部立面处于相对低压状态。由此建立的向下垂向压力梯度驱动高空高动量来流沿主塔迎风立面剧烈下洗，撞击地面后在塔基前缘卷起马蹄涡并向南北两侧水平铺展。当这股富含高空动量的近地气流绕过主塔直角迎风棱边时，流动发生急剧流线弯曲与边界层分离，在紧邻分离剪切层的转角外侧形成强负压核与高速角部射流，并在主塔与相邻多层建筑构成的 `5 m` 和 `7 m` 通道内受截面收缩进一步强化。

在湍流闭合选择上，标准 RANS $k\text{-}\varepsilon$ 模型在高层建筑迎风驻点与直角转角等高应变率区域存在显著的驻点异常局限。在线性 Boussinesq 涡黏假定下，湍动能生成项被模化为 $P_k = 2 \nu_t S_{ij} S_{ij} = \nu_t S^2$，其中 $S = \sqrt{2 S_{ij} S_{ij}}$ 为平均应变率张量模长。在主塔迎风驻点及角部加速区，流向减速与展向或垂向拉伸造成极强的正应变率 $S$ 而平均涡量较弱。标准 $k\text{-}\varepsilon$ 模型取常系数 $C_\mu = 0.09$，导致 $P_k \propto S^2$ 呈二次方无界增长，偏离真实雷诺正应力差随 $S$ 线性增长的物理规律，从而在迎风立面与转角前端非物理地过高估计湍动能 $k$ 与涡黏度 $\nu_t$。过大的数值涡黏耗散会过度掺混分离剪切层，削弱屋顶与侧壁分离，进而扭曲角部射流峰值与背风回流区长度（Tominaga 等 2008）。

本算例因此选用 Shih 等（1995）提出的 Realizable $k\text{-}\varepsilon$ 模型。该模型令涡黏系数 $C_\mu$ 成为无量纲应变率与旋转率不变量的函数以强制满足雷诺正应力非负与施瓦茨不等式等可实现性条件，并采用由均方涡量脉动方程导出的修正 $\varepsilon$ 输运方程，在迎风高应变率区自动抑制 $\nu_t$ 与 $k$ 的异常膨胀，是 COST 732 与 AIJ 室外风环境指南中的常用稳态模型。同时应注意，包括 Realizable $k\text{-}\varepsilon$ 在内的稳态 RANS 方法通过时间平均滤除了塔楼背风侧的非定常卡门涡街脱落，对尾流横向动量掺混的估计仍弱于大涡模拟（LES）或风洞实测，倾向于略微拉长背风回流区长度并平滑阵风峰值。

### 计算域准则与边界设定

计算域遵循 COST 732（Franke 等 2007）与 AIJ（Tominaga 等 2008）准则构造。上游来流段取 $5 H_{\max} = 240\text{ m}$，下游尾流段取 $15 H_{\max} = 720\text{ m}$，两侧与顶部净空均取 $5 H_{\max} = 240\text{ m}$，风洞总高 $6 H_{\max} = 288\text{ m}$。

两侧与顶面施加对称边界 `symmetryPlane`，出口施加零参考静压与防回流条件。地面施加与入口一致的粗糙壁面函数 `nutkAtmRoughWallFunction`，取 $z_0 = 0.10\text{ m}$。建筑立面与屋顶施加标准光滑无滑移壁面函数 `nutkWallFunction`。

## 2. 在 Grasshopper 中搭建参数化高层街区与自动风洞

打开米制单位的 Rhino 8 文档并加载 [`05_tower_district.gh`](../examples/grasshopper/classics/05_tower_district.gh) 后，全部计算开关默认关闭。画布第一阶段依次构建街区体量、大气边界层入口与风洞计算域。

### 参数化主塔旋转与街区建筑群组装

![参数化主塔旋转与街区体量转 BF Face 局部画布](assets/classic-05-tower-district/gh_snippet_01_tower_district_geo.png)

画布左上角布置主塔构造链条。原生 `Domain Box` 组件 `Main Tower` 分别接收区间面板 `-8 To 8`、`-5 To 5` 与 `0 To 48`，生成高 $48\text{ m}$ 的主塔体量。滑块 `Tower Angle (deg)` 默认 `0`、范围 `-90` 至 `90`，与角度转弧度常数 $\pi / 180 \approx 0.01745329$（由面板 `0.01745329` 提供）接入 `Multiplication` 组件 `Deg->Rad`。输出弧度连入 `Rotate` 组件 `Rotated Tower` 的 `A` 端口，将主塔绕世界原点旋转。

下方四组并行的 `Domain Box` 分别定义四栋周边建筑。`Block SW`、`Block SE`、`Block NW` 与 `Block NE` 的精确坐标范围见下方对照表。旋转后的主塔与四栋街区经五端口 `Merge` 组件 `District Massing` 合并，送入 `BF Face` 组件 `Buildings` 的 `_geo` 端口。

`BF Face` 的 `_name_` 接入面板 `building`，自动为五栋建筑的 30 个表面生成唯一补丁标识。`_bc_` 留空以应用默认无滑移壁面边界。`_refine_min_` 与 `_refine_max_` 分别接入面板 `2` 与 `3`，在贴体网格剖分中对全部建筑表面施加 2 至 3 级局部八叉树加密。

### 街区空间形态与总平面拓扑对照

下方 Ladybug Tools 无头管线导出的三维轴测与总平面图核对五栋建筑尺度、街谷宽度与行人高度采样区位置。

![高层街区建筑群与大气边界层入口三维轴测图](assets/classic-05-tower-district/geom_bc_iso.svg)

![街区建筑总平面与行人高度采样范围示意图](assets/classic-05-tower-district/geom_site_plan.svg)

主塔位于街区中心，高度为周边四栋建筑的 2.2 至 3.0 倍。西侧对数剖面来流沿 $+X$ 方向吹向街区。橙色框标出在 $z = 1.5\text{ m}$ 布置的 $104\text{ m} \times 78\text{ m}$ 规则采样区，覆盖全部建筑与上下游街谷及近尾迹。

| 建筑名称 | $X$ 范围 (m) | $Y$ 范围 (m) | 高度 $H$ (m) |
| :--- | :---: | :---: | :---: |
| `Main Tower` | `-8.0` 至 `8.0` | `-5.0` 至 `5.0` | `48.0` |
| `Block SW` | `-32.0` 至 `-16.0` | `-24.0` 至 `-10.0` | `18.0` |
| `Block SE` | `16.0` 至 `34.0` | `-24.0` 至 `-10.0` | `22.0` |
| `Block NW` | `-32.0` 至 `-16.0` | `12.0` 至 `26.0` | `16.0` |
| `Block NE` | `16.0` 至 `34.0` | `12.0` 至 `26.0` | `20.0` |

### 配置大气边界层入口与自动风洞包络

![大气边界层入口与自动风洞包络 Grasshopper 局部画布](assets/classic-05-tower-district/gh_snippet_02_abl_wind_tunnel.png)

`BF Face` 输出的 `faces` 接入 `BF Wind Tunnel` 的 `_faces` 端口。左下方 `BF ABL Inlet` 定义气象来流条件。滑块 `Wind (m/s)` 当前值 `5.0`、范围 `1.0` 至 `15.0`，接入 `_wind_speed_`。滑块 `Wind Dir (deg)` 当前值 `270`、范围 `0` 至 `360`，接入 `_wind_dir_`。参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$、地表粗糙度 $z_0 = 0.10\text{ m}$、地面标高 $z _ {\text{ground}} = 0.0\text{ m}$ 与环境温度 $20^\circ\text{C}$ 均取默认值。

`BF ABL Inlet` 的 `bc` 输出接入 `BF Wind Tunnel` 的 `wind_` 端口，面板 `6.0` 接入 `_cell_size_` 设定背景笛卡尔网格尺度。该基础尺寸配合建筑表面的 `(2, 3)` 级局部八叉树加密后，贴近建筑立面的单元边长细化至 `0.75 m`，使主塔 `10.0 m` 迎风宽度跨越约 `13` 格，基本满足 COST 732 与 AIJ 指南关于关键建筑迎风边至少划分 `10` 个单元的工程建议，同时将全风洞单元数控制在约 79.3 万的合理规模。组件读取建筑群包围盒 $x \in [-32, 34]\text{ m}$、 $y \in [-24, 26]\text{ m}$ 与 $H _ {\max} = 48.0\text{ m}$，按 $5H / 15H / 5H / 5H$ 准则构建矩形风洞。

风洞长 $1026\text{ m}$，覆盖 $x \in [-272, 754]\text{ m}$；宽 $530\text{ m}$，覆盖 $y \in [-264, 266]\text{ m}$；高 $288\text{ m}$，覆盖 $z \in [0, 288]\text{ m}$。垂直于来流方向的建筑群包络投影面积为 $50 \times 48 = 2400\text{ m}^2$，风洞横截面积为 $530 \times 288 = 152,640\text{ m}^2$，计算堵塞率 `1.57%`，低于 COST 732 与 AIJ 的 `3%` 上限。组件输出 36 个表面 `faces`、尺寸 $171 \times 89 \times 48$ 的背景块网格 `block_mesh` 与安全内点 `loc_in_mesh (1.0, 1.0, 168.0)`。

## 3. 三阶段贴体网格配置与质量核查

### SnappyHexMesh 设置与模型组装

![SnappyHexMesh 设置与 BF Model 组装 Grasshopper 局部画布](assets/classic-05-tower-district/gh_snippet_03_snappy_and_model.png)

上游 `BF Wind Tunnel` 输出的 `block_mesh` 与 `loc_in_mesh` 分别接入 `BF SnappyHexMesh Settings` 的 `block_mesh_` 与 `loc_in_mesh_` 端口。组件开启 `castellatedMesh` 与 `snap`，`_add_layers_` 默认 `False`。

> [!NOTE]
> `BF SnappyHexMesh Settings` 的特征边提取夹角 `_feature_angle_` 默认为 `150.0°`，相邻加密级间缓冲层单元数 `_cells_between_` 默认为 `3`，全局最大单元上限 `_max_global_cells_` 默认为 `2,000,000`。向 `_n_procs_` 接入正整数可启用多核并行建网。

右侧 `BF Model` 接收拉平后的 `Wind Tunnel Faces` 接入 `faces_`，接收 `mesh_settings` 接入 `mesh_settings_`。文本面板将 `_study_type_` 设为 `outdoor`、`_name_` 设为 `05_tower_district`。

### 计算网格形态与质量评估

建网流程完成 $171 \times 89 \times 48$ 即 `730,512` 单元的背景块网格剖分、锐边特征提取与 `snappyHexMesh` 贴体加密。在 `(2, 3)` 加密级别驱动下，建筑近壁单元由远场 $6.0\text{ m}$ 依次细化至 $3.0\text{ m}$、 $1.5\text{ m}$ 与表面的 $0.75\text{ m}$，总单元规模约 79.3 万。

下方两张 ParaView 无头渲染图分别展示过主塔中心 $y = 0$ 的全风洞纵剖八叉树过渡，以及行人高度 $z = 1.55\text{ m}$ 处建筑群周边的贴体局部加密网格。

![过主塔中心全风洞 XZ 剖面八叉树网格 ParaView 无头渲染图](assets/classic-05-tower-district/mesh_full.png)

![行人高度建筑群周边局部加密 XY 剖面网格 ParaView 无头渲染图](assets/classic-05-tower-district/mesh_zoom.png)

五栋建筑直角轮廓与狭管风道边界贴合锐利，三级八叉树之间保持三层过渡单元。`checkMesh` 质量统计与全部边界补丁面数汇总如下两表，全部检查零失败通过。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `793,040` |
| 六面体单元数 | `782,713` |
| 六面体占比 | `98.70%` |
| 多面体与棱柱单元数 | `9,826` / `500` |
| 总面数 | `2,426,118` |
| 总顶点数 | `840,957` |
| 最大非正交角 | `39.563°` |
| 平均非正交角 | `3.206°` |
| 最大扭曲度 | `2.084` |
| 最大长宽比 | `4.236` |
| 最小单元体积 | `0.09029 m³` |
| 失败检查数 | `0` |

| 补丁名称或分组 | 补丁类型 | 补丁数 | 面数合计 |
| :--- | :---: | :---: | :---: |
| `inlet_xmin` | `patch` | `1` | `4,272` |
| `outlet_xmax` | `patch` | `1` | `4,272` |
| `side_ymin` 与 `side_ymax` | `symmetryPlane` | `2` | `16,416` |
| `top` | `symmetryPlane` | `1` | `15,219` |
| `ground` | `wall` | `1` | `17,691` |
| 主塔外露立面与屋顶 | `wall` | `5` | `3,344` |
| 四栋周边街区外露壁面 | `wall` | `20` | `7,567` |

建筑群位于 $z = 0$ 的五个底面在 `snappyHexMesh` 切割贴合地面时自动剔除，保留与空气域接触的 25 个外露墙面与屋顶补丁，补丁前缀分别为 `building_0_*` 与 `building_1..4_*`。

## 4. 湍流模型配置与稳态室外风求解

### 求解配方与初始化

![RealizableKE 湍流模型与室外风环境求解配方 Grasshopper 局部画布](assets/classic-05-tower-district/gh_snippet_04_outdoor_wind_solve.png)

文本面板 `RealizableKE` 接入 `BF Turbulence Model` 的 `_model_` 端口，输出 `turbulence` 对象连入 `BF Outdoor Wind Recipe` 的 `turbulence_` 端口。滑块 `Iterations` 默认 `1000`、范围 `50` 至 `1500`，接入 `_end_time_` 端口。上游 `BF Model` 连入 `model_` 端口。

`BF Turbulence Model` 的 `nut_max_coeff_` 输入 `1e7`。在 [OpenFOAM 13 的 realizableKE 模型](https://cpp.openfoam.org/v13/realizableKE_8C_source.html)中，这个系数参与计算湍流耗散率的下限。修改它会影响尾流中的湍流输运。速度、压力与湍流量仍使用[建筑绕流参考算例](https://github.com/OpenFOAM/OpenFOAM-13/blob/master/tutorials/incompressibleFluid/windAroundBuildings/system/fvSolution)的 `1e-4` 判据。

`BF Outdoor Wind Recipe` 的风速、风向、参考高度与粗糙度端口保持留空，自动继承模型中 `BF Wind Tunnel` 的大气边界层参数。`_potential_init_` 默认开启，迭代前由势流求解器 `potentialFoam` 生成连续性初场。原演示的建网与求解通过 `_n_procs_` 配置 8 核并行完成，面向常规多核桌面工作站使单核平均承担约 `10` 万单元，在并行加速收益与域分解通信开销之间取得折中。底部 `Write Only` 与 `Run CFD` 默认关闭，分别连入 `_write_` 与 `run_` 端口。

### 迭代残差与流量守恒

将 `Run CFD` 设为 `True` 后，求解器采用带梯度限制的线性迎风格式求解动量方程。整数 `1` 开启终端监控，整数 `2` 静默后台运行。当前画布的单进程复算使用 793145 个单元，第 749 步各方程同时满足判据。垂向速度、压力、湍动能、耗散率的初始残差分别为 `9.99313e-5`、`1.33739e-5`、`4.3403e-5`、`9.81807e-7`。进出口体积流量分别为 `1153398.012 m³/s` 和 `1153397.897 m³/s`，差值占入口流量的 `9.97e-8`。

下表列出原演示配置的初始与终止步残差。

| 监控物理量 | 第 1 步初始残差 | 第 400 步初始残差 | 第 400 步最终残差 |
| :--- | :---: | :---: | :---: |
| 顺风速度 $U_x$ | `5.43e-02` | `9.84e-07` | `9.84e-07` |
| 横风速度 $U_y$ | `2.26e-01` | `2.84e-05` | `7.89e-07` |
| 竖向速度 $U_z$ | `8.41e-02` | `1.23e-05` | `3.68e-07` |
| 运动学压力 $p$ | `9.50e-03` | `7.82e-05` | `6.87e-07` |
| 湍动能 $k$ | `1.00e+00` | `1.02e-06` | `1.54e-07` |
| 湍流耗散率 $\varepsilon$ | `8.54e-02` | `8.01e-03` | `4.46e-04` |

第 400 步三个速度分量、压力与湍动能的初始残差降至 $10^{-5}$ 至 $10^{-7}$ 量级。局部连续性误差收敛至 `4.93e-10`，全局连续性误差收敛至 `4.08e-11`。通量积分核查显示入口 `inlet_xmin` 体积流量为 `1,153,370.859 m³/s`，出口 `outlet_xmax` 为 `1,153,370.723 m³/s`，质量流量守恒相对误差为 `0.000012%`。

同一步的耗散率初始残差仍为 `8.01e-03`。整体进出流量已接近平衡，尾流和狭窄通道内的速度还需要单独检查。延长计算时，可固定下文两个转角测点，再比较两条通道的区域均值，区分孤立峰值的移动和整条通道风速的变化。

## 5. 行人高度的风速采样与显示

![行人高度规则采样与 Ladybug Tools 视口可视化 Grasshopper 局部画布](assets/classic-05-tower-district/gh_snippet_05_pedestrian_vis.png)

### 行人高度采样网格与提取

第四阶段上泳道提取行人高度 $z = 1.5\text{ m}$ 处的水平流场切片。面板 `-44,-39,1.5` 接入 `XY Plane` 的 `O` 端口定位基准面。`Rectangle` 接收 `0 To 104` 与 `0 To 78`，覆盖 $x \in [-44, 60]\text{ m}$ 与 $y \in [-39, 39]\text{ m}$。相较建筑群外廓 $x \in [-32, 34]\text{ m}$ 与 $y \in [-24, 26]\text{ m}$，该采样框在上游前扩 `12 m`、下游延伸 `26 m`、南北两侧外扩 `13 m` 至 `15 m`，得以完整囊括迎风滞止区、狭管加速带与近尾迹回流区。矩形经 `Boundary Surfaces` 与 `Mesh Surface` 剖分为 4,800 个单元，`U = 80`、`V = 60`，形成各向同性的 `1.3 m` 乘 `1.3 m` 采样间距，在最窄的 `5 m` 狭管通道内横向布置约 `4` 个采样点以分辨角部强风核。

网格接入 `BF Post Probe Grid` 的 `_geo` 端口，`_name_` 设为 `probe_grid`，多行面板 `U` 与 `p` 接入 `_fields_`，输出 `probe_cloud`。

落入五栋建筑内部的 663 个探针在提取阶段自动保留原始索引并置空，其余 4,137 个为有效流体点。上游 `solution` 接入 `BF Run PostProcess` 的 `_case_dir` 端口，`probe_cloud` 接入 `samplers_` 端口，将 `Run Post` 切为 `True` 后输出 `result_json`。

### 视口色标渲染

下泳道将 `result_json` 接入 `BF Load Probe Result` 的 `_probe_result` 端口。值列表 `Field` 提供 `U` 与 `p` 选项接入 `_field_`，面板 `1` 接入 `color_mode_` 启用连续平滑着色。该端口提供四种显示模式，分别为 `0` 逐单元分块着色、`1` 共享顶点反距离加权连续着色、`2` 保留精确面心值的连续着色以及 `3` 邻域加权滤波平滑预览。

面板 `0` 接入 `LB Color Range` 的 `_index_` 选用 Ladybug Tools 默认原生彩虹色带，经 `LB Legend Parameters` 连入 `legend_par_` 端口。`vis_set` 送入 `LB Preview VisualizationSet` 在 Rhino 视口渲染并自动剔除 663 个建筑内部置空点。

## 6. 迎风角峰值与通道平均风速

当前画布单进程收敛至第 `749` 步后，在 `1.5 m` 高度的 `4,137` 个有效测点上，全场平均风速为 `1.384 m/s`，第 95 百分位风速为 `2.942 m/s`。主塔西南迎风角 `(-6.95, -7.15) m` 处峰值为 `4.859 m/s`，对应风速比 $K \approx 1.62$；西北迎风角 `(-8.25, 5.85) m` 处为 `4.639 m/s`，对应 $K \approx 1.54$；主塔下游 $x > 8\text{ m}$ 有效点中约 `20.8%` 处于逆流尾迹。

以下两张切片图及细项统计取自归档 8 核并行第 `400` 步数据。两者对比显示，由第 `400` 步继续迭代至第 `749` 步消除残余 $\varepsilon$ 残差后，角部峰值与平均风速变化幅度仅约 `1%`，宏观下洗与狭管流场结构保持稳定。图中采用与画布一致的 `LB Color Range` 索引 `0`、默认连续图例与 `color_mode_ = 1` 连续着色设置，经 Ladybug Tools 无头管线俯视导出。

![行人高度速度幅值 U 流场切片 Ladybug Tools 可视化图](assets/classic-05-tower-district/field_U.svg)

![行人高度运动学压力 p 流场切片 Ladybug Tools 可视化图](assets/classic-05-tower-district/field_p.svg)

### 下洗绕流、狭管加速与尾迹静风

西向来流撞击 $48\text{ m}$ 主塔迎风立面后，在立面高空驻点高压驱动下沿迎风面强烈下洗，到达地面后在主塔前缘向南北两侧分流并绕过直角迎风棱边发生剪切分离加速，同时受相邻建筑挤压进入狭管通道。全场最高风速出现在主塔西南迎风角与 `Block SW` 之间的 $5\text{ m}$ 狭管入口 `(-6.95, -7.15) m`。归档第 `400` 步峰值风速达到 `4.81 m/s`，相对同高度未扰动参考风速 $U_{\text{ref}}(1.5\text{ m}) = 3.0038\text{ m/s}$ 的风速比为 $K_{\max} = 1.60$。主塔西北角与 `Block NW` 间的 $7\text{ m}$ 通道入口 `(-8.25, 5.85) m` 出现 `4.62 m/s` 的角部射流，风速比 $K = 1.54$。

南侧 $5\text{ m}$ 通道平均风速为 `2.76 m/s`，平均 $K = 0.92$；北侧 $7\text{ m}$ 通道平均风速为 `2.57 m/s`，平均 $K = 0.86$。较窄南通道的平均风速与入口峰值均高于较宽北通道，直接反映出角部剪切分离射流叠加通道截面收缩后的狭管强化效应。前排 `Block NW` 西北角与 `Block SW` 西南角同样形成对称角部加速条带，并沿下排建筑外侧延续。

以南侧通道为例，入口峰值 `4.81 m/s` 对应风速比 $K_{\max} \approx 1.60$，而整条通道均值仅 $K = 0.92$。前者刻画转角剪切分离与下洗叠加的极端局部强风核，后者表征街谷整体通风水平。比较不同建筑布局方案时，既须以同高度未扰动来流 $U_{\text{ref}}(1.5\text{ m})$ 作为统一分母，也应保持通道统计边界与采样步长一致。

有效流体区域整体平均风速为 `1.37 m/s`，平均风速比 $\bar{K} = 0.46$。 $K < 0.3$ 即 $U < 0.90\text{ m/s}$ 的低风速区占比为 `34.9%`， $U < 1.0\text{ m/s}$ 占比为 `39.1%`， $K < 0.5$ 遮蔽区占比为 `61.0%`。主塔下游 $x > 8\text{ m}$ 尾流区有 `20.0%` 的采样点存在逆流 $u_x < 0$，尾流轴线最大逆流速度为 `-1.18 m/s`。

### 行人高度压力场与汇总指标

正西来流撞击前排建筑迎风面形成高正压滞止带。`Block SW` 迎风面峰值为 `+8.72 m²/s²`，`Block NW` 为 `+8.11 m²/s²`。受高空来流下洗冲击，主塔迎风立面中轴在行人高度产生 `+6.75 m²/s²` 的正压峰，迎风采样带均值 `+3.39 m²/s²`。主塔背风立面最低 `-5.68 m²/s²`，背风采样带均值 `-4.46 m²/s²`。前后采样带平均压差 `7.85 m²/s²`，峰值压差 `12.44 m²/s²`。

主塔南北两个迎风角分离点紧邻强负压核。西南角 `(-5.65, -5.85) m` 处低至 `-12.80 m²/s²`，这一局部强低压区与下洗高压滞止带之间形成陡峭水平压力梯度，驱动气流沿转角剧烈加速至最高风速。主要定量指标汇总如下表。

| 行人高度评估指标 | 数值结果 |
| :--- | :---: |
| 理论参考来流风速 $U_{\text{ref}}(1.5\text{ m})$ | `3.0038 m/s` |
| 有效流体与建筑内部置空探针数 | `4,137` / `663` |
| 全场最大风速 $U_{\max}$ | `4.81 m/s` |
| 全场最大放大系数 $K_{\max}$ | `1.60` |
| 全场平均风速 $\bar{U}$ | `1.37 m/s` |
| 全场平均放大系数 $\bar{K}$ | `0.46` |
| 南侧 5 m 狭管均值与峰值风速 | `2.76 m/s` / `4.81 m/s` |
| 北侧 7 m 狭管均值与峰值风速 | `2.57 m/s` / `4.62 m/s` |
| 低风速区占比 $K < 0.3$ / $U < 1.0\text{ m/s}$ | `34.9%` / `39.1%` |
| 下游尾流逆流点占比 $x > 8\text{ m}$ | `20.0%` |
| 全场运动学压力范围 | `-12.80` 至 `+8.72 m²/s²` |
| 主塔迎背风平均压差与峰值压差 | `7.85` / `12.44 m²/s²` |

> [!NOTE]
> 本算例的计算假设与局限包含三项。第一，默认关闭近壁棱柱边界层网格，采用稳态 Realizable $k\text{-}\varepsilon$ 模型。尽管该模型相较标准 $k\text{-}\varepsilon$ 显著抑制了迎风驻点湍动能过度生成，稳态时间平均仍会平滑背风侧非定常脱涡脉动与瞬时阵风峰值。第二，作为切片对照的归档 8 核配置在 400 步迭代终止时湍流耗散率 $\varepsilon$ 的初始残差仍为 `8.01e-03`，而当前画布于第 749 步全部收敛至 `1e-4` 以内。第三，计算仅覆盖正西风 $270^\circ$ 单一风向。

## 参考文献

- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.
- Tominaga, Y., Mochida, A., Yoshie, R., Kataoka, H., Nozu, T., Yoshikawa, M., & Shirasawa, T. (2008). *AIJ guidelines for practical applications of CFD to pedestrian wind environment around buildings*. Journal of Wind Engineering and Industrial Aerodynamics, 96(10-11), 1749–1761. DOI: [`10.1016/j.jweia.2008.02.058`](https://doi.org/10.1016/j.jweia.2008.02.058).
- Richards, P. J., & Hoxey, R. P. (1993). *Appropriate boundary conditions for computational wind engineering models using the k-ε turbulence model*. Journal of Wind Engineering and Industrial Aerodynamics, 46–47, 145–153. DOI: [`10.1016/0167-6105(93)90124-7`](https://doi.org/10.1016/0167-6105(93)90124-7).
- Shih, T.-H., Liou, W. W., Shabbir, A., Yang, Z., & Zhu, J. (1995). *A New* $k\text{-}\epsilon$ *Eddy Viscosity Model for High Reynolds Number Turbulent Flows*. Computers & Fluids, 24(3), 227–238. DOI: [`10.1016/0045-7930(94)00032-T`](https://doi.org/10.1016/0045-7930(94)00032-T).

## 相关页面

- [室外风洞与 Lawson 行人风舒适度](Case-Workflow-01-Outdoor-Wind-Tunnel-Lawson.md)
- [多风向风玫瑰行人风舒适度](Case-Workflow-04-Wind-Rose-Pedestrian-Comfort.md)
- [建筑群 SnappyHexMesh 与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

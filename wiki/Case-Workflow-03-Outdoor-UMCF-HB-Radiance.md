# 室外 UMCF 微气候与 Honeybee Radiance 耦合工作流

室外城市微气候由建筑绕流、近地层湍流热量输运、草地与植被冠层蒸散水汽释放以及非均匀太阳短波辐射共同决定。若缺少真实的太阳短波辐射强迫，微气候求解器中的地表吸热升温与植被蒸腾潜热项均无法触发，气温与比湿场会退化为近似均匀的等温等湿流场，难以支撑真实的热舒适评估。Butterfly-Next 在同一 Grasshopper 画布中闭环衔接了 Honeybee Radiance 太阳辐照度模拟、多表面 `.ill` 辐射边界注入、大气边界层风洞与 UMCF 草地植被热湿耦合求解，并通过 Ladybug 室外太阳平均辐射温度模型驱动行人高度空间 UTCI 计算。

本文以仓库中的端到端 Grasshopper 案例 [`examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh`](../examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh) 为主线，研究北京夏季正午后工况下坐落于灌溉草地庭院中的 `4.0 × 4.0 × 3.0 m` 独立亭体。全文按画布顺序解析 Honeybee Radiance 场地建模与多表面辐照度模拟、大气边界层风洞与贴体加密建网、草地植被属性与辐射热源耦合、求解收敛与热湿源项平衡，以及行人高度风温湿场与空间 UTCI 评估结果。

## 1. 物理问题与微气候控制方程

### 亭体几何、风洞尺度与夏季气象来流

本案例研究平面尺寸 `4.0 × 4.0 m`、净高 $H = 3.0\text{ m}$ 的室外独立亭体，坐标覆盖 $x \in [-2.0, 2.0]\text{ m}$、 $y \in [-2.0, 2.0]\text{ m}$ 与 $z \in [0.0, 3.0]\text{ m}$，底面坐落于 $z = 0.0\text{ m}$ 水平草地庭院。为使太阳辐射在屋顶与四向立面上呈现真实的方位差异，亭体按五个受晒外表面分别命名建模，分别为 `pavilion_roof`、`pavilion_south`、`pavilion_north`、`pavilion_west` 与 `pavilion_east`。

依照 COST 732 室外风洞准则，针对高度 $H = 3.0\text{ m}$ 的构筑物，风洞上游预留 $5H = 15.0\text{ m}$、下游预留 $15H = 45.0\text{ m}$、两侧各预留 $5H = 15.0\text{ m}$、顶部总高取 $6H = 18.0\text{ m}$。计算域覆盖 $x \in [-17.0, 47.0]\text{ m}$、 $y \in [-17.0, 17.0]\text{ m}$ 与 $z \in [0.0, 18.0]\text{ m}$，外廓尺寸为 `64.0 × 34.0 × 18.0 m`，净流体体积为 `39,120.0 m³`。亭体迎风截面积为 `12.0 m²`，风洞横截面积为 `612.0 m²`，阻塞率为 `1.96%`，满足低于 `3.0%` 的规范要求。

入口截面 `inlet_xmin` 由 `BF ABL Inlet` 施加夏季西风对数律大气边界层剖面，对应风向 `270°` 沿 `+X` 吹入，参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处参考风速 $U _ {\text{ref}} = 4.0\text{ m/s}$，粗糙长度 $z_0 = 0.1\text{ m}$，地面高程 $z _ {\text{ground}} = 0.0\text{ m}$。结合北京 TMYx 气象文件 7 月 21 日 13 时气象记录，来流气温设定为 $T _ {\text{in}} = 30.0\thinspace^\circ\text{C}$（`303.15 K`），来流比湿设定为 $w_0 = 0.015\text{ kg} _ v/\text{kg} _ a$（对应相对湿度约 `56.2%`）。出口 `outlet_xmax` 给定静压 $p _ {\text{ref}} = 100{,}000\text{ Pa}$ 与防回流 `inletOutlet` 条件，两侧与顶面均为 `symmetryPlane`。

### 太阳短波辐射、草地蒸散与植被冠层控制方程

求解器采用 OpenFOAM Foundation v13 本地构建的 `foamRun -solver urbanMicroclimate` 模块，使用 `heRhoThermo` 与 `incompressiblePerfectGas` 可压缩浮力热物性及标准 $k\text{-}\varepsilon$ 粗糙壁面湍流模型。稳态下联立求解连续性、动量、显焓 $h$ 与空气水汽比湿 $w$ 输运方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right] + \mathbf{S}_U$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + S_{h,\text{solar}} + S_{h,\text{grass}} + S_{h,\text{veg}}, \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot (D_{\text{eff}} \nabla w) + S_{w,\text{grass}} + S_{w,\text{veg}}$$

当 Honeybee Radiance 导出的六份 `.ill` 短波辐照度文件接入 `BF Apply HB Radiance` 后，求解器同时激活三类耦合源项。首先，`solarLoadModel metadata` 按各补丁面积积分将入射短波负荷写入近壁空气单元能量源项 $S _ {h,\text{solar}}$。其次，贴近 `ground` 补丁的 `simpleGrass` 模型按草高 `0.1 m`、叶面积指数 `2.0` 与土壤含水率 `0.5`，根据局地风速决定的空气动力学阻力 $r_a = 131.035\sqrt{H_g / |\mathbf{u}|}$ 与夏季典型草地气孔阻力参考值 $r_s = 200\text{ s/m}$ 计算蒸散水汽通量 $\dot{m} _ v$ 及潜热冷却项 $-\lambda \dot{m} _ v$（ $\lambda = 2.5 \times 10^6\text{ J/kg}$），其中经验常数 `131.035` 具有量纲 $\text{s}^{1/2}/\text{m}$（源自叶片与冠层层流边界层传质关联式），蒸散公式前沿含有效蒸发面积与单面气孔经验折减因子 `0.5`。再次，`simplifiedVegetation` 模型在 `ground` 补丁近壁层施加冠层阻力 $\mathbf{S} _ U = -C_d \thinspace\text{LAD}\thinspace \rho |\mathbf{u}| \mathbf{u}$（ $C_d = 0.2$、 $\text{LAD} = 3.0 / 6.0 = 0.5\text{ m}^2/\text{m}^3$）及消光系数 $k_c = 0.6$ 对应的植被热湿交换项，消光系数 `0.6` 对应较密冠层的 Beer-Lambert 衰减经验值，区别于球形叶角假设下常用的 `0.5`。

### 室外太阳 MRT 与空间 UTCI 评估公式

行人热舒适评价采用 Bröde 等 2012 年通用热气候指数六阶多项式。在每个距地 `1.5 m` 的有效流体采样点上，由 UMCF 输出的气温 $T_a$ 与比湿 $w$ 换算相对湿度 $\text{RH}$，将行人高度风速 $v _ {\text{ped}}$ 依据中性大气对数风廓线公式 $\ln((10 + z_0)/z_0) / \ln((1.5 + z_0)/z_0)$ 折算至 `10 m` 参考风速。组件默认折算系数 `1.5` 对应开阔草地粗糙度 $z_0 \approx 0.03\text{ m}$（理论比值约 `1.48`），即 $v _ {10} = \max(0.5,\thinspace 1.5\thinspace v _ {\text{ped}})$，其中 `0.5 m/s` 下限为 Bröde 等（2012）UTCI 回归多项式的有效风速下界。需要特别指出的是，本算例入口粗糙长度取 $z_0 = 0.1\text{ m}$，该粗糙度下的理论对数比值为 `1.664`，沿用默认系数 `1.5` 相对理论值约偏低 `11%`。随后采用同一北京 EPW 气象文件经 `LB Outdoor Solar MRT`（SolarCal 模型）计算所得 7 月 21 日 13 时日照平均辐射温度 $\text{MRT} = 63.07\thinspace^\circ\text{C}$ 求解空间 $\text{UTCI}$。

$$e = \frac{p\thinspace w}{0.621945 + w}, \qquad \text{RH} = 100 \times \frac{e}{e_s(T_a)}, \qquad \text{UTCI} = f(T_a,\thinspace \text{MRT},\thinspace v_{10},\thinspace \text{RH})$$

## 2. Honeybee Radiance 场地建模与太阳辐照度模拟

打开米制单位的 Rhino 8 文档并加载 [`03_outdoor_umcf_microclimate_and_radiance.gh`](../examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh)，辐射与流体运行开关默认保持关闭，画布直接预览六面亭体场地构型并实时计算北京夏季太阳平均辐射温度。第一阶段使用官方 Honeybee 与 HB-Radiance 组件完成六表面太阳短波辐照度光线追踪。

![Honeybee Radiance 六表面传感器网格与年度辐照度模拟局部画布](assets/workflow-03-outdoor-umcf-hb-radiance/gh_snippet_01_hb_radiance_sim.png)

画布最左侧以原生平面矩形构建六张独立表面，包含 `32 × 32 m` 的庭院地面 `ground`（ $z = 0.0\text{ m}$）以及 `4 × 4 × 3 m` 亭体的屋顶与四向立面 `pavilion_roof`、`pavilion_south`、`pavilion_north`、`pavilion_west` 与 `pavilion_east`。六张几何分别接入 `HB Face` 赋予同名标识（其中 `ground` 设 `_type_ = RoofCeiling`、`_bc_ = Outdoors` 以启用室外向上传感器生成），随后汇入 `HB Model` 封装为 `outdoor_umcf_rad`。

中间传感器网格支路使用两组 `HB Sensor Grid from Faces`（`_face_type_ = All`）分别在 `ground` 上以 `2.0 m` 间距、法向抬升 `0.1 m` 生成 `256` 个地面测点，并对嫁接后的五张亭体立面以 `1.0 m` 间距、法向抬升 `0.05 m` 各生成 `16` 个屋顶测点与 `12` 个立面测点。全部六套 `SensorGrid` 汇总后经 `HB Assign Grids and Views` 挂载至 `HB Model`。

下方天空支路通过 `LB Analysis Period` 选定 7 月 21 日 12 时至 14 时夏季午后三小时窗口，将其 `hoys` 输出与北京 TMYx 气象文件路径 `Beijing EPW` 一同连入 `HB Wea From EPW` 生成三小时气象天空文件。右侧 `HB Annual Irradiance` 接收挂载网格后的 `HB Model` 与 `wea`，将 `visible_` 设为 `False` 以输出全太阳光谱短波辐照度（单位 $\text{W/m}^2$），辐射参数取 `-ab 2 -ad 1024 -lw 0.001`。开启 `Run Radiance` 后，组件在约 `44.5 s` 内完成光线追踪并从 `results` 端口输出六份对应的 `.ill` 辐照度矩阵文件，7 月 21 日 13 时 30 分（列索引 `1`）各表面实测平均入射短波辐照度见下表。

| 表面补丁标识符 | 传感器数量 | 最小辐照度 | 平均入射辐照度 $I$ | 最大辐照度 |
| :--- | :---: | :---: | :---: | :---: |
| `pavilion_roof` | `16` | `817.8 W/m²` | `891.7 W/m²` | `964.4 W/m²` |
| `ground` | `256` | `0.0 W/m²` | `888.3 W/m²` | `1040.9 W/m²` |
| `pavilion_south` | `12` | `627.0 W/m²` | `719.4 W/m²` | `826.7 W/m²` |
| `pavilion_west` | `12` | `505.3 W/m²` | `597.1 W/m²` | `799.4 W/m²` |
| `pavilion_east` | `12` | `216.9 W/m²` | `319.4 W/m²` | `408.6 W/m²` |
| `pavilion_north` | `12` | `191.2 W/m²` | `294.8 W/m²` | `493.7 W/m²` |

结果呈现出鲜明的午后太阳方位特征。水平屋顶与开敞草地接收最高短波辐射（`888` 至 `892 W/m²`，亭体遮阴及底面 footprint 区域地面辐照度降至 `0.0 W/m²`）；偏西南太阳高度使南立面与西立面接收 `719.4 W/m²` 与 `597.1 W/m²` 强直射辐射，而背阴的东立面与北立面仅接收 `319.4 W/m²` 与 `294.8 W/m²` 散射与地表反射辐射。

## 3. 风洞域、UMCF 植被属性与 Radiance 辐射耦合

### 同源亭体与夏季大气边界层风洞

![同源亭体表面、夏季 ABL 入口、风洞建网与模型组装局部画布](assets/workflow-03-outdoor-umcf-hb-radiance/gh_snippet_02_abl_wind_tunnel.png)

第二阶段上方将阶段 1 的五张亭体几何直接连入五组 `BF Face`，保留完全一致的补丁名 `pavilion_roof` 至 `pavilion_east`，赋予表面 `(1, 2)` 级加密并汇入 `Pavilion Faces`。下方 `BF ABL Inlet` 配置夏季午后西风来流，参考风速 `Uref = 4.0 m/s`、风向 `270°`、参考高度 `10.0 m`、粗糙长度 `0.1 m`、地面高程 `0.0 m`、气温 `30.0 °C` 与比湿 `0.015 kg/kg`。

两者分别连入 `BF Wind Tunnel` 的 `_faces` 与 `wind_` 端口，滑块 `CellSize (m)` 取 `1.5 m`。组件自动生成覆盖 `64 × 34 × 18 m` 的外围风洞面集、背景 `block_mesh` 与域内定位点 `loc_in_mesh`，经 `BF SnappyHexMesh Settings` 与 `BF Model` 组装出研究类型为 `umcf` 的基础微气候模型 `outdoor_umcf_hb_radiance`。

### 三维场地边界与平面拓扑

下方轴测图与俯视拓扑图经 Ladybug Tools 无头管线导出。轴测图中外围风洞两侧与顶面转为线框，呈现蓝色西侧 `ABLInletBC`、红色东侧出口、草地覆盖底面、五面独立亭体及距地 `1.5 m` 的琥珀色行人采样平面；俯视图同步标注了六表面 Radiance 入射辐照度与 `48 × 32` 行人网格范围 $x \in [-10, 20]\text{ m}$、 $y \in [-10, 10]\text{ m}$。

![室外微气候风洞域、亭体与行人高度采样平面三维轴测图](assets/workflow-03-outdoor-umcf-hb-radiance/geom_bc_iso.svg)

![亭体六面辐照度、草地庭院与行人采样平面俯视拓扑图](assets/workflow-03-outdoor-umcf-hb-radiance/geom_site_plan.svg)

### 草地植被特性与 `.ill` 辐射边界注入

![UMCF 草地与冠层植被特性及 HB-Radiance 多文件耦合局部画布](assets/workflow-03-outdoor-umcf-hb-radiance/gh_snippet_03_umcf_and_radiance.png)

画布左侧并联两组微气候地表特性。`BF UMCF Surface Props` 将 `ground` 补丁设为 `grass` 地表，草高 `0.1 m`、叶面积指数 `2.0`、土壤含水率 `0.5`。`BF UMCF Vegetation` 在同一 `ground` 补丁上加载冠层植被参数，冠层高度 `6.0 m`、叶面积指数 `3.0`、拖曳系数 `0.2`、水分可用率 `0.8` 与默认消光系数 `0.6`。在同一 `ground` 补丁上同时绑定 `0.1 m` 草地与 `6.0 m` `simplifiedVegetation` 冠层，旨在演示两类植被源项在单补丁近壁单元上的兼容叠加运行，区别于 [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md) 中独立建立悬空树冠体几何的做法。两项输出经 `Merge` 汇入 `BF UMCF Properties` 的 `features_` 端口，初始比湿 `0.015 kg/kg`、参考气温 `30.0 °C`、最大稳态步数 `EndTime = 150`、进程数 `_n_procs_ = 1`（单进程确保 OpenFOAM v13 模块直接读取根 `constant/` 下的全部微气候属性字典），稳态欠松弛因子沿用 `p_rgh = 0.3`、其余变量 `0.5` 以稳定辐射热源与多植被源项的耦合求解。

右侧 `BF Apply HB Radiance` 完成核心的跨学科耦合。`_model` 接收 `BF UMCF Properties.model`，`_res_file` 直接连接阶段 1 `HB Annual Irradiance` 的 `results` 列表输出，组件自动过滤 `sun-up-hours.txt` 等伴随元数据文件并批量解析六份 `.ill` 文件。多行面板 `Target Patches` 列出六个目标补丁，`_hoy_ = 1` 选取三小时模拟窗口中的第 `2` 列即 13 时 30 分数据，`_apply_umcf_ = True` 将各表面入射辐照度同时写入 `WallBC.heat_flux_w_m2 = 0.7 I` 与 `constant/solarLoadProperties`（`solarLoadModel metadata;`），从而正式激活下游求解器中的太阳加热与草地植被蒸散冷却项。上式中的系数 `0.7` 源自 `WallBC` 默认太阳吸收率 `solar_absorptance = 0.7`（对应表面反射反照率 `0.3`）。

> [!NOTE]
> `BF Apply HB Radiance` 的 `_hoy_` 端口接受 `.ill` 矩阵的零起始列索引，本案 `_hoy_ = 1` 指向三小时模拟窗口（12 时 30 分、13 时 30 分、14 时 30 分）中的第 `2` 列，与 [室内 Carbonfly CO2 输运与 Honeybee Energy 耦合工作流](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md) 中 `BF Apply HB Energy SQL` 里表示全年小时数（如 `4839`）的同名参数含义不同，跨工作流配置时须留意区分。

## 4. 模型检核、网格质量与稳态求解

![模型检核、UMCF 求解启动、网格检查与行人采样局部画布](assets/workflow-03-outdoor-umcf-hb-radiance/gh_snippet_04_validate_solve_probe.png)

耦合模型并行送入 `BF Visualize by BC`、`BF Label Faces`、`BF Validate Model` 与 `BF Run UMCF`。在开启 `Write Case` 与 `Run UMCF`（分别对应 `_write` 与 `run_` 端口，其中 `run_` 取 `0` 或 `False` 仅写出算例文件，取 `1` 或 `True` 启动交互式终端监控窗口，取 `2` 则执行静默后台求解）后，求解器在 WSL2 OpenFOAM Foundation v13 中自动完成 `blockMesh`、`surfaceFeatures`、`snappyHexMesh -overwrite` 与 `foamRun -solver urbanMicroclimate` 稳态计算，总求解耗时 `15.09 s`。

### 贴体网格形态与质量统计

以下两张 ParaView 无头渲染图沿行人高度水平面 $z = 1.5\text{ m}$ 以 `Surface With Edges` 平行投影导出。全风洞视图展示了 `1.5 m` 背景正交六面体网格向亭体周边的渐进加密；局部放大图展示了亭体四周 `0.75 m` 一级与 `0.375 m` 二级贴体过渡单元，四角棱边清晰平直。

![全风洞行人高度平面计算网格 ParaView 无头渲染图](assets/workflow-03-outdoor-umcf-hb-radiance/mesh_full.png)

![亭体周边一级与二级贴体加密网格放大 ParaView 无头渲染图](assets/workflow-03-outdoor-umcf-hb-radiance/mesh_zoom.png)

`checkMesh` 质量统计与全部十一个边界补丁面数见下两表，零失败检查项，总流体体积与理论值 `39,120.0 m³` 吻合。

| 网格质量指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `14,670` |
| 六面体单元数 | `14,151` |
| 过渡多面体单元数 | `519` |
| 总面数 | `46,784` |
| 内部面数 | `42,577` |
| 总顶点数 | `17,561` |
| 最大非正交角 | `31.20°` |
| 平均非正交角 | `5.44°` |
| 最大扭曲度 | `1.998` |
| 最大长宽比 | `3.750` |
| 流体域总容积 | `39,120.0 m³` |
| 失败检查数 | `0` |

| 补丁名称 | OpenFOAM 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet_xmin` | `patch` | `276` |
| `outlet_xmax` | `patch` | `276` |
| `side_ymin` | `symmetryPlane` | `516` |
| `side_ymax` | `symmetryPlane` | `516` |
| `ground` | `wall` | `1,212` |
| `top` | `symmetryPlane` | `989` |
| `pavilion_roof` | `wall` | `98` |
| `pavilion_south` | `wall` | `80` |
| `pavilion_north` | `wall` | `80` |
| `pavilion_west` | `wall` | `84` |
| `pavilion_east` | `wall` | `80` |

### 热湿源项激活与残差收敛

求解日志证实全部三项物理模型均已正确激活并参与耦合迭代。`solarLoadModel metadata` 成功映射 `6` 张表面并施加 `1,956,060 W` 总短波能量源项；`simpleGrass` 对 `ground` 施加 `-170,874 W` 蒸散潜热冷却功率与 `+0.06835 kg/s` 水汽释放源项；`simplifiedVegetation` 对 `ground` 近壁冠层施加 `+70,217 W` 显热交换与 `+0.10003 kg/s` 冠层蒸腾水汽源项。各控制方程在第 1 步、第 50 步、第 100 步与第 150 步的初始残差见下表，动量、能量与比湿方程均收敛至 $10^{-4}$ 至 $10^{-7}$ 量级。

| 求解变量 | 第 1 步残差 | 第 50 步残差 | 第 100 步残差 | 第 150 步残差 |
| :--- | :---: | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `8.27e-04` | `2.18e-05` | `7.52e-07` |
| $U_y$ | `1.00e+00` | `1.62e-02` | `9.03e-05` | `3.42e-05` |
| $U_z$ | `1.00e+00` | `1.56e-02` | `2.77e-04` | `1.14e-05` |
| $p _ {\text{rgh}}$ | `8.79e-01` | `1.41e-02` | `2.05e-03` | `2.09e-03` |
| $h$ | `1.00e+00` | `1.48e-03` | `2.49e-04` | `2.50e-04` |
| $w$ | `1.00e+00` | `1.35e-03` | `1.73e-05` | `9.38e-06` |
| $k$ | `1.00e+00` | `1.11e-02` | `1.49e-04` | `2.97e-06` |
| $\varepsilon$ | `7.04e-02` | `1.28e-03` | `2.28e-04` | `2.01e-04` |

## 5. 行人高度采样、Ladybug 太阳 MRT 与空间 UTCI

![室外太阳 MRT 计算、空间 UTCI 评估与双图层预览局部画布](assets/workflow-03-outdoor-umcf-hb-radiance/gh_snippet_05_solar_mrt_utci_preview.png)

后处理阶段将地面 $z = 0.0\text{ m}$ 处的 `48 × 32` 规则网格经 `BF Post Probe Grid` 沿 `+Z` 抬升 `1.5 m` 至行人高度，提取 `U`、`T` 与 `w` 三场（共 `1,536` 点，亭体内部 `36` 点按原索引置空，有效流体点 `1,500` 个）。`BF Run PostProcess` 输出结果后送入 `BF Load Probe Result` 加载物理场与风速矢量。该组件的 `color_mode_` 端口提供 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波四种显示模式（本案采用 `1`），并与 `LB Color Range` 索引 `1` 对应的 `Nuanced` 连续色带（区别于索引 `0` 的 `Original` 色带）联动着色。

下方 Ladybug 太阳辐射热舒适支路彻底取代了人工拍脑袋的常数 MRT 假设。`LB Import EPW` 读取同一份北京 TMYx 气象文件，经 `LB Apply Analysis Period` 截取 7 月 21 日 12 时至 14 时的干球温度、法向直射辐射（`845 W/m²`）、水平散射辐射（`134 W/m²`）与水平红外辐射后，连入 `LB Outdoor Solar MRT` 运行 SolarCal 人体辐射模型。`LB Deconstruct Data` 与 `List Item` 取出 13 时日照平均辐射温度 `63.07 °C` 直接接入 `BF Spatial UTCI` 的 `_mrt_c_` 端口，与 CFD 采样得到的逐点风速、气温和比湿结合计算空间 `UTCI` 与 `RH`。右侧经 `Stream Filter` 与 `LB Preview VisualizationSet` 在边界预览、风温湿物理场与空间 UTCI 图层间自由切换。

## 6. 行人高度微气候与空间 UTCI 结果

以下四张距地 `1.5 m` 水平切片图采用与画布一致的 `Nuanced` 色带、连续插值与外置三维图例在俯视视角下无头导出，亭体内部的 `36` 个置空单元留白显示。

![行人高度水平风速 Uxy 与矢量分布可视化图](assets/workflow-03-outdoor-umcf-hb-radiance/field_Uxy.svg)

![行人高度空气温度 T 分布与非对称热尾迹可视化图](assets/workflow-03-outdoor-umcf-hb-radiance/field_T.svg)

![行人高度空气比湿 w 分布与草地蒸散羽流可视化图](assets/workflow-03-outdoor-umcf-hb-radiance/field_w.svg)

![行人高度空间 UTCI 热舒适分布可视化图](assets/workflow-03-outdoor-umcf-hb-radiance/field_UTCI.svg)

全平面 `1,500` 个有效流体点与四个典型空气动力学分区的统计汇总如下两表。未受扰动区满足 $x \le -6\text{ m}$ 或 $|y| \ge 7\text{ m}$（`612` 点），迎风滞止区满足 $x \in [-5, -2)\text{ m}$ 且 $|y| \le 2.5\text{ m}$（`40` 点），侧向加速带满足 $x \in [-2, 2.5]\text{ m}$ 且 $2.0 < |y| \le 5.0\text{ m}$（`70` 点），背风尾流区满足 $x \in (2, 10]\text{ m}$ 且 $|y| \le 2.5\text{ m}$（`104` 点）。

| 行人高度物理量 | 最小值 | 平均值 | 最大值 |
| :--- | :---: | :---: | :---: |
| 水平风速 $U _ {xy}$ | `0.099 m/s` | `1.775 m/s` | `2.477 m/s` |
| 空气温度 $T_a$ | `31.09 °C` | `33.19 °C` | `42.12 °C` |
| 水汽比湿 $w$ | `0.01510 kg/kg` | `0.01531 kg/kg` | `0.01611 kg/kg` |
| 相对湿度 $\text{RH}$ | `30.89%` | `47.98%` | `53.15%` |
| 空间 $\text{UTCI}$ 且 $\text{MRT} = 63.07\text{ °C}$ | `37.30 °C` | `39.58 °C` | `48.31 °C` |

| 空间分区 | 点数 | 平均 $U _ {xy}$ | 极值 $U _ {xy}$ | 平均 $T_a$ | 平均 $w$ | 平均 $\text{UTCI}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 未受扰动区 | `612` | `1.927 m/s` | `1.759` 至 `2.093 m/s` | `32.45 °C` | `0.01524 kg/kg` | `38.74 °C` |
| 迎风滞止区 | `40` | `1.328 m/s` | `0.298` 至 `1.892 m/s` | `32.07 °C` | `0.01516 kg/kg` | `39.35 °C` |
| 侧向加速带 | `70` | `1.886 m/s` | `0.357` 至 `2.477 m/s` | `33.06 °C` | `0.01521 kg/kg` | `39.21 °C` |
| 背风尾流区 | `104` | `0.874 m/s` | `0.099` 至 `1.552 m/s` | `36.01 °C` | `0.01556 kg/kg` | `43.08 °C` |

水平风速切片图中，来流在冠层拖曳与粗糙地表共同作用下于 `1.5 m` 处形成约 `1.93 m/s` 的背景风速，迎风面滞止区降至 `0.30 m/s`，气流绕过亭体左右前角点发生加速（侧向峰值 `2.48 m/s`），背风静风尾流最低风速降至 `0.10 m/s`。

气温切片图呈现出显著的太阳辐射驱动热分层与南北非对称热边界层。随着西风掠过接收 `888.3 W/m²` 太阳辐射的庭院地面，行人高度气温沿下风向由 `31.09 °C` 逐渐升至 `33.8 °C`；受南立面强日照（`719.4 W/m²`）与北立面背阴（`294.8 W/m²`）差异影响，亭体南侧（图面下方）近壁空气温度明显高于北侧；在通风最弱的背风尾流区内，屋顶与立面显热滞留积聚，平均气温达 `36.01 °C`，近壁峰值达 `42.12 °C`。

比湿切片图证实了草地与冠层蒸散水汽源项的真实物理贡献。空气比湿从入口来流 `0.01500 kg/kg` 沿下风向持续增湿，在未受扰动区达到 `0.01524 kg/kg`，在交换缓慢的背风尾流区水汽富集至 `0.01556 kg/kg`（峰值 `0.01611 kg/kg`），清晰再现了蒸发冷却与风场滞留的耦合效应。

空间 UTCI 切片图在夏季日照 `MRT = 63.07 °C` 条件下呈现出 `11.01 °C` 的空间极差。侧向高速绕流带风冷效应显著，UTCI 最低为 `37.30 °C`（`Strong Heat Stress`）；而背风尾流区同时叠加了低风速（`0.10 m/s`）、高温热积聚（`42.12 °C`）与高湿水汽富集（`0.01611 kg/kg`），UTCI 跃升至 `48.31 °C`，较未受扰动区均值高 `9.57 °C`。按 UTCI 十级热应力分级，全平面 `1,500` 个有效点中有 `187` 点落入 `Strong Heat Stress`、`1,301` 点落入 `Very Strong Heat Stress`、`12` 点位于背风死角区进入 `Extreme Heat Stress`。如需进一步计入建筑墙体与土壤多孔介质的热湿蓄放过程，可参见 [官方教程 04 街谷 Room 级 HAM 与树冠植被](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md) 与 [foamMultiRun 空气与土壤双区域共轭传热](Case-UMCF-04-MultiRegion-CHT.md)。

## 参考文献

- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.
- Bröde, P., Fiala, D., Błażejczyk, K., Holmér, I., Jendritzky, G., Kampmann, B., Tinz, B., & Havenith, G. (2012). *Deriving the operational procedure for the Universal Thermal Climate Index (UTCI)*. International Journal of Biometeorology, 56(3), 481–494. DOI: [`10.1007/s00484-011-0454-1`](https://doi.org/10.1007/s00484-011-0454-1).
- Arens, E., Hoyt, T., Zhou, X., Huang, L., Zhang, H., & Schiavon, S. (2015). *Modeling the comfort effects of short-wave solar radiation indoors*. Building and Environment, 88, 3–9. DOI: [`10.1016/j.buildenv.2014.09.004`](https://doi.org/10.1016/j.buildenv.2014.09.004).
- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).

## 相关页面

- [室内 Carbonfly CO2 输运与 Honeybee Energy 耦合工作流](Case-Workflow-02-Indoor-Carbonfly-HB-Energy.md)
- [街谷草地微气候与太阳辐射热源](Case-UMCF-01-StreetCanyon-Grass.md)
- [蓝绿庭院与室外空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

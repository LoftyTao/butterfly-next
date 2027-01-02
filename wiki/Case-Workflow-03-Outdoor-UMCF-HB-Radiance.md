# 室外 UMCF 微气候与 Honeybee Radiance 耦合工作流

一座亭子既改变庭院里风的去向，也改变地面和立面接收到的日照。在 Grasshopper 中，太阳辐射沿两条路径进入计算。Honeybee Radiance 给出各个表面的短波辐照度，供 UMCF 计算热湿源项。Ladybug 则从气象数据估算人体所处的平均辐射温度，供 UTCI 计算使用。

案例 [`03_outdoor_umcf_microclimate_and_radiance.gh`](../examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh) 以北京夏季午后的灌溉草地庭院为例，亭体尺寸为 `4.0 m × 4.0 m × 3.0 m`。先沿太阳辐射输入核对表面名称与时刻，再把迎风区、侧向加速带和背风区的风速、温度与湿度放在一起，解释行人高度的 UTCI 分布。

## 1. 物理问题与微气候控制方程

### 亭体几何、风洞尺度与夏季气象来流

本案例研究平面尺寸 `4.0 × 4.0 m`、净高 $H = 3.0\text{ m}$ 的室外独立亭体，坐标覆盖 $x \in [-2.0, 2.0]\text{ m}$、 $y \in [-2.0, 2.0]\text{ m}$ 与 $z \in [0.0, 3.0]\text{ m}$，底面坐落于 $z = 0.0\text{ m}$ 水平草地庭院。为使太阳辐射在屋顶与四向立面上呈现真实的方位差异，亭体按五个受晒外表面分别命名建模，分别为 `pavilion_roof`、`pavilion_south`、`pavilion_north`、`pavilion_west` 与 `pavilion_east`。

依照 COST 732 室外风洞准则，针对高度 $H = 3.0\text{ m}$ 的构筑物，风洞上游预留 $5H = 15.0\text{ m}$、下游预留 $15H = 45.0\text{ m}$、两侧各预留 $5H = 15.0\text{ m}$、顶部总高取 $6H = 18.0\text{ m}$。计算域覆盖 $x \in [-17.0, 47.0]\text{ m}$、 $y \in [-17.0, 17.0]\text{ m}$ 与 $z \in [0.0, 18.0]\text{ m}$，外廓尺寸为 `64.0 × 34.0 × 18.0 m`，净流体体积为 `39,120.0 m³`。亭体迎风截面积为 `12.0 m²`，风洞横截面积为 `612.0 m²`，阻塞率为 `1.96%`，满足低于 `3.0%` 的规范要求。

入口截面 `inlet_xmin` 由 `BF ABL Inlet` 施加夏季西风对数律大气边界层剖面，对应风向 `270°` 沿 `+X` 吹入，参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处参考风速 $U _ {\text{ref}} = 4.0\text{ m/s}$，粗糙长度 $z_0 = 0.1\text{ m}$，地面高程 $z _ {\text{ground}} = 0.0\text{ m}$。结合北京 TMYx 气象文件 7 月 21 日 13 时气象记录，来流气温设定为 $T _ {\text{in}} = 30.0\thinspace^\circ\text{C}$（`303.15 K`），来流比湿设定为 $w_0 = 0.015\text{ kg} _ v/\text{kg} _ a$（对应相对湿度约 `56.2%`）。出口 `outlet_xmax` 给定静压 $p _ {\text{ref}} = 100{,}000\text{ Pa}$ 与防回流 `inletOutlet` 条件，两侧与顶面均为 `symmetryPlane`。

### 太阳短波辐射、草地蒸散与植被冠层控制方程

求解器采用 OpenFOAM Foundation v13 本地构建的 `foamRun -solver urbanMicroclimate` 模块，使用 `heRhoThermo` 与 `incompressiblePerfectGas` 可压缩浮力热物性（常动力黏度 $\mu = 1.8 \times 10^{-5}\text{ Pa}\cdot\text{s}$、层流普朗特数 $Pr = 0.7$、定压比热 $c_p = 1{,}000\text{ J/(kg}\cdot\text{K)}$）及标准 $k\text{-}\varepsilon$ 粗糙壁面湍流模型。稳态下联立求解连续性、动量、显焓 $h$ 与空气水汽比湿 $w$ 输运方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right] + \mathbf{S}_U$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + S_{h,\text{solar}} + S_{h,\text{grass}} + S_{h,\text{veg}}, \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot (D_{\text{eff}} \nabla w) + S_{w,\text{grass}} + S_{w,\text{veg}}$$

为确保各输运方程的严格量纲一致性，方程中的有效扩散系数均采用质量基动态扩散率形式，量纲统一为 $\text{kg/(m}\cdot\text{s)}$，其中 $\mu_{\text{eff}} = \mu + \mu_t$ 为有效动力黏度，$\mu_t = \rho \nu_t$ 为湍流动力黏度。显焓与比湿方程的有效扩散率由下式给出。

$$\alpha_{\text{eff}} = \frac{\mu}{Pr} + \frac{\mu_t}{Pr_t}, \qquad D_{\text{eff}} = \rho D_m + \frac{\mu_t}{Sc_t}$$

式中水汽在空气中的分子扩散系数取 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$，湍流施密特数取 $Sc_t = 0.7$，湍流普朗特数取 $Pr_t = 0.85$。据此核验各守恒方程量纲，连续性方程各项为 $\text{kg/(m}^3\cdot\text{s)}$，动量方程及阻力体积源项 $\mathbf{S}_U$ 为 $\text{N/m}^3 = \text{kg/(m}^2\cdot\text{s}^2)$，显焓方程及各能量体积源项 $S_h$（$h$ 量纲 $\text{J/kg}$）为 $\text{W/m}^3 = \text{kg/(m}\cdot\text{s}^3)$，比湿方程及各水汽体积源项 $S_w$（$w$ 为无量纲质量比 $\text{kg}_v/\text{kg}_a$）为 $\text{kg}_v/(\text{m}^3\cdot\text{s})$。

在 `urbanMicroclimate` 的有限体积离散实现中，当 Honeybee Radiance 导出的六份 `.ill` 短波辐照度文件经 `BF Apply HB Radiance` 接入后，系统沿一条独立于人体 MRT 的表面能量路径激活三类近壁体积源项。对于归属受晒边界补丁的面元 $f$（面积 $A_f$）及其紧邻的近壁流体单元 $c$（体积 $V_c$），各边界通量在离散方程中先乘以面元面积 $A_f$ 得到广延功率或质量流率，再等价除以近壁邻接流体单元体积 $V_c$ 转化为体积源项注入近壁网格层。

首先，`solarLoadModel metadata` 将补丁短波热通量 $q_{\text{sw},f}$ 按面元面积积分注入近壁流体单元显焓方程，对应体积源项为下式（量纲 $\text{W/m}^3$）。

$$S_{h,\text{solar},c} = \sum_{f \in \partial c} \frac{q_{\text{sw},f}\,A_f}{V_c}$$

其次，绑定于 `ground` 补丁的 `simpleGrass` 模型在检测到该补丁短波负荷非零时激活，按草高 $H_g = 0.1\text{ m}$、叶面积指数 $\text{LAI}_g = 2.0$ 与土壤含水率 $\theta_{\text{soil}} = 0.5$，根据近壁局地风速决定的空气动力学阻力 $r_a = 131.035\sqrt{H_g / |\mathbf{u}|}$（其中经验常数 `131.035` 具有量纲 $\text{s}^{1/2}/\text{m}$，源自冠层层流边界层传质关联式）与夏季草地气孔阻力 $r_s = 200\text{ s/m}$ 计算传质系数 $h_{cm} = (\rho_a R_a) / [p R_v (r_a + r_s)]$ 及面元蒸散质量流率 $\dot{m}_{v,\text{grass},f} = 0.5\,\theta_{\text{soil}}\,h_{cm}\max(p_{v,\text{sat}}(T_c) - p_v, 0)\,\text{LAI}_g\,A_f$（单位 $\text{kg}_v/\text{s}$，前沿因子 `0.5` 表示单面气孔有效蒸发折减）。按面元与单元体积比折算，注入近壁单元的水汽体积源项与潜热冷却体积源项分别为 $S_{w,\text{grass},c} = \sum_{f \in \partial c} \dot{m}_{v,\text{grass},f} / V_c$（$\text{kg}_v/(\text{m}^3\cdot\text{s})$）与 $S_{h,\text{grass},c} = -\lambda S_{w,\text{grass},c}$（$\text{W/m}^3$，汽化潜热 $\lambda = 2.5 \times 10^6\text{ J/kg}$）。

再次，`simplifiedVegetation` 模型在 `ground` 补丁近壁邻接流体单元层叠加冠层阻力与热湿交换。冠层叶面积密度取 $\text{LAD} = \text{LAI}_v / H_v = 3.0 / 6.0 = 0.5\text{ m}^2/\text{m}^3$、拖曳系数取 $C_d = 0.2$，在 `ground` 补丁邻接单元上直接施加半隐式动量阻力体积源项 $\mathbf{S}_U = -C_d\,\text{LAD}\,\rho |\mathbf{u}|\mathbf{u}$（单位 $\text{N/m}^3$）；在热湿侧，结合 Beer-Lambert 衰减截留比 $1 - e^{-k_c \text{LAI}_v}$（较密冠层消光系数 $k_c = 0.6$，区别于球形叶角假设常用的 `0.5`）与水分可用率 $\theta_{\text{veg}} = 0.8$，经面元面积 $A_f$ 除以近壁单元体积 $V_c$ 同步注入水汽体积源项 $S_{w,\text{veg},c} = \sum_{f \in \partial c} \dot{m}_{v,\text{veg},f} / V_c$ 与净显焓体积源项 $S_{h,\text{veg},c} = \sum_{f \in \partial c} \bigl[(1 - \theta_{\text{veg}})(1 - e^{-k_c \text{LAI}_v})\,q_{\text{sw},f}\,A_f - \lambda \dot{m}_{v,\text{veg},f}\bigr] / V_c$。

### 单向辐射双路径耦合与空间 UTCI 评估公式

本工作流的太阳辐射采用解耦的两条独立单向物理路径接入微气候与热舒适计算。第一条路径由 `HB Annual Irradiance` 计算六张场地的逐面平均短波辐照度，经 `BF Apply HB Radiance` 注入 `WallBC` 吸收热通量及 `urbanMicroclimate` 的近壁显焓与草地、冠层蒸散源项，求得空间非均匀的空气风速 $\mathbf{u}$、气温 $T_a$ 与比湿 $w$。第二条路径则由 `LB Outdoor Solar MRT` 直接读取同一 EPW 气象文件在目标小时的干球温度、法向直射辐射与水平散射辐射，计算无遮挡日照条件下的空间均一平均辐射温度 $\text{MRT}$ 并送入 `BF Spatial UTCI`。两条路径在后处理节点交汇，彼此不进行迭代回传。

`BF Spatial UTCI` 采用 Bröde 等（2012）的六阶多项式。组件先用采样气温 $T_a$ 与水汽比湿 $w$ 换算水汽分压 $e$ 及相对湿度 $\text{RH}$，再将 `1.5 m` 处的三维速度幅值 $v_{\mathrm{ped}}$ 折算为 `10 m` 等效风速。画布保留 `_wind_factor_` 的默认值 `1.5`，按 $v_{10}=\max(0.5,\,1.5 v_{\mathrm{ped}})$ 计算，风速单位为 `m/s`。

这一固定换算因子不随风洞入口粗糙度自动变化。按中性大气对数风廓线估算，$z_0 = 0.1\text{ m}$ 时 `10 m` 与 `1.5 m` 高度的理论风速比为 $\ln(10.1/0.1) / \ln(1.6/0.1) \approx 1.665$。若要评估该近似对 UTCI 的敏感性，可保留已采样的空气场与 `63.07 °C` 日照平均辐射温度，仅调整 `_wind_factor_` 比较同一批测点的输出。

$$e = \frac{p\thinspace w}{0.621945 + w}, \qquad \text{RH} = 100 \times \frac{e}{e_s(T_a)}, \qquad \text{UTCI} = f(T_a,\thinspace \text{MRT},\thinspace v_{10},\thinspace \text{RH})$$

## 2. Honeybee Radiance 场地建模与太阳辐照度模拟

打开米制单位的 Rhino 8 文档并加载 [`03_outdoor_umcf_microclimate_and_radiance.gh`](../examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh)，辐射与流体运行开关默认保持关闭，画布直接预览六面亭体场地构型并实时计算北京夏季太阳平均辐射温度。第一阶段使用官方 Honeybee 与 HB-Radiance 组件完成六表面太阳短波辐照度光线追踪。

![Honeybee Radiance 六表面传感器网格与年度辐照度模拟局部画布](assets/workflow-03-outdoor-umcf-hb-radiance/gh_snippet_01_hb_radiance_sim.png)

画布最左侧以原生平面矩形构建六张独立表面，包含 `32 × 32 m` 的庭院地面 `ground`（ $z = 0.0\text{ m}$）以及 `4 × 4 × 3 m` 亭体的屋顶与四向立面 `pavilion_roof`、`pavilion_south`、`pavilion_north`、`pavilion_west` 与 `pavilion_east`。六张几何分别接入 `HB Face` 赋予同名标识（其中 `ground` 设 `_type_ = RoofCeiling`、`_bc_ = Outdoors` 以启用室外向上传感器生成），随后汇入 `HB Model` 封装为 `outdoor_umcf_rad`。

北墙与南墙通过同向的 `XZ Plane` 生成，西墙与东墙通过同向的 `YZ Plane` 生成。在北墙和西墙通向 `HB Face` 的支路各插入一个 `Flip`，使传感器偏移到亭体外侧。用默认几何检查时，北墙测点的 $y$ 坐标应为 `2.05 m`、法向为 `+Y`，西墙测点的 $x$ 坐标应为 `-2.05 m`、法向为 `-X`。两条支路不改变送往 `BF Face` 的几何。

中间传感器网格支路使用两组 `HB Sensor Grid from Faces`（`_face_type_ = All`）分别在 `ground` 上以 `2.0 m` 间距、法向抬升 `0.1 m` 生成 `256` 个地面测点，并对嫁接后的五张亭体立面以 `1.0 m` 间距、法向抬升 `0.05 m` 各生成 `16` 个屋顶测点与 `12` 个立面测点。全部六套 `SensorGrid` 汇总后经 `HB Assign Grids and Views` 挂载至 `HB Model`。

下方天空支路通过 `LB Analysis Period` 选定 7 月 21 日 12 时至 14 时夏季午后三小时窗口，将其 `hoys` 输出与北京 TMYx 气象文件路径 `Beijing EPW` 一同连入 `HB Wea From EPW` 生成三小时气象天空文件。右侧 `HB Annual Irradiance` 接收挂载网格后的 `HB Model` 与 `wea`，将 `visible_` 设为 `False` 以输出全太阳光谱短波辐照度（单位 $\text{W/m}^2$），辐射参数取 `-ab 2 -ad 1024 -lw 0.001`。原演示开启 `Run Radiance` 后，组件在约 `44.5 s` 内完成光线追踪并从 `results` 端口输出六份对应的 `.ill` 辐照度矩阵文件，7 月 21 日 13 时 30 分（列索引 `1`）各表面的模拟结果见下表。当前画布按修正后的测点方向复算，结果见第 4 节。

| 表面补丁标识符 | 传感器数量 | 最小辐照度 | 平均入射辐照度 $I$ | 最大辐照度 |
| :--- | :---: | :---: | :---: | :---: |
| `pavilion_roof` | `16` | `817.8 W/m²` | `891.7 W/m²` | `964.4 W/m²` |
| `ground` | `256` | `0.0 W/m²` | `888.3 W/m²` | `1040.9 W/m²` |
| `pavilion_south` | `12` | `627.0 W/m²` | `719.4 W/m²` | `826.7 W/m²` |
| `pavilion_west` | `12` | `505.3 W/m²` | `597.1 W/m²` | `799.4 W/m²` |
| `pavilion_east` | `12` | `216.9 W/m²` | `319.4 W/m²` | `408.6 W/m²` |
| `pavilion_north` | `12` | `191.2 W/m²` | `294.8 W/m²` | `493.7 W/m²` |

屋顶与草地的平均辐照度接近，分别为 `891.7` 和 `888.3 W/m²`。两者的最小值却相差很大。地面有测点处于亭体遮蔽范围，读数为零。南立面比北立面多接收 `424.6 W/m²`，西立面也高于东立面。这两组方向关系可用于检查表面与结果文件是否配对正确。

## 3. 将短波辐照度分配给风洞中的表面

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

画布左侧并联两组微气候地表特性。`BF UMCF Surface Props` 将 `ground` 补丁设为 `grass` 地表，草高 `0.1 m`、叶面积指数 `2.0`、土壤含水率 `0.5`。`BF UMCF Vegetation` 在同一 `ground` 补丁上加载冠层植被参数，冠层高度 `6.0 m`、叶面积指数 `3.0`、拖曳系数 `0.2`、水分可用率 `0.8` 与默认消光系数 `0.6`。在同一 `ground` 补丁上同时绑定 `0.1 m` 草地与 `6.0 m` `simplifiedVegetation` 冠层，旨在演示两类植被源项在单补丁近壁单元上的兼容叠加运行，区别于 [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md) 中独立建立悬空树冠体几何的做法。两项输出经 `Merge` 汇入 `BF UMCF Properties` 的 `features_` 端口，初始比湿 `0.015 kg/kg`、参考气温 `30.0 °C`、最大稳态步数 `EndTime = 400`、进程数 `_n_procs_ = 1`（单进程确保 OpenFOAM v13 模块直接读取根 `constant/` 下的全部微气候属性字典），稳态欠松弛因子沿用 `p_rgh = 0.3`、其余变量 `0.5` 以稳定辐射热源与多植被源项的耦合求解。

`BF Turbulence Model` 使用标准 k-ε 模型与 `nut_max_coeff_ = 1e6`。把均匀入口名 `inlet_xmin` 接入 `BF UMCF Properties.humidity_reference_`，求解器内部以入口为基准计算比湿差。落盘和后处理仍使用实际比湿。这样可以减少近均匀场中两个相近数值相减造成的精度损失。

将 `BF UMCF Properties` 输出的模型接到 `BF Apply HB Radiance` 的 `_model`，`HB Annual Irradiance` 的 `results` 接到 `_res_file`。组件从结果列表中选出六份 `.ill` 文件。用 `Target Patches` 指定六个目标补丁，`_hoy_ = 1` 读取第二列，`_apply_umcf_ = True` 将辐射负荷传给 UMCF。

当 `Target Patches` 和结果文件数量相同时，组件按列表顺序配对。把 `irradiance` 接到面板，逐项核对结果顺序和第 2 节的表面均值。若南北两面数值对调，先检查 `.ill` 文件顺序与目标补丁的排列。只检查匹配数量，发现不了这种错位。

这里完成的是单向辐射耦合的第一条物理路径，传递对象为各补丁的传感器算术平均入射辐照度。以 `ground` 为例，`256` 个传感器读数先汇总为均值 `888.3 W/m²`。`BF Apply HB Radiance` 一方面按壁面默认太阳吸收率 `0.7` 将吸收热通量 $q_{\text{abs}} = 0.7 \times 888.3 = 621.8\text{ W/m}^2$ 写入 `WallBC.heat_flux_w_m2`，另一方面在 `_apply_umcf_ = True` 时将六张补丁的均值短波通量写入 `constant/solarLoadProperties`，由 `urbanMicroclimate` 的 `solarLoadMapModel`、`simpleGrass` 与 `simplifiedVegetation` 按近壁面元面积除以邻接单元体积（$A_f / V_c$）注入显焓与水汽输运方程。这一逐面均值化保留了不同朝向立面与地面的辐射反差，同一地面补丁内的逐点阴影变化则在平均过程中被平滑。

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

### 热湿源项激活、法向修正与归档数据前提界定

阅读本案求解结果时，须严格区分当前修正版画布的 `193` 步完全收敛记录与下文保留的 `150` 步归档对照数据集，两者的核心前提差异体现在传感器法向、辐射负荷数值与收敛程度三个方面。

当前修正版画布已在北墙与西墙通向 `HB Face` 的支路插入 `Flip` 翻转法向（使北墙测点外偏至 $y = 2.05\text{ m}$、西墙测点外偏至 $x = -2.05\text{ m}$），并启用 `humidityReferencePatch = inlet_xmin` 比湿差求解与 `nut_max_coeff_ = 1e6`。在此配置下，未加载外部辐射结果时求解器于第 `192` 步达到全部变量 `1e-4` 判据；使用北京气象文件按修正后外法向重算六面辐照度并接入后，北墙与西墙平均辐照度更新为 `325.1 W/m²` 与 `620.5 W/m²`（六面短波功率合计约 `1.95 MW`，受蒙特卡洛光线追踪随机采样影响存在轻微波动），求解器于第 `193` 步正常收敛停机，此时修正压力 `p_rgh`、显焓 `h` 与比湿 `w` 的初始残差分别降至 `5.76e-6`、`1.71e-6` 与 `3.91e-6`。

第 2 节的六面辐照度汇总表、本节下方的源项收支与残差演进表，以及第 6 节全部行人高度流场切片与分区统计，则统一取自未插入北墙和西墙 `Flip` 修正前的早期 `150` 步归档对照算例（北墙 `294.8 W/m²`、西墙 `597.1 W/m²`）。该归档对照记录用于演示辐射与多植被源项的耦合响应特征，而非 `193` 步完全收敛终态解。

在 `150` 步归档对照算例的求解日志中，`solarLoadModel metadata` 匹配到六张表面，总短波功率为 `1,956,060 W`。`simpleGrass` 在 `ground` 上释放水汽 `0.06835 kg/s`，对应潜热冷却功率 `170,874 W`。`simplifiedVegetation` 另给出 `70,217 W` 的净显热交换和 `0.10003 kg/s` 的水汽源项。

可以先核对草地的两列输出。将蒸发率乘以汽化潜热，$0.06835\times2.5\times10^6\approx170{,}875\ \mathrm W$，与日志记录的冷却功率在舍入精度内一致。水汽进入空气，潜热项从显热收支中扣除，因此两项符号相反。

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

到归档对照算例第 `150` 步时，速度分量和比湿的初始残差已低于 `1e-4`，但压力修正变量 `p_rgh` 的初始残差维持在 `2.09e-03`、显焓 `h` 为 `2.50e-04`、耗散率 $\varepsilon$ 为 `2.01e-04`，尚未达到全面收敛判据。因此若需获取严谨定量设计值，应直接运行带有 `Flip` 法向修正的当前画布至第 `193` 步停机并重新采样。

## 5. 空气场采样与日照条件下的平均辐射温度

![室外太阳 MRT 计算、空间 UTCI 评估与双图层预览局部画布](assets/workflow-03-outdoor-umcf-hb-radiance/gh_snippet_05_solar_mrt_utci_preview.png)

后处理阶段将地面 $z = 0.0\text{ m}$ 处的 `48 × 32` 规则网格经 `BF Post Probe Grid` 沿 `+Z` 抬升 `1.5 m` 至行人高度，提取 `U`、`T` 与 `w` 三场（共 `1,536` 点，亭体内部 `36` 点按原索引置空，有效流体点 `1,500` 个）。`BF Run PostProcess` 输出结果后送入 `BF Load Probe Result` 加载物理场与风速矢量。该组件的 `color_mode_` 端口提供 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波四种显示模式（本案采用 `1`），并与 `LB Color Range` 索引 `1` 对应的 `Nuanced` 连续色带（区别于索引 `0` 的 `Original` 色带）联动着色。

另一条独立物理路径（路径二）由 `LB Import EPW` 读取同一份北京 TMYx 气象文件。用 `LB Apply Analysis Period` 截取 7 月 21 日 12 时至 14 时的干球温度、法向直射辐射、水平散射辐射与水平红外辐射，接入 `LB Outdoor Solar MRT`。所选小时的法向直射辐射为 `845 W/m²`，水平散射辐射为 `134 W/m²`。

用 `LB Deconstruct Data` 和 `List Item` 取出 13 时对应的空间均一日照平均辐射温度 `63.07 °C`，接到 `BF Spatial UTCI` 的 `_mrt_c_`。这条连线为全部行人测点提供无遮挡日照条件下的同一平均辐射温度，与路径一求出的逐点非均匀风速、气温和湿度组合成空间 UTCI。通过 `Stream Filter` 与 `LB Preview VisualizationSet` 切换图层时，UTCI 的空间梯度反映的是空气动力学与热湿羽流分异，不可将 UTCI 色带直接解读为亭体实测阴影轮廓。

## 6. 行人高度的风速、温湿度与 UTCI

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

入口水汽含量为 `0.01500 kg/kg`，上游参考区平均为 `0.01524 kg/kg`，背风尾流区为 `0.01556 kg/kg`。同一背风区的平均水平风速为 `0.874 m/s`，低于参考区的 `1.927 m/s`。这些读数与水汽在低速尾流内积聚的现象一致。要分别估计草地与冠层的贡献，可保持同一辐射输入，逐项切换蒸散源后比较相同点位。

全平面 UTCI 从 `37.30 °C` 到 `48.31 °C`，相差 `11.01 °C`。以区域均值比较，背风区为 `43.08 °C`，比上游参考区的 `38.74 °C` 高 `4.34 °C`。这两项统计分别描述极端点之间和典型区域之间的差异。两区使用相同的平均辐射温度，因此应结合风速、气温和湿度解释差异。

`1,500` 个有效点中，`187` 点为 `Strong Heat Stress`，`1,301` 点为 `Very Strong Heat Stress`，背风处另有 `12` 点为 `Extreme Heat Stress`。若要进一步求解墙体和土壤的蓄热过程，可参阅[街谷墙体与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)与[空气和土壤共轭传热](Case-UMCF-04-MultiRegion-CHT.md)。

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

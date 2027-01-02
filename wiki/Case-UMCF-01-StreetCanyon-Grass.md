# 街谷草地微气候与太阳辐射热源模拟

草地蒸散会消耗热量，为什么草地上方的空气仍比来流更热？在两栋建筑围成的街谷里，墙面与地面同时吸收短波辐射，水汽和热量又随回流重新分布。要判断草地的作用，既要核对它释放了多少水汽，也要追踪这些水汽被气流带到哪里。

本例的街谷宽度与建筑高度相近。越过屋顶的西风带动谷内回流，建筑两端的开口又允许侧向气流进入。沿谷底看风向，可以判断水汽可能的输运路径。再对照两端和中轴的风速，便能解释为什么同一块草地上方的湿度并不均匀。

打开 Grasshopper 案例 [`UMCF_01_streetCanyon_CFD_grass.gh`](../examples/grasshopper/umcf/UMCF_01_streetCanyon_CFD_grass.gh)，先核对 `canyon_grass` 的表面属性和窄缝网格，再读取蒸散功率、行人高度的温湿度与 UTCI。本次记录中有一项网格检查未通过，第 4 节给出了问题所在的位置。

相较于仅考虑空气绕流的 [街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md)，本算例在单一流体域内并行引入草地蒸腾与短波太阳辐射源项。

## 1. 街谷物理构型与控制方程

### 几何构型与风洞尺寸

本算例包含两栋平行矩形建筑围合而成的三维对称街谷。上游建筑 `bldg_upwind` 占据空间 $x \in [0, 10]\text{ m}$、 $y \in [0, 30]\text{ m}$ 与 $z \in [0, 10]\text{ m}$。下游建筑 `bldg_downwind` 占据 $x \in [20, 30]\text{ m}$、 $y \in [0, 30]\text{ m}$ 与 $z \in [0, 10]\text{ m}$。

两栋建筑高度均为 $H = 10.0\text{ m}$，顺风向厚度为 `10.0 m`，展向长度 $L = 30.0\text{ m}$。中间通道净宽 $W = 10.0\text{ m}$，对应高宽比 $H/W = 1.0$ 与长高比 $L/H = 3.0$。依据 Oke（1988）的城市街谷流态划分准则， $H/W \approx 1.0$ 位于尾流干涉流与滑行流的过渡区。来流越过上游屋顶后倾向于在街谷内卷起单一主回流涡，并从 $y = 0\text{ m}$ 与 $y = 30\text{ m}$ 两侧端面吸入角部通风射流。

街谷底部铺设一块抬升草地垫层 `canyon_grass`，坐标范围为 $x \in [10.5, 19.5]\text{ m}$、 $y \in [1.0, 29.0]\text{ m}$ 与 $z \in [0.0, 0.65]\text{ m}$。草地垫层长 `28.0 m`、宽 `9.0 m`、厚 `0.65 m`。将其构造为 `0.65 m` 厚的闭合台基，可在 `4.0 m` 背景网格与 `2` 至 `3` 级局部加密下提供实体厚度，防止过薄面元在贴体捕捉阶段被体网格吞并或产生极端扭曲。

入口边界 `inlet_xmin` 施加正西风对数律大气边界层剖面，气象风向为 `270°`，沿 $+X$ 方向垂直吹向街谷。参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处参考风速 $U _ {\text{ref}} = 5.0\text{ m/s}$，地表粗糙长度 $z_0 = 0.03\text{ m}$，地面基准高程 $z _ {\text{ground}} = 0.0\text{ m}$。来流气温为 $T _ {\text{in}} = 303.15\text{ K}$，即 `30.0 °C`，初始水汽比湿为 $w_0 = 0.0085\text{ kg} _ v/\text{kg} _ a$，对应相对湿度约 `31.6%`。

依据 COST 732 准则 Franke 等（2007），建筑群迎风投影宽 `30.0 m`、高 `10.0 m`，迎风投影面积为 `300.0 m²`。若按常规 $5H = 50\text{ m}$ 布置侧向间距，风洞断面为 `130 m` 宽、`60 m` 高，阻塞率达 `3.85%`，超出 `3.0%` 限值。

自动建洞组件据此将两侧及上游净空扩展至 `68.33 m`，下游保留 $15H = 150.0\text{ m}$。最终风洞覆盖 $x \in [-68.33, 180.0]\text{ m}$、 $y \in [-68.33, 98.33]\text{ m}$ 与 $z \in [0.0, 60.0]\text{ m}$，长 `248.33 m`、宽 `166.67 m`、高 `60.0 m`，横截面积 `10,000.0 m²`，阻塞率为 `3.00%`。

### 流动与传热传质方程

本地微气候模块 `urbanMicroclimate` 继承自 OpenFOAM Foundation v13 流体模块 `fluid`，采用 `heRhoThermo` 显焓热力学模型与 `incompressiblePerfectGas` 状态方程，依据参考压强 $p_{\text{ref}}$ 与局地空气温度更新密度 $\rho = p_{\text{ref}} / (R_a T)$ 以描述热浮力效应。湍流闭合选用配合大气粗糙壁面函数 `nutkAtmRoughWallFunction` 的标准 $k\text{-}\varepsilon$ 模型。在稳态 SIMPLE 框架下，求解器联立求解质量、动量、显焓 $h$、水汽比湿 $w$ 以及湍动能 $k$ 与耗散率 $\varepsilon$ 输运方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right]$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + S_{h,\text{solar}} + S_{h,\text{grass}}, \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot (D_{\text{eff}} \nabla w) + S_{w,\text{grass}}$$

$$\nabla \cdot (\rho \mathbf{u} k) = \nabla \cdot \left[\left(\mu + \frac{\mu_t}{\sigma_k}\right)\nabla k\right] + P_k - \rho \varepsilon, \qquad \nabla \cdot (\rho \mathbf{u} \varepsilon) = \nabla \cdot \left[\left(\mu + \frac{\mu_t}{\sigma_\varepsilon}\right)\nabla \varepsilon\right] + C_{\varepsilon 1}\frac{\varepsilon}{k}P_k - C_{\varepsilon 2}\rho\frac{\varepsilon^2}{k}$$

上述方程组采用统一的质量基动态扩散率量纲体系。动量方程中的有效动力黏度为 $\mu_{\text{eff}} = \mu + \mu_t$，其中湍流动力黏度 $\mu_t = \rho \nu_t = \rho C_\mu k^2 / \varepsilon$，单位均为 $\text{kg/(m}\cdot\text{s)}$，修正压力定义为 $p_{\text{rgh}} = p - \rho \mathbf{g} \cdot \mathbf{x}$。在低马赫数室外微气候流动中，能量方程里的动能输运与重力做功项量级远小于热源与显焓对流，显焓方程中的 $\alpha_{\text{eff}}$ 为质量基动态有效热扩散率，其表达式为

$$\alpha_{\text{eff}} = \frac{\mu}{\text{Pr}} + \frac{\mu_t}{\text{Pr}_t} = \frac{\kappa}{c_p} + \frac{\rho \nu_t}{\text{Pr}_t} \qquad \left[\text{kg/(m}\cdot\text{s)}\right]$$

由此显焓对流项 $\nabla \cdot (\rho \mathbf{u} h)$、扩散项 $\nabla \cdot (\alpha_{\text{eff}} \nabla h)$ 与体积热源项 $S_{h,\text{solar}}$、$S_{h,\text{grass}}$ 的量纲严格统一为 $\text{W/m}^3$。与之对应，水汽比湿方程中的动态有效质量扩散率定义为

$$D_{\text{eff}} = \rho D_m + \frac{\mu_t}{\text{Sc}_t} = \rho D_m + \frac{\rho \nu_t}{\text{Sc}_t} \qquad \left[\text{kg/(m}\cdot\text{s)}\right]$$

式中水汽分子扩散系数 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$，湍流施密特数 $\text{Sc}_t = 0.7$。该约定使 $D_{\text{eff}}$ 与 $\alpha_{\text{eff}}$ 以及湍流输运扩散系数 $\mu + \mu_t / \sigma_k$、$\mu + \mu_t / \sigma_\varepsilon$ 保持完全一致的量纲，确保比湿方程各项统一为 $\text{kg}/(\text{m}^3\cdot\text{s})$。标准 $k\text{-}\varepsilon$ 模型默认闭合系数为 $C_\mu = 0.09$、$C_{\varepsilon 1} = 1.44$、$C_{\varepsilon 2} = 1.92$、$\sigma_k = 1.0$、$\sigma_\varepsilon = 1.3$，其中 $P_k$ 为平均速度梯度产生的湍动能剪切生成率。

### 辐射负荷与草地蒸腾源项

本算例在 `canyon_grass`、`bldg_upwind` 与 `bldg_downwind` 三个表面补丁施加太阳短波辐射负荷 $I_{\text{solar}} = 600.0\text{ W/m}^2$，对应夏季中午前后晴朗天气下的典型短波辐照度背景。在有限体积离散中，`solarLoadMapModel` 对每个受照边界面元 $f$（面积为 $A_f$，单位 $\text{m}^2$）计算单面元短波注入功率 $Q_{\text{sol},f} = I_{\text{solar}} A_f$（单位 $\text{W}$），并将其直接累加至邻接近壁控制体 $c$ 的离散能量方程右端；折算回微分控制方程时，控制体 $c$（体积为 $V_c$，单位 $\text{m}^3$）内的短波体积热源为邻接全部受照边界面元集合 $\mathcal{F}_{\text{sol}}(c)$ 的功率之和除以控制体体积。

$$Q_{\text{sol},f} = I_{\text{solar},f} A_f \quad [\text{W}], \qquad S_{h,\text{solar},c} = \frac{1}{V_c} \sum_{f \in \mathcal{F}_{\text{sol}}(c)} Q_{\text{sol},f} \quad [\text{W/m}^3]$$

在 `canyon_grass` 补丁上，正值短波负荷 $I_{\text{solar}} > 0$ 会激活 `simpleGrass` 蒸腾子模型。模型依据草高 $h_{\text{grass}} = 0.1\text{ m}$ 与邻接近壁单元风速幅值 $|\mathbf{u}_c|$ 计算空气动力学阻力 $r_a$，再结合夏季典型城市草地气孔阻力 $r_s = 200\text{ s/m}$、叶面积指数 $\text{LAI} = 2.0$ 与土壤含水率 $\theta_{\text{soil}} = 0.5$ 求得传质系数 $h_{cm}$。

$$r_a = 131.035\sqrt{\frac{\max(h_{\text{grass}},\thinspace 0.01)}{\max(|\mathbf{u}_c|,\thinspace \epsilon_{\text{small}})}} \quad [\text{s/m}], \qquad h_{cm} = \frac{\rho_a R_a}{p R_v (r_a + r_s)} \quad \left[\text{kg/(m}^2\cdot\text{s}\cdot\text{Pa)}\right]$$

近壁单元饱和水汽压 $p_{v,\text{sat}}(T_c)$（单位 $\text{Pa}$）采用 Hyland-Wexler 液态水饱和水汽压关联式按绝对温度 $T_c$（单位 $\text{K}$）计算，当地水汽分压由湿空气分压关系 $p_v(w_c) = p w_c / (R_a / R_v + w_c)$ 确定（其中 $R_a / R_v \approx 0.621944$）。由此逐面元计算草地单面元蒸散水汽质量流率 $\dot{m}_{v,f}$ 与潜热冷却功率 $Q_{\text{lat},f}$。

$$\dot{m}_{v,f} = 0.5\thinspace\theta_{\text{soil}}\thinspace\text{LAI}\thinspace h_{cm}\max\left(p_{v,\text{sat}}(T_c) - p_v(w_c),\thinspace 0\right) A_f \quad [\text{kg/s}], \qquad Q_{\text{lat},f} = -\lambda \dot{m}_{v,f} \quad [\text{W}]$$

在有限体积矩阵装配时，$\dot{m}_{v,f}$ 与 $Q_{\text{lat},f}$ 分别累加至邻接近壁控制体 $c$ 的比湿与显焓方程右端，对应的微分方程体积水汽源项与体积潜热汇项为

$$S_{w,\text{grass},c} = \frac{1}{V_c}\sum_{f \in \mathcal{F}_{\text{grass}}(c)} \dot{m}_{v,f} \quad \left[\text{kg/(m}^3\cdot\text{s)}\right], \qquad S_{h,\text{grass},c} = \frac{1}{V_c}\sum_{f \in \mathcal{F}_{\text{grass}}(c)} Q_{\text{lat},f} = -\lambda S_{w,\text{grass},c} \quad [\text{W/m}^3]$$

上述公式中，经验常数 `131.035` 具有量纲 $\text{s}^{1/2}/\text{m}$，源自叶片与低矮冠层层流边界层传质关联式；前沿系数 `0.5` 代表有效蒸发面积与单面气孔通量的经验折减因子。模型内置参考热物性取标准大气压 $p = 101{,}325\text{ Pa}$、参考空气密度 $\rho_a = 1.225\text{ kg/m}^3$、干空气气体常数 $R_a = 287.042\text{ J/(kg}\cdot\text{K)}$、水汽气体常数 $R_v = 461.524\text{ J/(kg}\cdot\text{K)}$ 以及汽化潜热 $\lambda = 2.5 \times 10^6\text{ J/kg}$。草地近壁控制体同时承受 `600.0 W/m²` 短波辐射加热与蒸腾潜热吸收，其净微气候效应由局地风速、水汽压差与壁面辐射受热共同决定。

### 室外热舒适计算模型

`BF Spatial UTCI` 在每个有效探针点读取三维速度矢量 $\mathbf{u}$、空气温度 $T_a$ 与水汽比湿 $w$，先经湿空气分压公式 $e = p w / (0.621945 + w)$ 与 WMO 液态水饱和水汽压 $e_s(T_a)$ 换算相对湿度 $\text{RH} = 100 \times e / e_s(T_a)$，再代入 Bröde 等（2012）的六阶 UTCI 多项式。该多项式以 `10 m` 参考风速为输入，而画布采样平面位于 `1.5 m` 行人高度。按本例粗糙长度 $z_0 = 0.03\text{ m}$ 的中性对数风廓线，两高度风速比值为

$$\frac{\ln((10 + z_0)/z_0)}{\ln((1.5 + z_0)/z_0)} \approx 1.48$$

画布沿用接近该理论比值的默认风速折算系数 `1.5`，并施加下限约束 $v_{10} = \max(0.5,\thinspace 1.5\lVert\mathbf{u}\rVert)$（单位 $\text{m/s}$）。各点采用统一的平均辐射温度 `_mrt_c_ = 45.0 °C`，地表短波负荷通过空气温湿度场作用于计算结果，人体辐射环境则由 `_mrt_c_` 独立给定。气象数据与逐点辐射温度的耦合接入方式见 [室外辐射联算](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)。

## 2. 几何边界与大气边界层设置

### 建筑与草地垫层边界

在米制单位的 Rhino 8 文档中打开 [`UMCF_01_streetCanyon_CFD_grass.gh`](../examples/grasshopper/umcf/UMCF_01_streetCanyon_CFD_grass.gh) 后，全部运行开关默认设为 `False`。画布第一组左侧完成建筑、草地垫层以及共享大气边界层的语义封装。

![街谷建筑草地边界定义与大气边界层输入 Grasshopper 局部画布](assets/umcf-01-streetcanyon-grass/gh_snippet_01_canyon_faces_and_abl.png)

上方支路将闭合建筑网格体 `bldg_boxes` 接入第一枚 `BF Face` 的 `_geo` 端口。多行面板在 `_name_` 端口顺序赋值 `bldg_upwind` 与 `bldg_downwind`，`_type_` 设为 `Building`。表面加密级别 `_refine_min_` 与 `_refine_max_` 分别设为 `1` 和 `2`，开关 `As mesh` 置为 `True` 接入 `_as_mesh_` 端口以保留封闭体补丁。

下方支路将闭合草地台基网格 `canyon_grass` 接入第二枚 `BF Face`。其补丁名设为 `canyon_grass`，类型设为 `Ground`，表面加密级别提高至 `2` 至 `3` 级以分辨 `0.65 m` 厚的草地垫层。两条支路共用同一枚默认无滑移 `BF Boundary Condition` 对象，其类型为 `WallBC`，同时接入两枚组件的 `_bc_` 端口。

### 大气边界层来流定义

画布右侧的 `BF ABL Inlet` 集中管理室外气象与热湿边界参数。五个紧凑面板依次输入参考风速 `_wind_speed_ = 5.0`、来流风向 `_wind_dir_ = 270.0`、粗糙长度 `_z0_ = 0.03`、环境气温 `_temp_c_ = 30.0` 以及初始水汽比湿 `_humidity_ = 0.0085`。

参考高度与地面高程沿用默认值 `10.0 m` 和 `0.0 m`。组件输出的 `bc` 对象作为全算例唯一的气象真值源向下游传递，确保风洞、基础模型与求解器中的温湿度边界保持一致。

### 三维构型与平面拓扑对照

下方两张图通过 Ladybug Tools 无头管线导出街谷三维轴测构型图与 `XY` 平面拓扑图，用于核对建筑体块、草地垫层、西风来流与 `Z = 1.5 m` 行人采样平面的空间位置关系。

![街谷建筑草地垫层与行人采样框三维轴测图](assets/umcf-01-streetcanyon-grass/geom_bc_iso.svg)

![街谷高宽比草地范围与行人采样网格平面拓扑图](assets/umcf-01-streetcanyon-grass/geom_site_plan.svg)

图中两栋 `10 m` 乘 `30 m` 乘 `10 m` 建筑围合出 $H/W = 1.0$ 对称街谷，居中绿色块体为 `9.0 m` 乘 `28.0 m` 乘 `0.65 m` 草地垫层 `canyon_grass`。贯穿街谷中轴 $y = 15.0\text{ m}$ 的剖切线标示后文网格 `XZ` 截面位置。橙色矩形框标示行人采样平面 `probe_z1.5m`，覆盖 $x \in [-5, 50]\text{ m}$、 $y \in [2, 28]\text{ m}$，横向与纵向网格数为 `55` 乘 `26`。

## 3. 设置风洞、短波负荷与草地蒸散

### 自动风洞与局部加密配置

第一组后半段至第二组左端负责构建满足阻塞率要求的风洞计算域、配置 `snappyHexMesh` 加密策略并生成基础 UMCF 模型。

![自动化风洞网格设置与模型装配 Grasshopper 局部画布](assets/umcf-01-streetcanyon-grass/gh_snippet_02_wind_tunnel_and_model.png)

合并后的 `bldg_upwind`、`bldg_downwind` 与 `canyon_grass` 接入 `BF Wind Tunnel` 的 `_faces` 端口。上游 `BF ABL Inlet` 输出的 `bc` 连入 `wind_` 端口，面板 `CellSize [m]` 将背景网格步长 `_cell_size_` 设为 `4.0`。组件自动将断面扩展至 `166.67 m` 乘 `60.0 m`，阻塞率锁定为 `3.00%`。

组件同时将 `30.0 °C` 入口气温、`0.0085 kg/kg` 初始比湿与 `z0 = 0.03 m` 粗糙地面赋给外围六个补丁。六个补丁为 `inlet_xmin`、`outlet_xmax`、`side_ymin`、`side_ymax`、`ground` 与 `top`。流体保留点输出为 `loc_in_mesh = (15.0, 15.0, 35.0)`。

中段 `BF SnappyHexMesh Settings` 接收 `block_mesh` 与 `loc_in_mesh`，保持默认的 `castellated` 与 `snap` 阶段开启。面板 `Cells Between` 将不同加密级别间的缓冲层数 `_cells_between_` 设为 `2`。

右端 `BF Model` 汇集九个边界表面与网格配置，设定 `_study_type_ = umcf` 与 `_name_ = umcf_street_canyon_grass`，输出基础模型。

### 草地蒸腾与短波热源并行挂载

第二组通过两路独立的属性定义机制将草地覆被与太阳短波辐射叠加到同一补丁上，无需手工修改 OpenFOAM 字典。

![草地蒸腾与太阳短波热源并行装配 Grasshopper 局部画布](assets/umcf-01-streetcanyon-grass/gh_snippet_03_umcf_grass_and_solar.png)

上方支路调用第一枚 `BF UMCF Surface Props` 定义草地蒸腾覆被。面板 `Grass Patches` 指定补丁名 `canyon_grass` 接入 `_patches`，`_land_cover_` 设为 `grass`。

参数面板分别设置草高 `_grass_height_ = 0.1`、叶面积指数 `_lai_ = 2.0` 与土壤含水率 `_moisture_ = 0.5`，对应底层 `constant/grassProperties` 中的 `simpleGrass` 模型。

下方支路调用第二枚 `BF UMCF Surface Props` 声明短波辐射负荷。多行面板 `Solar Patches` 指定 `canyon_grass`、`bldg_upwind` 与 `bldg_downwind` 三个补丁，`_land_cover_` 设为 `solar_load`。

面板 `Solar [W/m2]` 将短波通量 `_solar_flux_` 设为 `600.0`，对应 `constant/solarLoadProperties` 的 `metadata` 映射模式。两条支路输出经原生 `Merge` 合并后接入 `BF UMCF Properties` 的 `features_` 端口。

将基础模型接入 `BF UMCF Properties` 的 `_model` 端口，初始比湿与参考气温分别设为 `0.0085 kg/kg` 和 `30.0 °C`，当前画布迭代上限 `End Iter` 设为 `800`。同时经由 `BF Turbulence Model` 将 `nut_max_coeff_` 设为 `1e6` 后接入 `turbulence_` 端口，把 OpenFOAM v13 `constant/momentumTransport` 中的湍流运动黏度上限 $\nu_t \le \text{nutMaxCoeff}\cdot\nu$ 放宽至适配室外大气边界层的量级，防止高雷诺数外流中的湍流黏度与热湿扩散被过低阈值截断。稳态收敛停机判据设定为修正压力、各速度分量、显焓、比湿与湍流量的初始残差全部降至 `1e-4` 以下。

组件返回独立模型副本，自动配置 `urbanMicroclimate` 单区域求解器、标准 $k\text{-}\varepsilon$ 粗糙壁面湍流模型与 `heRhoThermo` 热物性。稳态欠松弛因子设定为 `p_rgh = 0.3`，`U`、`h`、`w`、`k` 与 `epsilon` 均为 `0.5`。对压差场施加更强的欠松弛可有效抑制速度与压力耦合震荡，其余输运量取 `0.5` 则能在强太阳辐射与浮力源项耦合下兼顾迭代稳定性与推进速率。

## 4. 草地边缘的网格质量与求解记录

### 检核流程与纵剖网格

第三组与第四组前半段串联起边界着色预览、模型规则校验、建网求解执行以及网格切片检核链路。

![模型校验、UMCF 求解启动与网格纵剖面检核 Grasshopper 局部画布](assets/umcf-01-streetcanyon-grass/gh_snippet_04_validate_and_run_umcf.png)

上游 `UMCF Model` 分流至三条并行支路。第一支路接入 `BF Visualize by BC` 在 Rhino 视口按边界类型着色检查九个补丁。第二支路接入 `BF Validate Model` 并在 `Validate = True` 下核查几何闭合性与边界完整性。第三支路接入 `BF Run UMCF` 的 `_model` 端口，布尔开关 `Run study` 同步控制 `_write` 与 `run_` 端口。其中 `run_` 支持三态控制，`0` 或 `False` 表示仅写出算例文件，`1` 或 `True` 表示弹出交互式终端监控窗口并支持运行期按键干预，`2` 表示静默后台执行以便参数化批处理。

将 `Run study` 设为 `True` 后，`BF Run UMCF` 顺序执行 `blockMesh`、`surfaceFeatures`、`snappyHexMesh -overwrite` 与 `foamRun -solver urbanMicroclimate` 定常求解。

下游 `case_dir` 接入 `BF Check Mesh` 与 `BF Load Mesh`。`BF Load Mesh` 配合过点 `(15, 15, 5)`、法向 `(0, 1, 0)` 的 `Slice XZ` 平面剖切街谷中轴面。下方两图展示相同 $y = 15.0\text{ m}$ 纵剖面的 ParaView 无头渲染全风洞与局部加密网格。

![过街谷中轴面的全风洞 XZ 纵剖计算网格 ParaView 无头渲染图](assets/umcf-01-streetcanyon-grass/mesh_full.png)

![街谷内部与草地垫层局部加密 XZ 纵剖细节网格 ParaView 无头渲染图](assets/umcf-01-streetcanyon-grass/mesh_zoom.png)

### 网格统计与扭曲度定位

剖面网格显示 `4.0 m` 均匀背景六面体单元在靠近两栋 `10 m` 建筑时依次加密至 `1` 级 `2.0 m` 与 `2` 级 `1.0 m`。街谷底部 `canyon_grass` 垫层上方进一步加密至 `3` 级 `0.5 m`，以贴合 `0.65 m` 厚的草地台基。经 `checkMesh` 统计的网格质量指标与九个边界补丁面数列于下方两表。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `50,299` |
| 六面体单元数 | `48,447` |
| 多面体过渡单元数 | `1,852` |
| 总面数 | `159,453` |
| 内部面数 | `147,170` |
| 总顶点数 | `59,147` |
| 最大非正交角 | `47.812°` |
| 平均非正交角 | `5.727°` |
| 最大扭曲度 | `4.887` |
| 最大长宽比 | `4.201` |
| 最小单元体积 | `0.016858 m³` |
| 总流体体积 | `2,477,150 m³` |
| 失败检查数 | `1` |
| 高扭曲度面数 | `50` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet_xmin` | `patch` | `630` |
| `outlet_xmax` | `patch` | `630` |
| `side_ymin` | `symmetryPlane` | `945` |
| `side_ymax` | `symmetryPlane` | `945` |
| `ground` | `wall` | `3,092` |
| `top` | `symmetryPlane` | `2,646` |
| `bldg_upwind` | `wall` | `1,030` |
| `bldg_downwind` | `wall` | `1,095` |
| `canyon_grass` | `wall` | `1,270` |

> [!NOTE]
> `checkMesh` 检出最大扭曲度 `4.887`，超出默认阈值 `4.0`，共有 `50` 个高扭曲度面写入 `skewFaces` 集合。从几何与网格尺度对照来看，草地台基两侧边缘位于 $x = 10.5\text{ m}$ 与 $x = 19.5\text{ m}$，距两栋建筑基座 $x = 10.0\text{ m}$ 与 $x = 20.0\text{ m}$ 仅留 `0.5 m` 宽窄缝，恰好等于 `4.0 m` 背景网格经 `3` 级加密后的单层最小单元尺度 $4.0 / 2^3 = 0.5\text{ m}$。在 `_cells_between_ = 2` 过渡约束下，`snappyHexMesh` 贴体捕捉阶段在窄缝底角被迫生成单层楔形多面体单元，使局部面心显著偏离相邻单元中心连线，形成这批集中分布于两条底缝的高扭曲度面。

针对上述诊断结果，在画布中可先由 `BF Check Mesh` 核对失败条目，再由 `BF Load Mesh` 放大审视草地底缘。若需维持既有几何边界，应在两条 `0.5 m` 窄缝处增设局部加密盒或加密背景网格，并重新核验 `skewFaces` 数量与分布。若改为调整垫层厚度或贴齐建筑基座以消除窄缝，则须同步记录有效草地面积与离地采样净高的改变，避免将几何构型差异混同为纯粹的网格离散误差。

### 收敛条件界定与早期基线通量记录

本案例画布先后经历两套控制条件配置，在解读下文数据与切片时需严格区分二者的计算边界。当前画布采用 `End Iter = 800`、`nut_max_coeff_ = 1e6` 以及全变量初始残差低于 `1e-4` 的完整收敛配置，在相同计算网格下于第 `508` 步满足全部停机判据。由于修改 `nut_max_coeff_` 会放宽湍流黏度上限并改变街谷内部动量扩散与热湿混合强度，两套配置对应的最终收敛流场属于不同的数值控制条件。

为保持与归档图件及历史日志的严格对应，本节下方的残差演进表、边界质量通量与短波蒸散功率核算，以及第 `6` 节展示的 `z = 1.50 m` 水平切片云图与分区统计，均取自早期未放宽湍流黏度上限的 `60` 步定常基线记录。该归档记录主要用于呈现街谷三维回流结构与多源项耦合机制；在开展工程尺度的行人风速与热舒适定量评估时，应直接运行当前画布直至第 `508` 步全收敛，并基于收敛场重新执行后置采样与 UTCI 评估。

在 `60` 步归档基线中，尽管窄缝底角存在局部高扭曲度面，但全局最大非正交角保持在 `47.8°`，`urbanMicroclimate` 稳定完成全部 `60` 步定常迭代。全流程总耗时 `24.53 s`，其中求解阶段 CPU 时间 `15.37 s`，墙钟时间 `22 s`。

日志显示 `solarLoadModel metadata` 成功映射 `3` 个补丁，总短波注入热功率为 `1,465.53 kW`。`grassModel simpleGrass` 映射 `canyon_grass` 补丁，初始步蒸腾潜热冷却功率为 `-33.44 kW`，释放水汽质量流 `0.01338 kg/s`，即 `13.38 g/s`。

取汽化潜热 $\lambda = 2.5 \times 10^6\text{ J/kg}$，由水汽释放率换算的冷却功率为 $0.01338 \times 2.5 \times 10^6 = 33{,}450\text{ W}$，与日志输出的 `-33.44 kW` 在有效数字舍入精度内吻合，印证了同一蒸散过程中显焓汇项与水汽源项的内部自洽。

| 求解变量 | 第 1 步残差 | 第 30 步残差 | 第 60 步残差 |
| :--- | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `6.38e-03` | `2.49e-03` |
| $U_y$ | `1.00e+00` | `2.01e-02` | `9.61e-03` |
| $U_z$ | `1.00e+00` | `1.02e-01` | `2.96e-02` |
| $p _ {\text{rgh}}$ | `8.48e-01` | `2.45e-01` | `1.18e-02` |
| $h$ | `1.00e+00` | `8.55e-03` | `4.31e-03` |
| $w$ | `1.00e+00` | `1.90e-04` | `1.57e-04` |
| $k$ | `1.00e+00` | `1.25e-02` | `7.06e-03` |
| $\varepsilon$ | `1.31e-01` | `2.29e-03` | `1.74e-03` |

第 `60` 步质量通量 `phi` 积分校核显示，入口 `inlet_xmin` 面积 `10,000 m²`，质量流量为 `-66,384.7 kg/s`。出口 `outlet_xmax` 面积同样为 `10,000 m²`，质量流量为 `+66,384.7 kg/s`。全局连续性瞬时误差为 `-9.75e-09`，累计误差为 `3.61e-06`。

## 5. 行人高度采样与 UTCI 预览

### 探针网格与物理场加载

第四组后半段至第六组构成解耦后置采样与热舒适预览管线，场量切换、矢量缩放与平均辐射温度调整均独立于流体求解执行。

![解耦行人高度采样、空间 UTCI 与 Ladybug Tools 预览 Grasshopper 局部画布](assets/umcf-01-streetcanyon-grass/gh_snippet_05_post_utci_preview.png)

上排链路将位于 $z = 1.50\text{ m}$ 的规则四边形网格 `probe_z1.5m` 接入 `BF Post Probe Grid` 的 `_geo` 端口。采样网覆盖 $x \in [-5.0, 50.0]\text{ m}$ 与 $y \in [2.0, 28.0]\text{ m}$，步长 `1.0 m`，规格 `55` 乘 `26`，共 `1,430` 个面心探针。多行面板 `Probe Fields` 指定提取 `U`、`T`、`w` 与 `p_rgh`。

输出的 `probe_cloud` 与 `BF Run UMCF` 的 `solution` 句柄汇入 `BF Run PostProcess`，由 `Run study` 触发后置采样并写出 `result_json`。

采样结果随后进入 `BF Load Probe Result`，值列表 `Field` 用于切换 `U`、`Uxy`、`T_C`、`T`、`w` 与 `p_rgh`。面板 `Arrows = 0.33` 连入 `vector_scale_` 端口控制水平风矢量箭头缩放比例。该组件的 `color_mode_` 端口支持四种显示模式，分别为 `0` 单元常色、`1` 连续平滑、`2` 保留格心值的连续插值与 `3` 邻域平滑滤波，本算例采用 `1` 以消除规则网格块状锯齿。

### 共享色标与热舒适图层

下排链路中，值列表 `Colors` 选中索引 `1` 对应的 `Nuanced` 连续色带，经 `LB Color Range` 与 `LB Legend Parameters` 生成统一色标。`BF Spatial UTCI` 接收 `BF Load Probe Result` 输出的 `result`，面板 `MRT [C]` 将 `_mrt_c_` 设为 `45.0`，风速折算系数保持默认 `1.5`，逐点计算相对湿度 `RH` 与空间 `UTCI`。

原生 `Stream Filter` 标签为 `Layer`，在值列表 `Show` 控制下切换通道 `0` 的 `Sampled field` 与通道 `1` 的 `UTCI / RH`。所选图层与建筑上下文几何一同接入 `LB Preview VisualizationSet`，并结合 `LB Legend 2D Parameters` 与下拉列表 `Metric` 输出视口图像。

## 6. 行人高度微气候与热舒适分析

### 切片图与分区统计

以下四张 $z = 1.50\text{ m}$ 切片图采用与画布一致的 `Nuanced` 色带、连续插值模式与俯视投影，经 Ladybug Tools 无头管线导出。水平风速图叠加了稀疏水平矢量箭头以标示回流与尾涡流向。落入 `bldg_upwind` 内的 `260` 个点位与落入 `bldg_downwind` 内的 `260` 个点位共计 `520` 点，均按原索引置空留白，其余 `910` 个有效流体点用于统计分析。

![行人高度水平风速 Uxy 分布与方向矢量切片图](assets/umcf-01-streetcanyon-grass/field_Uxy.svg)

![行人高度空气温度 T 分布切片图](assets/umcf-01-streetcanyon-grass/field_T.svg)

![行人高度水汽比湿 w 分布切片图](assets/umcf-01-streetcanyon-grass/field_w.svg)

![行人高度空间 UTCI 热舒适分布切片图](assets/umcf-01-streetcanyon-grass/field_UTCI.svg)

全平面 `910` 个有效点以及迎风前区 $x < 0\text{ m}$、街谷草地区 $x \in [10, 20]\text{ m}$、近尾流区 $x \in (30, 40]\text{ m}$ 与远尾流区 $x > 40\text{ m}$ 的定量统计汇总如下两表。

| 行人高度物理量 | 最小值 | 平均值 | 最大值 |
| :--- | :---: | :---: | :---: |
| 水平风速 $U _ {xy}$ | `0.099 m/s` | `0.961 m/s` | `2.537 m/s` |
| 三维风速大小 $\lVert\mathbf{U}\rVert$ | `0.119 m/s` | `1.010 m/s` | `2.765 m/s` |
| 空气温度 $T$ | `30.52 °C` | `31.54 °C` | `39.39 °C` |
| 水汽比湿 $w$ | `0.00850 kg/kg` | `0.00854 kg/kg` | `0.00888 kg/kg` |
| 相对湿度 $\text{RH}$ | `19.88%` | `29.66%` | `31.22%` |
| 空间 $\text{UTCI}$ | `31.17 °C` | `33.71 °C` | `40.14 °C` |

| 空间分区 | 有效点数 | 平均 $U _ {xy}$ | 平均 $u_x$ | 平均 $T$ | 平均 $w$ | 平均 $\text{UTCI}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 迎风前区 | `130` | `0.994 m/s` | `-0.310 m/s` | `31.36 °C` | `0.00850 kg/kg` | `33.35 °C` |
| 街谷草地区 | `260` | `1.154 m/s` | `-0.510 m/s` | `32.97 °C` | `0.00863 kg/kg` | `34.64 °C` |
| 近尾流区 | `260` | `0.971 m/s` | `-0.374 m/s` | `31.04 °C` | `0.00850 kg/kg` | `33.35 °C` |
| 远尾流区 | `260` | `0.740 m/s` | `+0.120 m/s` | `30.72 °C` | `0.00850 kg/kg` | `33.32 °C` |

### 三维绕流与回流特征

在迎风前区，来流受 `bldg_upwind` 阻滞并在中心线 $y = 15\text{ m}$ 附近减速形成近壁滞止回流，区域平均 $u_x$ 为 `-0.310 m/s`。绕过建筑两侧端面的气流加速至 `2.23 m/s`。

进入街谷后，两股侧向角部通风射流自 $y = 2\text{ m}$ 与 $y = 28\text{ m}$ 两侧涌入，紧贴下游建筑迎风面形成高达 `2.54 m/s` 的高速带。越顶主气流在腔体内卷起顺时针滑行回流涡，使街谷行人层平均 $u_x$ 转为 `-0.510 m/s`，局地最负值达 `-1.104 m/s`。

两股侧向射流在中轴 $y = 15\text{ m}$ 处迎面碰撞减速，在背风墙面与迎风墙面附近各自形成低风速静风核，最低水平风速为 `0.099 m/s`。越过下游建筑后，近尾流区维持对称水平回流尾涡，平均 $u_x$ 为 `-0.374 m/s`。至远尾流区气流逐步再附着，平均 $u_x$ 转正至 `+0.120 m/s`。

### 辐射加热与蒸腾增湿效应

迎风前区与尾流区未铺设草地，水汽比湿维持在来流基准 `0.00850 kg/kg`。在 `canyon_grass` 上方，`simpleGrass` 蒸腾持续注入水汽并在街谷中轴低速滞止区内形成增湿羽流。比湿峰值升至 `0.00888 kg/kg`，较背景高出 `+0.381 g/kg`，并随底部 `-X` 回流向 `bldg_upwind` 背风侧铺展。

三个补丁合计输入短波功率 `1,465.53 kW`。草地初始蒸散的冷却功率约为其 `2.3%`。第 `60` 步街谷平均气温为 `32.97 °C`，高于 `30.0 °C` 的来流。这个温差包含受热壁面、通风和蒸散的共同作用。若要量出蒸散本身带来的降温，可保留垫层几何和短波输入，仅关闭草地蒸散，再比较相同测点的气温与水汽含量。

沿 `bldg_upwind` 背风壁面形成连续的 `35 °C` 至 `37 °C` 热边界带，中轴 $y = 15\text{ m}$ 静风核心出现 `39.39 °C` 的局部最高气温。两端角部通风射流引入较凉来流空气，将该处气温维持在 `30.58 °C` 附近。

### 空间 UTCI 分异与应激等级

在 `30.0 °C` 气温背景与 `45.0 °C` 平均辐射温度条件下，全平面均进入热应激区间，但 `10 m` 宽的街谷内部仍出现 `8.97 °C` 的空间落差。

街谷中轴静风高温核心的 UTCI 达 `40.14 °C`，处于 `38 °C` 至 `46 °C` 的 `Very Strong Heat Stress` 区间。两侧角部射流带的强对流与较低气温将 UTCI 降至 `31.17 °C`，落入 `26 °C` 至 `32 °C` 的 `Moderate Heat Stress` 区间。

按 UTCI 热应激十级分类统计，全部 `910` 个有效流体点中有 `32` 点占 `3.5%` 处于 `Moderate Heat Stress`，`860` 点占 `94.5%` 处于 `Strong Heat Stress`，`18` 点占 `2.0%` 处于 `Very Strong Heat Stress`。另有 `520` 个建筑内部占位点标记为 `OutOfDomain`。

> [!NOTE]
> 本文归档的切片与分区统计取自 `CellSize = 4.0 m`、`_cells_between_ = 2` 及早期 `End Iter = 60` 步基线，该步次下 $U_z$ 与 $p_{\text{rgh}}$ 的初始残差仍位于 `1.18e-02` 至 `2.96e-02` 量级；当前画布已将上限调至 `End Iter = 800` 并设置 `nut_max_coeff_ = 1e6`，在第 `508` 步使全部变量残差降至 `1e-4` 以内。物理建模上，三块表面采用空间均匀的 `600.0 W/m²` 短波辐射热源，后处理阶段采用统一的背景平均辐射温度 `MRT = 45.0 °C`，未计入建筑相互遮挡引起的阴影反差及土壤内部蓄热吸湿响应。相关拓展建模可参阅 [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md)、[室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md) 以及 [街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)。

## 参考文献

- Oke, T. R. (1988). *Street design and urban canopy layer climate*. Energy and Buildings, 11(1–3), 103–113. DOI: [`10.1016/0378-7788(88)90026-6`](https://doi.org/10.1016/0378-7788(88)90026-6).
- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.
- Bröde, P., Fiala, D., Błażejczyk, K., Holmér, I., Jendritzky, G., Kampmann, B., Tinz, B., & Havenith, G. (2012). *Deriving the operational procedure for the Universal Thermal Climate Index (UTCI)*. International Journal of Biometeorology, 56(3), 481–494. DOI: [`10.1007/s00484-011-0454-1`](https://doi.org/10.1007/s00484-011-0454-1).
- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).

## 相关页面

- [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md)
- [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)
- [街谷纯空气域 CFD](Case-UMCF-Tutorial-01-StreetCanyon-CFD.md)
- [街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

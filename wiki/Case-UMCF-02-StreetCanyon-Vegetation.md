# 街谷树冠阻力与蒸散微气候

在街谷上方布置一条连续树冠，树下的风速会沿街保持一致吗？西风从屋顶越过街谷，近地气流却可以逆向返回。树冠下方留出的 `3 m` 净空又与街谷两端相通，侧向来流可以在这里汇合。读图时需要同时看气流方向和速度大小。

本例用悬空的实体包络表示树冠，在包络附近施加阻力和热湿源项。纵剖面用来识别冠下回流与上升气流，行人高度的水平面用来观察湿空气扩散到哪些位置。若要研究穿过枝叶内部的空气，可对照使用体积树冠的[街谷 HAM 教程](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)。

在 Grasshopper 案例 [`UMCF_02_streetCanyon_vegetation.gh`](../examples/grasshopper/umcf/UMCF_02_streetCanyon_vegetation.gh) 中，先检查 `tree_canopy` 的离地高度和属性，再将求解记录中的热湿源项与两张切片对应起来。[街谷草地](Case-UMCF-01-StreetCanyon-Grass.md)也采用相同的街谷高宽比，但辐射输入有所不同。

## 1. 物理问题与架空树冠控制方程

### 几何构型与风洞边界

本算例构建了一条沿 $Y$ 轴延伸 `30.0 m` 的对称城市街谷。上游建筑 `bldg_upwind` 占据 $x \in [0.0, 10.0]\text{ m}$、 $y \in [0.0, 30.0]\text{ m}$ 与 $z \in [0.0, 10.0]\text{ m}$。下游建筑 `bldg_downwind` 占据 $x \in [20.0, 30.0]\text{ m}$、 $y \in [0.0, 30.0]\text{ m}$ 与 $z \in [0.0, 10.0]\text{ m}$。两栋建筑高度均为 $H = 10.0\text{ m}$，间距 $W = 10.0\text{ m}$，高宽比 $H/W = 1.0$。

街谷中轴线上方布置一条架空行道树冠带 `tree_canopy`，覆盖 $x \in [13.5, 16.5]\text{ m}$、 $y \in [5.0, 25.0]\text{ m}$ 与 $z \in [3.0, 7.5]\text{ m}$。冠层宽 `3.0 m`、长 `20.0 m`、厚度 $H _ {\text{canopy}} = 4.5\text{ m}$。冠层底面距地保留 `3.0 m` 净空，使 $z = 1.5\text{ m}$ 行人活动层完整位于冠下通风廊道之中。

依据 COST 732 准则 Franke 等（2007），街谷组合体最大高度 $H = 10.0\text{ m}$，迎风投影宽 `30.0 m`，迎风投影面积为 `300.0 m²`。下游建筑与悬空树冠均位于上游建筑迎风投影内。自动建洞组件将计算域扩展至 $x \in [-68.33, 180.00]\text{ m}$、 $y \in [-68.33, 98.33]\text{ m}$ 与 $z \in [0.0, 60.00]\text{ m}$。风洞长 `248.33 m`、宽 `166.67 m`、高 `60.00 m`，横截面积 `10,000.0 m²`，阻塞率为 `3.00%`。

入口 `inlet_xmin` 施加正西风对数律大气边界层剖面，风向 `270°`，沿 $+X$ 方向垂直吹入街谷。参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处参考风速 $U _ {\text{ref}} = 5.0\text{ m/s}$，粗糙长度 $z_0 = 0.03\text{ m}$。来流气温为 $T _ {\text{in}} = 303.15\text{ K}$，即 `30.0 °C`，初始比湿 $w_0 = 0.0085\text{ kg} _ v/\text{kg} _ a$。

两栋建筑设为无滑移壁面。树冠 `tree_canopy` 设为滑移壁面，即 `No Slip = False`，以削弱刚性壁面黏性边界层对冠层外缘绕流的阻尼，气动阻力与蒸散源项集中由 `simplifiedVegetation` 控制。

### 流动与热湿输运方程

单区域求解器 `urbanMicroclimate` 继承自 OpenFOAM Foundation v13 `fluid` 模块，采用 `heRhoThermo` 显焓热力学模型与 `incompressiblePerfectGas` 浮力理想气体状态方程，湍流闭合采用带大气粗糙壁面函数 `nutkAtmRoughWallFunction` 的标准 $k\text{-}\varepsilon$ 模型。稳态工况下联立求解连续性、动量、显焓 $h$、空气水汽比湿 $w$ 以及湍动能 $k$ 与耗散率 $\varepsilon$ 输运方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right] + \mathbf{S}_U$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + S_{h,\text{solar}} + S_{h,\text{veg}}, \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot (D_{\text{eff}} \nabla w) + S_{w,\text{veg}}$$

$$\nabla \cdot (\rho \mathbf{u} k) = \nabla \cdot \left[\left(\mu + \frac{\mu_t}{\sigma_k}\right)\nabla k\right] + P_k - \rho \varepsilon, \qquad \nabla \cdot (\rho \mathbf{u} \varepsilon) = \nabla \cdot \left[\left(\mu + \frac{\mu_t}{\sigma_\varepsilon}\right)\nabla \varepsilon\right] + C_{\varepsilon 1}\frac{\varepsilon}{k}P_k - C_{\varepsilon 2}\rho\frac{\varepsilon^2}{k}$$

上述输运方程严格采用质量基动态扩散率量纲体系。动量方程中的有效动力黏度为 $\mu_{\text{eff}} = \mu + \mu_t$，其中 $\mu_t = \rho \nu_t = \rho C_\mu k^2 / \varepsilon$，单位均为 $\text{kg/(m}\cdot\text{s)}$。显焓方程中的 $\alpha_{\text{eff}}$ 为质量基动态有效热扩散率，比湿方程中的 $D_{\text{eff}}$ 为质量基动态有效质量扩散率，二者表达式与量纲完全对应。

$$\alpha_{\text{eff}} = \frac{\mu}{\text{Pr}} + \frac{\mu_t}{\text{Pr}_t} = \frac{\kappa}{c_p} + \frac{\rho \nu_t}{\text{Pr}_t}, \qquad D_{\text{eff}} = \rho D_m + \frac{\mu_t}{\text{Sc}_t} = \rho D_m + \frac{\rho \nu_t}{\text{Sc}_t} \qquad \left[\text{kg/(m}\cdot\text{s)}\right]$$

式中水汽分子扩散系数 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$，湍流施密特数 $\text{Sc}_t = 0.7$。在该约定下，显焓方程各项量纲统一为 $\text{W/m}^3$，比湿方程各项量纲统一为 $\text{kg}/(\text{m}^3\cdot\text{s})$。

在湍流闭合方面，需要依据 `urbanMicroclimate` 模块的源码实现明确其物理边界。`simplifiedVegetation` 模型仅在动量方程中向贴邻冠层补丁的控制体注入拖曳阻力源项 $\mathbf{S}_U$，未在 $k$ 与 $\varepsilon$ 输运方程中引入多孔体冠层文献常见的尾涡生成与短路耗散附加项（即未包含由经验系数 $\beta_p$、$\beta_d$、$C_{\varepsilon 4}$、$C_{\varepsilon 5}$ 参数化的 $S_k$ 与 $S_\varepsilon$ 源汇项）。因此，冠层阻力对湍流场的影响在本模型中通过改变局部速度剪切 $\nabla\mathbf{u}$ 进而间接作用于标准剪切生成项 $P_k$ 体现。

### 冠层拖曳阻力与蒸散源项

在贴邻 `tree_canopy` 补丁的近壁流体单元 $c$ 中，`simplifiedVegetation` 模型采用多孔冠层二次拖曳阻力关联式，按单元邻接的冠层边界面集合 $\mathcal{F}_{\text{veg}}(c)$ 累加体阻力系数，并通过 OpenFOAM 的半隐式算子 `fvm::SuSp` 写入动量方程左端对角元以增强迭代稳定性，对应微分动量方程右端的体积阻力汇项（对单面邻接单元）为

$$\mathbf{S}_U = -\rho C_d \thinspace\text{LAD}\thinspace |\mathbf{u}| \mathbf{u} \quad [\text{N/m}^3], \qquad \text{LAD} = \frac{\text{LAI}}{\max(H_{\text{canopy}},\thinspace 0.1)} = \frac{3.6}{4.5} = 0.8\text{ m}^2/\text{m}^3$$

式中默认拖曳系数 $C_d = 0.2$ 源自城市落叶乔木与行道树多孔冠层风洞及数值研究的常用经验取值（Gromke 等 2008）。当单元与多个冠层面元相邻时，源码按邻接面数逐面累加体阻力系数 $C_{\text{drag},c} = \sum_{f \in \mathcal{F}_{\text{veg}}(c)} C_d\thinspace\text{LAD}\thinspace\rho_c\max(|\mathbf{u}_c|,\thinspace\epsilon_{\text{small}})$（单位 $\text{kg}/(\text{m}^3\cdot\text{s})$），使 $\mathbf{S}_{U,c} = -C_{\text{drag},c}\mathbf{u}_c$ 保持严格的体积力密度量纲。

当 `tree_canopy` 施加正值短波辐射通量 $I_{\text{canopy}} = 700.0\text{ W/m}^2$ 时，求解器按邻接单元局地风速幅值 $|\mathbf{u}_c|$ 计算空气动力学阻力 $r_a$ 与传质系数 $h_{cm}$。

$$r_a = 131.035\sqrt{\frac{\max(H_{\text{canopy}},\thinspace 0.1)}{\max(|\mathbf{u}_c|,\thinspace\epsilon_{\text{small}})}} \quad [\text{s/m}], \qquad h_{cm} = \frac{\rho_a R_a}{p R_v (r_a + r_s)} \quad \left[\text{kg/(m}^2\cdot\text{s}\cdot\text{Pa)}\right]$$

饱和水汽压 $p_{v,\text{sat}}(T_c)$（单位 $\text{Pa}$）由 Hyland-Wexler 液态水关联式按近壁单元温度 $T_c$（单位 $\text{K}$）计算，当地水汽分压由 $p_v(w_c) = p w_c / (R_a / R_v + w_c)$ 确定。蒸散单面元质量流率 $\dot{m}_{v,f}$ 由水汽压差驱动，显热与潜热能量功率按 Beer-Lambert 短波吸收分数 $f_{\text{abs}} = 1 - e^{-0.6\thinspace\text{LAI}} \approx 0.8847$ 分配，其中源码固定消光系数 `0.6` 对应较密乔木冠层的经验衰减率，高于球形叶角均匀分布假设常用的 `0.5`。

$$\dot{m}_{v,f} = 0.5\thinspace\theta_m\thinspace\text{LAI}\thinspace h_{cm} \max\left(p_{v,\text{sat}}(T_c) - p_v(w_c),\thinspace 0\right) A_f \quad [\text{kg/s}]$$

$$Q_{\text{veg},f} = (1 - \theta_m)\left(1 - e^{-0.6\thinspace\text{LAI}}\right) I_{\text{canopy}} A_f - \lambda \dot{m}_{v,f} \quad [\text{W}]$$

在有限体积离散方程装配中，单面元水汽流率 $\dot{m}_{v,f}$、冠层净热功率 $Q_{\text{veg},f}$ 以及受照补丁短波功率 $Q_{\text{sol},f} = I_{\text{solar},f} A_f$（单位 $\text{W}$）分别累加至邻接近壁控制体 $c$ 的方程右端。除以控制体体积 $V_c$（单位 $\text{m}^3$）后，对应微分控制方程中的体积源项为

$$S_{w,\text{veg},c} = \frac{1}{V_c}\sum_{f \in \mathcal{F}_{\text{veg}}(c)} \dot{m}_{v,f} \quad \left[\text{kg/(m}^3\cdot\text{s)}\right], \qquad S_{h,\text{veg},c} = \frac{1}{V_c}\sum_{f \in \mathcal{F}_{\text{veg}}(c)} Q_{\text{veg},f} \quad [\text{W/m}^3], \qquad S_{h,\text{solar},c} = \frac{1}{V_c}\sum_{f \in \mathcal{F}_{\text{sol}}(c)} I_{\text{solar},f} A_f \quad [\text{W/m}^3]$$

上式中经验常数 `131.035` 具有量纲 $\text{s}^{1/2}/\text{m}$，源自叶片与冠层层流边界层传质关联式。需要指出的是，`simplifiedVegetation` 在 $r_a$ 表达式中直接取冠层厚度 $H_{\text{canopy}} = 4.5\text{ m}$ 作为特征长度，属于宏尺度冠层简化，区别于以单个叶片宽度 `0.1 m` 计算的精细冠层公式（参见 [街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)），该简化会相应抬高 $r_a$ 量级。蒸散式前沿系数 `0.5` 为有效蒸发面积与单面气孔经验折减因子，气孔阻力 $r_s = 200\text{ s/m}$，水分可用率 $\theta_m = 0.8$，水汽化潜热 $\lambda = 2.5 \times 10^6\text{ J/kg}$，参考热物性取 $p = 101{,}325\text{ Pa}$、$\rho_a = 1.225\text{ kg/m}^3$、$R_a = 287.042\text{ J/(kg}\cdot\text{K)}$ 与 $R_v = 461.524\text{ J/(kg}\cdot\text{K)}$。由于悬空树冠顶面直接截获日照，本案为其设定 `700.0 W/m²` 较高短波负荷；两栋建筑外墙因竖向立面入射角折减与相邻建筑遮挡各施加 `500.0 W/m²`。求解器在能量方程中并行累加 `solarLoadMapModel` 与 `vegetationSourceModel` 源项，因此日志中 `solarLoadModel` 汇总的短波功率包含三块受照补丁，而 `vegetationModel` 独立输出冠层净显潜热源项。

### 行人层 UTCI 计算模型

`BF Spatial UTCI` 使用 Bröde 等（2012）的六阶多项式，先由 $w$ 和 $T_a$ 换算相对湿度。画布在 `1.5 m` 高度采样，并按 $v_{10}=\max(0.5,1.5\lVert\mathbf u\rVert)$ 折算 `10 m` 风速，单位为 `m/s`。对本例 `0.03 m` 的入口粗糙长度，中性对数风廓线给出的两高度风速比约为 `1.48`。

平均辐射温度统一取 `43.0 °C`，比草地算例低 `2 K`。这一设定对冠下与开敞处同时生效，因此两处 UTCI 的空间差异只来自采样的空气条件。若要从气象文件估算日照条件下的平均辐射温度，可参阅[室外辐射联算](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)。

$$e = \frac{p\thinspace w}{0.621945 + w}, \qquad \text{RH} = 100 \times \frac{e}{e_s(T_a)}, \qquad \text{UTCI} = f(T_a,\thinspace \text{MRT},\thinspace v_{10},\thinspace \text{RH})$$

## 2. 建筑、树冠与风洞拓扑构建

### 建筑与滑移树冠边界

在米制 Rhino 8 文档中加载 [`UMCF_02_streetCanyon_vegetation.gh`](../examples/grasshopper/umcf/UMCF_02_streetCanyon_vegetation.gh) 后，全部网格检查、求解与后处理开关默认处于关闭状态。画布第一组与第二组将建筑群、架空树冠与大气边界层入口组装为风洞模型。

![街谷建筑、架空树冠滑移边界与大气边界层入口 Grasshopper 局部画布](assets/umcf-02-streetcanyon-vegetation/gh_snippet_01_canyon_canopy_and_abl.png)

左侧采用两条并行泳道构建实体边界。上方泳道将包含两个封闭六面体网格的 `bldg_boxes` 接入第一个 `BF Face` 的 `_geo` 端口。

多行面板赋予补丁名 `bldg_upwind` 与 `bldg_downwind`，`_type_` 设为 `Building`，`_bc_` 接入默认无滑移 `BF Boundary Condition` 对象。表面加密范围 `_refine_min_` 与 `_refine_max_` 分别设为 `1` 和 `2`，开关 `As mesh` 置为 `True` 接入 `_as_mesh_` 端口以保持单一封闭补丁。

下方泳道将覆盖 $z \in [3.0, 7.5]\text{ m}$ 的架空网格体 `tree_canopy` 接入第二个 `BF Face`。补丁名 `_name_` 设为 `tree_canopy`，语义类型 `_type_` 设为 `Context`，加密级别同样设为 `1` 至 `2` 并开启 `As mesh = True`。

该泳道单独连接一枚类型为 `WallBC` 的 `BF Boundary Condition`，将 `No Slip = False` 开关连入 `no_slip_` 端口以赋予冠层滑移速度边界。

画布右侧 `BF ABL Inlet` 接收五个紧凑面板，分别设定参考风速 `5.0 m/s`、气象风向 `270.0 deg`、地表粗糙长度 `0.03 m`、参考气温 `30.0 °C` 与初始比湿 `0.0085 kg/kg`。组件输出的 `ABLInletBC` 对象向下游统一传递气象与热湿初值。

### 自动风洞与过渡加密

第二张局部画布汇总几何边界并构建背景风洞网格与 `snappyHexMesh` 加密策略。

![自动风洞、SnappyHexMesh 过渡加密与模型装配 Grasshopper 局部画布](assets/umcf-02-streetcanyon-vegetation/gh_snippet_02_wind_tunnel_and_model.png)

两栋建筑与架空树冠组成的面列表接入 `BF Wind Tunnel` 的 `_faces` 端口，背景网格尺度 `_cell_size_` 设为 `4.0 m`，上游 `BF ABL Inlet` 对象连入 `wind_` 端口。组件自动生成 `248.33 m` 乘 `166.67 m` 乘 `60.00 m` 的计算域与六个外围补丁，流体保留点定位在 `loc_in_mesh = (15.0, 15.0, 35.0) m`。

`BF SnappyHexMesh Settings` 接收 `block_mesh` 与 `loc_in_mesh`，并将 `_cells_between_` 设为 `2`。该设定在一级 `2.0 m` 与二级 `1.0 m` 加密层间保留缓冲单元，使冠下 `3.0 m` 净空廊道获得平稳过渡。

右端 `BF Model` 汇集九个边界补丁与网格设置，指定 `_study_type_ = umcf` 与 `_name_ = umcf_street_canyon_vegetation`。

### 三维构型与双联剖面拓扑

以下两图由 Ladybug Tools 无头管线导出，呈现核心区三维轴测图以及总平面与中心纵剖双联拓扑图，用于对照冠层悬挑高度与 `Z = 1.5 m` 采样层位置。

![街谷建筑、悬空树冠与行人采样平面三维轴测图](assets/umcf-02-streetcanyon-vegetation/geom_bc_iso.svg)

![街谷总平面投影与中心纵剖面净空高度双联拓扑图](assets/umcf-02-streetcanyon-vegetation/geom_site_plan.svg)

图中两栋建筑沿 $X$ 轴夹出 `10.0 m` 宽街谷通道。翠绿色 `tree_canopy` 悬挑于 $z \in [3.0, 7.5]\text{ m}$，距两侧建筑立面各留出 `3.5 m` 侧隙，在街谷两端 $y < 5.0\text{ m}$ 与 $y > 25.0\text{ m}$ 处各保留 `5.0 m` 开敞街口。琥珀色行人采样网 `probe_z1.5m` 位于 $z = 1.5\text{ m}$，穿过冠下 `3.0 m` 净空并延伸至 $x = 50.0\text{ m}$ 尾流区。

## 3. 树冠阻力、蒸散与建筑短波负荷

### 架空树冠植被与短波加载

画布第三组通过两条并行支路同时声明树冠植被属性与建筑短波负荷，并在 `BF UMCF Properties` 中完成求解器封装。

![UMCF 植被冠层、建筑短波热源与求解属性装配 Grasshopper 局部画布](assets/umcf-02-streetcanyon-vegetation/gh_snippet_03_umcf_veg_and_solar.png)

左上方 `BF UMCF Vegetation` 定义行道树冠的阻滞与蒸散参数。特征名 `_name_` 设为 `canyon_trees`，作用补丁 `_patches_` 指定 `tree_canopy`。

冠层厚度 `_height_` 设为 `4.5 m`，叶面积指数 `_lai_` 设为 `3.6`，组件据此推算叶面积密度 $\text{LAD} = 3.6 / 4.5 = 0.8\text{ m}^2/\text{m}^3$。水分可用率 `_moisture_` 设为 `0.8`，冠层入射短波通量 `_solar_flux_` 设为 `700.0 W/m²`。

> [!NOTE]
> 当 `_solar_flux_` 为正值时，`BF UMCF Vegetation` 除在 `constant/vegetationProperties` 中写出 `simplifiedVegetation` 拖曳阻力模型外，还会自动在 `constant/solarLoadProperties` 下注册 `canyon_trees_solar` 辐射映射条目。求解器据此同步激活冠层气孔蒸散水汽释放与潜热冷却计算。

### 建筑墙面热源与求解器封装

左下方 `BF UMCF Surface Props` 将 `bldg_upwind` 与 `bldg_downwind` 接入 `_patches`，`_land_cover_` 设为 `solar_load`，`_solar_flux_` 设为 `500.0 W/m²`。该设置表征建筑外墙吸收短波辐射后向近壁空气释放的热负荷。

两条支路经 `Merge` 合并后接入 `BF UMCF Properties` 的 `features_` 端口。组件同时接收基础模型、初始比湿 `0.0085 kg/kg` 与参考气温 `30.0 °C`，当前画布将最大迭代步数 `_end_time_` 设为 `600`。同时由 `BF Turbulence Model` 将 `nut_max_coeff_` 设为 `1e6` 后连入 `turbulence_` 端口，以适配室外大气边界层的湍流黏度上限 $\nu_t \le \text{nutMaxCoeff}\cdot\nu$，避免过低截断值人为抑制街谷内的湍流动量与热湿扩散。稳态停机判据要求修正压力、各速度分量、显焓、比湿与湍流量的初始残差全部低于 `1e-4`。

输出模型配置为 `urbanMicroclimate` 单区域稳态求解器与粗糙壁面 $k\text{-}\varepsilon$ 湍流模型，欠松弛因子取 `p_rgh = 0.3`，`U`、`h`、`w`、`k` 与 `epsilon` 均取 `0.5`，以在冠层动量阻力、短波热源与浮力耦合迭代中抑制震荡并保证数值稳定。

## 4. 模型检核、网格质量与稳态求解

### 检核流程与纵剖网格

画布第四组布置边界着色预览、模型合规校验、建网求解执行以及网格质量与切片检查组件。

![模型可视化检核、UMCF 求解启动与网格纵剖审计 Grasshopper 局部画布](assets/umcf-02-streetcanyon-vegetation/gh_snippet_04_validate_and_run_umcf.png)

`UMCF Model` 分流至左侧三枚组件。`BF Visualize by BC` 按边界类型着色核对滑移树冠、无滑移建筑与风洞外框。`BF Validate Model` 在 `Validate = True` 下检查补丁闭合性、模型名称与 UMCF 特征映射。`BF Run UMCF` 由默认关闭的 `Run study` 开关统一控制 `_write` 与 `run_` 端口，其中 `run_` 取 `0` 或 `False` 仅写出算例文件，取 `1` 或 `True` 启动带实时残差监控与按键控制的交互式终端窗口，取 `2` 则在后台静默运行。

右侧 `BF Check Mesh` 对 `case_dir` 执行拓扑与正交性检查。`BF Load Mesh` 接收过点 `(15.0, 15.0, 5.0)`、法向 `(0, 1, 0)` 的 `Slice XZ` 平面以显示内部加密单元。

将 `Run study` 置为 `True` 后，流水线依次执行 `blockMesh`、`surfaceFeatures`、`snappyHexMesh -overwrite` 与 `foamRun -solver urbanMicroclimate` 定常求解。下方两图为 ParaView 无头渲染 `Surface With Edges` 平行投影模式导出的 $y = 15.0\text{ m}$ 纵剖网格。

![过街谷中心 Y = 15.0 m 全风洞 XZ 纵剖计算网格 ParaView 无头渲染图](assets/umcf-02-streetcanyon-vegetation/mesh_full.png)

![街谷内部与悬空树冠周边 XZ 纵剖局部加密网格 ParaView 无头渲染图](assets/umcf-02-streetcanyon-vegetation/mesh_zoom.png)

### 网格质量与补丁统计

局部放大网格表明，`4.0 m` 规则背景六面体在接近建筑与树冠时平滑过渡为一级 `2.0 m` 与二级 `1.0 m` 贴体单元。悬空树冠 `tree_canopy` 轮廓边界清晰，下方 `3.0 m` 净空廊道由三层 `1.0 m` 级六面体单元解析，两侧 `3.5 m` 间隙同样规则过渡。`checkMesh` 检查零失败通过，指标与九个补丁面数汇总如下两表。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `47,611` |
| 六面体单元数 | `46,242` |
| 多面体过渡单元数 | `1,369` |
| 总面数 | `150,363` |
| 内部面数 | `138,921` |
| 总顶点数 | `55,350` |
| 最大非正交角 | `43.472°` |
| 平均非正交角 | `5.094°` |
| 最大扭曲度 | `0.5210` |
| 最大长宽比 | `2.6080` |
| 最小单元体积 | `0.4485 m³` |
| 总流体体积 | `2,477,060 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet_xmin` | `patch` | `630` |
| `outlet_xmax` | `patch` | `630` |
| `side_ymin` | `symmetryPlane` | `945` |
| `side_ymax` | `symmetryPlane` | `945` |
| `ground` | `wall` | `3,216` |
| `top` | `symmetryPlane` | `2,646` |
| `bldg_upwind` | `wall` | `1,058` |
| `bldg_downwind` | `wall` | `1,022` |
| `tree_canopy` | `wall` | `350` |

### 收敛条件界定与物理子模型核验

本案例画布存在当前收敛配置与归档早期基线两组控制条件。当前画布设定 `_end_time_ = 600`、`nut_max_coeff_ = 1e6` 以及全变量残差阈值 `1e-4`，在该配置下求解器于第 `275` 步满足全部停机判据。由于调整湍流黏度上限会直接改变冠层周边剪切层的涡黏度与热湿扩散速率，工程定量评估行人高度风速与热舒适时应直接基于当前画布收敛至第 `275` 步后的结果重算。

下文所列残差演进表、边界质量通量、热湿源项功率以及第 `6` 节的全部水平与纵剖切片图件和分区统计，均对应早期未放宽湍流黏度上限的 `60` 步归档基线（全流程耗时 `23.66 s`，求解器核心 CPU 时间 `14.39 s`），用以完整对照早期迭代阶段的冠下回流与垂向传质特征。

求解日志显示 `solarLoadModel` 挂接三个补丁，其中 `bldg_upwind` 与 `bldg_downwind` 各 `500 W/m²`，`tree_canopy` 为 `700 W/m²`，总短波辐射输入功率为 `1.32869 MW`。

`tree_canopy` 的离散包络面积为 `327.0 m²`。记录中的水汽释放率为 `0.03049 kg/s`，约合 `109.8 kg/h`。由蒸腾消耗的汽化潜热功率为 $0.03049 \times 2.5 \times 10^6 \approx 76.23\text{ kW}$，模型同时将约 `40.50 kW` 的吸收短波能量分配至显热项，按向空气供热为正计，两项代数和为 $40.50 - 76.23 = -35.73\text{ kW}$，与日志报告的 `-35,727.4 W` 一致。

| 求解变量 | 第 1 步残差 | 第 30 步残差 | 第 60 步残差 |
| :--- | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `7.93e-03` | `3.10e-03` |
| $U_y$ | `1.00e+00` | `2.02e-02` | `9.55e-03` |
| $U_z$ | `1.00e+00` | `1.01e-01` | `2.92e-02` |
| $p _ {\text{rgh}}$ | `8.35e-01` | `2.60e-01` | `1.22e-02` |
| $h$ | `1.00e+00` | `1.57e-02` | `7.97e-03` |
| $w$ | `1.00e+00` | `1.22e-03` | `5.67e-04` |
| $k$ | `1.00e+00` | `1.31e-02` | `6.49e-03` |
| $\varepsilon$ | `1.93e-01` | `2.73e-03` | `1.81e-03` |

第 `60` 步质量通量场 `phi` 校验显示，入口 `inlet_xmin` 共 `630` 面，质量流量为 `-66,384.7063 kg/s`。出口 `outlet_xmax` 共 `630` 面，质量流量为 `+66,384.7107 kg/s`。全计算域净质量不平衡量为 `+0.0044 kg/s`，相对守恒误差为 `0.0000066%`。

## 5. 冠下水平面与街谷纵剖面采样

### 探针网格与结果加载

画布第五组将探针采样、物理量切换、UTCI 评估与 Ladybug Tools 双图层渲染解耦于流体计算之外。

![解耦行人层探针采样、空间 UTCI 计算与双图层预览 Grasshopper 局部画布](assets/umcf-02-streetcanyon-vegetation/gh_snippet_05_post_utci_preview.png)

上排链路将位于 $z = 1.50\text{ m}$ 的平面网格 `probe_z1.5m` 接入 `BF Post Probe Grid` 的 `_geo` 端口。采样网覆盖 $x \in [-5.0, 50.0]\text{ m}$ 与 $y \in [2.0, 28.0]\text{ m}$，由 `55` 乘 `26` 共 `1,430` 个 `1.0 m` 见方单元组成，待采样场量设定为 `U`、`T`、`w` 与 `p_rgh`。由于平面位于树冠 `3.0 m` 底面以下，仅两栋建筑实体内的 `520` 个单元按原索引置空，其余 `910` 个流体点全部输出。

生成的 `probe_cloud` 连入 `BF Run PostProcess` 的 `samplers_` 端口，由 `BF Run UMCF` 的 `solution` 与 `Run study` 触发运行并产出 `result_json`。

结果传入 `BF Load Probe Result` 后，可经 `Field` 下拉列表在 `U`、`Uxy`、`T_C`、`T`、`w` 与 `p_rgh` 间切换。面板 `Arrows = 0.33` 控制彩图上的风速矢量箭头比例。该组件的 `color_mode_` 支持 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波四种显示模式，本算例采用 `1` 以平滑呈现连续空间渐变。

### 共享色标与热舒适切换

下排链路中，值列表 `Colors` 选中索引 `1` 对应的 `Nuanced` 连续色带，经 `LB Color Range` 与 `LB Legend Parameters` 生成统一色标。`BF Spatial UTCI` 接收采样结果 `ProbeResult` 与人为设定的遮阴辐射背景值 `_mrt_c_ = 43.0 °C`，逐点计算相对湿度与空间 UTCI。该辐射温度较无树荫遮蔽的 [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md) 算例调低 `2 K` 以近似反映树冠遮阴效应。

原生 `Stream Filter` 标签为 `Layer`，在 `0` 号通道接入物理场可视化集，在 `1` 号通道接入热舒适可视化集。值列表 `Show` 切换 `Sampled field` 与 `UTCI / RH` 图层，再与建筑上下文几何、`LB Legend 2D Parameters` 及 `Metric` 列表一并汇入 `LB Preview VisualizationSet`。

## 6. 冠下回流与水汽的垂向输运

### 水平切片与分区统计

以下四张 $z = 1.5\text{ m}$ 切片图采用 `Nuanced` 色带、连续顶点插值模式 `color_mode = 1` 与俯视投影导出。两栋建筑内部对应的 `520` 个无效探针单元保持留白。

![行人高度 Z = 1.5 m 水平风速 Uxy 分布切片图](assets/umcf-02-streetcanyon-vegetation/field_Uxy.svg)

![行人高度 Z = 1.5 m 空气温度 T 分布切片图](assets/umcf-02-streetcanyon-vegetation/field_T.svg)

![行人高度 Z = 1.5 m 水汽比湿 w 分布切片图](assets/umcf-02-streetcanyon-vegetation/field_w.svg)

![行人高度 Z = 1.5 m 空间 UTCI 热舒适分布切片图](assets/umcf-02-streetcanyon-vegetation/field_UTCI.svg)

除 `probe_z1.5m` 水平面外，本分析沿街谷对称中轴 $y = 15.0\text{ m}$ 增设高分辨率 `XZ` 纵剖采样网，覆盖 $x \in [-5.0, 45.0]\text{ m}$ 与 $z \in [0.25, 14.25]\text{ m}$，分辨率 `0.5 m`，含 `1,992` 个有效流体点。以下三表汇总全局统计、行人层七分区统计与中心纵剖面六分区统计。

| 行人高度物理量 | 最小值 | 平均值 | 最大值 |
| :--- | :---: | :---: | :---: |
| 水平风速 $U _ {xy}$ | `0.146 m/s` | `1.043 m/s` | `2.355 m/s` |
| 三维风速大小 $\lVert\mathbf{U}\rVert$ | `0.209 m/s` | `1.107 m/s` | `2.797 m/s` |
| 空气温度 $T$ | `30.45 °C` | `30.99 °C` | `35.71 °C` |
| 水汽比湿 $w$ | `0.00850 kg/kg` | `0.00851 kg/kg` | `0.00858 kg/kg` |
| 相对湿度 $\text{RH}$ | `23.37%` | `30.45%` | `31.35%` |
| 空间 $\text{UTCI}$ | `30.79 °C` | `32.67 °C` | `36.62 °C` |

| 行人层分区 | 点数 | 平均 $U _ {xy}$ | 平均 $T$ | 平均 $w$ | 平均 $\text{RH}$ | 平均 $\text{UTCI}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 上游近建筑来流区 | `100` | `0.767 m/s` | `31.16 °C` | `0.00850 kg/kg` | `30.10%` | `32.94 °C` |
| 街谷上游墙侧间隙 | `60` | `0.977 m/s` | `31.37 °C` | `0.00855 kg/kg` | `29.92%` | `32.98 °C` |
| 树冠正下方廊道 | `80` | `1.638 m/s` | `31.32 °C` | `0.00855 kg/kg` | `30.01%` | `32.37 °C` |
| 街谷下游墙侧间隙 | `60` | `1.392 m/s` | `32.11 °C` | `0.00852 kg/kg` | `28.66%` | `33.09 °C` |
| 街谷两端开敞街口 | `60` | `1.476 m/s` | `30.76 °C` | `0.00851 kg/kg` | `30.83%` | `32.03 °C` |
| 下游近尾流区 | `240` | `0.936 m/s` | `30.77 °C` | `0.00850 kg/kg` | `30.79%` | `32.66 °C` |
| 下游远尾流区 | `160` | `0.649 m/s` | `30.60 °C` | `0.00850 kg/kg` | `31.09%` | `32.79 °C` |

| 中心纵剖面分区 | 点数 | 平均 $U_x$ | 平均 $U_z$ | 平均 $T$ | 平均 $w$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 树冠下方净空廊道 $Z < 3\text{ m}$ | `30` | `-0.909 m/s` | `+0.224 m/s` | `32.28 °C` | `0.00857 kg/kg` |
| 树冠迎风侧间隙 $Z \in [3, 7.5]\text{ m}$ | `70` | `-0.179 m/s` | `+1.266 m/s` | `32.86 °C` | `0.00862 kg/kg` |
| 树冠背风侧间隙 $Z \in [3, 7.5]\text{ m}$ | `70` | `-0.050 m/s` | `+0.862 m/s` | `33.88 °C` | `0.00858 kg/kg` |
| 树冠顶部过渡层 $Z \in (7.5, 10]\text{ m}$ | `30` | `-0.143 m/s` | `+0.248 m/s` | `32.54 °C` | `0.00860 kg/kg` |
| 屋顶上方剪切层 $Z \in (10, 13]\text{ m}$ | `120` | `+0.989 m/s` | `+0.506 m/s` | `32.00 °C` | `0.00855 kg/kg` |
| 上游未扰动中层来流 | `100` | `+0.972 m/s` | `+0.094 m/s` | `30.35 °C` | `0.00850 kg/kg` |

### 绕流结构与冠下回流

高空西风越过上游屋顶后在 $z > 10\text{ m}$ 形成正向剪切层，平均 $U_x$ 为 `+0.989 m/s`。在中心纵剖面上，树冠下方 `3.0 m` 净空廊道呈现逆向回流，平均 $U_x$ 为 `-0.909 m/s`，最负达 `-1.368 m/s`。回流至树冠迎风侧间隙后受壁面阻挡与浮升力叠加转为上升流，平均 $U_z$ 达 `+1.266 m/s`，局部峰值 `+1.892 m/s`。

在 $z = 1.5\text{ m}$ 水平切片上，两端开敞街口绕流汇入与冠下收缩加速共同抬升了局部风速。树冠正下方廊道平均水平风速为 `1.638 m/s`，局地峰值达 `2.022 m/s`，高于上游滞止区 `0.767 m/s` 与下游远尾流区 `0.649 m/s`。街谷中轴贴近下游建筑迎风面处出现局部滞止核，最低水平风速为 `0.146 m/s`。

中心纵剖面上的 $U_x$ 可以为负，水平面上的风速 $\sqrt{U_x^2+U_y^2}$ 始终非负。前者保留了气流是否逆着来流的方向信息，后者还包含从街口进入的横向分量。对照两张图时，应在相同坐标上先看矢量，再看色带。

### 蒸散羽流与垂向传质

`tree_canopy` 以 `0.03049 kg/s` 速率释放水汽，在 `field_w.svg` 中形成椭圆形增湿羽流。中心纵剖面贴近树冠迎风立面 $(x = 13.25\text{ m},\thinspace z = 5.5\text{ m})$ 处比湿达最高值 `0.008686 kg/kg`，较来流 `0.008500 kg/kg` 增加 `+0.186 g/kg`。

高湿空气随湍流扩散与回流环流向下输运至 `3.0 m` 净空廊道，纵剖均值 `0.008573 kg/kg`，峰值 `0.008623 kg/kg`。进一步抵达 $z = 1.5\text{ m}$ 行人层后，树冠正下方平均比湿为 `0.008550 kg/kg`，核心峰值 `0.008577 kg/kg`。下游近尾流与远尾流区受屋顶剪切层与两端街口稀释，比湿回落至 `0.008501 kg/kg` 附近。

### 热量竞争与空间 UTCI 分布

温度场反映了两栋建筑 `500 W/m²` 短波热源与树冠 `-35.73 kW` 净蒸散冷却之间的空间平衡。下游建筑迎风墙侧滞止区形成高温热羽流， $z = 1.5\text{ m}$ 行人层最高气温达 `35.71 °C`，下游墙侧间隙均值为 `32.11 °C`，纵剖中层均值达 `33.88 °C`。树冠正下方廊道行人层平均气温为 `31.32 °C`，较同高度下游墙侧间隙低 `0.78 °C`，较纵剖下游壁面间隙中层低 `2.56 °C`。

在热舒适指标上，下游墙侧高温与低风速叠加，使 `UTCI` 达到全平面峰值 `36.62 °C`，区域均值 `33.09 °C`。树冠正下方廊道平均 `UTCI` 为 `32.37 °C`，最低 `31.32 °C`；开敞街口处最低降至 `30.79 °C`。

若把本页与草地案例直接相减，差值同时包含几何、蒸散、短波负荷和辐射温度的改变。可先把两份后处理画布的 `_mrt_c_` 设为同一个值，在现有流场上重算 UTCI。这一步可以单独检查平均辐射温度的影响。若还要比较冠层阻力，需继续统一上游边界并重新求解。

全部 `910` 个有效行人点中，有 `128` 点处于 `26 °C` 至 `32 °C` 的 `Moderate Heat Stress` 区间，`782` 点处于 `32 °C` 至 `38 °C` 的 `Strong Heat Stress` 区间，无点位超过 `38 °C`。

> [!NOTE]
> 上述归档切片与分区统计对应早期 `60` 步稳态基线，该步次下 $U_z$ 与 $p_{\text{rgh}}$ 初始残差仍位于 `1.22e-02` 至 `2.92e-02` 量级；当前画布已配置 `_end_time_ = 600`、`nut_max_coeff_ = 1e6` 与全变量 `1e-4` 停机阈值，于第 `275` 步达到全部收敛判据。物理建模上，本例采用悬空实体包络补丁、滑移壁面与 `simplifiedVegetation` 在贴壁控制体施加动量阻滞与蒸散热湿源项，未在 $k$ 与 $\varepsilon$ 方程中引入冠层尾涡源汇，也未解析穿透多孔冠层的内部流场、逐面太阳阴影遮挡与建筑材料昼夜蓄放热。与水体草坪协同的蓝绿组合见 [蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)，三维多孔冠层与多区域热湿耦合算例见 [街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)。

## 参考文献

- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.
- Gromke, C., Buccolieri, R., Di Sabatino, S., & Ruck, B. (2008). *Dispersion study in a street canyon with tree planting by means of wind tunnel and numerical investigations – Evaluation of CFD data with experimental data*. Atmospheric Environment, 42(37), 8640–8650. DOI: [`10.1016/j.atmosenv.2008.08.019`](https://doi.org/10.1016/j.atmosenv.2008.08.019).
- Bröde, P., Fiala, D., Błażejczyk, K., Holmér, I., Jendritzky, G., Kampmann, B., Tinz, B., & Havenith, G. (2012). *Deriving the operational procedure for the Universal Thermal Climate Index (UTCI)*. International Journal of Biometeorology, 56(3), 481–494. DOI: [`10.1007/s00484-011-0454-1`](https://doi.org/10.1007/s00484-011-0454-1).
- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).

## 相关页面

- [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md)
- [蓝绿庭院空间 UTCI](Case-UMCF-03-UrbanCourtyard-BlueGreen-UTCI.md)
- [街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

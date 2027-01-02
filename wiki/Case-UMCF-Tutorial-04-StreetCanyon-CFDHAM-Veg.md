# 街谷墙体热湿耦合与树冠的昼夜遮蔽效应

同一片树冠下的路面，凌晨比开敞路面暖，正午却比开敞路面凉。前一种差异可以从路面对夜空的长波散热理解，后一种差异则与叶片截留直射短波有关。要把这两种作用分开，需要同时读取路面温度、辐射通量和树冠在空间中的位置。

本文以仓库中的 Grasshopper 案例 [`examples/grasshopper/umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh`](../examples/grasshopper/umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh) 为主线，复刻自 `urbanMicroclimateFoam-tutorials` 中的 `streetCanyon_CFDHAM_veg`。

在 Grasshopper 中，`BF HAM Set` 把墙体构造附到 `BF Room`，`BF UMCF Vegetation` 给出三维树冠。沿模型向下检查 `calcLAI` 的叶面积分布、`viewFactorsGen` 的辐射视角关系和 `solarRayTracingGen` 的日照路径，再回到街谷中轴观察空气怎样穿过冠层。

与[地表草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)相比，本例的植被占据一组空气单元，冠下仍有通风空间。与[实体包络树冠](Case-UMCF-02-StreetCanyon-Vegetation.md)相比，本例可以读取冠内风速和叶温。建筑群中批量设置墙体的方法见[建筑群与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)。

## 1. 街谷构型与耦合控制方程

### 1.1 几何尺度与多区域配置

本案例构建沿南北方向延伸 `50.0 m` 的街谷。西楼 `bldg_west` 占据 $x \in [50.0, 60.0]\text{ m}$、 $y \in [100.0, 150.0]\text{ m}$、 $z \in [0.0, 10.0]\text{ m}$。东楼 `bldg_east` 占据 $x \in [70.0, 80.0]\text{ m}$、 $y \in [100.0, 150.0]\text{ m}$、 $z \in [0.0, 10.0]\text{ m}$。

两楼高度 $H = 10.0\text{ m}$，街谷净宽 $W = 10.0\text{ m}$，高宽比 $H/W = 1.0$。空气域 `air` 覆盖 $x \in [0.0, 230.0]\text{ m}$、 $y \in [0.0, 250.0]\text{ m}$、 $z \in [0.0, 60.0]\text{ m}$，采用 28 块共形结构化六面体网格。

街谷核心区挂载三个多孔固体域与一个树冠域。背风墙 `leeward` 位于 $x \in [59.91, 60.0]\text{ m}$，迎风墙 `windward` 位于 $x \in [70.0, 70.09]\text{ m}$。

两墙均为 `0.09 m` 厚 `10` 层 `Hamstad5Brick`，干密度 $\rho = 1{,}600\text{ kg/m}^3$、比热容 $c_p = 1{,}000\text{ J/(kg}\cdot\text{K)}$、干导热系数 $\lambda_1 = 0.682\text{ W/(m}\cdot\text{K)}$。外表面反照率 `0.4`、发射率 `0.9`，内表面经 $h _ {\text{in}} = 0.405\text{ W/(m}^2\cdot\text{K)}$ 连至 $T _ {\text{in}} = 20.0\text{ °C}$ 即 `293.15 K` 室内空气。该换热系数显著低于常规室内对流值，原因在于固体网格仅显式建出 `0.09 m` 外叶砖层，将未显式建出的内保温热阻一并等效折合进 `h_in`，对应总内侧热阻 $R = 1/0.405 \approx 2.47\text{ m}^2\cdot\text{K/W}$。在规则街谷构型下，三块多孔固体域各自采用 `blockMesh` 生成正交六面体网格，并与空气域界面经 `mappedWall` 建立耦合映射。

路面固体域 `street` 占据 $x \in [60.0, 70.0]\text{ m}$、 $y \in [100.0, 150.0]\text{ m}$、 $z \in [-2.0, 0.0]\text{ m}$。

表层为 `0.10 m` 厚 `10` 层 `Hamstad5Brick` 砖层，下卧 `1.90 m` 厚 `12` 层 `Soil` 土壤层， $\rho = 1{,}150\text{ kg/m}^3$、 $c_p = 650\text{ J/(kg}\cdot\text{K)}$、 $\lambda_1 = 1.5\text{ W/(m}\cdot\text{K)}$。底面与侧面绝热隔湿。

架空树冠体积 `Tree Canopy` 位于 $x \in [64.0, 66.0]\text{ m}$、 $y \in [120.0, 130.0]\text{ m}$、 $z \in [4.0, 8.0]\text{ m}$。冠宽 `2.0 m`、长 `10.0 m`、冠厚 `4.0 m`，冠下留出 `4.0 m` 行人净空。体积叶面积密度 $\text{LAD} = 1.0\text{ m}^2/\text{m}^3$，短波消光系数 $k_c = 0.5$。

### 1.2 边界条件与多孔树冠控制方程

入口 `inlet` 位于 $x = 0\text{ m}$，施加 `270°` 中性边界层对数剖面。 $Z _ {\text{ref}} = 10.0\text{ m}$ 处风速 $U _ {\text{ref}} = 5.0\text{ m/s}$，粗糙长度 $z_0 = 0.03\text{ m}$。

逐时气温、比湿、直射辐射 $I _ {\text{DN}}$、散射辐射 $I _ {\text{dif}}$ 与太阳矢量由苏黎世夏季 24 小时气象序列驱动。

求解器 `bfUrbanHAM` 在每个小时步内分区迭代求解可压缩浮力流动、标准 $k\text{-}\varepsilon$ 湍流、`heRhoThermo` 热物性、多孔树冠叶温与蒸腾、视角因子长短波辐射及多孔固体瞬态热湿迁移（Kubilay 等，2018）。空气域 `air` 的连续性、动量、显焓与比湿稳态控制方程包含多孔树冠附加体积源汇项。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right] + \mathbf{S}_U$$

$$\nabla \cdot (\rho \mathbf{u} h) + \nabla \cdot (\rho \mathbf{u} K) = \nabla \cdot \left(\alpha_{\text{eff}} \nabla h\right) + \rho(\mathbf{u} \cdot \mathbf{g}) + S_h$$

$$\nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot \left[\rho\left(D_m + \frac{\nu_t}{\text{Sc}_t}\right)\nabla w\right] + S_w$$

上述空气域方程在量纲上严格自洽。动量方程中，树冠空气动力学平方阻力汇为 $\mathbf{S}_U = -\rho C_d \thinspace \text{LAD} \thinspace |\mathbf{u}|\mathbf{u}$，量纲为 $[\text{N/m}^3]$，其中叶面积密度场 $\text{LAD}(\mathbf{x})$ 单位为 $[\text{m}^2/\text{m}^3]$、阻力系数 $C_d = 0.2$。显焓方程中，$K = \frac{1}{2}|\mathbf{u}|^2$ 为比动能，有效热扩散系数 $\alpha_{\text{eff}} = \mu/\text{Pr} + \rho\nu_t/\text{Pr}_t$ 为动态热扩散率，量纲为 $[\text{kg}/(\text{m}\cdot\text{s})]$，与显焓 $h$ $[\text{J/kg}]$ 组合后扩散项量纲为 $[\text{W/m}^3]$，与对流项及冠层显热源项 $S_h = Q_{\text{sen}}$ $[\text{W/m}^3]$ 一致。比湿输运方程中，水汽在空气中的分子扩散系数取 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$，湍流施密特数取 $\text{Sc}_t = 0.7$，动态水汽有效扩散率 $\Gamma_{w,\text{eff}} = \rho(D_m + \nu_t/\text{Sc}_t)$ 的量纲同样为 $[\text{kg}/(\text{m}\cdot\text{s})]$，使扩散项与对流项及冠层蒸腾水汽源项 $S_w = E_{\text{veg}}$ $[\text{kg}/(\text{m}^3\cdot\text{s})]$ 严格对齐。

在植被冠层多孔介质 $k\text{-}\varepsilon$ 湍流封闭理论（Sanz，2003；Manickathan 等，2018）以及 `bfUrbanHAM` 源码库内置的 `porousrealizableKE` 扩展湍流模型中，冠层尾流机械生成与小尺度涡旋加速耗散通过如下源汇项耦合至 $k$ 与 $\varepsilon$ 输运方程。

$$S_k = \rho C_d \thinspace \text{LAD}\left(\beta_p |\mathbf{u}|^3 - \beta_d |\mathbf{u}| k\right), \qquad S_\varepsilon = \rho C_d \thinspace \text{LAD}\left(C_{\varepsilon 4}\beta_p \frac{\varepsilon}{k}|\mathbf{u}|^3 - C_{\varepsilon 5}\beta_d |\mathbf{u}|\varepsilon\right)$$

式中系数取 $\beta_p = 1.0$、$\beta_d = 5.1$、$C_{\varepsilon 4} = 0.9$ 与 $C_{\varepsilon 5} = 0.9$，分别对应平均流克服冠层形阻转化为尾流湍动能的比例以及叶片尺度涡旋对湍动能的短路耗散率，两项源汇的量纲分别为 $[\text{kg}/(\text{m}\cdot\text{s}^3)]$ 与 $[\text{kg}/(\text{m}\cdot\text{s}^4)]$。当前画布在 `BF Turbulence Model` 中选用标准 `kEpsilon` 湍流封闭以对齐上游教程配置，空气域主要通过动量阻力汇 $\mathbf{S}_U$ 引发的速度剪切梯度间接调控湍流场，同时算例字典 `vegetationProperties` 保留了 $\beta_p = 1.0$ 与 $\beta_d = 5.1$ 参数供切换多孔冠层湍流模型时读取。

三维树冠的辐射消光由 `calcLAI` 与 `solarRayTracingGen` 协同完成。预处理阶段，首先经 `topoSet` 与 `setFields` 将闭合树冠几何体离散映射至空气域体网格单元并赋给 $\text{LAD}(\mathbf{x})$ 场。随后 `calcLAI` 按步长 $\Delta s = \text{minCellSizeFactor}\cdot V_{\min}^{1/3}$ 将空气域 $\text{LAD}$ 场采样到辅助笛卡尔网格；对每个位于地平线以上的太阳方向单位矢量 $\mathbf{n}_{\text{sun}}$，将网格旋转使局部 $+z'$ 轴对齐太阳方向，沿入射路径自冠顶向冠底执行梯形积分得到累计叶面积指数 $\text{LAI}(\mathbf{x}', t) = \int_{z'}^{z'_{\max}} \text{LAD}(\mathbf{x}')\thinspace\mathrm{d}z'$，再按 Beer-Lambert 指数衰减定律计算局部直射短波通量密度及其沿射线方向的散度。

$$q_{r,\text{sw}}(\mathbf{x}', t) = I_{\text{DN}}(t)\thinspace\exp\left(-k_c\thinspace\text{LAI}(\mathbf{x}', t)\right), \qquad \nabla \cdot q_{r,\text{sw}} = -\frac{\partial q_{r,\text{sw}}}{\partial z'}$$

在排除建筑实体遮挡后，`calcLAI` 将 $\nabla \cdot q_{r,\text{sw}}$ 插值回空气域含 `LAD > 0` 单元写出 `constant/air/divqrsw`，其中 $-\nabla \cdot q_{r,\text{sw}} \ge 0$ 即冠层体单元自身截留的短波辐射功率密度 $[\text{W/m}^3]$；同时将无建筑遮挡但处于树冠阴影路径上的 `vegetation` 辐射域壁面粗化面元光学厚度 $k_c\thinspace\text{LAI}_{\text{boundary}}$ 写出至 `constant/vegetation/kcLAIboundary`。进入 `solarRayTracingGen` 阶段后，程序在 `vegetation` 辐射网格中以细面元向太阳发射光线统计各粗化面的无遮挡面积比例 $f_{\text{vis}}$，对朝向太阳即满足面外法向与太阳矢量点积 $\cos\phi < 0$ 且带有树冠光学厚度的受照面元，按 Beer-Lambert 定律叠加透射树冠后的折减直射短波分量，同步更新粗化面太阳受照系数 `sunViewCoeff` 与细面太阳负荷 `solarLoadFineFaces`。

$$q_{\text{sun,coarse}} = f_{\text{vis}}\thinspace|\cos\phi|\thinspace I_{\text{DN}} + (1 - f_{\text{vis}})\thinspace|\cos\phi|\thinspace I_{\text{DN}}\thinspace\exp\left(-k_c\thinspace\text{LAI}_{\text{boundary}}\right)$$

若受照面元落入建筑硬阴影内，`calcLAI` 将其 $k_c\thinspace\text{LAI}_{\text{boundary}}$ 置为 `1000`，使指数透射项归零。

在 `LAD > 0` 树冠单元内，求解器结合 `divqrsw` 提供的体积短波吸收以及辐射子域 `vegetation` 在 `air_to_vegetation` 包络面求得的净长波通量面积分，建立冠层体积净辐射 $R_n$ $[\text{W/m}^3]$ 与单位叶面积短波辐照度 $R_g$ $[\text{W/m}^2]$，并依据叶片表面能量平衡方程 $R_n = Q_{\text{sen}} + Q_{\text{lat}}$ 迭代求解局部叶片温度 $T_l$（Manickathan 等，2018）。

$$R_n = -\nabla \cdot q_{r,\text{sw}} + \frac{1}{V_{\text{veg}}}\int_{A_{\text{veg}}} q_r\thinspace\mathrm{d}A, \qquad R_g = -\frac{\nabla \cdot q_{r,\text{sw}}}{\text{LAD}}$$

$$R_n = Q_{\text{sen}} + Q_{\text{lat}} = \frac{2\rho_a c_{p,a}\thinspace\text{LAD}\thinspace(T_l - T)}{r_a} + \lambda E_{\text{veg}}$$

$$r_a = C\sqrt{\frac{l}{|\mathbf{u}|}}, \qquad r_s = r_{s,\min}\thinspace f_1(R_g)\thinspace f_2(\text{VPD})$$

$$S_w = E_{\text{veg}} = H(R_g)\thinspace\frac{n_{\text{evap}}\thinspace\text{LAD}\thinspace\rho_a\thinspace(q_{\text{sat}}(T_l) - w)}{r_a + r_s}, \qquad S_h = Q_{\text{sen}}$$

式中空气参考密度 $\rho_a = 1.225\text{ kg/m}^3$、定压比热容 $c_{p,a} = 1{,}003.5\text{ J/(kg}\cdot\text{K)}$、叶表边界层系数 $C = 131.035\text{ s}^{1/2}/\text{m}$、特征叶宽 $l = 0.1\text{ m}$、最小气孔阻力 $r _ {s,\min} = 150\text{ s/m}$、蒸腾面数 $n _ {\text{evap}} = 1$、汽化潜热 $\lambda = 2.5 \times 10^6\text{ J/kg}$。对流显热式中的因子 `2` 对应叶片上下双表面同时参与对流换热，蒸腾潜热则受叶片空气动力学边界层阻力 $r_a$ 与单面气孔阻力 $r_s$ 串联控制。经验常数 `131.035` 源自平板层流叶表边界层传热传质理论（Schuepp，1993；Manickathan 等，2018），乔木最小气孔阻力取 `150 s/m` 低于草地的 `200 s/m`，反映水分充足且强日照下阔叶乔木叶片具备更高的最大气孔导度。

气孔调节函数 $f_1(R_g)$ 与 $f_2(\text{VPD})$ 沿用 Jarvis 乘性气孔阻力模型框架（Jarvis，1976；Manickathan 等，2018）。在 `simplifiedVegetation` 实现中，光照调节项采用双指数饱和形式 $f_1(R_g) = 7.119 e^{-0.05004 R_g} + 0.6174 e^{0.0006336 R_g}$，随太阳短波辐射 $R_g$ 增大由夜间关闭高阻态约 `7.74` 迅速衰减至白昼气孔全开饱和区；水汽压差抑制项采用幂律递增形式 $f_2(\text{VPD}) = 0.4372(\max(\text{VPD}, 0) + 1)^{0.204}$，其中饱和水汽压差 $\text{VPD}$ 单位为 $\text{Pa}$，随空气干燥度升高增大气孔阻力以抑制过度蒸腾。

阶跃因子 $H(R_g)$ 对应昼夜生理开关。夜间 $R_g = 0$ 时气孔闭合使 $E _ {\text{veg}} = 0$，白昼获得短波辐照时气孔开放并产生潜热冷却。由于叶片表面饱和比湿 $q_{\text{sat}}(T_l)$ 经由 ASHRAE 饱和水汽压关系非线性依赖于 $T_l$，求解器在每次空气 SIMPLE 迭代内运行独立的叶温亚松弛子循环，由显式重排式 $T_l^{\text{new}} = T + (R_n - Q_{\text{lat}})\cdot r_a/(2\rho_a c_{p,a}\text{LAD})$ 迭代更新 $T_l$ 至收敛，再将显热源项 $S_h$ 与水汽源项 $S_w$ 反馈给空气域能量与比湿方程，同时辐射子域 `vegetation` 在 `air_to_vegetation` 边界通过 `mappedLeafTemperature` 八叉树最近邻映射更新后的 $T_l$ 以刷新长波辐射通量 $q_r$，构成完整的辐射、湍流、流场与叶片热湿双向耦合闭环。

三个多孔固体域以毛细压力 $p_c$ 与固体温度 $T_s$ 为主变量，初始温度设为 $T _ {s,0} = 300.0\text{ K}$ 即 `26.85 °C`，初始毛细压力设为 $p _ {c,0} = -1.0 \times 10^7\text{ Pa}$。按 Kelvin 方程 $\text{RH} = \exp\left(\frac{p_c}{\rho_l R_v T}\right)$ 换算，该初始毛细压力对应约 `93%` 的孔隙初始相对湿度。固体域在初始步 `6 s`、上限 `_max_step_ = 30 s` 的自适应子步下推进，在 `air_to_street`、`air_to_leeward` 与 `air_to_windward` 界面通过混合耦合边界条件满足对流、长短波辐射与固体导热能量平衡。

$$\frac{\partial w_s}{\partial p_c}\frac{\partial p_c}{\partial t} = \nabla \cdot \left[\left(K_{\text{rel}} + K_v\right)\nabla p_c + K_{pt}\nabla T_s - K_{\text{rel}}\rho_l \mathbf{g}\right]$$

$$\left(\rho_s c_{p,s} + c_{p,l} w_s\right)\frac{\partial T_s}{\partial t} = \nabla \cdot \left(\lambda_s \nabla T_s\right) + S_{\text{phase}}$$

## 2. 将墙体热湿构造赋给房间

在米制单位 Rhino 8 文档中打开 [`04_streetCanyon_CFDHAM_veg.gh`](../examples/grasshopper/umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh) 后，全部写盘与运行开关默认关闭。第一阶段将多孔墙体构造与室内温度直接绑定至 `BF Room` 对象内部，使下游写出器自动派生两侧砖墙薄壳域。

![建筑房间创建、BF HAM Set 属性融合与基础模型装配 Grasshopper 局部画布](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/gh_snippet_01_room_ham_fusion_and_model.png)

左上与左中泳道中，滑块 `Roof (m) = 10.0` 范围 `6.0` 至 `20.0 m`，接入两个下界为 `0` 的 `Construct Domain`，联动控制 `Building West` 与 `Building East`。

西楼范围 $X \in [50, 60]$、 $Y \in [100, 150]$，东楼范围 $X \in [70, 80]$、 $Y \in [100, 150]$。两实体接入 `BF Room` 命名为 `bldg_west` 与 `bldg_east`，再经 `Merge` 组件 `Canyon Rooms` 汇合。

`Canyon Rooms` 右侧名为 `Room HAM Set` 的 `BF HAM Set` 将房间列表接入 `objs_` 端口。`_preset_` 设为 `StreetCanyon`，滑块 `Indoor T (C) = 20.0` 范围 `16.0` 至 `28.0 °C` 设定室内温度。

> [!NOTE]
> `BF HAM Set` 复制上游 `BF Room` 对象而不原地修改。组件将 `properties.umcf.zone_kind` 标记为 `solid`，并将 `0.09 m` 砖墙构造与 `293.15 K` 室内边界温度写入房间属性，遵循面级优先于房间级、房间级优先于模型级的继承规则。

`Room HAM Set` 经 `objs` 输出更新后的房间，同时经 `ham_set` 输出 `HAMSet` 对象，供下游 `BF UMCF Properties` 的 `ham_set_` 端口自动派生 `street` 双层地基。

下方泳道用两枚 `Construct Point` 定义角点 `(0, 0, 0)` 与 `(230, 250, 60)`，连同尺度 `5.0` 接入名为 `Air Domain Mesh` 的 `BF BlockMesh Settings`。最右侧 `BF Model` 接收拍平后的房间列表与 `block_mesh`，设定 `_study_type_ = umcf` 与 `_name_ = 04_streetCanyon_CFDHAM_veg`。在 `bfUrbanHAM` 街谷模式下，`BF BlockMesh Settings` 仅传递空气计算域外包络坐标，网格写出器直接采用面向街谷 28 块拓扑的预设分段 `nx/ny/nz` 与壁面渐变比，包括 `0.12`、`8.0` 以及双向 `2.5` 与 `0.4`，用于向建筑壁面与地面逐级加密至近壁小尺度首层；传入的 `_cell_size_ = 5.0` 会被预设参数覆盖，调节网格疏密须通过 `BF UMCF Properties` 上的 `fine_grid_` 开关在标准与加密两套预设间切换。

### 2.1 三维构型与纵剖拓扑对照

以下两张无头矢量图展示双建筑、三块多孔固体域、架空树冠与 `Y = 125.0 m` 纵剖采样面的空间关系。

![街谷双建筑、多孔固体热湿区、架空树冠与采样切片三维轴测图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/geom_bc_iso.svg)

![街谷中轴面 Y 等于 125 米四区域耦合与树冠辐射衰减 XZ 纵剖拓扑图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/geom_section_xz.svg)

暖橙色建筑内侧镶嵌 `0.09 m` 厚 `leeward` 与 `windward` 砖墙。街谷底部下沉 `2.0 m` 为 `0.10 m` 砖层与 `1.90 m` 土壤叠合的 `street` 地基。

翠绿色树冠 `Tree Canopy` 悬于 $x \in [64, 66]\text{ m}$、 $y \in [120, 130]\text{ m}$、 $z \in [4, 8]\text{ m}$，距地面 `4.0 m`。蓝色框标示 `70` 乘 `25` 采样切片，覆盖 $x \in [30, 100]\text{ m}$、 $z \in [0, 25]\text{ m}$，沿 $y = 125.0\text{ m}$ 纵穿树冠中心。

## 3. 三维树冠植被与逐时气象配置

墙体热湿属性已在第一阶段融入 `BF Room`，第二阶段仅需配置架空树冠植被与逐时气象强迫。

![三维树冠体积植被与逐时气象强迫 Grasshopper 局部画布](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/gh_snippet_02_tree_canopy_and_weather.png)

左侧名为 `Tree Canopy` 的 `Domain Box` 构造范围 `X = 64 To 66`、`Y = 120 To 130`、`Z = 4 To 8` 的闭合体，接入名为 `Street Trees` 的 `BF UMCF Vegetation` 端口 `canopy_geo_`。设置 `_name_ = trees`、`_lad_ = 1.0` 与 `_kc_ = 0.5`，滑块范围 `0.2` 至 `3.0`。

接入 `canopy_geo_` 后，`BF UMCF Vegetation` 创建角色为 `vegetation_canopy` 的三维多孔 `Zone`。写出算例时自动执行 `topoSet` 与 `setFields` 标记 `trees` 与 `0/air/LAD` 场。

随后经 `splitMeshRegions` 派生 `vegetation` 辐射子网格，并顺序执行 `faceAgglomerate`、`calcLAI`、`viewFactorsGen` 与 `solarRayTracingGen`。

右侧 `BF UMCF Weather` 的滑块将 `Wind (m/s)` 设为 `5.0`、`Wind Dir (deg)` 设为 `270`、`Temp Offset (K)` 设为 `0.0`。未接入外部 `.epw` 文件时，组件加载内置苏黎世夏季 24 小时逐时气象表，包含气温、比湿、直射与散射辐照度及 25 个整点太阳方向矢量。

## 4. 树冠网格与辐射预处理

第三阶段将基础模型、树冠特征、气象与 `Room HAM Set` 汇总至 `BF UMCF Properties`，交由 `BF Run UMCF` 与 `BF Check Mesh` 执行多区域建网、辐射预处理、耦合求解与质检。

![UMCF-HAM 设置、bfUrbanHAM 求解启动与多区域网格检查 Grasshopper 局部画布](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/gh_snippet_03_umcf_props_and_run.png)

`BF UMCF Properties` 依次接收 `BF Model`、滑块 `Air Iterations = 1000` 接入 `_end_time_`、树冠特征 `features_`、气象 `weather_` 与 `ham_set_`。

下方设 `_solver_ = bfUrbanHAM`、`_hours_ = 1`、`_max_step_ = 30` 与 `Fine Grid = False`。

`BF Turbulence Model` 选择 `KEpsilon` 与粗糙壁面，`nut_max_coeff_` 输入 `1e6`。`air_scheme_` 选 `standard_second_order`，动量采用 `linearUpwind grad(U)`，焓方程采用 `limitedLinear 1` 与 `0.72` 的松弛因子。`humidity_reference_` 设为 `auto`，求解器在 `wEqn` 中启用 `humidityDatum` 差分基准机制，自动以当前入口比湿作为参考基准求解差值场以抑制近均匀比湿场中的浮点舍入误差，写出结果仍保持绝对值。

配置好的模型接入 `BF Run UMCF` 的 `_model` 端口，由 `Write Case` 与 `Run UMCF` 开关门控写出与启动。其中 `run_` 需配合 `_write = True` 使用并支持三态控制，传入 `0` 或 `False` 仅写盘而不求解，传入 `1` 或 `True` 写盘并启动带实时残差监控窗口的求解进程，传入 `2` 则写盘并在静默后台批处理模式运行。右侧 `BF Check Mesh` 接收 `case_dir`，设 `region_ = air` 独立核查空气网格质量。

### 4.1 多区域网格与树冠嵌入特征

按默认参数启动 `BF Run UMCF` 后，底层执行全部 28 步预处理并启动 `bfUrbanHAM`，端到端耗时 `61.86 s`，核心 CPU 求解耗时 `27.41 s`。下图为 ParaView 无头渲染沿 $y = 125.05\text{ m}$ 截面导出的四区域网格，并以半透明绿色叠加活跃树冠单元区。

![过街谷中心 Y 等于 125 米全计算域多区域结构化 XZ 纵剖网格 ParaView 渲染图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/mesh_full.png)

![街谷内部多孔树冠单元区与墙地共形网格局部放大 ParaView 渲染图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/mesh_zoom.png)

绿色高亮的 `2` 乘 `4` 共 `8` 个剖面单元对应三维 `trees` 单元区的 `16` 个六面体单元，包络为 $x \in [63.92, 66.08]\text{ m}$、 $y \in [120.86, 129.14]\text{ m}$、 $z \in [3.92, 7.80]\text{ m}$。

树冠单元嵌于 `air` 域内部。底部 `street` 表层 `0.10 m` 砖层加密 `10` 层，下方为 `1.90 m` 土壤 `12` 层。两侧 `0.09 m` 砖墙与空气域经映射面衔接。

五个区域执行 `checkMesh -region` 后均为零非正交角、失败检查数为 `0`。详细指标与共轭界面面数列于下两表。

| 区域名称 | 单元数（全六面体） | 总面数（内部面） | 最大非正交角 | 最大扭曲度 | 最大长宽比 | 总体积 | 质检结果 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `air` | `62,032` | `192,688`（`179,504`） | `0.000°` | `1.65e-13` | `66.81` | `3.44e+06 m³` | 通过 |
| `vegetation` | `62,016` | `192,660`（`179,436`） | `0.000°` | `1.44e-13` | `66.81` | `3.44e+06 m³` | 通过 |
| `street` | `7,040` | `22,364`（`19,876`） | `0.000°` | `9.09e-14` | `291.49` | `1,000.0 m³` | 通过 |
| `leeward` | `3,200` | `10,340`（`8,860`） | `0.000°` | `7.28e-14` | `390.37` | `45.0 m³` | 通过 |
| `windward` | `3,200` | `10,340`（`8,860`） | `0.000°` | `9.09e-14` | `390.37` | `45.0 m³` | 通过 |

| 耦合界面对 | 空气与辐射侧补丁面数 | 固体或树冠侧补丁面数 | 边界映射类型 |
| :--- | :---: | :---: | :---: |
| 街谷路面（`air_to_street` 与 `street_to_air`） | `308` | `320` | `mappedWall` |
| 背风砖墙（`air_to_leeward` 与 `leeward_to_air`） | `308` | `320` | `mappedWall` |
| 迎风砖墙（`air_to_windward` 与 `windward_to_air`） | `308` | `320` | `mappedWall` |
| 树冠辐射包络（`vegetation` 区域 `air_to_vegetation`） | `40`（包络面） | `16`（内部单元） | `mappedInternal` |

### 4.2 树冠辐射衰减与首小时收敛审计

空气域中，`topoSet` 选取中心落于 `[64, 66] × [120, 130] × [4, 8] m` 的 `16` 个单元组成 `trees` 单元区，`setFields` 赋值为 `LAD = 1.0 m²/m³`。`splitMeshRegions` 将该 `16` 个单元从 `62,032` 个空气单元中剥离，得到 `62,016` 单元的 `vegetation` 辐射网格与 `40` 个 `air_to_vegetation` 包络面。

- `calcLAI -region air` 在 `1.48 s` 内完成双向插值，参数为 `minCellSizeFactor = 10`、`minCellL = 5.773 m`。其中 `minCellSizeFactor` 控制光线积分辅助笛卡尔网格步长相对空气域最小单元等效边长 $V _ {\min}^{1/3}$ 的缩放倍率，本案最小单元体积 `0.1924 m³` 对应 $0.1924^{1/3} \times 10 \approx 5.773\text{ m}$，在积分精度与内存开销间保持平衡；`vegLocalCoarseCf = 200` 对应由 `viewFactorsDict` 各受照补丁聚合上限决定的植被局部受照辐射粗化面数量，用于向壁面投影遮荫光学厚度。工具追踪 `25` 个整点太阳方向，在 `16` 个白昼方向上检测到树冠截光，写出 `constant/vegetation/kcLAIboundary` 与 `constant/air/divqrsw`。正午 `12:00` 与 `13:00` 时，`289` 个粗化面中有 `37` 个面产生部分衰减，另 `63` 个为建筑完全阴影面。单面最大光学厚度 $k_c\thinspace\text{LAI}$ 达 `2.397`，最低透射率 `9.1%`，削减率 `90.9%`。`13:00` 时 `16` 个树冠单元体积短波吸收散度均值 `-58.74 W/m³`，峰值 `-94.93 W/m³`。下午 `15:00` 斜射穿过对角长路径时，峰值 $k_c\thinspace\text{LAI}$ 增至 `2.838`，削减率 `94.1%`。
- `viewFactorsGen -region vegetation` 基于 `289` 个粗化面生成长波视角因子矩阵 `F`，文件大小 `116.6 KB`，以及 `skyViewCoeff`。
- `solarRayTracingGen -region vegetation` 针对 `6` 个实体与树冠补丁的 `220` 个粗化面生成 `sunViewCoeff` 与 `solarLoadFineFaces`。

当前画布配置采用 `Air Iterations = 1000`、`standard_second_order` 离散格式与 `humidity_reference_ = auto`，首小时在第 `303` 步达到[原街谷树冠案例的空气域判据](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/streetCanyon_CFDHAM_veg/system/air/fvSolution)。修正压力初始残差为 `7.96e-5`，低于 `1e-3`，速度分量、焓、比湿及湍流量均低于 `1e-4`；植被子循环单独检查叶温，末次相对残差为 `4.35e-6`。将 `Hours` 调至 `24` 并保持默认网格与气象序列连续推进至 `86400 s`，全部 `24` 个小时均达上述判据，每小时迭代 `143` 至 `303` 次，合计 `4,666` 次。逐小时末步的修正压力残差最大为 `3.33e-4`，垂向速度为 `9.98848e-5`，比湿为 `3.84e-5`。第 `18` 小时日落蒸腾停止后，求解器在 `humidityDatum` 差分框架下验证零差分解严格满足含边界项的无源离散方程，该小时在第 `177` 步收敛。

下文残差表、质量通量审计以及第 `6` 节的流场切片与表面温度归档数据取自上限设为 `120` 次空气迭代的历史基准配置，用于对照固定步数上限下空气域与叶温子循环的迭代进程。该归档配置的 `Hours = 1` 对应 `t = 3600 s` 即苏黎世夏季 `01:00` 夜间无日照小时，空气域完成 `120` 步稳态迭代，叶温求解子循环相对残差小于 `9.61e-05`，主要变量初始残差列于下表。引用下文数据时应区分上述两套迭代上限条件，开展严格定量对标时应保持当前画布的 `1000` 步收敛配置。

| 求解变量 | 第 1 步残差 | 第 30 步残差 | 第 60 步残差 | 第 90 步残差 | 第 120 步残差 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `3.07e-03` | `1.88e-03` | `1.53e-03` | `1.25e-03` |
| $U_y$ | `1.00e+00` | `1.67e-02` | `1.02e-02` | `8.28e-03` | `7.58e-03` |
| $U_z$ | `1.00e+00` | `2.20e-02` | `1.39e-02` | `1.10e-02` | `1.10e-02` |
| $p _ {\text{rgh}}$ | `9.27e-01` | `4.14e-02` | `2.89e-02` | `2.50e-02` | `1.48e-02` |
| $h$ | `2.57e-02` | `1.16e-02` | `8.50e-03` | `7.70e-03` | `3.85e-03` |
| $w$ | `1.00e+00` | `7.61e-03` | `1.36e-02` | `1.10e-02` | `1.41e-02` |
| $k$ | `1.00e+00` | `1.48e-02` | `1.39e-02` | `4.49e-03` | `1.96e-03` |
| $\varepsilon$ | `9.65e-01` | `3.14e-03` | `1.68e-03` | `8.38e-04` | `6.55e-04` |

`t = 3600 s` 时质量通量审计显示，`inlet` 共 `1,104` 面，流量 `-103,720.684 kg/s`。`outlet` 共 `1,104` 面，流量 `+103,720.764 kg/s`。

净不平衡量 `+0.0802 kg/s`，相对误差 `0.0000773%`，壁面与滑移面通量为机器零。三固体域各自经 `125` 子步由 `6 s` 增至 `30 s` 抵达 `3600 s`，累计误差依次为 `5.62e-09`、`5.70e-07` 与 `1.09e-06`。

## 5. 对照街谷中轴的夜间与正午切片

第四阶段将探针切片构建、时序采样与云图预览解耦，可调整切片位置或切换小时索引而无需重算流体与固体场。

![解耦中心纵剖网格采样、时序帧筛选与 Ladybug 预览 Grasshopper 局部画布](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/gh_snippet_04_post_probe_and_preview.png)

上排名为 `Slice Origin` 的 `Construct Point` 以面板 `30`、`0` 与滑块 `Slice Y (m) = 125.0` 定义原点，滑块范围 `100.0` 至 `150.0 m`。

经 `XZ Plane`、`Rectangle` 的 `X = 0 To 70` 与 `Y = 0 To 25`、`Boundary Surfaces` 及 `Mesh Surface` 划分为 `70` 乘 `25` 共 `1,750` 个 `1.0 m` 采样单元。`Slice Y (m) = 125.0` 时切片纵穿 `Y ∈ [120, 130] m` 树冠正中。

下排 `BF Post Probe Grid` 接收 `Probe Mesh`、名称 `section` 与面板 `U`、`T`、`w`，输出接入 `BF Probe Series` 的 `_probe_cloud` 端口。

后者接收 `case_dir`、`region_ = air` 与 `Run Probe` 开关，调用 `foamPostProcess -region air` 批量提取全部时刻。建筑内 `200` 点按原索引置空，其余 `1,550` 点对齐输出。

`List Item` 经 `Hour Index` 滑块选帧，范围 `0` 至 `23`，送入 `BF Load Probe Result`。配合下拉列表 `Field`、`color_mode_ = 1` 以及 `LB Color Range` 索引 `0` 与 `LB Legend Parameters`，最终在 `LB Preview VisualizationSet` 完成渲染。其中 `color_mode_` 支持 `0` 单元常色、`1` 连续平滑、`2` 格心点与 `3` 邻域平滑四种着色模式。

## 6. 冠内风速与铺装表面的昼夜温差

以下对比默认夜间首小时 `t = 3600 s` 与正午 `12:00` 时刻的求解结果。将 `Hours (1-24)` 调至 `12` 后求解至 `t = 43200 s`，在 `List Item` 选 `Hour Index = 11` 查看正午帧。

12 小时计算耗时 `359.27 s`，写出 `3600 s` 至 `43200 s` 共 12 帧。正午时刻入口流量 `-102,081.14 kg/s`，出口流量 `+102,080.96 kg/s`，相对质量守恒误差 `0.000174%`。

以下三张 $y = 125.0\text{ m}$ 正午切片图对齐画布 `LB Color Range` 索引 `0` 与 `color_mode_ = 1`。两栋建筑内的 `200` 个采样单元留白，绿色虚线框标示树冠 $x \in [64, 66]\text{ m}$、 $z \in [4, 8]\text{ m}$。

![街谷中心纵剖面 Y 等于 125 米正午速度幅值分布切片图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/field_U.svg)

![街谷中心纵剖面 Y 等于 125 米正午空气温度分布切片图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/field_T.svg)

![街谷中心纵剖面 Y 等于 125 米正午树冠蒸腾水汽比湿羽流切片图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/field_w.svg)

正午 `12:00` 沿 $y = 125.0\text{ m}$ 纵剖面各功能分区的统计汇总见下表。

| 纵剖面功能分区（有效点数） | 平均 $\lVert\mathbf{U}\rVert$ | 平均 $U_x$ | 平均 $U_z$ | 平均 $T$ | 平均 $w$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 全切片范围（`1,550`） | `3.561 m/s` | `+3.274 m/s` | `+0.468 m/s` | `17.23 °C` | `0.008298 kg/kg` |
| 上游近地来流区（`200`） | `2.346 m/s` | `+2.190 m/s` | `+0.472 m/s` | `17.55 °C` | `0.008297 kg/kg` |
| 街谷核心全区（`100`） | `0.483 m/s` | `+0.135 m/s` | `+0.440 m/s` | `18.10 °C` | `0.008311 kg/kg` |
| 树冠下方净空廊道（`40`） | `0.353 m/s` | `+0.096 m/s` | `+0.319 m/s` | `18.39 °C` | `0.008302 kg/kg` |
| 树冠多孔单元内部（`8`） | `0.545 m/s` | `+0.279 m/s` | `+0.467 m/s` | `17.82 °C` | `0.008340 kg/kg` |
| 树冠背风侧间隙（`16`） | `0.797 m/s` | `+0.252 m/s` | `+0.745 m/s` | `18.01 °C` | `0.008306 kg/kg` |
| 树冠迎风侧间隙（`16`） | `0.400 m/s` | `+0.112 m/s` | `+0.379 m/s` | `17.89 °C` | `0.008320 kg/kg` |
| 树冠顶部过渡层（`20`） | `0.535 m/s` | `+0.082 m/s` | `+0.474 m/s` | `17.85 °C` | `0.008316 kg/kg` |
| 屋顶上方剪切层（`150`） | `2.032 m/s` | `+1.937 m/s` | `+0.439 m/s` | `18.25 °C` | `0.008300 kg/kg` |
| 东建筑下游尾流区（`200`） | `0.821 m/s` | `-0.761 m/s` | `+0.197 m/s` | `16.54 °C` | `0.008297 kg/kg` |

### 6.1 冠层阻滞与昼夜蒸腾羽流

正午西风越过 `bldg_west` 屋顶，全切片最大风速为 `6.526 m/s`，剪切层平均为 `2.032 m/s`。街谷背风间隙、冠内与迎风间隙的平均风速分别为 `0.797`、`0.545` 和 `0.400 m/s`。冠下净空平均风速为 `0.353 m/s`，最低为 `0.101 m/s`。这些是不同区域的空间平均值。要判断气流依次穿过哪些区域，需再看同一剖面的速度矢量。

夜间首小时的街谷与冠内平均风速分别为 `1.789` 和 `2.023 m/s`，正午街谷平均垂直速度为 $U_z=+0.440\ \mathrm{m/s}$。昼夜气象和地表温度都在变化。若要单独评估冠层阻力，应在同一气象时刻比较有树与无树的工况。

在夜间 `01:00` 时， $I _ {\text{DN}} = I _ {\text{dif}} = 0\text{ W/m}^2$，气孔阻力升至 `1,727.3` 至 `1,749.2 s/m`，超过最小气孔阻力 `150 s/m` 的 `11.5` 倍。 $H(R_g) = 0$ 使蒸腾为零，空气域比湿保持 `0.007448 kg/kg`。

进入正午 `12:00` 时， $I _ {\text{DN}} = 868.2\text{ W/m}^2$、 $I _ {\text{dif}} = 116.3\text{ W/m}^2$。`16` 个树冠单元气孔阻力降至 `183.95` 至 `426.01 s/m`，均值 `276.91 s/m`，叶温稳定于 `18.97` 至 `19.35 °C`，均值 `19.18 °C`。

在 `field_w.svg` 中，比湿由上游 `0.008297 kg/kg` 升至树冠内部切片均值 `0.008340 kg/kg`，切片峰值 `0.008351 kg/kg`。三维冠心峰值达 `0.008368 kg/kg`，增湿 `+0.0710 g/kg`，并向迎风间隙 `0.008320 kg/kg` 与冠顶 `0.008316 kg/kg` 扩散。

在 `field_T.svg` 中，冠内空气均温 `17.82 °C`，范围 `17.74` 至 `17.89 °C`，低于路面边界层 `18.39 °C` 与屋顶剪切层 `18.25 °C`。

### 6.2 街谷路面昼夜辐射反转

下图双联云图对比正午 `12:00` 与夜间 `01:00` 街谷路面 `street_to_air` 的表面温度分布，覆盖 $y \in [100, 150]\text{ m}$、 $x \in [60, 70]\text{ m}$。绿色虚线框标出树冠地面正投影区域。

![正午短波树荫降温与夜间长波天空遮蔽保温街谷路面温度昼夜对照图](assets/umcf-tutorial-04-streetcanyon-cfdham-veg/field_solid_T.svg)

三个多孔固体域与树冠在夜间首小时及正午的响应指标汇总如下表。

| 多孔固体与树冠响应指标 | 夜间首小时（`t = 3600 s`） | 正午时刻（`t = 43200 s`） |
| :--- | :---: | :---: |
| 树冠叶温 $T_l$ 均值（范围） | `14.15 °C`（`14.05` 至 `14.27 °C`） | `19.18 °C`（`18.97` 至 `19.35 °C`） |
| 树冠气孔阻力 $r_s$ 范围 | `1,727.3` 至 `1,749.2 s/m` | `183.95` 至 `426.01 s/m` |
| 路面树荫投影区短波吸收 $q_s$ 均值 | `0.0 W/m²` | `195.4 W/m²`（最低 `168.4 W/m²`） |
| 路面日照中轴线短波吸收 $q_s$ 均值 | `0.0 W/m²` | `595.5 W/m²`（全补丁峰值 `610.8 W/m²`） |
| 路面冠下净长波通量均值 | `-31.85 W/m²` | — |
| 路面开敞区净长波通量均值 | `-51.61 W/m²` | — |
| 路面全补丁长波均值与最小值 | — | `-129.08` 与 `-175.11 W/m²` |
| `street` 树荫核表面温度 $T_s$ 均值 | `14.91 °C`（最高 `15.26 °C`） | `39.05 °C`（最低 `27.00 °C`） |
| `street` 开敞中轴表面温度 $T_s$ 均值 | `12.64 °C`（最低 `10.83 °C`） | `60.58 °C`（两翼低风带均值 `82.96 °C`） |
| `leeward` 砖墙外表面 $T_s$ 均值（含湿量） | `13.33 °C`（`7.836 kg/m³`） | `33.43 °C`（`7.974 kg/m³`） |
| `windward` 砖墙外表面 $T_s$ 均值（含湿量） | `12.55 °C`（`7.836 kg/m³`） | `33.00 °C`（`7.848 kg/m³`） |

表中空栏表示该区域的对应统计量未列出。比较树冠下与开敞路面的差异时，使用同一时刻、同一类区域的均值。正午全路面的长波最小值不能代替开敞区均值。

夜间 `01:00` 时，路面与砖墙由 `26.85 °C` 向 `12.62 °C` 冷空气与夜空散热。在树冠下方 $y \in [120, 130]\text{ m}$，包络面 `air_to_vegetation` 遮挡天空视角，净长波热损失由开敞区 `-51.61 W/m²` 降至 `-31.85 W/m²`，降幅 `38.3%`。

冠下均温 `14.91 °C`，比开敞路段 `12.64 °C` 高 `+2.27 °C`。两侧砖墙中段较街口高 `0.45 °C` 至 `0.76 °C`，内表面维持 `25.36` 至 `25.42 °C`，跨墙温差约 `12.0 °C`。

正午 `12:00` 时，太阳位于正南偏东高空，苏黎世 `sunPosVector = (0.109, -0.401, 0.910)`，树荫向北偏投至 $x \in [64, 66]\text{ m}$、 $y \in [120, 134]\text{ m}$。经 `calcLAI` 衰减后，树荫核心短波吸收由开敞中轴 `595.5 W/m²` 降至 `195.4 W/m²`，降幅 `67.2%`，局部最低 `168.4 W/m²`，全补丁最低 `104.8 W/m²`。

以树荫核心均温减去开敞中轴均温，夜间为 `14.91 − 12.64 = +2.27 K`，正午为 `39.05 − 60.58 = −21.53 K`。夜间冠下长波散热较少，正午树荫核心吸收的短波比开敞中轴少 `400.1 W/m²`，温差符号随之改变。两项温差都针对铺装表面。行人高度气温应从空气域另取同一时刻的剖面。

在材料内部，`street` 区的 `1.90 m` 土壤层体积平均含湿量保持在 `21.309 kg/m³`，两面砖墙为 `7.85` 至 `7.97 kg/m³`。

> [!NOTE]
> 默认树冠仅占 `2 × 2 × 4` 个空气单元。第 `120` 次空气迭代时，正午未遮阴的低风速路段出现约 `82.96 °C` 的高表温。核对这一读数时，可先加密冠层和近地单元，再增加空气迭代次数，对照同一区域的换热系数和表温。

## 参考文献

- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).
- Manickathan, L., Defraeye, T., Allegrini, J., Derome, D., & Carmeliet, J. (2018). *Parametric study of the influence of environmental factors and tree properties on the transpirative cooling effect of trees*. Agricultural and Forest Meteorology, 248, 259–274. DOI: [`10.1016/j.agrformet.2017.10.014`](https://doi.org/10.1016/j.agrformet.2017.10.014).
- Kubilay, A., Allegrini, J., Strebel, D., Zhao, Y., Derome, D., & Carmeliet, J. (2020). *Advancement in urban climate modelling at local scale: Urban heat island mitigation and building cooling demand*. Atmosphere, 11(12), 1313. DOI: [`10.3390/atmos11121313`](https://doi.org/10.3390/atmos11121313).
- Janssen, H., Blocken, B., & Carmeliet, J. (2007). *Conservative modelling of the moisture and heat transfer in building components under atmospheric excitation*. International Journal of Heat and Mass Transfer, 50(5–6), 1128–1140. DOI: [`10.1016/j.ijheatmasstransfer.2006.06.048`](https://doi.org/10.1016/j.ijheatmasstransfer.2006.06.048).

## 相关页面

- [街谷土壤 HAM 与草地](Case-UMCF-Tutorial-03-StreetCanyon-CFDHAM-Grass.md)
- [建筑群 SnappyHexMesh 与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)
- [建筑群局部 HAM 与树群](Case-UMCF-Tutorial-06-WindAroundBuildings-CFDHAM-Veg.md)
- [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 街谷土壤热湿耦合与草地蒸散

把砖铺路面换成草地后，白天到达土壤的短波辐射有多少？夜里草叶停止蒸散，地表还会继续降温吗？这两个问题分别涉及叶片对短波的截留和地表对夜空的长波散热。把夜间与正午的结果并列，才能分辨这些过程各自在什么时候起作用。

本文围绕仓库中的 Grasshopper 案例 [`examples/grasshopper/umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh`](../examples/grasshopper/umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh) 展开，复刻自 `urbanMicroclimateFoam-tutorials` 中的 `streetCanyon_CFDHAM_grass`。

沿用[多孔固体街谷](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)的两面砖墙，将路面改为多孔土壤，再为表面指定草地属性。先读默认首小时，随后将同一模型推进至正午，沿深度追踪土壤内部的温度变化。架空植被的处理见[体积树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)，单一空气域中的草地处理见[街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md)。

## 1. 街谷土壤热湿与草地蒸散控制方程

### 1.1 四区域几何构型

本案例延续对称街谷构型。西楼 `bldg_west` 占据 $x \in [50, 60]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$。

东楼 `bldg_east` 占据 $x \in [70, 80]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [0, 10]\text{ m}$。街谷净宽 $W = 10.0\text{ m}$、高 $H = 10.0\text{ m}$、展长 $L = 50.0\text{ m}$，满足 $H/W = 1.0$ 与 $L/H = 5.0$。

外围空气计算域覆盖 $x \in [0, 230]\text{ m}$、 $y \in [0, 250]\text{ m}$、 $z \in [0, 60]\text{ m}$。上游来流净距 $5H$，下游尾流净距 $15H$，两侧净距各 $10H$，域顶净空 $6H$。

与[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md) 中的砖石路面不同，街谷底部固体域 `street` 占据 $x \in [60, 70]\text{ m}$、 $y \in [100, 150]\text{ m}$、 $z \in [-2.0, 0.0]\text{ m}$，整体采用 `2.0 m` 全剖面 `16` 层法向加密 `Soil` 模型，取消表层砖石垫层。

两侧临街立面保留 `0.09 m` 厚 `10` 层 `Hamstad5Brick` 砖墙，包括西侧背风墙 `leeward` 与东侧迎风墙 `windward`。

`leeward` 占据 $x \in [59.91, 60.0]\text{ m}$，`windward` 占据 $x \in [70.0, 70.09]\text{ m}$。背侧均经 $h _ {\text{in}} = 0.405\text{ W/(m}^2\cdot\text{K)}$ 连接恒温 $20.0\text{ °C}$ 室内空气，合 $293.15\text{ K}$。该换热系数显著低于常规室内对流值，因两面 `0.09 m` 单层砖墙网格未显式建出内保温层，`0.405` 等效折合了内保温热阻与室内表面热阻，总等效热阻 $R = 1/0.405 \approx 2.47\text{ m}^2\cdot\text{K/W}$。草地覆被绑定至 `air_to_street` 并激活 `simpleGrass`。

### 1.2 空气域、草地冠层与多孔固体多层耦合方程

空气域 `air` 内，`bfUrbanHAM` 采用 `heRhoThermo`、`incompressiblePerfectGas` 与标准 $k\text{-}\varepsilon$ 湍流模型。承接[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md) 中的双时间尺度顺序算子分裂机制，每个宏观气象小时步 $[t_n, t_{n+1}]$ 起点先依据上一小时末固体表温与 $t_{n+1}$ 时刻气象强迫执行空气域定常 SIMPLE 迭代，并在每次空气内部迭代中同步更新草地冠层能量与蒸散源项，随后求解长短波视角系数辐射，再以自适应子步与 Picard 内迭代推进三块多孔固体域至 $t_{n+1}$。空气域稳态控制方程组如下。

$$\nabla \cdot (\rho \mathbf{u}) = 0, \qquad \nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right] - C_f \rho \lvert\mathbf{u}\rvert\mathbf{u}$$

$$\nabla \cdot (\rho \mathbf{u} h) + \nabla \cdot \left(\rho \mathbf{u}\frac{\lvert\mathbf{u}\rvert^2}{2}\right) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + \rho(\mathbf{u}\cdot\mathbf{g}) + S_{h,\text{grass}}, \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot \left(D_{w,\text{eff}}\nabla w\right) + S_{w,\text{grass}}$$

有效动态热扩散率 $\alpha_{\text{eff}} = \mu/\text{Pr} + \alpha_t$ 与有效动态水汽扩散率 $D_{w,\text{eff}} = \rho D_m + \rho\nu_t/\text{Sc}_t$ 均具有 $\text{kg/(m}\cdot\text{s)}$ 量纲，其中 $D_m = 2.5 \times 10^{-5}\text{ m}^2/\text{s}$、$\text{Sc}_t = 0.7$、$\text{Pr} = 0.7$、$\text{Pr}_t = 0.85$。动量方程末项 $-C_f\rho\lvert\mathbf{u}\rvert\mathbf{u}$ $[\text{N/m}^3]$、显焓源项 $S_{h,\text{grass}}$ $[\text{W/m}^3]$ 与比湿源项 $S_{w,\text{grass}}$ $[\text{kg/(m}^3\cdot\text{s)}]$ 仅作用于紧贴 `air_to_street` 草地补丁的近壁首层空气单元，并经 `humidity_reference_ = auto` 在组装比湿方程前平移均匀入口比湿基准 $w_{\text{ref}}(t_{n+1})$，消除微弱梯度下的浮点截断误差。

在 `air_to_street` 补丁上，`simpleGrass` 设 $\text{LAI} = 2.0$、短波消光系数 $\beta = 0.5$、拖曳系数 $C_d = 0.2$、土壤背景反照率 $\alpha_{\text{soil}} = 0.4$、草叶特征尺度 $l = 0.1\text{ m}$、气孔阻力 $r_s = 200\text{ s/m}$ 与单面蒸散系数 $n_{\text{evap}} = 1$。记近壁首层空气单元法向厚度为 $\Delta z_1 = 2/\delta_f$，其中 $\delta_f$ 为补丁面心到首层单元中心的法向距离倒数，模型通过内迭代求解草叶温度 $T_g$，并将叶面通量折算为首层空气体积源项。

$$Q_{s,\text{abs}} = q_s \left(1 - e^{-\beta\thinspace\text{LAI}} + \alpha_{\text{soil}}\thinspace e^{-\beta\thinspace\text{LAI}}\right), \qquad r_a = 131.035\sqrt{\frac{l}{\lvert\mathbf{u}_c\rvert}}$$

$$h_{ch} = \frac{2\rho_a c_{pa}}{r_a}, \qquad h_{cm} = \frac{\rho_a R_a}{p R_v (r_a + r_s)}, \qquad E = H(Q_{s,\text{abs}})\thinspace n_{\text{evap}}\thinspace h_{cm}\left(p_{v,\text{sat}}(T_g) - p_v\right)$$

$$T_g = T_c + \frac{q_r + 6(T_s - T_g) + Q_{s,\text{abs}} - \lambda E\thinspace\text{LAI}}{h_{ch}\thinspace\text{LAI}}$$

$$S_{h,\text{grass}} = h_{ch}\left(T_g - T_c\right)\frac{\text{LAI}}{\Delta z_1}, \qquad S_{w,\text{grass}} = E\frac{\text{LAI}}{\Delta z_1}, \qquad C_f = C_d\frac{\text{LAI}}{\Delta z_1}$$

夜间无短波辐射时 $Q_{s,\text{abs}} = 0$，阶跃函数 $H(Q_{s,\text{abs}}) = 0$ 使气孔关闭，蒸散速率 $E$ 归零，但草叶仍参与长波辐射屏蔽并经 $q_{r,\text{soil}} = 6(T_g - T_s)$ 缓冲土壤表面向夜空的辐射散热（Malys 等，2014）。空气动力学阻力经验常数 `131.035` 量纲为 $\text{s}^{1/2}/\text{m}$，源自平板层流叶表边界层传热传质理论（Schuepp，1993；Manickathan 等，2018），被 `bfUrbanHAM` 的 `simpleGrass` 与 `simplifiedVegetation` 模块共同采纳。叶土间线性化长波辐射换热项 $6(T_s - T_g)$ 由斯蒂芬玻尔兹曼公式在常温 $T_m \approx 300\text{ K}$ 附近展开得到，即 $4\varepsilon\sigma T_m^3 \approx 5.7\text{–}6.0\text{ W/(m}^2\cdot\text{K)}$，在模型中取常系数 `6 W/(m² K)`。短波消光系数 $\beta = 0.5$ 对应叶片倾角呈球形随机分布的理论值，区别于部分简化树冠算例取用的经验值 `0.6`，具体见[街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md)。系数 $n_{\text{evap}} = 1$ 表示仅叶片单侧气孔向外释放蒸腾水汽，而显热对流系数 $h_{ch}$ 中的因子 `2` 对应叶片上下双面同步参与显热交换。

在大气、草地冠层与土壤基质构成的三层耦合辐射传热路径中，`viewFactorSky` 在识别到 `grassPatches` 后会以草叶温度四次方 $T_g^4$ 替代土壤表面温度 $T_s^4$ 参与街谷长波角系数求解，所得净长波通量 $q_r$ 直接作用在草叶能量平衡中；下方土壤侧热边界 `CFDHAMsolidTemperatureCoupledMixed` 则自动将长波项替换为叶土辐射交换 $q_{r,\text{soil}} = 6(T_g - T_s)$，并将短波项按 Beer-Lambert 透射与土壤反射衰减为 $q_{s,\text{soil}} = q_s e^{-\beta\thinspace\text{LAI}}(1 - \alpha_{\text{soil}})$。代入 $\text{LAI} = 2.0$ 与 $\beta = 0.5$，草层短波透射率为 $e^{-1} \approx 0.368$，即到达土壤表面的短波占冠层上方 $q_s$ 的 `36.8%`；扣除 $\alpha_{\text{soil}} = 0.4$ 反射后，土壤净吸收 `22.1%`，草层净吸收直接截留与土壤向上反射回波之和，占比达 `77.9%`。白天草叶经潜热通量 $Q_{\text{lat}} = \lambda E\thinspace\text{LAI}$ 将吸收辐射能转化为蒸发潜热，其中 $\lambda = 2.5 \times 10^6\text{ J/kg}$，同步压低草叶与土壤温升并向近地空气释放蒸腾水汽。

需要严格区分流固界面湿分边界条件与草地冠层蒸散源项在 `bfUrbanHAM` 中的职责分工。求解器源码同时实现了不透湿零通量边界对 `CFDHAMfluidMoistureCoupledImpermeable` 与 `CFDHAMsolidMoistureCoupledImpermeable`，以及面向裸露透湿多孔基质的直接蒸发边界对 `CFDHAMfluidMoistureCoupledMixed` 与 `CFDHAMsolidMoistureCoupledMixed`。后一套透湿边界依据固体表面温度 $T_s$ 与毛细压力 $p_c$ 按 Kelvin 方程 $p_{v,s} = p_{v,\text{sat}}(T_s)\exp\left(\frac{p_c}{\rho_l R_v T_s}\right)$ 确定界面平衡比湿 $w_{\text{wall}} = 0.62198\,p_{v,s}/p$，在固体侧将对流蒸发通量 $g_{\text{conv}} = \rho(D_m + \nu_t/\text{Sc}_t)(w_{c,\text{air}} - 0.62198\,p_{v,s}/p_{\text{ref}})\delta_f$ 与相变潜热项 $(c_v(T_s - T_{\text{ref}}) + L_v)g_{\text{conv}}$ 耦合入毛细压力与温度边界。与[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md) 铺装算例对照，本教程草地算例复刻上游 `streetCanyon_CFDHAM_grass` 设定，在 `air_to_street`、`air_to_leeward` 与 `air_to_windward` 界面上保持 `CFDHAMfluidMoistureCoupledImpermeable` 与 `CFDHAMsolidMoistureCoupledImpermeable`，由 `simpleGrass` 冠层模型统一承担草地覆盖地表的日间气孔蒸腾供湿与潜热汇，而下方 `2.0 m` 土壤多孔域则通过遮荫后的短波 $q_{s,\text{soil}}$、叶土长波 $q_{r,\text{soil}}$ 与近壁对流 $h_c(T_{c,\text{air}} - T_s)$ 驱动内部热湿传递。这一配置严格解释了为何夜间 `01:00` 气孔关闭后空气比湿全域维持均匀来流值 `0.007448 kg/kg`，且 `12` 小时内土壤毛细压力仅在内部热湿耦合扩散下产生千帕级微幅偏移。

三块多孔固体域在自适应时间步与 Picard 非线性内迭代下推进一致的毛细压力 $p_c$ 与固体温度 $T_s$ 耦合偏微分方程，子步长上限设为 `30 s`（Janssen 等，2007；Kubilay 等，2018）。

$$C_m\frac{\partial p_c}{\partial t} = \nabla \cdot \left[\left(K_l + K_v\right)\nabla p_c + K_{pT}\nabla T_s - K_l\rho_l\mathbf{g}\right]$$

$$\left(\rho_0 c_{p,0} + c_l w_s\right)\frac{\partial T_s}{\partial t} = \nabla \cdot \left[\lambda_m(w_s)\nabla T_s\right] + \nabla \cdot \left[\left(c_v(T_s - T_{\text{ref}}) + L_v\right)\left(K_v \nabla p_c + K_{pT}\nabla T_s\right)\right] + \nabla \cdot \left[c_l(T_s - T_{\text{ref}})K_l\left(\nabla p_c - \rho_l\mathbf{g}\right)\right]$$

式中比湿容 $C_m = \partial w_s/\partial p_c$ $[\text{kg/(m}^3\cdot\text{Pa)}]$、液态导湿率 $K_l$ $[\text{s}]$、等温水汽导湿系数 $K_v = \delta_v p_v / (\rho_l R_v T_s)$ $[\text{s}]$ 与热驱动水汽扩散系数 $K_{pT} = \delta_v p_v (\rho_l L_v - p_c) / (\rho_l R_v T_s^2)$ $[\text{kg/(m}\cdot\text{s}\cdot\text{K)}]$ 分别对应源码场 `Crel`、`Krel`、`K_v` 与 `K_pt`，热量方程完整计入含湿有效导热、水汽相变潜热与显焓输运以及液态水毛细与重力平流显焓，各常数取值与量纲验证同[街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)。

`Soil` 采用单峰 van Genuchten 持水曲线，饱和含水量 $w_{\text{sat}} = 419\text{ kg/m}^3$、干密度 $\rho_0 = 1150\text{ kg/m}^3$、干比热容 $c_{p,0} = 650\text{ J/(kg}\cdot\text{K)}$、干导热系数 $\lambda_1 = 1.5\text{ W/(m}\cdot\text{K)}$、饱和水力传导率 $K_s = 0.35\text{ m/h}$。

`Hamstad5Brick` 采用双峰持水曲线，$w_{\text{sat}} = 373.5\text{ kg/m}^3$、$\rho_0 = 1600\text{ kg/m}^3$、$c_{p,0} = 1000\text{ J/(kg}\cdot\text{K)}$、$\lambda_1 = 0.682\text{ W/(m}\cdot\text{K)}$。

固体初始温度统一设为 $T_{s,0} = 300.0\text{ K}$，合 `26.85 °C`，初始毛细压力 $p_{c,0} = -10.0\text{ MPa}$，即 $-1.0 \times 10^7\text{ Pa}$。按 Kelvin 方程 $\phi = \exp\left(\frac{p_c}{\rho_l R_v T_s}\right)$ 在 $T_{s,0} = 300.0\text{ K}$ 下换算，取 $\rho_l = 1000\text{ kg/m}^3$ 与 $R_v \approx 461.52\text{ J/(kg}\cdot\text{K)}$，该初压对应约 `93%` 的孔隙初始相对湿度。在同一毛细吸力下，土壤平衡含水量为 `32.36 kg/m³`，超过砖材平衡含水量 `7.86 kg/m³` 的四倍，毛细储水与热惯性缓冲能力更强。

## 2. 原生街谷建模与气象画布

在米制单位 Rhino 8 文档中打开 [`03_streetCanyon_CFDHAM_grass.gh`](../examples/grasshopper/umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh) 后，全部写出与运行开关默认设为 `False`。第一阶段利用原生盒体、`BF Room` 与 `BF BlockMesh Settings` 组装空气域模型，并配置逐时气象强迫。

![街谷建筑房间、空气计算域与逐时气象 Grasshopper 局部画布](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/gh_snippet_01_canyon_rooms_and_model.png)

左上角高度滑块 `Roof (m)` 默认 `10.0`，范围 `6.0` 至 `20.0`，同步接入两枚 `Construct Domain` 的上界，下界均为 `0`。

上方名为 `Building West` 的 `Domain Box` 结合 `X = 50 To 60` 与 `Y = 100 To 150` 生成西楼，经 `BF Room` 命名为 `bldg_west`。下方名为 `Building East` 的 `Domain Box` 结合 `X = 70 To 80` 与 `Y = 100 To 150` 生成东楼，命名为 `bldg_east`。

两栋房间经名为 `Canyon Rooms` 的 `Merge` 合并拍平后接入 `BF Model.rooms_`。调整 `Roof (m)` 可同步更新建筑高度、28 块结构化网格与两侧砖墙高度。

左下角两枚 `Construct Point` 定义角点 `(0, 0, 0)` 与 `(230, 250, 60)`，连同尺度 `5.0` 接入名为 `Air Domain Mesh` 的 `BF BlockMesh Settings`。输出 `block_mesh` 连入 `BF Model.mesh_settings_`，设 `_study_type_ = umcf` 与 `_name_ = 03_streetCanyon_CFDHAM_grass`。在 `bfUrbanHAM` 街谷模式下，`BF BlockMesh Settings` 仅提供空气计算域的起止范围，网格写出器直接采用面向街谷分块的预设 `nx/ny/nz` 与壁面渐变比，其中上游取 `0.12`、下游与高空取 `8.0`、建筑与街谷取双向 `2.5` 与 `0.4`，向建筑壁面与地面逐级加密至近壁小尺度首层。传入的 `_cell_size_ = 5.0` 会被预设参数覆盖，调节网格疏密须通过 `BF UMCF Properties` 上的 `fine_grid_` 开关切换标准与加密两套预设。

右下角 `BF UMCF Weather` 设定正西向参考风速 `Wind (m/s) = 5.0`、风向 `Wind Dir (deg) = 270` 与气温偏移 `Temp Offset (K) = 0.0`。默认加载苏黎世夏季晴日 24 小时逐时气象序列，含 `Tambient`、`wambient`、`IDN`、`Idif` 与 `sunPosVector`。

### 2.1 轴测构型与纵剖拓扑对照

以下两张无头导出矢量图展示空气计算域、双栋 `10 m` 建筑、`2.0 m` 草地土壤区、两侧 `0.09 m` 砖墙与 `Y = 125.0 m` 采样框的拓扑关系。

![街谷多区域计算域、草地土壤固体与纵剖采样框三维轴测图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/geom_bc_iso.svg)

![街谷中轴面 Y 等于 125 米草地蒸散、多孔土壤热湿耦合与长短波辐射拓扑图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/geom_section_xz.svg)

西侧入口位于 $x = 0\text{ m}$，施加 $Z _ {\text{ref}} = 10.0\text{ m}$、 $z_0 = 0.03\text{ m}$ 的对数律风速剖面。街谷地面 $x \in [60, 70]\text{ m}$ 下延 `2.0 m` 的 `16` 层 `Soil` 土壤区，顶部铺覆 `LAI = 2.0` 的 `simpleGrass` 草被。

两侧立面嵌入 `0.09 m` 厚 `10` 层 `Hamstad5Brick` 砖墙。橙色框标示 $y = 125.0\text{ m}$ 处的 `70` 乘 `25` 采样窗口，覆盖 $x \in [30, 100]\text{ m}$、 $z \in [0, 25]\text{ m}$。

## 3. 草地土壤构造集与地表蒸散属性

第二阶段将多孔固体构造与地表生态覆被解耦为两枚正交组件，避免重复几何连线。

![GrassCanyon 构造集与草地蒸散地表属性协同配置 Grasshopper 局部画布](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/gh_snippet_02_grass_ham_and_surface_props.png)

左侧 `BF HAM Set` 昵称为 `GrassCanyon`，预设选用 `GrassCanyon`。墙体沿用 `0.09 m` 厚 `10` 层 `Hamstad5Brick`，`wall_albedo_ = 0.4`，发射率默认 `0.9`。

路面替换为 `2.0 m` 全深度 `16` 层 `Soil` 土壤，短波反照率 `ground_albedo_` 设为 `0.15` 用于街谷顶面短波反射率 `0/air/qs`，`indoor_temp_` 设为 `20.0`。`objs_` 悬空时输出模型级 `ham_set`，自动派生 `street`、`leeward` 与 `windward` 三块固体域。

右侧 `BF UMCF Surface Props` 昵称为 `Street Grass`，声明草地冠层属性。`_patches` 指向 `street`，`_land_cover_` 设为 `grass`，`_name_` 设为 `street_grass`。

滑块 `Grass LAI` 将 `_lai_` 设为 `2.0`，范围 `0.5` 至 `5.0`，草高取默认 `0.1 m`。写出器据此将 `street` 映射至 `air_to_street`，并生成 `constant/air/grassProperties` 激活 `simpleGrass`，同时写入冠层下土壤背景反照率 `albedoSoil = 0.4` 参与草叶二次反射吸收与土壤透射衰减计算。

若要考察 `Grass LAI` 的影响，先保持土壤构造、两侧墙体和气象时刻不变。增加叶面积指数会同时改变短波透射和蒸散项，应并列读取草叶温度、土壤表面温度和近地空气的 `w`，避免把温度变化全部归到遮挡作用上。

## 4. 土壤网格与首小时的热湿响应

第三阶段由 `BF UMCF Properties` 汇聚模型、气象、构造集与草地特征，经 `BF Run UMCF` 驱动四区域建网、辐射预处理与 `bfUrbanHAM` 求解，并配以 `BF Check Mesh` 核查空气域网格。

![UMCF 属性设置、bfUrbanHAM 求解启动与空气域网格检查 Grasshopper 局部画布](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/gh_snippet_03_umcf_props_and_run.png)

左端 `BF UMCF Properties` 接收 `_model`、迭代滑块 `_end_time_ = 1000`、草地特征 `features_`、逐时气象 `weather_` 与构造集 `ham_set_`。面板 `_solver_ = bfUrbanHAM` 锁定多区域耦合求解器。`_hours_` 默认设为 `1` 小时，范围 `1` 至 `24` 小时。`_max_step_` 设为 `30` 秒，`fine_grid_` 保持 `False`。

在 `turbulence_` 接入粗糙壁面 `KEpsilon`，`nut_max_coeff_` 取 `1e6`。`air_scheme_` 选 `standard_second_order`，速度和焓的松弛因子分别为 `0.7` 和 `0.72`。`humidity_reference_` 设为 `auto`，按入口比湿求解差值，输出仍为实际比湿。

中段 `BF Run UMCF` 接收配置好的模型 `_model`。其中 `_write` 控制写盘，`run_` 需配合 `_write = True` 使用并支持三态控制，传入 `0` 或 `False` 仅写出算例目录，传入 `1` 或 `True` 写盘并启动带实时残差监控窗口的求解进程，传入 `2` 则写盘并在静默后台运行。开启 `_write` 与 `run_` 后，依次执行四区域 `blockMesh`、`mappedWall` 补丁、`cellZone` 划分与 `hydrostatic` 初始化。

随后执行 `faceAgglomerate`、`viewFactorsGen`、`solarRayTracingGen` 与 `bfUrbanHAM` 求解。右端 `BF Check Mesh` 连接 `case_dir` 并设 `region_ = air`。

### 4.1 四区域网格质量与辐射预处理

以下两张 ParaView 无头离屏渲染图展示过街谷中轴面 $y = 125.0\text{ m}$ 的全计算域结构化网格，以及草地界面处空气域、`16` 层土壤与砖墙的局部衔接。

![过街谷中轴面 Y 等于 125 米的四区域全计算域 XZ 结构化网格 ParaView 无头渲染图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/mesh_full.png)

![街谷草地界面处空气网格与 16 层分级多孔土壤及砖墙衔接局部放大网格 ParaView 无头渲染图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/mesh_zoom.png)

绿色 `street` 土壤区沿深度 $z \in [-2.0, 0.0]\text{ m}$ 分为 `16` 层双侧渐变六面体，顶层厚 `0.0677 m`，中部渐增至 `0.2031 m`，水平 $X$ 向为 `10` 列均匀网格。上方空气域在街谷宽 $x \in [60, 70]\text{ m}$ 内采用 `14` 列双侧向壁面加密网格。两侧深褐色薄带为 `0.09 m` 厚的 `10` 层加密砖墙 `leeward` 与 `windward`。

四个子区域独立运行 `checkMesh` 后均为 `0` 失败检查通过，总单元数 `73,552`，详细指标汇总如下表。

| 计算子区域 | 六面体单元数 | 顶点数 | 最大长宽比 | 最大非正交角 | 最大扭曲度 | 区域体积 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `air` | `62,032` | `68,731` | `66.81` | `0.0°` | `1.65e-13` | `3,440,000 m³` |
| `street` | `5,120` | `6,171` | `23.08` | `0.0°` | `1.09e-13` | `1,000 m³` |
| `leeward` | `3,200` | `3,993` | `390.37` | `0.0°` | `7.28e-14` | `45 m³` |
| `windward` | `3,200` | `3,993` | `390.37` | `0.0°` | `9.09e-14` | `45 m³` |

耦合界面上，空气侧 `air_to_street`、`air_to_leeward` 与 `air_to_windward` 各含 `308` 个面元，即 `14` 乘 `22`。固体侧 `street_to_air`、`leeward_to_air` 与 `windward_to_air` 各含 `320` 个面元，即 `10` 乘 `32`，双方通过 `mappedWall` 完成空间映射。

辐射预处理中，`faceAgglomerate` 聚合空气域全部 `10` 个非空补丁。`viewFactorsGen` 基于 `269` 个长波粗面计算长波角系数矩阵。`solarRayTracingGen` 针对地面、三处耦合壁面与建筑外墙共 `5` 个实体补丁的 `200` 个短波粗面生成全天遮挡可见性表。

### 4.2 默认首小时收敛与夜间气孔关闭

当前 `.gh` 画布默认配置 `Air Iterations = 1000`、`air_scheme_ = standard_second_order`、速度与显焓松弛因子 `0.7` 与 `0.72`、`nut_max_coeff_ = 1e6` 与 `humidity_reference_ = auto`。在该收紧配置下，首小时空气域于第 `302` 步满足[街谷草地参考判据](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials/blob/1e6d81393103d2cf3d0b5658ca484d986906a591/streetCanyon_CFDHAM_grass/system/air/fvSolution)，修正静压初始残差降至 `5.62e-5`，低于 `1e-3` 阈值，其余空气方程均低于 `1e-4`，其中湍动能为 `9.89e-5`。

下表残差记录、质量守恒审计以及第 `6` 至 `7` 节的 `01:00` 与 `12:00` 对照结果，对应单小时空气迭代上限取 `_end_time_ = 120` 且直接求解总比湿时的归档基准记录。该归档记录除单小时空气迭代上限在 `120` 步截断外，其余几何、网格、土壤构造、草地参数与气象强迫与当前画布一致。在默认首小时 `_hours_ = 1`、`_max_step_ = 30`、`fine_grid_ = False` 设置下，全流程总耗时 `57.37 s`，其中求解 CPU 时间 `27.77 s`，墙钟时间 `33 s`。首小时内空气域完成 `120` 步 SIMPLE 迭代，三个固体域在自适应步长下推进至 `t = 3600 s`，末步长 `25.21 s`，总记录 `375` 步。各变量残差列于下表。

| 求解变量 | 所属区域 | 初始步残差 | 中段残差 | 末步初始残差 | 末步最终残差 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| $U_x$ | `air` | `1.00e+00` | `1.79e-03` | `1.24e-03` | `2.34e-07` |
| $U_y$ | `air` | `1.00e+00` | `9.93e-03` | `7.45e-03` | `1.44e-06` |
| $U_z$ | `air` | `1.00e+00` | `1.34e-02` | `1.10e-02` | `9.44e-05` |
| $p _ {\text{rgh}}$ | `air` | `9.27e-01` | `2.64e-02` | `1.44e-02` | `5.93e-05` |
| $h$ | `air` | `2.57e-02` | `8.37e-03` | `3.79e-03` | `8.98e-07` |
| $w$ | `air` | `1.00e+00` | `1.34e-02` | `1.39e-02` | `4.48e-05` |
| $k$ | `air` | `1.00e+00` | `1.35e-02` | `1.90e-03` | `1.10e-06` |
| $\varepsilon$ | `air` | `9.65e-01` | `1.57e-03` | `6.40e-04` | `4.71e-07` |
| $T_s$ | `solids` | `1.00e+00` | `1.90e-07` | `6.10e-08` | `9.49e-14` |
| $p_c$ | `solids` | `4.14e-01` | `1.16e-04` | `2.13e-05` | `2.35e-14` |

`t = 3600 s` 时，空气入口 `inlet` 流量为 `-103,720.68 kg/s`，出口 `outlet` 流量为 `+103,720.76 kg/s`，相对质量不平衡度 `7.2 × 10^-7`。空气域末步全局连续性误差 `2.71e-08`，固体湿分方程末步全局连续性误差 `-6.43e-10`。

> [!NOTE]
> 内置苏黎世夏季 24 小时气象表从午夜 `00:00` 起始。默认首小时对应凌晨 `01:00`，气温由 `13.41 °C` 降至 `12.62 °C`，直射与散射辐照度均为 `0 W/m²`。全部补丁短波通量 `qs = 0 W/m²`，`simpleGrass` 触发夜间气孔关闭使蒸散为零，空气域比湿维持来流基准 `0.007448 kg/kg`。

夜间草地长波辐射屏蔽仍处于活跃状态。`air_to_street` 平均净长波通量 `qr = -30.16 W/m²`，草叶均值降至 `15.61 °C`，区间 `13.67 °C` 至 `19.20 °C`。下方 `2.0 m` 土壤表层均值降至 `19.38 °C`，高于同期砖墙外表面均值 `18.28 °C` 与 `18.45 °C`。深层土壤 $z \le -0.55\text{ m}$ 保持初始 `26.85 °C`。

## 5. 按气象时刻选择纵剖面结果

第四阶段将采样网格构建、时序提取与视口渲染独立于求解流程，支持在不重算流体的条件下平移切面 `Y`、切换观测时刻 `Hour Index` 与物理场变量。

![街谷中轴面解耦探针网格、时序采样与 Ladybug 可视化预览 Grasshopper 局部画布](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/gh_snippet_04_post_probe_and_preview.png)

上排名为 `Slice Origin` 的 `Construct Point` 由 `X = 30`、滑块 `Slice Y (m) = 125.0` 与 `Z = 0` 确定原点，范围 `100.0` 至 `150.0`。经 `XZ Plane`、`Rectangle` 的 `0 To 70` 与 `0 To 25`、`Boundary Surfaces` 及 `Mesh Surface` 生成 `1,750` 个 `1.0 m` 单元的 `Probe Mesh`，分段 `U = 70`、`V = 25`。

下排将 `Probe Mesh` 连入 `BF Post Probe Grid._geo`，命名 `_name_ = section`，面板 `_fields_` 指定 `U`、`T` 与 `w`。`BF Probe Series` 汇入 `case_dir` 与 `probe_cloud`，设 `region_ = air`，开启 `Run Probe` 提取全部写出小时。

`List Item` 配合 `Hour Index` 选定目标帧并送入 `BF Load Probe Result`。下拉列表 `Field` 切换 `Velocity (U)`、`Air Temp (T)` 与 `Humidity (w)`，`color_mode_ = 1` 启用连续平滑着色。`color_mode_` 共支持四种模式，依次为 `0` 单元常色、`1` 连续平滑、`2` 格心点与 `3` 邻域平滑。

下方 `LB Color Range` 索引 `0` 与 `LB Legend Parameters` 接入 `legend_par_`，经 `LB Preview VisualizationSet` 预览。

## 6. 从午夜到正午的辐射与蒸散

保持几何、网格与物理参数不变，仅将 `BF UMCF Properties` 的 `Hours (1-24)` 由 `1` 调至 `12`，推进至夏季晴日正午 `12:00`，对应 `t = 43200 s`。该时刻法向直射辐照度 `IDN = 868.2 W/m²`，散射辐照度 `Idif = 116.3 W/m²`，环境气温 `17.21 °C`，比湿 `0.008297 kg/kg`。

按小时写出的正时刻列表中，`Hour Index = 0` 对应 `3600 s`，`Hour Index = 11` 对应 `43200 s`。在第二次求解的同一份列表中选取这两帧，可保持网格、切面与材料不变。若只运行了首小时，移动索引无法得到正午结果。

在 `12` 小时归档对照运行中，全流程总耗时 `349.32 s`，其中求解器 CPU 时间 `320.21 s`，自第 `2` 小时 `02:00` 起上一小时冷却后的砖墙与土壤表面温度逐时反馈至空气壁面。正午时刻入口质量流量 `-102,081.14 kg/s`，出口质量流量 `+102,080.97 kg/s`。四个代表性时刻的街谷表面辐射、草叶温度、空气湿度与固体热湿演变汇总如下表。

| 观测时刻 | `qs` 路面与双墙均值 | 草叶均值 $T_g$ | 空气域比湿 $w$ 区间 | 固体表面均值 $T_s$（路/背/迎） | 固体表面均值 $p_c$（路/背/迎） |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `01:00`（默认 1h） | `0.0 / 0.0 / 0.0 W/m²` | `15.61 °C` | `0.00745–0.00745 kg/kg` | `19.38 / 18.28 / 18.45 °C` | `-10.002 / -10.139 / -10.138 MPa` |
| `06:00`（日出） | `73.1 / 115.9 / 33.0 W/m²` | `11.98 °C` | `0.00732–0.00794 kg/kg` | `16.84 / 16.21 / 14.73 °C` | `-10.003 / -10.138 / -10.170 MPa` |
| `09:00`（上午） | `201.3 / 389.4 / 98.0 W/m²` | `15.38 °C` | `0.00780–0.00925 kg/kg` | `19.22 / 31.03 / 19.23 °C` | `-10.002 / -9.673 / -10.104 MPa` |
| `12:00`（正午） | `730.0 / 146.0 / 89.4 W/m²` | `22.79 °C` | `0.00830–0.01350 kg/kg` | `27.93 / 27.60 / 21.56 °C` | `-9.999 / -9.716 / -10.056 MPa` |

清晨 `06:00` 日出后太阳从东方低仰角射入街谷，朝东背风砖墙 `leeward` 受照 `115.9 W/m²`。路面草地接收 `73.1 W/m²` 短波辐射后气孔开启，近草地空气比湿跃升 `+0.624 g/kg`。上午 `09:00` 直射集中落于 `leeward` 砖墙，短波达 `389.4 W/m²`，墙表温度升至 `31.03 °C`，高于同期草叶均值 `15.38 °C` 与土壤表面均值 `19.22 °C`。

正午时，`air_to_street` 的平均短波通量为 `730.0 W/m²`，向阳区峰值为 `833.8 W/m²`。两面砖墙的平均值分别为 `146.0` 和 `89.4 W/m²`。比较草地与砖墙温度时应同时参考这些输入，三个表面受到的辐射强度相差很大。

叶面积指数为 `2.0` 时，草层截留约 `63.2%` 的短波，蒸散同时消耗潜热。草叶均温为 `22.79 °C`，下方土壤表面均温为 `27.93 °C`，两者相差 `5.14 K`。第 7 节还会读到土壤第一层单元中心的 `29.28 °C`。草叶、地表和地下 `0.034 m` 处是三个独立的取值位置。

## 7. 正午纵剖流场与 16 层土壤热湿响应

以下三张云图采用 `LB Color Range` 索引 `0` 色带、连续插值模式 `color_mode_ = 1` 与直立 `XZ` 投影，对应正午 `12:00` 过街谷中轴面 $y = 125.0\text{ m}$ 的空气速度、温度与比湿分布。落入两栋建筑内部的 `200` 个占位探针自动置空，其余 `1,550` 个有效点覆盖上游、街谷、剪切层与尾流区。

![正午 12 时过街谷中轴面空气速度幅值与面内矢量 XZ 云图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/field_U.svg)

![正午 12 时过街谷中轴面空气温度 XZ 云图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/field_T.svg)

![正午 12 时过街谷中轴面草地蒸散水汽比湿增湿羽流 XZ 云图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/field_w.svg)

正午 `12:00` 与默认首小时 `01:00` 在 $y = 125.0\text{ m}$ 纵剖面的全场统计及正午分区统计列于下两表。

| 空气纵剖物理量 | 默认 `01:00` 区间（均值） | 正午 `12:00` 区间（均值） |
| :--- | :---: | :---: |
| 三维风速大小 $\lVert\mathbf{U}\rVert$ | `0.046–6.331 m/s`（`3.433`） | `0.011–6.525 m/s`（`3.556`） |
| 顺风速度分量 $U_x$ | `-2.260–6.293 m/s`（`2.949`） | `-1.456–6.508 m/s`（`3.271`） |
| 竖向速度分量 $U_z$ | `-0.652–2.784 m/s`（`0.678`） | `-0.573–2.908 m/s`（`0.464`） |
| 空气温度 $T$ | `12.60–25.03 °C`（`13.54`） | `15.48–26.90 °C`（`17.31`） |
| 水汽比湿 $w$ | `0.00745–0.00745 kg/kg`（`0.00745`） | `0.00830–0.01109 kg/kg`（`0.00836`） |

| 正午 `12:00` 空间分区（点数） | 平均 $\lVert\mathbf{U}\rVert$ | 平均 $U_x$ | 平均 $T$ | 平均 $w$（峰值） |
| :--- | :---: | :---: | :---: | :---: |
| 上游迎风区（`200`） | `2.346 m/s` | `+2.190 m/s` | `17.55 °C` | `0.00830`（`0.00830`） |
| 街谷全腔体（`100`） | `0.406 m/s` | `+0.088 m/s` | `19.05 °C` | `0.00896`（`0.01109`） |
| 街谷近草地 $z \le 2\text{ m}$（`20`） | `0.131 m/s` | `-0.028 m/s` | `20.66 °C` | `0.00949`（`0.01109`） |
| 屋顶剪切层（`150`） | `2.045 m/s` | `+1.954 m/s` | `18.39 °C` | `0.00840`（`0.00871`） |
| 下游尾流区（`200`） | `0.825 m/s` | `-0.765 m/s` | `16.55 °C` | `0.00832`（`0.00832`） |
| 自由来流区 $z > 15\text{ m}$（`700`） | `5.605 m/s` | `+5.568 m/s` | `17.12 °C` | `0.00831`（`0.00836`） |

### 7.1 滑行流、增湿羽流与温度分布

在速度切片中，高宽比 $H/W = 1.0$ 街谷呈现滑行流与剪切分离结构。来流在 `bldg_west` 前缘滞止并向上偏转，自由来流速度峰值达 `6.52 m/s`。街谷内部平均风速由自由来流的 `5.61 m/s` 降至 `0.406 m/s`。

近草地 `2 m` 高度内受草冠阻滞，平均风速进一步衰减至 `0.131 m/s`，最低 `0.013 m/s`。近底顺风分量转为 `-0.028 m/s`，局部回流达 `-0.222 m/s`。下游 `bldg_east` 背侧形成负向尾涡区， $U_x$ 均值 `-0.765 m/s`，极值 `-1.456 m/s`。

在比湿切片中，上游与自由来流区维持基准比湿 `0.00830 kg/kg`。草地蒸散水汽被近底逆流输运至西侧 `bldg_west` 背风底角，峰值达 `0.01109 kg/kg`，较背景高 `+2.79 g/kg`。

第 6 节的 `0.01350 kg/kg` 是三维空气域内的近壁峰值，这里的 `0.01109 kg/kg` 来自一张固定纵剖面。若要在画布中寻找三维峰值附近的湿空气，可保持正午帧不动，沿 `Y` 方向平移剖面再采样。比较时应同时记录峰值坐标和距地高度。

近草地带 $z \le 2\text{ m}$ 平均比湿为 `0.00949 kg/kg`，高 `+1.19 g/kg`。增湿羽流沿 `leeward` 壁面抬升，经屋顶剪切层均值 `0.00840 kg/kg` 卷吸稀释后向下游输运。

在温度切片中，街谷西侧底角处于弱风回流区并受日照叠加加热，局部空气温度升至 `26.90 °C`，同期非耦合外墙 `buildings` 固定为 `26.85 °C`。东侧靠近 `windward` 阴面砖墙与草地蒸散区的气温在 `17.57 °C` 至 `19.0 °C` 之间。全街谷平均气温为 `19.05 °C`，较来流高 `1.84 °C`。

### 7.2 16 层多孔土壤与双侧砖墙深度响应

下图左侧为正午 `12:00` 过 $y = 124.2\text{ m}$ 单元层的 `street` 土壤 `16` 层温度二维云图，竖向拉伸 `3.5` 倍以分辨加密薄层。右侧按归一化深度 $s/L$ 同轴对比 `street`、`leeward` 与 `windward` 的温度 $T_s$ 和毛细压力偏移 $\Delta p_c$，其中 $0$ 为外表面， $1$ 为底面或室内背侧，基准毛细压力为 `-10.0 MPa`。

![正午 12 时街谷 16 层多孔土壤温度二维云图及与双侧砖墙温度和毛细压力归一化深度对比图](assets/umcf-tutorial-03-streetcanyon-cfdham-grass/field_soil_ham.svg)

`street` 代表性深度层与双侧 `0.09 m` 砖墙内外表层在正午 `12:00` 的数值汇总见下表。

| 多孔固体区域与深度位置 | 温度 $T_s$ | 毛细压力 $p_c$ | 相对初始偏移 $\Delta p_c$ | 体积含水量 $w_s$ |
| :--- | :---: | :---: | :---: | :---: |
| `street` 顶层 $z = -0.034\text{ m}$（均值） | `29.28 °C` | `-9.9981 MPa` | `+1.89 kPa` | `32.3626 kg/m³` |
| `street` 浅层 $z = -0.107\text{ m}$ | `26.10 °C` | `-9.9995 MPa` | `+0.49 kPa` | `32.3612 kg/m³` |
| `street` 冷谷层 $z = -0.294\text{ m}$ | `24.38 °C` | `-10.0009 MPa` | `-0.90 kPa` | `32.3599 kg/m³` |
| `street` 中层 $z = -0.710\text{ m}$ | `26.41 °C` | `-10.0002 MPa` | `-0.20 kPa` | `32.3606 kg/m³` |
| `street` 深层 $z = -1.706\text{ m}$ | `26.85 °C` | `-10.0000 MPa` | `0.00 kPa` | `32.3607 kg/m³` |
| `leeward` 外层 $x = 59.998\text{ m}$ | `31.75 °C` | `-9.5165 MPa` | `+483.51 kPa` | `8.0669 kg/m³` |
| `leeward` 内层 $x = 59.912\text{ m}$ | `30.90 °C` | `-9.8330 MPa` | `+167.01 kPa` | `7.9359 kg/m³` |
| `windward` 外层 $x = 70.002\text{ m}$ | `23.64 °C` | `-10.0158 MPa` | `-15.75 kPa` | `7.8632 kg/m³` |
| `windward` 内层 $x = 70.088\text{ m}$ | `21.52 °C` | `-10.1340 MPa` | `-133.96 kPa` | `7.8172 kg/m³` |

正午 `12:00` 时，顶层土壤 $z = -0.034\text{ m}$ 沿 $X$ 方向呈现太阳阴影水平梯度。西侧向阳端 $x = 60.5\text{ m}$ 升温至 `34.15 °C`， $p_c = -9.9952\text{ MPa}$；东侧遮荫端 $x = 69.5\text{ m}$ 为 `22.75 °C`， $p_c = -10.0014\text{ MPa}$，`10 m` 宽街谷横跨 `11.40 °C` 温差。

沿深度方向，土壤呈现热波相位滞后。顶层回温至均值 `29.28 °C`，而在深度 $z = -0.294\text{ m}$ 即归一化深度 `0.15` 处仍保留黎明前传导形成的 `24.38 °C` 低温冷谷。至 `1.1 m` 以下深度则衰减为恒温 `26.85 °C` 的热缓冲基底。

> [!NOTE]
> `0.09 m` 砖墙体量较薄且含水率斜率小，受阳 `leeward` 外侧毛细压力在热驱动水汽扩散系数 $K _ {pT}$ 作用下升高 `+483.51 kPa`，背阴 `windward` 内侧下降 `-133.96 kPa`，两墙反差达 `617.47 kPa`。`2.0 m` 土壤凭借 `32.36 kg/m³` 的持水能力与草冠遮蔽，在 `12` 小时内将毛细压力偏移阻尼在 `-0.90 kPa` 至 `+1.89 kPa` 区间。

## 参考文献

- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).
- Janssen, H., Blocken, B., & Carmeliet, J. (2007). *Conservative modelling of the moisture and heat transfer in building components under atmospheric excitation*. International Journal of Heat and Mass Transfer, 50(5–6), 1128–1140. DOI: [`10.1016/j.ijheatmasstransfer.2006.06.048`](https://doi.org/10.1016/j.ijheatmasstransfer.2006.06.048).
- Malys, L., Musy, M., & Inard, C. (2014). *A hydrothermal model to assess the impact of green walls on urban microclimate and building energy consumption*. Building and Environment, 73, 187–197. DOI: [`10.1016/j.buildenv.2013.12.012`](https://doi.org/10.1016/j.buildenv.2013.12.012).
- Oke, T. R. (1988). *Street design and urban canopy layer climate*. Energy and Buildings, 11(1–3), 103–113. DOI: [`10.1016/0378-7788(88)90026-6`](https://doi.org/10.1016/0378-7788(88)90026-6).

## 相关页面

- [街谷多孔固体 HAM](Case-UMCF-Tutorial-02-StreetCanyon-CFDHAM.md)
- [街谷 Room 级 HAM 与树冠](Case-UMCF-Tutorial-04-StreetCanyon-CFDHAM-Veg.md)
- [建筑群 SnappyHexMesh 与 HAM](Case-UMCF-Tutorial-05-WindAroundBuildings-CFDHAM.md)
- [街谷草地微气候](Case-UMCF-01-StreetCanyon-Grass.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

# 蓝绿庭院微气候与室外空间 UTCI 评估

高密度城市的围合式庭院在夏季晴热条件下易因建筑挡风和日照蓄热出现局地升温。水体、草坪与乔木树冠等蓝绿设施常被组合配置，以共同调控庭院风热湿环境。

与单一草地街谷或单树冠街谷相比，蓝绿庭院内部同时存在水体定温蒸发冷却、草坪近地层蒸散吸热、悬空乔木冠层拖曳阻力与蒸腾，以及建筑和铺装短波辐射加热等耦合过程。水体和植被在降低空气温度的同时抬升局地湿度，形成降温与增湿之间的空间权衡。

本文围绕 Grasshopper 案例 [`examples/grasshopper/umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh`](../examples/grasshopper/umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh) 展开。在 [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md) 基础上，本算例面向一座三面围合、向东开口的 U 形城市庭院，集中装配四项蓝绿与辐射属性，并分析行人高度五个功能分区的微气候与空间 UTCI 分布。

## 1. 物理构型与多源项控制方程

### 庭院几何与风洞参数

本算例构建了一座位于地面 $z = 0\text{ m}$ 的 U 形半围合城市庭院。北翼 `bldg_north` 与南翼 `bldg_south` 尺寸均为 `32 m` 乘 `12 m` 乘 `12 m`，水平范围均为 $x \in [0, 32]\text{ m}$，展向分别占据 $y \in [26, 38]\text{ m}$ 与 $y \in [0, 12]\text{ m}$。西翼高楼 `bldg_west` 尺寸为 `10 m` 乘 `14 m` 乘 `16 m`，覆盖 $x \in [0, 10]\text{ m}$ 与 $y \in [12, 26]\text{ m}$。

三栋体块围合出一处长 `22 m`、宽 `14 m` 且向东开口的中心庭院，范围为 $x \in [10, 32]\text{ m}$ 与 $y \in [12, 26]\text{ m}$。庭院西侧布置 `8 m` 乘 `8 m` 水池 `courtyard_pond`，坐标覆盖 $x \in [12, 20]\text{ m}$、 $y \in [15, 23]\text{ m}$，厚度 `0.65 m`。

东侧布置 `9 m` 乘 `10 m` 草坪 `courtyard_lawn`，覆盖 $x \in [22, 31]\text{ m}$、 $y \in [14, 24]\text{ m}$，厚度同样为 `0.65 m`。草坪上方设置 `4 m` 乘 `4 m` 乘 `4 m` 悬空树冠 `courtyard_tree`，净空 `3.0 m`，覆盖 $x \in [25, 29]\text{ m}$、 $y \in [17, 21]\text{ m}$ 与 $z \in [3, 7]\text{ m}$。

依据 COST 732 准则 Franke 等（2007），针对最大建筑高度 $H = 16.0\text{ m}$，风洞自动取下游长度 $15H = 240.0\text{ m}$ 与顶高 $6H = 96.0\text{ m}$。建筑群迎风包围盒宽 `38.0 m`、高 `16.0 m`，截面积 `608.0 m²`。

为将阻塞率控制在 `3.0%` 上限以内，侧向与迎风净空外扩至 `86.56 m`。最终风洞覆盖 $x \in [-86.56, 272.0]\text{ m}$、 $y \in [-86.56, 124.56]\text{ m}$ 与 $z \in [0, 96.0]\text{ m}$，总尺寸为 `358.56 m` 乘 `211.11 m` 乘 `96.0 m`，入口横截面积 `20,266.71 m²`，阻塞率为 `3.00%`。

入口 `inlet_xmin` 施加正西风对数律大气边界层剖面，风向 `270°`，沿 $+X$ 方向吹入。参考高度 $Z _ {\text{ref}} = 10.0\text{ m}$ 处风速 $U _ {\text{ref}} = 4.0\text{ m/s}$，粗糙长度 $z_0 = 0.1\text{ m}$。基准来流气温 $T _ {\text{in}} = 30.0\text{ °C}$，即 `303.15 K`，初始水汽比湿 $w_0 = 0.0085\text{ kg} _ v/\text{kg} _ a$，对应相对湿度约 `31.8%`。

### 控制方程与水体边界

单区域求解器 `urbanMicroclimate` 采用 `heRhoThermo` 与 `incompressiblePerfectGas` 浮力热物性，湍流模型采用含粗糙壁面函数的标准 $k\text{-}\varepsilon$ 模型。稳态工况下联立求解连续性、动量、显焓 $h$ 与水汽比湿 $w$ 输运方程。

$$\nabla \cdot (\rho \mathbf{u}) = 0$$

$$\nabla \cdot (\rho \mathbf{u}\mathbf{u}) = -\nabla p_{\text{rgh}} - (\mathbf{g} \cdot \mathbf{x})\nabla \rho + \nabla \cdot \left[\mu_{\text{eff}}\left(\nabla \mathbf{u} + (\nabla \mathbf{u})^T - \frac{2}{3}(\nabla \cdot \mathbf{u})\mathbf{I}\right)\right] + \mathbf{S}_U$$

$$\nabla \cdot (\rho \mathbf{u} h) = \nabla \cdot (\alpha_{\text{eff}} \nabla h) + S_h, \qquad \nabla \cdot (\rho \mathbf{u} w) = \nabla \cdot (D_{\text{eff}} \nabla w) + S_w$$

水体子模型 `waterSurfaceModel` 采用 `fixedTemperature` 模式，在 `courtyard_pond` 补丁施加定温 $T_w = 21.0\text{ °C}$ 即 `294.15 K` 及表面平衡比湿 $w_w = 0.0155\text{ kg/kg}$ 的狄利克雷边界。该平衡比湿由 `21.0 °C` 饱和水汽压 $p_{\text{sat}}(21^\circ\text{C}) \approx 2{,}487\text{ Pa}$ 在标准大气压 $p = 101{,}325\text{ Pa}$ 下经湿空气换算式 $w_s = 0.622\thinspace p_{\text{sat}} / (p - p_{\text{sat}})$ 求得（理论值约 `0.0156 kg/kg`，本算例取近似值 `0.0155 kg/kg`）。

短波辐射模型 `solarLoadModel` 采用 `metadata` 模式，向 `courtyard_lawn` 与三栋建筑注入 `650.0 W/m²`，向 `courtyard_tree` 注入 `700.0 W/m²`，对应近壁热功率 $I _ {\text{solar}} A_f$。

### 草坪蒸散与树冠阻力模型

草坪蒸散模型 `simpleGrass` 作用于接收正值短波负荷的 `courtyard_lawn` 近壁单元。参数设定草高 $H_g = 0.1\text{ m}$、叶面积指数 $\text{LAI} _ g = 2.5$、土壤含水率 $\theta_s = 0.65$ 与夏季典型草地气孔阻力参考值 $r_s = 200\text{ s/m}$。空气动力学阻力为 $r_a = 131.035\sqrt{H_g / |\mathbf{u}|}$，其中经验常数 `131.035` 具有量纲 $\text{s}^{1/2}/\text{m}$，源自叶片与冠层层流边界层传质关联式。汽化潜热取 $\lambda = 2.5 \times 10^6\text{ J/kg}$，蒸散公式前沿系数 `0.5` 为有效蒸发面积与单面气孔经验折减因子，蒸散水汽源项 $\dot{m} _ {v,g}$ 与潜热吸收项 $-\lambda \dot{m} _ {v,g}$ 按下式计算。

$$h_{cm} = \frac{\rho_a R_a}{p R_v (r_a + r_s)}, \qquad \dot{m}_{v,g} = \frac{1}{2}\thinspace\theta_s\thinspace\text{LAI}_g\thinspace h_{cm}\thinspace\max(p_{v,\text{sat}}(T) - p_v,\thinspace 0)\thinspace A_f$$

乔木冠层模型 `simplifiedVegetation` 映射至施加滑移壁面条件 `no_slip = False` 的 `courtyard_tree` 补丁。模型在邻近单元引入多孔拖曳动量阻力 $\mathbf{S} _ U = -C_d \thinspace\text{LAD}\thinspace\rho |\mathbf{u}|\mathbf{u}$，其中默认 $C_d = 0.2$，叶面积密度 $\text{LAD} = \text{LAI} _ t / H_t = 3.2 / 4.0 = 0.8\text{ m}^2/\text{m}^3$。依据消光系数 $k_c = 0.6$（对应较密冠层的 Beer-Lambert 衰减经验值，区别于球形叶角假设常用的 `0.5`），冠层吸收率 $f _ {\text{abs}} = 1 - e^{-0.6\thinspace\text{LAI} _ t} \approx 0.8534$。水分可用率 $m_a = 0.8$ 决定显热释放与蒸腾潜热吸收比例。

$$S_{h,\text{tree}} = (1 - m_a)\thinspace f_{\text{abs}}\thinspace I_{\text{solar}}\thinspace A_f - \lambda\thinspace\dot{m}_{v,t}$$

### 室外空间 UTCI 换算

后处理采用 Bröde 等（2012）六阶多项式模型计算室外空间 UTCI。各点相对湿度 $\text{RH}$ 由比湿 $w$ 与气温 $T_a$ 经 WMO 饱和水汽压公式换算。距地 `1.5 m` 处风速按中性大气对数风廓线折算公式 $\ln((10 + z_0)/z_0) / \ln((1.5 + z_0)/z_0)$ 推算至 `10 m` 参考高度，默认折算系数 `1.5` 对应开阔草地 $z_0 \approx 0.03\text{ m}$（理论比值约 `1.48`），即 $v _ {10} = \max(0.5,\thinspace 1.5\thinspace|\mathbf{u}|)$，其中 `0.5 m/s` 下限为 Bröde 等（2012）UTCI 回归多项式的有效风速下界。需要特别说明的是，本算例入口粗糙长度取 $z_0 = 0.1\text{ m}$，对应理论对数比值为 `1.664`，沿用默认系数 `1.5` 约存在 `11%` 的偏低近似。平均辐射温度 $\text{MRT} = 46.0\text{ °C}$ 是用于演示室外热舒适评估的人为设定夏季晴日辐射背景值，并非耦合辐射求解所得结果；如需耦合太阳辐射计算空间 `MRT`，可参阅 [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)。

## 2. 庭院几何分组与边界设定

### 建筑与蓝绿垫层边界

在米制 Rhino 8 文档中打开 [`UMCF_03_urbanCourtyard_blueGreen_UTCI.gh`](../examples/grasshopper/umcf/UMCF_03_urbanCourtyard_blueGreen_UTCI.gh) 后，全部求解与后处理开关默认关闭。画布第一段采用三条水平泳道定义三类几何表面，右侧同步配置大气边界层入口。

![U 形庭院建筑、蓝绿垫层、滑移树冠与大气边界层入口 Grasshopper 局部画布](assets/umcf-03-urbancourtyard-bluegreen-utci/gh_snippet_01_courtyard_faces_and_abl.png)

上方第一条泳道将包含 `bldg_north`、`bldg_south` 与 `bldg_west` 的网格容器 `bldg_boxes` 接入 `BF Face` 的 `_geo` 端口。

多行面板赋予三栋建筑名称，类型 `_type_` 设为 `Building`，接入默认无滑移 `BF Boundary Condition` 对象。表面加密范围 `_refine_min_` 与 `_refine_max_` 设为 `1` 至 `2`，开关 `_as_mesh_` 置为 `True` 保留闭合体补丁。

中间第二条泳道将水池与草坪垫层容器 `pond_lawn_boxes` 接入第二枚 `BF Face`。补丁分别命名为 `courtyard_pond` 与 `courtyard_lawn`，类型设为 `Ground`，复用上方无滑移 `WallBC`。为在 `5.0 m` 背景网格下分辨 `0.65 m` 厚的垫层轮廓，加密级别提高至 `2` 至 `3` 级，对应贴体单元尺度约 `0.625 m` 至 `1.25 m`。

### 滑移树冠与来流条件

下方第三条泳道将悬空树冠 `courtyard_tree` 接入第三枚 `BF Face`。类型设为 `Context`，加密级别设为 `1` 至 `2`。该支路独立连接类型为 `WallBC` 的 `BF Boundary Condition`，由开关 `No Slip = False` 将 `no_slip_` 设为滑移壁面，防止刚性黏性边界层覆盖 `simplifiedVegetation` 的冠层作用面。

右侧 `BF ABL Inlet` 接收五个参数面板。参考风速 `_wind_speed_` 设为 `4.0 m/s`，风向 `_wind_dir_` 设为 `270.0 deg`，粗糙长度 `_z0_` 设为 `0.1 m`，气温 `_temp_c_` 设为 `30.0 °C`，初始比湿 `_humidity_` 设为 `0.0085 kg/kg`。输出的 `ABLInletBC` 对象向下游风洞传递。

### 三维构型与平面分区拓扑

下方两图通过 Ladybug Tools 无头管线导出东偏南俯视轴测图与 `XY` 平面总图，标示 U 形建筑高差、蓝绿垫层尺寸、树冠净空与采样范围。

![蓝绿庭院三维边界构型与行人采样框轴测图](assets/umcf-03-urbancourtyard-bluegreen-utci/geom_bc_iso.svg)

![蓝绿庭院总平面功能分区与中轴剖面位置拓扑图](assets/umcf-03-urbancourtyard-bluegreen-utci/geom_site_plan.svg)

图中 `16 m` 高西翼与 `12 m` 高南北翼围合出向东开口的庭院。水池占据 $x \in [12, 20]\text{ m}$、 $y \in [15, 23]\text{ m}$，草坪占据 $x \in [22, 31]\text{ m}$、 $y \in [14, 24]\text{ m}$，悬空树冠覆于草坪中段 $x \in [25, 29]\text{ m}$、 $y \in [17, 21]\text{ m}$ 上空。规格 `55` 乘 `34` 的行人采样网 `grid_z1.5m` 自迎风侧 $x = -5\text{ m}$ 延伸至东侧尾流区 $x = 50\text{ m}$。

## 3. 自动建域与蓝绿特征装配

### 风洞建域与基础模型

画布第二段串联 `BF Wind Tunnel`、`BF SnappyHexMesh Settings` 与 `BF Model`，完成计算域扩域与基础模型装配。

![风洞自动建域、SnappyHexMesh 加密参数与模型装配 Grasshopper 局部画布](assets/umcf-03-urbancourtyard-bluegreen-utci/gh_snippet_02_wind_tunnel_and_model.png)

`BF Wind Tunnel` 的 `_faces` 端口汇总接收三栋建筑、水池、草坪与树冠共六个面对象。面板设定背景网格尺寸 `_cell_size_ = 5.0 m`，`wind_` 端口接入 `ABLInletBC`。组件生成 `358.56 m` 乘 `211.11 m` 乘 `96.0 m` 的矩形风洞，将温湿度与粗糙度映射至六个外围补丁，并定位流体保留点 `loc_in_mesh = (16.0, 19.0, 56.0)`。

`BF SnappyHexMesh Settings` 接收 `block_mesh` 与 `loc_in_mesh`，默认启用 `castellated` 与 `snap` 阶段，缓冲单元层数 `_cells_between_` 设为 `2`。右端 `BF Model` 接收风洞全部 `12` 个边界面与网格配置，设定 `_study_type_ = umcf` 与 `_name_ = umcf_courtyard_blue_green`。

### 四路蓝绿与辐射特征叠加

本算例通过四条并行无状态特征支路分别声明水体、草坪、短波辐射与乔木树冠，再由 `Merge` 一次性汇入 `BF UMCF Properties`。

![水体、草坪、太阳辐射与乔木树冠四路特征装配 Grasshopper 局部画布](assets/umcf-03-urbancourtyard-bluegreen-utci/gh_snippet_03_bluegreen_umcf_props.png)

第一条支路调用 `BF UMCF Surface Props`，`_patches` 指向 `courtyard_pond`，`_land_cover_` 设为 `water`。

面板设定水温 `_temp_c_ = 21.0 °C`、水深 `_depth_ = 0.8 m` 与水面平衡比湿 `_humidity_ = 0.0155 kg/kg`，对应底层 `constant/waterSurfaceProperties` 的 `fixedTemperature` 模式。需要说明的是，水池三维几何台基厚度设为 `0.65 m` 是为保证 `5.0 m` 背景网格在 `2` 至 `3` 级局部加密下可靠贴合表面；在当前 `fixedTemperature` 恒温水面边界模式下，端口传入的 `_depth_ = 0.8 m` 仅作为水面属性元数据记录，不参与固液热容计算，因此与几何台基厚度不产生冲突。

第二条支路调用 `BF UMCF Surface Props`，`_patches` 指向 `courtyard_lawn`，`_land_cover_` 设为 `grass`。参数取草高 `_grass_height_ = 0.1 m`、叶面积指数 `_lai_ = 2.5` 与土壤含水率 `_moisture_ = 0.65`，对应 `constant/grassProperties` 的 `simpleGrass` 模式。

第三条支路将 `_land_cover_` 切换为 `solar_load`，多行面板同时填入 `courtyard_lawn`、`bldg_north`、`bldg_south` 与 `bldg_west`，统一赋予短波通量 `_solar_flux_ = 650.0 W/m²`。

> [!NOTE]
> 地表覆被与短波负荷采用分离绑定机制，使 `courtyard_lawn` 补丁能够同时承载 `grass` 与 `solar_load` 两项属性而互不覆盖。

第四条支路调用 `BF UMCF Vegetation`，特征名 `_name_` 设为 `courtyard_trees`，作用补丁 `_patches_` 设为 `courtyard_tree`。

冠层高度 `_height_` 为 `4.0 m`，叶面积指数 `_lai_` 为 `3.2`，推算 $\text{LAD} = 0.8\text{ m}^2/\text{m}^3$。水分可用率 `_moisture_` 为 `0.8`，短波通量 `_solar_flux_` 设为 `700.0 W/m²`，自动注册 `courtyard_trees_solar` 并激活蒸腾潜热源项。

### 求解器与松弛参数封装

四条支路输出的 `feature` 对象经 `Merge` 连入 `BF UMCF Properties` 的 `features_` 端口。

组件同时接收 `Base Model` 与三项参数面板，即 `_init_humidity_ = 0.0085`、`_ref_temp_c_ = 30.0` 和 `_end_time_ = 60`。此处 `60` 步是为缩短教学示例运行时间而设定的默认演示迭代上限，工程应用建议增大步数至残差收敛到 `1e-4` 量级。输出模型绑定单区域 `urbanMicroclimate` 稳态求解器、`kEpsilon` 粗糙壁面湍流模型与可压缩浮力物性，稳态欠松弛因子采用 `p_rgh = 0.3`、其余变量 `0.5`，以在四类蓝绿热湿源项并行激活时稳定压速耦合迭代。

## 4. 模型检核、网格质量与求解诊断

### 检核链路与纵剖网格

画布第四段构建边界可视化、模型校验、求解启动与网格复核链路。

![模型校验、UMCF 一键求解与网格剖面复核 Grasshopper 局部画布](assets/umcf-03-urbancourtyard-bluegreen-utci/gh_snippet_04_validate_and_run_umcf.png)

`UMCF Model` 分别接入 `BF Visualize by BC`、`BF Validate Model` 与 `BF Run UMCF` 的 `_model` 端口。`BF Validate Model` 开关 `Validate` 置为 `True`。布尔开关 `Run study` 默认设为 `False`，同步控制 `_write` 与 `run_` 端口。其中 `run_` 设为 `0` 或 `False` 仅写出算例目录，设为 `1` 或 `True` 启动带实时残差与按键控制的交互式终端监控窗口，设为 `2` 则执行无窗口静默后台求解。

下游 `case_dir` 并行接入 `BF Check Mesh` 与 `BF Load Mesh`。`BF Load Mesh` 配合原点 `(16, 19, 6)`、法向 `(0, 1, 0)` 的 `XZ` 剖面 `Slice XZ (16,19,6)` 剖切庭院中轴面。

开关切换为 `True` 后，系统顺序执行 `blockMesh`、`surfaceFeatures`、`snappyHexMesh -overwrite` 与 `urbanMicroclimate` 稳态计算。下方两图由 ParaView 无头渲染 `Surface With Edges` 平行投影模式沿 $y = 19.0\text{ m}$ 导出。

![过庭院中轴 Y = 19 m 的全风洞 XZ 纵剖计算网格 ParaView 无头渲染图](assets/umcf-03-urbancourtyard-bluegreen-utci/mesh_full.png)

![西翼建筑、水池草坪 2 至 3 级加密与悬空树冠 XZ 局部放大网格 ParaView 无头渲染图](assets/umcf-03-urbancourtyard-bluegreen-utci/mesh_zoom.png)

### 网格指标与补丁面数

放大网格显示，`5.0 m` 背景六面体在接近 `16 m` 西翼建筑与 `4 m` 乘 `4 m` 乘 `4 m` 树冠时过渡至 `1` 至 `2` 级加密。底部 `0.65 m` 高的水池与草坪垫层进一步细化至 `2` 至 `3` 级，树冠下方 `3.0 m` 净空保留多层流通单元。`checkMesh` 检查零失败通过，统计指标与 `12` 个补丁面数见下方两表。

| 检查指标 | 数值结果 |
| :--- | :---: |
| 总单元数 | `70,699` |
| 六面体单元数 | `69,010` |
| 三棱柱单元数 | `90` |
| 多面体过渡单元数 | `1,599` |
| 总面数 | `221,243` |
| 内部面数 | `207,182` |
| 总顶点数 | `80,116` |
| 最大非正交角 | `46.920°` |
| 平均非正交角 | `4.635°` |
| 最大扭曲度 | `2.477` |
| 最大长宽比 | `4.054` |
| 最小单元体积 | `0.06033 m³` |
| 总流体体积 | `7,255,130 m³` |
| 失败检查数 | `0` |

| 补丁名称 | 补丁类型 | 面数 |
| :--- | :---: | :---: |
| `inlet_xmin` | `patch` | `860` |
| `outlet_xmax` | `patch` | `860` |
| `side_ymin` | `symmetryPlane` | `1,440` |
| `side_ymax` | `symmetryPlane` | `1,440` |
| `ground` | `wall` | `3,763` |
| `top` | `symmetryPlane` | `3,096` |
| `bldg_north` | `wall` | `769` |
| `bldg_south` | `wall` | `769` |
| `bldg_west` | `wall` | `410` |
| `courtyard_pond` | `wall` | `236` |
| `courtyard_lawn` | `wall` | `302` |
| `courtyard_tree` | `wall` | `116` |

### 子模型激活与残差收敛

在 `EndTime = 60` 步设定下，全流程建网与求解耗时约 `57.7 s`，核心 `urbanMicroclimate` CPU 时间 `17.20 s`。日志确认四类子模型均已生效。

`waterSurfaceModel` 的 `fixedTemperature` 模式作用于 `courtyard_pond`。`solarLoadModel` 覆盖 `5` 个受照补丁，总短波功率 `2.287 MW`。

`simpleGrass` 在 `courtyard_lawn` 产生 `-21.98 kW` 潜热冷却与 `0.00879 kg/s` 水汽蒸散源项。`simplifiedVegetation` 在 `courtyard_tree` 产生 `-8.31 kW` 净热冷却与 `0.00789 kg/s` 水汽源项。

| 求解变量 | 第 1 步残差 | 第 30 步残差 | 第 60 步残差 |
| :--- | :---: | :---: | :---: |
| $U_x$ | `1.00e+00` | `1.13e-02` | `4.48e-03` |
| $U_y$ | `1.00e+00` | `3.35e-02` | `1.44e-02` |
| $U_z$ | `1.00e+00` | `1.39e-01` | `4.60e-02` |
| $p _ {\text{rgh}}$ | `8.09e-01` | `3.49e-01` | `2.46e-02` |
| $h$ | `1.00e+00` | `2.06e-02` | `1.08e-02` |
| $w$ | `1.00e+00` | `3.02e-04` | `1.81e-04` |
| $k$ | `1.00e+00` | `2.04e-02` | `8.25e-03` |
| $\varepsilon$ | `4.86e-01` | `4.56e-03` | `3.33e-03` |

第 `60` 步质量通量 `phi` 校验表明，入口 `inlet_xmin` 共 `860` 面、面积 `20,266.71 m²`，总质量流量为 `-120,474.5 kg/s`。出口 `outlet_xmax` 总质量流量为 `+120,474.5 kg/s`，相对守恒误差低于 `0.0001%`。

## 5. 解耦采样与双图层预览

### 行人高度探针与字段加载

画布末段采用双行解耦后处理结构，物理场提取与热舒适预览独立于求解器运行。

![解耦 Z = 1.50 m 探针采样、空间 UTCI 计算与双图层预览 Grasshopper 局部画布](assets/umcf-03-urbancourtyard-bluegreen-utci/gh_snippet_05_post_utci_preview.png)

上排将 $z = 1.50\text{ m}$ 处的规则网格 `grid_z1.5m` 接入 `BF Post Probe Grid` 的 `_geo` 端口。采样网覆盖 $x \in [-5.0, 50.0]\text{ m}$ 与 $y \in [2.0, 36.0]\text{ m}$，由 `55` 乘 `34` 共 `1,870` 个 `1.0 m` 见方单元构成。多行面板 `Probe Fields` 指定提取 `U`、`T`、`w` 与 `p_rgh`。

`probe_cloud` 与 `BF Run UMCF` 的 `solution` 句柄连入 `BF Run PostProcess`。落入三栋建筑体块内的 `780` 个单元按原索引置空，包括北翼 `320` 点、南翼 `320` 点与西翼 `140` 点。其余 `1,090` 个有效流体点传入 `BF Load Probe Result`，配合下拉列表 `Field` 与矢量比例 `Arrows = 0.33` 实现交互浏览。该组件的 `color_mode_` 端口提供四种着色模式，分别为 `0` 单元常色、`1` 连续平滑、`2` 格心点连续插值与 `3` 邻域平滑滤波，本算例采用 `1` 以平滑展示空间梯度。

### 共享色标与热舒适切换

下排值列表 `Colors` 选中索引 `1` 对应的 `Nuanced` 连续色带（区别于索引 `0` 的 `Original` 色带），经 `LB Color Range` 与 `LB Legend Parameters` 生成统一色标。`BF Spatial UTCI` 读取 `ProbeResult` 中的 `U`、`T` 与 `w`，结合人为设定的辐射背景值 `_mrt_c_ = 46.0 °C` 同步计算空间 `UTCI` 与 `Relative Humidity`，输出热舒适可视化集 `vis_set`。

原生 `Stream Filter` 标签为 `Layer`，通道 `0` 接基础物理场图层，通道 `1` 接 `UTCI / RH` 图层，由值列表 `Show` 切换。输出与建筑上下文 `Context VisSet`、`LB Legend 2D Parameters` 及指标选择器 `Metric` 汇入 `LB Preview VisualizationSet`。

## 6. 行人高度微气候与湿热权衡

### 切片图与分区统计

以下四张 $z = 1.50\text{ m}$ 切片图采用 `Nuanced` 色带、连续插值模式 `color_mode = 1` 与俯视投影导出。建筑体块对应的 `780` 个无效探针单元保持留白。

![行人高度水平风速 Uxy 与矢量方向分布切片图](assets/umcf-03-urbancourtyard-bluegreen-utci/field_Uxy.svg)

![行人高度空气温度 T 分布切片图](assets/umcf-03-urbancourtyard-bluegreen-utci/field_T.svg)

![行人高度水汽比湿 w 分布切片图](assets/umcf-03-urbancourtyard-bluegreen-utci/field_w.svg)

![行人高度空间 UTCI 热舒适分布切片图](assets/umcf-03-urbancourtyard-bluegreen-utci/field_UTCI.svg)

统计分析涵盖全部 `1,090` 个有效流体点与五个功能分区，并单列树冠正下方子区。外围迎风参考区取 $x \le -1\text{ m}$，共 `136` 点。西翼背风静风区取 $x \in [10, 12)\text{ m}$ 与 $y \in [12, 26]\text{ m}$，共 `28` 点。水池上方取 `courtyard_pond` 投影区 $x \in [12, 20]\text{ m}$ 与 $y \in [15, 23]\text{ m}$，共 `64` 点。

草坪区取 `courtyard_lawn` 投影区 $x \in [22, 31]\text{ m}$ 与 $y \in [14, 24]\text{ m}$，共 `90` 点，其内部树冠正下方 $x \in [25, 29]\text{ m}$ 与 $y \in [17, 21]\text{ m}$ 共 `16` 点。东侧开口尾流区取 $x \in [32, 48]\text{ m}$ 与 $y \in [12, 26]\text{ m}$，共 `224` 点。

| 全平面行人高度物理量 | 最小值 | 平均值 | 最大值 |
| :--- | :---: | :---: | :---: |
| 水平风速 $U _ {xy}$ | `0.048 m/s` | `0.675 m/s` | `2.267 m/s` |
| 三维风速大小 $\lVert\mathbf{U}\rVert$ | `0.063 m/s` | `0.749 m/s` | `2.375 m/s` |
| 空气温度 $T$ | `29.957 °C` | `31.181 °C` | `37.461 °C` |
| 水汽比湿 $w$ | `0.00850 kg/kg` | `0.00855 kg/kg` | `0.00895 kg/kg` |
| 相对湿度 $\text{RH}$ | `21.65%` | `30.29%` | `33.69%` |
| 空间 $\text{UTCI}$ | `32.49 °C` | `33.92 °C` | `38.80 °C` |

| 功能分区 | 有效点数 | 平均 $U _ {xy}$ | 平均 $T$ | 平均 $w$ | 平均 $\text{RH}$ | 平均 $\text{UTCI}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 外围迎风参考区 | `136` | `1.110 m/s` | `31.411 °C` | `0.00850 kg/kg` | `29.68%` | `33.66 °C` |
| 西翼背风静风区 | `28` | `0.213 m/s` | `33.877 °C` | `0.00880 kg/kg` | `26.98%` | `36.10 °C` |
| 水池上方区域 | `64` | `0.736 m/s` | `30.390 °C` | `0.00876 kg/kg` | `32.42%` | `33.45 °C` |
| 草坪覆盖区域 | `90` | `0.907 m/s` | `31.554 °C` | `0.00864 kg/kg` | `29.91%` | `34.17 °C` |
| 树冠正下方子区 | `16` | `0.844 m/s` | `31.915 °C` | `0.00869 kg/kg` | `29.49%` | `34.51 °C` |
| 东侧开口尾流区 | `224` | `0.500 m/s` | `30.800 °C` | `0.00851 kg/kg` | `30.76%` | `33.73 °C` |

### 绕流回涡与矢量方向

西风越过 `16 m` 西翼建筑后在庭院上空发生剪切分离。主气流掠过南北两翼屋顶并在东侧开口下游下洗回卷，导致 $z = 1.50\text{ m}$ 庭院内部出现沿 $-X$ 方向流动的大尺度逆向回流。该回流沿南北翼内侧加速至 `1.4` 至 `1.59 m/s`，经草坪均值 `0.907 m/s` 与水池均值 `0.736 m/s` 后撞击西翼东立面。背风壁脚处风速骤降至均值 `0.213 m/s`，局地最低 `0.075 m/s`。

树冠通过多孔拖曳阻力使冠下水平风速均值降至 `0.844 m/s`。外围迎风参考区气流在西翼前缘分流并绕南北角点加速，产生全平面最高水平风速 `2.267 m/s`。东侧开口外侧 $x \in [32, 48]\text{ m}$ 处南北尾迹汇合为低速涡核，水平风速均值 `0.500 m/s`，垂向下洗分量叠加后三维风速均值为 `0.654 m/s`。

### 水池冷岛与双源湿羽流

在 `21.0 °C` 固定水温与 `0.0155 kg/kg` 平衡比湿边界驱动下，水池上方气温均值降至 `30.390 °C`，核心最低 `29.957 °C`，是全场唯一低于来流基准 `30.0 °C` 的区域。

该处均温比西翼背风静风区低 `3.487 °C`，比草坪区低 `1.164 °C`，比迎风参考区低 `1.021 °C`。水池蒸发水汽随逆向回流向西输送，使水池区比湿均值升至 `0.00876 kg/kg`，相对湿度均值达 `32.42%`，峰值 `33.69%`。

庭院中东部形成由草坪 `0.00879 kg/s` 与树冠 `0.00789 kg/s` 蒸散共同驱动的次级增湿羽流。草坪区比湿均值为 `0.00864 kg/kg`，树冠正下方为 `0.00869 kg/kg`。受 `650 W/m²` 短波热负荷与无遮阴扣减影响，草坪与树荫下方气温均值在 `31.554 °C` 至 `31.915 °C` 之间，仍低于背风静风区 `2.32 °C`。

西翼背风静风区因通风微弱，建筑壁面热源在内壁角蓄积，均温升至 `33.877 °C`，壁角峰值达 `37.461 °C`。

尽管回流卷入水汽使该区比湿均值达 `0.00880 kg/kg`、峰值 `0.00895 kg/kg`，但高温抬升饱和水汽压后反而将该区相对湿度压低至全场最低的 `26.98%`，最低点 `21.65%`。东侧开口尾流区经三维掺混后均温回落至 `30.800 °C`，比湿稀释至 `0.00851 kg/kg`，相对湿度为 `30.76%`。

### 空间 UTCI 与湿热权衡

在 `MRT = 46.0 °C` 条件下，全部 `1,090` 个有效流体点中有 `1,086` 点落入 `32 °C` 至 `38 °C` 的 `Strong Heat Stress` 区间，另有 `4` 点落入大于 `38 °C` 的 `Very Strong Heat Stress` 区间。这 `4` 个极强热应激点均位于西翼背风静风区的南北内壁角，区域均值 `36.10 °C`，峰值 `38.80 °C`。

水池上方相对湿度较外围迎风区高 `2.74` 个百分点，但由于背景湿度偏低，约 `30%` 条件下增湿带来的蒸发抑制效应小于 `1.02 °C` 至 `3.49 °C` 降温收益。

因此水池上方取得庭院内部最低 `UTCI` 均值 `33.45 °C`，分布区间 `33.31 °C` 至 `33.71 °C`，低于迎风参考区均值 `33.66 °C`。全平面极小值 `32.49 °C` 出现在迎风角点高速区。东侧开口尾流区均值为 `33.73 °C`，草坪区与树冠下方分别为 `34.17 °C` 与 `34.51 °C`。

> [!NOTE]
> 本算例默认 `EndTime = 60` 步为教学演示步数设定，第 `60` 步时比湿 $w$ 与 $\varepsilon$ 残差已降至 `1.81e-04` 与 `3.33e-03`，而 $U_z$ 与 $p _ {\text{rgh}}$ 残差仍处于 `2.46e-02` 至 `4.60e-02` 量级，实际工程模拟应适当增加迭代步数至 `1e-4` 量级收敛。算例对地坪与墙体施加均匀 `650.0 W/m²` 短波热源，并在 `BF Spatial UTCI` 中使用人为设定的全局统一背景值 `MRT = 46.0 °C` 与默认 `1.5` 风速折算系数（针对 $z_0 = 0.1\text{ m}$ 理论比值 `1.664` 约偏低 `11%`），未计入树冠遮阴导致的局地辐照度与平均辐射温度衰减。逐点阴影辐射耦合见 [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)，固体土壤导热耦合见 [多区域空气土壤共轭传热](Case-UMCF-04-MultiRegion-CHT.md)。

## 参考文献

- Franke, J., Hellsten, A., Schlünzen, H., & Carissimo, B. (2007). *Best Practice Guideline for the CFD Simulation of Flows in the Urban Environment*. COST Action 732, Quality Assurance and Improvement of Microscale Meteorological Models.
- Bröde, P., Fiala, D., Błażejczyk, K., Holmér, I., Jendritzky, G., Kampmann, B., Tinz, B., & Havenith, G. (2012). *Deriving the operational procedure for the Universal Thermal Climate Index (UTCI)*. International Journal of Biometeorology, 56(3), 481–494. DOI: [`10.1007/s00484-011-0454-1`](https://doi.org/10.1007/s00484-011-0454-1).
- Kubilay, A., Derome, D., & Carmeliet, J. (2018). *Coupling of physical phenomena in urban microclimate: A model integrating air flow, wind-driven rain, radiation and transport in building materials*. Urban Climate, 24, 398–418. DOI: [`10.1016/j.uclim.2017.04.012`](https://doi.org/10.1016/j.uclim.2017.04.012).

## 相关页面

- [街谷树冠阻力与蒸散](Case-UMCF-02-StreetCanyon-Vegetation.md)
- [多区域空气土壤共轭传热](Case-UMCF-04-MultiRegion-CHT.md)
- [室外 UMCF 与 Honeybee Radiance 耦合](Case-Workflow-03-Outdoor-UMCF-HB-Radiance.md)
- [建模与核验方法](Guide-Methodology.md)
- [案例总览](Case-Index.md)

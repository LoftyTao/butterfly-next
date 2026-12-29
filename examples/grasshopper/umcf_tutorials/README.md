# UMCF 官方教程复刻（6 个 · UMCF + HAM Set 协同架构）

本目录复刻了 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials) 的 6 个官方教程案例，全部采用**原生 Grasshopper `Domain Box` / `Mesh` 几何 + 标准 `BF Room` / `BF Face` / `BF Model` + `BF HAM Set` 与 UMCF 协同组件**搭建，统一经 **`BF UMCF Properties` → `BF Run UMCF`** 驱动 **OpenFOAM Foundation v13 `bfUrbanHAM`** 求解。文件不含任何预计算内嵌结果、原始 JSON 字典块或自定义 Python 脚本，所有运行开关默认关闭。

## 案例列表

| 文件 | 几何与区域 | 协同组件与物理特征 |
| :--- | :--- | :--- |
| [`01_streetCanyon_CFD.gh`](01_streetCanyon_CFD.gh) | 街谷（纯空气域） | `BF Room` + `BF BlockMesh Settings` → `BF Model` + `BF UMCF Weather` → `BF UMCF Properties` → `BF Run UMCF` |
| [`02_streetCanyon_CFDHAM.gh`](02_streetCanyon_CFDHAM.gh) | 街谷 + 墙体/路面多孔固体 | 仅需 1 个 **`BF HAM Set`**（`StreetCanyon` 预设，零薄壳固体盒、零重复几何连线）直连 `BF UMCF Properties.ham_set_` |
| [`03_streetCanyon_CFDHAM_grass.gh`](03_streetCanyon_CFDHAM_grass.gh) | 街谷 + 土壤 HAM + 草地蒸散 | **`BF HAM Set`**（`GrassCanyon` 预设，2 m 多孔土壤）与 **`BF UMCF Surface Props`**（`land_cover=grass`、`Grass LAI`）协同工作 |
| [`04_streetCanyon_CFDHAM_veg.gh`](04_streetCanyon_CFDHAM_veg.gh) | 街谷 + `BF Room` HAM 属性融合 + 树冠植被 | 演示将 **`BF HAM Set`** 直接融合进 **`BF Room.properties.umcf`**（`objs_` 端口），协同 **`BF UMCF Vegetation`**（树冠 Box + `Tree LAD`）自动执行 `calcLAI` |
| [`05_windAroundBuildings_CFDHAM.gh`](05_windAroundBuildings_CFDHAM.gh) | 建筑群（`SnappyHexMesh`） | `BF Face` + `BF SnappyHexMesh Settings` → `BF Model`，用 `BF HAM Material` 自定义双层外墙接入 **`BF HAM Set`**（`UrbanDistrict`，零重复几何连线） |
| [`06_windAroundBuildings_CFDHAM_veg.gh`](06_windAroundBuildings_CFDHAM_veg.gh) | 建筑群 + `HAM Set` + 局部显式覆盖 + 树群植被 | 建筑沿用 **`BF HAM Set`**（零重复几何），演示 **`BF HAM Region`** 直接引用地面 `BF Face` 做局部显式覆写，并协同 **`BF UMCF Vegetation`**（树群 Mesh） |

## 统一协同工作流（`Butterfly → 6 :: UMCF Microclimate`）

UMCF 本体与 HAM 多孔固体在同一 `BF Model` 上采用 Ladybug Tools 分层属性继承（`Face > Room > Model`）无缝协同：

1. **标准建模与空气网格（`0 :: Create` 和 `4 :: Domain & Mesh`）**：使用 `BF Room` / `BF Face`、`BF BlockMesh Settings` / `BF SnappyHexMesh Settings` 与 `BF Model` 定义空气计算域、建筑与地面几何。
2. **`BF UMCF Weather`**：提供内置**苏黎世夏季 24 小时气象强迫**，也可接入 **Ladybug EPW 文件**或逐时数据集合（`air_temp`、`rel_humid`、`direct_rad`、`diffuse_rad`）。
3. **`BF HAM Set`（零重复几何构造集）**：提供 5 套内置构造集预设（`UrbanDistrict`、`StreetCanyon`、`GrassCanyon`、`InsulatedConcrete`、`TimberDistrict`）并支持用 `BF HAM Material` 自定义墙/顶/地构造层；可直接连至 `BF UMCF Properties.ham_set_`（Model 级默认），或连至 `objs_` 融合进单个 `BF Room` / `BF Face` 属性。
4. **`BF HAM Material` & `BF HAM Region`（精细自定义/局部覆盖）**：用于定制 1–2 层多孔热湿材料，或在需要显式指定独立固体区域时高优先级覆盖对应补丁。
5. **`BF UMCF Surface Props` & `BF UMCF Vegetation`**：定义草地蒸散（`grass` + `LAI`）、水体、太阳辐射与树冠体积（Box / Brep / Mesh + `LAD` / `kc`），同时支持单域 `urbanMicroclimate` 与多区域 `bfUrbanHAM`。
6. **`BF UMCF Properties` → `BF Run UMCF`**：统一汇总 `BF Model`、`weather_`、`ham_set_`、`features_` 与可选 `ham_regions_`，自动路由至 `bfUrbanHAM` 或 `foamRun -solver urbanMicroclimate`，输出标准 `case_dir` 与 `ButterflySolution`。

## 准备求解器与参考资料

- 求解器编译与 Python CLI 运行方式见 [examples/openfoam/umcf/README.md](../../openfoam/umcf/README.md)。
- 返回 [Grasshopper 案例总览](../README.md)。

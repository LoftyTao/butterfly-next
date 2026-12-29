# UMCF 官方教程复刻（6 个）

本目录复刻了 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials) 的 6 个案例。我们采用原生 Grasshopper 几何、`BF Room` / `BF Face` / `BF Model`、`BF HAM Set` 与 UMCF 组件构建，经 `BF UMCF Properties` → `BF Run UMCF` 调用 OpenFOAM Foundation v13 `bfUrbanHAM`。运行开关默认关闭。

## 案例列表

| 文件 | 区域 | 组件与特征 |
| :--- | :--- | :--- |
| [`01_streetCanyon_CFD.gh`](01_streetCanyon_CFD.gh) | 街谷（纯空气域） | `BF Room` + `BF BlockMesh Settings` → `BF Model` + `BF UMCF Weather` → `BF UMCF Properties` → `BF Run UMCF` |
| [`02_streetCanyon_CFDHAM.gh`](02_streetCanyon_CFDHAM.gh) | 街谷 + 多孔固体 | `BF HAM Set`（`StreetCanyon` 预设）接入 `BF UMCF Properties.ham_set_` |
| [`03_streetCanyon_CFDHAM_grass.gh`](03_streetCanyon_CFDHAM_grass.gh) | 街谷 + 土壤 HAM + 草地 | `BF HAM Set`（`GrassCanyon` 预设，2 m 土壤）+ `BF UMCF Surface Props`（`land_cover=grass`, `Grass LAI`） |
| [`04_streetCanyon_CFDHAM_veg.gh`](04_streetCanyon_CFDHAM_veg.gh) | 街谷 + Room 级 HAM + 树冠 | `BF HAM Set` 经 `objs_` 挂载至 `BF Room.properties.umcf`，配合 `BF UMCF Vegetation`（Box + `Tree LAD`）调用 `calcLAI` |
| [`05_windAroundBuildings_CFDHAM.gh`](05_windAroundBuildings_CFDHAM.gh) | 建筑群（`SnappyHexMesh`） | `BF Face` + `BF SnappyHexMesh Settings` → `BF Model`，`BF HAM Material` 自定义双层外墙接入 `BF HAM Set`（`UrbanDistrict`） |
| [`06_windAroundBuildings_CFDHAM_veg.gh`](06_windAroundBuildings_CFDHAM_veg.gh) | 建筑群 + HAM Set + 局部覆盖 + 树群 | `BF HAM Set` 作为默认构造，`BF HAM Region` 对地面 `BF Face` 局部覆盖，配合 `BF UMCF Vegetation`（树群 Mesh） |

## 接线约定（`6 :: UMCF Microclimate`）

属性继承优先级为 `Face > Room > Model`：

1. `BF Room` / `BF Face`、`BF BlockMesh Settings` / `BF SnappyHexMesh Settings`、`BF Model` 定义空气域与几何。
2. `BF UMCF Weather` 提供内置苏黎世夏季 24 小时气象强迫，也支持 EPW 或逐时集合输入。
3. `BF HAM Set` 提供 5 套预设（`UrbanDistrict`、`StreetCanyon`、`GrassCanyon`、`InsulatedConcrete`、`TimberDistrict`），可接入 `ham_set_`（Model 级）或 `objs_`（Room / Face 级）。
4. `BF HAM Material` 与 `BF HAM Region` 用于自定义 1–2 层多孔热湿材料及显式区域覆盖。
5. `BF UMCF Surface Props` 与 `BF UMCF Vegetation` 配置草地蒸散、水体、太阳辐射与树冠参数。
6. `BF UMCF Properties` → `BF Run UMCF` 自动路由至 `bfUrbanHAM` 或 `foamRun -solver urbanMicroclimate`。

求解器构建与 CLI 运行见 [examples/openfoam/umcf/README.md](../../openfoam/umcf/README.md)。返回 [Grasshopper 案例索引](../README.md)。

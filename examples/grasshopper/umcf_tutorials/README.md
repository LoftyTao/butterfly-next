# UMCF 官方教程复刻

本目录复刻了 [`urbanMicroclimateFoam-tutorials`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam-tutorials) 的 6 个案例。我们采用原生 Grasshopper 几何、`BF Room` / `BF Face` / `BF Model`、`BF HAM Set` 与 UMCF 组件构建，经 `BF UMCF Properties` → `BF Run UMCF` 调用 OpenFOAM Foundation v13 `bfUrbanHAM`。运行开关默认关闭。

## 案例列表

| 文件 | 区域 | 组件与特征 |
| :--- | :--- | :--- |
| [`01_streetCanyon_CFD.gh`](01_streetCanyon_CFD.gh) | 纯空气域街谷 | `BF Room` + `BF BlockMesh Settings` → `BF Model` + `BF UMCF Weather` → `BF UMCF Properties` → `BF Run UMCF` |
| [`02_streetCanyon_CFDHAM.gh`](02_streetCanyon_CFDHAM.gh) | 街谷与多孔固体 | `StreetCanyon` 预设 `BF HAM Set` 接入 `BF UMCF Properties.ham_set_` |
| [`03_streetCanyon_CFDHAM_grass.gh`](03_streetCanyon_CFDHAM_grass.gh) | 街谷、土壤 HAM 与草地 | `GrassCanyon` 预设 2 m 土壤 `BF HAM Set` + `BF UMCF Surface Props`，设定 `land_cover=grass` 与 `Grass LAI` |
| [`04_streetCanyon_CFDHAM_veg.gh`](04_streetCanyon_CFDHAM_veg.gh) | 街谷、Room 级 HAM 与树冠 | `BF HAM Set` 经 `objs_` 挂载至 `BF Room.properties.umcf`，配合 Box 树冠与 `Tree LAD` 的 `BF UMCF Vegetation` 调用 `calcLAI` |
| [`05_windAroundBuildings_CFDHAM.gh`](05_windAroundBuildings_CFDHAM.gh) | `SnappyHexMesh` 建筑群 | `BF Face` + `BF SnappyHexMesh Settings` → `BF Model`，`BF HAM Material` 自定义双层外墙接入 `UrbanDistrict` 预设 `BF HAM Set` |
| [`06_windAroundBuildings_CFDHAM_veg.gh`](06_windAroundBuildings_CFDHAM_veg.gh) | 建筑群、HAM Set、局部覆盖与树群 | `BF HAM Set` 作为默认构造，`BF HAM Region` 对地面 `BF Face` 局部覆盖，配合 Mesh 树群 `BF UMCF Vegetation` |

## `6 :: UMCF Microclimate` 接线约定

属性继承优先级为 `Face > Room > Model`：

1. `BF Room` / `BF Face`、`BF BlockMesh Settings` / `BF SnappyHexMesh Settings` 与 `BF Model` 定义空气域与几何。
2. `BF UMCF Weather` 提供内置苏黎世夏季 24 小时气象强迫，也支持 EPW 或逐时集合输入。
3. `BF HAM Set` 提供 `UrbanDistrict`、`StreetCanyon`、`GrassCanyon`、`InsulatedConcrete`、`TimberDistrict` 5 套预设，可接入 Model 级端口 `ham_set_` 或 Room / Face 级端口 `objs_`。
4. `BF HAM Material` 与 `BF HAM Region` 用于自定义 1–2 层多孔热湿材料及显式区域覆盖。
5. `BF UMCF Surface Props` 与 `BF UMCF Vegetation` 配置草地蒸散、水体、太阳辐射与树冠参数。
6. `BF UMCF Properties` → `BF Run UMCF` 自动路由至 `bfUrbanHAM` 或 `foamRun -solver urbanMicroclimate`。

## 每个气象小时的收敛检查

`BF UMCF Properties` 的 `_end_time_` 控制每小时的空气迭代上限，`_hours_` 控制模拟时长。街谷和建筑群分别预留 1000 和 2000 次迭代。先检查空气域 `p_rgh` 的初始残差是否低于 `1e-3`，再检查速度、焓、比湿、湍动能和耗散率是否分别低于 `1e-4`。达到迭代上限后仍可能写出结果并继续固体子步。

案例 02 至 06 在 `humidity_reference_` 接入 `auto`。程序以当前迎风侧入口为基准求解比湿差，写出的 `w` 仍为实际比湿。案例 05 和 06 同时启用 `pressure_outlets_`，侧面温湿度和顶面温度逐时更新。更换风向、地表构造或天气后，应重新检查每个小时的残差记录。

求解器构建、判据来源与 CLI 运行见 [UMCF 热湿耦合](../../openfoam/umcf/README.md)。返回 [Grasshopper 案例索引](../README.md)。

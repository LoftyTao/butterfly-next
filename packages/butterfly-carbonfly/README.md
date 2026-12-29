# butterfly-carbonfly

`butterfly-next` 的室内 CFD 一级 SDK 扩展，面向室内 CO₂ 扩散、多组分浮力通风（OpenFOAM Foundation v13 `foamRun -solver multicomponentFluid`）、7 套国际 IAQ 标准评估、纯 Python Gagge 双节点热舒适（清醒与睡眠）、人体生理/自然通风公式与 CAD 无关 LOD0 人体模型。

## 核心功能

- **自动发现扩展**：由 `butterfly.extensionutil` 自动挂载 `model.properties.carbonfly`、`surface.properties.carbonfly`、`zone.properties.carbonfly` 与 `model.to_carbonfly_case(case_dir, ...)`，并提供 `butterfly carbonfly` CLI 子命令组。
- **OpenFOAM Foundation v13 多组分求解**：
  - `multicomponent` 主模式：`air` + `CO2` 的 `heRhoThermo` / `multicomponentMixture` / Sutherland 输运，支持 P1 热辐射、原生 `outletMappedUniformInlet` 分体空调与风机回流、`flowRateInletVelocity` 正弦呼吸、`externalTemperature` 对流壁面及 `pressureInletOutletVelocity` 动态开窗。
  - `passive_scalar` 备用模式：委托至 `butterfly_openfoam.writer`。
- **CAD 无关 LOD0 人体模型**：基于纯 `ladybug-geometry` 生成闭合躯干棱柱与按比例缩放的嘴部补丁（`WallBC` + `HumanRespirationBC`），零 Rhino 依赖。
- **生理与自然通风计算**：Du Bois 体表面积、Persily & De Jonge (2017) CO₂ 产生率、Maas (1995) 单侧开窗换气量、DIN EN 1991-1-4:2010-12 外部风压与 ppm / 质量分数换算。
- **7 套国际 CO₂ IAQ 标准**：`EN`（EN 16798-1:2019）、`LEHB`（日本）、`SS`（新加坡 SS 554:2016）、`HK`（香港 EPD）、`UBA`（德国）、`DOSH`（马来西亚 ICOP 2010）、`NBR`（巴西 ABNT NBR 16401-3 / 17037），严格保留 1:1 `None`/`NaN` 索引。
- **纯 Python Gagge 双节点热舒适**：零 NumPy 实现清醒（Gagge et al., 1986）与睡眠（Yan et al., 2022）模型，支持空间 `ProbeResult` 评估与 Ladybug `DataCollection` 导出。

## 快速示例

在仓库根目录使用项目虚拟环境运行。下方代码将[通风教室](../../examples/openfoam/quickstart.py)保存为可编辑的 BFJSON，并演示如何独立构建人体、评估 CO₂ 与热舒适。教室使用规则网格，示例人体只用于几何演示。将人体作为障碍物时需另建贴体网格并核对嘴部补丁。

<!-- example:carbonfly-sdk -->
```python
from examples.openfoam.quickstart import classroom
from butterfly_carbonfly import ManikinSpec, create_lod0_manikin, evaluate_co2_iaq, gagge_two_node

model = classroom()
print(model.to_bfjson('./runs'))
manikin = create_lod0_manikin(ManikinSpec(identifier='occupant_1', base_point=(2.0, 2.0, 0.0)))
iaq = evaluate_co2_iaq([650.0, 1100.0, None], standard='EN', outdoor_co2_ppm=400.0)
comfort = gagge_two_node(tdb=24.0, tr=24.0, v=0.15, rh=50.0, met=1.2, clo=0.5)
print(len(manikin.surfaces), iaq.n_valid, comfort)
```

## CLI

也可以先运行 `.\.venv\Scripts\python.exe examples/openfoam/quickstart.py` 创建同一份教室输入。以下命令在仓库根目录执行。写出字典后，网格、求解与采样需要 WSL2 和 OpenFOAM Foundation 13。

<!-- example:carbonfly-write -->
```powershell
.\.venv\Scripts\python.exe -m butterfly carbonfly write ./runs/classroom.bfjson --case-dir ./runs/classroom_cf
```

<!-- example:carbonfly-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly carbonfly run ./runs/classroom_cf --mesh --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly carbonfly postprocess ./runs/classroom_cf --points-json '[[2.5,1.0,1.2],[2.5,2.5,1.2]]' --standard EN --comfort -f ./runs/classroom_results.json
```

其余子命令包括 `evaluate-probe`、`iaq`、`comfort`、`physiology` 与 `manikin`。

## 致谢与许可证

本包采用 **AGPL-3.0-or-later** 许可证，研发直接基于并衷心感谢以下开源项目与学术文献：

- **Carbonfly**（[GitHub: `RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly)，原项目采用 **LGPL-3.0**）及 RWTH Aachen University E3D 作者团队 **Qirui Huang**、**Anna Langenbeck**、**Jérôme Frisch**、**Christoph van Treeck**：
  - SoftwareX (2026), DOI: [`10.1016/j.softx.2026.102580`](https://doi.org/10.1016/j.softx.2026.102580)
  - Zenodo Archive: [`10.5281/zenodo.17117827`](https://doi.org/10.5281/zenodo.17117827)
- **`pythermalcomfort`**（[GitHub: `CenterForTheBuiltEnvironment/pythermalcomfort`](https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort)，**Federico Tartarini**，MIT License）：
  - Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
  - Yan, S., Xiong, J., Kim, J., & de Dear, R. (2022). *Adapting the Gagge two-node model for sleeping thermal environments*. Building and Environment.
- **OpenFOAM Foundation**（OpenFOAM v13 `multicomponentFluid`）。
- **Ladybug Tools**（`ladybug-geometry`、`honeybee-core`、`butterfly`）。

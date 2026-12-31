# butterfly-carbonfly

本包是 `butterfly-next` 的室内 CFD 扩展，提供 OpenFOAM Foundation v13 `foamRun -solver multicomponentFluid` 驱动的 CO₂ 多组分扩散与浮力通风、7 套国际 IAQ 标准、纯 Python Gagge 清醒与睡眠双节点热舒适、生理与自然通风公式及 LOD0 人体模型。

## 模块范围

- **扩展注册**：由 `butterfly.extensionutil` 挂载 `model.properties.carbonfly`、`surface.properties.carbonfly`、`zone.properties.carbonfly` 与 `model.to_carbonfly_case(case_dir, ...)`，提供 `butterfly carbonfly` 子命令组。
- **求解写出**：
  - `multicomponent`：写出 `air` + `CO2` 的 `heRhoThermo` / `multicomponentMixture` / Sutherland 输运，支持 P1 辐射、`outletMappedUniformInlet` 回流、`flowRateInletVelocity` 正弦呼吸、`externalTemperature` 壁面与 `pressureInletOutletVelocity` 开窗。
  - `passive_scalar`：委托至 `butterfly_openfoam.writer`。
- **LOD0 人体**：基于 `ladybug-geometry` 生成闭合躯干棱柱与包含 `WallBC` / `HumanRespirationBC` 的嘴部补丁。
- **生理与自然通风公式**：Du Bois 体表面积、Persily & De Jonge (2017) CO₂ 产生率、Maas (1995) 单侧开窗换气量、DIN EN 1991-1-4:2010-12 外部风压与 ppm / 质量分数换算。
- **IAQ 标准**：支持 `EN`、`LEHB`、`SS`、`HK`、`UBA`、`DOSH`、`NBR` 共 7 套国际标准，分别对应 EN 16798-1:2019、日本 LEHB、新加坡 SS 554:2016、香港 EPD、德国 UBA、马来西亚 ICOP 2010 与巴西 ABNT NBR 16401-3 / 17037，保留 1:1 `None`/`NaN` 索引。
- **Gagge 双节点热舒适**：纯 Python 实现 Gagge et al. (1986) 清醒模型与 Yan et al. (2022) 睡眠模型，支持 `ProbeResult` 评估与 Ladybug `DataCollection` 导出。

## SDK 示例

在仓库根目录使用 `.venv` 运行。示例保存[通风教室](../../examples/openfoam/quickstart.py) BFJSON 并演示人体建模、IAQ 与舒适度接口。教室采用规则网格，示例人体仅作几何演示；作为流场障碍物时需另建贴体网格。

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

可先运行 `.\.venv\Scripts\python.exe examples/openfoam/quickstart.py` 生成 `./runs/classroom.bfjson`。网格、求解与采样需要 WSL2 与 OpenFOAM Foundation v13。

<!-- example:carbonfly-write -->
```powershell
.\.venv\Scripts\python.exe -m butterfly carbonfly write ./runs/classroom.bfjson --case-dir ./runs/classroom_cf
```

<!-- example:carbonfly-run -->
```powershell
.\.venv\Scripts\python.exe -m butterfly carbonfly run ./runs/classroom_cf --mesh --stage --ui cli
.\.venv\Scripts\python.exe -m butterfly carbonfly postprocess ./runs/classroom_cf --points-json '[[2.5,1.0,1.2],[2.5,2.5,1.2]]' --standard EN --comfort -f ./runs/classroom_results.json
```

其余子命令：`evaluate-probe`、`iaq`、`comfort`、`physiology`、`manikin`。

写出时，SDK 的 `numerics`、CLI 的 `--numerics` 和 Grasshopper 的 `_numerics_` 共用方案名称。默认值 `default` 为符合条件的 OF13 瞬态多组分模型选择 `transient-v13`，其他 OF13 多组分模型采用 `standard`。CLI 写出结果的 `numerics` 给出实际选择。人体网格默认沿用模型设置，传入 `manikin_mesh="fine"` 或 `--manikin-mesh fine` 后需重新划网。

动态呼吸可选 `transient-robust`。含呼气源的稳态房间可选 `steady-staged`，单一送风且无室内 CO₂ 源的稳态房间可选 `steady-excess`。这三项需先[构建可选库](../butterfly-solvers/README.md)。执行 `carbonfly check-solver` 可查看 `bf_carbonfly_steady_installed`。完整选项见 `carbonfly write --help`。

`transient-v13` 的进程状态 `ok` 与逐步检查结果 `transient_convergence.ok` 分开报告。`transient-robust` 在完整运行时要求每步达标并到达目标终点。用 `carbonfly check-convergence <日志路径> --end-time <秒数>` 复核瞬态计算，稳态用 `--steady`。适用条件及示例见 [Wiki 建模与核验方法](../../wiki/Guide-Methodology.md)与[动态呼吸案例](../../wiki/Case-Carbonfly-05-Dynamic-Respiration.md)。

## 来源、引用与许可

许可证：AGPL-3.0-or-later。上游参考与文献：

- **Carbonfly**：[GitHub: `RWTH-E3D/carbonfly`](https://github.com/RWTH-E3D/carbonfly)，LGPL-3.0；作者为 RWTH Aachen University E3D 的 Qirui Huang、Anna Langenbeck、Jérôme Frisch 与 Christoph van Treeck。
  - SoftwareX (2026), DOI: [`10.1016/j.softx.2026.102580`](https://doi.org/10.1016/j.softx.2026.102580).
  - Zenodo: [`10.5281/zenodo.17117827`](https://doi.org/10.5281/zenodo.17117827).
- **`pythermalcomfort`**：[GitHub: `CenterForTheBuiltEnvironment/pythermalcomfort`](https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort)，MIT，Federico Tartarini。
  - Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986). *A standard predictive index of human response to the thermal environment*. ASHRAE Transactions, 92(2B), 709–731.
  - Yan, S., Xiong, J., Kim, J., & de Dear, R. (2022). *Adapting the Gagge two-node model for sleeping thermal environments*. Building and Environment.
- **OpenFOAM Foundation** `multicomponentFluid`（v13）与 **Ladybug Tools** 的 `ladybug-geometry`、`honeybee-core`、`butterfly`。

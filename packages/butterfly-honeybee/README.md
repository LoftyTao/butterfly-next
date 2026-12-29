# butterfly-honeybee

`butterfly-next` 与 **Honeybee**（`honeybee-core`）、**HB-Energy**（EnergyPlus `.sql`）及 **HB-Radiance**（`.pts` / `.ill` / `.res`）的耦合扩展包。

## 核心功能

- **自动发现扩展**：注册 `model.properties.honeybee`、`surface.properties.honeybee` 与 `zone.properties.honeybee`，提供 `butterfly honeybee` CLI 子命令组。
- **高保真模型转换**（`convert`）：在 `butterfly.Model.from_honeybee()` 基础上保留 Room / Face / Aperture / Door / Shade 来源元数据，提取构造材料的 `emissivity` 与 `solar_absorptance`，并将 `SensorGrid` 转为 1:1 索引对齐的 `ProbeCloud`。
- **HB-Energy `.sql` 耦合**（`energy`）：通过 `ladybug.sql.SQLiteResult`（含标准库 `sqlite3` 回退）读取表面内外温度、区域空气温度、对流换热系数及通风/渗透风量，并按 HOY、时间戳或统计窗口映射至 Butterfly 边界条件。
- **HB-Radiance 与空间舒适度**（`radiance`）：读取 `.pts` / `.ill` / `.res` / `.da` / `.cda` 并将吸收太阳热流（`q = α·I`）映射至壁面边界（或 `umcf.solar_load`）；基于 CFD `ProbeResult` 计算室外 **UTCI**（Bröde/Fiala 多项式）与室内 **PMV / PPD / Draught Rate**（ISO 7730）。

## CLI

从仓库根目录运行[输入生成脚本](../../examples/openfoam/quickstart.py)，转换办公室模型。脚本还会为屋顶 `Office_Top` 写入一个 300 W/m² 的示例辐照度，演示如何应用表面辐射边界。实际项目请用相应表面的 Radiance 结果替换示例值。

<!-- example:honeybee -->
```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly honeybee from-hbjson ./runs/office.hbjson --mode indoor -f ./runs/office.bfjson
.\.venv\Scripts\python.exe -m butterfly honeybee apply-radiance ./runs/office.bfjson ./runs/irradiance.json -f ./runs/solar_coupled.bfjson
```

若已有该办公室对应的 EnergyPlus 结果，可将包含表面温度的 `eplusout.sql` 放入 `runs/`，单独运行下面的命令。输入生成脚本不运行 EnergyPlus。

```powershell
.\.venv\Scripts\python.exe -m butterfly honeybee apply-energy-sql ./runs/office.bfjson ./runs/eplusout.sql --hoy 4380 -f ./runs/coupled.bfjson
```

完成[教室求解与后处理](../../README.md#carbonfly-通风与舒适度)后，可在 Python 中提取包含 `T` 和 `U` 的 `ProbeResult`。

<!-- example:probe-export -->
```python
import json
from pathlib import Path

runs = Path('runs')
result = json.loads((runs / 'classroom_results.json').read_text(encoding='utf-8'))
(runs / 'probe_result.json').write_text(json.dumps(result['probe_result']), encoding='utf-8')
```

回到 PowerShell，指定平均辐射温度与相对湿度。下面的 UTCI 命令仅演示接口，室外评价应使用对应室外场的温度与风速。

<!-- example:probe-comfort -->
```powershell
.\.venv\Scripts\python.exe -m butterfly honeybee compute-pmv ./runs/probe_result.json --mrt 23.0 --rh 45.0 -f ./runs/pmv.json
.\.venv\Scripts\python.exe -m butterfly honeybee compute-utci ./runs/probe_result.json --mrt 45.0 --rh 50.0 -f ./runs/utci.json
```

## 致谢与许可证

感谢 **Ladybug Tools** 团队开发的 `honeybee-core`、`honeybee-energy`、`honeybee-radiance` 与 `ladybug-core`。本包采用 **AGPL-3.0-or-later** 许可证。

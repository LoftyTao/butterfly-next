# butterfly-honeybee

本包负责 `butterfly-next` 与 Honeybee（`honeybee-core`）、HB-Energy（EnergyPlus `.sql`）及 HB-Radiance（`.pts` / `.ill` / `.res`）的耦合。

## 模块范围

- **扩展注册**：挂载 `model.properties.honeybee`、`surface.properties.honeybee` 与 `zone.properties.honeybee`，提供 `butterfly honeybee` 子命令组。
- **模型转换**（`convert`）：在 `butterfly.Model.from_honeybee()` 基础上保留 Room / Face / Aperture / Door / Shade 来源元数据，提取 `emissivity` 与 `solar_absorptance`，将 `SensorGrid` 转为 1:1 索引对齐的 `ProbeCloud`。
- **EnergyPlus `.sql` 耦合**（`energy`）：经 `ladybug.sql.SQLiteResult`（含 `sqlite3` 回退）读取表面温度、区域空气温度、对流换热系数与通风/渗透风量，按 HOY、时间戳或统计窗口映射至边界条件。
- **Radiance 与舒适度**（`radiance`）：读取 `.pts` / `.ill` / `.res` / `.da` / `.cda`，将吸收太阳热流（`q = α·I`）写入壁面边界或 `umcf.solar_load`；基于 `ProbeResult` 计算室外 UTCI（Bröde/Fiala 多项式）与室内 PMV / PPD / DR（ISO 7730）。

## CLI

[quickstart.py](../../examples/openfoam/quickstart.py) 生成办公室模型并为 `Office_Top` 写入 300 W/m² 示例辐照度。实际项目应替换为 Radiance 输出结果。

<!-- example:honeybee -->
```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly honeybee from-hbjson ./runs/office.hbjson --mode indoor -f ./runs/office.bfjson
.\.venv\Scripts\python.exe -m butterfly honeybee apply-radiance ./runs/office.bfjson ./runs/irradiance.json -f ./runs/solar_coupled.bfjson
```

若已有 EnergyPlus 结果文件 `runs/eplusout.sql`，可执行：

```powershell
.\.venv\Scripts\python.exe -m butterfly honeybee apply-energy-sql ./runs/office.bfjson ./runs/eplusout.sql --hoy 4380 -f ./runs/coupled.bfjson
```

完成[教室求解与后处理](../../README.md#carbonfly-通风与舒适度)后提取 `ProbeResult`：

<!-- example:probe-export -->
```python
import json
from pathlib import Path

runs = Path('runs')
result = json.loads((runs / 'classroom_results.json').read_text(encoding='utf-8'))
(runs / 'probe_result.json').write_text(json.dumps(result['probe_result']), encoding='utf-8')
```

计算 PMV 与 UTCI（以下 UTCI 参数仅作接口演示）：

<!-- example:probe-comfort -->
```powershell
.\.venv\Scripts\python.exe -m butterfly honeybee compute-pmv ./runs/probe_result.json --mrt 23.0 --rh 45.0 -f ./runs/pmv.json
.\.venv\Scripts\python.exe -m butterfly honeybee compute-utci ./runs/probe_result.json --mrt 45.0 --rh 50.0 -f ./runs/utci.json
```

## 来源与许可

基于 Ladybug Tools（`honeybee-core`、`honeybee-energy`、`honeybee-radiance`、`ladybug-core`）。许可证：AGPL-3.0-or-later。

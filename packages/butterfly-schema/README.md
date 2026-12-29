# butterfly-schema

本包负责 `butterfly-next` 的 Pydantic v2 校验、`.bfjson` Schema 定义及 OpenAPI 3.0.2 / JSON Schema 导出。

## 职责

- 通过 `extra='forbid'` 的 `NoExtraBaseModel` 与 `IDdBaseModel` 执行严格字段校验。
- 覆盖几何、边界条件、湍流、网格、求解器、探针、结果及 `butterfly-carbonfly`、`butterfly-umcf` 扩展属性。
- 导出 JSON Schema 与 OpenAPI 3.0.2 规范。
- 独立于 `butterfly-core` 运行时自动发现机制。

## CLI

在仓库根目录执行：

<!-- example:schema -->
```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly_schema validate ./runs/classroom.bfjson
.\.venv\Scripts\python.exe -m butterfly_schema export-json-schema -f ./runs/schema.json
.\.venv\Scripts\python.exe -m butterfly_schema export-openapi -f ./runs/openapi.json
```

## 许可

AGPL-3.0-or-later。

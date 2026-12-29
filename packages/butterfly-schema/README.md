# butterfly-schema

`butterfly-next` 的 Pydantic v2 严格校验、`.bfjson` 模型模式定义以及 OpenAPI 3.0.2 / JSON Schema 导出库。

## 核心职责

- 基于 `NoExtraBaseModel`（`extra='forbid'`）与 `IDdBaseModel` 提供完整领域对象校验。
- 覆盖几何、边界条件、湍流、网格、求解器、探针、结果以及 `butterfly-carbonfly` / `butterfly-umcf` 扩展属性 Schema。
- 导出 JSON Schema 与 OpenAPI 3.0.2 规范，供外部校验与跨语言集成使用。
- 作为独立 Schema 包，不被 `butterfly-core` 运行时自动发现加载，保持核心层零 Pydantic 依赖。

## CLI

在仓库根目录执行 [快速开始中的输入生成脚本](../../examples/openfoam/quickstart.py)，然后运行以下命令。

<!-- example:schema -->
```powershell
.\.venv\Scripts\python.exe examples/openfoam/quickstart.py
.\.venv\Scripts\python.exe -m butterfly_schema validate ./runs/classroom.bfjson
.\.venv\Scripts\python.exe -m butterfly_schema export-json-schema -f ./runs/schema.json
.\.venv\Scripts\python.exe -m butterfly_schema export-openapi -f ./runs/openapi.json
```

## 许可证

采用 **AGPL-3.0-or-later** 许可证。

# 案例维护工具（`tools/example_builder`）

普通用户请直接打开 [`examples/grasshopper/`](../../examples/grasshopper/README.md) 中的 `.gh` 文件，无需运行本目录脚本。

## 文件清单

本目录仅保留两个维护与测试辅助文件：

| 文件 | 用途 |
| :--- | :--- |
| [`build_native_examples.py`](build_native_examples.py) | 维护者专用的原生 Grasshopper 案例生成器：在 Rhino 8 CPython 中通过原生 GH 组件、Butterfly-Next 组件、Ladybug Tools 组件与 `GH_Scribble` 注释生成纯净无内嵌结果、无自定义脚本的 `.gh` 案例 |
| [`channel.py`](channel.py) | 共享的二维通道/圆柱/方柱分块几何辅助模块（米制坐标、四边形角点、边界线与加密导向边），供 [`examples/openfoam/channel_inputs.py`](../../examples/openfoam/channel_inputs.py) 与 SDK 测试复用 |

## 运行 `build_native_examples.py`

在已加载 Grasshopper、Ladybug Tools 与最新版 Butterfly-Next 组件的 Rhino 8 CPython 环境中执行：

```python
import sys
from pathlib import Path

repo = Path(r"C:\projects\butterfly-next")  # 改为本机仓库根目录
sys.path.insert(0, str(repo / "tools" / "example_builder"))
import build_native_examples as bne

bne.build_all()  # 亦支持 build_all_benchmarks() / build_all_classics() / build_all_umcf_tutorials()
```

重新生成或更新案例后，建议用 Grasshopper 打开核对：

- 零报错、零警告、组件与分组无重叠；
- 所有仿真/网格/后处理开关默认关闭（`False`）；
- 无预计算内嵌结果、无原始 JSON 字典块、无自定义 Python 建模/解析脚本。

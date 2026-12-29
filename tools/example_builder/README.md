# 案例维护工具

本目录 `tools/example_builder` 存放我们在维护与测试过程中使用的案例生成脚本与几何辅助模块。日常使用请直接打开 [`examples/grasshopper/`](../../examples/grasshopper/README.md) 中的 `.gh` 文件。

## 文件

| 文件 | 用途 |
| :--- | :--- |
| [`build_native_examples.py`](build_native_examples.py) | 在 Rhino 8 CPython 中通过原生 GH、Butterfly-Next、Ladybug Tools 与 `GH_Scribble` 生成 `.gh` 案例 |
| [`channel.py`](channel.py) | 二维通道、圆柱与方柱分块几何辅助模块，供 [`examples/openfoam/channel_inputs.py`](../../examples/openfoam/channel_inputs.py) 与测试调用 |

## 生成案例

在已加载 Grasshopper、Ladybug Tools 与 Butterfly-Next 组件的 Rhino 8 CPython 环境中执行：

```python
import sys
from pathlib import Path

repo = Path(r"D:\Desktop\butterfly-next")  # 按实际仓库路径修改
sys.path.insert(0, str(repo / "tools" / "example_builder"))
import build_native_examples as bne

bne.build_all()  # 另有 build_all_benchmarks() / build_all_classics() / build_all_umcf_tutorials() / build_all_carbonfly()
```

重新生成后在 Grasshopper 中核对：

- 零报错、零警告且组件与分组互不重叠；
- 网格、求解与后处理开关默认设为 `False`。

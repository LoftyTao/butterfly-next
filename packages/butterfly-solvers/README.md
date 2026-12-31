# butterfly-solvers

本包随 `butterfly-next` 提供 OpenFOAM Foundation v13 的 C++ 源码、`wmake` 配置与构建入口。安装 Python 包仅复制源码与脚本；构建过程仅使用包内文件。

| 入口 | 用途 |
| :--- | :--- |
| `foamRun -solver urbanMicroclimate` | 通过 `liburbanMicroclimate.so` 求解单空气域流动、温湿度与地表源项 |
| `bfUrbanHAM` | 空气、多孔固体与植被域热湿耦合求解 |
| `calcLAI`、`solarRayTracingGen` | 植被与辐射预处理 |

## 构建与检查

环境要求见[根目录 README](../../README.md)。WSL2 默认发行版为 `Ubuntu-24.04`，需安装 OpenFOAM Foundation v13、`wmake`、`build-essential` 与 Python 3，登录 Shell 中 `echo "$WM_PROJECT_VERSION"` 应输出 `13`。

```powershell
.\.venv\Scripts\python.exe -m butterfly_solvers --jobs 4
.\.venv\Scripts\python.exe -m butterfly_solvers --check
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

其他发行版通过 `--distro` 指定。在已加载 OF13 的 Linux 环境中可直接运行 `python3 packages/butterfly-solvers/butterfly_solvers/build.py --jobs 4`。

默认安装路径为 WSL `~/.local/share/butterfly-solvers/of13`。构建在临时目录完成，通过动态库与可执行文件检查后安装。重编译时使用 `--prefix /绝对路径` 指定不含空格与冒号的新目录，检查时传入相同参数，并在 Windows 调用 Butterfly 前将 `BUTTERFLY_SOLVERS_ROOT` 设为该 WSL 路径。

Butterfly 仅在 OF13 子进程中注入库与可执行路径；`BUTTERFLY_UMCF_LIBDIR` 或虚拟环境中的 `etc/butterfly/umcf-libdir` 优先级更高。在 Linux Shell 中直接运行可执行文件前需导出环境变量：

```bash
root="$HOME/.local/share/butterfly-solvers/of13"
export PATH="$root/bin:$PATH"
export LD_LIBRARY_PATH="$root/lib:$LD_LIBRARY_PATH"
```

## 验证范围

`--check` 仅校验 8 个动态库与 3 个可执行文件是否存在及依赖完整。源项方向与多区域耦合需运行实机求解测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q packages/butterfly-umcf/tests/test_writer.py::test_umcf_source_directions_in_insulated_channel tests/test_native_workflows.py::test_coupled_ham_generated_case_live
```

工程应用前需针对具体工况单独验证收敛、守恒与网格敏感性。

## 可选的 Carbonfly 壁面函数与差值输运库

在仓库根目录执行 `.\.venv\Scripts\python.exe -m butterfly_solvers.carbonfly`，可单独构建 `libbfCarbonflySteady.so`。Windows 默认使用 WSL2 Ubuntu-24.04，可通过 `--distro` 指定其他发行版。构建在临时目录内完成，产物安装到 Linux 用户的 `~/.local/share/butterfly-solvers/carbonfly13/`，不需要先安装 UMCF。该库独立于常规构建和 `--check`。直接在 Linux 运行算例前，将此目录加入 `LD_LIBRARY_PATH`。Butterfly 的 WSL2 执行器会自动加载该路径。

该库提供平滑的湍流耗散率壁面函数和无室内 CO₂ 源算例的差值输运模块。`transient-robust` 仅使用其中的壁面函数，仍由 OF13 的 `multicomponentFluid` 求解。`steady-excess` 和 `transient-excess` 共用 `bfCarbonflySteady` 模块。后者仅允许显式开启 `cfUniformRecirculation` 的无源、无过滤闭式循环，写出器会检查送回风配对。适用条件见 [Carbonfly 使用说明](../butterfly-carbonfly/README.md#cli)与 [Wiki 建模与核验方法](../../wiki/Guide-Methodology.md)。

## 来源与许可

许可证：[GPL-3.0-or-later](LICENSE)，各源文件保留原版权与许可声明。上游来源为 OpenFOAM Foundation 与 ETH Zurich / Empa 的 Aytac Kubilay 等维护的 OpenFOAM-BuildingPhysics。

- `modules/urbanMicroclimate`：基于 Butterfly OF13 `fluid` 模块整理，2026-12-29 合并太阳得热、蒸散水汽与植被阻力方向修正。
- `modules/bfCarbonflySteady` 基于 OpenFOAM Foundation 13 的 `epsilonWallFunction` 和 `multicomponentFluid/thermophysicalPredictor.C`，保留原许可。2026-12-31 增加过渡区插值和稳态二元混合物差值输运。
- `bfUrbanHAM`：基于 [`urbanMicroclimateFoam` commit `5da4b3a`](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam/tree/5da4b3a5efce8e94cf5284a234bd83196ca3556e)。2026-12-29 移植至 OF13，调整了程序名、分布式表面搜索、网格查询、混合层、辐射边界与湍流模型接口。

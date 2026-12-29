# butterfly-solvers

这个包随 Butterfly-Next 提供 OpenFOAM Foundation 13 的 C++ 源码、wmake 配置和构建入口。安装 Python 包只复制源码和工具，不启动 WSL 或编译器。构建时使用包内文件，无需额外下载上游仓库。

| 入口 | 用途 |
| --- | --- |
| `foamRun -solver urbanMicroclimate` | 通过 `liburbanMicroclimate.so` 计算单空气域的流动、温湿度与地表源项 |
| `bfUrbanHAM` | 空气、多孔固体和植被域的热湿耦合求解 |
| `calcLAI` 和 `solarRayTracingGen` | 植被与辐射预处理 |

## 构建和检查

在仓库根目录按 [README](../../README.md) 安装 Python 依赖。Windows 侧使用 Python 3.12，WSL2 的 Ubuntu 24.04 中需准备 OpenFOAM Foundation 13、wmake、build-essential 与 Python 3。建议先确认登录 Shell 中 `echo "$WM_PROJECT_VERSION"` 输出 13。

```powershell
.\.venv\Scripts\python.exe -m butterfly_solvers --jobs 4
.\.venv\Scripts\python.exe -m butterfly_solvers --check
.\.venv\Scripts\python.exe -m butterfly umcf check-solver
```

默认发行版为 `Ubuntu-24.04`，可通过 `--distro` 指定。直接在已加载 OF13 的 Linux 中也可从仓库根目录执行 `python3 packages/butterfly-solvers/butterfly_solvers/build.py --jobs 4`。

默认安装在 WSL 的 `~/.local/share/butterfly-solvers/of13`。构建过程使用临时目录，通过动态库依赖和可执行文件检查后才安装。已有目录不会被覆盖。重新编译时通过 `--prefix /绝对路径` 指向新的 Linux 目录，避免空格和冒号。检查时也传入相同的 `--prefix`。在 Windows 调用 Butterfly 前将 `BUTTERFLY_SOLVERS_ROOT` 设置为此 WSL 路径，默认位置无需设置。

Butterfly 只在运行 OF13 的进程中配置库和程序路径。显式设置的 `BUTTERFLY_UMCF_LIBDIR` 或虚拟环境中的 `etc/butterfly/umcf-libdir` 仍优先指定单域模块。用 `butterfly umcf check-solver` 核对实际路径。直接运行 Linux 命令时可在当前 Shell 中启用默认安装。

```bash
root="$HOME/.local/share/butterfly-solvers/of13"
export PATH="$root/bin:$PATH"
export LD_LIBRARY_PATH="$root/lib:$LD_LIBRARY_PATH"
```

## 验证范围

`--check` 检查八个库与三个程序。测试源项方向和多区域模型还需实际求解。在仓库根目录执行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pytest -q packages/butterfly-umcf/tests/test_writer.py::test_umcf_source_directions_in_insulated_channel tests/test_native_workflows.py::test_coupled_ham_generated_case_live
```

以上测试覆盖源项相对方向、分区网格与输出字段。用于工程前应按工况单独验证收敛、守恒及网格敏感性。

## 来源和许可

本包采用 [GNU GPL v3 或更高版本](LICENSE)，保留各源文件原有的版权和许可声明。感谢 OpenFOAM Foundation、Aytac Kubilay 及 ETH Zurich / Empa 和 OpenFOAM-BuildingPhysics 的贡献者。

- `modules/urbanMicroclimate` 由 Butterfly 的 OF13 `fluid` 模块实现整理而来。2026-12-29 纳入本包时已合并对太阳得热、蒸散水汽和植被阻力方向的修正。
- `bfUrbanHAM` 基于 [urbanMicroclimateFoam 的固定版本 5da4b3a](https://github.com/OpenFOAM-BuildingPhysics/urbanMicroclimateFoam/tree/5da4b3a5efce8e94cf5284a234bd83196ca3556e)。2026-12-29 纳入本包的 OF13 移植更改了程序名、分布式表面搜索、网格查询、混合层、辐射边界和湍流模型接口。沿用上游的热湿模型和版权声明，移除了 OF13 不再编译的旧版分布式修复库。原始教程数据不包含在本包内。

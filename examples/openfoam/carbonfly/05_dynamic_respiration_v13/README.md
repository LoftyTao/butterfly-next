# OpenFOAM v13 Adaptation

This example is based on [Carbonfly](https://github.com/RWTH-E3D/carbonfly)'s original [Example 5: Dynamic Breathing](https://github.com/RWTH-E3D/carbonfly/tree/master/examples#example-05). It has been adapted from [OpenFOAM v10](https://doc.cfd.direct/openfoam/user-guide-v10/) to [OpenFOAM v13](https://doc.cfd.direct/openfoam/user-guide-v13/), with the solver changed to `multicomponentFluid`. The simulation can be run using the unified `foamRun` command, which was introduced in OpenFOAM v11.

This example directly reuses the same mesh generated in v10.
The `snappyHexMeshDict` has been updated to support v13. You may regenerate the mesh using `snappyHexMesh` if needed, though the final mesh may differ slightly.

To accommodate the solver change, the discretization scheme and some relaxation factors have been fine-tuned to improve convergence stability. All other physical models, such as radiation, remain unchanged.

Adaptation and testing were completed using Windows 10 with WSL2 (Ubuntu 26.04) and OpenFOAM v13. Please refer to OpenFOAM's [installation guide](https://openfoam.org/download/13-ubuntu/).

## How to Use

1. Open an Ubuntu 26.04 terminal window on Windows where OpenFOAM v13 is already installed. 

2. Use the `cd` command to navigate to the directory for this example (for example, `cd /mnt/c/Data/butterfly-next/examples/openfoam/carbonfly/05_dynamic_respiration_v13`), and 

3. then use the `foamRun` command to start the simulation.

4. Residuals can also be monitored using `foamMonitor` in a **new** Ubuntu terminal window (for example, `foamMonitor -l postProcessing/residuals/0/residuals.dat`).


### Residuals

![Residuals](./residuals.png)

---

# OpenFOAM v13 适配

本示例基于[Carbonfly](https://github.com/RWTH-E3D/carbonfly)的原始[示例 5：动态呼吸](https://github.com/RWTH-E3D/carbonfly/tree/master/examples#example-05)。该示例已从[OpenFOAM v10](https://doc.cfd.direct/openfoam/user-guide-v10/)适配至[OpenFOAM v13](https://doc.cfd.direct/openfoam/user-guide-v13/)，并将求解器更改为`multicomponentFluid`。该仿真可通过 OpenFOAM v11 中引入的统一命令`foamRun`运行。

本示例直接复用了在 v10 中生成的同一网格。`snappyHexMeshDict`已更新以支持 v13。如有需要，也可以重新调用`snappyHexMesh`生成网格，但最终网格可能会和原始案例略有不同。

为适应求解器的变更，已对离散化方案和部分松弛因子进行了微调，以提高收敛稳定性。所有其他物理模型（如辐射）均保持不变。

通过安装WSL2（Ubuntu 26.04）的Windows 10系统上，使用OpenFOAM v13完成的适配和测试。安装教程请参阅OpenFOAM的[安装指南](https://openfoam.org/download/13-ubuntu/)。

## 使用方法

1. 在已安装OpenFOAM v13的Windows系统上打开一个Ubuntu 26.04终端窗口；

2. 使用`cd`命令导航至本示例的目录（例如，`cd /mnt/c/Data/butterfly-next/examples/openfoam/carbonfly/05_dynamic_respiration_v13`），然后

3. 使用 `foamRun` 命令启动仿真；

4. 还可以在一个**新的**Ubuntu终端窗口中使用`foamMonitor`监控残差（例如，`foamMonitor -l postProcessing/residuals/0/residuals.dat`）。

### 残差

![Residuals](./residuals.png)
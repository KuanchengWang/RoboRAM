# Simulator setup

Choose one suite and start at the root of the RoboRAM checkout. The installers use **Linux x86-64, Python 3.11 with venv, Git and Bash**. Set `PYTHON=/path/to/python3.11` if your default `python3` is a different version. Each script creates a private virtual environment, checks out the [pinned simulator revision](../roboram_benchmark/requirements/revisions.json), installs the evaluator, runs `pip check` and runs `doctor`. You do not need administrator access or a model checkpoint.

On the tested Python 3.11 system the installation directories used **11 GiB for RMBench-Δ** and **2.1 GiB for RoboMemArena-Δ**. Allow extra space for download caches, temporary CUDA build files and evaluation output. Use `--prefix` to put the installation on a larger disk.

For each suite use a fresh shell. On a managed server use the GPU allocation provided by your scheduler for rendering. A successful `doctor` checks files and installed packages. The `smoke` command also creates a scene and exercises rendering and action execution.

## RoboMemArena-Δ

The [Arena installer](install_robomemarena.sh) fetches the upstream [RoboMemArena](https://github.com/OpenHelix-Team/RoboMemArena) repository including its LIBERO fork, task descriptions and assets. It installs [MuJoCo and robosuite dependencies](../roboram_benchmark/requirements/robomemarena-delta.txt). Rendering uses EGL, which needs a working system driver.

```bash
bash setup/install_robomemarena.sh
source .simulators/robomemarena-delta/activate
roboram-benchmark doctor robomemarena-delta
roboram-benchmark smoke robomemarena-delta --task 13 \
    --policy roboram_benchmark.examples:Reach
```

The activation script sets `RMA_ROOT`, `MUJOCO_GL` and `PYOPENGL_PLATFORM`. The evaluator supplies a temporary LIBERO configuration. If another LIBERO installation is loaded, start a new shell without unrelated directories in `PYTHONPATH`.

## RMBench-Δ

The [RMBench installer](install_rmbench.sh) builds CUDA extensions. Use a CUDA 12.8 toolkit with `nvcc`, a compatible NVIDIA driver, Vulkan, OptiX support and C/C++ compilers. Allow space for the toolkit dependencies, the pip cache and simulator assets. The tested Python environment uses [PyTorch 2.8, SAPIEN 3.0.0b1 and mplib 0.2.1](../roboram_benchmark/requirements/rmbench-delta.txt). The cuRobo build defaults to two jobs. Set `MAX_JOBS` to tune parallelism. Without a visible GPU at build time, set `TORCH_CUDA_ARCH_LIST` for the deployment GPU, for example `12.0` for the tested Blackwell card.

```bash
bash setup/install_rmbench.sh
source .simulators/rmbench-delta/activate
roboram-benchmark doctor rmbench-delta
LD_PRELOAD="$RMB_SYNC" roboram-benchmark smoke rmbench-delta \
    --task put_back_block --condition forward --steps 48 \
    --policy roboram_benchmark.examples:WristSweep
```

The script downloads [RMBench](https://github.com/RoboTwin-Platform/RMBench), [cuRobo 0.7.8](https://github.com/NVlabs/curobo/tree/v0.7.8), the ALOHA embodiment and the shared [object assets](https://huggingface.co/datasets/TianxingChen/RMBench/tree/5d8ff21038fba32ea549e9eee8497aaba9aab5cf). To use an existing asset download, pass `--assets /path/to/assets` to the installer. It copies the required folders before generating the absolute robot paths.

The [simulator patch](rmbench.patch) selects OptiX denoising, disables cuRobo CUDA graph capture and turns off evaluation video recording. The [installer](install.py) applies the reference SRDF, planner and Warp compatibility edits only inside the new environment. The RGB-only evaluator does not call the optional point-cloud sampler. Upstream may print `missing pytorch3d` during import.

Activation sets `RMB_ROOT` and `RMB_SYNC`. Scope `LD_PRELOAD="$RMB_SYNC"` to RMBench rendering commands. The [synchronization library](queue_sync.c) waits after queue submissions to prevent intermittent renderer stalls. Look for `QUEUE_SYNC: timeline submission barrier enabled` in the first rendering log. Verify that Vulkan and CUDA use the assigned GPU on a shared machine.

## Troubleshooting

- If `doctor` reports missing packages, check the Python path it prints. It should point inside the selected suite's `venv`. Source the suite's `activate` file and rerun `doctor`.
- If `doctor` passes but `smoke` fails, check graphics access in the same shell or job. The scripts install Python dependencies, leaving system graphics libraries and drivers to the host. In our Apptainer tests we exposed the NVIDIA driver and the system GLVND libraries to the container. An unavailable `libGL.so.1` can prevent OpenCV from importing even in headless mode.
- If the CUDA build runs out of memory, retry with `MAX_JOBS=1 bash setup/install_rmbench.sh` and the same prefix.

## Storage and updates

- To put a suite on another disk, pass `--prefix /path/to/dedicated-directory`. Source the `activate` file printed at the end. Use a different directory per suite.
- Retry an interrupted installation with the same command. The installer checks the revision before reusing its checkout. If you move an environment, use a new prefix because virtual environment scripts and robot configurations contain absolute paths.
- The scripts install a snapshot of the evaluator. To update the evaluator alone, activate the simulator environment and run `python -m pip install --upgrade .` from the RoboRAM root.
- For an existing installation, set `RMB_ROOT` or `RMA_ROOT` to the relevant checkout. Use `roboram-benchmark doctor <suite> --root /path/to/checkout` to inspect it without changing any files. The RMBench library can be rebuilt with `bash setup/build_sync.sh /path/to/libqueue_sync.so` in the target environment. Set `RMB_SYNC` to that path.

Continue to [evaluate your policy](../README.md#evaluate-your-policy).

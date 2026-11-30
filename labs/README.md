# GPU 实验

这些脚本把课里的原理放到真实的 GPU 上去验证。每个实验都分三步：**先预测**（用课里的公式算出应该是多少），**再测量**，**最后解释**两者的差距。差距本身就是要学的东西。

| 脚本 | 单元 | 问题 | 时间 |
|---|---|---|---|
| `l0_timing.py` | 0.2、3.6 | 为什么不同步就计时会量出一个假数字？满载时频率和功耗怎么变？启动开销有多大，CUDA Graph 省掉了什么？数据在不在 L2 里，带宽差多少？ | 约 2 分钟 |
| `l1_sdpa.py` | 4.4 | `scaled_dot_product_attention` 的几个后端，速度、显存和误差差多少？差距怎样随序列长度变化？每个后端实际跑了哪些 kernel？ | 几分钟 |

## 怎么跑

只需要装了 CUDA 版 PyTorch（2.5 或更新）。在这个目录里运行：

```bash
CUDA_VISIBLE_DEVICES=0 python3 l0_timing.py
CUDA_VISIBLE_DEVICES=0 python3 l1_sdpa.py
```

- 用一张**空闲**的卡。别的任务在同一张卡上跑，数字就不准了。
- 认识的 GPU（H100 SXM、H100 PCIe、B200、B300）会自动用 NVIDIA 公布的峰值来算预测值。别的 GPU 用 `--peak-tflops`（BF16 稠密）和 `--peak-tbs`（显存带宽）给出峰值。
- `--smoke` 用很小的尺寸，只检查脚本能不能跑；没有 GPU 时也会自动这样做，这时的数字没有意义。

L1 还可以：

```bash
# 看一个后端实际跑了哪些 kernel、各花多少时间（加 --causal 看因果注意力）
CUDA_VISIBLE_DEVICES=0 python3 l1_sdpa.py --profile cudnn --seq 8192
CUDA_VISIBLE_DEVICES=0 python3 l1_sdpa.py --profile flash --seq 8192
CUDA_VISIBLE_DEVICES=0 python3 l1_sdpa.py --profile math.bf16 --seq 8192

# 装了 FlashAttention-4，就会多测一行 flash·FA4（目前是预发布版）
pip install flash-attn-4          # CUDA 13 用 pip install "flash-attn-4[cu13]"
```

## 结果怎么发回来

把终端输出整段贴回来，或者发回脚本写出的 `l0_timing-<GPU>.json`、`l1_sdpa-<GPU>.json`。

输出里只有 GPU 型号、数量、频率、功耗、驱动、CUDA、cuDNN 和 PyTorch 的版本，没有主机名、用户名、IP 和路径（`tests/test_labs.py` 检查这一点）。发回之前还是请扫一眼。写进课程的数字只标硬件型号和软件版本。

## 已有的结果

`results/` 里按 GPU 型号存着跑过的输出，文件名带脚本的版本。

- **B300，第一版（2026-11-30）。** 大部分预测对了，有三处错了：
  - L0 的 L2 一节测法有问题。小尺寸时 GPU 在计时区间里等 CPU 发令，L2 的效果被盖住了。第二版改成用 CUDA Graph 连着跑。
  - L1 速度差距的解释错了一半。math·bf16 比 efficient 还快，所以差距主要在 kernel 能不能用好 Blackwell 的 Tensor Core，而不是读写 N×N 矩阵。
  - L1 误差的预测只对了一点。误差主要来自最后把输出舍入成 BF16，math 在内部用 FP32 只小一点点。
- **B300，第二版（2026-11-30）。** 找到了矩阵乘法只到峰值 69% 的原因，也测到了 L2 的效果，又冒出一个新问题：
  - 持续满载不到半秒，功耗就顶到 1100 W 的上限，SM 频率从 1980 MHz 降到约 1200 MHz（最高 2032 MHz）。满载时每次 0.79 ms，约 1390 TFLOPS；短时间测是 0.615 ms。
  - 按满载时每 MHz 的算力换算到 2032 MHz 是 2340 TFLOPS，比官方峰值还高，所以官方峰值不是按最高频率算的。第二版脚本按最高频率折算，打出了 104%，第三版已改。
  - L2：32 MiB 时，数据在 L2 里的复制带宽是 10.0 TB/s，先清缓存是 4.7 TB/s；多出来的数据按约 13.6 TB/s 走。到 48 MiB 就留不住了：源和目标一共 96 MiB，还不到标称的 126 MiB。
  - 1 GiB 连续复制只有 3.05 TB/s（第一版单次复制是 6.4 TB/s），怀疑也是功耗上限；第三版记下每个尺寸的频率和功耗来验证。
  - L1 和第一版几乎一样，结果可以重复。

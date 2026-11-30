"""L1 · 注意力的四种实现（单元 4.4），第三版

PyTorch 的 scaled_dot_product_attention 背后有四个后端：
  MATH                 按公式一步步算，把 N×N 的注意力矩阵整个存下来；BF16 输入默认先转成 FP32 再算
  EFFICIENT_ATTENTION  来自 xFormers 的 memory-efficient attention
  FLASH_ATTENTION      PyTorch 自带的 FlashAttention-2
  CUDNN_ATTENTION      cuDNN 的融合注意力
后三个都不存 N×N 的矩阵。这个实验让同一组输入分别走四个后端，比较速度、显存和数值误差，看差距怎样随序列长度 N 变化。
另外加一行 math·bf16：打开 allow_fp16_bf16_reduction_math_sdp，让 MATH 直接用 BF16 算，单独看换成 FP32 的代价。

PyTorch 2.10 起，FLASH_ATTENTION 后端可以换成 FlashAttention-3（只支持 H100 这一代）或 FlashAttention-4
（Hopper 和 Blackwell）。装了对应的包（FA4：pip install flash-attn-4），就会多测一行 flash·FA3 或 flash·FA4。

跑法：python3 l1_sdpa.py（几分钟；序列长度可以用 --seq 改）。显存不够的组合会标出来，不会中断。
看一个后端实际跑了哪些 kernel、各花多少时间：python3 l1_sdpa.py --profile cudnn --seq 8192（加 --causal 看因果）。
"""

import argparse
import contextlib

import torch
import torch.nn.attention as attention
import torch.nn.functional as F
from torch.nn.attention import SDPBackend, sdpa_kernel

from common import add_peak_args, describe, gpu_times, header, median, pad, peaks, rpad, save

# (name, backend, let MATH reduce in BF16 instead of converting to FP32 first, flash implementation to switch to)
VARIANTS = [('math', SDPBackend.MATH, False, None), ('math·bf16', SDPBackend.MATH, True, None),
            ('efficient', SDPBackend.EFFICIENT_ATTENTION, False, None), ('flash', SDPBackend.FLASH_ATTENTION, False, None),
            ('cudnn', SDPBackend.CUDNN_ATTENTION, False, None)]
SHORT = {backend: name for name, backend, low, impl in VARIANTS if not low and not impl}
FLAG = hasattr(torch.backends.cuda, 'allow_fp16_bf16_reduction_math_sdp')     # PyTorch 2.5 and later
INSTALL = {'FA4': 'pip install flash-attn-4', 'FA3': '从 FlashAttention 仓库的 hopper 目录编译安装'}


def flash_impls():
    """{'FA3' / 'FA4': None if it can be switched to here, else why not}."""
    if not torch.cuda.is_available() or not hasattr(attention, 'list_flash_attention_impls'):
        return {}
    found = {}
    major = torch.cuda.get_device_capability(0)[0]
    for impl in attention.list_flash_attention_impls():
        if impl == 'FA3' and major != 9:
            found[impl] = '只支持 H100 这一代（compute capability 9），这块 GPU 用不了'
            continue
        if impl == 'FA4' and major not in (9, 10):
            found[impl] = '只支持 Hopper 和 Blackwell 的数据中心卡（compute capability 9 和 10），这块 GPU 用不了'
            continue
        try:
            attention.activate_flash_attention_impl(impl)
            found[impl] = None
        except Exception as e:                                       # noqa: BLE001
            found[impl] = f'没装（{INSTALL.get(impl, impl)}）' if isinstance(e, ImportError) else f'用不了：{e}'
        finally:
            attention.restore_flash_attention_impl(_raise_warn=False)
    return found


@contextlib.contextmanager
def chosen(backend, low, impl):
    """Inside: every scaled_dot_product_attention goes to this backend (and flash implementation)."""
    allowed = torch.backends.cuda.fp16_bf16_reduction_math_sdp_allowed() if FLAG else False
    try:
        if FLAG:
            torch.backends.cuda.allow_fp16_bf16_reduction_math_sdp(low)
        if impl:
            attention.activate_flash_attention_impl(impl)
        with sdpa_kernel([backend]):
            yield
    finally:
        if impl:
            attention.restore_flash_attention_impl(_raise_warn=False)
        if FLAG:
            torch.backends.cuda.allow_fp16_bf16_reduction_math_sdp(allowed)


def attention_flops(b, h, n, d, causal):
    """Forward and backward FLOPs, counted as in the FlashAttention-2 paper.

    Forward is two matmuls of 2·n²·d each per head (QKᵀ and PV): 4·b·h·n²·d. Backward is 2.5 times that
    (five such matmuls; the recomputation of QKᵀ that Flash does is not counted). Causal attention needs half.
    """
    forward = 4 * b * h * n * n * d / (2 if causal else 1)
    return forward, 2.5 * forward


def default_choice(q, k, v, causal):
    """The backend PyTorch picks when none is forced (a private function: None if this version lacks it)."""
    try:
        return SHORT.get(SDPBackend(torch._fused_sdp_choice(q, k, v, is_causal=causal)), '?')
    except Exception:                                       # noqa: BLE001
        return None


def inputs(b, h, n, d, dev, dtype):
    torch.manual_seed(0)
    q, k, v = (torch.randn(b, h, n, d, device=dev, dtype=dtype, requires_grad=True) for _ in range(3))
    return q, k, v, torch.randn(b, h, n, d, device=dev, dtype=dtype)


def steps(q, k, v, dout, causal):
    def forward():
        return F.scaled_dot_product_attention(q, k, v, is_causal=causal)

    def both():
        return torch.autograd.grad(forward(), (q, k, v), dout)
    return forward, both


def run(variant, q, k, v, dout, causal, reference):
    """Times, peak memory and error of one variant, or the reason it could not run."""
    _, backend, low, impl = variant
    forward, both = steps(q, k, v, dout, causal)
    cuda = q.is_cuda
    try:
        with chosen(backend, low, impl):
            out = forward()
            error = (out.float() - reference).abs().max().item() if reference is not None else None
            del out
            if cuda:
                torch.cuda.synchronize()
                torch.cuda.empty_cache()
                torch.cuda.reset_peak_memory_stats()
                base = torch.cuda.memory_allocated()
            both()
            peak = (torch.cuda.max_memory_allocated() - base) / 2**30 if cuda else None
            fwd = median(gpu_times(forward, warmup=3, iters=10))
            fb = median(gpu_times(both, warmup=3, iters=10))
        return {'forward_ms': fwd, 'both_ms': fb, 'peak_gib': peak, 'error': error}
    except torch.OutOfMemoryError:
        return {'skip': '显存不够'}
    except RuntimeError as e:
        text = str(e).lower()
        return {'skip': '显存不够' if 'out of memory' in text else '这个后端不支持这组输入'}
    finally:
        if cuda:
            torch.cuda.empty_cache()


def profile(variant, n, b, h, d, dev, dtype, causal):
    """Which kernels one forward and backward pass runs, and how long each takes."""
    from torch.profiler import ProfilerActivity
    name, backend, low, impl = variant
    q, k, v, dout = inputs(b, h, n, d, dev, dtype)
    _, both = steps(q, k, v, dout, causal)
    cuda = q.is_cuda
    header(f'{name}，N = {n}，{"因果" if causal else "非因果"}：正向加反向 3 次，按 GPU 时间排序')
    with chosen(backend, low, impl):
        for _ in range(3):
            both()
        torch.cuda.synchronize() if cuda else None
        with torch.profiler.profile(activities=[ProfilerActivity.CPU] + ([ProfilerActivity.CUDA] if cuda else [])) as prof:
            for _ in range(3):
                both()
            torch.cuda.synchronize() if cuda else None
    table = prof.key_averages()
    for key in (('device_time_total', 'cuda_time_total') if cuda else ('cpu_time_total',)):
        try:
            print(table.table(sort_by=key, row_limit=15, max_name_column_width=90))
            return
        except (AttributeError, KeyError):
            continue


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--seq', type=int, nargs='+', help='序列长度（默认 1024 到 32768）')
    parser.add_argument('--batch', type=int, default=2)
    parser.add_argument('--heads', type=int, default=16)
    parser.add_argument('--dim', type=int, default=128, help='每个头的维度')
    parser.add_argument('--profile', metavar='后端', help='只看这一个后端跑了哪些 kernel：math、math·bf16、efficient、flash、cudnn、flash·FA4……')
    parser.add_argument('--causal', action='store_true', help='和 --profile 一起用：看因果注意力')
    add_peak_args(parser)
    args = parser.parse_args()
    cuda = torch.cuda.is_available()
    small = args.smoke or not cuda
    dev, dtype = ('cuda', torch.bfloat16) if cuda else ('cpu', torch.float32)
    seqs = args.seq or ([128, 256] if small else [1024, 2048, 4096, 8192, 16384, 32768])
    b, h, d = (1, 2, 64) if small else (args.batch, args.heads, args.dim)
    tf, _ = peaks(args)
    print(describe())
    impls = flash_impls()
    variants = list(VARIANTS) + [(f'flash·{impl}', SDPBackend.FLASH_ATTENTION, False, impl) for impl, why in impls.items() if why is None]
    for impl, why in impls.items():
        print(f'{impl}：' + ('装了，多测一行 flash·' + impl if why is None else why))

    if args.profile:
        variant = next((v for v in variants if v[0] == args.profile.replace('.', '·')), None)
        if variant is None:
            raise SystemExit(f'没有叫 {args.profile} 的后端；可选：{"、".join(v[0] for v in variants)}')
        profile(variant, (args.seq or [128 if small else 8192])[0], b, h, d, dev, dtype, args.causal)
        return

    print(f'输入：batch {b}，{h} 个头，每头 {d} 维，{str(dtype).replace("torch.", "")}；误差是和 FP32 按公式算的结果比，取最大绝对误差')
    record = {'version': 3, 'batch': b, 'heads': h, 'dim': d, 'flash_impls': impls, 'runs': []}
    for causal in (False, True):
        header(f'{"因果（causal）" if causal else "非因果"}注意力')
        print(f'{"N":>6} ' + pad('后端', 11) + ''.join(rpad(t, w) for t, w in
              (('正向', 9), ('正向+反向', 11), ('TFLOPS', 8), ('占峰值', 7), ('峰值显存', 10), ('误差', 9))))
        for n in seqs:
            q, k, v, dout = inputs(b, h, n, d, dev, dtype)
            reference = None
            if n <= 4096:                                    # the FP32 reference stores n² floats per head: keep it small
                with sdpa_kernel([SDPBackend.MATH]):
                    reference = F.scaled_dot_product_attention(q.detach().float(), k.detach().float(), v.detach().float(),
                                                               is_causal=causal)
            matrix = b * h * n * n * 4 / 2**30               # MATH converts to FP32 first: 4 bytes an element
            fwd_flops, bwd_flops = attention_flops(b, h, n, d, causal)
            choice = default_choice(q, k, v, causal)
            print(f'{n:>6}  预测：MATH 每存一份 N×N 的 FP32 矩阵要 {matrix:.2f} GiB，其余后端不存它'
                  + (f'；不指定后端时 PyTorch 选 {choice}' if choice else ''))
            for variant in variants:
                name, _, low, _ = variant
                if low and (dtype == torch.float32 or not FLAG):
                    continue                                 # FP32 inputs have nothing to convert; old PyTorch has no switch
                r = run(variant, q, k, v, dout, causal, reference)
                record['runs'].append({'causal': causal, 'n': n, 'backend': name, 'default': choice, **r})
                if 'skip' in r:
                    print(f'{"":>6} {pad(name, 11)}  {r["skip"]}')
                    continue
                achieved = (fwd_flops + bwd_flops) / r['both_ms'] / 1e9
                print(f'{"":>6} {pad(name, 11)}{r["forward_ms"]:>7.2f}ms{r["both_ms"]:>9.2f}ms{achieved:>8.0f}'
                      + (f'{achieved / tf:>7.0%}' if tf else f'{"":>7}')
                      + (f'{r["peak_gib"]:>7.2f}GiB' if r['peak_gib'] is not None else f'{"":>10}')
                      + (f'{r["error"]:>9.1e}' if r['error'] is not None else ''))
            del q, k, v, dout, reference

    print('\n看什么：')
    print('  1. 显存：math 的峰值显存随 N² 增长（N 翻倍约翻四倍），融合后端随 N 线性增长。从哪个 N 开始 math 装不下？')
    print('  2. 速度：math 比 math·bf16 慢的部分，是换成 FP32 的代价（FP32 矩阵乘法默认不用 Tensor Core）。'
          '融合后端之间差多少，主要看 kernel 能不能用好这一代 GPU 的 Tensor Core。用 --profile 看每个后端实际跑了哪些 kernel。')
    print('  3. 谁最快？不指定后端时 PyTorch 选的是不是最快的？装了 FA4 的话，flash·FA4 和 flash、cudnn 比怎样？')
    print('  4. 误差：融合后端都是精确算法，不是近似。误差主要来自最后把输出舍入成 BF16，所以 math 在内部用 FP32 也只小一点点。'
          '因果时最前面几行只对少数位置求平均，输出最大，误差也最大：2 到 4 之间，BF16 的舍入误差最大是 2⁻⁷ ≈ 0.0078。')
    print('  5. N 很小时，时间几乎不随 N 变：碰到的是固定开销（CPU 发令、autograd），不是 GPU 的算力。')
    save('l1_sdpa', record)


if __name__ == '__main__':
    main()

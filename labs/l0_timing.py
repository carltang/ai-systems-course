"""L0 · 计时方法（单元 0.2、3.6），第四版

GPU 是异步的：Python 发出一个 kernel 就返回，GPU 在后面排队执行。所以“在 Python 里掐表”很容易量到一个假数字。
这个实验用同一个矩阵乘法比较几种计时方法，再看持续满载时频率怎么变、启动开销有多大、CUDA Graph 省掉了什么、L2 缓存怎样影响读数。

每一节先打印预测，再打印测量值。跑法：python3 l0_timing.py（大约一分钟）。

第二版：第 2 节是新的，记录满载时的频率和功耗；第 3 节每种方法量 5 次取中位数；第 5 节（L2）换了测法。
第一版在小尺寸时 GPU 大部分时间在等 CPU 发令，L2 的效果被盖住了；第二版把 20 次复制录成一个 CUDA Graph 一次发出，
GPU 连着跑；清缓存也改成只读不写。
第三版：第 2 节不再假定官方峰值按最高频率算（B300 上这样算出了 104%）；第 5 节记下每个尺寸测量时的频率和功耗，
改用“比上一行多出的数据按多少 TB/s 走”代替整体拟合（一个异常点就能把拟合带歪），并在最后单独测一次短时突发。
第四版：B300 上 1 GiB 的复制录成 CUDA Graph 只有 3 TB/s，单独发是 6.4 TB/s，而频率和功耗都没变；第 6 节把
“直接发”和“录成 CUDA Graph”、copy_ 和一个普通的 kernel（乘以 1）两两比较，找出是哪一个造成的。
第 3 节删掉了“单次调用比连续调用快”的说法：第三版里单次调用反而更慢，两者的差别并不稳定。
"""

import argparse
import time

import torch

from common import (L2Flush, Sampler, add_peak_args, describe, gpu_state, gpu_times, graph_of, header,
                    median, pad, peaks, save, spread, sync)


def wall(fn, *, sync_after, repeat=5):
    """Median milliseconds, by the wall clock, of `repeat` single calls of fn (synchronising first and, if asked, after)."""
    out = []
    for _ in range(repeat):
        sync()
        t = time.perf_counter()
        fn()
        if sync_after:
            sync()
        out.append((time.perf_counter() - t) * 1e3)
        sync()
    return median(out)


def timeline(fn, seconds, per):
    """[(start ms, ms per call)] for chunks of `per` calls of fn, run back to back for about `seconds`, timed on the GPU."""
    one = median(gpu_times(fn, warmup=3, iters=10))
    chunks = max(8, int(seconds * 1e3 / (one * per)))
    if not torch.cuda.is_available():
        out, t0 = [], time.perf_counter()
        for _ in range(chunks):
            t = time.perf_counter()
            for _ in range(per):
                fn()
            out.append(((t - t0) * 1e3, (time.perf_counter() - t) * 1e3 / per))
        return out
    marks = [torch.cuda.Event(enable_timing=True) for _ in range(chunks + 1)]
    marks[0].record()
    for c in range(chunks):
        for _ in range(per):
            fn()
        marks[c + 1].record()
    torch.cuda.synchronize()
    return [(marks[0].elapsed_time(marks[c]), marks[c].elapsed_time(marks[c + 1]) / per) for c in range(chunks)]


def reasons(states):
    found = sorted({r for s in states for r in s['reasons'] if r != '空闲'})
    return '、'.join(found) if found else '没有'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_peak_args(parser)
    parser.add_argument('--seconds', type=float, default=4, help='第 2 节持续满载多少秒')
    args = parser.parse_args()
    cuda = torch.cuda.is_available()
    small = args.smoke or not cuda
    dev, dtype = ('cuda', torch.bfloat16) if cuda else ('cpu', torch.float32)
    n = 256 if small else 8192
    tf, bw = peaks(args)
    record = {'version': 4, 'n': n}
    print(describe())

    a = torch.randn(n, n, device=dev, dtype=dtype)
    b = torch.randn(n, n, device=dev, dtype=dtype)
    matmul = lambda: a @ b                                   # noqa: E731
    flops = 2 * n ** 3
    tflops = lambda ms: flops / ms / 1e9                     # noqa: E731

    header(f'1 · 第一次调用和之后的调用：{n}×{n} 的 {"BF16" if cuda else "FP32"} 矩阵乘法')
    if tf:
        print(f'预测：2n³ = {flops / 1e12:.2f} TFLOP，按峰值 {tf} TFLOPS 至少要 {flops / tf / 1e9:.3f} ms')
    sync()
    t = time.perf_counter()
    matmul()
    sync()
    first = (time.perf_counter() - t) * 1e3
    times = gpu_times(matmul, warmup=10, iters=100)
    lo, hi = spread(times)
    steady = median(times)
    print(f'{pad("第一次调用（墙钟，前后同步）", 36)}{first:9.3f} ms')
    print(f'{pad("之后 100 次的中位数（CUDA event）", 36)}{steady:9.3f} ms   10%–90%：{lo:.3f}–{hi:.3f} ms')
    print(f'{pad("实际达到", 36)}{tflops(steady):9.1f} TFLOPS' + (f'，峰值的 {tflops(steady) / tf:.0%}' if tf else ''))
    print('看什么：第一次调用比之后慢多少？那一部分时间花在初始化和挑选算法上，不属于矩阵乘法本身，所以要先预热。')
    record['matmul'] = {'first_ms': first, 'median_ms': steady, 'p10_ms': lo, 'p90_ms': hi, 'tflops': tflops(steady)}

    header(f'2 · 持续满载 {args.seconds:g} 秒：频率、功耗和速度')
    if not small:
        time.sleep(3)                                        # let the GPU go idle first, so "before" means idle
    idle = gpu_state()
    print('预测：官方峰值按最高频率算。满载时如果碰到功耗或温度上限，频率会降下来，算力大致按频率的比例下降。')
    if idle:
        print(f'开始前：SM {idle["sm"] or 0:.0f} MHz（最高 {idle["sm_max"] or 0:.0f} MHz），功耗 {idle["power"] or 0:.0f} W'
              f'（上限 {idle["limit"] or 0:.0f} W），{idle["temp"] or 0:.0f} °C')
    with Sampler() as sampler:
        line = timeline(matmul, 0.2 if small else args.seconds, 5 if small else 50)
    loads = [s for _, s in sampler.samples]
    bins = max(1, min(8, len(line) // 2))
    size = len(line) / bins
    print(f'{pad("时间", 10)}{pad("每次", 12)}{pad("TFLOPS", 10)}SM 频率')
    rows = []
    for k in range(bins):
        part = line[int(k * size):int((k + 1) * size)]
        start, end = part[0][0], part[-1][0]
        ms = median([m for _, m in part])
        clocks = [s['sm'] for t, s in sampler.samples if start / 1e3 <= t <= end / 1e3 + 0.2 and s['sm']]
        clock = median(clocks) if clocks else None
        rows.append({'start_ms': start, 'ms': ms, 'sm_mhz': clock})
        print(f'{start / 1e3:>5.1f} s   {ms:>7.3f} ms  {tflops(ms):>7.0f}    ' + (f'{clock:.0f} MHz' if clock else '—'))
    record['sustained'] = {'rows': rows, 'idle': idle, 'samples': [dict(st, t=round(t, 3)) for t, st in sampler.samples]}
    if loads and idle and idle['sm_max']:
        sm = median([s['sm'] for s in loads if s['sm']])
        power = [s['power'] for s in loads if s['power']] or [0]
        print(f'满载时：SM 频率中位数 {sm:.0f} MHz，是最高频率的 {sm / idle["sm_max"]:.0%}；'
              f'功耗最高 {max(power):.0f} W（上限 {idle["limit"] or 0:.0f} W）；温度最高 {max(s["temp"] or 0 for s in loads):.0f} °C；'
              f'限制频率的原因：{reasons(loads)}')
        ms = median([m for _, m in line])
        per_mhz = tflops(ms) / sm
        print(f'满载时每 MHz 得到 {per_mhz:.3f} TFLOPS；假定算力和频率成正比，换算到最高频率 {idle["sm_max"]:.0f} MHz '
              f'是 {per_mhz * idle["sm_max"]:.0f} TFLOPS' + (f'（官方峰值 {tf}）；按这个效率，要达到官方峰值需要约 {tf / per_mhz:.0f} MHz' if tf else ''))
        record['sustained']['tflops_per_mhz'] = per_mhz
    else:
        print('没有读到 nvidia-smi 的数据，记不了频率。')
    print('看什么：后面的批次是不是比前面慢？慢下来的时候，频率是不是也降了，原因是不是“功耗上限”？'
          '换算到最高频率的算力如果超过官方峰值，说明官方峰值不是按最高频率算的。'
          '（nvidia-smi 的功耗是过去 1 秒的平均值，会比频率的变化慢一拍。）')

    header('3 · 同一个矩阵乘法，五种计时方法（每种量 5 次，取中位数）')
    k = 20

    def loop():
        for _ in range(k):
            a @ b
    rows = [
        ('墙钟，一次调用，不同步', wall(matmul, sync_after=False), '只量到 Python 把 kernel 交出去的时间'),
        ('墙钟，一次调用，之后同步', wall(matmul, sync_after=True), '多出的一点是交出 kernel 和同步的时间'),
        (f'墙钟，循环 {k} 次，不同步，÷{k}', wall(loop, sync_after=False) / k, '同上，循环也救不了'),
        (f'墙钟，循环 {k} 次，最后同步，÷{k}', wall(loop, sync_after=True) / k, '量吞吐的正确做法之一'),
        ('CUDA event，中位数', median(gpu_times(matmul, warmup=5, iters=100)), '在 GPU 的时间线上量；GPU 忙的时候不受 Python 影响'),
    ]
    if tf:
        print(f'预测：真实时间不少于 {flops / tf / 1e9:.3f} ms；凡是远小于它的读数都是假的')
    for name, ms, note in rows:
        print(f'{pad(name, 36)}{ms:9.3f} ms   {note}')
    record['methods_ms'] = {name: ms for name, ms, _ in rows}
    print('看什么：前两行比真实时间小几十倍，是假的；后三行量的都是真实时间，彼此差几个百分点是正常的波动。'
          '这一节紧接在第 2 节的满载之后，GPU 已经降频，所以后三行比第 1 节慢。')

    header('4 · 启动开销：一个几乎不做事的 kernel')
    tiny = torch.zeros(1, device=dev)
    reps = 1000

    def adds():
        for _ in range(reps):
            tiny.add_(1)
    print('预测：一个元素加 1 几乎不花 GPU 时间；每次调用的时间主要是 CPU 发出 kernel 的开销，量级是几微秒')
    adds()                                                   # warm up: the first calls pay for setting things up
    sync()
    t = time.perf_counter()
    adds()
    cpu_us = (time.perf_counter() - t) * 1e6 / reps
    sync()
    eager_us = median(gpu_times(adds, warmup=2, iters=10)) * 1e3 / reps
    print(f'{pad("CPU 发出一次调用", 36)}{cpu_us:8.2f} µs')
    print(f'{pad("GPU 时间线上每次调用", 36)}{eager_us:8.2f} µs   （GPU 在等 CPU，时间线上大部分是空的）')
    record['launch'] = {'cpu_us': cpu_us, 'eager_us': eager_us}
    if cuda:
        graph = graph_of(adds)
        graph_us = median(gpu_times(graph.replay, warmup=2, iters=10)) * 1e3 / reps
        print(f'{pad(f"同样 {reps} 次，录成一个 CUDA Graph", 36)}{graph_us:8.2f} µs   （一次发出整张图，CPU 不再是瓶颈）')
        record['launch']['graph_us'] = graph_us
        del graph
    print('看什么：前两行接近，说明这时的瓶颈是 CPU 而不是 GPU。这就是 3.6 讲的“等发令”，也是 CUDA Graph 要解决的问题。')

    header('5 · L2 缓存：复制一个张量，数据在不在缓存里')
    l2 = getattr(torch.cuda.get_device_properties(0), 'L2_cache_size', 0) if cuda else 0
    reps = 20
    print(f'测法：把 {reps} 次复制录成一个 CUDA Graph 一次发出，GPU 连着跑，计时里没有等 CPU 的时间。'
          '“先清 L2”是每次复制前读一遍两倍于 L2 的数据，再减去单独清缓存的时间。')
    if bw:
        print(f'预测：复制要读一遍、写一遍，带宽 = 2 × 大小 ÷ 时间，显存带宽上限是 {bw} TB/s。源和目标加起来装得进 L2'
              f'（{l2 / 2**20:.0f} MiB）时，“数据在 L2 里”一列可能超过这个上限；装不进时两列应该接近。')
    flush = L2Flush()
    sizes = [2**20, 2**22] if small else [s * 2**20 for s in (4, 8, 16, 32, 48, 64, 256, 1024)]
    print(f'{pad("张量大小", 12)}{pad("数据在 L2 里", 18)}{pad("先清 L2", 24)}测量时的 SM 频率、功耗')
    record['copy'] = []
    for size in sizes:
        x = torch.ones(size // 4, device=dev)
        y = torch.empty_like(x)
        copy = lambda: y.copy_(x)                           # noqa: E731
        with Sampler(every=0.1) as sampler:
            if cuda:
                graphs = graph_of(copy, times=reps), graph_of(flush, copy, times=reps), graph_of(flush, times=reps)
                warm_ms, both_ms, flush_ms = (median(gpu_times(g.replay, warmup=3, iters=30)) for g in graphs)
                warm, cold = warm_ms / reps, (both_ms - flush_ms) / reps
                del graphs
            else:
                warm = median(gpu_times(copy, warmup=5, iters=30))
                cold = median(gpu_times(copy, warmup=5, iters=30, before=flush))
        states = [st for _, st in sampler.samples]
        sm = median([st['sm'] for st in states if st['sm']]) if any(st['sm'] for st in states) else None
        watts = max((st['power'] or 0 for st in states), default=0)
        tbs = lambda ms: 2 * size / ms / 1e9                 # noqa: E731
        fits = '   装得进 L2' if l2 and 2 * size <= l2 else ''
        print(f'{size / 2**20:>6.0f} MiB  {tbs(warm):>7.2f} TB/s       {tbs(cold):>7.2f} TB/s'
              + (f' {tbs(cold) / bw:>4.0%} 峰值' if bw else '          ')
              + (f'     {sm:.0f} MHz，{watts:.0f} W' if sm else '     —') + fits)
        record['copy'].append({'bytes': size, 'warm_ms': warm, 'cold_ms': cold, 'warm_tbs': tbs(warm), 'cold_tbs': tbs(cold),
                               'sm_mhz': sm, 'power_w': watts})
        del x, y
        if cuda:
            torch.cuda.empty_cache()
    print('比上一行多出的数据按多少 TB/s 走（扣掉了每次复制都有的固定开销）：')
    print(f'{pad("", 21)}{pad("数据在 L2 里", 18)}先清 L2')
    rows = record['copy']
    for prev, cur in zip(rows, rows[1:]):
        extra = 2 * (cur['bytes'] - prev['bytes'])
        rate = lambda key: extra / (cur[key] - prev[key]) / 1e9 if cur[key] > prev[key] else float('nan')   # noqa: E731
        span = f'{prev["bytes"] / 2**20:.0f} → {cur["bytes"] / 2**20:.0f} MiB'
        print(f'{span:>18}  {rate("warm_ms"):>7.2f} TB/s       {rate("cold_ms"):>7.2f} TB/s')
    if cuda:
        size = sizes[-1]
        x = torch.ones(size // 4, device=dev)
        y = torch.empty_like(x)
        y.copy_(x)
        time.sleep(3)                                        # idle: the next copies start with the GPU cool
        burst = median(gpu_times(lambda: y.copy_(x), warmup=0, iters=3))
        record['burst'] = {'bytes': size, 'ms': burst, 'tbs': 2 * size / burst / 1e9}
        print(f'空闲 3 秒之后单独复制 {size / 2**20:.0f} MiB 三次：{2 * size / burst / 1e9:.2f} TB/s（和上表连续复制的同一尺寸比）')
        del x, y
    print('看什么：装得进 L2 的尺寸，左列是不是明显更快，多出的数据是不是按比显存快得多的速度走？'
          '张量很小时两列都低，是固定开销在主导，这时一个 kernel 的带宽没有意义。'
          '最大的尺寸连续复制时，频率是不是降了，和短时突发差多少？')

    header('6 · 大块复制录进 CUDA Graph 以后为什么变慢')
    big = sizes[-1]
    x = torch.ones(big // 4, device=dev)
    y = torch.empty_like(x)
    print(f'同样把 {big / 2**20:.0f} MiB 复制 {reps} 次，每次都要读一遍、写一遍；比较四种做法。')
    print('猜测：这里的 copy_ 是一次 cudaMemcpy；录进 CUDA Graph 以后，大块复制可能交给了专门搬数据的复制引擎，而不是用 SM 来搬。'
          '如果是这样，只有“CUDA Graph 里的 copy_”慢，其余三行都快。')
    ways = [('直接连着发，copy_', lambda: y.copy_(x)), ('直接连着发，乘以 1', lambda: torch.mul(x, 1, out=y))]
    record['big_copy'] = []
    for name, fn in ways:
        def eager(fn=fn):
            for _ in range(reps):
                fn()
        ms = median(gpu_times(eager, warmup=1, iters=5)) / reps
        record['big_copy'].append({'way': name, 'ms': ms, 'tbs': 2 * big / ms / 1e9})
        if cuda:
            graph = graph_of(fn, times=reps)
            gms = median(gpu_times(graph.replay, warmup=1, iters=5)) / reps
            record['big_copy'].append({'way': name.replace('直接连着发', '录成 CUDA Graph'), 'ms': gms, 'tbs': 2 * big / gms / 1e9})
            del graph
    for row in record['big_copy']:
        print(f'{pad(row["way"], 28)}{row["ms"]:8.3f} ms   {row["tbs"]:6.2f} TB/s')
    if cuda:                                                 # what the GPU actually ran for one copy_, directly and in a graph
        try:
            from torch.profiler import ProfilerActivity, profile
            graph = graph_of(lambda: y.copy_(x))
            for name, fn in (('直接发的 copy_', lambda: y.copy_(x)), ('CUDA Graph 里的 copy_', graph.replay)):
                with profile(activities=[ProfilerActivity.CUDA]) as prof:
                    fn()
                    sync()
                ran = [e.key for e in prof.key_averages() if getattr(e, 'device_time_total', getattr(e, 'cuda_time_total', 0)) > 0]
                print(f'{name}在 GPU 上跑的是：{"；".join(k[:70] for k in ran) or "（profiler 没有记到）"}')
                record.setdefault('big_copy_ran', {})[name] = ran
            del graph
        except Exception as e:                               # noqa: BLE001  (the timings above still stand)
            print(f'（用 profiler 看的时候出错了：{type(e).__name__}）')
    del x, y
    print('看什么：慢的是哪一行？只有 CUDA Graph 里的 copy_ 慢，就说明录进图里的复制换了执行方式；'
          '两种做法在图里都慢，就要另找原因。')

    save('l0_timing', record)


if __name__ == '__main__':
    main()

"""What every lab shares: the machine described without its name, a timer that measures the GPU, peaks to predict from.

The labs print only the GPU model, its count and the software versions. They never print the host name,
user name, IP or anything else that says whose machine it was, so the output can go into the course as it is.
"""

import json
import statistics
import subprocess
import sys
import time
import unicodedata

import torch

# Dense peaks per GPU, from NVIDIA's datasheets: (BF16 Tensor Core TFLOPS, HBM TB/s).
# The datasheets list BF16 with sparsity; dense is half of that (H100 SXM 1979 -> 989; HGX B200/B300 36 PF for 8 GPUs -> 2250 each).
PEAKS = {
    'H100 SXM': (989, 3.35),
    'H100 PCIe': (756, 2.0),
    'B200': (2250, 8.0),
    'B300': (2250, 8.0),
}


def gpu_model(name):
    """The PEAKS key for a device name such as 'NVIDIA H100 80GB HBM3', or None."""
    if 'H100' in name:
        return 'H100 PCIe' if 'PCIe' in name else 'H100 SXM' if 'HBM3' in name else None
    return next((k for k in ('B300', 'B200') if k in name), None)


def peaks(args=None):
    """(TFLOPS, TB/s) of this GPU: the --peak-tflops / --peak-tbs given, else the table, else None."""
    given = (getattr(args, 'peak_tflops', None), getattr(args, 'peak_tbs', None))
    if not torch.cuda.is_available():
        return given if all(given) else (None, None)
    known = PEAKS.get(gpu_model(torch.cuda.get_device_name(0)), (None, None))
    return tuple(g or k for g, k in zip(given, known))


def add_peak_args(parser):
    parser.add_argument('--peak-tflops', type=float, help='dense BF16 peak of one GPU, if this GPU is not in the table')
    parser.add_argument('--peak-tbs', type=float, help='HBM bandwidth of one GPU in TB/s, if this GPU is not in the table')
    parser.add_argument('--smoke', action='store_true', help='tiny sizes, to check that the script runs (the numbers mean nothing)')


def driver_version():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=driver_version', '--format=csv,noheader'],
                             capture_output=True, text=True, timeout=20).stdout.split()
        return out[0] if out else '?'
    except (OSError, subprocess.SubprocessError):
        return '?'


def describe():
    """The machine and software, without anything that identifies whose they are."""
    lines = [f'PyTorch {torch.__version__}, Python {sys.version.split()[0]}']
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        l2 = getattr(p, 'L2_cache_size', 0)
        lines.insert(0, f'GPU：{torch.cuda.device_count()} × {p.name}，{p.multi_processor_count} 个 SM，'
                        f'显存 {p.total_memory / 2**30:.0f} GiB' + (f'，L2 {l2 / 2**20:.0f} MiB' if l2 else ''))
        lines.append(f'CUDA {torch.version.cuda}, cuDNN {torch.backends.cudnn.version()}, 驱动 {driver_version()}')
        tf, bw = peaks()
        lines.append(f'按 {tf} TFLOPS（BF16 稠密）、{bw} TB/s 预测' if tf else '这个 GPU 不在峰值表里：用 --peak-tflops 和 --peak-tbs 给出峰值，才能算预测值')
    else:
        lines.insert(0, '没有 GPU：只是检查脚本能不能跑，下面的数字没有意义')
    return '\n'.join(lines)


def columns(text):
    """How many columns text takes in a terminal: a Chinese character takes two."""
    return sum(2 if unicodedata.east_asian_width(ch) in 'WF' else 1 for ch in text)


def pad(text, width):
    """text left-aligned in `width` columns."""
    return text + ' ' * max(0, width - columns(text))


def rpad(text, width):
    """text right-aligned in `width` columns."""
    return ' ' * max(0, width - columns(text)) + text


def header(title):
    print(f'\n{"═" * 72}\n{title}\n{"═" * 72}')


def sync():
    if torch.cuda.is_available():
        torch.cuda.synchronize()


class L2Flush:
    """Reads a buffer twice the size of L2, so that whatever runs next finds nothing of its own in the cache.

    It reads rather than writes: writing would fill L2 with modified lines, and writing those back to memory
    would land inside the next measurement.
    """

    def __init__(self):
        size = getattr(torch.cuda.get_device_properties(0), 'L2_cache_size', 0) if torch.cuda.is_available() else 0
        self.buffer = torch.ones(max(2 * size, 2**26), dtype=torch.uint8, device='cuda') if size else None

    def __call__(self):
        if self.buffer is not None:
            torch.amax(self.buffer)


def graph_of(*fns, times=1):
    """A CUDA Graph of fns in order, `times` times over. One replay launches all of them, so the GPU runs them
    back to back without waiting for the CPU (between two kernels there is still a gap of about a microsecond)."""
    side = torch.cuda.Stream()
    side.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(side):
        for fn in fns:
            fn()
    torch.cuda.current_stream().wait_stream(side)
    graph = torch.cuda.CUDAGraph()
    with torch.cuda.graph(graph):
        for _ in range(times):
            for fn in fns:
                fn()
    return graph


# Bits of nvidia-smi's clocks_event_reasons: why the clock is below its maximum.
REASONS = {0x1: '空闲', 0x2: '应用设定的频率', 0x4: '功耗上限', 0x8: '硬件降频', 0x20: '温度（软件）', 0x40: '温度（硬件）', 0x80: '电源制动'}


def _smi_device():
    """How nvidia-smi names the GPU that PyTorch calls 0 (its UUID: CUDA_VISIBLE_DEVICES renumbers the GPUs). Never printed."""
    try:
        uuid = str(torch.cuda.get_device_properties(0).uuid)
    except Exception:                                           # noqa: BLE001
        return '0'
    return uuid if uuid.startswith('GPU-') else 'GPU-' + uuid


def gpu_state():
    """{'sm', 'sm_max' (MHz), 'power', 'limit' (W), 'temp' (°C), 'reasons'} from nvidia-smi, or None without it."""
    if not torch.cuda.is_available():
        return None
    fields = ['clocks.sm', 'clocks.max.sm', 'power.draw', 'power.limit', 'temperature.gpu']
    for extra in (['clocks_event_reasons.active'], ['clocks_throttle_reasons.active'], []):
        try:
            done = subprocess.run(['nvidia-smi', '-i', _smi_device(), '--query-gpu=' + ','.join(fields + extra),
                                   '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        if done.returncode == 0 and done.stdout.strip():
            values = [v.strip() for v in done.stdout.strip().splitlines()[0].split(',')]
            number = lambda v: float(v) if v.replace('.', '', 1).isdigit() else None     # noqa: E731
            state = dict(zip(['sm', 'sm_max', 'power', 'limit', 'temp'], map(number, values[:5])))
            bits = int(values[5], 16) if extra and values[5].startswith('0x') else 0
            state['reasons'] = [name for bit, name in REASONS.items() if bits & bit]
            return state
    return None


class Sampler:
    """Calls gpu_state() every `every` seconds in the background, while the GPU works: `with Sampler() as s: ...`."""

    def __init__(self, every=0.2):
        self.every, self.samples = every, []

    def __enter__(self):
        import threading
        self.t0, self.stop = time.perf_counter(), threading.Event()

        def loop():
            while not self.stop.is_set():
                state = gpu_state()
                if state is None:
                    return
                self.samples.append((time.perf_counter() - self.t0, state))
                self.stop.wait(self.every)
        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()


def gpu_times(fn, *, warmup=10, iters=50, before=None):
    """Milliseconds of each of `iters` calls of fn, measured on the GPU with CUDA events after `warmup` calls.

    `before` (for example an L2Flush) runs before each call, outside the measured interval.
    Without a GPU it falls back to the wall clock with synchronisation, which is enough for a smoke test.
    """
    for _ in range(warmup):
        fn()
    sync()
    if not torch.cuda.is_available():
        out = []
        for _ in range(iters):
            if before:
                before()
            t = time.perf_counter()
            fn()
            out.append((time.perf_counter() - t) * 1e3)
        return out
    starts = [torch.cuda.Event(enable_timing=True) for _ in range(iters)]
    ends = [torch.cuda.Event(enable_timing=True) for _ in range(iters)]
    for s, e in zip(starts, ends):
        if before:
            before()
        s.record()
        fn()
        e.record()
    torch.cuda.synchronize()
    return [s.elapsed_time(e) for s, e in zip(starts, ends)]


def median(xs):
    return statistics.median(xs)


def spread(xs):
    """(10th, 90th) percentile, to show how much the measurements move."""
    if len(xs) < 10:
        return min(xs), max(xs)
    q = statistics.quantiles(xs, n=10)
    return q[0], q[-1]


def save(name, record):
    """Write the results next to the script's working directory as <name>-<gpu>.json, and say where."""
    tag = (gpu_model(torch.cuda.get_device_name(0)) or torch.cuda.get_device_name(0)) if torch.cuda.is_available() else 'cpu'
    path = f'{name}-{tag.replace(" ", "_")}.json'
    with open(path, 'w') as f:
        json.dump({'machine': describe(), **record}, f, ensure_ascii=False, indent=1)
    print(f'\n结果也写进了 {path}（不含主机名），可以直接发回来。')

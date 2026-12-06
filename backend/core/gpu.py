"""Check that this machine can actually train on the GPU, not just that torch imports.

`probe()` does three real things on the device:
  1. a small matmul compared against the CPU result (catches broken drivers / wrong wheels)
  2. a timed 4096x4096 fp16 matmul (rough TFLOPS, tells a 3060 from a laptop iGPU)
  3. one mixed-precision training step: forward, backward, optimizer step, loss must drop

torch is imported lazily so the API boots in under a second even with the CUDA wheel installed.
"""

import time
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class GpuReport:
    """What the GPU check found, for the system page."""

    torch_version: str | None = None
    cuda_available: bool = False
    cuda_runtime: str | None = None
    cudnn_version: int | None = None
    device_name: str | None = None
    vram_gb: float | None = None
    bf16: bool = False
    matmul_matches_cpu: bool = False
    fp16_tflops: float | None = None
    train_step_ok: bool = False
    note: str = ""

    @property
    def ready_for_training(self) -> bool:
        return self.cuda_available and self.matmul_matches_cpu and self.train_step_ok

    def as_dict(self) -> dict:
        return asdict(self) | {"ready_for_training": self.ready_for_training}


def probe() -> GpuReport:
    """Check torch + CUDA and time a few training steps."""
    try:
        import torch
    except ImportError:
        return GpuReport(
            note="torch not installed: normal on PCs without an NVIDIA GPU "
            "(set DF_GPU=on to install it anyway)"
        )

    base = {"torch_version": torch.__version__, "cuda_runtime": torch.version.cuda}
    if not torch.cuda.is_available():
        hint = "CPU-only torch wheel" if torch.version.cuda is None else "no CUDA device/driver"
        return GpuReport(**base, note=f"CUDA not available ({hint}); training would run on CPU")

    dev = torch.device("cuda")
    props = torch.cuda.get_device_properties(dev)
    torch.manual_seed(0)

    a, b = torch.randn(256, 256), torch.randn(256, 256)
    matches = torch.allclose((a.to(dev) @ b.to(dev)).cpu(), a @ b, rtol=1e-3, atol=1e-3)

    n = 4096
    x = torch.randn(n, n, device=dev, dtype=torch.float16)
    y = torch.randn(n, n, device=dev, dtype=torch.float16)
    (x @ y).sum().item()  # warm-up, also forces cuBLAS init
    torch.cuda.synchronize()
    reps = 10
    t0 = time.perf_counter()
    for _ in range(reps):
        x @ y
    torch.cuda.synchronize()
    tflops = 2 * n**3 * reps / (time.perf_counter() - t0) / 1e12

    return GpuReport(
        **base,
        cuda_available=True,
        cudnn_version=torch.backends.cudnn.version(),
        device_name=props.name,
        vram_gb=round(props.total_memory / 1024**3, 1),
        bf16=torch.cuda.is_bf16_supported(),
        matmul_matches_cpu=bool(matches),
        fp16_tflops=round(tflops, 1),
        train_step_ok=_train_steps(torch, dev),
        note="ok",
    )


def _train_steps(torch, dev) -> bool:
    """A few AMP steps on a toy regression. True if the loss goes down."""
    model = torch.nn.Sequential(
        torch.nn.Linear(64, 128), torch.nn.ReLU(), torch.nn.Linear(128, 1)
    ).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-2)
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    scaler = torch.amp.GradScaler("cuda", enabled=dtype is torch.float16)
    inputs = torch.randn(512, 64, device=dev)
    target = inputs[:, :1] * 3.0 + 1.0
    losses = []
    for _ in range(20):
        opt.zero_grad(set_to_none=True)
        with torch.autocast("cuda", dtype=dtype):
            loss = torch.nn.functional.mse_loss(model(inputs).float(), target)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        losses.append(loss.item())
    return losses[-1] < losses[0] * 0.5

import pytest

from backend.core import gpu

torch = pytest.importorskip("torch")


def test_probe_always_returns_a_report():
    report = gpu.probe()
    assert report.torch_version == torch.__version__
    assert isinstance(report.as_dict()["ready_for_training"], bool)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="no CUDA GPU on this machine")
def test_gpu_can_train():
    report = gpu.probe()
    assert report.matmul_matches_cpu
    assert report.train_step_ok
    assert report.ready_for_training

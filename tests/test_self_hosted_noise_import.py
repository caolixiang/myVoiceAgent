import importlib.util
import sys
from pathlib import Path


AGENT_PATH = Path(__file__).resolve().parents[1] / "src" / "agent.py"


def _import_fresh_agent(module_name: str):
    sys.modules.pop(module_name, None)
    sys.modules.pop("livekit.plugins.noise_cancellation", None)

    spec = importlib.util.spec_from_file_location(module_name, AGENT_PATH)
    assert spec is not None
    assert spec.loader is not None

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_import_does_not_load_noise_cancellation_when_disabled(monkeypatch) -> None:
    monkeypatch.setenv("LIVEKIT_CLOUD_NOISE_CANCELLATION", "false")

    module = _import_fresh_agent("agent_self_hosted_under_test")

    assert module.use_livekit_cloud_noise_cancellation() is False
    assert "livekit.plugins.noise_cancellation" not in sys.modules


def test_build_room_options_loads_noise_cancellation_lazily(monkeypatch) -> None:
    monkeypatch.setenv("LIVEKIT_CLOUD_NOISE_CANCELLATION", "true")

    module = _import_fresh_agent("agent_cloud_under_test")

    assert "livekit.plugins.noise_cancellation" not in sys.modules

    module.build_room_options()

    assert "livekit.plugins.noise_cancellation" in sys.modules

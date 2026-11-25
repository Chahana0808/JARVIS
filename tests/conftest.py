"""Shared test setup."""
import pytest

from jarvis import cloud


@pytest.fixture(autouse=True)
def never_use_the_real_online_brain(monkeypatch):
    """Her real DeepSeek key may be in config/local_deepseek.yaml. No test may ever read it or call the network with it."""
    real = cloud.load_yaml
    monkeypatch.setattr(cloud, "load_yaml", lambda name: {} if name == "local_deepseek" else real(name))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

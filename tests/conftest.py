"""Shared test setup."""
import pytest

from jarvis import cloud
from jarvis.skills import research


@pytest.fixture(autouse=True)
def never_use_the_real_online_brain(monkeypatch):
    """Her real DeepSeek key may be in config/local_deepseek.yaml. No test may ever read it or call the network with it."""
    real = cloud.load_yaml
    monkeypatch.setattr(cloud, "load_yaml", lambda name: {} if name == "local_deepseek" else real(name))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def no_background_reading_on_the_web(monkeypatch):
    """The writer's background lookup (Wikipedia, news headlines) never runs in a test."""
    monkeypatch.setattr(research, "gather", lambda topic: "")


@pytest.fixture(autouse=True)
def never_read_her_private_email_settings(monkeypatch):
    """Her real name may be in config/local_email.yaml (the name under her emails). Tests use the default instead."""
    from jarvis import engine_mail

    real = engine_mail.load_yaml
    monkeypatch.setattr(engine_mail, "load_yaml", lambda name: {} if name == "local_email" else real(name))


@pytest.fixture(autouse=True)
def never_use_her_real_voiceprint(monkeypatch, tmp_path):
    """Her voiceprint (data/voiceprint.npy) is private and personal: tests never load it."""
    from jarvis import speaker

    monkeypatch.setattr(speaker, "PRINT_FILE", tmp_path / "no-voiceprint.npy")
    monkeypatch.setattr(speaker, "INFO_FILE", tmp_path / "no-voiceprint.json")


@pytest.fixture(autouse=True)
def never_read_her_real_calendars(monkeypatch):
    """Her calendar addresses (config/local_calendar.yaml) are private: tests use made-up calendars only."""
    from jarvis.skills import calendar

    real = calendar.load_yaml
    monkeypatch.setattr(calendar, "load_yaml", lambda name: {} if name == "local_calendar" else real(name))

"""Where files live, and loading the YAML files in config/.

After `cfg = load_settings()` you read values with dots: cfg.wake.threshold
"""
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
MODELS = ROOT / "models"
CACHE = ROOT / "cache"   # things JARVIS can rebuild: app list, ready-made voice clips
LOGS = ROOT / "logs"

SAMPLE_RATE = 16000      # what the microphone, wake word and Whisper all use
FRAME = 1280             # samples per chunk of microphone audio = 80 ms
FRAME_S = FRAME / SAMPLE_RATE


class ConfigError(Exception):
    """A config file has a formatting mistake. The message says where, in plain words."""


def load_yaml(name: str) -> dict:
    """Read config/<name>.yaml as a plain dictionary ({} if the file is missing)."""
    path = CONFIG / f"{name}.yaml"
    if not path.exists():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as problem:
        mark = getattr(problem, "problem_mark", None)
        where = f" near line {mark.line + 1}" if mark else ""
        raise ConfigError(
            f"config/{name}.yaml has a formatting problem{where}.\n"
            f"  What the reader said: {getattr(problem, 'problem', problem)}\n"
            "  Usual causes: a line indented differently from its neighbours, a missing dash\n"
            '  or space after the dash, or a missing closing quote (").\n'
            "  Fix that line, save, and start JARVIS again."
        ) from problem


def _dots(value):
    """Turn nested dictionaries into objects so cfg.a.b works."""
    if isinstance(value, dict):
        return SimpleNamespace(**{k: _dots(v) for k, v in value.items()})
    return value


def load_settings() -> SimpleNamespace:
    return _dots(load_yaml("settings"))

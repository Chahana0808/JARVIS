"""Step 1: is everything in place? Prints versions, model files and audio devices."""
import importlib.metadata as md
import platform

import psutil

from common import (EMBEDDING, HEY_JARVIS, KOKORO_MODEL, KOKORO_VOICES, MELSPEC,
                    WHISPER_DIR, free_ram_gb, save_result, setup_console)

setup_console()
report = {}

print("=== Python and system ===")
print("Python      :", platform.python_version())
print("CPU threads :", psutil.cpu_count(logical=True), "logical,", psutil.cpu_count(logical=False), "physical")
print(f"RAM         : {psutil.virtual_memory().total / 1024**3:.1f} GB total, {free_ram_gb():.1f} GB free now")
report["python"] = platform.python_version()
report["free_ram_gb"] = round(free_ram_gb(), 2)

print("\n=== Packages ===")
versions = {}
for name in ["numpy", "scipy", "onnxruntime", "faster-whisper", "ctranslate2", "openwakeword",
             "kokoro-onnx", "sounddevice", "soundfile", "psutil", "ollama", "rapidfuzz"]:
    try:
        versions[name] = md.version(name)
    except md.PackageNotFoundError:
        versions[name] = "MISSING"
    print(f"{name:16} {versions[name]}")
report["packages"] = versions

print("\n=== Model files ===")
files = {"whisper model.bin": WHISPER_DIR / "model.bin", "kokoro model": KOKORO_MODEL,
         "kokoro voices": KOKORO_VOICES, "hey_jarvis": HEY_JARVIS,
         "melspectrogram": MELSPEC, "embedding": EMBEDDING}
ok = True
for label, path in files.items():
    exists = path.exists()
    ok &= exists
    size = f"{path.stat().st_size / 1024**2:.1f} MB" if exists else "NOT FOUND"
    print(f"{label:18} {size}")
report["models_ok"] = ok

print("\n=== Audio devices ===")
try:
    import sounddevice as sd

    devices = sd.query_devices()
    default_in, default_out = sd.default.device
    for i, d in enumerate(devices):
        kind = ("IN " if d["max_input_channels"] else "") + ("OUT" if d["max_output_channels"] else "")
        mark = " <- default input" if i == default_in else (" <- default output" if i == default_out else "")
        if d["hostapi"] == 0 or mark:  # hostapi 0 is usually MME, the least confusing list
            print(f"[{i:2}] {kind:6} {d['name']}{mark}")
    report["default_input"] = devices[default_in]["name"] if default_in >= 0 else None
    report["default_output"] = devices[default_out]["name"] if default_out >= 0 else None
except Exception as exc:
    print("Could not list audio devices:", exc)

print("\nAll good." if ok else "\nSome model files are missing, see above.")
print("Saved:", save_result("01_environment", report))

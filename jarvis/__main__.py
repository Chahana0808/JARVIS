"""Start JARVIS from the JARVIS folder:

    .\\.venv\\Scripts\\python.exe -m jarvis                 the real thing: microphone + voice
    .\\.venv\\Scripts\\python.exe -m jarvis --type          type commands instead of speaking
    .\\.venv\\Scripts\\python.exe -m jarvis --list-devices  show microphones and speakers

Useful extras:
    --dry-run       understand and reply, but don't actually open anything
    --mute          no sound (replies are still printed)
    --device 1      use a specific microphone number
    --text "..."    run one typed command and exit
    --hud           open the animated JARVIS screen along with the session
    --hud-demo      preview the screen with made-up data (no microphone needed)
    --startup       how Windows starts him at sign-in (auto-start): waits a little, the screen is ready but not opened
    --wav a.wav ... play recorded clips through the whole pipeline (testing)
"""
import argparse
import sys


def main():
    try:                                   # let the console print any character
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(prog="jarvis", description="JARVIS voice assistant")
    parser.add_argument("--type", action="store_true", help="type commands instead of speaking")
    parser.add_argument("--text", help="run one typed command and exit")
    parser.add_argument("--wav", nargs="+", help="WAV files to play as if spoken (testing)")
    parser.add_argument("--dry-run", action="store_true", help="don't really open apps")
    parser.add_argument("--mute", action="store_true", help="no sound")
    parser.add_argument("--no-log", action="store_true", help="don't write logs/audit.jsonl")
    parser.add_argument("--list-devices", action="store_true", help="list microphones and speakers")
    parser.add_argument("--device", type=int, help="microphone number")
    parser.add_argument("--hud", action="store_true", help="open the JARVIS screen with the session")
    parser.add_argument("--hud-demo", action="store_true", help="preview the JARVIS screen with made-up data")
    parser.add_argument("--no-window", action="store_true", help="with --hud/--hud-demo: just print the address, don't open a window")
    parser.add_argument("--startup", action="store_true", help="started by Windows at sign-in: wait a little, don't open the screen")
    args = parser.parse_args()

    if args.hud_demo:
        from .hud.sample import run_demo
        from .settings import load_settings

        run_demo(theme=str(getattr(getattr(load_settings(), "hud", None), "theme", "arc")), open_window=not args.no_window)
        return

    if args.list_devices:
        import sounddevice as sd

        default_in, default_out = sd.default.device
        for i, d in enumerate(sd.query_devices()):
            if d["hostapi"] != 0:          # show one tidy list (Windows lists each device several times)
                continue
            kind = "mic    " if d["max_input_channels"] else "speaker"
            mark = "  <- default" if i in (default_in, default_out) else ""
            print(f"[{i}] {kind} {d['name']}{mark}")
        return

    from .engine import Jarvis
    from .settings import ConfigError

    try:
        _start(args, Jarvis)
    except ConfigError as problem:           # a typo in a config file: explain it, no wall of code
        print(f"\nJARVIS can't start yet:\n{problem}")
        sys.exit(1)


def _start(args, Jarvis):
    def screen(jarvis):
        if args.hud:
            # (at sign-in the screen is started but not opened: it comes forward only when she asks, "show me your screen")
            from .settings import load_settings

            # At sign-in the screen opens only if startup.open_screen is true (then behind other windows); otherwise "show yourself"
            opens_at_start = bool(getattr(getattr(load_settings(), "startup", None), "open_screen", False))
            address = jarvis.start_hud(open_window=not args.no_window and (not args.startup or opens_at_start), front=not args.startup)
            print(f"[screen] {address}" if address else "[screen] switched off in config/settings.yaml")

    if args.text or args.type:
        jarvis = Jarvis(dry_run=args.dry_run, mute=args.mute, log=not args.no_log)
        screen(jarvis)
        if args.text:
            jarvis.handle(args.text)
            return
        print('Type a command (for example: open whatsapp and spotify). Type "quit" to stop.')
        while jarvis.running:
            try:
                line = input("you> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line:
                jarvis.handle(line)
        return

    if not args.wav and not _only_copy():           # (auto-start already started him, and she started him again by hand)
        print("[starting] JARVIS is already running (look for the minimised JARVIS window in the taskbar). This one stops here.")
        return

    if args.startup:                                # Windows has just started: let the microphone and the network settle
        import time

        from .settings import load_settings

        delay = float(getattr(getattr(load_settings(), "startup", None), "delay_s", 20))
        print(f"[starting] started with Windows; waiting {delay:.0f} s for the laptop to settle...", flush=True)
        time.sleep(delay)

    if args.wav:
        from .audio_in import FileSource

        source = FileSource(args.wav)
    else:
        from .audio_in import MicSource
        from .settings import load_settings

        device = args.device if args.device is not None else load_settings().audio.input_device
        source = MicSource(device)

    jarvis = Jarvis(source=source, dry_run=args.dry_run, mute=args.mute, log=not args.no_log)
    screen(jarvis)
    try:
        jarvis.run()
    except KeyboardInterrupt:
        print("\n[stopped] Ctrl+C")


_MUTEX = None


def _only_copy() -> bool:
    """True if no other JARVIS is listening on this laptop (a Windows named mutex, released by Windows when the process ends)."""
    global _MUTEX
    if sys.platform != "win32":
        return True
    import ctypes

    kernel = ctypes.windll.kernel32
    _MUTEX = kernel.CreateMutexW(None, False, "Local\\JARVIS-voice-assistant")
    return kernel.GetLastError() != 183                 # 183 = ERROR_ALREADY_EXISTS


if __name__ == "__main__":
    main()

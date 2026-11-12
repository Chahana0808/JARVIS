"""Start JARVIS from the JARVIS folder:

    .\\.venv\\Scripts\\python.exe -m jarvis                 the real thing: microphone + voice
    .\\.venv\\Scripts\\python.exe -m jarvis --type          type commands instead of speaking
    .\\.venv\\Scripts\\python.exe -m jarvis --list-devices  show microphones and speakers

Useful extras:
    --dry-run       understand and reply, but don't actually open anything
    --mute          no sound (replies are still printed)
    --device 1      use a specific microphone number
    --text "..."    run one typed command and exit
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
    args = parser.parse_args()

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
    if args.text or args.type:
        jarvis = Jarvis(dry_run=args.dry_run, mute=args.mute, log=not args.no_log)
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

    if args.wav:
        from .audio_in import FileSource

        source = FileSource(args.wav)
    else:
        from .audio_in import MicSource
        from .settings import load_settings

        device = args.device if args.device is not None else load_settings().audio.input_device
        source = MicSource(device)

    jarvis = Jarvis(source=source, dry_run=args.dry_run, mute=args.mute, log=not args.no_log)
    try:
        jarvis.run()
    except KeyboardInterrupt:
        print("\n[stopped] Ctrl+C")


if __name__ == "__main__":
    main()

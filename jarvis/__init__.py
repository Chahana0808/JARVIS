"""JARVIS: a local, voice-controlled desktop assistant.

How a spoken command flows through the code:

    microphone (audio_in) -> wake word (wake) -> record until you stop (listen)
        -> speech to text (stt) -> decide what you meant (router, llm)
        -> do it (skills/...) -> reply in Lewis's voice (persona, speak)

engine.py ties these together. Every action is written to logs/audit.jsonl (audit).
"""

__version__ = "0.1.0"

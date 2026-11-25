"""Many ways of saying each thing (C's rule: every feature understands aliases; "turn off the Bluetooth" must work as
well as "turn Bluetooth off"). Each base phrase is also tried with the usual padding people and speech recognition add:
"okay", "now", "can you", "please", "I want you to", "go ahead and", a trailing "please" or "for me"."""
import pytest

from jarvis.router import route_rules

IMPERATIVE_PADS = [("", ""), ("okay ", ""), ("now ", ""), ("so ", ""), ("please ", ""), ("can you ", ""), ("could you please ", ""),
                   ("i want you to ", ""), ("go ahead and ", ""), ("just ", ""), ("", " please"), ("", " for me"), ("okay, ", ""),
                   ("hey jarvis, ", ""), ("jarvis ", " now")]
QUESTION_PADS = [("", ""), ("okay ", ""), ("so ", ""), ("now ", ""), ("and ", ""), ("jarvis, ", ""), ("hey jarvis, ", "")]


def expand(bases, pads):
    return [p + b + s for b in bases for p, s in pads]


# (intent, expected args subset, base phrases, imperative?)
TABLE = [
    ("show_hud", {}, True, [
        "show me your screen", "show your screen", "show me your face", "show your face", "show me yourself", "show yourself",
        "show me the dashboard", "show the dashboard", "open your screen", "open the jarvis screen", "bring up your screen",
        "bring up the hud", "pull up your display", "let me see your screen", "let me see you", "i want to see you",
        "i want to see your screen", "display yourself", "come up", "come on screen", "show up", "pop up", "bring yourself up",
        "put your screen on", "show me the interface", "open your interface", "launch your screen", "show the hud",
        "show me your display", "let's see your screen", "let me see the dashboard", "show me jarvis", "reveal yourself"]),
    ("show_hud", {}, False, ["where are you", "where did you go", "can i see you", "can i see your screen", "can you show me your screen",
                             "can you show yourself", "are you on screen", "where is your screen", "where's your screen"]),
    ("windows", {"mode": "list"}, False, [
        "what's open", "what is open", "what do i have open", "what apps are open", "which apps are open", "what apps do i have open",
        "what programs are running", "which programs are open", "what windows are open", "which windows do i have open",
        "what am i running", "what's running", "what's currently open", "what are my open apps", "which apps are running",
        "what applications are open", "tell me what's open", "tell me which apps are running", "show me what's open",
        "list my open apps", "list the open windows", "show me the open apps", "what all is open", "what's open right now"]),
    ("windows", {"mode": "front"}, False, [
        "which window is in front", "what window is in front", "what's in front", "which window is active",
        "which app am i in", "what app am i using", "which app is in front", "what window am i in",
        "which window is up right now", "which window is on top",
        "what's in the foreground", "which window is open right now on my screen", "what am i doing right now"]),
    ("windows", {"mode": "playing"}, False, [
        "which video is playing", "what video is open", "what's playing", "what song is playing", "what's the song playing",
        "what am i watching", "what am i listening to", "which video am i watching", "what's playing on spotify",
        "which video is open on my youtube screen", "what's playing on youtube", "what song is on"]),
    ("close_apps", {"names": ["calculator"], "all": False}, True, [
        "close calculator", "close the calculator", "close the calculator app", "quit calculator", "exit calculator", "kill calculator",
        "terminate calculator", "turn off calculator", "turn calculator off", "get rid of calculator", "close down calculator",
        "shut calculator down", "shut down calculator", "end calculator", "close the calculator window", "close my calculator",
        "dismiss the calculator", "switch off calculator", "kill the calculator app"]),
    ("close_apps", {"names": ["claude"], "all": False}, True, ["close claude", "quit claude", "close the claude app", "shut claude down", "close claude now"]),
    ("close_apps", {"names": ["file explorer"], "all": False}, True, ["close file explorer", "close the file explorer", "quit file explorer",
                                                                      "close the file explorer window"]),
    ("close_apps", {"names": ["claude", "whatsapp"], "all": False}, True, [
        "close claude and whatsapp", "close claude, whatsapp", "quit claude and whatsapp", "close both claude and whatsapp",
        "close claude then whatsapp", "close claude as well as whatsapp"]),
    ("close_apps", {"names": [], "all": True}, True, [
        "close everything", "close all", "close all apps", "close all the apps", "close all open apps", "close all windows",
        "close all programs", "close all open applications", "close every app", "close all of them", "shut everything down",
        "shut down everything", "kill everything", "kill all apps", "end all tasks", "end all the tasks",
        "end all tasks and close everything", "turn off all the open apps and end all tasks", "turn off all the apps", "quit all apps",
        "exit all programs", "close all my apps", "close all the open apps", "close everything that's open", "close every window",
        "close all running apps", "end every task", "stop all apps"]),
    ("close_apps", {"front": True}, True, [
        "close this window", "close this app", "close the current window", "close the front window", "close the active window",
        "close that", "close it", "close this", "close this one", "close that window", "close this program", "close the window",
        "close that app", "close the app"]),
    ("open_folder", {"name": "pictures"}, True, [
        "open the pictures folder", "open pictures folder", "open my pictures", "open pictures", "open the pictures folder in file explorer",
        "open pictures in file explorer", "open pictures on file explorer", "open file explorer and open pictures",
        "open file explorer and open the pictures folder in it", "open file explorer and go to pictures", "open file explorer to pictures",
        "open explorer at pictures", "go to pictures", "go to my pictures", "take me to my pictures", "show me my pictures",
        "show my pictures folder", "navigate to pictures", "open the pictures folder please", "open my pictures folder"]),
    ("open_folder", {"name": "downloads"}, True, [
        "open the downloads folder", "open downloads", "open my downloads", "open downloads in file explorer",
        "open downloads on file explorer", "go to downloads", "go to the downloads folder", "take me to downloads", "show me my downloads",
        "show my downloads", "open the download folder", "navigate to my downloads"]),
    ("open_folder", {"name": "documents"}, True, ["open documents", "open my documents", "open the documents folder", "go to my documents",
                                                  "show me my documents folder", "open documents in explorer"]),
    ("open_folder", {"name": "desktop"}, True, ["open the desktop folder", "open my desktop folder", "go to the desktop folder"]),
    ("open_folder", {"name": "c drive"}, True, ["open c drive", "open the c drive", "go to the c drive", "open drive c"]),
    ("status", {"focus": "storage"}, False, [
        "can you look at my storage", "check my storage", "how much storage do i have left", "how much storage is left",
        "how much disk space is free", "how full is my disk", "how much space is left on my laptop", "what's my storage",
        "storage status", "how's my storage", "how much free space do i have", "is my disk full", "how much disk space do i have",
        "how much storage is free", "check my disk space", "how much space do i have left"]),
    ("status", {"focus": "memory"}, False, [
        "how much ram is free", "how much ram do i have", "how much memory is free", "how much memory is being used", "check my ram",
        "what's my memory usage", "how's my memory", "is my ram full", "how much ram is left", "how much ram is being used",
        "check my memory", "how's my ram", "what's my ram usage"]),
    ("status", {"focus": "cpu"}, False, [
        "what's the cpu usage", "how's the cpu", "how busy is my processor", "check my cpu", "cpu usage", "what's my cpu at",
        "how's my cpu doing", "what's my processor usage", "how hard is my cpu working", "check the cpu"]),
    ("status", {"focus": "all"}, False, [
        "how's my laptop doing", "how is my laptop doing", "how is my computer doing", "check my system", "system status", "how's my system",
        "laptop status", "check my laptop", "how is my pc", "system health", "how's my pc doing", "how's my laptop",
        "give me a system report", "how is my system doing", "how's my computer", "check my computer", "how is my machine doing",
        "tell me about my system", "what about my system", "my system", "tell me about my laptop", "give me my laptop details",
        "show me my system", "what's my system", "my computer's details"]),
    ("volume", {"action": "get"}, False, [
        "what's my volume", "what is my volume", "what's the volume", "how loud is it", "how much is my volume", "check the volume",
        "check my volume level", "what's the volume level", "tell me the volume", "what's the current volume", "what is the sound level"]),
    ("setting", {"name": "internet"}, False, [
        "is my internet on", "is the internet on", "is my internet working", "am i connected to the internet", "do i have internet",
        "do i have an internet connection", "am i online", "is my laptop online", "check my internet", "check my internet connection",
        "is my internet connected", "is there internet", "is the internet working", "is my internet up"]),
    ("setting", {"name": "wifi"}, False, [
        "which wifi am i connected to", "what wifi am i on", "what network am i on", "which network am i connected to", "what's my wifi called",
        "what's the wifi name", "which internet is connected", "which internet am i using", "what wifi is this", "tell me my wifi name",
        "what's my network", "is my wifi on", "is wifi connected", "am i connected to wifi", "is my wifi connected",
        "what's the name of my wifi", "which wi-fi am i on"]),
    ("setting", {"name": "energy_saver"}, False, [
        "is my energy saver on", "is energy saver on", "is battery saver on", "is my battery saver on", "is power saver on",
        "is the energy saver enabled", "check energy saver", "is energy saving on", "am i on battery saver", "is my laptop in battery saver mode",
        "is my battery saver mode on", "check my energy saver"]),
    ("setting", {"name": "hotspot"}, False, [
        "is my hotspot on", "is the hotspot on", "is mobile hotspot on", "is my hotspot enabled", "check my hotspot", "is hot spot on",
        "is my mobile hotspot on", "is the mobile hotspot enabled", "is my hotspot working"]),
    ("setting", {"name": "night_light"}, False, [
        "is night light on", "is my night light on", "is the night light enabled", "check night light", "is nightlight on",
        "is the blue light filter on", "is my night light enabled", "is night light turned on"]),
    ("setting", {"name": "airplane"}, False, [
        "is airplane mode on", "is my airplane mode on", "am i in airplane mode", "is flight mode on", "is aeroplane mode on",
        "check airplane mode", "is my laptop in airplane mode"]),
    ("bluetooth", {"state": "on"}, True, [
        "turn on bluetooth", "turn bluetooth on", "turn the bluetooth on", "turn on the bluetooth", "switch on bluetooth", "switch bluetooth on",
        "enable bluetooth", "activate bluetooth", "start bluetooth", "bluetooth on", "put bluetooth on", "power on bluetooth",
        "turn my bluetooth on", "turn on my bluetooth", "switch the bluetooth on", "switch on the bluetooth", "bluetooth on please",
        "i want bluetooth on", "enable the bluetooth", "can you enable bluetooth"]),
    ("bluetooth", {"state": "off"}, True, [
        "turn off bluetooth", "turn bluetooth off", "turn the bluetooth off", "turn off the bluetooth", "switch off bluetooth",
        "switch bluetooth off", "disable bluetooth", "deactivate bluetooth", "stop bluetooth", "bluetooth off", "put bluetooth off",
        "power off bluetooth", "shut off bluetooth", "turn my bluetooth off", "turn off my bluetooth", "switch the bluetooth off",
        "switch off the bluetooth", "kill bluetooth", "disable the bluetooth", "i want bluetooth off"]),
    ("bluetooth", {"state": None}, False, [
        "is bluetooth on", "is my bluetooth on", "is bluetooth enabled", "is the bluetooth on", "check bluetooth", "bluetooth status",
        "what's the bluetooth status", "is bluetooth working", "is my bluetooth off", "is bluetooth off", "is my bluetooth enabled"]),
    ("volume", {"action": "up"}, True, [
        "volume up", "turn the volume up", "turn up the volume", "turn it up", "turn the sound up", "increase the volume", "raise the volume",
        "make it louder", "make it a bit louder", "louder", "a little louder", "bump up the volume", "crank it up", "volume higher",
        "more volume", "turn up the sound", "increase volume", "raise volume", "make the volume higher", "up the volume"]),
    ("volume", {"action": "up"}, False, ["i can't hear you", "i can't hear", "speak up", "too quiet", "it's too quiet", "it's too low", "you're too quiet"]),
    ("volume", {"action": "down"}, True, [
        "volume down", "turn the volume down", "turn down the volume", "turn it down", "turn the sound down", "decrease the volume",
        "lower the volume", "reduce the volume", "make it quieter", "quieter", "softer", "a bit quieter", "lower it", "less volume",
        "bring the volume down", "decrease volume", "lower volume", "make the volume lower", "make it softer"]),
    ("volume", {"action": "down"}, False, ["too loud", "it's too loud", "not so loud", "you're too loud", "that's too loud"]),
    ("volume", {"action": "mute"}, True, ["mute", "mute the sound", "mute the volume", "mute yourself", "sound off", "turn the sound off",
                                          "turn off the sound", "mute it", "mute the laptop", "mute my laptop", "silence the sound"]),
    ("volume", {"action": "unmute"}, True, ["unmute", "unmute the sound", "turn the sound on", "sound on", "turn on the sound", "un mute",
                                            "unmute it", "unmute the laptop", "unmute yourself"]),
    ("volume", {"action": "set", "level": 40}, True, [
        "set the volume to 40", "set volume to 40 percent", "volume to 40", "volume at 40", "put the volume at 40", "make the volume 40",
        "set the volume at 40%", "change the volume to 40", "volume 40", "set volume 40", "set the volume to 40 percent",
        "make the volume 40 percent", "put the volume to 40"]),
    ("volume", {"action": "set", "level": 100}, True, ["max volume", "full volume", "volume to maximum", "volume to the max", "maximum volume",
                                                       "set the volume to max", "set the volume to maximum", "volume full"]),
    ("volume", {"action": "set", "level": 50}, True, ["half volume", "volume to half", "set the volume to half", "volume at half"]),
    ("volume", {"action": "set", "level": 0}, True, ["minimum volume", "volume zero", "volume to zero", "set the volume to zero", "volume to minimum"]),
    ("screen", {"kind": "lock"}, True, [
        "lock my laptop", "lock the laptop", "lock my screen", "lock the screen", "lock my computer", "lock the computer", "lock my pc",
        "lock this laptop", "lock the system", "lock windows", "lock my windows", "lock the device", "lock my device", "secure my laptop",
        "lock down the laptop", "lock the pc", "lock this computer", "lock the laptop screen", "lock my laptop screen", "lock up the laptop"]),
    ("not_allowed", {"what": "screen"}, True, [
        "turn off the screen", "turn the screen off", "turn off the display", "switch off the display", "turn off my monitor", "screen off",
        "display off", "start the screen saver", "start screensaver", "turn on the screen saver", "show the screen saver", "turn on screensaver",
        "put the screen to sleep", "switch the screen off", "turn my screen off", "turn off my screen", "switch off the screen"]),
    ("wifi", {"state": "on"}, True, [
        "turn on wifi", "turn wifi on", "turn the wifi on", "turn on the wifi", "switch on wifi", "switch wifi on", "enable wifi",
        "enable the wi-fi", "activate wifi", "wifi on", "start the wifi", "turn on wi-fi", "turn my wifi on", "power on wifi",
        "can you turn the wifi on"]),
    ("wifi", {"state": "off"}, True, [
        "turn off wifi", "turn wifi off", "turn the wifi off", "turn off the wifi", "switch off wifi", "switch wifi off", "disable wifi",
        "disable the wi-fi", "deactivate wifi", "wifi off", "stop the wifi", "turn off wi-fi", "turn my wifi off", "shut off the wifi",
        "kill the wifi"]),
    ("wifi_connect", {"name": "campus"}, True, [
        "connect to campus wifi", "connect to the campus wifi network", "switch to campus wifi", "join campus wifi", "join the campus network",
        "connect me to campus wifi", "change to the campus wifi", "connect to wifi campus"]),
    ("brightness", {"action": "up"}, True, [
        "brightness up", "increase the brightness", "raise the brightness", "make it brighter", "make the screen brighter", "turn up the brightness",
        "brighter", "turn the brightness up", "more brightness", "up the brightness", "increase brightness", "brighten the screen"]),
    ("brightness", {"action": "up"}, False, ["it's too dark", "the screen is too dark", "it's too dim"]),
    ("brightness", {"action": "down"}, True, [
        "brightness down", "decrease the brightness", "lower the brightness", "reduce the brightness", "make it dimmer", "dim the screen",
        "dim the display", "turn down the brightness", "turn the brightness down", "less brightness", "dimmer", "lower brightness", "dim it"]),
    ("brightness", {"action": "down"}, False, ["it's too bright", "the screen is too bright"]),
    ("brightness", {"action": "set", "level": 50}, True, [
        "set the brightness to 50", "brightness to 50", "brightness at 50", "set brightness to 50 percent", "make the brightness 50",
        "put the brightness at 50", "brightness 50", "set the brightness to half", "half brightness", "50 percent brightness"]),
    ("brightness", {"action": "set", "level": 100}, True, ["max brightness", "full brightness", "set the brightness to max", "brightness to maximum",
                                                          "maximum brightness"]),
    ("brightness", {"action": "get"}, False, ["what's the brightness", "what is the brightness", "how bright is my screen", "check the brightness",
                                              "what's my brightness level", "brightness level"]),
    ("resume", {}, True, ["continue", "carry on", "keep going", "go on", "resume", "continue where you left off", "continue with the news",
                          "continue with the market", "keep reading", "go on with the news", "continue the market", "resume reading",
                          "continue from where you stopped", "where were we", "what were you saying", "pick up where you left off",
                          "finish what you were saying", "read on"]),
]


def _cases():
    for intent, args, imperative, bases in TABLE:
        for said in expand(bases, IMPERATIVE_PADS if imperative else QUESTION_PADS):
            yield pytest.param(said, intent, args, id=f"{intent}|{said}")


@pytest.mark.parametrize("said, intent, args", list(_cases()))
def test_every_way_of_saying_it_is_understood(said, intent, args):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent, cmd
    for key, value in args.items():
        assert cmd.args.get(key) == value, (key, cmd)


# things that must keep meaning what they meant before
KEEP = [
    ("what time is it", "time"), ("what's the weather", "briefing_weather"), ("what's the news", "briefing_news"),
    ("how is the stock market doing", "briefing_markets"), ("open spotify", "open_apps"), ("open calculator", "open_apps"),
    ("open the pictures app", "open_apps"), ("open whatsapp and linkedin", "open_apps"), ("what's my battery", "battery"),
    ("goodbye", "farewell"), ("stop", "cancel"), ("close jarvis", "quit"), ("search who is the richest man in the world", "web_search"),
    ("open youtube and search shape of you", "web_search"), ("how long does it take to get to goa", "travel"),
    ("what's 5 times 10", "maths"), ("shut down the laptop", "not_yet"), ("restart the laptop", "not_yet"),
    ("tell me about the news", "briefing_news"), ("what's on the latest news", "briefing_news"),
]


@pytest.mark.parametrize("said, intent", KEEP)
def test_older_commands_still_mean_the_same(said, intent):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent, cmd


@pytest.mark.parametrize("said", [
    "what is infinity minus infinity", "tell me a joke", "who is the prime minister of india", "how are you", "what can you do",
    "should i close the door", "i'd like to turn over a new leaf", "the volume of a sphere is what", "what's the capital of france",
    "i lost my open source project", "my internet provider is expensive", "how do i lock a bike", "what's a good folder structure",
    "don't you agree", "that's all i've got", "the wifi at the cafe was slow", "i like a bright room", "my brother is bright", "good morning", "thank you", "nope thank you",
])
def test_conversation_is_not_mistaken_for_a_command(said):
    cmd = route_rules(said)
    assert cmd is None or cmd.intent not in ("windows", "close_apps", "status", "setting", "bluetooth", "volume", "screen", "not_allowed",
                                             "open_folder", "show_hud", "resume", "wifi", "wifi_connect", "brightness"), cmd

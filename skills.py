"""
Module 5 — Hot-Update Skills Engine  (v2 — LLM-powered)
All voice commands are first routed through the LLM intent router.
The LLM decides which skill to invoke and returns a friendly reply.
Falls back to keyword matching when no API key is configured.
"""

import urllib.request
import os
import shutil

import llm_client

# ------------------------------------------------------------------ #
#  Hot-update URL — point to your remote skills.py
# ------------------------------------------------------------------ #

SKILLS_UPDATE_URL = "https://example.com/skills.py"  # <-- set your URL


# ------------------------------------------------------------------ #
#  Skill registry
# ------------------------------------------------------------------ #

_SKILLS: dict = {}   # name → {"fn": callable, "desc": str}


def skill(name: str, description: str = ""):
    """Decorator that registers a skill by name."""
    def decorator(fn):
        _SKILLS[name.lower()] = {"fn": fn, "desc": description}
        return fn
    return decorator


# ------------------------------------------------------------------ #
#  Built-in skills
# ------------------------------------------------------------------ #

@skill("help", "List all available skills")
def skill_help(_args):
    lines = [f"  {k}: {v['desc']}" for k, v in sorted(_SKILLS.items())]
    return "Available skills:\n" + "\n".join(lines)


@skill("hello", "Greeting")
def skill_hello(_args):
    return "Hello! I'm your AI assistant. How can I help?"


@skill("time", "Current time")
def skill_time(_args):
    import datetime
    return "Current time: " + datetime.datetime.now().strftime("%H:%M:%S")


@skill("date", "Today's date")
def skill_date(_args):
    import datetime
    return "Today is " + datetime.date.today().strftime("%A, %B %d %Y")


@skill("wifi", "Open WiFi settings")
def skill_wifi(_args):
    return "__SYSTEM:wifi__"


@skill("bluetooth", "Open Bluetooth settings")
def skill_bluetooth(_args):
    return "__SYSTEM:bluetooth__"


@skill("location", "Open Location / GPS settings")
def skill_location(_args):
    return "__SYSTEM:location__"


@skill("update", "Hot-download latest skills.py")
def skill_update(_args):
    return hot_update()


# ─── Accessibility / UI-automation skills ─────────────────────────

@skill("click_text", "Click a UI element by its visible text")
def skill_click_text(args):
    return _a11y_action("clickByText", args,
                        f"Clicking element with text: '{args}'")


@skill("click_desc", "Click a UI element by content description")
def skill_click_desc(args):
    return _a11y_action("clickByDescription", args,
                        f"Clicking element described as: '{args}'")


@skill("input_text", "Type text into the focused field")
def skill_input_text(args):
    return _a11y_action("inputText", args,
                        f"Typing: '{args}'")


@skill("scroll_down", "Scroll the current screen down")
def skill_scroll_down(_args):
    return _a11y_action("scrollDown", None, "Scrolling down.")


@skill("scroll_up", "Scroll the current screen up")
def skill_scroll_up(_args):
    return _a11y_action("scrollUp", None, "Scrolling up.")


@skill("go_back", "Press the Android Back button")
def skill_go_back(_args):
    return _a11y_action("pressBack", None, "Pressing Back.")


@skill("go_home", "Press the Android Home button")
def skill_go_home(_args):
    return _a11y_action("pressHome", None, "Going Home.")


@skill("go_recents", "Open the Recents / Overview screen")
def skill_go_recents(_args):
    return _a11y_action("pressRecents", None, "Opening Recents.")


# ─── Screen-reading skills ─────────────────────────────────────────

@skill("read_screen", "Read all visible text and UI elements on the current screen")
def skill_read_screen(_args):
    return _get_screen_text(verbose=True)


@skill("read_clickable", "List only the tappable buttons and links on screen")
def skill_read_clickable(_args):
    return _get_clickable_labels()


@skill("what_app", "Identify which app is currently in the foreground")
def skill_what_app(_args):
    return _get_foreground_package()


@skill("smart_click", "Read the screen, then ask the AI which element to click for a goal")
def skill_smart_click(args):
    """
    Two-step skill:
      1. Read the screen to get clickable labels.
      2. Ask the LLM which label to click to achieve the user's goal.
      3. Click it.
    args = the goal, e.g. "start a new video"
    """
    if not args:
        return "[smart_click] Provide a goal, e.g. 'start a new video'."

    labels = _get_clickable_labels()
    if not labels or labels.startswith("[A11y"):
        return labels or "[smart_click] Could not read screen."

    # Ask LLM which button to click
    prompt = (
        f"The user wants to: {args}\n\n"
        f"These are the clickable elements on screen:\n{labels}\n\n"
        "Which single element should be clicked? Reply with ONLY the exact "
        "label text of the element to click, nothing else."
    )
    result = llm_client.chat(prompt)
    target = result.get("reply", "").strip()

    if not target:
        return "[smart_click] LLM could not identify a target."

    action_result = _a11y_action("clickByText", target,
                                 f"Clicking '{target}' for goal: {args}")
    return action_result


# ------------------------------------------------------------------ #
#  Screen-reading internal helpers
# ------------------------------------------------------------------ #

def _get_screen_text(verbose: bool = False) -> str:
    """Calls getScreenText() on the Java service via pyjnius."""
    from kivy.utils import platform
    if platform != "android":
        return "[Screen stub] Not running on Android."
    try:
        from jnius import autoclass
        Svc = autoclass("org.aiassistant.AIAssistantAccessibilityService")
        if not Svc.isRunning():
            return (
                "[A11y] Service not enabled. Go to Settings → Accessibility "
                "→ AI Assistant and turn it on."
            )
        text = Svc.getScreenText()
        if not text:
            return "[Screen] No readable content on screen."
        return text
    except Exception as exc:
        return f"[Screen Error] {exc}"


def _get_clickable_labels() -> str:
    """Returns only the clickable labels from the current screen."""
    from kivy.utils import platform
    if platform != "android":
        return "[Screen stub] Not running on Android."
    try:
        from jnius import autoclass
        Svc = autoclass("org.aiassistant.AIAssistantAccessibilityService")
        if not Svc.isRunning():
            return "[A11y] Service not enabled."
        labels = Svc.getClickableLabels()
        return labels if labels else "[Screen] No clickable elements found."
    except Exception as exc:
        return f"[Screen Error] {exc}"


def _get_foreground_package() -> str:
    """Returns the package name of the foreground app."""
    from kivy.utils import platform
    if platform != "android":
        return "[Screen stub] Not running on Android."
    try:
        from jnius import autoclass
        Svc = autoclass("org.aiassistant.AIAssistantAccessibilityService")
        if not Svc.isRunning():
            return "[A11y] Service not enabled."
        pkg = Svc.getForegroundPackage()
        return f"Foreground app: {pkg}" if pkg else "[Screen] Unknown."
    except Exception as exc:
        return f"[Screen Error] {exc}"


# ------------------------------------------------------------------ #
#  Accessibility bridge helper
# ------------------------------------------------------------------ #

def _a11y_action(method: str, arg, description: str) -> str:
    """
    Calls the static method on AIAssistantAccessibilityService via pyjnius.
    Safe no-op when the service is not running or platform != android.
    """
    from kivy.utils import platform
    if platform != "android":
        return f"[A11y stub] {description}"
    try:
        from jnius import autoclass
        Svc = autoclass("org.aiassistant.AIAssistantAccessibilityService")
        if not Svc.isRunning():
            return (
                "[A11y] Service not enabled. Go to Settings → Accessibility "
                "→ AI Assistant and turn it on."
            )
        fn = getattr(Svc, method)
        if arg is not None:
            fn(arg)
        else:
            fn()
        return description
    except Exception as exc:
        return f"[A11y Error] {exc}"


# ------------------------------------------------------------------ #
#  Main process function — LLM intent router
# ------------------------------------------------------------------ #

def process(command: str) -> str:
    """
    1. Send the command to the LLM to get intent + friendly reply.
    2. If the LLM identified a skill, invoke it.
    3. If no API key, fall back to keyword matching.
    Returns the final string shown in the UI.
    """
    command = command.strip()
    if not command:
        return ""

    # ── LLM routing ──────────────────────────────────────────────── #
    if llm_client.is_configured():
        # Attach live screen context for commands that sound screen-aware
        screen_context = ""
        _screen_triggers = (
            "click", "tap", "press", "open", "find", "where", "what",
            "screen", "button", "read", "see", "show", "select", "scroll",
        )
        if any(t in command.lower() for t in _screen_triggers):
            screen_context = _get_clickable_labels()
            if screen_context.startswith("["):
                screen_context = ""  # service not ready, skip

        result = llm_client.chat(command, extra_context=screen_context)
        reply  = result.get("reply", "")
        skill_name = result.get("skill")
        args   = result.get("args", "")

        if skill_name and skill_name.lower() in _SKILLS:
            skill_result = _SKILLS[skill_name.lower()]["fn"](args)
            # For system/a11y skills, return the action result directly
            if skill_result.startswith("__SYSTEM:") or skill_result.startswith("[A11y"):
                return skill_result
            # Otherwise combine LLM reply + skill output
            return f"{reply}\n{skill_result}" if skill_result != reply else reply

        # General conversation — just return the LLM reply
        return reply or "[LLM] No reply received."

    # ── Keyword fallback (no API key) ─────────────────────────────── #
    return _keyword_match(command)


def _keyword_match(command: str) -> str:
    cmd = command.lower().strip()

    # Exact match
    if cmd in _SKILLS:
        return _SKILLS[cmd]["fn"]("")

    # Prefix match
    for key, entry in _SKILLS.items():
        if cmd.startswith(key):
            args = cmd[len(key):].strip()
            return entry["fn"](args)

    return f"Unknown command: '{command}'. Say 'help' to see what I can do."


# ------------------------------------------------------------------ #
#  Hot-Update Engine
# ------------------------------------------------------------------ #

def hot_update(skills_url: str = None) -> str:
    """
    Downloads a new skills.py from skills_url (or SKILLS_UPDATE_URL),
    validates it, and overwrites this file.
    The caller (main.py) calls importlib.reload(skills) right after.
    """
    url = skills_url or SKILLS_UPDATE_URL

    if not url or url == "https://example.com/skills.py":
        return "[Update] No URL set. Edit SKILLS_UPDATE_URL in skills.py."

    this_file  = os.path.abspath(__file__)
    backup     = this_file + ".bak"
    tmp        = this_file + ".tmp"

    try:
        shutil.copy2(this_file, backup)
        urllib.request.urlretrieve(url, tmp)

        with open(tmp, "r", encoding="utf-8") as f:
            content = f.read()

        if len(content) < 50:
            os.remove(tmp)
            return "[Update] Downloaded file too small — aborted."

        compile(content, "<skills_update>", "exec")
        shutil.move(tmp, this_file)
        return f"[Update] Skills updated from {url}"

    except urllib.error.URLError as exc:
        return f"[Update] Network error: {exc}"
    except SyntaxError as exc:
        if os.path.exists(backup):
            shutil.copy2(backup, this_file)
        return f"[Update] Bad syntax in download — backup restored: {exc}"
    except Exception as exc:
        return f"[Update] Failed: {exc}"
    finally:
        for f in (backup, tmp):
            if os.path.exists(f):
                try:
                    os.remove(f)
                except OSError:
                    pass

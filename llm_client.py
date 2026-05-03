"""
LLM Client — OpenAI-compatible HTTP client.
Works with OpenAI, together.ai, Groq, or any OpenAI-compatible endpoint.

Configure via environment variables or by editing the constants below:
    OPENAI_API_KEY   — your API key
    OPENAI_BASE_URL  — override for alternative providers (optional)
    OPENAI_MODEL     — model name (optional, default gpt-4o-mini)
"""

import json
import os
import urllib.request
import urllib.error


# ------------------------------------------------------------------ #
#  Configuration
# ------------------------------------------------------------------ #

API_KEY   = os.environ.get("OPENAI_API_KEY", "")
BASE_URL  = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
MODEL     = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
TIMEOUT   = 15  # seconds


# ------------------------------------------------------------------ #
#  System prompt injected into every request
# ------------------------------------------------------------------ #

SYSTEM_PROMPT = """You are an AI assistant embedded in an Android app.
Your job is to interpret the user's voice/text command and respond with a
JSON object (no markdown fences, raw JSON only) in this exact format:

{
  "skill": "<skill_name or null>",
  "args": "<extra arguments string or empty string>",
  "reply": "<friendly natural-language reply to show the user>"
}

Available skills and when to use them:
  help          — list all commands
  time          — current time
  date          — today's date
  hello         — greeting
  wifi          — open WiFi settings
  bluetooth     — open Bluetooth settings
  location      — open Location/GPS settings
  click_text    — click a UI element by its visible text; args = the exact label to click
  click_desc    — click a UI element by content description; args = the description
  scroll_down   — scroll the current screen down
  scroll_up     — scroll the current screen up
  go_back       — press the Android Back button
  go_home       — press the Android Home button
  go_recents    — open the Recents/Overview screen
  input_text    — type text into the focused field; args = the text to type
  read_screen   — read all visible text and UI elements on the current screen
  read_clickable — list only the tappable buttons and links visible right now
  what_app      — identify which app is in the foreground
  smart_click   — read the screen then decide what to click; args = the goal
  update        — download and hot-swap the skills.py file
  llm           — answer a general question (no specific skill needed)

Screen context rules:
- When a "Context:" block is provided it contains the clickable labels on screen RIGHT NOW.
- Use it to pick the exact label for click_text args (copy it verbatim from the context list).
- If the user says "click Submit" and "Submit" appears in the context, use click_text with args="Submit".
- If the goal is ambiguous given what's visible, use smart_click so the AI can decide.

General rules:
- If the command maps to a skill, set "skill" to the skill name.
- If it is a general question or conversation, set "skill" to null.
- "args" should contain anything the skill needs.
- "reply" must always be a helpful, concise sentence.
- Return ONLY the JSON object. No explanation outside the JSON.
"""


# ------------------------------------------------------------------ #
#  Public API
# ------------------------------------------------------------------ #

def chat(user_message: str, extra_context: str = "") -> dict:
    """
    Send user_message to the LLM and return the parsed JSON dict:
      {"skill": ..., "args": ..., "reply": ...}

    Returns a fallback dict on any error so callers don't need to guard.
    """
    if not API_KEY:
        return _no_key_response()

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]
    if extra_context:
        messages.append({"role": "system", "content": f"Context: {extra_context}"})
    messages.append({"role": "user", "content": user_message})

    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": 200,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        raw = body["choices"][0]["message"]["content"].strip()
        return _parse_response(raw)
    except urllib.error.HTTPError as exc:
        return _error_response(f"HTTP {exc.code}: {exc.reason}")
    except urllib.error.URLError as exc:
        return _error_response(f"Network error: {exc.reason}")
    except Exception as exc:
        return _error_response(str(exc))


def is_configured() -> bool:
    """Returns True if an API key is present."""
    return bool(API_KEY)


# ------------------------------------------------------------------ #
#  Internal helpers
# ------------------------------------------------------------------ #

def _parse_response(raw: str) -> dict:
    try:
        data = json.loads(raw)
        return {
            "skill": data.get("skill"),
            "args":  str(data.get("args", "")),
            "reply": str(data.get("reply", raw)),
        }
    except json.JSONDecodeError:
        # Model returned plain text — treat as a general reply
        return {"skill": None, "args": "", "reply": raw}


def _no_key_response() -> dict:
    return {
        "skill": None,
        "args":  "",
        "reply": (
            "[LLM] No API key set. Add OPENAI_API_KEY to your environment "
            "or edit llm_client.py. Falling back to keyword matching."
        ),
    }


def _error_response(msg: str) -> dict:
    return {"skill": None, "args": "", "reply": f"[LLM Error] {msg}"}

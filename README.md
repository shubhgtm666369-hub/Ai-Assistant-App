# AI Assistant — Kivy Android App

A lightweight Python/Kivy Android assistant with LLM-powered voice control,
system toggles, full Accessibility Service UI automation, and a hot-update
skills engine.

## Project Structure

```
kivy-android-app/
├── main.py                              # Module 1 — UI + Bridge
├── speech_engine.py                     # Module 2 — Speech-to-Text (STT)
├── system_controller.py                 # Module 3 — WiFi / BT / GPS Intents
├── permission_manager.py                # Module 4 — Permissions + A11y bridge
├── skills.py                            # Module 5 — Hot-Update + LLM router
├── llm_client.py                        # OpenAI-compatible LLM HTTP client
├── accessibility_service_config.xml     # A11y service XML (→ res/xml/)
├── src/
│   └── org/aiassistant/
│       └── AIAssistantAccessibilityService.java   # Full Java A11y service
├── buildozer.spec                       # Build config → APK
└── README.md
```

---

## Five Core Modules

| # | Module | File | What it does |
|---|--------|------|--------------|
| 1 | Instruction Interface | `main.py` | Text input, Execute button, Mic button |
| 2 | Speech-to-Text Engine | `speech_engine.py` | Android SpeechRecognizer via pyjnius |
| 3 | System Controller | `system_controller.py` | WiFi / Bluetooth / Location via Intents |
| 4 | Permission & Accessibility Manager | `permission_manager.py` | Runtime permissions + Java bridge |
| 5 | Hot-Update + LLM Engine | `skills.py` + `llm_client.py` | LLM intent routing + hot-swap |

---

## LLM Integration

### How it works

Every voice or text command goes through this pipeline:

```
Voice/Text input
      │
      ▼
llm_client.chat(command)
      │   LLM reads: available skills + user command
      │   Returns JSON: { skill, args, reply }
      ▼
skills.process()
      │   Looks up skill in registry
      │   Executes it (system, a11y, or informational)
      ▼
Result shown in UI log
```

The system prompt tells the model the full list of registered skills,
so it can map any natural-language phrase to the right action.

### Configure your API key

```bash
# Linux / macOS / WSL
export OPENAI_API_KEY="sk-..."

# Or edit llm_client.py directly:
API_KEY = "sk-..."
```

Compatible with any OpenAI-compatible provider:

```python
# Groq (fast, free tier)
BASE_URL = "https://api.groq.com/openai/v1"
MODEL    = "llama3-8b-8192"

# together.ai
BASE_URL = "https://api.together.xyz/v1"
MODEL    = "mistralai/Mixtral-8x7B-Instruct-v0.1"

# Ollama (local)
BASE_URL = "http://localhost:11434/v1"
MODEL    = "llama3"
```

Without an API key the app falls back to fast keyword matching.

---

## Accessibility Service — UI Automation

### Architecture

```
Python skill (skills.py)
      │  _a11y_action("clickByText", "Submit")
      ▼
AccessibilityBridge (permission_manager.py)
      │  pyjnius static call
      ▼
AIAssistantAccessibilityService.java  (compiled into APK)
      │  enqueues Action in ConcurrentLinkedQueue
      ▼
onAccessibilityEvent() drains queue
      │  BFS node search → performAction(ACTION_CLICK)
      ▼
Android UI performs the tap
```

### Supported actions

| Voice command | Skill | Java method |
|---------------|-------|-------------|
| "Click Submit" | `click_text` | `clickByText("Submit")` |
| "Click the search icon" | `click_desc` | `clickByDescription("search")` |
| "Type hello world" | `input_text` | `inputText("hello world")` |
| "Scroll down" | `scroll_down` | `scrollDown()` |
| "Scroll up" | `scroll_up` | `scrollUp()` |
| "Go back" | `go_back` | `pressBack()` |
| "Go home" | `go_home` | `pressHome()` |
| "Open recents" | `go_recents` | `pressRecents()` |

### Enable the Accessibility Service (one-time setup)

1. Install the APK on your device.
2. Go to **Settings → Accessibility → Installed Services → AI Assistant**.
3. Toggle it **ON** and grant the prompt.
4. The service is now live — no restart needed.

---

## Hot-Update Skills

1. Host your updated `skills.py` at any public URL.
2. Set `SKILLS_UPDATE_URL` at the top of `skills.py`.
3. Tap **Hot-Update Skills** in the app.
4. The file is downloaded, compile-checked, swapped, and reloaded live.

No reinstall. No store submission. New skills activate in seconds.

### Adding a skill

```python
@skill("weather", "Get the weather for a city")
def skill_weather(args):
    # args = city name from the LLM
    return f"Fetching weather for: {args}"
```

The LLM will automatically route "what's the weather in Paris?" to this skill.

---

## Building the APK

### Prerequisites (one-time, on Linux / WSL)

```bash
pip install buildozer cython
sudo apt-get install -y \
    git zip unzip openjdk-17-jdk python3-pip \
    autoconf libtool pkg-config libncurses5-dev libffi-dev libssl-dev
```

### Build

```bash
cd kivy-android-app
buildozer android debug       # first build: ~20-30 min
```

APK output: `bin/aiassistant-1.0.0-arm64-v8a-debug.apk`

### Deploy to device

```bash
buildozer android deploy run
```

---

## Voice → LLM → UI automation example

> User says: *"Open YouTube and click the search bar"*

1. SpeechEngine transcribes → `"Open YouTube and click the search bar"`
2. `skills.process()` sends to LLM
3. LLM returns `{ "skill": "click_text", "args": "Search", "reply": "Opening YouTube search." }`
4. `skill_click_text("Search")` is called
5. Java service BFS-finds the Search node and taps it

All without touching the screen.

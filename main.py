"""
AI Assistant - Main Entry Point
Kivy Android App with Voice, UI, and System Control bridge.
"""

import threading
import importlib
import os

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.clock import Clock
from kivy.utils import platform
from kivy.core.window import Window

import skills
from speech_engine import SpeechEngine
from system_controller import SystemController
from permission_manager import PermissionManager


Window.clearcolor = (0.08, 0.08, 0.12, 1)


class MainLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", padding=12, spacing=8, **kwargs)

        self.speech = SpeechEngine(on_result=self.on_voice_result, on_error=self.log)
        self.controller = SystemController()
        self.perm_manager = PermissionManager()

        self.perm_manager.request_all(callback=lambda granted: self.log(
            f"Permissions granted: {granted}"
        ))

        self._build_ui()

    # ------------------------------------------------------------------ #
    #  UI Construction
    # ------------------------------------------------------------------ #

    def _build_ui(self):
        # Title bar
        title = Label(
            text="AI Assistant",
            size_hint=(1, None),
            height=40,
            font_size="20sp",
            bold=True,
            color=(0.4, 0.8, 1, 1),
        )
        self.add_widget(title)

        # Output log
        scroll = ScrollView(size_hint=(1, 0.45))
        self.output = TextInput(
            text="Ready — speak or type a command.\n",
            readonly=True,
            multiline=True,
            size_hint_y=None,
            background_color=(0.05, 0.05, 0.10, 1),
            foreground_color=(0.9, 0.95, 1, 1),
            font_size="14sp",
            padding=(8, 8),
        )
        self.output.bind(minimum_height=self.output.setter("height"))
        scroll.add_widget(self.output)
        self.add_widget(scroll)

        # Text input
        self.text_input = TextInput(
            hint_text="Type a command…",
            multiline=False,
            size_hint=(1, None),
            height=50,
            background_color=(0.12, 0.12, 0.18, 1),
            foreground_color=(1, 1, 1, 1),
            cursor_color=(0.4, 0.8, 1, 1),
            font_size="15sp",
            padding=(10, 12),
        )
        self.text_input.bind(on_text_validate=lambda i: self.execute(i.text))
        self.add_widget(self.text_input)

        # Execute + Voice row
        action_row = BoxLayout(size_hint=(1, None), height=58, spacing=8)
        exec_btn = self._btn("Execute", (0.2, 0.55, 0.9, 1))
        exec_btn.bind(on_release=lambda _: self.execute(self.text_input.text))

        self.mic_btn = self._btn("🎙  Voice", (0.15, 0.7, 0.4, 1), font_size="16sp")
        self.mic_btn.bind(on_release=lambda _: self.toggle_voice())

        action_row.add_widget(exec_btn)
        action_row.add_widget(self.mic_btn)
        self.add_widget(action_row)

        # System controls row
        self.add_widget(Label(
            text="System Controls",
            size_hint=(1, None), height=22,
            color=(0.5, 0.5, 0.6, 1), font_size="12sp",
        ))
        ctrl_row = BoxLayout(size_hint=(1, None), height=52, spacing=8)
        for label, key in [("WiFi", "wifi"), ("Bluetooth", "bluetooth"), ("Location", "location")]:
            b = self._btn(label, (0.25, 0.25, 0.35, 1))
            b.bind(on_release=lambda _, k=key: self.toggle_system(k))
            ctrl_row.add_widget(b)
        self.add_widget(ctrl_row)

        # Hot-update button
        upd_btn = self._btn("⬇  Hot-Update Skills", (0.6, 0.3, 0.1, 1))
        upd_btn.size_hint = (1, None)
        upd_btn.height = 48
        upd_btn.bind(on_release=lambda _: self.hot_update())
        self.add_widget(upd_btn)

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _btn(text, color, font_size="15sp"):
        return Button(
            text=text,
            background_normal="",
            background_color=color,
            color=(1, 1, 1, 1),
            font_size=font_size,
        )

    def log(self, msg):
        def _append(dt):
            self.output.text += f"{msg}\n"
            self.output.cursor = (0, len(self.output.text))
        Clock.schedule_once(_append)

    # ------------------------------------------------------------------ #
    #  Module 1 — Execute text command
    # ------------------------------------------------------------------ #

    def execute(self, command):
        command = command.strip()
        if not command:
            return
        self.text_input.text = ""
        self.log(f"» {command}")
        threading.Thread(target=self._run_command, args=(command,), daemon=True).start()

    def _run_command(self, command):
        try:
            result = skills.process(command)
        except Exception as exc:
            result = f"[Error] {exc}"
        self.log(result)

    # ------------------------------------------------------------------ #
    #  Module 2 — Voice Command (STT)
    # ------------------------------------------------------------------ #

    def toggle_voice(self):
        if self.speech.listening:
            self.speech.stop()
            self.mic_btn.background_color = (0.15, 0.7, 0.4, 1)
            self.mic_btn.text = "🎙  Voice"
        else:
            self.log("Listening…")
            self.speech.start()
            self.mic_btn.background_color = (0.85, 0.15, 0.15, 1)
            self.mic_btn.text = "⏹  Stop"

    def on_voice_result(self, text):
        self.log(f"[Voice] {text}")
        Clock.schedule_once(lambda _: setattr(self.text_input, "text", text))
        self.mic_btn.background_color = (0.15, 0.7, 0.4, 1)
        self.mic_btn.text = "🎙  Voice"
        # Auto-execute voice command
        self.execute(text)

    # ------------------------------------------------------------------ #
    #  Module 3 — System Controls
    # ------------------------------------------------------------------ #

    def toggle_system(self, setting):
        result = self.controller.toggle(setting)
        self.log(result)

    # ------------------------------------------------------------------ #
    #  Module 5 — Hot-Update Engine
    # ------------------------------------------------------------------ #

    def hot_update(self):
        self.log("Checking for skills update…")
        threading.Thread(target=self._do_hot_update, daemon=True).start()

    def _do_hot_update(self):
        try:
            result = skills.hot_update()
            self.log(result)
            importlib.reload(skills)
            self.log("Skills module reloaded successfully.")
        except Exception as exc:
            self.log(f"[Update Error] {exc}")


# ------------------------------------------------------------------ #
#  App Entry
# ------------------------------------------------------------------ #

class AIAssistantApp(App):
    def build(self):
        self.title = "AI Assistant"
        return MainLayout()


if __name__ == "__main__":
    AIAssistantApp().run()

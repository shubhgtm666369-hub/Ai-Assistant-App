"""
Module 3 — System Controller
Toggles Android settings (WiFi, Bluetooth, Location) via Intent system.
Uses pyjnius on Android; stubs on other platforms.
"""

from kivy.utils import platform


class SystemController:
    """
    Toggle or open system settings panels via Android Intents.
    Each call fires the relevant Settings Intent so the user can
    enable/disable the feature from the native panel.
    """

    _INTENT_MAP = {
        "wifi":      "android.settings.WIFI_SETTINGS",
        "bluetooth": "android.settings.BLUETOOTH_SETTINGS",
        "location":  "android.settings.LOCATION_SOURCE_SETTINGS",
    }

    def toggle(self, setting: str) -> str:
        key = setting.lower()
        if key not in self._INTENT_MAP:
            return f"[System] Unknown setting: {setting}"

        if platform == "android":
            return self._fire_intent(key)
        else:
            return f"[System stub] Would open {key} settings panel."

    # ------------------------------------------------------------------ #
    #  Android Intent dispatch
    # ------------------------------------------------------------------ #

    def _fire_intent(self, key: str) -> str:
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")

            action = self._INTENT_MAP[key]
            intent = Intent(action)
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            PythonActivity.mActivity.startActivity(intent)
            return f"[System] Opened {key} settings."
        except Exception as exc:
            return f"[System Error] {exc}"

    # ------------------------------------------------------------------ #
    #  Direct WiFi toggle (Android 10+ requires Settings panel)
    # ------------------------------------------------------------------ #

    def get_wifi_state(self) -> str:
        """Returns 'enabled' / 'disabled' / 'unavailable'."""
        if platform != "android":
            return "unavailable"
        try:
            from jnius import autoclass
            Context = autoclass("android.content.Context")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            activity = PythonActivity.mActivity
            wifi_manager = activity.getSystemService(Context.WIFI_SERVICE)
            return "enabled" if wifi_manager.isWifiEnabled() else "disabled"
        except Exception:
            return "unavailable"

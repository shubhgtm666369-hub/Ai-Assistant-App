"""
Module 4 — Permission & Accessibility Manager
Checks and requests Microphone, Location, and Accessibility permissions.
Provides a full Python bridge to AIAssistantAccessibilityService.
"""

from kivy.utils import platform


# ------------------------------------------------------------------ #
#  Runtime permissions
# ------------------------------------------------------------------ #

class PermissionManager:
    """
    Handles Android runtime permission requests.
    Also provides the Python↔Java bridge for the Accessibility Service.
    """

    def request_all(self, callback=None):
        """
        Request all required permissions at startup.
        callback(granted: list[str]) is called on completion.
        """
        if platform == "android":
            self._request_android(callback)
        else:
            if callback:
                callback(["microphone", "location", "internet"])

    def _request_android(self, callback=None):
        try:
            from android.permissions import request_permissions, Permission

            perms = [
                Permission.RECORD_AUDIO,
                Permission.ACCESS_FINE_LOCATION,
                Permission.ACCESS_COARSE_LOCATION,
                Permission.INTERNET,
                Permission.WRITE_EXTERNAL_STORAGE,
                Permission.READ_EXTERNAL_STORAGE,
            ]

            def _on_result(permissions, grant_results):
                granted = [p for p, g in zip(permissions, grant_results) if g]
                if callback:
                    callback(granted)

            request_permissions(perms, _on_result)
        except Exception as exc:
            if callback:
                callback([])

    # ---------------------------------------------------------------- #
    #  Accessibility Service status
    # ---------------------------------------------------------------- #

    def is_accessibility_enabled(self) -> bool:
        """
        Returns True if AIAssistantAccessibilityService is enabled.
        Checks both the Android Settings string and the service's own
        isRunning() flag via pyjnius.
        """
        if platform != "android":
            return False
        try:
            from jnius import autoclass
            # Check the static flag on the Java service
            Svc = autoclass(
                "org.aiassistant.AIAssistantAccessibilityService"
            )
            return bool(Svc.isRunning())
        except Exception:
            # Fall back to Settings.Secure string check
            return self._check_settings_string()

    def _check_settings_string(self) -> bool:
        try:
            from jnius import autoclass
            Settings = autoclass("android.provider.Settings")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            activity = PythonActivity.mActivity
            resolver = activity.getContentResolver()
            enabled = Settings.Secure.getString(
                resolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
            )
            pkg = activity.getPackageName()
            return bool(enabled and pkg in enabled)
        except Exception:
            return False

    def open_accessibility_settings(self):
        """Opens the Accessibility settings screen."""
        if platform != "android":
            return
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Settings = autoclass("android.provider.Settings")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            PythonActivity.mActivity.startActivity(intent)
        except Exception:
            pass


# ------------------------------------------------------------------ #
#  Python bridge to AIAssistantAccessibilityService
#
#  These functions call the Java static methods via pyjnius.
#  They are thin wrappers — skills.py calls them, keeping the
#  accessibility logic in one place.
# ------------------------------------------------------------------ #

class AccessibilityBridge:
    """
    Python interface to the running AIAssistantAccessibilityService.
    All methods are safe no-ops if the service isn't enabled.
    """

    _SVC_CLASS = "org.aiassistant.AIAssistantAccessibilityService"

    def _svc(self):
        if platform != "android":
            return None
        try:
            from jnius import autoclass
            Svc = autoclass(self._SVC_CLASS)
            return Svc if Svc.isRunning() else None
        except Exception:
            return None

    def click_by_text(self, text: str) -> bool:
        svc = self._svc()
        if svc:
            svc.clickByText(text)
            return True
        return False

    def click_by_description(self, desc: str) -> bool:
        svc = self._svc()
        if svc:
            svc.clickByDescription(desc)
            return True
        return False

    def input_text(self, text: str) -> bool:
        svc = self._svc()
        if svc:
            svc.inputText(text)
            return True
        return False

    def scroll_down(self) -> bool:
        svc = self._svc()
        if svc:
            svc.scrollDown()
            return True
        return False

    def scroll_up(self) -> bool:
        svc = self._svc()
        if svc:
            svc.scrollUp()
            return True
        return False

    def press_back(self) -> bool:
        svc = self._svc()
        if svc:
            svc.pressBack()
            return True
        return False

    def press_home(self) -> bool:
        svc = self._svc()
        if svc:
            svc.pressHome()
            return True
        return False

    def press_recents(self) -> bool:
        svc = self._svc()
        if svc:
            svc.pressRecents()
            return True
        return False


# ------------------------------------------------------------------ #
#  Manifest XML reference (injected by buildozer.spec)
# ------------------------------------------------------------------ #

ACCESSIBILITY_MANIFEST = """
<!-- Injected into <application> in AndroidManifest.xml by buildozer.spec -->

<service
    android:name="org.aiassistant.AIAssistantAccessibilityService"
    android:label="AI Assistant Accessibility"
    android:permission="android.permission.BIND_ACCESSIBILITY_SERVICE"
    android:exported="true">
    <intent-filter>
        <action android:name="android.accessibilityservice.AccessibilityService" />
    </intent-filter>
    <meta-data
        android:name="android.accessibilityservice"
        android:resource="@xml/accessibility_service_config" />
</service>
"""

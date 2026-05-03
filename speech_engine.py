"""
Module 2 — Speech-to-Text Engine
Uses Android's built-in SpeechRecognizer via pyjnius.
Falls back to a no-op stub on non-Android platforms.
"""

from kivy.utils import platform
import threading


class SpeechEngine:
    """
    Wraps Android SpeechRecognizer (via pyjnius / android.speech).
    on_result(text)  — called with recognised text.
    on_error(msg)    — called with error string.
    """

    def __init__(self, on_result=None, on_error=None):
        self.on_result = on_result or (lambda t: None)
        self.on_error = on_error or (lambda m: None)
        self.listening = False
        self._recognizer = None

        if platform == "android":
            self._init_android()

    # ------------------------------------------------------------------ #
    #  Android Initialisation
    # ------------------------------------------------------------------ #

    def _init_android(self):
        try:
            from jnius import autoclass, cast, PythonJavaClass, java_method
            from android.runnable import run_on_ui_thread

            SpeechRecognizer = autoclass("android.speech.SpeechRecognizer")
            RecognitionListener = autoclass("android.speech.RecognitionListener")
            Intent = autoclass("android.content.Intent")
            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")

            self._SpeechRecognizer = SpeechRecognizer
            self._RecognizerIntent = RecognizerIntent
            self._Intent = Intent
            self._activity = PythonActivity.mActivity

            # Build a Python listener that implements RecognitionListener
            engine_ref = self  # closure capture

            class _Listener(PythonJavaClass):
                __javainterfaces__ = ["android/speech/RecognitionListener"]
                __javacontext__ = "app"

                @java_method("(Ljava/util/ArrayList;)V")
                def onResults(self, results):
                    matches = results.get(
                        self._SpeechRecognizer.RESULTS_RECOGNITION
                    )
                    if matches and matches.size() > 0:
                        text = str(matches.get(0))
                        engine_ref.listening = False
                        engine_ref.on_result(text)

                @java_method("(I)V")
                def onError(self, errorCode):
                    engine_ref.listening = False
                    engine_ref.on_error(f"STT error code: {errorCode}")

                @java_method("()V")
                def onBeginningOfSpeech(self): pass

                @java_method("()V")
                def onEndOfSpeech(self): pass

                @java_method("(Landroid/os/Bundle;)V")
                def onReadyForSpeech(self, params): pass

                @java_method("([B)V")
                def onBufferReceived(self, buf): pass

                @java_method("(IF)V")
                def onRmsChanged(self, rmsdB, unused): pass

                @java_method("(Landroid/os/Bundle;)V")
                def onPartialResults(self, results): pass

                @java_method("(ILandroid/os/Bundle;)V")
                def onEvent(self, eventType, params): pass

            self._listener = _Listener()

            @run_on_ui_thread
            def _create_recognizer():
                self._recognizer = SpeechRecognizer.createSpeechRecognizer(
                    self._activity
                )
                self._recognizer.setRecognitionListener(self._listener)

            _create_recognizer()
            self._run_on_ui_thread = run_on_ui_thread

        except Exception as exc:
            self.on_error(f"[STT init failed] {exc}")

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def start(self):
        if self.listening:
            return
        self.listening = True

        if platform == "android" and self._recognizer:
            self._start_android()
        else:
            # Desktop fallback — simulate after 2 s
            threading.Timer(2.0, lambda: self._fallback_result()).start()

    def stop(self):
        self.listening = False
        if platform == "android" and self._recognizer:
            try:
                self._recognizer.stopListening()
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    #  Internal
    # ------------------------------------------------------------------ #

    def _start_android(self):
        try:
            Intent = self._Intent
            RecognizerIntent = self._RecognizerIntent

            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(
                RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM,
            )
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)

            @self._run_on_ui_thread
            def _listen():
                self._recognizer.startListening(intent)

            _listen()
        except Exception as exc:
            self.listening = False
            self.on_error(f"[STT start failed] {exc}")

    def _fallback_result(self):
        """Desktop stub — pretends the user said 'help'."""
        self.listening = False
        self.on_result("[Desktop stub] help")

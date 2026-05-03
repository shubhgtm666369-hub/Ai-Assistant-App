[app]

# Application metadata
title = AI Assistant
package.name = aiassistant
package.domain = org.aiassistant
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,xml,java

# App version
version = 1.0.0

# Entry point
source.main = main.py

# Requirements
# requests is NOT listed here — we use urllib (stdlib) for LLM calls
# so there are no extra network deps to compile for Android.
requirements = python3,kivy==2.3.0,pyjnius,android

# Orientation
orientation = portrait

# Android API levels
android.api = 33
android.minapi = 26
android.ndk = 25b
android.sdk = 33

# Java source directory — Buildozer compiles *.java files found here
# and includes them in the APK. AIAssistantAccessibilityService.java
# lives at src/org/aiassistant/ matching its package declaration.
android.add_src = src

# Permissions declared in the manifest
android.permissions =
    RECORD_AUDIO,
    ACCESS_FINE_LOCATION,
    ACCESS_COARSE_LOCATION,
    INTERNET,
    WRITE_EXTERNAL_STORAGE,
    READ_EXTERNAL_STORAGE,
    CHANGE_WIFI_STATE,
    ACCESS_WIFI_STATE,
    BLUETOOTH,
    BLUETOOTH_ADMIN,
    BLUETOOTH_CONNECT,
    BIND_ACCESSIBILITY_SERVICE

# Extra Java classes / services in the manifest
android.add_activities = org.kivy.android.PythonActivity

# Manifest template extras — injects the AccessibilityService declaration
# (Buildozer appends this block inside <application>)
android.manifest_intent_filters =
    <service
        android:name="org.aiassistant.AIAssistantAccessibilityService"
        android:label="AI Assistant"
        android:permission="android.permission.BIND_ACCESSIBILITY_SERVICE"
        android:exported="true">
        <intent-filter>
            <action android:name="android.accessibilityservice.AccessibilityService" />
        </intent-filter>
        <meta-data
            android:name="android.accessibilityservice"
            android:resource="@xml/accessibility_service_config" />
    </service>

# Place accessibility_service_config.xml in res/xml/ during build
android.add_assets = accessibility_service_config.xml:res/xml/accessibility_service_config.xml

# Presplash and icon (replace with your images)
# presplash.filename = %(source.dir)s/data/presplash.png
# icon.filename      = %(source.dir)s/data/icon.png

# Android arch — arm64-v8a covers all modern devices
android.archs = arm64-v8a

# Enable logcat output during development
android.logcat_filters = *:S python:D

# Buildozer log level (0 = silent, 2 = verbose)
log_level = 1

# Build output directory
bin_dir = ./bin

[buildozer]
# Buildozer internal working directory
build_dir = ./.buildozer

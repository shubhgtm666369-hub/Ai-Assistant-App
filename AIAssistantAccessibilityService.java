package org.aiassistant;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.atomic.AtomicReference;

/**
 * AIAssistantAccessibilityService
 *
 * Full Android AccessibilityService that lets the Python layer (via pyjnius)
 * queue UI actions:  click by text, click by content-description, scroll,
 * type text, and perform global actions (Back / Home / Recents).
 *
 * Bridge pattern:
 *   Python  ──(pyjnius static call)──▶  ActionQueue.enqueue(Action)
 *   Service ──(onAccessibilityEvent)──▶  drains queue and executes actions
 *
 * Registered in AndroidManifest.xml via buildozer.spec manifest template.
 */
public class AIAssistantAccessibilityService extends AccessibilityService {

    private static final String TAG = "AIAssistantA11y";

    // ---------------------------------------------------------------- //
    //  Static action queue — written by Python, drained by the service  //
    // ---------------------------------------------------------------- //

    public static final class Action {
        public static final int CLICK_TEXT  = 1;
        public static final int CLICK_DESC  = 2;
        public static final int INPUT_TEXT  = 3;
        public static final int SCROLL_DOWN = 4;
        public static final int SCROLL_UP   = 5;
        public static final int GLOBAL_BACK    = 10;
        public static final int GLOBAL_HOME    = 11;
        public static final int GLOBAL_RECENTS = 12;

        public final int    type;
        public final String payload;  // text / description / input value

        public Action(int type, String payload) {
            this.type    = type;
            this.payload = payload != null ? payload : "";
        }
    }

    /** Thread-safe queue Python writes to via pyjnius. */
    private static final ConcurrentLinkedQueue<Action> sActionQueue =
            new ConcurrentLinkedQueue<>();

    /** Singleton reference so Python can call instance methods if needed. */
    private static AIAssistantAccessibilityService sInstance;

    // ---------------------------------------------------------------- //
    //  Python-callable static API                                        //
    // ---------------------------------------------------------------- //

    /** Queue a click on the node whose text matches {@code text}. */
    public static void clickByText(String text) {
        sActionQueue.add(new Action(Action.CLICK_TEXT, text));
        Log.d(TAG, "Queued clickByText: " + text);
    }

    /** Queue a click on the node whose contentDescription matches {@code desc}. */
    public static void clickByDescription(String desc) {
        sActionQueue.add(new Action(Action.CLICK_DESC, desc));
        Log.d(TAG, "Queued clickByDescription: " + desc);
    }

    /** Queue typing {@code text} into the currently focused field. */
    public static void inputText(String text) {
        sActionQueue.add(new Action(Action.INPUT_TEXT, text));
        Log.d(TAG, "Queued inputText: " + text);
    }

    public static void scrollDown()    { sActionQueue.add(new Action(Action.SCROLL_DOWN, "")); }
    public static void scrollUp()      { sActionQueue.add(new Action(Action.SCROLL_UP,   "")); }
    public static void pressBack()     { sActionQueue.add(new Action(Action.GLOBAL_BACK,    "")); }
    public static void pressHome()     { sActionQueue.add(new Action(Action.GLOBAL_HOME,    "")); }
    public static void pressRecents()  { sActionQueue.add(new Action(Action.GLOBAL_RECENTS, "")); }

    /** Returns true if the service is running. */
    public static boolean isRunning() { return sInstance != null; }

    // ---------------------------------------------------------------- //
    //  Screen-reading — Python-callable static API                       //
    // ---------------------------------------------------------------- //

    /**
     * Synchronously dumps every visible text and content-description on
     * the active window into a single newline-separated string.
     *
     * Format per node (tab-separated):
     *   [TEXT|DESC|EDIT|BTN]  <value>  [clickable]  [editable]
     *
     * Returns an empty string when the service is not running or the
     * window is unavailable.  Called from Python via pyjnius:
     *
     *   Svc = autoclass("org.aiassistant.AIAssistantAccessibilityService")
     *   screen_text = Svc.getScreenText()
     */
    public static String getScreenText() {
        if (sInstance == null) return "";
        try {
            AccessibilityNodeInfo root = sInstance.getRootInActiveWindow();
            if (root == null) return "";
            return sInstance.dumpNodeTree(root);
        } catch (Exception e) {
            Log.w(TAG, "getScreenText error: " + e.getMessage());
            return "";
        }
    }

    /**
     * Returns a list of all clickable element labels on screen.
     * Useful for giving the LLM a compact menu of tappable items.
     */
    public static String getClickableLabels() {
        if (sInstance == null) return "";
        try {
            AccessibilityNodeInfo root = sInstance.getRootInActiveWindow();
            if (root == null) return "";
            return sInstance.collectClickableLabels(root);
        } catch (Exception e) {
            return "";
        }
    }

    /**
     * Captures the package name of the app currently in the foreground.
     */
    public static String getForegroundPackage() {
        if (sInstance == null) return "";
        try {
            AccessibilityNodeInfo root = sInstance.getRootInActiveWindow();
            if (root == null) return "";
            CharSequence pkg = root.getPackageName();
            return pkg != null ? pkg.toString() : "";
        } catch (Exception e) {
            return "";
        }
    }

    // ---------------------------------------------------------------- //
    //  Service lifecycle                                                  //
    // ---------------------------------------------------------------- //

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        sInstance = this;

        AccessibilityServiceInfo info = new AccessibilityServiceInfo();
        info.eventTypes =
                AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED |
                AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED |
                AccessibilityEvent.TYPE_VIEW_CLICKED           |
                AccessibilityEvent.TYPE_VIEW_FOCUSED;
        info.feedbackType = AccessibilityServiceInfo.FEEDBACK_GENERIC;
        info.notificationTimeout = 100;
        info.flags =
                AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOW_CONTENT |
                AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS                     |
                AccessibilityServiceInfo.DEFAULT;
        setServiceInfo(info);

        Log.i(TAG, "AIAssistantAccessibilityService connected.");
    }

    @Override
    public void onDestroy() {
        super.onDestroy();
        sInstance = null;
        Log.i(TAG, "AIAssistantAccessibilityService destroyed.");
    }

    // ---------------------------------------------------------------- //
    //  Event handler — drain action queue on every window change         //
    // ---------------------------------------------------------------- //

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // Drain the queue on every event so actions execute promptly
        Action action;
        while ((action = sActionQueue.poll()) != null) {
            executeAction(action);
        }
    }

    @Override
    public void onInterrupt() {
        Log.w(TAG, "Service interrupted.");
    }

    // ---------------------------------------------------------------- //
    //  Action execution                                                   //
    // ---------------------------------------------------------------- //

    private void executeAction(Action action) {
        switch (action.type) {
            case Action.CLICK_TEXT:
                performClickByText(action.payload);
                break;
            case Action.CLICK_DESC:
                performClickByDescription(action.payload);
                break;
            case Action.INPUT_TEXT:
                performInputText(action.payload);
                break;
            case Action.SCROLL_DOWN:
                performScroll(false);
                break;
            case Action.SCROLL_UP:
                performScroll(true);
                break;
            case Action.GLOBAL_BACK:
                performGlobalAction(GLOBAL_ACTION_BACK);
                break;
            case Action.GLOBAL_HOME:
                performGlobalAction(GLOBAL_ACTION_HOME);
                break;
            case Action.GLOBAL_RECENTS:
                performGlobalAction(GLOBAL_ACTION_RECENTS);
                break;
            default:
                Log.w(TAG, "Unknown action type: " + action.type);
        }
    }

    // ---------------------------------------------------------------- //
    //  Node finders                                                       //
    // ---------------------------------------------------------------- //

    /**
     * BFS through the accessibility node tree to find all nodes whose
     * visible text contains {@code query} (case-insensitive).
     */
    private AccessibilityNodeInfo findNodeByText(
            AccessibilityNodeInfo root, String query) {
        if (root == null) return null;
        Deque<AccessibilityNodeInfo> queue = new ArrayDeque<>();
        queue.add(root);

        while (!queue.isEmpty()) {
            AccessibilityNodeInfo node = queue.poll();
            CharSequence text = node.getText();
            if (text != null &&
                    text.toString().toLowerCase().contains(query.toLowerCase())) {
                return node;
            }
            for (int i = 0; i < node.getChildCount(); i++) {
                AccessibilityNodeInfo child = node.getChild(i);
                if (child != null) queue.add(child);
            }
        }
        return null;
    }

    private AccessibilityNodeInfo findNodeByDescription(
            AccessibilityNodeInfo root, String query) {
        if (root == null) return null;
        Deque<AccessibilityNodeInfo> queue = new ArrayDeque<>();
        queue.add(root);

        while (!queue.isEmpty()) {
            AccessibilityNodeInfo node = queue.poll();
            CharSequence desc = node.getContentDescription();
            if (desc != null &&
                    desc.toString().toLowerCase().contains(query.toLowerCase())) {
                return node;
            }
            for (int i = 0; i < node.getChildCount(); i++) {
                AccessibilityNodeInfo child = node.getChild(i);
                if (child != null) queue.add(child);
            }
        }
        return null;
    }

    // ---------------------------------------------------------------- //
    //  Action implementations                                             //
    // ---------------------------------------------------------------- //

    private void performClickByText(String text) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) {
            Log.w(TAG, "clickByText: no active window");
            return;
        }
        AccessibilityNodeInfo target = findNodeByText(root, text);
        if (target != null) {
            // Walk up to find a clickable ancestor if the node itself isn't clickable
            AccessibilityNodeInfo clickable = findClickableAncestor(target);
            if (clickable != null) {
                boolean ok = clickable.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                Log.d(TAG, "clickByText '" + text + "' → " + ok);
            } else {
                Log.w(TAG, "clickByText: node not clickable: " + text);
            }
        } else {
            Log.w(TAG, "clickByText: node not found: " + text);
        }
    }

    private void performClickByDescription(String desc) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return;
        AccessibilityNodeInfo target = findNodeByDescription(root, desc);
        if (target != null) {
            AccessibilityNodeInfo clickable = findClickableAncestor(target);
            if (clickable != null) {
                boolean ok = clickable.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                Log.d(TAG, "clickByDescription '" + desc + "' → " + ok);
            }
        } else {
            Log.w(TAG, "clickByDescription: node not found: " + desc);
        }
    }

    private void performInputText(String text) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return;
        // Find the focused editable field
        AccessibilityNodeInfo focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (focused == null) {
            // Fall back to first editable field
            focused = findFirstEditable(root);
        }
        if (focused != null) {
            Bundle args = new Bundle();
            args.putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
            boolean ok = focused.performAction(
                AccessibilityNodeInfo.ACTION_SET_TEXT, args);
            Log.d(TAG, "inputText '" + text + "' → " + ok);
        } else {
            Log.w(TAG, "inputText: no editable field found");
        }
    }

    private void performScroll(boolean up) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return;
        AccessibilityNodeInfo scrollable = findScrollable(root);
        if (scrollable != null) {
            int action = up
                ? AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD
                : AccessibilityNodeInfo.ACTION_SCROLL_FORWARD;
            boolean ok = scrollable.performAction(action);
            Log.d(TAG, "scroll " + (up ? "up" : "down") + " → " + ok);
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            // Gesture-based scroll as fallback
            Path path = new Path();
            if (up) {
                path.moveTo(540, 400); path.lineTo(540, 1400);
            } else {
                path.moveTo(540, 1400); path.lineTo(540, 400);
            }
            GestureDescription.Builder builder = new GestureDescription.Builder();
            builder.addStroke(new GestureDescription.StrokeDescription(path, 0, 300));
            dispatchGesture(builder.build(), null, null);
        }
    }

    // ---------------------------------------------------------------- //
    //  Tree-walking utilities                                             //
    // ---------------------------------------------------------------- //

    private AccessibilityNodeInfo findClickableAncestor(AccessibilityNodeInfo node) {
        AccessibilityNodeInfo current = node;
        while (current != null) {
            if (current.isClickable()) return current;
            current = current.getParent();
        }
        return null;
    }

    private AccessibilityNodeInfo findFirstEditable(AccessibilityNodeInfo root) {
        if (root == null) return null;
        if (root.isEditable()) return root;
        for (int i = 0; i < root.getChildCount(); i++) {
            AccessibilityNodeInfo result = findFirstEditable(root.getChild(i));
            if (result != null) return result;
        }
        return null;
    }

    private AccessibilityNodeInfo findScrollable(AccessibilityNodeInfo root) {
        if (root == null) return null;
        if (root.isScrollable()) return root;
        for (int i = 0; i < root.getChildCount(); i++) {
            AccessibilityNodeInfo result = findScrollable(root.getChild(i));
            if (result != null) return result;
        }
        return null;
    }

    // ---------------------------------------------------------------- //
    //  Screen-dump helpers                                               //
    // ---------------------------------------------------------------- //

    /**
     * BFS traversal that builds a structured text dump of the node tree.
     * Deduplicated — the same string won't appear twice in a row.
     */
    private String dumpNodeTree(AccessibilityNodeInfo root) {
        StringBuilder sb = new StringBuilder();
        LinkedHashSet<String> seen = new LinkedHashSet<>();
        Deque<AccessibilityNodeInfo> queue = new ArrayDeque<>();
        queue.add(root);

        while (!queue.isEmpty()) {
            AccessibilityNodeInfo node = queue.poll();
            if (node == null) continue;

            String text  = node.getText() != null
                    ? node.getText().toString().trim() : "";
            String desc  = node.getContentDescription() != null
                    ? node.getContentDescription().toString().trim() : "";
            String cls   = node.getClassName() != null
                    ? node.getClassName().toString() : "";

            // Determine node kind label
            String kind;
            if (cls.endsWith("Button") || cls.endsWith("ImageButton")) {
                kind = "BTN";
            } else if (cls.endsWith("EditText")) {
                kind = "EDIT";
            } else if (!text.isEmpty()) {
                kind = "TEXT";
            } else if (!desc.isEmpty()) {
                kind = "DESC";
            } else {
                // No useful content — still enqueue children
                for (int i = 0; i < node.getChildCount(); i++) {
                    queue.add(node.getChild(i));
                }
                continue;
            }

            // Build the line
            String value = !text.isEmpty() ? text : desc;
            if (value.isEmpty()) {
                for (int i = 0; i < node.getChildCount(); i++) {
                    queue.add(node.getChild(i));
                }
                continue;
            }

            String extras = "";
            if (node.isClickable()) extras += " [clickable]";
            if (node.isEditable())  extras += " [editable]";
            if (node.isChecked())   extras += " [checked]";

            String line = "[" + kind + "] " + value + extras;
            if (!seen.contains(line)) {
                seen.add(line);
                sb.append(line).append("\n");
            }

            for (int i = 0; i < node.getChildCount(); i++) {
                queue.add(node.getChild(i));
            }
        }
        return sb.toString().trim();
    }

    /**
     * Returns only the clickable element labels, one per line.
     * Compact format for feeding the LLM a short action menu.
     */
    private String collectClickableLabels(AccessibilityNodeInfo root) {
        StringBuilder sb = new StringBuilder();
        LinkedHashSet<String> seen = new LinkedHashSet<>();
        Deque<AccessibilityNodeInfo> queue = new ArrayDeque<>();
        queue.add(root);

        while (!queue.isEmpty()) {
            AccessibilityNodeInfo node = queue.poll();
            if (node == null) continue;

            if (node.isClickable()) {
                String text = node.getText() != null
                        ? node.getText().toString().trim() : "";
                String desc = node.getContentDescription() != null
                        ? node.getContentDescription().toString().trim() : "";
                String label = !text.isEmpty() ? text : desc;
                if (!label.isEmpty() && !seen.contains(label)) {
                    seen.add(label);
                    sb.append(label).append("\n");
                }
            }
            for (int i = 0; i < node.getChildCount(); i++) {
                queue.add(node.getChild(i));
            }
        }
        return sb.toString().trim();
    }
}

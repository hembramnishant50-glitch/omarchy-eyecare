import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons

// Long-lived Omarchy EyeCare shell service.
// Runs the bundled Python backend daemon directly from the plugin folder (no
// install script or systemd unit required), connects over `cli/eyecare watch`
// (AF_UNIX stream), queues analytics/media queries safely, reports Wayland
// IdleMonitor transitions, hosts the multi-monitor BreakOverlay with
// daemon-death auto-dismiss watchdog, and exposes IPC for the CLI.
Item {
  id: root

  property var shell: null
  property var manifest: null

  readonly property string pluginDir: {
    var u = String(Qt.resolvedUrl("."))
    if (u.indexOf("file://") === 0) u = u.slice(7)
    u = decodeURIComponent(u)
    return u.replace(/\/+$/, "")
  }
  readonly property string pythonBin: "python3"
  readonly property string cliBin: pluginDir + "/cli/eyecare"

  property bool connected: false
  property real lastHeartbeatMs: 0
  property string toastText: ""
  property bool toastVisible: false
  property var mediaPlayers: []

  property var eyeState: ({
    phase: "offline",
    work_remaining: 1200,
    work_total: 1200,
    break_remaining: 0,
    break_total: 20,
    break_mode: "strict",
    auto_lock: true,
    use_system_lock: false,
    manual_paused: false,
    is_idle: false,
    is_locked: false,
    paused_media: [],
    completion_message: "",
    time_str: "",
    settings: {
      work_duration: 1200,
      break_duration: 20,
      break_mode: "strict",
      auto_lock: true,
      overlay_opacity: 84,
      use_system_lock: false,
      auto_pause_media: true,
      auto_resume_media: true,
      media_mute_fallback: true,
      notifications_enabled: true,
      sound_enabled: true,
      idle_detection: true,
      idle_timeout_seconds: 120,
      idle_behavior: "pause",
      continue_when_idle: false,
      startup_enabled: true,
      daily_goal: 15,
      pre_warning_seconds: 300,
      warning_seconds: 60,
      postpone_seconds: 180,
      schedule_enabled: false,
      schedule_start: "09:00",
      schedule_end: "18:00",
      theme: "omarchy"
    },
    today: {
      total_work_time: 0,
      completed_breaks: 0,
      skipped_breaks: 0,
      missed_breaks: 0,
      total_break_time: 0,
      compliance: 0,
      daily_goal: 15,
      health_status: "No Activity",
      hourly_work: [],
      hourly_breaks: [],
      timeline: []
    }
  })
  property var analyticsData: ({})
  property bool analyticsLoading: false
  property var _pendingAnalytics: null

  property bool completingBanner: false
  property bool previewActive: false
  property string _lastPhase: "offline"

  readonly property bool overlayShouldShow: {
    if (previewActive) return true
    if (!connected) return false
    if (completingBanner) return true
    if (eyeState.phase !== "break") return false
    if (eyeState.auto_lock === false) return false
    if (eyeState.break_mode === "reminder") return false
    return true
  }

  function showToast(msg) {
    toastText = String(msg || "")
    toastVisible = toastText !== ""
    if (toastVisible) toastTimer.restart()
  }

  Timer {
    id: toastTimer
    interval: 2600
    repeat: false
    onTriggered: root.toastVisible = false
  }

  // Managed foreground daemon (only launched when no daemon is already connected)
  Process {
    id: daemonProc
    command: [root.pythonBin, "-B", root.cliBin, "daemon"]
    running: false

    onExited: function(exitCode) {
      if (exitCode !== 0 && !root.connected) {
        daemonStartTimer.interval = 2000
        daemonStartTimer.restart()
      }
    }
  }

  Timer {
    id: daemonStartTimer
    interval: 800
    repeat: false
    onTriggered: {
      if (!root.connected && !daemonProc.running) {
        daemonProc.running = true
      }
    }
  }

  Component.onCompleted: daemonStartTimer.start()

  // Persistent stream bridge to daemon AF_UNIX socket
  Process {
    id: watchProc
    command: [root.pythonBin, "-B", root.cliBin, "watch"]
    running: true

    stdout: SplitParser {
      onRead: function(line) {
        var trimmed = (line || "").trim()
        if (trimmed === "") return
        try {
          const msg = JSON.parse(trimmed)
          const payload = (msg && msg.event === "state" && msg.data) ? msg.data : msg
          if (!payload || typeof payload !== "object" || !payload.phase) return
          const prev = root._lastPhase
          root._lastPhase = String(payload.phase)
          root.eyeState = payload
          root.connected = true
          root.lastHeartbeatMs = Date.now()

          if (prev === "break" && payload.phase !== "break" && payload.completion_message) {
            root.completingBanner = true
            completeBannerTimer.restart()
          }
        } catch (e) {
          // Ignore malformed line
        }
      }
    }

    onExited: function() {
      root.connected = false
      root.completingBanner = false
      reconnectTimer.restart()
    }
  }

  Timer {
    id: reconnectTimer
    interval: 1500
    repeat: false
    onTriggered: {
      if (!watchProc.running) watchProc.running = true
    }
  }

  Timer {
    id: watchdogTimer
    interval: 3000
    running: true
    repeat: true
    onTriggered: {
      if (root.connected && (Date.now() - root.lastHeartbeatMs) > 8000) {
        root.connected = false
        root.completingBanner = false
      }
    }
  }

  Timer {
    id: completeBannerTimer
    interval: 2200
    repeat: false
    onTriggered: root.completingBanner = false
  }

  // Wayland ext-idle-notify-v1 integration via Quickshell's IdleMonitor
  IdleMonitor {
    id: idleMonitor
    enabled: root.connected && !!(root.eyeState.settings && root.eyeState.settings.idle_detection !== false)
    timeout: Math.max(15, Number(root.eyeState.settings && root.eyeState.settings.idle_timeout_seconds) || 120)
    respectInhibitors: false
    onIsIdleChanged: {
      root.sendCommand(isIdle ? "idle-on" : "idle-off", null, "")
    }
  }

  function sendCommand(cmd, jsonArg, feedbackMsg) {
    var argv = [root.pythonBin, "-B", root.cliBin, String(cmd)]
    if (jsonArg !== null && jsonArg !== undefined) {
      argv.push(typeof jsonArg === "string" ? jsonArg : JSON.stringify(jsonArg))
    }
    Quickshell.execDetached(argv)
    if (feedbackMsg) showToast(feedbackMsg)
  }

  function startBreakNow() { sendCommand("break", null, "Starting eye break…") }
  function pauseMonitoring() { sendCommand("pause", null, "Monitoring paused") }
  function resumeMonitoring() { sendCommand("resume", null, "Monitoring resumed") }
  function togglePause() {
    var willPause = !(eyeState && eyeState.manual_paused)
    sendCommand("toggle-pause", null, willPause ? "Monitoring paused" : "Monitoring resumed")
  }
  function skipBreak() {
    completingBanner = false
    sendCommand("skip", null, "Break skipped")
  }
  function postponeBreak() { sendCommand("postpone", null, "Break postponed") }
  function extendBreak(deltaSec) {
    var d = Math.round(Number(deltaSec) || 20)
    sendCommand("extend-break", String(d), "")
  }
  function restartTimer() { sendCommand("restart-timer", null, "Work timer restarted") }
  function resetTodayStats() {
    sendCommand("reset-today", null, "Today's statistics reset")
    Qt.callLater(function() { fetchAnalytics("today", "", "") })
  }
  function clearHistory() {
    sendCommand("clear-history", null, "All history cleared")
    Qt.callLater(function() { fetchAnalytics("7d", "", "") })
  }
  function updateSettings(patch) {
    // Optimistically reflect in local settings so toggles feel instantaneous
    if (eyeState && eyeState.settings && patch && typeof patch === "object") {
      const nextState = JSON.parse(JSON.stringify(eyeState))
      for (const k in patch) {
        if (Object.prototype.hasOwnProperty.call(patch, k)) {
          nextState.settings[k] = patch[k]
        }
      }
      eyeState = nextState
    }
    sendCommand("set-json", patch, "Settings saved")
  }
  function testNotification() {
    sendCommand("test-notification", null, "Test notification sent")
  }
  function pauseMediaNow() {
    sendCommand("media-pause", null, "Media paused")
    mediaRefreshTimer.restart()
  }
  function resumeMediaNow() {
    sendCommand("media-resume", null, "Media resumed")
    mediaRefreshTimer.restart()
  }
  function toggleMediaPlayer(busName) {
    if (!busName) return
    sendCommand("media-toggle", String(busName), "Toggled playback")
    mediaRefreshTimer.restart()
  }

  Timer {
    id: mediaRefreshTimer
    interval: 450
    repeat: false
    onTriggered: root.refreshMediaPlayers()
  }

  function openDashboard(tabName) {
    if (shell && typeof shell.summon === "function") {
      shell.summon("io.github.hembramnishant50-glitch.omarchy-eyecare", JSON.stringify({ tab: tabName || "today" }))
    }
  }

  // Queued Analytics fetcher — safe against rapid tab/range clicks
  Process {
    id: analyticsProc
    stdout: StdioCollector {
      id: analyticsCollector
      onStreamFinished: {
        try {
          const parsed = JSON.parse(analyticsCollector.text || "{}")
          if (parsed && typeof parsed === "object" && parsed.days) {
            root.analyticsData = parsed
          }
        } catch (e) {}
      }
    }
    onExited: function() {
      root.analyticsLoading = false
      if (root._pendingAnalytics) {
        const next = root._pendingAnalytics
        root._pendingAnalytics = null
        root._runAnalytics(next.rangeKey, next.startIso, next.endIso)
      }
    }
  }

  function _runAnalytics(rangeKey, startIso, endIso) {
    var args = [root.pythonBin, "-B", root.cliBin, "analytics", "--json", "--range", String(rangeKey || "7d")]
    if (rangeKey === "custom" && startIso && endIso) {
      args.push("--start", String(startIso), "--end", String(endIso))
    }
    root.analyticsLoading = true
    analyticsProc.command = args
    analyticsProc.running = true
  }

  function fetchAnalytics(rangeKey, startIso, endIso) {
    if (analyticsProc.running) {
      root._pendingAnalytics = { rangeKey: rangeKey, startIso: startIso, endIso: endIso }
      return
    }
    root._runAnalytics(rangeKey, startIso, endIso)
  }

  // MPRIS Media player detector for Settings view
  Process {
    id: mediaProc
    command: [root.pythonBin, "-B", root.cliBin, "media"]
    stdout: StdioCollector {
      id: mediaCollector
      onStreamFinished: {
        try {
          const parsed = JSON.parse(mediaCollector.text || "[]")
          if (Array.isArray(parsed)) root.mediaPlayers = parsed
        } catch (e) {}
      }
    }
  }

  function refreshMediaPlayers() {
    if (!mediaProc.running) mediaProc.running = true
  }

  // Multi-monitor Break Overlay
  BreakOverlay {
    id: breakOverlay
    active: root.overlayShouldShow
    completing: root.completingBanner && !root.previewActive
    isPreview: root.previewActive
    breakRemaining: root.previewActive ? 14 : (Number(root.eyeState.break_remaining) || 0)
    breakTotal: root.previewActive ? 20 : (Number(root.eyeState.break_total) || 20)
    breakBaseTotal: root.previewActive ? 20 : (Number(root.eyeState.break_base_total) || Number(root.eyeState.break_total) || 20)
    workDuration: Number(root.eyeState.work_total) || 1200
    breakMode: String(root.eyeState.break_mode || "strict")
    overlayOpacity: Number(root.eyeState.settings && root.eyeState.settings.overlay_opacity !== undefined ? root.eyeState.settings.overlay_opacity : 84)
    pausedMedia: root.previewActive ? [] : (root.eyeState.paused_media || [])
    timeStr: String(root.eyeState.time_str || "")
    onPostponeRequested: root.postponeBreak()
    onSkipRequested: root.skipBreak()
    onExtendRequested: function(delta) { root.extendBreak(delta) }
    onPreviewDismissed: root.previewActive = false
    onEmergencyExit: {
      root.completingBanner = false
      root.previewActive = false
      root.skipBreak()
    }
  }

  IpcHandler {
    target: "io.github.hembramnishant50-glitch.omarchy-eyecare"
    function status(): string { return JSON.stringify(root.eyeState) }
    function dashboard(): void { root.openDashboard("now") }
    function analytics(): void { root.openDashboard("stats") }
    function settings(): void { root.openDashboard("more") }
    function breakNow(): void { root.startBreakNow() }
    function previewOverlay(): void { root.previewActive = true }
    function hidePreview(): void { root.previewActive = false }
    function pause(): void { root.pauseMonitoring() }
    function resume(): void { root.resumeMonitoring() }
    function skip(): void { root.skipBreak() }
    function testNotification(): void { root.testNotification() }
  }
}

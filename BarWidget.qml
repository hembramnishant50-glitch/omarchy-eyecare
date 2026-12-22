import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "components"
import "Format.js" as Fmt
import "Theme.js" as Theme

// Ultra-minimal Omarchy-native bar widget: one glyph + tabular countdown.
// Left click: toggle dashboard · Right click: pause/resume · Middle click: break now.
BarWidget {
  id: root
  moduleName: "io.github.hembramnishant50-glitch.omarchy-eyecare"

  // Overridable properties for `omarchy agent look plugin --set ...`
  property string phase: ""
  property int workRemaining: -1
  property int breakRemaining: -1
  property bool manualPaused: false

  readonly property string pluginDir: {
    var u = String(Qt.resolvedUrl("."))
    if (u.indexOf("file://") === 0) u = u.slice(7)
    u = decodeURIComponent(u)
    return u.replace(/\/+$/, "")
  }
  readonly property string cliBin: pluginDir + "/cli/eyecare"
  readonly property string runtimeStatePath: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp/omarchy-eyecare") + "/omarchy-eyecare-state.json"

  readonly property var eyeService: (bar && bar.shell && typeof bar.shell.serviceFor === "function")
    ? bar.shell.serviceFor("io.github.hembramnishant50-glitch.omarchy-eyecare") : null

  property var fallbackState: null

  FileView {
    id: stateFile
    path: root.runtimeStatePath
    watchChanges: !root.eyeService
    onFileChanged: reload()
    onLoaded: {
      try {
        const parsed = JSON.parse(text())
        if (parsed && typeof parsed === "object" && parsed.phase) {
          root.fallbackState = parsed
        }
      } catch (e) {}
    }
  }

  readonly property var liveState: (eyeService && eyeService.eyeState)
    ? eyeService.eyeState : fallbackState
  readonly property var today: (liveState && liveState.today) ? liveState.today : ({})

  readonly property string activePhase: phase !== "" ? phase
    : (liveState && liveState.phase ? String(liveState.phase) : "working")
  readonly property int activeWorkRem: workRemaining >= 0 ? workRemaining
    : (liveState ? (Number(liveState.work_remaining) || 0) : 1200)
  readonly property int activeBreakRem: breakRemaining >= 0 ? breakRemaining
    : (liveState ? (Number(liveState.break_remaining) || 0) : 0)
  readonly property bool isDimmed: manualPaused
    || activePhase === "paused"
    || activePhase === "idle"
    || activePhase === "locked"
    || activePhase === "sleeping"
    || activePhase === "outside_schedule"
  readonly property bool isUrgent: activePhase === "break" || activePhase === "reminder"
  readonly property bool isWarning: activePhase === "warning"

  readonly property color fgColor: {
    if (isUrgent) return Commons.Color.urgent
    if (isWarning) return Commons.Color.warning
    return root.bar ? root.bar.barForeground : Commons.Color.foreground
  }

  readonly property string labelStr: {
    if (activePhase === "break") return Fmt.formatCountdown(activeBreakRem)
    if (activePhase === "paused") return Fmt.formatCountdown(activeWorkRem)
    if (activePhase === "idle" || activePhase === "locked" || activePhase === "sleeping" || activePhase === "outside_schedule") return Fmt.formatBarCountdown(activeWorkRem)
    return Fmt.formatCountdown(activeWorkRem)
  }

  readonly property string tooltipLabel: {
    var done = Number(today.completed_breaks) || 0
    var goal = Number(today.daily_goal) || 15
    var pct = Math.round(Number(today.compliance) || 0)
    var head = activePhase === "break"
      ? "EyeCare — On break (" + Fmt.formatCountdown(activeBreakRem) + " left)"
      : (isDimmed
        ? "EyeCare — " + Theme.statusBadge(activePhase) + " (" + Fmt.formatCountdown(activeWorkRem) + ")"
        : "EyeCare — Next break in " + Fmt.formatCountdown(activeWorkRem))
    return head + " · Today " + done + "/" + goal + " (" + pct + "%)\nLeft: panel · Right: pause · Middle: break"
  }

  function runCli(cmd) {
    Quickshell.execDetached(["python3", "-B", root.cliBin, String(cmd)])
  }

  function togglePanel() {
    if (eyeService && typeof eyeService.shell !== "undefined" && eyeService.shell && typeof eyeService.shell.toggle === "function") {
      eyeService.shell.toggle("io.github.hembramnishant50-glitch.omarchy-eyecare", "{\"tab\":\"now\"}")
    } else {
      Quickshell.execDetached(["omarchy-shell", "shell", "toggle", "io.github.hembramnishant50-glitch.omarchy-eyecare", "{\"tab\":\"now\"}"])
    }
  }

  function togglePause() {
    if (eyeService && typeof eyeService.togglePause === "function") eyeService.togglePause()
    else runCli("toggle-pause")
  }

  function startBreak() {
    if (eyeService && typeof eyeService.startBreakNow === "function") eyeService.startBreakNow()
    else runCli("break")
  }

  implicitWidth: root.vertical ? barSize : (row.implicitWidth + Style.space(14))
  implicitHeight: root.vertical ? (col.implicitHeight + Style.space(10)) : barSize

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    labelVisible: false
    hasVisualContent: true
    tooltipText: Fmt.sanitizeText(root.tooltipLabel, 180)
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) {
        root.togglePause()
      } else if (mouseButton === Qt.MiddleButton) {
        root.startBreak()
      } else {
        root.togglePanel()
      }
    }

    // Horizontal layout: 󰈈 18:42
    Row {
      id: row
      visible: !root.vertical
      anchors.centerIn: parent
      spacing: Style.space(6)
      opacity: root.isDimmed ? 0.45 : 1.0

      Behavior on opacity {
        NumberAnimation { duration: Style.duration(160); easing.type: Easing.OutCubic }
      }

      PlainText {
        text: "󰈈"
        color: root.fgColor
        font.family: root.bar ? root.bar.fontFamily : Style.font.family
        font.pixelSize: Style.font.body
        anchors.verticalCenter: parent.verticalCenter
      }

      PlainText {
        text: root.labelStr
        color: root.fgColor
        font.family: "JetBrainsMono Nerd Font"
        font.pixelSize: Style.font.caption
        anchors.verticalCenter: parent.verticalCenter
      }
    }

    // Vertical layout: stacked
    Column {
      id: col
      visible: root.vertical
      anchors.centerIn: parent
      spacing: Style.space(2)
      opacity: root.isDimmed ? 0.45 : 1.0

      PlainText {
        anchors.horizontalCenter: parent.horizontalCenter
        text: "󰈈"
        color: root.fgColor
        font.family: root.bar ? root.bar.fontFamily : Style.font.family
        font.pixelSize: Style.font.body
      }

      PlainText {
        anchors.horizontalCenter: parent.horizontalCenter
        text: root.labelStr
        color: root.fgColor
        font.family: "JetBrainsMono Nerd Font"
        font.pixelSize: Style.space(9)
      }
    }
  }
}

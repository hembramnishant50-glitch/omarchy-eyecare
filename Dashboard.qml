import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import "components"
import "tabs"
import "Theme.js" as Theme

// Compact, Omarchy-native high-contrast tactile control panel.
// Anchors to the EXACT side of the bar where `io.github.hembramnishant50-glitch.omarchy-eyecare` is placed
// (left, center, or right — top, bottom, left, or right bar).
Item {
  id: dashboard

  property var shell: null
  property var manifest: null
  property var service: null
  property bool opened: false
  property string tab: "now" // now | stats | more
  property string anchorSectionOverride: ""

  readonly property var st: (service && service.eyeState) ? service.eyeState : ({})
  readonly property var s: (st && st.settings) ? st.settings : ({})
  readonly property string phase: st.phase ? String(st.phase) : "offline"
  readonly property string themeMode: s.theme ? String(s.theme) : "omarchy"
  readonly property var p: Theme.palette(themeMode, Commons.Color)
  readonly property color statusCol: Theme.statusColor(phase, p)

  // Detect live bar position & which section holds `io.github.hembramnishant50-glitch.omarchy-eyecare`
  readonly property var barCfg: (shell && shell.barConfig) ? shell.barConfig : ({})
  readonly property string barPos: String(barCfg.position || "top").toLowerCase()
  readonly property string widgetSection: {
    if (anchorSectionOverride !== "") return anchorSectionOverride
    var layout = barCfg.layout || ({})
    var keys = ["left", "centerBegin", "center", "centerEnd", "tray", "right"]
    for (let i = 0; i < keys.length; i++) {
      const list = layout[keys[i]]
      if (!Array.isArray(list)) continue
      for (let j = 0; j < list.length; j++) {
        if (list[j] && String(list[j].id) === "io.github.hembramnishant50-glitch.omarchy-eyecare") return keys[i]
      }
    }
    return "right"
  }
  readonly property bool alignLeft: widgetSection === "left" || widgetSection === "centerBegin"
  readonly property bool alignRight: widgetSection === "right" || widgetSection === "tray" || widgetSection === "centerEnd"

  property bool confirmOpen: false
  property string confirmTitle: ""
  property string confirmMessage: ""
  property string confirmActionKey: ""

  function _normalizeTab(raw) {
    var t = String(raw || "now").toLowerCase()
    if (t === "today" || t === "now") return "now"
    if (t === "analytics" || t === "stats") return "stats"
    if (t === "settings" || t === "more") return "more"
    return "now"
  }

  function open(payloadJson) {
    var args = {}
    if (payloadJson) {
      try { args = JSON.parse(payloadJson) || {} } catch (e) { args = {} }
    }
    if (args.tab !== undefined) tab = _normalizeTab(args.tab)
    if (args.section !== undefined) anchorSectionOverride = String(args.section || "")
    opened = true
    if (service) {
      if (tab === "stats") service.fetchAnalytics("7d", "", "")
      if (tab === "more") service.refreshMediaPlayers()
    }
    Qt.callLater(function() { keyCatcher.forceActiveFocus() })
  }

  function close() {
    confirmOpen = false
    opened = false
  }

  function dismiss() {
    close()
    if (shell && typeof shell.hide === "function") shell.hide("io.github.hembramnishant50-glitch.omarchy-eyecare")
  }

  function toggle(payloadJson) {
    if (opened) dismiss()
    else open(payloadJson)
  }

  function switchTab(name) {
    var next = _normalizeTab(name)
    tab = next
    if (service) {
      if (next === "stats") service.fetchAnalytics("7d", "", "")
      if (next === "more") service.refreshMediaPlayers()
    }
  }

  function patch(obj) {
    if (service) service.updateSettings(obj)
  }

  function runConfirmedAction() {
    var key = confirmActionKey
    confirmOpen = false
    if (!service) return
    if (key === "reset_today") service.resetTodayStats()
    else if (key === "clear_history") service.clearHistory()
  }

  PanelWindow {
    id: panel
    visible: dashboard.opened
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "omarchy-eyecare-panel"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: dashboard.opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    MouseArea {
      anchors.fill: parent
      onClicked: dashboard.dismiss()
    }

    Item {
      id: keyCatcher
      anchors.fill: parent
      focus: dashboard.opened
      Keys.onPressed: function(event) {
        if (event.key === Qt.Key_Escape) {
          event.accepted = true
          if (dashboard.confirmOpen) dashboard.confirmOpen = false
          else dashboard.dismiss()
          return
        }
        if (event.key === Qt.Key_1 && (event.modifiers & Qt.ControlModifier)) {
          dashboard.switchTab("now"); event.accepted = true
        } else if (event.key === Qt.Key_2 && (event.modifiers & Qt.ControlModifier)) {
          dashboard.switchTab("stats"); event.accepted = true
        } else if (event.key === Qt.Key_3 && (event.modifiers & Qt.ControlModifier)) {
          dashboard.switchTab("more"); event.accepted = true
        } else if (event.key === Qt.Key_P && !(event.modifiers & Qt.ControlModifier)) {
          if (dashboard.service) dashboard.service.togglePause(); event.accepted = true
        } else if (event.key === Qt.Key_B && !(event.modifiers & Qt.ControlModifier)) {
          if (dashboard.service) dashboard.service.startBreakNow(); event.accepted = true
        } else if (event.key === Qt.Key_S && !(event.modifiers & Qt.ControlModifier)) {
          if (dashboard.service) dashboard.service.skipBreak(); event.accepted = true
        } else if (event.key === Qt.Key_I && !(event.modifiers & Qt.ControlModifier)) {
          dashboard.patch({ idle_detection: dashboard.s.idle_detection === false }); event.accepted = true
        } else if (event.key === Qt.Key_M && !(event.modifiers & Qt.ControlModifier)) {
          const nextMode = String(dashboard.s.break_mode || "strict") === "strict" ? "flexible" : "strict"
          dashboard.patch({ break_mode: nextMode }); event.accepted = true
        } else if (event.key === Qt.Key_A && !(event.modifiers & Qt.ControlModifier)) {
          dashboard.patch({ sound_enabled: dashboard.s.sound_enabled === false }); event.accepted = true
        } else if (event.key === Qt.Key_Plus || event.key === Qt.Key_Equal) {
          const wm = Math.min(180, Math.round((Number(dashboard.s.work_duration) || 1200) / 60) + 5)
          dashboard.patch({ work_duration: wm * 60 }); event.accepted = true
        } else if (event.key === Qt.Key_Minus) {
          const wm2 = Math.max(5, Math.round((Number(dashboard.s.work_duration) || 1200) / 60) - 5)
          dashboard.patch({ work_duration: wm2 * 60 }); event.accepted = true
        } else if (event.key === Qt.Key_BracketRight) {
          const bs = Math.min(300, (Number(dashboard.s.break_duration) || 20) + 5)
          dashboard.patch({ break_duration: bs }); event.accepted = true
        } else if (event.key === Qt.Key_BracketLeft) {
          const bs2 = Math.max(5, (Number(dashboard.s.break_duration) || 20) - 5)
          dashboard.patch({ break_duration: bs2 }); event.accepted = true
        }
      }
    }

    // Side-anchored panel (automatically sits on the side where the widget is placed)
    Rectangle {
      id: shellCard
      readonly property int panelW: Math.min(416, parent.width - 20)
      width: panelW
      height: Math.min(parent.height - 44, Math.max(320, bodyContent.implicitHeight + 88))
      x: {
        if (dashboard.barPos === "left") return 38
        if (dashboard.barPos === "right") return parent.width - width - 38
        if (dashboard.alignLeft) return 10
        if (dashboard.alignRight) return parent.width - width - 10
        return Math.round((parent.width - width) / 2)
      }
      y: {
        if (dashboard.barPos === "bottom") return parent.height - height - 34
        return 34
      }
      radius: 16
      color: dashboard.p.bg
      border.width: 1.5
      border.color: dashboard.p.borderStrong
      clip: true

      opacity: dashboard.opened ? 1 : 0
      scale: dashboard.opened ? 1 : 0.97
      Behavior on opacity { NumberAnimation { duration: Style.duration(150); easing.type: Easing.OutCubic } }
      Behavior on scale { NumberAnimation { duration: Style.duration(150); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut } }

      MouseArea { anchors.fill: parent }

      ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // Header
        Item {
          Layout.fillWidth: true
          Layout.preferredHeight: 40

          RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 12
            spacing: 7

            PlainText {
              text: "󰈈"
              color: dashboard.phase === "break" ? dashboard.p.urgent : dashboard.p.accent
              font.family: Style.font.family
              font.pixelSize: 15
            }

            PlainText {
              text: "EyeCare"
              color: dashboard.p.fg
              font.family: Style.font.family
              font.pixelSize: 13
              font.bold: true
            }

            Rectangle {
              visible: dashboard.phase !== "working"
              implicitHeight: 18
              implicitWidth: stBadge.implicitWidth + 10
              radius: 9
              color: dashboard.phase === "break" ? dashboard.p.urgentSoft : dashboard.p.card
              border.width: 1
              border.color: dashboard.phase === "break" ? dashboard.p.urgent : dashboard.p.border
              PlainText {
                id: stBadge
                anchors.centerIn: parent
                text: Theme.statusBadge(dashboard.phase)
                color: dashboard.statusCol
                font.family: dashboard.p.monoFont
                font.pixelSize: 9
                font.bold: true
              }
            }

            Item { Layout.fillWidth: true }

            Rectangle {
              implicitHeight: 21
              implicitWidth: schedLbl.implicitWidth + 12
              radius: 10
              color: dashboard.p.card
              border.width: 1
              border.color: dashboard.p.border
              PlainText {
                id: schedLbl
                anchors.centerIn: parent
                text: Math.round((Number(dashboard.s.work_duration) || 1200) / 60) + "m · "
                  + (Number(dashboard.s.break_duration) || 20) + "s"
                color: dashboard.p.fg
                font.family: dashboard.p.monoFont
                font.pixelSize: 10
              }
            }
          }
        }

        // High-contrast Segmented View Switcher
        Item {
          Layout.fillWidth: true
          Layout.preferredHeight: 34

          Rectangle {
            anchors.fill: parent
            anchors.leftMargin: 12
            anchors.rightMargin: 12
            anchors.bottomMargin: 4
            radius: 10
            color: dashboard.p.card
            border.width: 1
            border.color: dashboard.p.border

            Row {
              anchors.fill: parent
              anchors.margins: 3
              spacing: 3

              Repeater {
                model: [
                  { id: "now", label: "Now" },
                  { id: "stats", label: "Stats" },
                  { id: "more", label: "More" }
                ]
                delegate: Rectangle {
                  property bool active: dashboard.tab === modelData.id
                  width: (parent.width - 6) / 3
                  height: parent.height
                  radius: 7
                  color: active ? dashboard.p.accent : (tbMa.containsMouse ? dashboard.p.cardHover : "transparent")

                  PlainText {
                    anchors.centerIn: parent
                    text: modelData.label
                    color: active ? dashboard.p.accentInk : dashboard.p.fg
                    font.family: Style.font.family
                    font.pixelSize: 11
                    font.weight: active ? Font.Bold : Font.Medium
                  }
                  MouseArea {
                    id: tbMa
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: dashboard.switchTab(modelData.id)
                  }
                }
              }
            }
          }
        }

        // Offline notice
        Rectangle {
          Layout.fillWidth: true
          Layout.preferredHeight: 24
          visible: !dashboard.service || !dashboard.service.connected
          color: dashboard.p.urgentSoft
          PlainText {
            anchors.centerIn: parent
            text: "Daemon offline · run: eyecare start"
            color: dashboard.p.urgent
            font.family: dashboard.p.monoFont
            font.pixelSize: 10
            font.bold: true
          }
        }

        // View Body
        Flickable {
          id: scroller
          Layout.fillWidth: true
          Layout.fillHeight: true
          contentWidth: width
          contentHeight: bodyContent.implicitHeight + 12
          clip: true
          boundsBehavior: Flickable.StopAtBounds

          Item {
            id: bodyContent
            width: scroller.width
            implicitHeight: dashboard.tab === "now" ? nowView.implicitHeight
              : (dashboard.tab === "stats" ? statsView.implicitHeight : moreView.implicitHeight)

            NowTab {
              id: nowView
              width: parent.width - 24
              anchors.horizontalCenter: parent.horizontalCenter
              anchors.top: parent.top
              anchors.topMargin: 4
              visible: dashboard.tab === "now"
              service: dashboard.service
              p: dashboard.p
              onOpenTab: function(name) { dashboard.switchTab(name) }
              onRequestConfirm: function(t, m, k) {
                dashboard.confirmTitle = t
                dashboard.confirmMessage = m
                dashboard.confirmActionKey = k
                dashboard.confirmOpen = true
              }
            }

            StatsTab {
              id: statsView
              width: parent.width - 24
              anchors.horizontalCenter: parent.horizontalCenter
              anchors.top: parent.top
              anchors.topMargin: 4
              visible: dashboard.tab === "stats"
              service: dashboard.service
              p: dashboard.p
            }

            MoreTab {
              id: moreView
              width: parent.width - 24
              anchors.horizontalCenter: parent.horizontalCenter
              anchors.top: parent.top
              anchors.topMargin: 4
              visible: dashboard.tab === "more"
              service: dashboard.service
              p: dashboard.p
              onRequestConfirm: function(t, m, k) {
                dashboard.confirmTitle = t
                dashboard.confirmMessage = m
                dashboard.confirmActionKey = k
                dashboard.confirmOpen = true
              }
            }
          }
        }

        // Subtle confirmation toast bar
        Rectangle {
          Layout.fillWidth: true
          Layout.preferredHeight: 22
          visible: !!(dashboard.service && dashboard.service.toastVisible)
          color: dashboard.p.accentSoft
          PlainText {
            anchors.centerIn: parent
            text: "✓  " + (dashboard.service ? dashboard.service.toastText : "")
            color: dashboard.p.accent
            font.family: dashboard.p.monoFont
            font.pixelSize: 10
            font.bold: true
          }
        }
      }

      ConfirmOverlay {
        anchors.fill: parent
        active: dashboard.confirmOpen
        title: dashboard.confirmTitle
        message: dashboard.confirmMessage
        confirmLabel: "Clear"
        bgColor: dashboard.p.panel
        borderColor: dashboard.p.border
        textColor: dashboard.p.fg
        mutedColor: dashboard.p.muted
        dangerColor: dashboard.p.urgent
        surfaceAltColor: dashboard.p.card
        onConfirmed: dashboard.runConfirmedAction()
        onCancelled: dashboard.confirmOpen = false
      }
    }
  }
}

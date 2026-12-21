import QtQuick
import QtQuick.Layouts
import qs.Commons
import "../components"
import "../Format.js" as Fmt
import "../Theme.js" as Theme

// Compact high-contrast Now view — 100% visible at 1280x720 with zero scrolling!
Column {
  id: root

  property var service: null
  property var p: Theme.palette("omarchy", null)
  signal openTab(string name)
  signal requestConfirm(string title, string message, string actionKey)

  readonly property var st: (service && service.eyeState) ? service.eyeState : ({})
  readonly property var s: (st && st.settings) ? st.settings : ({})
  readonly property var today: (st && st.today) ? st.today : ({})
  readonly property string phase: st.phase ? String(st.phase) : "offline"
  readonly property color statusCol: Theme.statusColor(phase, p)
  readonly property int workTotal: Math.max(60, Number(st.work_total) || 1200)
  readonly property int workRem: Math.max(0, Number(st.work_remaining) || 0)
  readonly property int breakTotal: Math.max(5, Number(st.break_total) || 20)
  readonly property int breakRem: Math.max(0, Number(st.break_remaining) || 0)
  readonly property bool isRunning: !st.manual_paused && phase !== "paused"
  readonly property bool isIdlePaused: s.idle_detection !== false
  readonly property bool isMediaPause: s.auto_pause_media !== false
  readonly property bool isOverlayOn: s.auto_lock !== false
  readonly property bool isStrict: String(s.break_mode || "strict") === "strict"
  readonly property bool isNotify: s.notifications_enabled !== false
  readonly property bool isSound: s.sound_enabled !== false

  readonly property real cycleProgress: phase === "break"
    ? Math.max(0, Math.min(1, 1 - breakRem / breakTotal))
    : Math.max(0, Math.min(1, 1 - workRem / workTotal))

  function patch(obj) {
    if (service) service.updateSettings(obj)
  }

  spacing: 8

  // 1. Split Hero Telemetry Card
  Rectangle {
    width: parent.width
    height: 102
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    RowLayout {
      anchors.fill: parent
      anchors.leftMargin: 15
      anchors.rightMargin: 15
      anchors.topMargin: 10
      anchors.bottomMargin: 16
      spacing: 12

      Column {
        Layout.fillWidth: true
        spacing: 2

        PlainText {
          text: root.phase === "break" ? "RESTING EYES" : (root.isRunning ? "NEXT BREAK" : Theme.statusBadge(root.phase))
          color: root.phase === "break" ? root.p.urgent : root.p.muted
          font.family: root.p.monoFont
          font.pixelSize: 10
          font.weight: Font.Bold
          font.letterSpacing: 1.4
        }

        PlainText {
          text: root.phase === "break"
            ? Fmt.formatCountdown(root.breakRem)
            : Fmt.formatCountdown(root.workRem)
          color: root.phase === "break" ? root.p.urgent : root.p.accent
          font.family: root.p.monoFont
          font.pixelSize: 34
          font.bold: true
          opacity: root.isRunning ? 1.0 : 0.72
        }

        PlainText {
          text: root.phase === "break"
            ? "look 20 ft away · " + root.breakTotal + "s"
            : ("around " + Fmt.nextBreakClock(root.workRem) + " · rest " + root.breakTotal + "s")
          color: root.p.muted
          font.family: root.p.monoFont
          font.pixelSize: 10
        }
      }

      RingProgress {
        Layout.preferredWidth: 62
        Layout.preferredHeight: 62
        lineWidth: 5.5
        progress: root.cycleProgress
        trackColor: root.p.track
        fillColor: root.statusCol
        centerText: Math.round(root.cycleProgress * 100) + "%"
        textColor: root.p.fg
        centerFontSize: 12
        centerFontFamily: root.p.monoFont
      }
    }

    Rectangle {
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.bottom: parent.bottom
      anchors.margins: 10
      height: 4
      radius: 2
      color: root.p.track
      clip: true
      Rectangle {
        height: parent.height
        radius: 2
        width: Math.max(4, parent.width * root.cycleProgress)
        color: root.statusCol
        Behavior on width { NumberAnimation { duration: Style.duration(220); easing.type: Easing.OutCubic } }
      }
    }
  }

  // 2. 3-up Primary Toggle Tiles
  Row {
    width: parent.width
    spacing: 7

    ToggleTile {
      width: (parent.width - 14) / 3
      icon: root.isRunning ? "󰔛" : "󰏤"
      title: "Timer"
      subtitle: root.isRunning ? "Running" : "Paused"
      active: root.isRunning
      activeColor: root.p.accent; activeInk: root.p.accentInk
      cardColor: root.p.card; cardHover: root.p.cardHover; borderColor: root.p.border
      fgColor: root.p.fg; mutedColor: root.p.muted
      onClicked: if (root.service) root.service.togglePause()
    }

    ToggleTile {
      width: (parent.width - 14) / 3
      icon: "󰎆"
      title: "Media"
      subtitle: root.isMediaPause ? "Auto" : "Manual"
      active: root.isMediaPause
      activeColor: root.p.accent; activeInk: root.p.accentInk
      cardColor: root.p.card; cardHover: root.p.cardHover; borderColor: root.p.border
      fgColor: root.p.fg; mutedColor: root.p.muted
      onClicked: root.patch({ auto_pause_media: !root.isMediaPause })
    }

    ToggleTile {
      width: (parent.width - 14) / 3
      icon: "󰒲"
      title: "Idle"
      subtitle: root.isIdlePaused ? "Pauses" : "Ignores"
      active: root.isIdlePaused
      activeColor: root.p.accent; activeInk: root.p.accentInk
      cardColor: root.p.card; cardHover: root.p.cardHover; borderColor: root.p.border
      fgColor: root.p.fg; mutedColor: root.p.muted
      onClicked: root.patch({ idle_detection: !root.isIdlePaused })
    }
  }

  // 3. Today Pulse Card (click to jump to Stats)
  Rectangle {
    width: parent.width
    implicitHeight: pulseCol.implicitHeight + 18
    radius: 13
    color: pulseMa.containsMouse ? root.p.cardHover : root.p.card
    border.width: 1
    border.color: root.p.border

    Column {
      id: pulseCol
      anchors.fill: parent
      anchors.margins: 10
      spacing: 7

      RowLayout {
        width: parent.width
        PlainText {
          text: "Today"
          color: root.p.fg
          font.family: Style.font.family
          font.pixelSize: 11
          font.bold: true
        }
        Item { Layout.fillWidth: true }
        PlainText {
          text: "goal " + (Number(root.today.completed_breaks) || 0) + "/" + (Number(root.today.daily_goal) || 15) + "  ›"
          color: root.p.muted
          font.family: root.p.monoFont
          font.pixelSize: 10
        }
      }

      MiniSparkline {
        width: parent.width
        hourlyBreaks: root.today.hourly_breaks || []
        hourlyWork: root.today.hourly_work || []
        activeColor: root.p.accent
        secondaryColor: root.p.warning
        trackColor: root.p.track
        labelColor: root.p.muted
        monoFont: root.p.monoFont
      }

      Row {
        width: parent.width
        spacing: 5

        Repeater {
          model: [
            { val: Fmt.formatShortDuration(Number(root.today.total_work_time) || 0), lbl: "screen" },
            { val: String(Number(root.today.completed_breaks) || 0), lbl: "taken" },
            { val: String((Number(root.today.skipped_breaks) || 0) + (Number(root.today.missed_breaks) || 0)), lbl: "skipped" },
            { val: Math.round(Number(root.today.compliance) || 0) + "%", lbl: "kept" }
          ]
          delegate: Rectangle {
            width: (pulseCol.width - 15) / 4
            height: 36
            radius: 8
            color: root.p.track
            Column {
              anchors.verticalCenter: parent.verticalCenter
              anchors.left: parent.left
              anchors.leftMargin: 8
              PlainText {
                text: modelData.val
                color: root.p.fg
                font.family: root.p.monoFont
                font.pixelSize: 12
                font.bold: true
              }
              PlainText {
                text: modelData.lbl
                color: root.p.muted
                font.family: Style.font.family
                font.pixelSize: 9
              }
            }
          }
        }
      }
    }

    MouseArea {
      id: pulseMa
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onClicked: root.openTab("stats")
    }
  }

  // 4. Tactile Capsule Sliders
  CapsuleSlider {
    width: parent.width
    label: "Focus cycle"
    valueText: Math.round((Number(root.s.work_duration) || 1200) / 60) + " min"
    icon: "󰔛"
    minVal: 5
    maxVal: 60
    stepSize: 5
    value: Math.round((Number(root.s.work_duration) || 1200) / 60)
    trackColor: root.p.track
    fillColor: root.p.accent
    fillInk: root.p.accentInk
    labelColor: root.p.fg
    mutedColor: root.p.fg
    monoFont: root.p.monoFont
    onCommitted: function(v) { root.patch({ work_duration: Math.round(v) * 60 }) }
  }

  CapsuleSlider {
    width: parent.width
    label: "Look away for"
    valueText: (Number(root.s.break_duration) || 20) + " sec"
    icon: "󰈈"
    minVal: 10
    maxVal: 60
    stepSize: 5
    value: Number(root.s.break_duration) || 20
    trackColor: root.p.track
    fillColor: root.p.accent
    fillInk: root.p.accentInk
    labelColor: root.p.fg
    mutedColor: root.p.fg
    monoFont: root.p.monoFont
    onCommitted: function(v) { root.patch({ break_duration: Math.round(v) }) }
  }

  // 5. 2x2 Rule Tiles
  Grid {
    width: parent.width
    columns: 2
    rowSpacing: 7
    columnSpacing: 7

    ToggleTile {
      width: (parent.width - 7) / 2
      icon: "󰍹"
      title: "Overlay"
      subtitle: root.isOverlayOn ? "All screens" : "Off"
      active: root.isOverlayOn
      activeColor: root.p.accent; activeInk: root.p.accentInk
      cardColor: root.p.card; cardHover: root.p.cardHover; borderColor: root.p.border
      fgColor: root.p.fg; mutedColor: root.p.muted
      onClicked: root.patch({ auto_lock: !root.isOverlayOn })
    }

    ToggleTile {
      width: (parent.width - 7) / 2
      icon: "󰌾"
      title: "Strict"
      subtitle: root.isStrict ? "No skip key" : "Flexible"
      active: root.isStrict
      activeColor: root.p.accent; activeInk: root.p.accentInk
      cardColor: root.p.card; cardHover: root.p.cardHover; borderColor: root.p.border
      fgColor: root.p.fg; mutedColor: root.p.muted
      onClicked: root.patch({ break_mode: root.isStrict ? "flexible" : "strict" })
    }

    ToggleTile {
      width: (parent.width - 7) / 2
      icon: "󰂚"
      title: "Alerts"
      subtitle: root.isNotify ? "On" : "Muted"
      active: root.isNotify
      activeColor: root.p.accent; activeInk: root.p.accentInk
      cardColor: root.p.card; cardHover: root.p.cardHover; borderColor: root.p.border
      fgColor: root.p.fg; mutedColor: root.p.muted
      onClicked: root.patch({ notifications_enabled: !root.isNotify })
    }

    ToggleTile {
      width: (parent.width - 7) / 2
      icon: "󰕾"
      title: "Sound"
      subtitle: root.isSound ? "Chime on" : "Silent"
      active: root.isSound
      activeColor: root.p.accent; activeInk: root.p.accentInk
      cardColor: root.p.card; cardHover: root.p.cardHover; borderColor: root.p.border
      fgColor: root.p.fg; mutedColor: root.p.muted
      onClicked: root.patch({ sound_enabled: !root.isSound })
    }
  }

  // 6. Action Pills
  Row {
    width: parent.width
    spacing: 7

    Rectangle {
      width: (parent.width - 54) * 0.57
      height: 34
      radius: 17
      color: bMa.containsMouse ? Qt.lighter(root.p.accent, 1.07) : root.p.accent
      PlainText {
        anchors.centerIn: parent
        text: "󰈈  Break now"
        color: root.p.accentInk
        font.family: Style.font.family
        font.pixelSize: 12
        font.bold: true
      }
      MouseArea {
        id: bMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
        onClicked: if (root.service) root.service.startBreakNow()
      }
    }

    Rectangle {
      width: (parent.width - 54) * 0.43
      height: 34
      radius: 17
      color: sMa.containsMouse ? root.p.cardHover : root.p.card
      border.width: 1; border.color: root.p.border
      PlainText {
        anchors.centerIn: parent
        text: "󰒭  Skip"
        color: root.p.fg
        font.family: Style.font.family
        font.pixelSize: 12
        font.weight: Font.Medium
      }
      MouseArea {
        id: sMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
        onClicked: if (root.service) root.service.skipBreak()
      }
    }

    Rectangle {
      width: 40
      height: 34
      radius: 17
      color: rMa.containsMouse ? root.p.cardHover : root.p.card
      border.width: 1; border.color: root.p.border
      PlainText {
        anchors.centerIn: parent
        text: "󰑐"
        color: root.p.fg
        font.family: Style.font.family
        font.pixelSize: 14
      }
      MouseArea {
        id: rMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
        onClicked: if (root.service) root.service.restartTimer()
      }
    }
  }

  // 7. Compact High-Contrast Keycap Strip
  Flow {
    width: parent.width
    spacing: 9

    KeyCap { keyLabel: "p"; text: "pause"; capBg: root.p.card; capBorder: root.p.border; capFg: root.p.fg; textColor: root.p.muted; monoFont: root.p.monoFont }
    KeyCap { keyLabel: "b"; text: "break"; capBg: root.p.card; capBorder: root.p.border; capFg: root.p.fg; textColor: root.p.muted; monoFont: root.p.monoFont }
    KeyCap { keyLabel: "s"; text: "skip"; capBg: root.p.card; capBorder: root.p.border; capFg: root.p.fg; textColor: root.p.muted; monoFont: root.p.monoFont }
    KeyCap { keyLabel: "+/-"; text: "min"; capBg: root.p.card; capBorder: root.p.border; capFg: root.p.fg; textColor: root.p.muted; monoFont: root.p.monoFont }
    KeyCap { keyLabel: "esc"; text: "close"; capBg: root.p.card; capBorder: root.p.border; capFg: root.p.fg; textColor: root.p.muted; monoFont: root.p.monoFont }
  }
}

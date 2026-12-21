import QtQuick
import QtQuick.Layouts
import qs.Commons
import "../components"
import "../Theme.js" as Theme

// Compact high-contrast Settings & Integrations view ("More").
Column {
  id: root

  property var service: null
  property var p: Theme.palette("omarchy", null)
  signal requestConfirm(string title, string message, string actionKey)

  readonly property var s: (service && service.eyeState && service.eyeState.settings)
    ? service.eyeState.settings : ({})
  readonly property var players: (service && service.mediaPlayers) ? service.mediaPlayers : []

  function patch(obj) {
    if (service) service.updateSettings(obj)
  }

  onVisibleChanged: if (visible && service) service.refreshMediaPlayers()

  spacing: 8

  // Theme & Mode Card
  Rectangle {
    width: parent.width
    implicitHeight: tmCol.implicitHeight + 20
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    Column {
      id: tmCol
      anchors.fill: parent
      anchors.margins: 10
      spacing: 7

      PlainText { text: "Theme"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
      Row {
        width: parent.width
        spacing: 6
        Repeater {
          model: [
            { id: "omarchy", label: "Omarchy" },
            { id: "midnight", label: "Midnight" },
            { id: "paper", label: "Paper" }
          ]
          delegate: Rectangle {
            property bool active: String(root.s.theme || "omarchy") === modelData.id
            width: (parent.width - 12) / 3
            height: 28
            radius: 14
            color: active ? root.p.accent : root.p.track
            border.width: 1
            border.color: active ? root.p.accent : root.p.border
            PlainText { anchors.centerIn: parent; text: modelData.label; color: active ? root.p.accentInk : root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.weight: active ? Font.Bold : Font.Medium }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.patch({ theme: modelData.id }) }
          }
        }
      }

      PlainText { text: "Break mode"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
      Row {
        width: parent.width
        spacing: 6
        Repeater {
          model: [
            { id: "strict", label: "Strict" },
            { id: "flexible", label: "Flexible" },
            { id: "reminder", label: "Notify only" }
          ]
          delegate: Rectangle {
            property bool active: String(root.s.break_mode || "strict") === modelData.id
            width: (parent.width - 12) / 3
            height: 28
            radius: 14
            color: active ? root.p.accent : root.p.track
            border.width: 1
            border.color: active ? root.p.accent : root.p.border
            PlainText { anchors.centerIn: parent; text: modelData.label; color: active ? root.p.accentInk : root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.weight: active ? Font.Bold : Font.Medium }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.patch({ break_mode: modelData.id }) }
          }
        }
      }

      CapsuleSlider {
        width: parent.width
        label: "Lock screen opacity"
        valueText: (root.s.overlay_opacity !== undefined ? Number(root.s.overlay_opacity) : 84) + "%"
        icon: "󰂵"
        minVal: 20
        maxVal: 100
        stepSize: 5
        value: root.s.overlay_opacity !== undefined ? Number(root.s.overlay_opacity) : 84
        trackColor: root.p.track
        fillColor: root.p.accent
        fillInk: root.p.accentInk
        labelColor: root.p.fg
        mutedColor: root.p.fg
        monoFont: root.p.monoFont
        onCommitted: function(v) { root.patch({ overlay_opacity: Math.round(v) }) }
      }

      Rectangle {
        width: parent.width
        height: 28
        radius: 14
        color: prevMa.containsMouse ? root.p.cardHover : root.p.track
        border.width: 1
        border.color: root.p.border
        PlainText {
          anchors.centerIn: parent
          text: "󰈈  Preview lock screen"
          color: root.p.fg
          font.family: Style.font.family
          font.pixelSize: 11
          font.weight: Font.Medium
        }
        MouseArea {
          id: prevMa
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: if (root.service) root.service.previewActive = true
        }
      }
    }
  }

  // Custom Duration + Goal + Warning Card
  Rectangle {
    width: parent.width
    implicitHeight: cgCol.implicitHeight + 20
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    Column {
      id: cgCol
      anchors.fill: parent
      anchors.margins: 10
      spacing: 7

      RowLayout {
        width: parent.width
        spacing: 6
        PlainText { Layout.fillWidth: true; text: "Custom focus (min)"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11 }
        Rectangle {
          width: 56; height: 26; radius: 7; color: root.p.track; border.width: 1; border.color: root.p.border
          TextInput {
            id: wIn; anchors.fill: parent; anchors.margins: 5; color: root.p.fg
            font.family: root.p.monoFont; font.pixelSize: 11; selectByMouse: true
            text: String(Math.round((Number(root.s.work_duration) || 1200) / 60))
            validator: IntValidator { bottom: 1; top: 240 }
            onAccepted: { var m = parseInt(text, 10); if (m >= 1 && m <= 240) root.patch({ work_duration: m * 60 }) }
          }
        }
        Rectangle {
          width: 44; height: 26; radius: 13; color: root.p.accentSoft; border.width: 1; border.color: root.p.accent
          PlainText { anchors.centerIn: parent; text: "Set"; color: root.p.accent; font.family: root.p.monoFont; font.pixelSize: 10; font.bold: true }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { var m = parseInt(wIn.text, 10); if (m >= 1 && m <= 240) root.patch({ work_duration: m * 60 }) } }
        }
      }

      RowLayout {
        width: parent.width
        spacing: 6
        PlainText { Layout.fillWidth: true; text: "Custom break (sec)"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11 }
        Rectangle {
          width: 56; height: 26; radius: 7; color: root.p.track; border.width: 1; border.color: root.p.border
          TextInput {
            id: bIn; anchors.fill: parent; anchors.margins: 5; color: root.p.fg
            font.family: root.p.monoFont; font.pixelSize: 11; selectByMouse: true
            text: String(Number(root.s.break_duration) || 20)
            validator: IntValidator { bottom: 5; top: 1800 }
            onAccepted: { var sc = parseInt(text, 10); if (sc >= 5 && sc <= 1800) root.patch({ break_duration: sc }) }
          }
        }
        Rectangle {
          width: 44; height: 26; radius: 13; color: root.p.accentSoft; border.width: 1; border.color: root.p.accent
          PlainText { anchors.centerIn: parent; text: "Set"; color: root.p.accent; font.family: root.p.monoFont; font.pixelSize: 10; font.bold: true }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { var sc = parseInt(bIn.text, 10); if (sc >= 5 && sc <= 1800) root.patch({ break_duration: sc }) } }
        }
      }

      RowLayout {
        width: parent.width
        PlainText { Layout.fillWidth: true; text: "Daily break goal"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11 }
        Rectangle {
          width: 24; height: 24; radius: 12; color: root.p.track; border.width: 1; border.color: root.p.border
          PlainText { anchors.centerIn: parent; text: "−"; color: root.p.fg; font.pixelSize: 13 }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.patch({ daily_goal: Math.max(1, (Number(root.s.daily_goal) || 15) - 1) }) }
        }
        PlainText { text: String(Number(root.s.daily_goal) || 15); color: root.p.fg; font.family: root.p.monoFont; font.pixelSize: 12; font.bold: true }
        Rectangle {
          width: 24; height: 24; radius: 12; color: root.p.track; border.width: 1; border.color: root.p.border
          PlainText { anchors.centerIn: parent; text: "+"; color: root.p.fg; font.pixelSize: 13 }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.patch({ daily_goal: Math.min(100, (Number(root.s.daily_goal) || 15) + 1) }) }
        }
      }

      RowLayout {
        width: parent.width
        spacing: 5
        PlainText { Layout.fillWidth: true; text: "Pre-warning"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11 }
        Repeater {
          model: [0, 30, 60, 120]
          delegate: Rectangle {
            property bool active: Number(root.s.warning_seconds) === modelData
            width: 38; height: 24; radius: 12
            color: active ? root.p.warning : root.p.track
            border.width: 1
            border.color: active ? root.p.warning : root.p.border
            PlainText { anchors.centerIn: parent; text: modelData === 0 ? "Off" : (modelData >= 60 ? (modelData / 60) + "m" : modelData + "s"); color: active ? "#141210" : root.p.fg; font.family: root.p.monoFont; font.pixelSize: 9; font.bold: true }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.patch({ warning_seconds: modelData }) }
          }
        }
      }
    }
  }

  // Advanced Toggles Card
  Rectangle {
    width: parent.width
    implicitHeight: advCol.implicitHeight + 12
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    Column {
      id: advCol
      anchors.fill: parent
      anchors.margins: 6
      spacing: 1

      ToggleRow {
        width: parent.width
        title: "Real OS session lock"
        subtitle: "Also invoke omarchy-system-lock (PAM)"
        checked: !!root.s.use_system_lock
        textColor: root.p.fg; mutedColor: root.p.muted; accentColor: root.p.accent; trackOffColor: root.p.track; hoverColor: root.p.cardHover
        onToggled: function(v) { root.patch({ use_system_lock: v }) }
      }
      ToggleRow {
        width: parent.width
        title: "Continue while idle"
        subtitle: "Keep counting without input"
        checked: !!root.s.continue_when_idle
        textColor: root.p.fg; mutedColor: root.p.muted; accentColor: root.p.accent; trackOffColor: root.p.track; hoverColor: root.p.cardHover
        onToggled: function(v) { root.patch({ continue_when_idle: v, idle_behavior: v ? "continue" : "pause" }) }
      }
      ToggleRow {
        width: parent.width
        title: "Start at login"
        subtitle: "systemd user service"
        checked: root.s.startup_enabled !== false
        textColor: root.p.fg; mutedColor: root.p.muted; accentColor: root.p.accent; trackOffColor: root.p.track; hoverColor: root.p.cardHover
        onToggled: function(v) { root.patch({ startup_enabled: v }) }
      }
      ToggleRow {
        width: parent.width
        title: "Working schedule"
        subtitle: (root.s.schedule_start || "09:00") + " – " + (root.s.schedule_end || "18:00")
        checked: !!root.s.schedule_enabled
        textColor: root.p.fg; mutedColor: root.p.muted; accentColor: root.p.accent; trackOffColor: root.p.track; hoverColor: root.p.cardHover
        onToggled: function(v) { root.patch({ schedule_enabled: v }) }
      }

      RowLayout {
        visible: !!root.s.schedule_enabled
        width: parent.width
        spacing: 6
        Item { width: 6; height: 1 }
        Rectangle {
          width: 68; height: 26; radius: 7; color: root.p.track; border.width: 1; border.color: root.p.border
          TextInput { id: scS; anchors.fill: parent; anchors.margins: 5; text: String(root.s.schedule_start || "09:00"); color: root.p.fg; font.family: root.p.monoFont; font.pixelSize: 11; onAccepted: root.patch({ schedule_start: scS.text.trim(), schedule_end: scE.text.trim() }) }
        }
        PlainText { text: "–"; color: root.p.fg }
        Rectangle {
          width: 68; height: 26; radius: 7; color: root.p.track; border.width: 1; border.color: root.p.border
          TextInput { id: scE; anchors.fill: parent; anchors.margins: 5; text: String(root.s.schedule_end || "18:00"); color: root.p.fg; font.family: root.p.monoFont; font.pixelSize: 11; onAccepted: root.patch({ schedule_start: scS.text.trim(), schedule_end: scE.text.trim() }) }
        }
        Rectangle {
          width: 52; height: 26; radius: 13; color: root.p.accent
          PlainText { anchors.centerIn: parent; text: "Save"; color: root.p.accentInk; font.family: root.p.monoFont; font.pixelSize: 10; font.bold: true }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.patch({ schedule_start: scS.text.trim(), schedule_end: scE.text.trim() }) }
        }
        Item { Layout.fillWidth: true }
      }
    }
  }

  // Media Control Card (browsers, Spotify, VLC, MPV, non-MPRIS fallback)
  Rectangle {
    width: parent.width
    implicitHeight: medCol.implicitHeight + 20
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    Column {
      id: medCol
      anchors.fill: parent
      anchors.margins: 10
      spacing: 4

      RowLayout {
        width: parent.width
        PlainText { text: "Media control"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
        Item { Layout.fillWidth: true }
        PlainText { text: root.players.length + " detected"; color: root.p.muted; font.family: root.p.monoFont; font.pixelSize: 9 }
      }

      ToggleRow {
        width: parent.width
        title: "Pause media on break"
        subtitle: "Browsers, Spotify, VLC, MPV & MPRIS"
        checked: root.s.auto_pause_media !== false
        textColor: root.p.fg; mutedColor: root.p.muted; accentColor: root.p.accent; trackOffColor: root.p.track; hoverColor: root.p.cardHover
        onToggled: function(v) { root.patch({ auto_pause_media: v }) }
      }
      ToggleRow {
        width: parent.width
        title: "Auto-resume after break"
        subtitle: "Only resumes what EyeCare paused"
        checked: root.s.auto_resume_media !== false
        textColor: root.p.fg; mutedColor: root.p.muted; accentColor: root.p.accent; trackOffColor: root.p.track; hoverColor: root.p.cardHover
        onToggled: function(v) { root.patch({ auto_resume_media: v }) }
      }
      ToggleRow {
        width: parent.width
        title: "Mute non-MPRIS audio"
        subtitle: "PipeWire fallback for browser tabs"
        checked: root.s.media_mute_fallback !== false
        textColor: root.p.fg; mutedColor: root.p.muted; accentColor: root.p.accent; trackOffColor: root.p.track; hoverColor: root.p.cardHover
        onToggled: function(v) { root.patch({ media_mute_fallback: v }) }
      }

      // Per-player live rows
      Repeater {
        model: root.players
        delegate: Rectangle {
          width: medCol.width
          height: 30
          radius: 8
          color: root.p.track
          RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 9
            anchors.rightMargin: 6
            spacing: 8
            Rectangle {
              width: 6; height: 6; radius: 3
              color: modelData.status === "Playing" ? root.p.success : root.p.muted
            }
            PlainText {
              Layout.fillWidth: true
              text: String(modelData.identity || "Player")
              color: root.p.fg
              font.family: Style.font.family
              font.pixelSize: 10
              elide: Text.ElideRight
            }
            PlainText {
              text: String(modelData.status || "")
              color: root.p.muted
              font.family: root.p.monoFont
              font.pixelSize: 9
            }
            Rectangle {
              width: 46; height: 20; radius: 10
              color: modelData.status === "Playing" ? root.p.accentSoft : root.p.card
              border.width: 1
              border.color: modelData.status === "Playing" ? root.p.accent : root.p.border
              PlainText {
                anchors.centerIn: parent
                text: modelData.status === "Playing" ? "Pause" : "Play"
                color: modelData.status === "Playing" ? root.p.accent : root.p.fg
                font.family: root.p.monoFont
                font.pixelSize: 9
                font.bold: true
              }
              MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: if (root.service) root.service.toggleMediaPlayer(modelData.bus_name)
              }
            }
          }
        }
      }

      // Manual Pause all / Resume / Scan row
      Row {
        width: parent.width
        spacing: 6
        topPadding: 3
        Rectangle {
          width: (parent.width - 12) / 3; height: 28; radius: 14; color: root.p.accentSoft; border.width: 1; border.color: root.p.accent
          PlainText { anchors.centerIn: parent; text: "Pause all"; color: root.p.accent; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (root.service) root.service.pauseMediaNow() }
        }
        Rectangle {
          width: (parent.width - 12) / 3; height: 28; radius: 14; color: root.p.track; border.width: 1; border.color: root.p.border
          PlainText { anchors.centerIn: parent; text: "Resume"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.weight: Font.Medium }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (root.service) root.service.resumeMediaNow() }
        }
        Rectangle {
          width: (parent.width - 12) / 3; height: 28; radius: 14; color: root.p.track; border.width: 1; border.color: root.p.border
          PlainText { anchors.centerIn: parent; text: "Scan"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.weight: Font.Medium }
          MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (root.service) root.service.refreshMediaPlayers() }
        }
      }
    }
  }

  // Diagnostics & Data Actions
  Rectangle {
    width: parent.width
    implicitHeight: diagRow.implicitHeight + 20
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    Row {
      id: diagRow
      anchors.fill: parent
      anchors.margins: 10
      spacing: 6
      Rectangle {
        width: (parent.width - 6) / 2; height: 28; radius: 14; color: root.p.accentSoft; border.width: 1; border.color: root.p.accent
        PlainText { anchors.centerIn: parent; text: "Test alert"; color: root.p.accent; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (root.service) root.service.testNotification() }
      }
      Rectangle {
        width: (parent.width - 6) / 2; height: 28; radius: 14; color: root.p.urgentSoft; border.width: 1; border.color: root.p.urgent
        PlainText { anchors.centerIn: parent; text: "Clear data"; color: root.p.urgent; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
        MouseArea {
          anchors.fill: parent; cursorShape: Qt.PointingHandCursor
          onClicked: root.requestConfirm("Clear EyeCare History?", "Deletes all recorded work sessions and breaks from eyecare.db.", "clear_history")
        }
      }
    }
  }
}

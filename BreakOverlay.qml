import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import "components"
import "Format.js" as Fmt
import "Theme.js" as Theme

// Cinematic Blurred-Wallpaper & Animated Breathing Orb Break Screen (multi-monitor).
// Animations:
//   - Smooth entrance fade & settle (0.95 -> 1.0)
//   - 3-ring staggered breathing halo (inhale/exhale 4s cycle)
//   - Slow rotating delicate orbital ring with soft beads
//   - Gentle eye-blink cue (~every 5s) encouraging natural blinking
//   - Dynamic "breathe in" / "breathe out" rhythm label inside the orb
//   - Drifting feather-soft ambient aura + pulsing progress arc tip
// Respects Style.duration(...) and Style.reduceMotion. Emergency exit: Ctrl+Alt+Shift+Esc.
Item {
  id: root

  property bool active: false
  property bool completing: false
  property bool isPreview: false
  property int breakRemaining: 20
  property int breakTotal: 20
  property int breakBaseTotal: 20
  property int workDuration: 1200
  property string breakMode: "strict"
  property int overlayOpacity: 84
  property var pausedMedia: []
  property string timeStr: ""
  property bool animationsEnabled: true

  signal postponeRequested()
  signal skipRequested()
  signal extendRequested(int deltaSeconds)
  signal emergencyExit()
  signal previewDismissed()

  readonly property bool animate: active && animationsEnabled && !Style.reduceMotion
  readonly property string homeDir: Quickshell.env("HOME")
  readonly property string wallpaperUrl: "file://" + homeDir + "/.local/state/omarchy/current/background"
  property int wallpaperEpoch: 0
  property bool inhaling: true
  property real eyeScaleY: 1.0
  property real auraPhase: 0.0
  property real tipPulse: 0.0

  property double openedAtMs: 0
  onActiveChanged: {
    if (active) {
      openedAtMs = Date.now()
      wallpaperEpoch += 1
      inhaling = true
      eyeScaleY = 1.0
    }
  }

  // Calm breathing cue alternation (4s inhale / 4s exhale)
  Timer {
    running: root.animate && !root.completing
    interval: 4000
    repeat: true
    onTriggered: root.inhaling = !root.inhaling
  }

  // Gentle eye-blink reminder every 5 seconds
  Timer {
    running: root.animate && !root.completing
    interval: 5000
    repeat: true
    onTriggered: blinkAnim.restart()
  }

  SequentialAnimation {
    id: blinkAnim
    NumberAnimation { target: root; property: "eyeScaleY"; to: 0.12; duration: Style.duration(110); easing.type: Easing.OutCubic }
    NumberAnimation { target: root; property: "eyeScaleY"; to: 1.0; duration: Style.duration(170); easing.type: Easing.OutCubic }
  }

  // Continuous slow pulse for progress arc tip & drifting ambient glow
  SequentialAnimation {
    running: root.animate
    loops: Animation.Infinite
    NumberAnimation { target: root; property: "tipPulse"; from: 0.0; to: 1.0; duration: Style.duration(1400); easing.type: Easing.InOutSine }
    NumberAnimation { target: root; property: "tipPulse"; from: 1.0; to: 0.0; duration: Style.duration(1400); easing.type: Easing.InOutSine }
  }

  SequentialAnimation {
    running: root.animate
    loops: Animation.Infinite
    NumberAnimation { target: root; property: "auraPhase"; from: 0.0; to: 1.0; duration: Style.duration(9000); easing.type: Easing.InOutSine }
    NumberAnimation { target: root; property: "auraPhase"; from: 1.0; to: 0.0; duration: Style.duration(9000); easing.type: Easing.InOutSine }
  }

  readonly property var p: Theme.palette("omarchy", Commons.Color)
  readonly property bool canSkip: isPreview || breakMode !== "strict"
  readonly property bool canShrink: !isPreview && breakTotal > breakBaseTotal
  readonly property real alpha: Math.max(0.20, Math.min(1.0, (Number(overlayOpacity) || 84) / 100.0))
  readonly property color accentCol: completing ? "#7EE2B8" : p.accent

  readonly property real progress: {
    var total = Math.max(1, breakTotal)
    var done = Math.max(0, total - Math.max(0, breakRemaining))
    return completing ? 1.0 : Math.min(1.0, done / total)
  }

  readonly property string mediaLabel: {
    if (!pausedMedia || pausedMedia.length === 0) return ""
    var clean = []
    for (let i = 0; i < pausedMedia.length; i++) clean.push(Fmt.sanitizeText(pausedMedia[i], 28))
    return clean.join(", ")
  }

  Variants {
    model: Quickshell.screens

    PanelWindow {
      id: win
      required property var modelData
      screen: modelData
      visible: root.active
      anchors { top: true; bottom: true; left: true; right: true }
      color: "transparent"
      exclusionMode: ExclusionMode.Ignore
      WlrLayershell.namespace: "omarchy-eyecare-break"
      WlrLayershell.layer: WlrLayer.Overlay
      WlrLayershell.keyboardFocus: root.active ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

      property bool revealed: false

      onVisibleChanged: {
        if (visible) {
          revealed = false
          Qt.callLater(function() {
            revealed = true
            keyTrap.forceActiveFocus()
            orbCanvas.requestPaint()
          })
        } else {
          revealed = false
        }
      }

      // Root scene scaled cleanly by `overlayOpacity`
      Item {
        id: scene
        anchors.fill: parent
        opacity: win.revealed ? root.alpha : 0

        Behavior on opacity {
          NumberAnimation { duration: Style.duration(260); easing.type: Easing.OutCubic }
        }

        // Solid fallback behind blurred wallpaper
        Rectangle {
          anchors.fill: parent
          color: Theme.mix(root.p.bg, "#07090F", 0.55)
        }

        // Live Omarchy wallpaper (hidden source for MultiEffect)
        Image {
          id: wpSource
          anchors.fill: parent
          source: root.active ? (root.wallpaperUrl + "?v=" + root.wallpaperEpoch) : ""
          fillMode: Image.PreserveAspectCrop
          asynchronous: true
          cache: false
          visible: false
          sourceSize.width: Math.max(640, win.width)
          sourceSize.height: Math.max(360, win.height)
        }

        // GPU Gaussian blur matching Omarchy's native lock screen
        MultiEffect {
          anchors.fill: wpSource
          source: wpSource
          autoPaddingEnabled: false
          visible: wpSource.status === Image.Ready
          blurEnabled: true
          blur: 0.92
          blurMax: 112
          blurMultiplier: 1.2
          contrast: -0.06
          brightness: -0.18
        }

        // Drifting soft ambient light blooms
        Canvas {
          id: auraCanvas
          anchors.fill: parent
          antialiasing: true
          property real ph: root.auraPhase
          property color glow: root.accentCol
          onPhChanged: if (available) requestPaint()
          onGlowChanged: if (available) requestPaint()
          onAvailableChanged: if (available) requestPaint()
          onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var w = width, h = height
            if (w <= 0 || h <= 0) return

            var ax = w * (0.28 + 0.14 * ph)
            var ay = h * (0.34 + 0.12 * (1 - ph))
            var g1 = ctx.createRadialGradient(ax, ay, 0, ax, ay, Math.max(w, h) * 0.42)
            g1.addColorStop(0, Qt.rgba(glow.r, glow.g, glow.b, 0.18))
            g1.addColorStop(1, "rgba(0,0,0,0)")
            ctx.fillStyle = g1
            ctx.fillRect(0, 0, w, h)

            var bx = w * (0.74 - 0.12 * ph)
            var by = h * (0.68 - 0.10 * (1 - ph))
            var g2 = ctx.createRadialGradient(bx, by, 0, bx, by, Math.max(w, h) * 0.36)
            g2.addColorStop(0, Qt.rgba(0.55, 0.85, 0.72, 0.11))
            g2.addColorStop(1, "rgba(0,0,0,0)")
            ctx.fillStyle = g2
            ctx.fillRect(0, 0, w, h)
          }
        }

        // Soft cinematic dark vertical vignette
        Rectangle {
          anchors.fill: parent
          gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(0.03, 0.04, 0.08, 0.42) }
            GradientStop { position: 0.5; color: Qt.rgba(0.03, 0.04, 0.08, 0.16) }
            GradientStop { position: 1.0; color: Qt.rgba(0.02, 0.03, 0.06, 0.54) }
          }
        }
      }

      // Crisp full-opacity foreground UI layer
      Item {
        anchors.fill: parent

        Item {
          id: keyTrap
          anchors.fill: parent
          focus: root.active
          Keys.onPressed: function(event) {
            var mods = event.modifiers
            var emergency = (mods & Qt.ControlModifier) && (mods & Qt.AltModifier) && (mods & Qt.ShiftModifier)
            if (emergency && event.key === Qt.Key_Escape) {
              event.accepted = true
              if (root.isPreview) root.previewDismissed()
              else root.emergencyExit()
              return
            }
            if (Date.now() - root.openedAtMs < 600) {
              event.accepted = true
              return
            }
            if (event.key === Qt.Key_Escape && root.canSkip) {
              event.accepted = true
              if (root.isPreview) root.previewDismissed()
              else root.skipRequested()
            } else if (!root.isPreview && event.key === Qt.Key_Up) {
              event.accepted = true
              root.extendRequested(20)
            } else if (!root.isPreview && event.key === Qt.Key_Down && root.canShrink) {
              event.accepted = true
              root.extendRequested(-20)
            }
          }
        }

        // ---------- CENTERPIECE: ANIMATED BREATHING ORB ----------
        Item {
          id: orbStage
          anchors.centerIn: parent
          anchors.verticalCenterOffset: -26
          width: 360
          height: 360
          opacity: win.revealed ? 1 : 0
          scale: win.revealed ? 1 : 0.95

          Behavior on opacity { NumberAnimation { duration: Style.duration(260); easing.type: Easing.OutCubic } }
          Behavior on scale { NumberAnimation { duration: Style.duration(280); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut } }

          // Halo Ring 3 (outermost ripple, slightly delayed feel)
          Rectangle {
            anchors.centerIn: parent
            width: 334
            height: 334
            radius: 167
            color: Qt.rgba(root.accentCol.r, root.accentCol.g, root.accentCol.b, 0.045)
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.07)
            scale: 0.94

            SequentialAnimation on scale {
              running: root.animate
              loops: Animation.Infinite
              NumberAnimation { from: 0.92; to: 1.08; duration: Style.duration(4000); easing.type: Easing.InOutSine }
              NumberAnimation { from: 1.08; to: 0.92; duration: Style.duration(4000); easing.type: Easing.InOutSine }
            }
            SequentialAnimation on opacity {
              running: root.animate
              loops: Animation.Infinite
              NumberAnimation { from: 0.45; to: 1.0; duration: Style.duration(4000); easing.type: Easing.InOutSine }
              NumberAnimation { from: 1.0; to: 0.45; duration: Style.duration(4000); easing.type: Easing.InOutSine }
            }
          }

          // Slow rotating orbital constellation ring (delicate stardust beads)
          Item {
            id: orbitLayer
            anchors.centerIn: parent
            width: 292
            height: 292

            RotationAnimation on rotation {
              running: root.animate
              loops: Animation.Infinite
              from: 0
              to: 360
              duration: Style.duration(36000)
            }

            Repeater {
              model: 12
              delegate: Rectangle {
                property real angle: (index / 12) * Math.PI * 2
                property real rad: 144
                width: index % 3 === 0 ? 5 : 3
                height: width
                radius: width / 2
                x: orbitLayer.width / 2 + Math.cos(angle) * rad - width / 2
                y: orbitLayer.height / 2 + Math.sin(angle) * rad - height / 2
                color: index % 3 === 0 ? root.accentCol : "#FFFFFF"
                opacity: index % 3 === 0 ? 0.58 : 0.24
              }
            }
          }

          // Halo Ring 2 (middle breathing aura)
          Rectangle {
            anchors.centerIn: parent
            width: 266
            height: 266
            radius: 133
            color: Qt.rgba(root.accentCol.r, root.accentCol.g, root.accentCol.b, 0.11)
            scale: 0.96

            SequentialAnimation on scale {
              running: root.animate
              loops: Animation.Infinite
              NumberAnimation { from: 0.94; to: 1.07; duration: Style.duration(4000); easing.type: Easing.InOutSine }
              NumberAnimation { from: 1.07; to: 0.94; duration: Style.duration(4000); easing.type: Easing.InOutSine }
            }
          }

          // Frosted core circle cradling the timer (subtle breath)
          Rectangle {
            anchors.centerIn: parent
            width: 214
            height: 214
            radius: 107
            color: Qt.rgba(1, 1, 1, 0.065)
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.16)
            scale: root.inhaling && !root.completing ? 1.02 : 0.99

            Behavior on scale {
              NumberAnimation { duration: Style.duration(3800); easing.type: Easing.InOutSine }
            }
          }

          // Sculptural curved progress arc with pulsing luminous tip dot
          Canvas {
            id: orbCanvas
            anchors.fill: parent
            antialiasing: true
            property real prog: root.progress
            property color arcCol: root.accentCol
            property real pulse: root.tipPulse
            Behavior on prog { NumberAnimation { duration: Style.duration(260); easing.type: Easing.OutCubic } }
            onProgChanged: if (available) requestPaint()
            onArcColChanged: if (available) requestPaint()
            onPulseChanged: if (available) requestPaint()
            onAvailableChanged: if (available) requestPaint()
            onPaint: {
              var ctx = getContext("2d")
              ctx.reset()
              var w = width, h = height
              if (w <= 0 || h <= 0) return
              var cx = w / 2, cy = h / 2
              var r = 107

              // Subtle circular track
              ctx.beginPath()
              ctx.arc(cx, cy, r, 0, Math.PI * 2)
              ctx.strokeStyle = "rgba(255, 255, 255, 0.14)"
              ctx.lineWidth = 3
              ctx.stroke()

              var p = Math.max(0, Math.min(1, prog))
              if (p > 0.002) {
                const start = -Math.PI / 2
                const end = start + Math.PI * 2 * p

                // Soft glow under progress arc
                ctx.beginPath()
                ctx.arc(cx, cy, r, start, end)
                ctx.strokeStyle = Qt.rgba(arcCol.r, arcCol.g, arcCol.b, 0.28)
                ctx.lineWidth = 8
                ctx.lineCap = "round"
                ctx.stroke()

                // Crisp main arc
                ctx.beginPath()
                ctx.arc(cx, cy, r, start, end)
                ctx.strokeStyle = arcCol
                ctx.lineWidth = 4
                ctx.lineCap = "round"
                ctx.stroke()

                // Pulsing luminous endpoint orb
                const tx = cx + Math.cos(end) * r
                const ty = cy + Math.sin(end) * r
                const haloR = 6.5 + pulse * 4.5
                ctx.beginPath()
                ctx.arc(tx, ty, haloR, 0, Math.PI * 2)
                ctx.fillStyle = Qt.rgba(arcCol.r, arcCol.g, arcCol.b, 0.36 - pulse * 0.12)
                ctx.fill()
                ctx.beginPath()
                ctx.arc(tx, ty, 3.6, 0, Math.PI * 2)
                ctx.fillStyle = "#FFFFFF"
                ctx.fill()
              }
            }
          }

          // Countdown + blinking eye glyph + breathing cue inside the orb
          Column {
            anchors.centerIn: parent
            spacing: 4

            Item {
              anchors.horizontalCenter: parent.horizontalCenter
              width: 24
              height: 22

              PlainText {
                anchors.centerIn: parent
                text: root.completing ? "󰗡" : "󰈈"
                color: root.completing ? "#9AE6B4" : Qt.rgba(1, 1, 1, 0.78)
                font.family: Style.font.family
                font.pixelSize: 19
                transform: Scale {
                  origin.x: 9
                  origin.y: 11
                  yScale: root.completing ? 1.0 : root.eyeScaleY
                }
              }
            }

            PlainText {
              anchors.horizontalCenter: parent.horizontalCenter
              text: root.completing ? "00:00" : Fmt.formatCountdown(root.breakRemaining)
              color: "#FFFFFF"
              font.family: root.p.monoFont
              font.pixelSize: 44
              font.weight: Font.Medium
              font.letterSpacing: 1
            }

            PlainText {
              anchors.horizontalCenter: parent.horizontalCenter
              text: root.completing ? "refreshed" : (root.inhaling ? "breathe in" : "breathe out")
              color: Qt.rgba(1, 1, 1, 0.60)
              font.family: "Adwaita Sans"
              font.pixelSize: 11
              font.letterSpacing: 1.5
              opacity: root.inhaling ? 0.92 : 0.62
              Behavior on opacity { NumberAnimation { duration: Style.duration(280); easing.type: Easing.OutCubic } }
            }
          }
        }

        // ---------- EDITORIAL COPY BELOW THE ORB ----------
        Column {
          anchors.horizontalCenter: parent.horizontalCenter
          anchors.top: orbStage.bottom
          anchors.topMargin: 8
          spacing: 6
          opacity: win.revealed ? 1 : 0
          Behavior on opacity { NumberAnimation { duration: Style.duration(280); easing.type: Easing.OutCubic } }

          PlainText {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.completing ? "Your eyes are refreshed" : "Rest your eyes"
            color: "#FFFFFF"
            font.family: "Liberation Serif"
            font.pixelSize: 32
            font.italic: true
          }

          PlainText {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.completing
              ? "Welcome back to your workspace"
              : "Look far away for a moment and blink gently"
            color: Qt.rgba(1, 1, 1, 0.72)
            font.family: "Adwaita Sans"
            font.pixelSize: 14
          }
        }

        // ---------- QUIET BOTTOM CONTROLS ----------
        Column {
          anchors.horizontalCenter: parent.horizontalCenter
          anchors.bottom: parent.bottom
          anchors.bottomMargin: 36
          spacing: 12
          opacity: win.revealed ? 1 : 0
          Behavior on opacity { NumberAnimation { duration: Style.duration(280); easing.type: Easing.OutCubic } }

          PlainText {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: root.mediaLabel !== ""
            text: "󰏤   Paused " + root.mediaLabel
            color: Qt.rgba(1, 1, 1, 0.64)
            font.family: "Adwaita Sans"
            font.pixelSize: 12
          }

          Row {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !root.completing
            spacing: 10

            Rectangle {
              visible: root.canSkip
              height: 34
              width: skRow.implicitWidth + 24
              radius: 17
              color: skMa.containsMouse ? Qt.rgba(1, 1, 1, 0.22) : Qt.rgba(1, 1, 1, 0.11)
              border.width: 1
              border.color: Qt.rgba(1, 1, 1, 0.20)
              KeyCap {
                id: skRow
                anchors.centerIn: parent
                keyLabel: "esc"
                text: root.isPreview ? "Close" : "Skip"
                capBg: Qt.rgba(1, 1, 1, 0.14)
                capBorder: Qt.rgba(1, 1, 1, 0.24)
                capFg: "#FFFFFF"
                textColor: "#FFFFFF"
                monoFont: root.p.monoFont
              }
              MouseArea {
                id: skMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: root.isPreview ? root.previewDismissed() : root.skipRequested()
              }
            }

            Rectangle {
              visible: !root.isPreview
              height: 34
              width: pRow.implicitWidth + 24
              radius: 17
              color: pMa.containsMouse ? Qt.rgba(1, 1, 1, 0.22) : Qt.rgba(1, 1, 1, 0.11)
              border.width: 1
              border.color: Qt.rgba(1, 1, 1, 0.20)
              KeyCap {
                id: pRow
                anchors.centerIn: parent
                keyLabel: "↑"
                text: "+20s"
                capBg: Qt.rgba(1, 1, 1, 0.14)
                capBorder: Qt.rgba(1, 1, 1, 0.24)
                capFg: "#FFFFFF"
                textColor: "#FFFFFF"
                monoFont: root.p.monoFont
              }
              MouseArea {
                id: pMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: root.extendRequested(20)
              }
            }

            Rectangle {
              visible: root.canShrink
              height: 34
              width: mRow.implicitWidth + 24
              radius: 17
              color: mMa.containsMouse ? Qt.rgba(1, 1, 1, 0.22) : Qt.rgba(1, 1, 1, 0.11)
              border.width: 1
              border.color: Qt.rgba(1, 1, 1, 0.20)
              KeyCap {
                id: mRow
                anchors.centerIn: parent
                keyLabel: "↓"
                text: "−20s"
                capBg: Qt.rgba(1, 1, 1, 0.14)
                capBorder: Qt.rgba(1, 1, 1, 0.24)
                capFg: "#FFFFFF"
                textColor: "#FFFFFF"
                monoFont: root.p.monoFont
              }
              MouseArea {
                id: mMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: root.extendRequested(-20)
              }
            }
          }

          PlainText {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Ctrl+Alt+Shift+Esc"
            color: Qt.rgba(1, 1, 1, 0.30)
            font.family: root.p.monoFont
            font.pixelSize: 10
          }
        }
      }
    }
  }
}

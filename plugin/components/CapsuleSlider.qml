import QtQuick
import qs.Commons

// Compact high-contrast filled capsule slider with icon inside the active handle.
Item {
  id: root

  property string label: ""
  property string valueText: ""
  property string icon: "󰔛"
  property real minVal: 5
  property real maxVal: 60
  property real stepSize: 5
  property real value: 20
  property color trackColor: "#2a3042"
  property color fillColor: "#7aa2f7"
  property color fillInk: "#111318"
  property color labelColor: "#dce2f5"
  property color mutedColor: "#b4bee6"
  property string monoFont: "JetBrainsMono Nerd Font"

  signal committed(real newValue)

  property real dragValue: value
  property bool dragging: false

  onValueChanged: {
    if (!dragging) dragValue = value
  }

  readonly property real displayVal: dragging ? dragValue : value
  readonly property real fraction: {
    var span = Math.max(0.001, maxVal - minVal)
    return Math.max(0, Math.min(1, (displayVal - minVal) / span))
  }

  function snap(v) {
    var clamped = Math.max(minVal, Math.min(maxVal, v))
    var s = Math.max(1, stepSize)
    var snapped = Math.round((clamped - minVal) / s) * s + minVal
    return Math.max(minVal, Math.min(maxVal, snapped))
  }

  function valueFromX(px) {
    var pad = 14
    var usable = Math.max(1, track.width - pad * 2)
    var f = Math.max(0, Math.min(1, (px - pad) / usable))
    return snap(minVal + f * (maxVal - minVal))
  }

  implicitHeight: 46

  Column {
    anchors.fill: parent
    spacing: 4

    Row {
      width: parent.width
      PlainText {
        width: parent.width * 0.6
        text: root.label
        color: root.labelColor
        font.family: Style.font.family
        font.pixelSize: 11
        font.weight: Font.Medium
      }
      PlainText {
        width: parent.width * 0.4
        horizontalAlignment: Text.AlignRight
        text: root.dragging ? (Math.round(root.dragValue) + root.valueText.replace(/^[0-9]+/, "")) : root.valueText
        color: root.mutedColor
        font.family: root.monoFont
        font.pixelSize: 11
        font.weight: Font.DemiBold
      }
    }

    Rectangle {
      id: track
      width: parent.width
      height: 26
      radius: 13
      color: root.trackColor
      border.width: 1
      border.color: Qt.rgba(root.labelColor.r, root.labelColor.g, root.labelColor.b, 0.14)
      clip: true

      Rectangle {
        id: fill
        height: parent.height
        radius: 13
        width: Math.max(32, Math.round(parent.width * root.fraction))
        color: root.fillColor

        Behavior on width {
          enabled: !root.dragging
          NumberAnimation { duration: Style.duration(130); easing.type: Easing.OutCubic }
        }

        PlainText {
          anchors.right: parent.right
          anchors.rightMargin: 9
          anchors.verticalCenter: parent.verticalCenter
          text: root.icon
          color: root.fillInk
          font.family: Style.font.family
          font.pixelSize: 13
        }
      }

      MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onPressed: function(mouse) {
          root.dragging = true
          root.dragValue = root.valueFromX(mouse.x)
        }
        onPositionChanged: function(mouse) {
          if (root.dragging) root.dragValue = root.valueFromX(mouse.x)
        }
        onReleased: {
          if (root.dragging) {
            var finalVal = root.dragValue
            root.dragging = false
            root.committed(finalVal)
          }
        }
        onWheel: function(wheel) {
          var dir = wheel.angleDelta.y > 0 ? 1 : -1
          var next = root.snap(root.value + dir * root.stepSize)
          if (next !== root.value) root.committed(next)
        }
      }
    }
  }
}

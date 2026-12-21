import QtQuick
import qs.Commons

// Compact high-contrast 12-hour sparkline for the Now pulse card.
Item {
  id: root

  property var hourlyBreaks: []
  property var hourlyWork: []
  property color activeColor: "#7aa2f7"
  property color secondaryColor: "#e0af68"
  property color trackColor: "#2f3549"
  property color labelColor: "#a9b1d6"
  property string monoFont: "JetBrainsMono Nerd Font"

  readonly property int currentHour: new Date().getHours()

  readonly property var windowData: {
    var srcB = hourlyBreaks || []
    var srcW = hourlyWork || []
    var out = []
    var maxB = 1
    for (var i = 11; i >= 0; i--) {
      var h = (currentHour - i + 24) % 24
      var b = Number(srcB[h]) || 0
      var w = Number(srcW[h]) || 0
      if (b > maxB) maxB = b
      out.push({ hour: h, label: (h < 10 ? "0" + h : "" + h), breaks: b, work: w })
    }
    for (var j = 0; j < out.length; j++) {
      out[j].frac = out[j].breaks > 0 ? Math.max(0.32, out[j].breaks / maxB) : (out[j].work > 60 ? 0.16 : 0)
    }
    return out
  }

  implicitHeight: 46

  Row {
    id: barsRow
    anchors.top: parent.top
    anchors.left: parent.left
    anchors.right: parent.right
    height: 30
    spacing: 5

    Repeater {
      model: root.windowData
      delegate: Item {
        width: (barsRow.width - 55) / 12
        height: barsRow.height

        Rectangle {
          anchors.bottom: parent.bottom
          width: parent.width
          radius: 4
          height: modelData.frac > 0 ? Math.max(4, parent.height * modelData.frac) : 3
          color: modelData.breaks > 0
            ? root.activeColor
            : (modelData.work > 60 ? Qt.rgba(root.secondaryColor.r, root.secondaryColor.g, root.secondaryColor.b, 0.72) : root.trackColor)
        }
      }
    }
  }

  Row {
    anchors.bottom: parent.bottom
    anchors.left: parent.left
    anchors.right: parent.right
    height: 13

    Repeater {
      model: root.windowData
      delegate: PlainText {
        width: (barsRow.width - 55) / 12 + (index < 11 ? 5 : 0)
        text: index % 3 === 0 ? modelData.label : ""
        color: root.labelColor
        font.family: root.monoFont
        font.pixelSize: 9
      }
    }
  }
}

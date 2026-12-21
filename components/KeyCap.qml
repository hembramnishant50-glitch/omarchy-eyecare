import QtQuick
import qs.Commons

// High-contrast compact keycap badge.
Row {
  id: root

  property string keyLabel: ""
  property string text: ""
  property color capBg: Qt.rgba(1, 1, 1, 0.14)
  property color capBorder: Qt.rgba(1, 1, 1, 0.24)
  property color capFg: "#F0F2FA"
  property color textColor: "#B8C0DC"
  property string monoFont: "JetBrainsMono Nerd Font"

  spacing: 4

  Rectangle {
    visible: root.keyLabel !== ""
    anchors.verticalCenter: parent.verticalCenter
    height: 17
    width: Math.max(17, kLbl.implicitWidth + 8)
    radius: 5
    color: root.capBg
    border.width: 1
    border.color: root.capBorder

    PlainText {
      id: kLbl
      anchors.centerIn: parent
      text: root.keyLabel
      color: root.capFg
      font.family: root.monoFont
      font.pixelSize: 9
      font.bold: true
    }
  }

  PlainText {
    visible: root.text !== ""
    anchors.verticalCenter: parent.verticalCenter
    text: root.text
    color: root.textColor
    font.family: Style.font.family
    font.pixelSize: 10
  }
}

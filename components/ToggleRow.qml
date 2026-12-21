import QtQuick
import qs.Commons

// Compact high-contrast toggle switch row.
Rectangle {
  id: root

  property string title: ""
  property string subtitle: ""
  property bool checked: false
  property color textColor: "#dce2f5"
  property color mutedColor: "#9aa5ce"
  property color accentColor: "#7aa2f7"
  property color trackOffColor: "#333952"
  property color hoverColor: "#2d3249"

  signal toggled(bool value)

  implicitHeight: subtitle !== "" ? 46 : 36
  radius: 10
  color: hoverArea.containsMouse ? root.hoverColor : "transparent"

  Row {
    anchors.fill: parent
    anchors.leftMargin: 8
    anchors.rightMargin: 8
    spacing: 10

    Column {
      anchors.verticalCenter: parent.verticalCenter
      width: parent.width - 52
      spacing: 1

      PlainText {
        width: parent.width
        text: root.title
        color: root.textColor
        font.family: Style.font.family
        font.pixelSize: 12
        font.weight: Font.Medium
        elide: Text.ElideRight
      }

      PlainText {
        width: parent.width
        visible: root.subtitle !== ""
        text: root.subtitle
        color: root.mutedColor
        font.family: Style.font.family
        font.pixelSize: 10
        elide: Text.ElideRight
      }
    }

    Rectangle {
      anchors.verticalCenter: parent.verticalCenter
      width: 40
      height: 22
      radius: 11
      color: root.checked ? root.accentColor : root.trackOffColor
      border.width: 1
      border.color: root.checked ? root.accentColor : Qt.rgba(root.textColor.r, root.textColor.g, root.textColor.b, 0.22)

      Behavior on color {
        ColorAnimation { duration: Style.duration(140); easing.type: Easing.OutCubic }
      }

      Rectangle {
        width: 16
        height: 16
        radius: 8
        anchors.verticalCenter: parent.verticalCenter
        x: root.checked ? parent.width - width - 3 : 3
        color: "#FFFFFF"

        Behavior on x {
          NumberAnimation { duration: Style.duration(140); easing.type: Easing.OutCubic }
        }
      }
    }
  }

  MouseArea {
    id: hoverArea
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: root.toggled(!root.checked)
  }
}

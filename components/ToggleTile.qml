import QtQuick
import qs.Commons

// Tactile native toggle tile with crisp high-contrast icon badge & compact 46px height.
Rectangle {
  id: root

  property string icon: "󰈈"
  property string title: ""
  property string subtitle: ""
  property bool active: false
  property color activeColor: "#7aa2f7"
  property color activeInk: "#111318"
  property color cardColor: "#24283b"
  property color cardHover: "#2d3249"
  property color borderColor: "#3b4261"
  property color fgColor: "#dce2f5"
  property color mutedColor: "#9aa5ce"

  signal clicked()

  implicitHeight: 46
  radius: 12
  color: ma.containsMouse ? root.cardHover : root.cardColor
  border.width: 1
  border.color: root.active
    ? Qt.rgba(root.activeColor.r, root.activeColor.g, root.activeColor.b, 0.55)
    : root.borderColor

  Behavior on color { ColorAnimation { duration: Style.duration(120); easing.type: Easing.OutCubic } }

  Row {
    anchors.fill: parent
    anchors.leftMargin: 9
    anchors.rightMargin: 8
    spacing: 8

    Rectangle {
      width: 28
      height: 28
      radius: 14
      anchors.verticalCenter: parent.verticalCenter
      color: root.active ? root.activeColor : Qt.rgba(root.fgColor.r, root.fgColor.g, root.fgColor.b, 0.14)

      Behavior on color { ColorAnimation { duration: Style.duration(140); easing.type: Easing.OutCubic } }

      PlainText {
        anchors.centerIn: parent
        text: root.icon
        color: root.active ? root.activeInk : root.fgColor
        font.family: Style.font.family
        font.pixelSize: 13
      }
    }

    Column {
      anchors.verticalCenter: parent.verticalCenter
      width: parent.width - 36
      spacing: 0

      PlainText {
        width: parent.width
        text: root.title
        color: root.fgColor
        font.family: Style.font.family
        font.pixelSize: 11
        font.weight: Font.DemiBold
        opacity: root.active ? 1.0 : 0.82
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
  }

  MouseArea {
    id: ma
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: root.clicked()
  }
}

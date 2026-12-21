import QtQuick
import qs.Commons

// Soft botanical confirmation modal for destructive actions.
Rectangle {
  id: root

  property bool active: false
  property string title: "Confirm Action"
  property string message: ""
  property string confirmLabel: "Confirm"
  property color bgColor: "#17201C"
  property color borderColor: "#283630"
  property color textColor: "#ECF1ED"
  property color mutedColor: "#8D9C94"
  property color dangerColor: "#DC8A80"
  property color surfaceAltColor: "#1E2924"

  signal confirmed()
  signal cancelled()

  visible: active
  color: Qt.rgba(0.04, 0.06, 0.05, 0.72)
  z: 100

  MouseArea { anchors.fill: parent; onClicked: root.cancelled() }

  Rectangle {
    anchors.centerIn: parent
    width: Math.min(430, parent.width - 40)
    implicitHeight: col.implicitHeight + 48
    radius: 22
    color: root.bgColor
    border.width: 1
    border.color: root.borderColor

    MouseArea { anchors.fill: parent }

    Column {
      id: col
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.top: parent.top
      anchors.margins: 24
      spacing: 14

      PlainText {
        width: parent.width
        text: root.title
        color: root.textColor
        font.family: "Liberation Serif"
        font.pixelSize: 22
        font.bold: true
        wrapMode: Text.WordWrap
      }

      PlainText {
        width: parent.width
        text: root.message
        color: root.mutedColor
        font.family: Style.font.family
        font.pixelSize: 13
        lineHeight: 1.4
        wrapMode: Text.WordWrap
      }

      Row {
        anchors.right: parent.right
        spacing: 10

        Rectangle {
          width: 96
          height: 38
          radius: 19
          color: cancelArea.containsMouse ? Qt.lighter(root.surfaceAltColor, 1.15) : root.surfaceAltColor
          border.width: 1
          border.color: root.borderColor

          PlainText {
            anchors.centerIn: parent
            text: "Cancel"
            color: root.textColor
            font.family: Style.font.family
            font.pixelSize: 13
          }

          MouseArea {
            id: cancelArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.cancelled()
          }
        }

        Rectangle {
          width: 120
          height: 38
          radius: 19
          color: confirmArea.containsMouse ? Qt.lighter(root.dangerColor, 1.08) : root.dangerColor

          PlainText {
            anchors.centerIn: parent
            text: root.confirmLabel
            color: "#151111"
            font.family: Style.font.family
            font.pixelSize: 13
            font.bold: true
          }

          MouseArea {
            id: confirmArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.confirmed()
          }
        }
      }
    }
  }
}

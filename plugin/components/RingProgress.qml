import QtQuick
import qs.Commons

// Organic rounded progress ring that reliably paints on Wayland PanelWindow show.
Item {
  id: root

  property real progress: 0.0
  property real lineWidth: 10
  property color trackColor: "#1E2924"
  property color fillColor: "#8FBF9F"
  property string centerText: ""
  property string subText: ""
  property color textColor: "#ECF1ED"
  property color mutedColor: "#8D9C94"
  property int centerFontSize: 26
  property string centerFontFamily: "JetBrainsMono Nerd Font"

  property real animatedProgress: Math.max(0, Math.min(1, progress))

  Behavior on animatedProgress {
    NumberAnimation { duration: Style.duration(220); easing.type: Easing.OutCubic }
  }

  function repaint() {
    if (canvas.available) canvas.requestPaint()
  }

  onAnimatedProgressChanged: repaint()
  onTrackColorChanged: repaint()
  onFillColorChanged: repaint()
  onLineWidthChanged: repaint()
  onWidthChanged: repaint()
  onHeightChanged: repaint()
  onVisibleChanged: if (visible) repaint()
  Component.onCompleted: Qt.callLater(repaint)

  Canvas {
    id: canvas
    anchors.fill: parent
    antialiasing: true
    renderStrategy: Canvas.Threaded
    onAvailableChanged: if (available) requestPaint()
    onVisibleChanged: if (visible && available) requestPaint()

    onPaint: {
      var ctx = getContext("2d")
      var w = width
      var h = height
      if (w <= 0 || h <= 0) return
      ctx.reset()
      var cx = w / 2
      var cy = h / 2
      var r = Math.max(4, Math.min(w, h) / 2 - root.lineWidth / 2 - 3)

      // Soft outer track
      ctx.beginPath()
      ctx.arc(cx, cy, r, 0, Math.PI * 2)
      ctx.strokeStyle = root.trackColor
      ctx.lineWidth = root.lineWidth
      ctx.lineCap = "round"
      ctx.stroke()

      // Active botanical arc
      var p = Math.max(0, Math.min(1, root.animatedProgress))
      if (p > 0.002) {
        var start = -Math.PI / 2
        var end = start + Math.PI * 2 * p
        ctx.beginPath()
        ctx.arc(cx, cy, r, start, end)
        ctx.strokeStyle = root.fillColor
        ctx.lineWidth = root.lineWidth
        ctx.lineCap = "round"
        ctx.stroke()
      }
    }
  }

  Column {
    anchors.centerIn: parent
    spacing: 3

    PlainText {
      anchors.horizontalCenter: parent.horizontalCenter
      visible: root.centerText !== ""
      text: root.centerText
      color: root.textColor
      font.family: root.centerFontFamily
      font.pixelSize: root.centerFontSize
      font.bold: true
    }

    PlainText {
      anchors.horizontalCenter: parent.horizontalCenter
      visible: root.subText !== ""
      text: root.subText
      color: root.mutedColor
      font.family: Style.font.family
      font.pixelSize: 12
    }
  }
}

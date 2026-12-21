import QtQuick
import qs.Commons

// Soft pill-bar chart with botanical sage styling and reliable Wayland painting.
Item {
  id: root

  property var values: []
  property var labels: []
  property color barColor: "#8FBF9F"
  property color secondaryColor: "#72C49A"
  property var secondaryValues: []
  property color gridColor: "#24312B"
  property color labelColor: "#8D9C94"
  property int labelStep: 1

  function repaint() {
    if (canvas.available) canvas.requestPaint()
  }

  onValuesChanged: repaint()
  onSecondaryValuesChanged: repaint()
  onLabelsChanged: repaint()
  onBarColorChanged: repaint()
  onGridColorChanged: repaint()
  onWidthChanged: repaint()
  onHeightChanged: repaint()
  onVisibleChanged: if (visible) repaint()
  Component.onCompleted: Qt.callLater(repaint)

  Canvas {
    id: canvas
    anchors.fill: parent
    antialiasing: true
    onAvailableChanged: if (available) requestPaint()

    onPaint: {
      var ctx = getContext("2d")
      var w = width
      var h = height
      if (w < 40 || h < 40) return
      ctx.reset()

      var data = root.values || []
      var sec = root.secondaryValues || []
      var labs = root.labels || []
      var n = data.length
      if (n === 0) return

      var padLeft = 10
      var padRight = 10
      var padTop = 16
      var padBottom = 26
      var chartW = w - padLeft - padRight
      var chartH = h - padTop - padBottom

      var maxVal = 1
      for (var i = 0; i < n; i++) {
        var v = Number(data[i]) || 0
        if (v > maxVal) maxVal = v
      }

      // Delicate dashed-feel horizontal guidelines
      ctx.strokeStyle = root.gridColor
      ctx.lineWidth = 1
      for (var g = 0; g <= 2; g++) {
        var gy = Math.round(padTop + chartH * (g / 2)) + 0.5
        ctx.beginPath()
        ctx.moveTo(padLeft, gy)
        ctx.lineTo(w - padRight, gy)
        ctx.stroke()
      }

      var slotW = chartW / n
      var barW = Math.max(5, Math.min(26, slotW * 0.56))
      var step = Math.max(1, root.labelStep)

      for (var j = 0; j < n; j++) {
        var val = Math.max(0, Number(data[j]) || 0)
        var frac = maxVal > 0 ? val / maxVal : 0
        var bh = val > 0 ? Math.max(4, frac * chartH) : 0
        var bx = padLeft + j * slotW + (slotW - barW) / 2
        var by = padTop + chartH - bh

        // Soft capsule track
        ctx.fillStyle = root.gridColor
        ctx.globalAlpha = 0.28
        var tr = Math.min(barW / 2, 7)
        ctx.beginPath()
        ctx.roundedRect(bx, padTop, barW, chartH, tr, tr)
        ctx.fill()
        ctx.globalAlpha = 1.0

        // Pill bar
        if (bh > 0) {
          ctx.fillStyle = root.barColor
          var rad = Math.min(barW / 2, bh / 2, 7)
          ctx.beginPath()
          ctx.roundedRect(bx, by, barW, bh, rad, rad)
          ctx.fill()
        }

        // Break marker leaf-dot
        if (sec.length > j && (Number(sec[j]) || 0) > 0) {
          var sv = Number(sec[j]) || 0
          ctx.fillStyle = root.secondaryColor
          ctx.beginPath()
          ctx.arc(bx + barW / 2, Math.max(padTop - 5, by - 7), Math.min(4.5, 2.5 + sv * 0.5), 0, Math.PI * 2)
          ctx.fill()
        }

        if (j % step === 0 && j < labs.length) {
          ctx.fillStyle = root.labelColor
          ctx.font = "11px " + Style.font.family
          ctx.textAlign = "center"
          ctx.textBaseline = "top"
          ctx.fillText(String(labs[j]), bx + barW / 2, padTop + chartH + 8)
        }
      }
    }
  }
}

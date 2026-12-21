import QtQuick
import QtQuick.Layouts
import qs.Commons
import "../components"
import "../Format.js" as Fmt
import "../Theme.js" as Theme

// Compact high-contrast Analytics & Timeline view ("Stats").
Column {
  id: root

  property var service: null
  property var p: Theme.palette("omarchy", null)
  property string rangeKey: "7d"
  property string customStart: ""
  property string customEnd: ""

  readonly property var report: (service && service.analyticsData) ? service.analyticsData : ({})
  readonly property var days: report.days || []
  readonly property var todayTimeline: (service && service.eyeState && service.eyeState.today && service.eyeState.today.timeline)
    ? service.eyeState.today.timeline : []

  function loadRange(k) {
    rangeKey = k
    if (service) service.fetchAnalytics(k, customStart.trim(), customEnd.trim())
  }

  onVisibleChanged: if (visible && service) loadRange(rangeKey)
  Component.onCompleted: {
    var now = new Date()
    customEnd = now.toISOString().slice(0, 10)
    customStart = new Date(Date.now() - 6 * 86400000).toISOString().slice(0, 10)
  }

  readonly property var chartLabels: {
    var out = []
    for (var i = 0; i < days.length; i++) out.push(days[i].label || "")
    return out
  }
  readonly property var chartWorkMins: {
    var out = []
    for (var i = 0; i < days.length; i++) out.push(Math.round((Number(days[i].total_work_time) || 0) / 60))
    return out
  }
  readonly property var chartBreaks: {
    var out = []
    for (var i = 0; i < days.length; i++) out.push(Number(days[i].completed_breaks) || 0)
    return out
  }

  spacing: 8

  // Range pills
  Row {
    width: parent.width
    spacing: 5
    Repeater {
      model: [
        { key: "today", label: "Today" },
        { key: "yesterday", label: "Yest" },
        { key: "7d", label: "7d" },
        { key: "30d", label: "30d" },
        { key: "custom", label: "Custom" }
      ]
      delegate: Rectangle {
        property bool active: root.rangeKey === modelData.key
        width: (parent.width - 20) / 5
        height: 28
        radius: 14
        color: active ? root.p.accent : (rm.containsMouse ? root.p.cardHover : root.p.card)
        border.width: 1
        border.color: active ? root.p.accent : root.p.border
        PlainText {
          anchors.centerIn: parent
          text: modelData.label
          color: active ? root.p.accentInk : root.p.fg
          font.family: root.p.monoFont
          font.pixelSize: 10
          font.weight: active ? Font.Bold : Font.Medium
        }
        MouseArea {
          id: rm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
          onClicked: root.loadRange(modelData.key)
        }
      }
    }
  }

  // Custom range inputs
  Row {
    visible: root.rangeKey === "custom"
    width: parent.width
    spacing: 6
    Rectangle {
      width: (parent.width - 66) / 2; height: 28; radius: 8; color: root.p.card; border.width: 1; border.color: root.p.border
      TextInput {
        anchors.fill: parent; anchors.margins: 6; text: root.customStart; color: root.p.fg
        font.family: root.p.monoFont; font.pixelSize: 11; selectByMouse: true
        onTextEdited: root.customStart = text; onAccepted: root.loadRange("custom")
      }
    }
    Rectangle {
      width: (parent.width - 66) / 2; height: 28; radius: 8; color: root.p.card; border.width: 1; border.color: root.p.border
      TextInput {
        anchors.fill: parent; anchors.margins: 6; text: root.customEnd; color: root.p.fg
        font.family: root.p.monoFont; font.pixelSize: 11; selectByMouse: true
        onTextEdited: root.customEnd = text; onAccepted: root.loadRange("custom")
      }
    }
    Rectangle {
      width: 54; height: 28; radius: 14; color: root.p.accent
      PlainText { anchors.centerIn: parent; text: "Go"; color: root.p.accentInk; font.family: root.p.monoFont; font.pixelSize: 11; font.bold: true }
      MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.loadRange("custom") }
    }
  }

  // 2x2 Summary Bento Tiles
  Grid {
    width: parent.width
    columns: 2
    rowSpacing: 7
    columnSpacing: 7

    Repeater {
      model: [
        { val: Fmt.formatDuration(report.total_work_time || 0), lbl: "screen time", sub: "avg " + Fmt.formatShortDuration(report.daily_avg_work || 0) + "/day" },
        { val: String(Number(report.total_breaks) || 0), lbl: "breaks taken", sub: "avg " + (Number(report.avg_break_duration) || 0) + "s rest" },
        { val: (Number(report.compliance) || 0).toFixed(1) + "%", lbl: "compliance", sub: (Number(report.total_missed) || 0) + " missed · " + (Number(report.total_skipped) || 0) + " skip" },
        { val: Fmt.formatDuration(report.longest_session || 0), lbl: "longest focus", sub: (Number(report.active_days) || 0) + "/" + (Number(report.num_days) || 0) + " active days" }
      ]
      delegate: Rectangle {
        width: (parent.width - 7) / 2
        height: 60
        radius: 12
        color: root.p.card
        border.width: 1
        border.color: root.p.border
        Column {
          anchors.verticalCenter: parent.verticalCenter
          anchors.left: parent.left; anchors.leftMargin: 11
          anchors.right: parent.right; anchors.rightMargin: 11
          spacing: 1
          PlainText { text: modelData.lbl.toUpperCase(); color: root.p.muted; font.family: root.p.monoFont; font.pixelSize: 9; font.weight: Font.Bold }
          PlainText { text: modelData.val; color: root.p.fg; font.family: root.p.monoFont; font.pixelSize: 16; font.bold: true }
          PlainText { text: modelData.sub; color: root.p.muted; font.family: Style.font.family; font.pixelSize: 10; elide: Text.ElideRight; width: parent.width }
        }
      }
    }
  }

  // Trend Chart Card
  Rectangle {
    width: parent.width
    height: 140
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    Column {
      anchors.fill: parent
      anchors.margins: 10
      spacing: 4
      RowLayout {
        width: parent.width
        PlainText { text: "Screen time (min) & breaks"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
        Item { Layout.fillWidth: true }
        PlainText {
          text: (service && service.analyticsLoading) ? "loading…" : (report.start_date ? report.start_date + " → " + report.end_date : "")
          color: root.p.muted
          font.family: root.p.monoFont
          font.pixelSize: 9
        }
      }
      ActivityChart {
        width: parent.width
        height: parent.height - 20
        values: root.chartWorkMins
        secondaryValues: root.chartBreaks
        labels: root.chartLabels
        labelStep: root.days.length > 14 ? 6 : 1
        barColor: root.p.accent
        secondaryColor: root.p.success
        gridColor: root.p.track
        labelColor: root.p.muted
      }
    }
  }

  // Compact Activity Timeline
  Rectangle {
    width: parent.width
    implicitHeight: tlCol.implicitHeight + 20
    radius: 13
    color: root.p.card
    border.width: 1
    border.color: root.p.border

    Column {
      id: tlCol
      anchors.fill: parent
      anchors.margins: 10
      spacing: 5

      RowLayout {
        width: parent.width
        PlainText { text: "Today's timeline"; color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; font.bold: true }
        Item { Layout.fillWidth: true }
        PlainText { text: root.todayTimeline.length + " events"; color: root.p.muted; font.family: root.p.monoFont; font.pixelSize: 10 }
      }

      PlainText {
        visible: root.todayTimeline.length === 0
        text: "No events recorded yet today."
        color: root.p.muted
        font.family: Style.font.family
        font.pixelSize: 11
      }

      Repeater {
        model: root.todayTimeline.slice(-8).reverse()
        delegate: RowLayout {
          width: tlCol.width
          height: 20
          spacing: 8
          Rectangle {
            width: 6; height: 6; radius: 3
            color: Fmt.timelineColor(modelData, { accent: root.p.accent, success: root.p.success, warning: root.p.warning, danger: root.p.urgent, muted: root.p.muted })
          }
          PlainText { text: String(modelData.time || "--:--"); color: root.p.muted; font.family: root.p.monoFont; font.pixelSize: 10; font.bold: true }
          PlainText { Layout.fillWidth: true; text: Fmt.timelineLabel(modelData); color: root.p.fg; font.family: Style.font.family; font.pixelSize: 11; elide: Text.ElideRight }
        }
      }
    }
  }
}

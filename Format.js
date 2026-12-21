.pragma library

function sanitizeText(value, maxLen) {
  if (value === undefined || value === null) return ""
  var s = String(value)
  // Neutralize markup-shaped strings before passing to any external sink
  s = s.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, "")
  s = s.replace(/</g, "\u2039").replace(/>/g, "\u203a")
  var limit = maxLen > 0 ? maxLen : 160
  if (s.length > limit) s = s.slice(0, limit)
  return s
}

function formatCountdown(seconds) {
  var s = Math.max(0, Math.round(Number(seconds) || 0))
  var h = Math.floor(s / 3600)
  var m = Math.floor((s % 3600) / 60)
  var sec = s % 60
  var mm = m < 10 ? "0" + m : "" + m
  var ss = sec < 10 ? "0" + sec : "" + sec
  if (h > 0) return h + ":" + mm + ":" + ss
  return mm + ":" + ss
}

function formatBarCountdown(seconds) {
  var s = Math.max(0, Math.round(Number(seconds) || 0))
  var h = Math.floor(s / 3600)
  var m = Math.floor((s % 3600) / 60)
  var sec = s % 60
  if (h > 0) return h + "h" + (m < 10 ? "0" + m : m)
  var ss = sec < 10 ? "0" + sec : "" + sec
  return m + ":" + ss
}

function formatDuration(seconds) {
  var s = Math.max(0, Math.round(Number(seconds) || 0))
  var h = Math.floor(s / 3600)
  var m = Math.floor((s % 3600) / 60)
  var sec = s % 60
  if (h > 0) return h + "h " + m + "m"
  if (m > 0) return m + "m " + sec + "s"
  return sec + "s"
}

function formatShortDuration(seconds) {
  var s = Math.max(0, Math.round(Number(seconds) || 0))
  var h = Math.floor(s / 3600)
  var m = Math.floor((s % 3600) / 60)
  if (h > 0) return h + "h " + m + "m"
  if (m > 0) return m + "m"
  return s + "s"
}

function greetingForHour(hour) {
  if (hour < 5) return "Good night"
  if (hour < 12) return "Good morning"
  if (hour < 17) return "Good afternoon"
  if (hour < 21) return "Good evening"
  return "Good night"
}

function nextBreakClock(remainingSeconds) {
  var d = new Date(Date.now() + Math.max(0, Number(remainingSeconds) || 0) * 1000)
  var h = d.getHours()
  var m = d.getMinutes()
  return (h < 10 ? "0" + h : "" + h) + ":" + (m < 10 ? "0" + m : "" + m)
}

function healthColor(status, p) {
  if (status === "Excellent") return p.success
  if (status === "Good") return p.accent
  if (status === "Needs Improvement") return p.warning
  return p.muted
}

function healthMessage(status) {
  if (status === "Excellent") return "Excellent — Consistent eye breaks."
  if (status === "Good") return "Good — Most breaks completed."
  if (status === "Needs Improvement") return "Needs Improvement — Several breaks missed."
  return "No Activity — No tracked activity yet."
}

function timelineColor(item, p) {
  if (!item) return p.muted
  if (item.kind === "work") return p.accent
  if (item.status === "completed") return p.success
  if (item.status === "skipped") return p.warning
  if (item.status === "missed") return p.danger
  return p.muted
}

function timelineLabel(item) {
  if (!item) return ""
  if (item.kind === "work") {
    return "Work session (" + formatShortDuration(item.duration || 0) + ")"
  }
  if (item.status === "completed") {
    return "Eye break completed (" + formatShortDuration(item.duration || 0) + ")"
  }
  if (item.status === "skipped") return "Break skipped"
  if (item.status === "missed") return "Break missed"
  return "Break event"
}

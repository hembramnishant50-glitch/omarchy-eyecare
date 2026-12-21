.pragma library

function _rgba(hexOrColor, alpha) {
  if (!hexOrColor) return Qt.rgba(1, 1, 1, alpha)
  var c = Qt.color(hexOrColor)
  return Qt.rgba(c.r, c.g, c.b, alpha)
}

function mix(a, b, t) {
  var ca = Qt.color(a)
  var cb = Qt.color(b)
  var k = Math.max(0, Math.min(1, Number(t) || 0))
  return Qt.rgba(
    ca.r + (cb.r - ca.r) * k,
    ca.g + (cb.g - ca.g) * k,
    ca.b + (cb.b - ca.b) * k,
    ca.a + (cb.a - ca.a) * k
  )
}

function luminance(col) {
  var c = Qt.color(col)
  return 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b
}

function inkOn(bg) {
  return luminance(bg) > 0.50 ? "#111318" : "#F5F7FC"
}

// High-contrast, Omarchy-native palette.
// Crucially, NEVER uses `omarchyColor.muted` verbatim for text because themes
// like Tokyo Night set `muted = #414868` (~1.9:1 contrast on `#1a1b26`).
// Instead, muted/faint/border are derived from `foreground` & `background`
// so every label, subtitle, button, and border is crisp across ALL themes.
function palette(mode, omarchyColor) {
  var m = String(mode || "omarchy").toLowerCase()
  if (m === "paper" || m === "light") {
    return {
      mode: "paper",
      isDark: false,
      monoFont: "JetBrainsMono Nerd Font",
      bg: "#F3F4F6",
      panel: "#FFFFFF",
      card: "#ECEEF2",
      cardHover: "#E2E5EC",
      border: "#CFD4DF",
      borderStrong: "#6366F1",
      fg: "#14171F",
      muted: "#4A5162",
      faint: "#687084",
      accent: "#4F46E5",
      accentSoft: "#E4E3FA",
      accentInk: "#FFFFFF",
      success: "#1A8A5D",
      warning: "#B07212",
      urgent: "#C93D3D",
      urgentSoft: "#FADDDD",
      track: "#DCDFE8",
      scrim: Qt.rgba(0.05, 0.06, 0.09, 0.78)
    }
  }
  if (m === "midnight" || m === "dark") {
    return {
      mode: "midnight",
      isDark: true,
      monoFont: "JetBrainsMono Nerd Font",
      bg: "#13161E",
      panel: "#171B24",
      card: "#1F2431",
      cardHover: "#282E3E",
      border: "#343B4F",
      borderStrong: "#F3C9A4",
      fg: "#F2F4FA",
      muted: "#AEB5C9",
      faint: "#8790A8",
      accent: "#F3C9A4",
      accentSoft: "#2E2823",
      accentInk: "#171310",
      success: "#7FD1A6",
      warning: "#EFC272",
      urgent: "#F07A84",
      urgentSoft: "#382126",
      track: "#2A3042",
      scrim: Qt.rgba(0.03, 0.04, 0.07, 0.86)
    }
  }

  // Default: live Omarchy theme with guaranteed readable contrast
  var baseBg = (omarchyColor && omarchyColor.popups && omarchyColor.popups.background)
    ? omarchyColor.popups.background
    : ((omarchyColor && omarchyColor.background) ? omarchyColor.background : "#1a1b26")
  var isLight = luminance(baseBg) > 0.55
  var rawFg = (omarchyColor && omarchyColor.popups && omarchyColor.popups.text)
    ? omarchyColor.popups.text
    : ((omarchyColor && omarchyColor.foreground) ? omarchyColor.foreground : (isLight ? "#1a1b26" : "#c0caf5"))
  var fg = isLight ? mix(rawFg, "#000000", 0.15) : mix(rawFg, "#FFFFFF", 0.28)
  var muted = mix(fg, baseBg, isLight ? 0.30 : 0.24)
  var faint = mix(fg, baseBg, isLight ? 0.44 : 0.38)
  var accent = (omarchyColor && omarchyColor.accent) ? omarchyColor.accent : "#7aa2f7"
  var urgent = (omarchyColor && omarchyColor.urgent) ? omarchyColor.urgent : "#f7768e"
  var warning = (omarchyColor && omarchyColor.warning) ? omarchyColor.warning : "#e0af68"

  return {
    mode: "omarchy",
    isDark: !isLight,
    monoFont: "JetBrainsMono Nerd Font",
    bg: baseBg,
    panel: mix(baseBg, fg, 0.03),
    card: mix(baseBg, fg, 0.075),
    cardHover: mix(baseBg, fg, 0.125),
    border: mix(baseBg, fg, 0.17),
    borderStrong: _rgba(accent, 0.62),
    fg: fg,
    muted: muted,
    faint: faint,
    accent: accent,
    accentSoft: _rgba(accent, 0.18),
    accentInk: inkOn(accent),
    success: mix(accent, "#78d99c", 0.6),
    warning: warning,
    urgent: urgent,
    urgentSoft: _rgba(urgent, 0.20),
    track: mix(baseBg, fg, 0.14),
    scrim: _rgba(mix(baseBg, "#000000", 0.62), 0.86)
  }
}

function statusColor(phase, p) {
  if (phase === "break" || phase === "reminder") return p.urgent
  if (phase === "warning") return p.warning
  if (phase === "working") return p.accent
  return p.muted
}

function statusBadge(phase) {
  if (phase === "break") return "BREAK"
  if (phase === "reminder") return "DUE"
  if (phase === "warning") return "SOON"
  if (phase === "paused") return "PAUSED"
  if (phase === "idle") return "AWAY"
  if (phase === "locked") return "LOCKED"
  if (phase === "sleeping") return "SLEEP"
  if (phase === "outside_schedule") return "OFF"
  return "LIVE"
}

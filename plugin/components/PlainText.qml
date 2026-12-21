import QtQuick

// Safe plain-text display component: never interprets untrusted markup.
Text {
  textFormat: Text.PlainText
  renderType: Text.QtRendering
}

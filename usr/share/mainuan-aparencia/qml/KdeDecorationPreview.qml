import QtQuick

// Two overlapping windows (one inactive behind, one active in front) as System Settings shows a
// window decoration. Used when the decoration has no picture of its own.
Item {
    id: root
    property string themeName: ""
    property color accent: "#3daee9"
    readonly property string lower: themeName.toLowerCase()
    readonly property bool light: /light|claro|clara/.test(lower)
    readonly property bool dots: /mac|tahoe/.test(lower)
    readonly property color body: light ? "#ffffff" : "#1f2430"
    readonly property color bar: light ? "#f3f4f6" : "#2a303c"
    readonly property color ink: light ? "#31363b" : "#e6e8ec"

    component Win: Rectangle {
        id: win
        property bool active: true
        radius: 8
        color: root.body
        border.color: Qt.rgba(0, 0, 0, 0.35)
        Rectangle {
            width: parent.width; height: parent.height * 0.2; radius: 8
            color: win.active ? root.bar : Qt.darker(root.bar, 1.1)
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 8; color: parent.color }
            Row {
                anchors.left: parent.left; anchors.leftMargin: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                Rectangle { width: parent.parent.height * 0.5; height: width; radius: width / 2; color: root.accent; opacity: win.active ? 1 : 0.5 }
                Rectangle { width: parent.parent.height * 0.5; height: width; radius: width / 2; color: root.accent; opacity: win.active ? 1 : 0.5 }
            }
            Row {
                anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                spacing: root.dots ? 6 : 10
                Repeater {
                    model: 3
                    delegate: Item {
                        width: win.height * 0.075; height: width
                        Rectangle {
                            visible: root.dots; anchors.fill: parent; radius: width / 2
                            color: win.active ? (index === 0 ? "#f5b82e" : index === 1 ? "#2fc73f" : "#f2544a") : "#8a8f98"
                        }
                        Text {
                            visible: !root.dots; anchors.centerIn: parent
                            text: index === 0 ? "–" : index === 1 ? "□" : "✕"
                            color: root.ink; opacity: win.active ? 1 : 0.5; font.pixelSize: parent.width * 1.1
                        }
                    }
                }
            }
        }
    }
    Win { active: false; x: root.width * 0.04; y: root.height * 0.04; width: root.width * 0.72; height: root.height * 0.7 }
    Win { active: true; x: root.width * 0.2; y: root.height * 0.2; width: root.width * 0.76; height: root.height * 0.74 }
}

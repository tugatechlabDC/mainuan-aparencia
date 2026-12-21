import QtQuick

// A clock on a panel colour: stands in for a Plasma style whose own clock cannot be drawn.
Item {
    id: root
    property color background: "#1f2430"
    property color ink: "#e6e8ec"
    property color accent: "#3daee9"
    Rectangle { anchors.fill: parent; radius: 6; color: root.background }
    Rectangle {
        id: face
        anchors.centerIn: parent
        width: Math.min(parent.width, parent.height) * 0.72; height: width; radius: width / 2
        color: "transparent"; border.color: root.ink; border.width: 2
        Rectangle { x: parent.width / 2 - 1; y: parent.height * 0.14; width: 3; height: parent.height * 0.36; radius: 1; color: root.ink
                    transformOrigin: Item.Bottom; rotation: 304 }
        Rectangle { x: parent.width / 2 - 1; y: parent.height * 0.06; width: 2; height: parent.height * 0.44; radius: 1; color: root.accent
                    transformOrigin: Item.Bottom; rotation: 48 }
        Rectangle { anchors.centerIn: parent; width: 6; height: 6; radius: 3; color: root.ink }
    }
}

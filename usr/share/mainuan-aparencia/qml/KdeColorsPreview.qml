import QtQuick

// A colour scheme drawn like System Settings does: title bar, window text, a button and a view with
// normal, selected and disabled lines (links and visited links in the colours of the scheme).
Item {
    id: root
    property var colors: []
    readonly property real fs: Math.max(8, height * 0.075)
    function c(i, fallback) { return colors.length > i && colors[i] ? colors[i] : fallback; }
    function line(text, fg, link, visited) {
        return text + " <font color='" + link + "'><u>" + ui18n.t("prev_link") + "</u></font> <font color='" + visited
               + "'><u>" + ui18n.t("prev_visited") + "</u></font>";
    }

    Rectangle {
        anchors.fill: parent
        color: root.c(0, "#eff0f1")

        Rectangle {
            id: titleBar
            width: parent.width; height: root.height * 0.16
            color: root.c(8, root.c(0, "#eff0f1"))
            Text {
                anchors.centerIn: parent
                text: ui18n.t("prev_title")
                color: root.c(9, root.c(1, "#31363b"))
                font.pixelSize: root.fs
            }
        }
        Text {
            x: root.width * 0.015; y: titleBar.height + (root.height * 0.2 - height) / 2
            text: ui18n.t("prev_window_text")
            color: root.c(1, "#31363b")
            font.pixelSize: root.fs
        }
        Rectangle {
            id: button
            anchors.right: parent.right; anchors.rightMargin: root.width * 0.03
            y: titleBar.height + root.height * 0.02
            width: root.width * 0.31; height: root.height * 0.17
            radius: 3
            color: root.c(4, "#e5e5e5")
            border.color: Qt.rgba(0, 0, 0, 0.3)
            Text { anchors.centerIn: parent; text: ui18n.t("prev_button"); color: root.c(10, "#31363b"); font.pixelSize: root.fs }
        }
        Rectangle {
            id: view
            x: root.width * 0.03; width: root.width * 0.94
            y: root.height * 0.42; height: root.height * 0.55
            color: root.c(2, "#fcfcfc")
            border.color: Qt.rgba(0, 0, 0, 0.3)
            Column {
                anchors.fill: parent
                anchors.topMargin: view.height * 0.04
                spacing: view.height * 0.03
                Item {
                    width: parent.width; height: view.height * 0.3
                    Text {
                        x: view.width * 0.03; anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.StyledText
                        text: root.line(ui18n.t("prev_normal"), root.c(3, "#31363b"), root.c(7, "#2980b9"), root.c(11, "#7f8c8d"))
                        color: root.c(3, "#31363b"); font.pixelSize: root.fs
                    }
                }
                Rectangle {
                    x: view.width * 0.02; width: view.width * 0.96; height: view.height * 0.3; radius: 2
                    color: root.c(5, "#3daee9")
                    Text {
                        x: view.width * 0.01; anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.StyledText
                        text: root.line(ui18n.t("prev_selected"), root.c(6, "#ffffff"), root.c(13, "#fdbc4b"), root.c(14, "#fdbc4b"))
                        color: root.c(6, "#ffffff"); font.pixelSize: root.fs
                    }
                }
                Item {
                    width: parent.width; height: view.height * 0.3
                    Text {
                        x: view.width * 0.03; anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.StyledText
                        text: root.line(ui18n.t("prev_disabled"), root.c(12, "#7f8c8d"), root.c(7, "#2980b9"), root.c(11, "#7f8c8d"))
                        color: root.c(12, "#7f8c8d"); font.pixelSize: root.fs; opacity: 0.85
                    }
                }
            }
        }
    }
}

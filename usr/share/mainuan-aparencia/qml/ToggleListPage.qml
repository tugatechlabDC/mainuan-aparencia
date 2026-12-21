import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// KWin effects and scripts: a list with one switch per entry.
LookPage {
    id: page

    property string kind: ""
    property string emptyKey: "list_empty"
    property var items: []
    property bool loaded: false

    Connections {
        target: lookService
        function onListed(listKind, list) {
            if (listKind === page.kind) {
                page.items = list;
                page.loaded = true;
            }
        }
    }
    onVisibleChanged: if (visible) lookService.load(kind)
    Component.onCompleted: lookService.load(kind)

    Controls.BusyIndicator { Layout.alignment: Qt.AlignHCenter; visible: !page.loaded; running: visible }
    Controls.Label {
        Layout.fillWidth: true
        visible: page.loaded && page.items.length === 0
        text: ui18n.t(page.emptyKey)
        color: page.mutedColor
        wrapMode: Text.WordWrap
    }

    Repeater {
        model: page.items
        delegate: Rectangle {
            id: row
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: rowLayout.implicitHeight + 24
            radius: 12
            color: page.surfaceColor
            border.color: page.borderColor

            RowLayout {
                id: rowLayout
                anchors.fill: parent
                anchors.margins: 12
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Controls.Label { Layout.fillWidth: true; text: row.modelData.name; color: page.textColor; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Controls.Label {
                        Layout.fillWidth: true
                        visible: row.modelData.description.length > 0
                        text: row.modelData.description
                        color: page.mutedColor
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                    }
                }
                Controls.Switch {
                    checked: row.modelData.enabled
                    enabled: !lookService.busy
                    Accessible.name: row.modelData.name
                    onToggled: lookService.setEnabled(page.kind, row.modelData.id, checked)
                }
            }
        }
    }
}

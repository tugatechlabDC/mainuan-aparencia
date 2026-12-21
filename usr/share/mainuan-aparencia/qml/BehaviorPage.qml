import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// Window behaviour: focus, placement, snapping and title bar mouse actions (kwinrc).
LookPage {
    id: page
    titleKey: "title_behavior"
    introKey: "intro_behavior"

    property var spec: []
    property var values: ({})
    property bool loaded: false

    Connections {
        target: lookService
        function onLoadedMap(kind, data) {
            if (kind === "behavior") {
                page.spec = data.spec;
                page.values = data.values;
                page.loaded = true;
            }
        }
    }
    onVisibleChanged: if (visible) lookService.load("behavior")
    Component.onCompleted: lookService.load("behavior")

    function remember(id, value) {
        const v = Object.assign({}, values);
        v[id] = value;
        values = v;
        lookService.behaviorSet(id, value);
    }

    Controls.BusyIndicator { Layout.alignment: Qt.AlignHCenter; visible: !page.loaded; running: visible }

    Repeater {
        model: page.spec
        delegate: Rectangle {
            id: section
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: sectionColumn.implicitHeight + 28
            radius: 12
            color: page.surfaceColor
            border.color: page.borderColor

            ColumnLayout {
                id: sectionColumn
                anchors.fill: parent
                anchors.margins: 14
                spacing: 4
                Controls.Label { text: ui18n.t(section.modelData.title).toUpperCase(); color: page.mutedColor; font.pixelSize: 11; font.letterSpacing: 0.8; font.weight: Font.DemiBold; bottomPadding: 6 }

                Repeater {
                    model: section.modelData.settings
                    delegate: ColumnLayout {
                        id: setting
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        spacing: 0
                        Rectangle { Layout.fillWidth: true; height: 1; color: page.borderColor; visible: setting.index > 0 }
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.topMargin: 8
                            Layout.bottomMargin: 8
                            spacing: 12
                            Controls.Label { Layout.fillWidth: true; text: ui18n.t(setting.modelData.label); color: page.textColor; wrapMode: Text.WordWrap }

                            Controls.ComboBox {
                                visible: setting.modelData.type === "enum"
                                Layout.preferredWidth: 260
                                textRole: "text"; valueRole: "value"
                                model: setting.modelData.type === "enum"
                                       ? setting.modelData.options.map(o => ({ value: o.value, text: ui18n.t(o.label) })) : []
                                currentIndex: Math.max(0, indexOfValue(String(page.values[setting.modelData.id])))
                                enabled: !lookService.busy
                                onActivated: page.remember(setting.modelData.id, currentValue)
                                Accessible.name: ui18n.t(setting.modelData.label)
                            }
                            Controls.Switch {
                                visible: setting.modelData.type === "bool"
                                checked: !!page.values[setting.modelData.id]
                                enabled: !lookService.busy
                                onToggled: page.remember(setting.modelData.id, checked)
                                Accessible.name: ui18n.t(setting.modelData.label)
                            }
                            Controls.SpinBox {
                                id: spin
                                visible: setting.modelData.type === "int"
                                from: setting.modelData.min || 0
                                to: setting.modelData.max || 100
                                editable: true
                                value: Number(page.values[setting.modelData.id] || 0)
                                enabled: !lookService.busy
                                onValueModified: debounce.restart()
                                Timer { id: debounce; interval: 600; onTriggered: page.remember(setting.modelData.id, spin.value) }
                                Accessible.name: ui18n.t(setting.modelData.label)
                            }
                        }
                    }
                }
            }
        }
    }
}

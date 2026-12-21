import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Dialogs as Dialogs
import QtQuick.Layouts
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Lançador de aplicações: every launcher widget of Plasma (its own, the ones Mainuan Aparência ships,
// the ones the user installed and Orbit Menu from the KDE store). The one on the panels now is marked;
// a click replaces it in the same place.
LookPage {
    id: page

    readonly property string kind: "launchers"
    property var items: []
    property bool loaded: false
    property var pending: null

    titleKey: "nav_launchers"
    introKey: "intro_launchers"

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
    // the store is a window of its own: when this one is active again, show what was installed
    Connections {
        target: page.Window.window
        function onActiveChanged() { if (page.Window.window.active && page.visible) lookService.load(page.kind); }
    }
    Component.onCompleted: lookService.load(kind)

    function choose(item) {
        if (lookService.busy || item.current)
            return;
        if (!item.installed)
            lookService.getLauncher(item.storeId);
        else
            lookService.apply(kind, item.id, {});
    }

    function badge(item) {
        if (!item.installed) return ui18n.t("launcher_badge_store");
        if (item.builtin) return ui18n.t("launcher_badge_kde");
        if (item.source === "user") return ui18n.t("launcher_badge_user");
        if (item.shipped) return ui18n.t("launcher_badge_mainuan");
        return "";
    }

    // the KDE store program is missing: offer to install it right here
    RowLayout {
        Layout.fillWidth: true
        visible: !lookService.storeAvailable
        spacing: 8
        Controls.Label {
            Layout.fillWidth: true
            text: ui18n.t("install_no_knewstuff")
            color: page.mutedColor
            wrapMode: Text.WordWrap
        }
        Controls.Button {
            text: ui18n.t("pkg_install")
            icon.name: "system-software-install"
            enabled: !lookService.busy
            onClicked: lookService.installPackages("store")
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        Item { Layout.fillWidth: true }
        // "Get new..." of System Settings (KNewStuff), on the Plasma 6 Menus category of the KDE store
        Loader {
            id: storeLoader
            visible: status === Loader.Ready
            source: lookService.storeModule && lookService.knsrcFor(page.kind).length > 0 ? "StoreButton.qml" : ""
            onLoaded: item.configFile = lookService.knsrcFor(page.kind)
        }
        Controls.Button {
            visible: storeLoader.status !== Loader.Ready
            text: ui18n.t("get_new")
            icon.name: "get-hot-new-stuff"
            enabled: !lookService.busy && !lookService.storeRunning && lookService.storeAvailable
            onClicked: lookService.getNew(page.kind)
        }
        Controls.Button {
            text: ui18n.t("install_from_file")
            icon.name: "document-open"
            enabled: !lookService.busy
            onClicked: fileDialog.open()
        }
    }

    Controls.BusyIndicator {
        Layout.alignment: Qt.AlignHCenter
        visible: !page.loaded
        running: visible
    }

    GridLayout {
        id: grid
        Layout.fillWidth: true
        readonly property int cardMinimum: 250
        columns: Math.max(1, Math.min(4, Math.floor((width + columnSpacing) / (cardMinimum + columnSpacing))))
        columnSpacing: 12
        rowSpacing: 12

        Repeater {
            model: page.items
            delegate: Rectangle {
                id: card
                required property var modelData
                readonly property bool active: modelData.current
                readonly property bool hasPicture: (modelData.previewUrl || "").length > 0

                Layout.fillWidth: true
                Layout.preferredWidth: grid.cardMinimum
                Layout.alignment: Qt.AlignTop
                implicitHeight: cardColumn.implicitHeight + 16
                radius: 12
                color: page.surfaceColor
                border.width: active ? 2 : 1
                border.color: active ? page.accent
                                     : (hover.hovered ? Qt.rgba(page.accent.r, page.accent.g, page.accent.b, 0.5) : page.borderColor)
                opacity: modelData.installed ? 1 : 0.92
                Behavior on border.color { ColorAnimation { duration: 120 } }
                HoverHandler { id: hover }

                ColumnLayout {
                    id: cardColumn
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 6

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: width * 0.56
                        radius: 8
                        clip: true
                        color: Qt.rgba(page.accent.r, page.accent.g, page.accent.b, 0.10)
                        border.width: 1
                        border.color: page.borderColor

                        Image {
                            anchors.fill: parent
                            anchors.margins: 1
                            visible: card.hasPicture
                            source: card.hasPicture ? card.modelData.previewUrl : ""
                            sourceSize.width: 480
                            sourceSize.height: 300
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            smooth: true
                            Accessible.ignored: true
                        }
                        // no picture: the launcher's own icon, large, on the accent tint
                        Kirigami.Icon {
                            visible: !card.hasPicture
                            anchors.centerIn: parent
                            width: Math.min(parent.height * 0.5, 72); height: width
                            source: card.modelData.icon || "start-here-kde"
                            fallback: "start-here-kde"
                            Accessible.ignored: true
                        }
                        MouseArea {
                            anchors.fill: parent
                            enabled: !lookService.busy
                            cursorShape: card.active ? Qt.ArrowCursor : Qt.PointingHandCursor
                            onClicked: page.choose(card.modelData)
                        }
                        Rectangle {
                            visible: card.active
                            width: 22; height: 22; radius: 11
                            anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6
                            color: page.accent
                            Kirigami.Icon { anchors.centerIn: parent; width: 14; height: 14; source: "checkmark"; color: "#ffffff" }
                        }
                        Rectangle {
                            readonly property string label: page.badge(card.modelData)
                            visible: label.length > 0
                            anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 6
                            radius: 6
                            height: badgeText.implicitHeight + 4
                            width: badgeText.implicitWidth + 12
                            color: page.dark ? Qt.rgba(0, 0, 0, 0.55) : Qt.rgba(1, 1, 1, 0.85)
                            Controls.Label {
                                id: badgeText
                                anchors.centerIn: parent
                                text: parent.label
                                font.pixelSize: 11
                                color: page.textColor
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 4
                        Controls.Label {
                            Layout.fillWidth: true
                            text: card.modelData.name
                            color: page.textColor
                            font.weight: card.active ? Font.DemiBold : Font.Normal
                            elide: Text.ElideRight
                            Accessible.name: (card.active ? ui18n.t("current") + ": " : "") + card.modelData.name
                        }
                        Controls.Button {
                            visible: !card.modelData.installed
                            text: ui18n.t("launcher_get")
                            icon.name: "get-hot-new-stuff"
                            enabled: !lookService.busy && !lookService.storeRunning && lookService.storeAvailable
                            onClicked: lookService.getLauncher(card.modelData.storeId)
                        }
                        Controls.Button {
                            visible: card.modelData.removable
                            flat: true
                            icon.name: "edit-delete"
                            enabled: !lookService.busy
                            Accessible.name: ui18n.t("remove") + " " + card.modelData.name
                            Controls.ToolTip.visible: hovered
                            Controls.ToolTip.text: ui18n.t("remove_tip")
                            Controls.ToolTip.delay: 400
                            onClicked: {
                                page.pending = card.modelData;
                                removeDialog.open();
                            }
                        }
                    }
                    Controls.Label {
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: [card.modelData.author ? ui18n.tf("launcher_by", [card.modelData.author]) : "",
                               card.modelData.version ? "v" + card.modelData.version : ""].filter(function (s) { return s.length > 0; }).join(" · ")
                        color: page.mutedColor
                        font.pixelSize: 12
                        elide: Text.ElideRight
                    }
                    Controls.Label {
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: card.modelData.description || ""
                        color: page.mutedColor
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }

    Dialogs.FileDialog {
        id: fileDialog
        title: ui18n.t("install_dialog")
        fileMode: Dialogs.FileDialog.OpenFile
        nameFilters: [ui18n.t("launcher_filter") + " (*.plasmoid *.zip *.tar.gz *.tgz *.tar.xz *.tar.bz2)",
                      ui18n.t("wp_filter_all") + " (*)"]
        onAccepted: lookService.installFile(page.kind, selectedFile)
    }

    Kirigami.PromptDialog {
        id: removeDialog
        parent: page.Controls.Overlay.overlay
        preferredWidth: Kirigami.Units.gridUnit * 26
        title: ui18n.tf("remove_item_title", [page.pending ? page.pending.name : ""])
        subtitle: ui18n.t("remove_item_sub")
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: ui18n.t("remove")
                icon.name: "edit-delete"
                onTriggered: {
                    removeDialog.close();
                    lookService.remove(page.kind, page.pending.id);
                }
            },
            Kirigami.Action { text: ui18n.t("cancel"); icon.name: "dialog-cancel"; onTriggered: removeDialog.close() }
        ]
    }
}

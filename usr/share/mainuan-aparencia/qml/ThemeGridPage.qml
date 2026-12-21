import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Dialogs as Dialogs
import QtQuick.Layouts
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Grid of cards for every "pick one" page: global themes, colours, styles, decorations, sounds,
// icons, cursors, GTK, start-up screens and the task switcher.
LookPage {
    id: page

    property string kind: ""
    property string previewMode: "none"          // image | colors | icons | plasma | decoration | cursor | style | sound | none
    property string noteKey: ""                  // a short note under the intro (optional)
    property bool unavailable: false             // the thing this page changes is not installed
    property string unavailableKey: ""
    property string installGroup: ""             // packages that make an unavailable page work (see packages.py)
    property string fallbackIcon: "preferences-desktop-theme"
    // System Settings look: no frame around the card, the preview is outlined when in use, the name is centred below
    readonly property bool kdeStyle: ["colors", "style", "plasma", "decoration", "icons", "sound"].indexOf(previewMode) >= 0
    readonly property real previewRatio: ({ "colors": 0.66, "style": 0.57, "plasma": 0.62, "decoration": 0.62, "icons": 0.62, "cursor": 0.4 })[previewMode] || 0.5625
    property bool canStore: true
    property bool canInstall: true
    property var items: []
    property bool loaded: false
    property var pending: null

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
    // the store (KNewStuff) is a window of its own: when this one is active again, show what was installed
    Connections {
        target: page.Window.window
        function onActiveChanged() { if (page.Window.window.active && page.visible) lookService.load(page.kind); }
    }
    Component.onCompleted: lookService.load(kind)

    function choose(item) {
        if (lookService.busy)
            return;
        if (kind === "globaltheme") {
            pending = item;
            applyDialog.open();
        } else if (!item.current) {
            lookService.apply(kind, item.id, {});
        }
    }

    Controls.Label {
        Layout.fillWidth: true
        visible: page.unavailable
        text: page.unavailableKey.length > 0 ? ui18n.t(page.unavailableKey) : ""
        color: page.mutedColor
        wrapMode: Text.WordWrap
    }
    Controls.Button {
        visible: page.unavailable && page.installGroup.length > 0
        text: ui18n.t("pkg_install")
        icon.name: "system-software-install"
        enabled: !lookService.busy
        onClicked: lookService.installPackages(page.installGroup)
    }
    // the KDE store program is missing: offer to install it right here
    RowLayout {
        Layout.fillWidth: true
        visible: page.canStore && !page.unavailable && !lookService.storeAvailable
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
    Controls.Label {
        Layout.fillWidth: true
        visible: page.noteKey.length > 0 && !page.unavailable
        text: page.noteKey.length > 0 ? ui18n.t(page.noteKey) : ""
        color: page.mutedColor
        font.pixelSize: 12
        wrapMode: Text.WordWrap
    }

    RowLayout {
        Layout.fillWidth: true
        visible: (page.canStore || page.canInstall) && !page.unavailable
        spacing: 8
        Item { Layout.fillWidth: true }
        // the "Get new..." button of System Settings (KNewStuff), when its QML module is installed
        Loader {
            id: storeLoader
            visible: status === Loader.Ready
            source: page.canStore && lookService.storeModule && lookService.knsrcFor(page.kind).length > 0 ? "StoreButton.qml" : ""
            onLoaded: item.configFile = lookService.knsrcFor(page.kind)
            onStatusChanged: if (status === Loader.Error) console.warn("mainuan-aparencia: StoreButton.qml could not be loaded (org.kde.newstuff)")
        }
        Controls.Button {
            visible: page.canStore && storeLoader.status !== Loader.Ready
            text: ui18n.t("get_new")
            icon.name: "get-hot-new-stuff"
            enabled: !lookService.busy && !lookService.storeRunning && lookService.storeAvailable
            onClicked: lookService.getNew(page.kind)
        }
        Controls.Button {
            visible: page.canInstall
            text: ui18n.t("install_from_file")
            icon.name: "document-open"
            enabled: !lookService.busy
            onClicked: fileDialog.open()
        }
    }

    Controls.BusyIndicator {
        Layout.alignment: Qt.AlignHCenter
        visible: !page.loaded && !page.unavailable
        running: visible
    }
    Controls.Label {
        Layout.fillWidth: true
        visible: page.loaded && page.items.length === 0 && !page.unavailable
        text: ui18n.t("list_empty")
        color: page.mutedColor
    }

    GridLayout {
        id: grid
        Layout.fillWidth: true
        visible: !page.unavailable
        readonly property int cardMinimum: page.previewMode === "style" || page.previewMode === "sound" ? 270
                                           : (page.previewMode === "icons" ? 170 : (page.previewMode === "colors" ? 230 : 210))
        columns: Math.max(1, Math.min(page.previewMode === "icons" ? 6 : (page.previewMode === "style" || page.previewMode === "sound" ? 3 : 4), Math.floor((width + columnSpacing) / (cardMinimum + columnSpacing))))
        columnSpacing: 12
        rowSpacing: 12

        Repeater {
            model: page.items
            delegate: Rectangle {
                id: card
                required property var modelData
                readonly property bool active: modelData.current
                readonly property var colors: modelData.colors || []
                readonly property var iconUrls: modelData.iconUrls || []
                function tone(i, fallback) { return colors.length > i && colors[i] ? colors[i] : fallback; }
                // Pictures: theme screenshots, cursor strips and style samples all come as a file.
                readonly property bool pictureMode: ["image", "plasma", "decoration", "cursor", "style"].indexOf(page.previewMode) >= 0
                readonly property bool hasPicture: pictureMode && (modelData.previewUrl || "").length > 0
                // a small window drawn with the colours (the scheme, or the current one for Plasma styles)
                readonly property bool drawsColors: (page.previewMode === "colors" && colors.length > 0)
                                                    || (page.previewMode === "plasma" && !hasPicture)
                readonly property bool drawsWindow: page.previewMode === "decoration" && !hasPicture
                readonly property bool hasPreview:
                    hasPicture || drawsColors || drawsWindow
                    || (page.previewMode === "icons" && iconUrls.length > 0)
                    || page.previewMode === "sound"

                Layout.fillWidth: true
                Layout.preferredWidth: grid.cardMinimum
                Layout.alignment: Qt.AlignTop
                implicitHeight: cardColumn.implicitHeight + 16
                radius: 12
                color: page.kdeStyle ? "transparent" : page.surfaceColor
                border.width: page.kdeStyle ? 0 : (active ? 2 : 1)
                border.color: active ? page.accent
                                     : (hover.hovered ? Qt.rgba(page.accent.r, page.accent.g, page.accent.b, 0.5) : page.borderColor)
                Behavior on border.color { ColorAnimation { duration: 120 } }
                HoverHandler { id: hover }

                ColumnLayout {
                    id: cardColumn
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 8

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: page.previewMode === "sound" ? 128 : width * page.previewRatio
                        radius: 8
                        clip: true
                        color: page.kdeStyle ? page.surfaceColor : Qt.rgba(page.accent.r, page.accent.g, page.accent.b, 0.10)
                        border.width: page.kdeStyle && card.active ? 3 : 1
                        border.color: page.kdeStyle && card.active ? page.accent : page.borderColor

                        // picture of the theme (screenshot, cursor strip or style sample)
                        Image {
                            anchors.fill: parent
                            anchors.margins: 1
                            visible: card.hasPicture
                            source: card.hasPicture ? card.modelData.previewUrl : ""
                            sourceSize.width: page.previewMode === "cursor" ? 576 : 480
                            sourceSize.height: page.previewMode === "cursor" ? 192 : 270
                            fillMode: (page.previewMode === "cursor" || page.previewMode === "style") ? Image.PreserveAspectFit : Image.PreserveAspectCrop
                            asynchronous: true
                            smooth: true
                            Accessible.ignored: true
                        }

                        // a colour scheme drawn like System Settings does
                        KdeColorsPreview {
                            visible: page.previewMode === "colors" && card.colors.length > 0
                            anchors.fill: parent
                            anchors.margins: 1
                            colors: card.colors
                        }
                        // the style follows the colour scheme: the colour wheel System Settings shows in the corner
                        Kirigami.Icon {
                            visible: page.previewMode === "plasma" && card.colors.length === 0
                            anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 8
                            width: 22; height: 22
                            source: "preferences-desktop-color"
                            Accessible.ignored: true
                        }
                        // a Plasma style without a picture: a clock on the colours of the style
                        KdeClockMock {
                            visible: page.previewMode === "plasma" && !card.hasPicture
                            anchors.fill: parent
                            anchors.margins: 6
                            background: card.colors.length > 0 && card.colors[0] ? card.colors[0] : page.elevatedColor
                            ink: card.colors.length > 1 && card.colors[1] ? card.colors[1] : page.textColor
                            accent: page.accent
                        }

                        // two overlapping windows (when the decoration has no picture of its own)
                        KdeDecorationPreview {
                            visible: card.drawsWindow
                            anchors.fill: parent
                            anchors.margins: 10
                            themeName: card.modelData.name
                            accent: page.accent
                        }

                        // sound themes as in System Settings: name, description, a play button and five sounds to try
                        Item {
                            visible: page.previewMode === "sound"
                            anchors.fill: parent
                            anchors.margins: 12
                            z: 3                       // above the card's click area so the buttons can be pressed
                            Column {
                                anchors.left: parent.left; anchors.right: playButton.left; anchors.top: parent.top
                                anchors.rightMargin: 8
                                spacing: 4
                                Controls.Label { width: parent.width; text: card.modelData.name; color: page.textColor; font.pixelSize: 15; elide: Text.ElideRight }
                                Controls.Label { width: parent.width; text: card.modelData.description || ""; color: page.mutedColor; font.pixelSize: 12; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight }
                            }
                            Controls.ToolButton {
                                id: playButton
                                anchors.right: parent.right; anchors.top: parent.top
                                icon.name: "media-playback-start"
                                visible: (card.modelData.sample || "").length > 0
                                Accessible.name: ui18n.t("sound_play")
                                onClicked: lookService.playSound(card.modelData.sample)
                            }
                            Row {
                                anchors.left: parent.left; anchors.bottom: parent.bottom
                                spacing: 6
                                Controls.Label { anchors.verticalCenter: parent.verticalCenter; text: ui18n.t("sound_preview"); color: page.mutedColor; font.pixelSize: 12 }
                                Repeater {
                                    model: card.modelData.samples || []
                                    delegate: Controls.ToolButton {
                                        required property int index
                                        required property string modelData
                                        visible: modelData.length > 0
                                        icon.name: ["notifications", "dialog-warning", "mail-message-new", "battery-caution", "drive-removable-media-usb"][index]
                                        icon.width: 20; icon.height: 20
                                        onClicked: lookService.playSound(modelData)
                                    }
                                }
                            }
                        }

                        // six real icons of the theme (3 x 2), the same ones System Settings shows
                        Grid {
                            visible: page.previewMode === "icons" && card.iconUrls.length > 0
                            anchors.centerIn: parent
                            columns: 3
                            spacing: 8
                            Repeater {
                                model: card.iconUrls.slice(0, 6)
                                delegate: Image {
                                    required property string modelData
                                    width: Math.min(40, card.width * 0.2); height: width
                                    source: modelData
                                    sourceSize.width: 96
                                    sourceSize.height: 96
                                    fillMode: Image.PreserveAspectFit
                                    asynchronous: true
                                    smooth: true
                                    Accessible.ignored: true
                                }
                            }
                        }

                        Kirigami.Icon {
                            visible: !card.hasPreview
                            anchors.centerIn: parent
                            width: 40; height: 40
                            source: card.modelData.none ? "dialog-cancel" : page.fallbackIcon
                            color: page.mutedColor
                            Accessible.ignored: true
                        }

                        MouseArea {
                            anchors.fill: parent
                            enabled: !lookService.busy
                            cursorShape: Qt.PointingHandCursor
                            onClicked: page.choose(card.modelData)
                        }

                        Rectangle {
                            visible: card.active && !page.kdeStyle
                            width: 22; height: 22; radius: 11
                            anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6
                            color: page.accent
                            Kirigami.Icon { anchors.centerIn: parent; width: 14; height: 14; source: "checkmark"; color: "#ffffff" }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 4
                        Controls.Label {
                            Layout.fillWidth: true
                            text: card.modelData.name
                            horizontalAlignment: page.kdeStyle ? Text.AlignHCenter : Text.AlignLeft
                            color: card.active ? page.textColor : page.mutedColor
                            font.weight: card.active ? Font.DemiBold : Font.Normal
                            elide: Text.ElideRight
                            Accessible.name: (card.active ? ui18n.t("current") + ": " : "") + card.modelData.name
                        }
                        Controls.Button {
                            visible: card.modelData.removable && !card.active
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
                        visible: page.previewMode === "plasma" && card.colors.length === 0
                        text: ui18n.t("follows_colors")
                        horizontalAlignment: Text.AlignHCenter
                        color: page.mutedColor
                        font.pixelSize: 11
                    }
                }
            }
        }
    }

    Dialogs.FileDialog {
        id: fileDialog
        title: ui18n.t("install_dialog")
        fileMode: Dialogs.FileDialog.OpenFile
        nameFilters: [ui18n.t("install_filter") + " (*.tar.gz *.tgz *.tar.xz *.txz *.tar.bz2 *.tbz2 *.tar *.zip *.plasmoid *.kwinscript *.colors)",
                      ui18n.t("wp_filter_all") + " (*)"]
        onAccepted: lookService.installFile(page.kind, selectedFile)
    }

    Kirigami.Dialog {
        id: applyDialog
        parent: page.Controls.Overlay.overlay
        title: ui18n.t("gt_title") + (page.pending ? ": " + page.pending.name : "")
        padding: Kirigami.Units.largeSpacing
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: ui18n.t("apply")
                icon.name: "dialog-ok-apply"
                enabled: appearanceCheck.checked || layoutCheck.checked
                onTriggered: {
                    applyDialog.close();
                    lookService.apply("globaltheme", page.pending.id, { appearance: appearanceCheck.checked, layout: layoutCheck.checked });
                }
            },
            Kirigami.Action { text: ui18n.t("cancel"); icon.name: "dialog-cancel"; onTriggered: applyDialog.close() }
        ]
        ColumnLayout {
            spacing: 10
            Controls.CheckBox { id: appearanceCheck; checked: true; text: ui18n.t("gt_appearance") }
            Controls.CheckBox { id: layoutCheck; checked: false; text: ui18n.t("gt_layout") }
            Controls.Label {
                Layout.preferredWidth: Kirigami.Units.gridUnit * 22
                text: ui18n.t("gt_layout_hint")
                wrapMode: Text.WordWrap
                opacity: 0.8
            }
        }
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

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import QtQuick.Window
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    // The size is fitted to the usable area of the screen in fitToScreen(), so the window never goes
    // beyond the edges or behind a panel; it is shown only after that.
    visible: false
    width: 1100
    height: 760
    minimumWidth: 640
    minimumHeight: 480
    Component.onCompleted: { fitToScreen(); visible = true; }

    function fitToScreen() {
        const availW = Screen.desktopAvailableWidth > 0 ? Screen.desktopAvailableWidth : Screen.width;
        const availH = Screen.desktopAvailableHeight > 0 ? Screen.desktopAvailableHeight : Screen.height;
        // room for the panel and the title bar, which the screen size does not include on every session
        const maxW = Math.max(400, availW - 48);
        const maxH = Math.max(360, availH - 96);
        // about 88% of the screen in both directions (so it opens big, but never past the edges or under a panel)
        const wantW = Math.min(2000, Math.round(availW * 0.88));
        const wantH = Math.min(1300, Math.round(availH * 0.88));
        minimumWidth = Math.min(760, maxW);
        minimumHeight = Math.min(560, maxH);
        width = Math.max(minimumWidth, Math.min(wantW, maxW));
        height = Math.max(minimumHeight, Math.min(wantH, maxH));
        x = Screen.virtualX + Math.max(0, Math.round((availW - width) / 2));
        y = Screen.virtualY + Math.max(0, Math.round((availH - height) / 2) - 16);
    }
    // The title bar shows the name once; the application display name is not set on purpose.
    title: ui18n.t("app_title")

    // The whole window follows the system light/dark mode. systemService watches the
    // KDE colour scheme, so changes made elsewhere (System Settings, day/night) apply too.
    property bool dark: systemService.darkTheme
    property color accent: systemService.accentColor.length > 0 ? systemService.accentColor : "#3daee9"
    // Explicit surfaces keep contrast stable on Plasma sessions whose QPA palette is not synchronised.
    property color pageColor: dark ? "#1b1f26" : "#f2f4f7"
    property color surfaceColor: dark ? "#242a33" : "#ffffff"
    property color elevatedColor: dark ? "#2d3440" : "#f7f8fa"
    property color borderColor: dark ? "#3d4653" : "#d6dbe3"
    property color textColor: dark ? "#f1f4f8" : "#20252d"
    property color mutedColor: dark ? "#aeb8c8" : "#657080"
    property color successColor: dark ? "#7fdda5" : "#258b4b"
    property color warningColor: dark ? "#f2c46d" : "#94600b"
    property color errorColor: dark ? "#ff8f87" : "#c0392b"

    // Page numbers (the order of the StackLayout below)
    readonly property int aboutPage: 14
    property int currentPage: 0
    // Pages are created the first time they are opened.
    property var visited: ({ "0": true })
    // Icons only by default; the menu button expands the labels.
    property bool sidebarExpanded: false
    property real sidebarWidth: sidebarExpanded ? 304 : 80
    Behavior on sidebarWidth { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

    background: Rectangle {
        color: root.pageColor
        Behavior on color { ColorAnimation { duration: 180 } }
    }

    // Applying a theme or a layout cannot be interrupted safely.
    onClosing: (close) => {
        if (systemService.busy || lookService.busy) {
            close.accepted = false;
            root.showPassiveNotification(ui18n.t("close_busy_appearance"));
        } else if (layoutService.busy) {
            close.accepted = false;
            root.showPassiveNotification(ui18n.t("close_busy_layout"));
        }
    }

    function isFolded(group) { return group.length > 0 && lookService.foldedGroups.indexOf(group) >= 0; }
    function groupOfPage(page) {
        for (let i = 0; i < navigationModel.count; ++i) {
            const e = navigationModel.get(i);
            if (e.type === "page" && e.page === page)
                return e.group;
        }
        return "";
    }
    function goTo(page) {
        const group = groupOfPage(page);
        if (isFolded(group))
            lookService.setGroupFolded(group, false);
        const v = Object.assign({}, visited);
        v[String(page)] = true;
        visited = v;
        currentPage = page;
    }

    ListModel {
        id: navigationModel
        ListElement { type: "page"; key: "nav_appearance"; icon: "palette"; page: 0; group: "" }
        ListElement { type: "group"; key: "grp_look"; icon: ""; page: -1; group: "look" }
        ListElement { type: "page"; key: "nav_globaltheme"; icon: "brush"; page: 1; group: "look" }
        ListElement { type: "page"; key: "nav_colors"; icon: "droplet"; page: 2; group: "look" }
        ListElement { type: "page"; key: "nav_appstyle"; icon: "app-window"; page: 3; group: "look" }
        ListElement { type: "page"; key: "nav_plasmastyle"; icon: "layers"; page: 4; group: "look" }
        ListElement { type: "page"; key: "nav_decorations"; icon: "panel-top"; page: 5; group: "look" }
        ListElement { type: "page"; key: "nav_sounds"; icon: "volume"; page: 6; group: "look" }
        ListElement { type: "page"; key: "nav_icons"; icon: "shapes"; page: 7; group: "look" }
        ListElement { type: "page"; key: "nav_cursors"; icon: "pointer"; page: 8; group: "look" }
        ListElement { type: "page"; key: "nav_launchers"; icon: "rocket"; page: 15; group: "look" }
        ListElement { type: "group"; key: "grp_desktop"; icon: ""; page: -1; group: "desktop" }
        ListElement { type: "page"; key: "nav_wallpaper"; icon: "image"; page: 9; group: "desktop" }
        ListElement { type: "group"; key: "grp_windows"; icon: ""; page: -1; group: "windows" }
        ListElement { type: "page"; key: "nav_behavior"; icon: "pointer-click"; page: 10; group: "windows" }
        ListElement { type: "page"; key: "nav_effects"; icon: "wand"; page: 11; group: "windows" }
        ListElement { type: "group"; key: "grp_startup"; icon: ""; page: -1; group: "startup" }
        ListElement { type: "page"; key: "nav_splash"; icon: "sparkles"; page: 12; group: "startup" }
        ListElement { type: "page"; key: "nav_sddm"; icon: "log-in"; page: 13; group: "startup" }
    }

    // Keyboard: Ctrl+1 ... Ctrl+9 open the first nine pages, F1 opens About.
    Shortcut { sequence: "Ctrl+1"; onActivated: root.goTo(0) }
    Shortcut { sequence: "Ctrl+2"; onActivated: root.goTo(1) }
    Shortcut { sequence: "Ctrl+3"; onActivated: root.goTo(2) }
    Shortcut { sequence: "Ctrl+4"; onActivated: root.goTo(3) }
    Shortcut { sequence: "Ctrl+5"; onActivated: root.goTo(4) }
    Shortcut { sequence: "Ctrl+6"; onActivated: root.goTo(5) }
    Shortcut { sequence: "Ctrl+7"; onActivated: root.goTo(6) }
    Shortcut { sequence: "Ctrl+8"; onActivated: root.goTo(7) }
    Shortcut { sequence: "Ctrl+9"; onActivated: root.goTo(8) }
    Shortcut { sequence: "F1"; onActivated: root.goTo(root.aboutPage) }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: root.sidebarWidth
            color: root.dark ? "#20252d" : "#e7ebf1"
            border.color: root.borderColor
            border.width: 1

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 6

                // Expand / collapse the labels.
                SidebarButton {
                    Layout.fillWidth: true
                    collapsed: !root.sidebarExpanded
                    dark: root.dark
                    accent: root.accent
                    mutedColor: root.mutedColor
                    textColor: root.textColor
                    label: root.sidebarExpanded ? ui18n.t("sidebar_collapse") : ui18n.t("sidebar_expand")
                    iconFile: "menu"
                    onClicked: root.sidebarExpanded = !root.sidebarExpanded
                    Accessible.role: Accessible.Button
                    Accessible.description: root.sidebarExpanded ? ui18n.t("sidebar_collapse") : ui18n.t("sidebar_expand")
                }

                // App icon; a themed icon stands in if the file is missing.
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 60
                    Layout.topMargin: 2
                    Layout.bottomMargin: 4
                    Image {
                        id: logo
                        anchors.centerIn: parent
                        width: 44
                        height: 44
                        source: systemService.logoSource
                        sourceSize.width: 128
                        sourceSize.height: 128
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        smooth: true
                        mipmap: true
                        visible: status === Image.Ready
                        Accessible.role: Accessible.Graphic
                        Accessible.name: ui18n.t("app_title")
                    }
                    Kirigami.Icon {
                        anchors.centerIn: parent
                        width: 40
                        height: 40
                        visible: logo.status !== Image.Ready
                        source: "preferences-desktop-theme"
                        Accessible.name: ui18n.t("app_title")
                    }
                }

                // The menu: groups can be folded and the choice is remembered.
                Flickable {
                    id: navFlick
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: width
                    contentHeight: navColumn.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    // The scroll bar has a gutter of its own: it never covers the icons or the names.
                    readonly property bool overflows: contentHeight > height + 1
                    Controls.ScrollBar.vertical: Controls.ScrollBar {
                        policy: navFlick.overflows ? Controls.ScrollBar.AlwaysOn : Controls.ScrollBar.AlwaysOff
                        implicitWidth: 8
                        width: 8
                    }

                    Column {
                        id: navColumn
                        width: navFlick.width - (navFlick.overflows ? 12 : 0)
                        spacing: 4

                        Repeater {
                            model: navigationModel
                            delegate: Item {
                                id: entry
                                required property var model
                                readonly property bool isGroup: model.type === "group"
                                readonly property bool folded: root.isFolded(model.group)
                                // In icons-only mode every page stays reachable: groups become thin separators.
                                visible: isGroup || model.group === "" || !folded || !root.sidebarExpanded
                                width: navColumn.width
                                height: !visible ? 0 : (isGroup ? (root.sidebarExpanded ? 34 : 10) : 46)

                                Rectangle {
                                    visible: entry.isGroup && !root.sidebarExpanded
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: parent.left; anchors.right: parent.right
                                    anchors.leftMargin: 14; anchors.rightMargin: 14
                                    height: 1
                                    color: root.borderColor
                                }

                                Controls.AbstractButton {
                                    id: groupButton
                                    visible: entry.isGroup && root.sidebarExpanded
                                    anchors.fill: parent
                                    readonly property bool hasCurrent: root.groupOfPage(root.currentPage) === entry.model.group
                                    onClicked: lookService.setGroupFolded(entry.model.group, !entry.folded)
                                    Accessible.role: Accessible.Button
                                    Accessible.name: ui18n.t(entry.model.key)
                                    Accessible.description: entry.folded ? ui18n.t("sidebar_expand") : ui18n.t("sidebar_collapse")
                                    background: Rectangle {
                                        radius: 8
                                        color: groupButton.hovered ? Qt.rgba(1, 1, 1, root.dark ? 0.06 : 0.45) : "transparent"
                                        border.color: groupButton.visualFocus ? root.accent : "transparent"
                                        border.width: groupButton.visualFocus ? 2 : 0
                                    }
                                    contentItem: RowLayout {
                                        spacing: 6
                                        Controls.Label {
                                            Layout.fillWidth: true
                                            Layout.leftMargin: 10
                                            text: ui18n.t(entry.model.key).toUpperCase()
                                            color: groupButton.hasCurrent ? root.accent : root.mutedColor
                                            font.pixelSize: 11
                                            font.letterSpacing: 0.9
                                            font.weight: Font.DemiBold
                                            elide: Text.ElideRight
                                        }
                                        Kirigami.Icon {
                                            Layout.rightMargin: 8
                                            Layout.preferredWidth: 14
                                            Layout.preferredHeight: 14
                                            source: Qt.resolvedUrl("icons/" + (entry.folded ? "chevron-right" : "chevron-down") + ".svg")
                                            isMask: true
                                            color: groupButton.hasCurrent ? root.accent : root.mutedColor
                                            Accessible.ignored: true
                                        }
                                    }
                                }

                                SidebarButton {
                                    visible: !entry.isGroup
                                    anchors.fill: parent
                                    collapsed: !root.sidebarExpanded
                                    dark: root.dark
                                    accent: root.accent
                                    mutedColor: root.mutedColor
                                    textColor: root.textColor
                                    label: ui18n.t(entry.model.key)
                                    iconFile: entry.model.icon
                                    selected: root.currentPage === entry.model.page
                                    onClicked: root.goTo(entry.model.page)
                                }
                            }
                        }
                    }
                }

                // About stays at the bottom, always visible.
                SidebarButton {
                    Layout.fillWidth: true
                    collapsed: !root.sidebarExpanded
                    dark: root.dark
                    accent: root.accent
                    mutedColor: root.mutedColor
                    textColor: root.textColor
                    label: ui18n.t("nav_about")
                    iconFile: "info"
                    selected: root.currentPage === root.aboutPage
                    onClicked: root.goTo(root.aboutPage)
                }
            }
        }

        StackLayout {
            id: pages
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: root.currentPage

            // 0 - Aparência (system theme, accent colour, visual style and desktop layouts)
            AppearancePage {
                system: systemService; layouts: layoutModel; layoutManager: layoutService
                dark: root.dark; accent: root.accent; pageColor: root.pageColor; surfaceColor: root.surfaceColor
                elevatedColor: root.elevatedColor; borderColor: root.borderColor; textColor: root.textColor
                mutedColor: root.mutedColor; successColor: root.successColor
            }
            // 1 - 8: Look
            Loader { active: root.visited["1"] === true; sourceComponent: ThemeGridPage { kind: "globaltheme"; previewMode: "image"; titleKey: "title_globaltheme"; introKey: "intro_globaltheme"; fallbackIcon: "preferences-desktop-theme-global" } }
            Loader { active: root.visited["2"] === true; sourceComponent: ThemeGridPage { kind: "colors"; previewMode: "colors"; titleKey: "nav_colors"; introKey: "intro_colors"; fallbackIcon: "preferences-desktop-color" } }
            Loader { active: root.visited["3"] === true; sourceComponent: ThemeGridPage { kind: "appstyle"; previewMode: "style"; canStore: false; canInstall: false; titleKey: "nav_appstyle"; introKey: "intro_appstyle"; fallbackIcon: "preferences-desktop-theme-applications" } }
            Loader { active: root.visited["4"] === true; sourceComponent: ThemeGridPage { kind: "plasmastyle"; previewMode: "plasma"; titleKey: "nav_plasmastyle"; introKey: "intro_plasmastyle"; fallbackIcon: "preferences-desktop-plasma-theme" } }
            Loader { active: root.visited["5"] === true; sourceComponent: ThemeGridPage { kind: "decorations"; previewMode: "decoration"; titleKey: "title_decorations"; introKey: "intro_decorations"; fallbackIcon: "preferences-system-windows" } }
            Loader { active: root.visited["6"] === true; sourceComponent: ThemeGridPage { kind: "sounds"; previewMode: "sound"; canStore: false; titleKey: "nav_sounds"; introKey: "intro_sounds"; fallbackIcon: "preferences-desktop-sound" } }
            Loader { active: root.visited["7"] === true; sourceComponent: ThemeGridPage { kind: "icons"; previewMode: "icons"; titleKey: "nav_icons"; introKey: "intro_icons"; fallbackIcon: "preferences-desktop-icons" } }
            Loader { active: root.visited["8"] === true; sourceComponent: ThemeGridPage { kind: "cursors"; previewMode: "cursor"; titleKey: "nav_cursors"; introKey: "intro_cursors"; fallbackIcon: "input-mouse" } }
            // 9 - Desktop: wallpaper
            WallpaperPage {
                system: systemService
                dark: root.dark; accent: root.accent; pageColor: root.pageColor; surfaceColor: root.surfaceColor
                elevatedColor: root.elevatedColor; borderColor: root.borderColor; textColor: root.textColor
                mutedColor: root.mutedColor; successColor: root.successColor
            }
            // 10 - 11: Windows
            Loader { active: root.visited["10"] === true; sourceComponent: BehaviorPage {} }
            Loader { active: root.visited["11"] === true; sourceComponent: ToggleListPage { kind: "effects"; emptyKey: "effects_empty"; titleKey: "title_effects"; introKey: "intro_effects" } }
            // 12 - 13: Start-up
            Loader { active: root.visited["12"] === true; sourceComponent: ThemeGridPage { kind: "splash"; previewMode: "image"; titleKey: "title_splash"; introKey: "intro_splash"; fallbackIcon: "preferences-desktop-launch-feedback" } }
            Loader { active: root.visited["13"] === true; sourceComponent: ThemeGridPage { kind: "sddm"; previewMode: "image"; titleKey: "title_sddm"; introKey: "intro_sddm"; noteKey: "sddm_note"; unavailable: !lookService.sddmAvailable; unavailableKey: "sddm_unavailable"; installGroup: "sddm"; fallbackIcon: "preferences-system-login" } }
            // 14 - About
            AboutPage {
                system: systemService
                dark: root.dark; accent: root.accent; pageColor: root.pageColor; surfaceColor: root.surfaceColor
                elevatedColor: root.elevatedColor; borderColor: root.borderColor; textColor: root.textColor
                mutedColor: root.mutedColor; successColor: root.successColor
            }
            // 15 - Look: application launcher (added in 2.4.0, kept after About so the other page numbers stay)
            Loader { active: root.visited["15"] === true; sourceComponent: LauncherPage {} }
        }
    }
}

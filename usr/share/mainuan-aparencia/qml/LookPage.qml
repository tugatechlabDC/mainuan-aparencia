import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Base of the pages that come from Soplos Look Manager: title, intro text, the last result of
// lookService and a column for the content. Colours come from the main window, so every page
// follows the system light/dark mode and the accent colour without passing them one by one.
Kirigami.Page {
    id: page

    readonly property var win: Window.window
    readonly property bool dark: win ? win.dark : false
    readonly property color accent: win ? win.accent : "#3daee9"
    readonly property color pageColor: win ? win.pageColor : "#f2f4f7"
    readonly property color surfaceColor: win ? win.surfaceColor : "#ffffff"
    readonly property color elevatedColor: win ? win.elevatedColor : "#f7f8fa"
    readonly property color borderColor: win ? win.borderColor : "#d6dbe3"
    readonly property color textColor: win ? win.textColor : "#20252d"
    readonly property color mutedColor: win ? win.mutedColor : "#657080"
    readonly property color successColor: win ? win.successColor : "#258b4b"
    readonly property color errorColor: win ? win.errorColor : "#c0392b"

    property string titleKey: ""
    property string introKey: ""
    default property alias content: container.content

    title: titleKey.length > 0 ? ui18n.t(titleKey) : ""
    padding: 0
    background: Rectangle { color: page.pageColor }
    onVisibleChanged: if (visible) lookService.clearMessage()

    PageContainer {
        id: container
        contentSpacing: 12

        Kirigami.Heading { text: page.title; level: 1 }
        Controls.Label {
            Layout.fillWidth: true
            visible: page.introKey.length > 0
            text: page.introKey.length > 0 ? ui18n.t(page.introKey) : ""
            color: page.mutedColor
            wrapMode: Text.WordWrap
        }
        MessageBanner {
            Layout.fillWidth: true
            text: lookService.lastMessage
            dark: page.dark
            accent: page.accent
            textColor: page.textColor
            errorColor: page.errorColor
            error: lookService.lastMessageIsError
        }
    }
}

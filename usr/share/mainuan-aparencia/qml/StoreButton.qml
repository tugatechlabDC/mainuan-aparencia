import QtQuick
import org.kde.newstuff as NewStuff

// The "Get new..." button of System Settings itself (KNewStuff). It is loaded on demand: when it
// cannot be loaded the page falls back to its own button.
NewStuff.Button {
    id: button
    text: ui18n.t("get_new_open")
}

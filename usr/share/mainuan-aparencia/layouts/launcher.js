// Mainuan Aparência - application launcher of the panels (Plasma desktop script).
// The caller defines `var launcherTypes = [...]` (every installed launcher id)
// before this file and calls describeMainuanLauncher() or
// replaceMainuanLauncher("<id>") after it.

function launcherWidgets() {
    var found = [];
    panels().forEach(function (panel) {
        panel.widgets().forEach(function (widget) {
            if (launcherTypes.indexOf(widget.type) >= 0) found.push({ panel: panel, widget: widget });
        });
    });
    return found;
}

function describeMainuanLauncher() {
    var found = launcherWidgets();
    var types = found.map(function (entry) { return entry.widget.type; });
    print(JSON.stringify({ launcher: types.length ? types[0] : "", launchers: types, panels: panels().length }));
}

function readGroup(widget, group, keys) {
    var values = {};
    try {
        widget.currentConfigGroup = group;
        keys.forEach(function (key) {
            var value = widget.readConfig(key, null);
            if (value !== null && value !== undefined && String(value) !== "") values[key] = value;
        });
        widget.currentConfigGroup = [];
    } catch (e) {
        values = {};
    }
    return values;
}

function writeGroup(widget, group, values) {
    try {
        widget.currentConfigGroup = group;
        for (var key in values) widget.writeConfig(key, values[key]);
        widget.currentConfigGroup = [];
    } catch (e) {
    }
}

// The order of the widgets of a panel (containment General/AppletOrder, ids separated by ";").
function appletOrder(panel) {
    try {
        panel.currentConfigGroup = ["General"];
        var value = String(panel.readConfig("AppletOrder", "") || "");
        panel.currentConfigGroup = [];
        return value ? value.split(";") : [];
    } catch (e) {
        return [];
    }
}

function setAppletOrder(panel, ids) {
    try {
        panel.currentConfigGroup = ["General"];
        panel.writeConfig("AppletOrder", ids.join(";"));
        panel.currentConfigGroup = [];
    } catch (e) {
    }
}

function idsOf(panel) {
    return panel.widgets().map(function (widget) { return String(widget.id); });
}

// Every launcher of every panel becomes `type`, in the same place, with the same button icon
// and keyboard shortcut. A panel set without any launcher gets one at the start of its first panel.
function replaceMainuanLauncher(type) {
    var found = launcherWidgets();
    var replaced = 0;
    if (!found.length) {
        var all = panels();
        if (!all.length) { print(JSON.stringify({ ok: false, code: "no-panel" })); return; }
        var target = all[0];
        all.forEach(function (panel) { if (panel.location === "bottom" && target.location !== "bottom") target = panel; });
        var order = appletOrder(target);
        if (!order.length) order = idsOf(target);
        var added = target.addWidget(type);
        if (!added) { print(JSON.stringify({ ok: false, code: "add-failed" })); return; }
        order.unshift(String(added.id));
        setAppletOrder(target, order);
        try { target.reloadConfig(); } catch (e) {}
        print(JSON.stringify({ ok: true, replaced: 0, added: 1 }));
        return;
    }
    found.forEach(function (entry) {
        var panel = entry.panel, old = entry.widget;
        if (old.type === type) return;
        var order = appletOrder(panel);
        if (!order.length) order = idsOf(panel);
        var look = readGroup(old, ["General"], ["icon", "useCustomButtonImage", "customButtonImage"]);
        var shortcut = "";
        try { shortcut = old.globalShortcut || ""; } catch (e) {}
        var fresh = panel.addWidget(type);
        if (!fresh) return;
        writeGroup(fresh, ["General"], look);
        if (shortcut) { try { fresh.globalShortcut = shortcut; } catch (e) {} }
        var oldId = String(old.id), freshId = String(fresh.id);
        order = order.filter(function (id) { return id !== freshId; });
        var at = order.indexOf(oldId);
        if (at >= 0) order[at] = freshId; else order.unshift(freshId);
        old.remove();
        setAppletOrder(panel, order.filter(function (id) { return id !== oldId; }));
        try { panel.reloadConfig(); } catch (e) {}
        ++replaced;
    });
    print(JSON.stringify({ ok: true, replaced: replaced, added: 0 }));
}

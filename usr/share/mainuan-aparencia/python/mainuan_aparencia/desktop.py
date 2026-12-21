"""Desktop, Windows and Start-up pages ported from Soplos Look Manager (pure Python, no Qt)."""
from __future__ import annotations

import glob
import json
import os
import re
import shlex
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Optional

from .core import (Appearance, Env, IMAGE_EXTENSIONS, PLASMA_NAME, _detail, delete_ini_section, merge_ini,
                   read_ini)
from .i18n import t

JSON_MARK = "MAINUAN_JSON:"
HELPER = os.environ.get("MAINUAN_APARENCIA_HELPER", "/usr/lib/mainuan-aparencia/helper.py")
LOGIN_CONF = "/etc/plasmalogin.conf"
LOGIN_SECTION = "Greeter][Wallpaper][org.kde.image][General"
LOGIN_BINARY = "/usr/bin/plasmalogin"


def _pretty(name: str) -> str:
    name = re.sub(r"^(org\.kde\.(plasma\.)?|kwin4_effect_|kwin_effect_)", "", name)
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    return re.sub(r"[_\-.]+", " ", name).strip().title() or name


# --------------------------------------------------------------------------- #
# Plasma panels (through the scripting API of plasmashell)
# --------------------------------------------------------------------------- #

PANEL_TEMPLATES = {"default": "org.kde.plasma.desktop.defaultPanel", "empty": "org.kde.plasma.desktop.emptyPanel",
                   "appmenubar": "org.kde.plasma.desktop.appmenubar"}
PANEL_ENUMS = {
    "location": ("top", "bottom", "left", "right"), "alignment": ("left", "center", "right"),
    "lengthMode": ("fill", "fit", "custom"), "opacity": ("adaptive", "opaque", "translucent"),
    "hiding": ("none", "autohide", "dodgewindows", "windowsgobelow"),
}
PANEL_NUMBERS = {"height": (16, 200), "offset": (0, 20000), "minimumLength": (0, 20000), "maximumLength": (0, 20000)}

KNOWN_WIDGETS = {
    "org.kde.plasma.kickoff": "Application Launcher", "org.kde.plasma.kicker": "Application Menu",
    "org.kde.plasma.kickerdash": "Application Dashboard", "org.kde.plasma.icontasks": "Icons-Only Task Manager",
    "org.kde.plasma.taskmanager": "Task Manager", "org.kde.plasma.systemtray": "System Tray",
    "org.kde.plasma.digitalclock": "Digital Clock", "org.kde.plasma.pager": "Pager",
    "org.kde.plasma.showdesktop": "Show Desktop", "org.kde.plasma.marginsseparator": "Margins Separator",
    "org.kde.plasma.panelspacer": "Panel Spacer", "org.kde.plasma.appmenu": "Global Menu",
    "org.kde.plasma.trash": "Trash", "org.kde.plasma.windowlist": "Window List",
    "org.kde.plasma.activitypager": "Activity Pager", "org.kde.plasma.mediacontroller": "Media Player",
    "org.kde.plasma.battery": "Power and Battery", "org.kde.plasma.volume": "Audio Volume",
    "org.kde.plasma.networkmanagement": "Networks", "org.kde.plasma.notifications": "Notifications",
    "org.kde.plasma.devicenotifier": "Disks & Devices", "org.kde.plasma.clipboard": "Clipboard",
    "org.kde.plasma.keyboardlayout": "Keyboard Layout", "org.kde.plasma.lock_logout": "Lock/Logout",
    "org.kde.plasma.analogclock": "Analog Clock", "org.kde.plasma.calendar": "Calendar",
    "org.kde.plasma.systemmonitor": "System Monitor", "org.kde.plasma.windowtitle": "Window Title",
    "org.kde.plasma.windowbuttons": "Window Buttons", "org.kde.plasma.bluetooth": "Bluetooth",
}
CONTAINMENTS = {"org.kde.desktopcontainment", "org.kde.plasma.folder", "org.kde.panel", "org.kde.plasma.desktop",
                "org.kde.plasma.private.systemtray"}


class Panels:
    def __init__(self, env: Optional[Env] = None):
        self.env = env or Env()

    # -- scripting ------------------------------------------------------------------
    def _dbus(self, args: list[str], timeout: float = 60.0) -> tuple[int, str, str]:
        tool = self.env.find_tool("dbus-send")
        if tool is None:
            return 127, "", "dbus-send"
        return self.env.run([tool, "--session", "--print-reply", *args], timeout=timeout)

    def plasma_running(self) -> bool:
        rc, out, _ = self._dbus(["--dest=org.freedesktop.DBus", "/org/freedesktop/DBus",
                                 "org.freedesktop.DBus.NameHasOwner", f"string:{PLASMA_NAME}"], timeout=10)
        return rc == 0 and "boolean true" in out

    def evaluate(self, script: str, timeout: float = 60.0) -> tuple[bool, str]:
        rc, out, err = self._dbus(["--dest=" + PLASMA_NAME, "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript",
                                   "string:" + script], timeout=timeout)
        if rc != 0:
            return False, _detail(err) or t("plasma_no_answer")
        return True, out

    @staticmethod
    def parse_json(out: str):
        index = out.find(JSON_MARK)
        if index < 0:
            return None
        text = out[index + len(JSON_MARK):].split("\n", 1)[0].strip()
        for candidate in (text, text.rstrip('"')):
            try:
                return json.loads(candidate)
            except ValueError:
                continue
        return None

    # -- reading --------------------------------------------------------------------
    READ_JS = """
var out = [];
panels().forEach(function (p) {
  function get(k, d) { try { var v = p[k]; return v === undefined ? d : v; } catch (e) { return d; } }
  var els = [];
  try { p.widgetIds.forEach(function (id) { var w = p.widgetById(id); els.push({ id: id, type: w.type }); }); } catch (e) {}
  out.push({ id: p.id, screen: get("screen", 0), location: get("location", "bottom"), height: get("height", 40),
             floating: !!get("floating", false), alignment: get("alignment", "left"), lengthMode: get("lengthMode", "fill"),
             offset: get("offset", 0), minimumLength: get("minimumLength", 0), maximumLength: get("maximumLength", 0),
             hiding: get("hiding", "none"), opacity: get("opacity", "adaptive"), elements: els });
});
print("MAINUAN_JSON:" + JSON.stringify(out));
"""

    def read(self) -> tuple[bool, list[dict]]:
        ok, out = self.evaluate(self.READ_JS, timeout=30)
        data = self.parse_json(out) if ok else None
        if not isinstance(data, list):
            return False, []
        for panel in data:
            for element in panel.get("elements", []):
                element["name"] = self.widget_name(element.get("type", ""))
        return True, data

    # -- widgets catalogue ------------------------------------------------------------
    def widget_catalog(self) -> list[dict]:
        found: dict[str, dict] = {}
        for base in self.env.data_dirs:
            root = base / "plasma" / "plasmoids"
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir():
                    continue
                ident, name, icon = entry.name, "", ""
                try:
                    data = json.loads((entry / "metadata.json").read_text(encoding="utf-8"))
                    plugin = data.get("KPlugin", {})
                    ident = plugin.get("Id") or ident
                    name = plugin.get("Name", "")
                    icon = plugin.get("Icon", "")
                    if "X-Plasma-ContainmentType" in data or plugin.get("ServiceTypes") == ["Plasma/Containment"]:
                        continue
                except (OSError, ValueError):
                    pass
                if ident in CONTAINMENTS:
                    continue
                found.setdefault(ident, {"id": ident, "name": name or KNOWN_WIDGETS.get(ident) or _pretty(ident), "icon": icon})
        # compiled applets have no metadata.json to read
        for pattern in ("/usr/lib/*/qt6/plugins/plasma/applets/*.so", "/usr/lib/qt6/plugins/plasma/applets/*.so"):
            for lib in glob.glob(pattern):
                ident = Path(lib).stem
                if ident in CONTAINMENTS:
                    continue
                found.setdefault(ident, {"id": ident, "name": KNOWN_WIDGETS.get(ident) or _pretty(ident), "icon": ""})
        return sorted(found.values(), key=lambda w: w["name"].lower())

    def widget_name(self, ident: str) -> str:
        if ident in KNOWN_WIDGETS:
            return KNOWN_WIDGETS[ident]
        for widget in self.widget_catalog():
            if widget["id"] == ident:
                return widget["name"]
        return ident

    # -- writing --------------------------------------------------------------------
    @staticmethod
    def validate(cfg: dict) -> Optional[dict]:
        out: dict = {}
        for key, allowed in PANEL_ENUMS.items():
            if key in cfg:
                if cfg[key] not in allowed:
                    return None
                out[key] = cfg[key]
        for key, (low, high) in PANEL_NUMBERS.items():
            if key in cfg:
                try:
                    value = int(cfg[key])
                except (TypeError, ValueError):
                    return None
                if not low <= value <= high:
                    return None
                out[key] = value
        if "floating" in cfg:
            out["floating"] = bool(cfg["floating"])
        return out

    def _run(self, script: str) -> tuple[bool, object]:
        ok, out = self.evaluate(script, timeout=60)
        if not ok:
            return False, out
        data = self.parse_json(out)
        return (isinstance(data, dict) and data.get("ok") is True), data

    def apply(self, panel_id: int, cfg: dict) -> tuple[bool, str]:
        clean = self.validate(cfg)
        if clean is None or not isinstance(panel_id, int):
            return False, t("panel_invalid")
        script = ("var p = panelById(%d); var cfg = %s; var failed = [];\n"
                  "if (!p) { print('MAINUAN_JSON:' + JSON.stringify({ ok: false, error: 'nopanel' })); } else {\n"
                  "  Object.keys(cfg).forEach(function (k) { try { p[k] = cfg[k]; } catch (e) { failed.push(k); } });\n"
                  "  print('MAINUAN_JSON:' + JSON.stringify({ ok: true, failed: failed })); }\n") % (panel_id, json.dumps(clean))
        ok, data = self._run(script)
        if not ok:
            return False, t("panel_failed")
        failed = data.get("failed") or []
        return True, t("panel_applied") + (t("panel_some_failed", props=", ".join(failed)) if failed else "")

    def add_panel(self, template: str) -> tuple[bool, str]:
        layout = PANEL_TEMPLATES.get(template)
        if layout is None:
            return False, t("panel_invalid")
        script = ("try { loadTemplate(%s); print('MAINUAN_JSON:' + JSON.stringify({ ok: true })); } "
                  "catch (e) { print('MAINUAN_JSON:' + JSON.stringify({ ok: false, error: String(e) })); }\n") % json.dumps(layout)
        ok, data = self._run(script)
        return (True, t("panel_added")) if ok else (False, t("panel_failed"))

    def remove_panel(self, panel_id: int) -> tuple[bool, str]:
        ok, data = self._run("var p = panelById(%d); if (p) { p.remove(); print('MAINUAN_JSON:' + JSON.stringify({ ok: true })); } "
                             "else { print('MAINUAN_JSON:' + JSON.stringify({ ok: false })); }\n" % int(panel_id))
        return (True, t("panel_removed")) if ok else (False, t("panel_failed"))

    def add_element(self, panel_id: int, widget_type: str) -> tuple[bool, str]:
        if not re.fullmatch(r"[\w.\-]+", widget_type or ""):
            return False, t("panel_invalid")
        ok, data = self._run("var p = panelById(%d); try { p.addWidget(%s); print('MAINUAN_JSON:' + JSON.stringify({ ok: true })); } "
                             "catch (e) { print('MAINUAN_JSON:' + JSON.stringify({ ok: false })); }\n" % (int(panel_id), json.dumps(widget_type)))
        return (True, t("panel_element_added")) if ok else (False, t("panel_failed"))

    def remove_element(self, panel_id: int, widget_id: int) -> tuple[bool, str]:
        ok, data = self._run("var p = panelById(%d); try { p.widgetById(%d).remove(); print('MAINUAN_JSON:' + JSON.stringify({ ok: true })); } "
                             "catch (e) { print('MAINUAN_JSON:' + JSON.stringify({ ok: false })); }\n" % (int(panel_id), int(widget_id)))
        return (True, t("panel_element_removed")) if ok else (False, t("panel_failed"))


# --------------------------------------------------------------------------- #
# KWin: virtual desktops, effects, scripts, behaviour, window rules
# --------------------------------------------------------------------------- #

VD_DEST, VD_PATH, VD_IFACE = "org.kde.KWin", "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager"

# (id, kwinrc group, key, type, default, options or (min, max))
BEHAVIOR = [
    ("focusPolicy", "Windows", "FocusPolicy", "enum", "ClickToFocus",
     [("ClickToFocus", "bho_click"), ("FocusFollowsMouse", "bho_follows"), ("FocusUnderMouse", "bho_under"),
      ("FocusStrictlyUnderMouse", "bho_strict")]),
    ("stealing", "Windows", "FocusStealingPreventionLevel", "enum", "1",
     [("0", "bho_none"), ("1", "bho_low"), ("2", "bho_medium"), ("3", "bho_high"), ("4", "bho_extreme")]),
    ("clickRaise", "Windows", "ClickRaise", "bool", "true", None),
    ("autoRaise", "Windows", "AutoRaise", "bool", "false", None),
    ("autoRaiseInterval", "Windows", "AutoRaiseInterval", "int", "750", (0, 5000)),
    ("delayFocus", "Windows", "DelayFocusInterval", "int", "300", (0, 5000)),
    ("nextFocusMouse", "Windows", "NextFocusPrefersMouse", "bool", "false", None),
    ("separateScreen", "Windows", "SeparateScreenFocus", "bool", "false", None),
    ("placement", "Windows", "Placement", "enum", "Centered",
     [("Smart", "bho_smart"), ("Maximizing", "bho_maximizing"), ("Cascade", "bho_cascade"), ("Centered", "bho_centered"),
      ("Random", "bho_random"), ("ZeroCornered", "bho_zero"), ("UnderMouse", "bho_undermouse")]),
    ("activationDesktop", "Windows", "ActivationDesktopPolicy", "enum", "SwitchToOtherDesktop",
     [("SwitchToOtherDesktop", "bho_switch"), ("BringToCurrentDesktop", "bho_bring")]),
    ("borderSnap", "Windows", "BorderSnapZone", "int", "10", (0, 100)),
    ("windowSnap", "Windows", "WindowSnapZone", "int", "10", (0, 100)),
    ("centerSnap", "Windows", "CenterSnapZone", "int", "0", (0, 100)),
    ("snapOverlap", "Windows", "SnapOnlyWhenOverlapping", "bool", "false", None),
    ("titlebarDouble", "Windows", "TitlebarDoubleClickCommand", "enum", "Maximize",
     [("Maximize", "bho_maximize"), ("Maximize (vertical only)", "bho_maxv"), ("Maximize (horizontal only)", "bho_maxh"),
      ("Minimize", "bho_minimize"), ("Shade", "bho_shade"), ("Lower", "bho_lower"), ("Close", "bho_close"),
      ("OnAllDesktops", "bho_alldesktops"), ("Nothing", "bho_nothing")]),
    ("titlebarClick", "MouseBindings", "CommandActiveTitlebar1", "enum", "Raise",
     [("Raise", "bho_raise"), ("Lower", "bho_lower"), ("Toggle raise and lower", "bho_toggle"), ("Minimize", "bho_minimize"),
      ("Shade", "bho_shade"), ("Close", "bho_close"), ("Operations menu", "bho_menu"), ("Nothing", "bho_nothing")]),
    ("titlebarWheel", "MouseBindings", "CommandTitlebarWheel", "enum", "Nothing",
     [("Raise/Lower", "bho_wheel_raise"), ("Shade/Unshade", "bho_wheel_shade"), ("Maximize/Restore", "bho_wheel_max"),
      ("Above/Below", "bho_wheel_above"), ("Previous/Next Desktop", "bho_wheel_desktop"),
      ("Change Opacity", "bho_wheel_opacity"), ("Nothing", "bho_nothing")]),
]
BEHAVIOR_SECTIONS = [("sec_focus", ["focusPolicy", "stealing", "clickRaise", "autoRaise", "autoRaiseInterval",
                                    "delayFocus", "nextFocusMouse", "separateScreen"]),
                     ("sec_placement", ["placement", "activationDesktop"]),
                     ("sec_snapping", ["borderSnap", "windowSnap", "centerSnap", "snapOverlap"]),
                     ("sec_mouse", ["titlebarDouble", "titlebarClick", "titlebarWheel"])]

# window rules: property -> (value key(s), type)
RULE_PROPS = {
    "position": ("position", "point"), "size": ("size", "size"), "maximize": ("maximizehoriz", "bool"),
    "minimize": ("minimize", "bool"), "fullscreen": ("fullscreen", "bool"), "above": ("above", "bool"),
    "below": ("below", "bool"), "noborder": ("noborder", "bool"), "skiptaskbar": ("skiptaskbar", "bool"),
    "skippager": ("skippager", "bool"), "skipswitcher": ("skipswitcher", "bool"), "screen": ("screen", "int"),
    "opacityactive": ("opacityactive", "int"),
}
RULE_ACTIONS = {"force": 2, "apply": 3, "remember": 4, "applynow": 5, "temporary": 6}
RULE_ACTION_NAMES = {v: k for k, v in RULE_ACTIONS.items()}


class KWinTools:
    def __init__(self, env: Optional[Env] = None, appearance: Optional[Appearance] = None):
        self.env = env or Env()
        self.ap = appearance or Appearance(self.env)

    # -- common -------------------------------------------------------------------
    @property
    def kwinrc(self) -> Path:
        return self.env.config_dir / "kwinrc"

    def reconfigure(self) -> None:
        dbus = self.env.find_tool("dbus-send")
        if dbus:
            self.env.run([dbus, "--session", "--type=method_call", "--dest=org.kde.KWin", "/KWin",
                          "org.kde.KWin.reconfigure"], timeout=15)

    def _busctl(self, *args: str, timeout: float = 15) -> tuple[bool, str]:
        tool = self.env.find_tool("busctl")
        if tool is None:
            return False, "busctl"
        rc, out, err = self.env.run([tool, "--user", *args], timeout=timeout)
        return rc == 0, out if rc == 0 else _detail(err, out)

    # -- virtual desktops --------------------------------------------------------------
    def desktops(self) -> dict:
        info = {"desktops": [], "rows": 1, "wrap": False, "live": False}
        ok, out = self._busctl("get-property", VD_DEST, VD_PATH, VD_IFACE, "desktops")
        if ok:
            try:
                tokens = shlex.split(out)
                if tokens and tokens[0] == "a(uss)":
                    count = int(tokens[1])
                    rest = tokens[2:]
                    info["desktops"] = [{"position": int(rest[i * 3]), "id": rest[i * 3 + 1], "name": rest[i * 3 + 2]}
                                        for i in range(count)]
                    info["live"] = True
            except (ValueError, IndexError):
                info["desktops"] = []
        if info["live"]:
            ok, out = self._busctl("get-property", VD_DEST, VD_PATH, VD_IFACE, "rows")
            if ok and out.split()[-1:] and out.split()[-1].isdigit():
                info["rows"] = int(out.split()[-1])
            ok, out = self._busctl("get-property", VD_DEST, VD_PATH, VD_IFACE, "navigationWrappingAround")
            info["wrap"] = ok and out.strip().endswith("true")
        else:   # KWin does not answer: read what it saved
            group = read_ini(self.kwinrc).get("Desktops", {})
            number = int(group.get("Number", "1")) if group.get("Number", "1").isdigit() else 1
            info["desktops"] = [{"position": i - 1, "id": group.get(f"Id_{i}", ""), "name": group.get(f"Name_{i}", f"Desktop {i}")}
                                for i in range(1, number + 1)]
            info["rows"] = int(group.get("Rows", "1")) if group.get("Rows", "1").isdigit() else 1
            info["wrap"] = read_ini(self.kwinrc).get("Windows", {}).get("RollOverDesktops", "false").lower() == "true"
        return info

    @staticmethod
    def _clean_name(name: str) -> str:
        return re.sub(r"[\x00-\x1f]", "", name or "").strip()[:64]

    def add_desktop(self, name: str) -> tuple[bool, str]:
        info = self.desktops()
        if not info["live"]:
            return False, t("kwin_no_answer")
        label = self._clean_name(name) or f"Desktop {len(info['desktops']) + 1}"
        ok, out = self._busctl("call", VD_DEST, VD_PATH, VD_IFACE, "createDesktop", "us", str(len(info["desktops"])), label)
        return (True, t("desktop_added", name=label)) if ok else (False, t("desktop_failed", reason=out))

    def remove_desktop(self, desktop_id: str) -> tuple[bool, str]:
        info = self.desktops()
        if len(info["desktops"]) <= 1:
            return False, t("desktop_last")
        if not any(d["id"] == desktop_id for d in info["desktops"]):
            return False, t("desktop_failed", reason="?")
        ok, out = self._busctl("call", VD_DEST, VD_PATH, VD_IFACE, "removeDesktop", "s", desktop_id)
        return (True, t("desktop_removed")) if ok else (False, t("desktop_failed", reason=out))

    def rename_desktop(self, desktop_id: str, name: str) -> tuple[bool, str]:
        label = self._clean_name(name)
        if not label:
            return False, t("desktop_failed", reason="?")
        ok, out = self._busctl("call", VD_DEST, VD_PATH, VD_IFACE, "setDesktopName", "ss", desktop_id, label)
        return (True, t("desktop_renamed", name=label)) if ok else (False, t("desktop_failed", reason=out))

    def set_rows(self, rows: int) -> tuple[bool, str]:
        info = self.desktops()
        if not 1 <= int(rows) <= max(1, len(info["desktops"])):
            return False, t("desktop_rows_invalid")
        ok, out = self._busctl("set-property", VD_DEST, VD_PATH, VD_IFACE, "rows", "u", str(int(rows)))
        return (True, t("desktop_rows_set")) if ok else (False, t("desktop_failed", reason=out))

    def set_wrap(self, wrap: bool) -> tuple[bool, str]:
        ok, out = self._busctl("set-property", VD_DEST, VD_PATH, VD_IFACE, "navigationWrappingAround", "b",
                               "true" if wrap else "false")
        if not ok:
            try:
                merge_ini(self.kwinrc, {"Windows": {"RollOverDesktops": "true" if wrap else "false"}})
            except OSError as exc:
                return False, t("desktop_failed", reason=exc.strerror or exc)
            self.reconfigure()
        return True, t("desktop_wrap_set")

    # -- effects and scripts ---------------------------------------------------------------
    def _packages(self, sub: str) -> dict[str, dict]:
        found: dict[str, dict] = {}
        for base in self.env.data_dirs:
            root = base / "kwin" / sub
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir():
                    continue
                ident, name, desc = entry.name, entry.name, ""
                try:
                    plugin = json.loads((entry / "metadata.json").read_text(encoding="utf-8")).get("KPlugin", {})
                    ident, name, desc = plugin.get("Id") or ident, plugin.get("Name") or name, plugin.get("Description", "")
                except (OSError, ValueError):
                    data = read_ini(entry / "metadata.desktop").get("Desktop Entry", {})
                    ident = data.get("X-KDE-PluginInfo-Name", ident)
                    name, desc = data.get("Name", name), data.get("Comment", "")
                found.setdefault(ident, {"id": ident, "name": name, "description": desc, "path": entry,
                                         "user": self.env.user_data in entry.parents})
        return found

    def _plugin_enabled(self, ident: str, default: bool = False) -> bool:
        value = read_ini(self.kwinrc).get("Plugins", {}).get(f"{ident}Enabled")
        return default if value is None else value.lower() == "true"

    def list_scripts(self) -> list[dict]:
        items = []
        for ident, p in self._packages("scripts").items():
            items.append({"id": ident, "name": p["name"], "description": p["description"],
                          "enabled": self._plugin_enabled(ident), "removable": p["user"], "path": str(p["path"])})
        return sorted(items, key=lambda i: i["name"].lower())

    def list_effects(self) -> list[dict]:
        packages = self._packages("effects")
        ids: list[str] = []
        loaded: set[str] = set()
        live = False
        ok, out = self._busctl("get-property", "org.kde.KWin", "/Effects", "org.kde.kwin.Effects", "listOfEffects")
        if ok:
            try:
                tokens = shlex.split(out)
                if tokens and tokens[0] == "as":
                    ids = tokens[2:2 + int(tokens[1])]
                    live = True
            except ValueError:
                ids = []
        if live:
            ok, out = self._busctl("get-property", "org.kde.KWin", "/Effects", "org.kde.kwin.Effects", "loadedEffects")
            if ok:
                try:
                    tokens = shlex.split(out)
                    loaded = set(tokens[2:2 + int(tokens[1])]) if tokens and tokens[0] == "as" else set()
                except ValueError:
                    loaded = set()
        else:     # KWin does not answer: what its packages and its saved plugin list say
            ids = sorted(set(packages) | {k[:-7] for k in read_ini(self.kwinrc).get("Plugins", {}) if k.endswith("Enabled")})
        items = []
        for ident in ids:
            pkg = packages.get(ident)
            enabled = ident in loaded if live else self._plugin_enabled(ident)
            items.append({"id": ident, "name": pkg["name"] if pkg else _pretty(ident), "description": pkg["description"] if pkg else "",
                          "enabled": enabled, "removable": bool(pkg and pkg["user"]), "path": str(pkg["path"]) if pkg else ""})
        return sorted(items, key=lambda i: i["name"].lower())

    def set_script(self, ident: str, enabled: bool) -> tuple[bool, str]:
        item = next((i for i in self.list_scripts() if i["id"] == ident), None)
        if item is None:
            return False, t("look_not_found")
        try:
            merge_ini(self.kwinrc, {"Plugins": {f"{ident}Enabled": "true" if enabled else "false"}})
        except OSError as exc:
            return False, t("desktop_failed", reason=exc.strerror or exc)
        path = Path(item["path"])
        if enabled:
            main = next((p for p in (path / "contents" / "code" / "main.js", path / "contents" / "ui" / "main.qml") if p.is_file()), None)
            if main is not None:
                self._busctl("call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript", "ss", str(main), ident)
                self._busctl("call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "start")
        else:
            self._busctl("call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", ident)
        self.reconfigure()
        return True, t("effect_enabled" if enabled else "effect_disabled", name=item["name"])

    def set_effect(self, ident: str, enabled: bool) -> tuple[bool, str]:
        item = next((i for i in self.list_effects() if i["id"] == ident), None)
        if item is None:
            return False, t("look_not_found")
        ok, out = self._busctl("call", "org.kde.KWin", "/Effects", "org.kde.kwin.Effects",
                               "loadEffect" if enabled else "unloadEffect", "s", ident)
        try:
            merge_ini(self.kwinrc, {"Plugins": {f"{ident}Enabled": "true" if enabled else "false"}})
        except OSError as exc:
            return False, t("desktop_failed", reason=exc.strerror or exc)
        return True, t("effect_enabled" if enabled else "effect_disabled", name=item["name"])

    # -- window behaviour ------------------------------------------------------------------
    @staticmethod
    def behavior_spec() -> list[dict]:
        by_id = {b[0]: b for b in BEHAVIOR}
        sections = []
        for section_key, ids in BEHAVIOR_SECTIONS:
            settings = []
            for ident in ids:
                _, group, key, kind, default, extra = by_id[ident]
                entry = {"id": ident, "label": f"bh_{ident}", "type": kind}
                if kind == "enum":
                    entry["options"] = [{"value": v, "label": k} for v, k in extra]
                elif kind == "int":
                    entry["min"], entry["max"] = extra
                settings.append(entry)
            sections.append({"title": section_key, "settings": settings})
        return sections

    def behavior_values(self) -> dict:
        data = read_ini(self.kwinrc)
        values: dict = {}
        for ident, group, key, kind, default, extra in BEHAVIOR:
            raw = data.get(group, {}).get(key, default)
            if kind == "bool":
                values[ident] = str(raw).lower() == "true"
            elif kind == "int":
                try:
                    values[ident] = int(raw)
                except ValueError:
                    values[ident] = int(default)
            else:
                values[ident] = raw
        return values

    def set_behavior(self, ident: str, value) -> tuple[bool, str]:
        spec = next((b for b in BEHAVIOR if b[0] == ident), None)
        if spec is None:
            return False, t("behavior_invalid")
        _, group, key, kind, default, extra = spec
        if kind == "bool":
            raw = "true" if bool(value) else "false"
        elif kind == "int":
            try:
                number = int(value)
            except (TypeError, ValueError):
                return False, t("behavior_invalid")
            if not extra[0] <= number <= extra[1]:
                return False, t("behavior_invalid")
            raw = str(number)
        else:
            if str(value) not in [v for v, _ in extra]:
                return False, t("behavior_invalid")
            raw = str(value)
        try:
            merge_ini(self.kwinrc, {group: {key: raw}})
        except OSError as exc:
            return False, t("desktop_failed", reason=exc.strerror or exc)
        self.reconfigure()
        return True, t("behavior_saved")

    # -- window rules ----------------------------------------------------------------------
    @property
    def rules_path(self) -> Path:
        return self.env.config_dir / "kwinrulesrc"

    def _rules_list(self) -> list[str]:
        general = read_ini(self.rules_path).get("General", {})
        return [r for r in general.get("rules", "").split(",") if r]

    def _rule_from_section(self, uid: str, data: dict, enabled: bool) -> dict:
        props = []
        for name, (key, kind) in RULE_PROPS.items():
            code = data.get(f"{key}rule")
            if code is None or not code.isdigit() or int(code) not in RULE_ACTION_NAMES:
                continue
            if name == "maximize":
                value = "true" if data.get("maximizehoriz", "false").lower() == "true" and data.get("maximizevert", "false").lower() == "true" else "false"
            else:
                value = data.get(key, "")
            props.append({"name": name, "value": value, "action": RULE_ACTION_NAMES[int(code)]})
        return {"id": uid, "description": data.get("Description", ""), "enabled": enabled,
                "wmclass": data.get("wmclass", ""), "wmclassmatch": int(data.get("wmclassmatch", "0") or 0),
                "wmclasscomplete": data.get("wmclasscomplete", "false").lower() == "true",
                "title": data.get("title", ""), "titlematch": int(data.get("titlematch", "0") or 0), "properties": props}

    def list_rules(self) -> list[dict]:
        data = read_ini(self.rules_path)
        rules = [self._rule_from_section(u, data.get(u, {}), True) for u in self._rules_list() if u in data]
        disabled = self.ap.read_state().get("disabled_rules", {})
        rules += [dict(rule, enabled=False) for rule in disabled.values()]
        return rules

    @staticmethod
    def _valid_value(kind: str, value: str) -> bool:
        if kind == "bool":
            return value in ("true", "false")
        if kind == "int":
            return re.fullmatch(r"-?\d{1,5}", value) is not None
        return re.fullmatch(r"-?\d{1,6},-?\d{1,6}", value) is not None          # point / size

    def _validate_rule(self, rule: dict) -> Optional[dict]:
        if not isinstance(rule, dict):
            return None
        description = str(rule.get("description", "")).strip()[:120]
        wmclass, title = str(rule.get("wmclass", ""))[:200], str(rule.get("title", ""))[:300]
        if not description or not (wmclass or title):
            return None
        try:
            wmmatch, titlematch = int(rule.get("wmclassmatch", 0)), int(rule.get("titlematch", 0))
        except (TypeError, ValueError):
            return None
        if wmmatch not in (0, 1, 2, 3) or titlematch not in (0, 1, 2, 3):
            return None
        props = []
        for p in rule.get("properties", []):
            name, action, value = p.get("name"), p.get("action"), str(p.get("value", ""))
            if name not in RULE_PROPS or action not in RULE_ACTIONS or not self._valid_value(RULE_PROPS[name][1], value):
                return None
            props.append({"name": name, "action": action, "value": value})
        return {"description": description, "wmclass": wmclass, "wmclassmatch": wmmatch,
                "wmclasscomplete": bool(rule.get("wmclasscomplete", False)), "title": title, "titlematch": titlematch,
                "properties": props}

    def _write_rule_section(self, uid: str, rule: dict) -> None:
        group: dict = {"Description": rule["description"], "wmclass": rule["wmclass"] or None,
                       "wmclassmatch": str(rule["wmclassmatch"]), "wmclasscomplete": "true" if rule["wmclasscomplete"] else "false",
                       "title": rule["title"] or None, "titlematch": str(rule["titlematch"])}
        for name, (key, kind) in RULE_PROPS.items():                  # clear every property first
            group[f"{key}rule"] = None
            group[key] = None
        group["maximizevert"] = group["maximizevertrule"] = None
        for p in rule["properties"]:
            code = str(RULE_ACTIONS[p["action"]])
            if p["name"] == "maximize":
                for key in ("maximizehoriz", "maximizevert"):
                    group[key], group[f"{key}rule"] = p["value"], code
            else:
                key = RULE_PROPS[p["name"]][0]
                group[key], group[f"{key}rule"] = p["value"], code
        merge_ini(self.rules_path, {uid: group})

    def _set_rules_list(self, ids: list[str]) -> None:
        merge_ini(self.rules_path, {"General": {"count": str(len(ids)), "rules": ",".join(ids)}})

    def save_rule(self, rule: dict) -> tuple[bool, str]:
        clean = self._validate_rule(rule)
        if clean is None:
            return False, t("rule_invalid")
        uid = str(rule.get("id") or "")
        ids = self._rules_list()
        state = self.ap.read_state()
        disabled = dict(state.get("disabled_rules", {}))
        try:
            if uid and uid in disabled:                               # editing a disabled rule keeps it disabled
                disabled[uid] = dict(self._rule_from_section(uid, {}, False), **clean, id=uid)
                self.ap.write_state(disabled_rules=disabled)
                return True, t("rule_saved")
            if not uid or uid not in ids:
                uid = "{" + str(uuid.uuid4()) + "}"
                ids.append(uid)
            self._write_rule_section(uid, clean)
            self._set_rules_list(ids)
        except OSError as exc:
            return False, t("desktop_failed", reason=exc.strerror or exc)
        self.reconfigure()
        return True, t("rule_saved")

    def set_rule_enabled(self, uid: str, enabled: bool) -> tuple[bool, str]:
        state = self.ap.read_state()
        disabled = dict(state.get("disabled_rules", {}))
        ids = self._rules_list()
        try:
            if enabled and uid in disabled:
                rule = disabled.pop(uid)
                self._write_rule_section(uid, self._validate_rule(rule) or rule)
                if uid not in ids:
                    ids.append(uid)
                self._set_rules_list(ids)
                self.ap.write_state(disabled_rules=disabled)
            elif not enabled and uid in ids:
                rule = next((r for r in self.list_rules() if r["id"] == uid), None)
                if rule is None:
                    return False, t("rule_missing")
                disabled[uid] = {k: v for k, v in rule.items() if k != "enabled"}
                self.ap.write_state(disabled_rules=disabled)       # kept first, so nothing is lost
                delete_ini_section(self.rules_path, uid)
                self._set_rules_list([i for i in ids if i != uid])
            else:
                return False, t("rule_missing")
        except OSError as exc:
            return False, t("desktop_failed", reason=exc.strerror or exc)
        self.reconfigure()
        return True, t("rule_saved")

    def remove_rule(self, uid: str) -> tuple[bool, str]:
        state = self.ap.read_state()
        disabled = dict(state.get("disabled_rules", {}))
        ids = self._rules_list()
        if uid in disabled:
            disabled.pop(uid)
            self.ap.write_state(disabled_rules=disabled)
            return True, t("rule_removed")
        if uid not in ids:
            return False, t("rule_missing")
        try:
            delete_ini_section(self.rules_path, uid)
            self._set_rules_list([i for i in ids if i != uid])
        except OSError as exc:
            return False, t("desktop_failed", reason=exc.strerror or exc)
        self.reconfigure()
        return True, t("rule_removed")


# --------------------------------------------------------------------------- #
# Login screen (Plasma Login Manager): the only step that needs administrator rights
# --------------------------------------------------------------------------- #

class Login:
    def __init__(self, env: Optional[Env] = None, conf: str = LOGIN_CONF, binary: str = LOGIN_BINARY):
        self.env = env or Env()
        self.conf = Path(conf)
        self.binary = Path(binary)

    def available(self) -> bool:
        """Plasma Login Manager is there if its program, service or settings exist (the path of the program
        differs between distributions)."""
        if self.binary.exists() or shutil.which("plasmalogin"):
            return True
        for pattern in ("/usr/lib/*/libexec/plasmalogin", "/usr/libexec/plasmalogin", "/usr/lib/plasmalogin",
                        "/usr/lib/systemd/system/plasmalogin.service", "/lib/systemd/system/plasmalogin.service",
                        "/usr/share/plasmalogin", "/usr/lib/*/plasmalogin"):
            if glob.glob(pattern):
                return True
        return Path(self.conf).exists()

    def current(self) -> str:
        value = read_ini(self.conf).get(LOGIN_SECTION, {}).get("Image", "")
        if value.startswith("file:"):
            from urllib.parse import unquote, urlparse
            value = unquote(urlparse(value).path)
        return value

    def apply(self, image: str) -> tuple[bool, str]:
        path = Path(image)
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS - {".svg"}:
            return False, t("login_bad_image")
        pkexec = self.env.find_tool("pkexec")
        if pkexec is None:
            return False, t("tool_missing", tool="pkexec")
        python = shutil.which("python3") or "/usr/bin/python3"
        fd, ops = tempfile.mkstemp(prefix="mainuan-ops-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"ops": [{"op": "set_login_wallpaper", "path": str(path.resolve())}]}, handle)
            os.chmod(ops, 0o600)
            rc, out, err = self.env.run([pkexec, python, HELPER, "--run-ops", ops], timeout=300)
        finally:
            try:
                os.unlink(ops)
            except OSError:
                pass
        if rc != 0:
            return False, t("login_failed") + (f" {_detail(err, out)}" if _detail(err, out) else "")
        return True, t("login_applied")

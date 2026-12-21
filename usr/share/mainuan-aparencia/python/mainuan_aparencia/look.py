"""Appearance pages ported from Soplos Look Manager: global themes, colours, application style,
Plasma style, window decorations, sounds, icons, cursors, GTK, start-up screens and the task
switcher. Everything is pure Python (no Qt) so it can be tested with a fake command runner.

Keys, values and commands are the ones Soplos Look Manager 3.0.0 uses (read from its binary):
plasma-apply-colorscheme / -desktoptheme / -cursortheme / -lookandfeel, kdeglobals [KDE]
widgetStyle + KGlobalSettings notifyChange 2, kdeglobals [Sounds] Theme, ksplashrc [KSplash],
kwinrc [org.kde.kdecoration2] and [TabBox], org.kde.GtkConfig setGtkTheme.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Callable, Optional

from . import previews
from .core import (Appearance, Env, IMAGE_EXTENSIONS, _detail, delete_ini_section, merge_ini, read_ini)
from .i18n import t

KINDS = ("globaltheme", "colors", "appstyle", "plasmastyle", "decorations", "sounds", "icons",
         "cursors", "gtk", "splash", "tabbox")

# "Get new..." (KDE store) resource files, as Soplos Look Manager uses them.
KNSRC = {
    "globaltheme": "lookandfeel.knsrc", "colors": "colorschemes.knsrc", "plasmastyle": "plasma-themes.knsrc",
    "decorations": "window-decorations.knsrc", "icons": "icons.knsrc", "cursors": "xcursor.knsrc",
    "gtk": "gtk_themes.knsrc", "splash": "ksplash.knsrc", "tabbox": "kwinswitcher.knsrc",
    "kwinscripts": "kwinscripts.knsrc", "effects": "kwineffect.knsrc", "wallpaper": "wallpaper.knsrc",
    "sddm": ("sddmtheme.knsrc", "sddm-theme.knsrc"),
}

# Where "Install from file..." puts things (all inside the user's home).
INSTALL_DIRS = {
    "globaltheme": "plasma/look-and-feel", "splash": "plasma/look-and-feel", "colors": "color-schemes",
    "plasmastyle": "plasma/desktoptheme", "decorations": "aurorae/themes", "sounds": "sounds",
    "icons": "icons", "cursors": "icons", "gtk": "themes", "tabbox": "kwin/tabbox",
    "kwinscripts": "kwin/scripts", "effects": "kwin/effects",
}
ARCHIVE_SUFFIXES = (".tar.gz", ".tgz", ".tar.xz", ".txz", ".tar.bz2", ".tbz2", ".tbz", ".tar", ".zip",
                    ".plasmoid", ".kwinscript", ".kwinoutline", ".wgt")
MAX_ARCHIVE_BYTES = 800 * 1024 * 1024
MAX_ARCHIVE_FILES = 60000


def _hex(rgb: str, default: str = "") -> str:
    try:
        r, g, b = [max(0, min(255, int(p))) for p in rgb.split(",")[:3]]
        return f"#{r:02x}{g:02x}{b:02x}"
    except ValueError:
        return default


def _pretty(name: str) -> str:
    return re.sub(r"[_\-]+", " ", name).strip().title() or name


def _meta(directory: Path) -> tuple[str, str]:
    """(id, display name) of a KDE package folder (metadata.json or metadata.desktop)."""
    from . import i18n as _i18n
    code = _i18n.language().replace("-", "_")
    wanted = [f"Name[{code}]", f"Name[{code.split('_')[0]}]", "Name"]          # the name in the language of the system first
    ident, name = directory.name, ""
    try:
        data = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        plugin = data.get("KPlugin", {}) if isinstance(data, dict) else {}
        ident = plugin.get("Id") or ident
        name = next((plugin[k] for k in wanted if plugin.get(k)), "")
    except (OSError, ValueError):
        entry = read_ini(directory / "metadata.desktop").get("Desktop Entry", {})
        name = next((entry[k] for k in wanted if entry.get(k)), "")
        ident = entry.get("X-KDE-PluginInfo-Name") or ident
    return ident, name or directory.name


class Look:
    def __init__(self, env: Optional[Env] = None, appearance: Optional[Appearance] = None):
        self.env = env or Env()
        self.ap = appearance or Appearance(self.env)

    # ------------------------------------------------------------------ helpers
    def _dirs(self, sub: str) -> list[Path]:
        return [base / sub for base in self.env.data_dirs]

    def _user_root(self, kind: str) -> Optional[Path]:
        sub = INSTALL_DIRS.get(kind)
        return self.env.user_data / sub if sub else None

    def _item(self, ident: str, name: str, path: Path, current: bool, **extra) -> dict:
        user = self.env.user_data in path.parents or self.env.home / ".icons" in path.parents
        item = {"id": ident, "name": name, "path": str(path), "current": bool(current),
                "source": "user" if user else "system", "removable": bool(user),
                "preview": "", "colors": [], "icons": [], "description": ""}
        item.update(extra)
        return item

    def _kdeglobals(self, group: str, key: str, default: str = "") -> str:
        return self.ap.kdeglobals().get(group, {}).get(key, default)

    def _notify(self, kind: int) -> None:
        dbus = self.env.find_tool("dbus-send")
        if dbus:
            self.env.run([dbus, "--session", "--type=signal", "/KGlobalSettings",
                          "org.kde.KGlobalSettings.notifyChange", f"int32:{kind}", "int32:0"], timeout=10)

    def kwin_reconfigure(self) -> None:
        dbus = self.env.find_tool("dbus-send")
        if dbus:
            self.env.run([dbus, "--session", "--type=method_call", "--dest=org.kde.KWin", "/KWin",
                          "org.kde.KWin.reconfigure"], timeout=15)

    # ------------------------------------------------------------------ listing
    def list_kind(self, kind: str) -> list[dict]:
        method = getattr(self, f"_list_{kind}", None)
        if method is None:
            return []
        items = method()
        if kind in ("colors", "appstyle", "plasmastyle", "decorations", "icons", "sounds", "cursors"):
            items.sort(key=lambda i: (not i.get("none", False), i["name"].lower()))      # System Settings: A-Z, the one in use marked in place
        else:
            items.sort(key=lambda i: (not i["current"], not i.get("none", False), i["name"].lower()))
        return items

    def _scan_packages(self, sub: str) -> list[tuple[Path, str, str]]:
        found: dict[str, tuple[Path, str, str]] = {}
        for root in self._dirs(sub):
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if entry.is_dir():
                    ident, name = _meta(entry)
                    found.setdefault(ident, (entry, ident, name))     # the user's copy wins
        return list(found.values())

    def _list_globaltheme(self) -> list[dict]:
        current = self._kdeglobals("KDE", "LookAndFeelPackage")
        items = []
        for path, ident, name in self._scan_packages("plasma/look-and-feel"):
            preview = self.find_preview(path, ("contents/previews/preview.png", "contents/previews/fullscreenpreview.jpg",
                        "contents/previews/preview.jpg"))
            items.append(self._item(ident, name, path, ident == current, preview=preview))
        return items

    def _list_splash(self) -> list[dict]:
        current = self.env.read_config("ksplashrc").get("KSplash", {}).get("Theme", "") \
            or self._kdeglobals("KDE", "LookAndFeelPackage")       # unset: the splash of the global theme
        items = [self._item("None", t("splash_none"), self.env.config_dir, current == "None", removable=False,
                            source="system", none=True)]
        for path, ident, name in self._scan_packages("plasma/look-and-feel"):
            if not (path / "contents" / "splash").is_dir():
                continue
            preview = self.find_preview(path, ("contents/previews/splash.png", "contents/splash/images/preview.png"))
            items.append(self._item(ident, name, path, ident == current, preview=preview))
        return items

    def _list_colors(self) -> list[dict]:
        items, seen = [], set()
        for root in self._dirs("color-schemes"):
            try:
                files = sorted(root.glob("*.colors"))
            except OSError:
                continue
            for f in files:
                if f.stem in seen:
                    continue
                seen.add(f.stem)
                data = read_ini(f)
                name = data.get("General", {}).get("Name", f.stem)
                win, view, btn, sel = (data.get(f"Colors:{g}", {}) for g in ("Window", "View", "Button", "Selection"))
                wm = data.get("WM", {})
                colors = [
                    _hex(win.get("BackgroundNormal", ""), "#eff0f1"), _hex(win.get("ForegroundNormal", ""), "#31363b"),
                    _hex(view.get("BackgroundNormal", ""), "#fcfcfc"), _hex(view.get("ForegroundNormal", ""), "#31363b"),
                    _hex(btn.get("BackgroundNormal", ""), "#e5e5e5"), _hex(sel.get("BackgroundNormal", ""), "#3daee9"),
                    _hex(sel.get("ForegroundNormal", ""), "#ffffff"), _hex(view.get("ForegroundLink", ""), "#2980b9"),
                    _hex(wm.get("activeBackground", ""), _hex(win.get("BackgroundNormal", ""), "#eff0f1")),
                    _hex(wm.get("activeForeground", ""), _hex(win.get("ForegroundNormal", ""), "#31363b")),
                    _hex(btn.get("ForegroundNormal", ""), "#31363b"),
                    _hex(view.get("ForegroundVisited", ""), "#7f8c8d"), _hex(view.get("ForegroundInactive", ""), "#7f8c8d"),
                    _hex(sel.get("ForegroundLink", ""), "#fdbc4b"), _hex(sel.get("ForegroundVisited", ""), "#fdbc4b"),
                ]
                items.append(self._item(f.stem, name, f, False, colors=colors))
        # Only one scheme is in use: the one named in kdeglobals (file id or display name).
        current = self.ap.current_scheme().strip().lower()
        chosen = next((i for i in items if current and current in (i["id"].lower(), i["name"].lower())), None)
        if chosen is None:
            chosen = next((i for i in items if self.ap.scheme_is_applied(i["id"])), None)
        if chosen is None and not current:
            chosen = next((i for i in items if i["id"] == "BreezeLight"), None)      # nothing stored: Plasma's default
        if chosen is not None:
            chosen["current"] = True
        return items

    def _list_appstyle(self) -> list[dict]:
        current = self._kdeglobals("KDE", "widgetStyle", "").lower()
        names = {"fusion": "Fusion", "windows": "MS Windows 9x"}
        for pattern in ("/usr/lib/*/qt6/plugins/styles/*.so", "/usr/lib/qt6/plugins/styles/*.so",
                        "/usr/lib64/qt6/plugins/styles/*.so"):
            for lib in glob.glob(pattern):
                stem = Path(lib).stem
                key = re.sub(r"6$", "", stem.lower())
                if key.startswith("lib") or not key:
                    continue
                names.setdefault(key, {"windows": "MS Windows 9x"}.get(key, _pretty(key)))
        names["breeze"] = t("style_breeze") if "breeze" in names or not current or current == "breeze" else names.get("breeze", "")
        if not names["breeze"]:
            del names["breeze"]
        base = self.env.config_dir
        names.setdefault(current or "breeze", _pretty(current or "breeze"))      # the style in use is always shown
        return [self._item(key, label, base, key == (current or "breeze"), removable=False, source="system")
                for key, label in names.items()]

    def _list_plasmastyle(self) -> list[dict]:
        current = self.env.read_config("plasmarc").get("Theme", {}).get("name", "") or "default"
        items = []
        for path, ident, name in self._scan_packages("plasma/desktoptheme"):
            preview = self.find_preview(path, ("preview/preview.png", "preview.png", "contents/previews/preview.png", "preview/preview.jpg"))
            colors = []
            scheme = read_ini(path / "colors")
            if scheme:
                win, view, btn, sel = (scheme.get(f"Colors:{g}", {}) for g in ("Window", "View", "Button", "Selection"))
                colors = [_hex(win.get("BackgroundNormal", "")), _hex(win.get("ForegroundNormal", "")),
                          _hex(view.get("BackgroundNormal", "")), _hex(view.get("ForegroundNormal", "")),
                          _hex(btn.get("BackgroundNormal", "")), _hex(sel.get("BackgroundNormal", "")),
                          _hex(sel.get("ForegroundNormal", "")), _hex(view.get("ForegroundLink", ""))]
                if not colors[0]:
                    colors = []
            items.append(self._item(ident, name, path, ident == current or path.name == current, preview=preview, colors=colors))
        if not any(i["id"] == "default" for i in items):         # "Breeze" is the built-in default style
            default_dir = next((d / "default" for d in self._dirs("plasma/desktoptheme") if (d / "default").is_dir()), self.env.config_dir)
            items.append(self._item("default", t("style_breeze"), default_dir, current == "default", removable=False, source="system"))
        if items and not any(i["current"] for i in items):
            for key in ("default", "breeze"):               # the unset Plasma style is the default one
                hit = next((i for i in items if i["id"] == key or Path(i["path"]).name == key), None)
                if hit:
                    hit["current"] = True
                    break
        return items

    def _list_decorations(self) -> list[dict]:
        group = self.env.read_config("kwinrc").get("org.kde.kdecoration2", {})
        library, theme = group.get("library", "") or "", group.get("theme", "") or ""
        reader = self.env.find_tool("kreadconfig6")
        if reader:                                       # what KConfig itself answers (user file, system defaults, defaults in code)
            for key in ("library", "theme"):
                rc, out, _ = self.env.run([reader, "--file", "kwinrc", "--group", "org.kde.kdecoration2", "--key", key], timeout=10)
                if rc == 0 and out.strip():
                    if key == "library":
                        library = out.strip()
                    else:
                        theme = out.strip()
        library = library or "org.kde.breeze"
        norm = lambda text: re.sub(r"[^a-z0-9]", "", text.lower())
        items: list[dict] = []
        seen: set[str] = set()
        # Aurorae themes (SVG or QML) and KWin decoration packages
        for sub in ("aurorae/themes", "kwin/decorations"):
            for root in self._dirs(sub):
                try:
                    entries = sorted(root.iterdir())
                except OSError:
                    continue
                for entry in entries:
                    if not entry.is_dir():
                        continue
                    if (entry / "contents" / "ui" / "main.qml").is_file() or (entry / "main.qml").is_file():
                        kind = "qml"
                    elif any((entry / n).is_file() for n in ("decoration.svg", "decoration.svgz")):
                        kind = "svg"
                    else:
                        continue                          # neither kind: not offered
                    ident, name = _meta(entry)
                    key = f"__aurorae__{kind}__{entry.name}"
                    if key in seen:
                        continue
                    seen.add(key)
                    preview = self.find_preview(entry, ("contents/screenshot.png", "screenshot.png", "contents/preview.png", "preview.png",
                                "contents/previews/preview.png"))
                    tail = theme.split("__")[-1] if theme.startswith("__aurorae__") else theme
                    is_current = "aurorae" in library.lower() and bool(norm(tail)) and norm(tail) in (norm(entry.name), norm(ident), norm(name))
                    items.append(self._item(key, name, entry, is_current, library="org.kde.kwin.aurorae", preview=preview))
        # compiled KWin decoration plugins (Breeze...). The Aurorae engines themselves are not decorations.
        for pattern in ("/usr/lib/*/qt6/plugins/org.kde.kdecoration3/*.so", "/usr/lib/qt6/plugins/org.kde.kdecoration3/*.so",
                        "/usr/lib64/qt6/plugins/org.kde.kdecoration3/*.so", "/usr/lib/*/qt6/plugins/org.kde.kdecoration2/*.so"):
            for lib in sorted(glob.glob(pattern)):
                lib_id = Path(lib).stem
                if "aurorae" in lib_id.lower():
                    continue
                label = _pretty(lib_id.split(".")[-1])
                theme_name = label if lib_id == "org.kde.breeze" else ""
                key = f"plugin:{lib_id}"
                if key in seen:
                    continue
                seen.add(key)
                items.append(self._item(key, label, self.env.config_dir, library == lib_id, removable=False,
                                        source="system", library=lib_id, theme=theme_name))
        if items and not any(i["current"] for i in items) and library != "org.kde.kwin.aurorae":
            hit = next((i for i in items if i.get("library", "").lower() == library.lower()), None)
            if hit:
                hit["current"] = True
        return items

    def _list_sounds(self) -> list[dict]:
        current = self._kdeglobals("Sounds", "Theme", "") or "ocean"
        items, seen = [], set()
        for root in self._dirs("sounds"):
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                index = entry / "index.theme"
                if entry.is_dir() and index.is_file() and entry.name not in seen:
                    seen.add(entry.name)
                    name = read_ini(index).get("Sound Theme", {}).get("Name", entry.name)
                    items.append(self._item(entry.name, name, entry, entry.name == current, sample=self._sound_sample(entry),
                                            samples=self._sound_samples(entry),
                                            description=read_ini(index).get("Sound Theme", {}).get("Comment", "")))
        return items

    SOUND_SAMPLES = ("message-new-instant", "message", "bell", "dialog-information", "desktop-login", "service-login",
                     "dialog-warning", "complete")

    @staticmethod
    def _sound_sample(theme: Path) -> str:
        """One sound file of the theme, to listen to it before choosing."""
        try:
            folders = [d for d in sorted(theme.iterdir()) if d.is_dir()]
        except OSError:
            return ""
        for name in Look.SOUND_SAMPLES:
            for folder in folders:
                for ext in ("oga", "ogg", "wav", "mp3", "flac"):
                    candidate = folder / f"{name}.{ext}"
                    if candidate.is_file():
                        return str(candidate)
        for folder in folders:
            for ext in ("oga", "ogg", "wav"):
                found = sorted(folder.glob(f"*.{ext}"))
                if found:
                    return str(found[0])
        return ""

    # notification, alert, e-mail, battery and USB: the five sounds System Settings lets you try
    SOUND_PREVIEW = ("message-new-instant", "dialog-warning", "message-new-email", "battery-low", "device-added")

    @staticmethod
    def _sound_samples(theme: Path) -> list[str]:
        out = []
        for name in Look.SOUND_PREVIEW:
            hit = ""
            for ext in ("oga", "ogg", "wav", "mp3", "flac"):
                found = sorted(theme.glob(f"*/{name}.{ext}")) or sorted(theme.glob(f"{name}.{ext}"))
                if found:
                    hit = str(found[0])
                    break
            out.append(hit)
        return out

    def store_module(self) -> bool:
        """The KDE store as a QML module (what System Settings itself uses)."""
        return any(glob.glob(p) for p in ("/usr/lib/*/qt6/qml/org/kde/newstuff", "/usr/lib/qt6/qml/org/kde/newstuff",
                                          "/usr/lib64/qt6/qml/org/kde/newstuff"))

    def knsrc_for(self, kind: str) -> str:
        return self._knsrc(kind) or ""

    def play_sample(self, path: str) -> tuple[bool, str]:
        import subprocess
        sample = Path(path)
        if not sample.is_file() or sample.suffix.lower() not in (".oga", ".ogg", ".wav", ".mp3", ".flac"):
            return False, t("sound_no_sample")
        for tool, args in (("pw-play", []), ("paplay", []), ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
                           ("play", ["-q"]), ("canberra-gtk-play", ["-f"])):
            found = self.env.find_tool(tool)
            if found:
                try:
                    subprocess.Popen([found, *args, str(sample)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
                    return True, ""
                except OSError:
                    continue
        return False, t("sound_no_player")

    def _icon_roots(self) -> list[Path]:
        return [self.env.home / ".icons"] + self._dirs("icons")

    def _cursor_roots(self) -> list[Path]:
        """Where libXcursor and System Settings look for cursor themes."""
        roots = self._icon_roots() + [Path("/usr/share/pixmaps"), Path("/usr/X11R6/lib/X11/icons")]
        extra = os.environ.get("XCURSOR_PATH", "")
        for raw in extra.split(":"):
            if raw:
                roots.append(Path(os.path.expanduser(raw)))
        unique: list[Path] = []
        for root in roots:
            if root not in unique:
                unique.append(root)
        return unique

    @staticmethod
    def _has_cursors(theme: Path) -> bool:
        try:
            return (theme / "cursors").is_dir() and any(True for _ in (theme / "cursors").iterdir())
        except OSError:
            return False

    def _list_icons(self) -> list[dict]:
        current = self.ap.current_icons() or "breeze"          # unset: Plasma's default icon theme
        items, seen = [], set()
        for root in self._icon_roots():
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                index = entry / "index.theme"
                if not entry.is_dir() or not index.is_file() or entry.name in seen:
                    continue
                data = read_ini(index).get("Icon Theme", {})
                if data.get("Hidden", "").lower() == "true" or not data.get("Directories"):
                    continue                                    # cursor-only or hidden theme
                seen.add(entry.name)
                items.append(self._item(entry.name, data.get("Name", entry.name), entry,
                                        entry.name.lower() == current.lower(),
                                        icons=self.icon_previews(entry.name)))
        return items

    # the same six icons System Settings shows, in the same order
    ICON_SAMPLES = (("applications-multimedia", "video-x-generic"), ("folder",), ("text-x-generic", "mail-attachment"),
                    ("user-trash", "edit-delete"), ("help-browser", "help-contents", "system-help"),
                    ("preferences-system", "systemsettings", "configure"))

    def _theme_dir(self, name: str) -> Optional[Path]:
        for root in self._icon_roots():
            if (root / name / "index.theme").is_file():
                return root / name
        return None

    def icon_previews(self, theme: str, limit: int = 6) -> list[str]:
        """A few real icon files of the theme (looking through the themes it inherits from)."""
        chain, queue = [], [theme]
        while queue and len(chain) < 4:
            name = queue.pop(0)
            directory = self._theme_dir(name)
            if directory is None or directory in chain:
                continue
            chain.append(directory)
            inherits = read_ini(directory / "index.theme").get("Icon Theme", {}).get("Inherits", "")
            queue += [p.strip() for p in inherits.split(",") if p.strip() and p.strip().lower() != "hicolor"]
        found: list[str] = []
        for names in self.ICON_SAMPLES:
            hit = ""
            for directory in chain:
                hit = self._find_icon(directory, names)
                if hit:
                    break
            if hit:
                found.append(hit)
            if len(found) >= limit:
                break
        return found

    @staticmethod
    def _find_icon(directory: Path, names: tuple[str, ...]) -> str:
        try:
            level1 = [d for d in directory.iterdir() if d.is_dir()]
        except OSError:
            return ""
        def rank(d: Path) -> int:
            n = d.name
            return 0 if n == "scalable" else 1 if n.startswith(("48", "64", "32")) else 2 if n in ("places", "apps") else 3
        for d1 in sorted(level1, key=rank):
            try:
                level2 = [d for d in d1.iterdir() if d.is_dir()]
            except OSError:
                continue
            for d2 in sorted(level2, key=lambda d: (0 if d.name in ("places", "apps", "48", "64", "scalable") else 1, d.name)):
                for name in names:
                    for ext in ("svg", "png", "svgz"):
                        candidate = d2 / f"{name}.{ext}"
                        if candidate.is_file():
                            return str(candidate.resolve())
        return ""

    def _list_cursors(self) -> list[dict]:
        current = self.env.read_config("kcminputrc").get("Mouse", {}).get("cursorTheme", "") or "breeze_cursors"
        items, seen = [], set()
        # Every cursor theme System Settings shows (Cursor Brown, Cursor Cyan, Lavanda Cursor of Mainuan Welcome
        # included): a folder with cursors in any of the cursor search paths. A missing parent theme only means
        # that some pointers fall back to the default ones, so such themes are listed too.
        for root in self._cursor_roots():
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if entry.name in seen or not entry.is_dir() or not self._has_cursors(entry):
                    continue
                data = read_ini(entry / "index.theme").get("Icon Theme", {}) if (entry / "index.theme").is_file() else {}
                if data.get("Hidden", "").lower() == "true":
                    continue
                seen.add(entry.name)
                items.append(self._item(entry.name, data.get("Name", entry.name), entry, entry.name == current,
                                        preview=self._cursor_preview(entry.name)))
        return items

    def _cursor_chain(self, theme: str) -> list[Path]:
        chain, queue = [], [theme]
        while queue and len(chain) < 5:
            name = queue.pop(0)
            directory = next((r / name for r in self._cursor_roots() if (r / name).is_dir()), None)
            if directory is None or directory in chain:
                continue
            chain.append(directory)
            inherits = read_ini(directory / "index.theme").get("Icon Theme", {}).get("Inherits", "")
            queue += [p.strip() for p in inherits.split(",") if p.strip() and p.strip().lower() not in ("hicolor", "default")]
        return chain

    def _cursor_preview(self, theme: str) -> str:
        try:
            return previews.cursor_preview(self._cursor_chain(theme), self.env.home / ".cache" / "mainuan-aparencia" / "cursors")
        except (OSError, ValueError):
            return ""

    def gtk_current(self) -> str:
        for rel in ("gtk-3.0/settings.ini", "gtk-4.0/settings.ini"):
            name = read_ini(self.env.config_dir / rel).get("Settings", {}).get("gtk-theme-name", "")
            if name:
                return name
        return ""

    def _gtk_colors(self, theme: Path) -> list[str]:
        """Colours read from the stylesheets of a GTK theme (as Soplos draws its small window)."""
        wanted = {"window_bg_color": 0, "theme_bg_color": 0, "window_fg_color": 1, "theme_fg_color": 1,
                  "view_bg_color": 2, "base_color": 2, "view_fg_color": 3, "text_color": 3,
                  "accent_bg_color": 5, "theme_selected_bg_color": 5, "selected_bg_color": 5, "accent_color": 5}
        slots: list[str] = ["", "", "", "", "", ""]
        for rel in ("gtk-4.0/colors.css", "gtk-3.0/colors.css", "gtk-4.0/gtk.css", "gtk-3.0/gtk.css"):
            try:
                text = (theme / rel).read_text(encoding="utf-8", errors="ignore")[:400000]
            except OSError:
                continue
            for name, color in re.findall(r"@define-color\s+([\w\-]+)\s+(#[0-9a-fA-F]{6})\b", text):
                slot = wanted.get(name)
                if slot is not None and not slots[slot]:
                    slots[slot] = color.lower()
        return slots if any(slots) else []

    def _list_gtk(self) -> list[dict]:
        current = self.gtk_current()
        items, seen = [], set()
        for root in [self.env.home / ".themes"] + self._dirs("themes"):
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir() or entry.name in seen:
                    continue
                css = [entry / d / n for d in ("gtk-3.0", "gtk-4.0") for n in ("gtk.css", "gtk-dark.css")]
                if not any(c.is_file() for c in css):
                    continue                              # key-binding-only themes (Default, Emacs) are not offered
                seen.add(entry.name)
                preview = self.find_preview(entry, ("gtk-3.0/thumbnail.png", "gtk-4.0/thumbnail.png", "thumbnail.png"))
                colors = self._gtk_colors(entry)
                if not colors:
                    colors = {"adwaita": ["#fafafa", "#2e3436", "#ffffff", "#000000", "", "#3584e4"],
                              "adwaita-dark": ["#353535", "#eeeeec", "#2d2d2d", "#ffffff", "", "#15539e"]
                              }.get(entry.name.lower(), [])
                items.append(self._item(entry.name, entry.name, entry, entry.name == current,
                                        preview="" if colors else preview, colors=colors))
        return items

    def _list_tabbox(self) -> list[dict]:
        current = self.env.read_config("kwinrc").get("TabBox", {}).get("LayoutName", "thumbnails")
        items = []
        for path, ident, name in self._scan_packages("kwin/tabbox"):
            items.append(self._item(ident, name, path, ident == current))
        return items

    # ------------------------------------------------------------------ applying
    def apply(self, kind: str, ident: str, options: Optional[dict] = None) -> tuple[bool, str]:
        item = next((i for i in self.list_kind(kind) if i["id"] == ident), None)
        if item is None:
            return False, t("look_not_found")
        method = getattr(self, f"_apply_{kind}", None)
        if method is None:
            return False, t("look_not_found")
        ok, detail = method(item, options or {})
        if not ok:
            return False, t("look_failed", name=item["name"]) + (f" {detail}" if detail else "")
        return True, t("look_applied", name=item["name"]) + (detail or "")

    def _tool(self, name: str, *args: str, timeout: float = 60) -> tuple[bool, str]:
        path = self.env.find_tool(name)
        if path is None:
            return False, t("tool_missing", tool=name)
        rc, out, err = self.env.run([path, *args], timeout=timeout)
        return rc == 0, _detail(err, out)

    def _apply_globaltheme(self, item: dict, options: dict) -> tuple[bool, str]:
        appearance = options.get("appearance", True)
        layout = options.get("layout", False)
        if not appearance and not layout:
            return False, t("nothing_to_apply")
        args = ["-a", item["id"]] + (["--resetLayout"] if layout else [])
        ok, detail = self._tool("plasma-apply-lookandfeel", *args, timeout=120)
        return ok, detail

    def _apply_colors(self, item: dict, options: dict) -> tuple[bool, str]:
        failure = self.ap._apply_scheme(item["id"])
        return failure is None, failure or ""

    def _apply_plasmastyle(self, item: dict, options: dict) -> tuple[bool, str]:
        return self._tool("plasma-apply-desktoptheme", item["id"])

    def _apply_appstyle(self, item: dict, options: dict) -> tuple[bool, str]:
        try:
            merge_ini(self.env.config_dir / "kdeglobals", {"KDE": {"widgetStyle": item["id"]}})
        except OSError as exc:
            return False, str(exc.strerror or exc)
        self._notify(2)           # StyleChanged: open programs are told, as System Settings does
        return True, ""

    def _apply_decorations(self, item: dict, options: dict) -> tuple[bool, str]:
        group: dict = {}
        if item["id"].startswith("plugin:"):
            group = {"library": item["library"], "theme": item.get("theme") or None}
        else:
            group = {"library": "org.kde.kwin.aurorae", "theme": item["id"]}
        try:
            merge_ini(self.env.config_dir / "kwinrc", {"org.kde.kdecoration2": group})
        except OSError as exc:
            return False, str(exc.strerror or exc)
        self.kwin_reconfigure()
        return True, ""

    def _apply_sounds(self, item: dict, options: dict) -> tuple[bool, str]:
        try:
            merge_ini(self.env.config_dir / "kdeglobals", {"Sounds": {"Theme": item["id"]}})
        except OSError as exc:
            return False, str(exc.strerror or exc)
        return True, ""

    def _apply_icons(self, item: dict, options: dict) -> tuple[bool, str]:
        if not self.ap._apply_icons(item["id"]):
            return False, t("icons_unconfirmed", name=item["name"])
        try:
            (self.env.home / ".cache" / "icon-cache.kcache").unlink()
        except OSError:
            pass
        dbus = self.env.find_tool("dbus-send")
        if dbus:                                    # the six icon groups, as System Settings announces them
            for group in range(6):
                self.env.run([dbus, "--session", "--type=signal", "/KIconLoader",
                              "org.kde.KIconLoader.iconChanged", f"int32:{group}"], timeout=10)
        return True, ""

    def _apply_cursors(self, item: dict, options: dict) -> tuple[bool, str]:
        return self._tool("plasma-apply-cursortheme", item["id"])

    def _apply_gtk(self, item: dict, options: dict) -> tuple[bool, str]:
        dbus = self.env.find_tool("dbus-send")
        if dbus:
            rc, _, _ = self.env.run([dbus, "--session", "--print-reply", "--dest=org.kde.GtkConfig", "/GtkConfig",
                                     "org.kde.GtkConfig.setGtkTheme", f"string:{item['id']}"], timeout=15)
            if rc == 0:
                return True, ""
        # kde-gtk-config does not answer: write the GTK 3 and GTK 4 settings ourselves.
        try:
            for rel in ("gtk-3.0/settings.ini", "gtk-4.0/settings.ini"):
                merge_ini(self.env.config_dir / rel, {"Settings": {"gtk-theme-name": item["id"]}})
        except OSError as exc:
            return False, str(exc.strerror or exc)
        return True, ""

    def _apply_splash(self, item: dict, options: dict) -> tuple[bool, str]:
        group = ({"Theme": "None", "Engine": "none"} if item.get("none")
                 else {"Theme": item["id"], "Engine": "KSplashQML"})
        try:
            merge_ini(self.env.config_dir / "ksplashrc", {"KSplash": group})
        except OSError as exc:
            return False, str(exc.strerror or exc)
        return True, ""

    def _apply_tabbox(self, item: dict, options: dict) -> tuple[bool, str]:
        try:
            merge_ini(self.env.config_dir / "kwinrc", {"TabBox": {"LayoutName": item["id"]}})
        except OSError as exc:
            return False, str(exc.strerror or exc)
        self.kwin_reconfigure()
        return True, ""

    # ------------------------------------------------------------------ remove
    def remove(self, kind: str, ident: str) -> tuple[bool, str]:
        item = next((i for i in self.list_kind(kind) if i["id"] == ident), None)
        if item is None:
            return False, t("look_not_found")
        if item["current"]:
            return False, t("remove_in_use")
        path = Path(item["path"])
        roots = [self.env.user_data, self.env.home / ".icons", self.env.home / ".themes"]
        try:
            real = path.resolve()
            inside = any(real != r.resolve() and r.resolve() in real.parents for r in roots)
        except OSError:
            inside = False
        if not item["removable"] or not inside or ident == "hicolor":
            return False, t("remove_system")
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            return False, t("remove_failed", reason=exc.strerror or exc)
        return True, t("look_removed", name=item["name"])

    # ------------------------------------------------------------------ install from file
    @staticmethod
    def _is_archive(path: Path) -> bool:
        return path.name.lower().endswith(ARCHIVE_SUFFIXES)

    def install_file(self, kind: str, source: str) -> tuple[bool, str]:
        src = Path(source)
        if not src.is_file():
            return False, t("add_not_found", name=src.name)
        dest_root = self._user_root(kind)
        if dest_root is None:
            return False, t("install_no_store")
        try:
            dest_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return False, t("install_failed", reason=exc.strerror or exc)
        if kind == "colors" and src.suffix.lower() == ".colors":
            try:
                shutil.copyfile(src, dest_root / src.name)
            except OSError as exc:
                return False, t("install_failed", reason=exc.strerror or exc)
            return True, t("look_installed", name=src.stem)
        if not self._is_archive(src):
            return False, t("install_bad_file")
        tmp = Path(tempfile.mkdtemp(prefix="mainuan-install-"))
        try:
            err = self._extract(src, tmp)
            if err:
                return False, err
            return self._place(kind, src, tmp, dest_root)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @staticmethod
    def _safe_member(name: str, root: Path) -> Optional[Path]:
        target = (root / name).resolve()
        return target if root.resolve() in (target, *target.parents) and not os.path.isabs(name) else None

    def _extract(self, src: Path, dest: Path) -> Optional[str]:
        total = count = 0
        try:
            if zipfile.is_zipfile(src):
                with zipfile.ZipFile(src) as zf:
                    for info in zf.infolist():
                        count += 1
                        total += info.file_size
                        target = self._safe_member(info.filename, dest)
                        if target is None or count > MAX_ARCHIVE_FILES or total > MAX_ARCHIVE_BYTES:
                            return t("install_unsafe")
                        if info.is_dir():
                            target.mkdir(parents=True, exist_ok=True)
                        else:
                            target.parent.mkdir(parents=True, exist_ok=True)
                            with zf.open(info) as r, open(target, "wb") as w:
                                shutil.copyfileobj(r, w)
                return None
            with tarfile.open(src) as tf:
                for member in tf:
                    count += 1
                    total += max(member.size, 0)
                    target = self._safe_member(member.name, dest)
                    if target is None or count > MAX_ARCHIVE_FILES or total > MAX_ARCHIVE_BYTES:
                        return t("install_unsafe")
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                    elif member.isfile():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        extracted = tf.extractfile(member)
                        if extracted is not None:
                            with extracted as r, open(target, "wb") as w:
                                shutil.copyfileobj(r, w)
                    elif member.issym():
                        link = self._safe_member(os.path.join(os.path.dirname(member.name), member.linkname), dest)
                        if link is None:
                            return t("install_unsafe")
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if not target.exists():
                            os.symlink(member.linkname, target)
                    # hard links, devices and fifos are ignored
            return None
        except (tarfile.TarError, zipfile.BadZipFile, OSError, EOFError) as exc:
            return t("install_unpack_failed") + f" ({exc})"

    def _place(self, kind: str, src: Path, tmp: Path, dest_root: Path) -> tuple[bool, str]:
        entries = [e for e in tmp.iterdir() if not e.name.startswith(".")]
        if not entries:
            return False, t("install_bad_file")
        if kind == "colors":
            files = list(tmp.rglob("*.colors"))
            if not files:
                return False, t("install_bad_file")
            for f in files:
                shutil.copyfile(f, dest_root / f.name)
            return True, t("look_installed", name=files[0].stem)
        # one folder inside: that is the theme; several folders: each is a theme; files at the root: the
        # archive itself is the package (named after its id or after the file).
        folders = [e for e in entries if e.is_dir()]
        root_is_package = any((tmp / n).exists() for n in ("metadata.json", "metadata.desktop", "index.theme")) or not folders
        if root_is_package:
            ident, _ = _meta(tmp)
            base = ident if ident != tmp.name else re.sub(r"\.(tar\.\w+|tgz|txz|tbz2?|tar|zip|plasmoid|kwinscript|kwinoutline|wgt)$", "",
                                                         src.name, flags=re.I)
            packages = [(base, tmp)]
        else:
            packages = [(f.name, f) for f in folders]
        names: list[str] = []
        try:
            for folder_name, folder in packages:
                name = re.sub(r"[^\w.\- ]", "_", folder_name) or "theme"
                target = dest_root / name
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(folder, target, symlinks=True)
                names.append(name)
        except OSError as exc:
            return False, t("install_failed", reason=exc.strerror or exc)
        if kind in ("icons", "cursors"):
            try:
                (self.env.home / ".cache" / "icon-cache.kcache").unlink()
            except OSError:
                pass
        return True, t("look_installed", name=", ".join(names))

    # ------------------------------------------------------------------ KDE store
    def _knsrc(self, kind: str) -> Optional[str]:
        """Name of the .knsrc of a kind (the first one that exists when several names are known)."""
        names = KNSRC.get(kind)
        if not names:
            return None
        if isinstance(names, str):
            return names
        dirs = [Path("/usr/share/knsrcfiles"), Path("/usr/local/share/knsrcfiles")] + [d / "knsrcfiles" for d in self.env.data_dirs] \
            + [d / "knsrcfiles" for d in self.env.system_config_dirs]
        for name in names:
            if any((d / name).is_file() for d in dirs):
                return name
        return None

    def store_tool(self) -> Optional[str]:
        return self.env.find_tool("knewstuff-dialog6") or self.env.find_tool("knewstuff-dialog")

    def start_store(self, kind: str):
        """Start the KDE store window for a kind without waiting for it: (True, process, log file) or
        (False, message, None)."""
        import subprocess
        rc_name = self._knsrc(kind)
        if not rc_name:
            return False, t("install_no_store"), None
        tool = self.store_tool()
        if tool is None:
            return False, t("install_no_knewstuff"), None
        for folder in [Path("/usr/share/knsrcfiles"), Path("/usr/local/share/knsrcfiles")] + [d / "knsrcfiles" for d in self.env.data_dirs]:
            if (folder / rc_name).is_file():                     # the full path works whatever the tool searches
                rc_name = str(folder / rc_name)
                break
        child_env = dict(os.environ)
        for name in ("QT_QUICK_CONTROLS_STYLE", "QT_QUICK_CONTROLS_CONF"):     # chosen for this program, not for the store
            child_env.pop(name, None)
        log = self.env.home / ".cache" / "mainuan-aparencia" / "store.log"
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "wb") as handle:
                proc = subprocess.Popen([tool, rc_name], stdin=subprocess.DEVNULL, stdout=handle, stderr=handle,
                                        env=child_env, start_new_session=True)
        except OSError as exc:
            return False, t("install_failed", reason=getattr(exc, "strerror", None) or exc), None
        return True, proc, str(log)

    @staticmethod
    def find_preview(path: Path, known: tuple = ()) -> str:
        """The picture System Settings shows for a theme: the known places first, then any preview or
        screenshot picture inside the theme (up to three levels deep)."""
        for rel in known:
            if (path / rel).is_file():
                return str(path / rel)
        exts = (".png", ".jpg", ".jpeg", ".webp", ".svg")
        best: list[tuple[int, str]] = []
        try:
            for depth in range(1, 4):
                pattern = "/".join(["*"] * depth)
                for f in path.glob(pattern):
                    name = f.name.lower()
                    if f.suffix.lower() in exts and f.is_file() and name.startswith(("preview", "screenshot", "fullscreenpreview", "splash")):
                        best.append((depth * 10 + (0 if name.startswith(("preview", "screenshot")) else 5), str(f)))
                if best:
                    break
        except OSError:
            return ""
        return min(best)[1] if best else ""

"""Application launchers ("Lançador de aplicações"): the Plasma widgets of the "Application Launchers"
category, which one the panels use now, and replacing it in place. Pure Python (no Qt), testable with
a fake command runner.

The panel change is a Plasma desktop script (layouts/launcher.js) sent to plasmashell over D-Bus, the
same way the desktop layouts are applied. "Install from file" uses kpackagetool6, as Plasma does, and
"Get new..." opens the KDE store on the "Plasma 6 Menus" category (mainuan-launchers.knsrc).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from .core import PLASMA_NAME, Env, _detail, read_ini
from .i18n import t

LAUNCHER_CATEGORY = "Application Launchers"
LAUNCHER_PROVIDES = "org.kde.plasma.launchermenu"
STORE_KNSRC = "mainuan-launchers.knsrc"
STORE_PROVIDER = "api.kde-look.org"

# Plasma's own launchers: always offered (some systems ship them without a package folder).
BUILTIN = {
    "org.kde.plasma.kickoff": ("launcher_kickoff", "start-here-kde"),
    "org.kde.plasma.kicker": ("launcher_kicker", "start-here-kde"),
    "org.kde.plasma.kickerdash": ("launcher_kickerdash", "start-here-kde"),
}
# Launchers that come with Mainuan Aparência. The package keeps them in its own folder
# (/usr/share/mainuan-aparencia/plasmoids), never in /usr/share/plasma/plasmoids, where another package
# may ship the same launcher; the one the user picks is installed in the user's account at that moment.
# and the one that is only in the KDE store (offered with a button that opens its store page).
SHIPPED = ("org.fenestra.menu11", "DeepinMenu.Classic", "TahoeLauncher", "p-connor.plasma-drawer",
           "menu.11.next", "Windows7StartMenu4KDE", "Start.Next.Menu")
STORE_ONLY = {
    "Orbit.Start.Menu": {"name": "Orbit Menu", "author": "zayronXIO", "store": "2228598", "license": "AGPL-3.0"},
}
# Projects whose own name is a code name: the name the KDE store shows them with.
DISPLAY_NAMES = {"Windows7StartMenu4KDE": "Windows 7 Start Menu for KDE"}
APPLY_ATTEMPTS = 6          # plasmashell builds the new widget asynchronously: look again before giving up


def _plugin_meta(directory: Path) -> Optional[dict]:
    """Fields of a Plasma/Applet package, or None when it is not one."""
    from . import i18n as _i18n
    code = _i18n.language().replace("-", "_")
    langs = [code, code.split("_")[0]]
    data: dict = {}
    try:
        raw = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        plugin = raw.get("KPlugin", {}) if isinstance(raw, dict) else {}
        provides = raw.get("X-Plasma-Provides", []) if isinstance(raw, dict) else []
        if isinstance(provides, str):
            provides = [p for p in provides.split(",") if p]
        authors = plugin.get("Authors", [])
        data = {
            "id": plugin.get("Id") or directory.name,
            "name": next((plugin[f"Name[{l}]"] for l in langs if plugin.get(f"Name[{l}]")), plugin.get("Name", "")),
            "description": next((plugin[f"Description[{l}]"] for l in langs if plugin.get(f"Description[{l}]")),
                                plugin.get("Description", "")),
            "icon": plugin.get("Icon", ""), "category": plugin.get("Category", ""),
            "version": str(plugin.get("Version", "") or ""), "license": plugin.get("License", ""),
            "author": ", ".join(a.get("Name", "") for a in authors if isinstance(a, dict) and a.get("Name")),
            "provides": provides,
        }
    except (OSError, ValueError, AttributeError):
        entry = read_ini(directory / "metadata.desktop").get("Desktop Entry", {})
        if not entry:
            return None
        data = {
            "id": entry.get("X-KDE-PluginInfo-Name") or directory.name,
            "name": next((entry[f"Name[{l}]"] for l in langs if entry.get(f"Name[{l}]")), entry.get("Name", "")),
            "description": next((entry[f"Comment[{l}]"] for l in langs if entry.get(f"Comment[{l}]")), entry.get("Comment", "")),
            "icon": entry.get("Icon", ""), "category": entry.get("X-KDE-PluginInfo-Category", ""),
            "version": entry.get("X-KDE-PluginInfo-Version", ""), "license": entry.get("X-KDE-PluginInfo-License", ""),
            "author": entry.get("X-KDE-PluginInfo-Author", ""),
            "provides": [p for p in entry.get("X-Plasma-Provides", "").split(",") if p],
        }
    data["name"] = data["name"] or data["id"]
    return data


def is_launcher(meta: dict) -> bool:
    return meta.get("category") == LAUNCHER_CATEGORY or LAUNCHER_PROVIDES in (meta.get("provides") or [])


class Launchers:
    def __init__(self, env: Optional[Env] = None):
        self.env = env or Env()
        self.apply_delay = 1.0

    # ------------------------------------------------------------------ listing
    def roots(self) -> list[Path]:
        return [base / "plasma" / "plasmoids" for base in self.env.data_dirs]

    def installed(self) -> dict[str, dict]:
        """Installed launchers by id (the user's copy wins over the system one, as in Plasma)."""
        found: dict[str, dict] = {}
        user_root = self.env.user_data / "plasma" / "plasmoids"
        for root in self.roots():
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir():
                    continue
                meta = _plugin_meta(entry)
                if meta is None or not is_launcher(meta) or meta["id"] in found:
                    continue
                meta["path"] = str(entry)
                meta["source"] = "user" if root == user_root else "system"
                found[meta["id"]] = meta
        return found

    def bundled(self) -> dict[str, dict]:
        """Launchers shipped with this program (not installed in Plasma until one is chosen)."""
        found: dict[str, dict] = {}
        try:
            entries = sorted((self.env.share / "plasmoids").iterdir())
        except OSError:
            return found
        for entry in entries:
            meta = _plugin_meta(entry) if entry.is_dir() else None
            if meta is not None and is_launcher(meta):
                meta.update(path=str(entry), source="bundled")
                found[meta["id"]] = meta
        return found

    def _install_package(self, folder: Path, ident: str) -> Optional[str]:
        """Install a launcher package folder in the user's account; None when it worked, else the reason."""
        exists = (self.env.user_data / "plasma" / "plasmoids" / ident).exists()
        tool = self.env.find_tool("kpackagetool6")
        if tool:
            rc, out, err = self.env.run([tool, "-t", "Plasma/Applet", "-u" if exists else "-i", str(folder)], timeout=120)
            if rc == 0:
                return None
        target = self.env.user_data / "plasma" / "plasmoids" / ident     # no kpackagetool6: copy it as it does
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(folder, target, symlinks=False)
        except OSError as exc:
            return str(exc.strerror or exc)
        return None

    def _preview(self, ident: str, path: str) -> str:
        shipped = self.env.share / "launchers" / f"{ident}.jpg"
        if shipped.is_file():
            return str(shipped)
        if path:
            folder = Path(path)
            for rel in ("contents/images/preview.png", "contents/images/preview.jpg", "contents/screenshot.png",
                        "preview.png", "screenshot.png"):
                if (folder / rel).is_file():
                    return str(folder / rel)
        return ""

    def list(self, current: Optional[str] = None) -> list[dict]:
        if current is None:
            current = self.current()
        installed = self.installed()
        items: list[dict] = []
        for ident, (key, icon) in BUILTIN.items():
            meta = installed.pop(ident, None) or {"id": ident, "path": "", "source": "system", "description": "",
                                                   "author": "KDE", "version": "", "license": "GPL-2.0-or-later"}
            meta.update(name=t(key), icon=meta.get("icon") or icon, builtin=True)
            items.append(meta)
        for ident, meta in self.bundled().items():
            installed.setdefault(ident, meta)          # one already installed (system or user) wins
        for meta in installed.values():
            meta["name"] = DISPLAY_NAMES.get(meta["id"], meta["name"])
            items.append(meta)
        for ident, info in STORE_ONLY.items():
            if not any(i["id"] == ident for i in items):
                items.append({"id": ident, "name": info["name"], "author": info["author"], "license": info["license"],
                              "description": t("launcher_store_only"), "icon": "get-hot-new-stuff", "path": "",
                              "source": "store", "version": "", "storeId": info["store"]})
        result = []
        for meta in items:
            ident = meta["id"]
            result.append({
                "id": ident, "name": meta.get("name") or ident, "description": meta.get("description", ""),
                "author": meta.get("author", ""), "version": meta.get("version", ""),
                "license": meta.get("license", ""), "icon": meta.get("icon") or "start-here-kde",
                "path": meta.get("path", ""), "preview": self._preview(ident, meta.get("path", "")),
                "installed": meta.get("source") != "store", "storeId": meta.get("storeId", ""),
                "source": meta.get("source", "system"), "builtin": bool(meta.get("builtin")),
                "shipped": ident in SHIPPED, "current": ident == current,
                "removable": meta.get("source") == "user" and ident != current,
            })
        # Plasma's own first, then A-Z; the one in use is marked in place (System Settings style)
        result.sort(key=lambda i: (not i["builtin"], not i["installed"], i["name"].lower()))
        return result

    # ------------------------------------------------------------------ Plasma
    def _dbus(self, args: list[str], timeout: float = 60.0) -> tuple[int, str, str]:
        tool = self.env.find_tool("dbus-send")
        if tool is None:
            return 127, "", "dbus-send"
        return self.env.run([tool, "--session", "--print-reply", *args], timeout=timeout)

    def _script(self, call: str) -> str:
        body = (self.env.share / "layouts" / "launcher.js").read_text(encoding="utf-8")
        types = sorted(set(self.installed()) | set(BUILTIN))
        return "var launcherTypes = " + json.dumps(types) + ";\n" + body + "\n" + call + "\n"

    def evaluate(self, call: str, timeout: float = 60.0) -> tuple[bool, str]:
        try:
            script = self._script(call)
        except OSError:
            return False, t("layout_scripts_failed")
        rc, out, err = self._dbus(["--dest=" + PLASMA_NAME, "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript",
                                   "string:" + script], timeout=timeout)
        if rc != 0:
            return False, err.strip() or t("plasma_no_answer")
        return True, out

    @staticmethod
    def _json(text: str, key: str) -> Optional[dict]:
        for match in re.finditer(r"\{[^{}]*\}", text.replace('\\"', '"')):
            try:
                value = json.loads(match.group(0))
            except ValueError:
                continue
            if isinstance(value, dict) and key in value:
                return value
        return None

    def current(self) -> str:
        """The launcher of the panels now: from plasmashell, or from the panel configuration file when
        Plasma does not answer."""
        ok, out = self.evaluate("describeMainuanLauncher();", timeout=20)
        info = self._json(out, "launcher") if ok else None
        if info is not None:
            return str(info.get("launcher") or "")
        return self._current_from_file()

    def _current_from_file(self) -> str:
        """plasma-org.kde.plasma.desktop-appletsrc: the first applet of a panel containment that is a launcher."""
        types = set(self.installed()) | set(BUILTIN)
        groups = read_ini(self.env.appletsrc)            # sections look like "Containments][2][Applets][5"
        panel_ids = set()
        for name, values in groups.items():
            m = re.fullmatch(r"Containments\]\[(\d+)", name)
            if m and values.get("plugin") == "org.kde.panel":
                panel_ids.add(m.group(1))
        for name, values in groups.items():
            m = re.fullmatch(r"Containments\]\[(\d+)\]\[Applets\]\[(\d+)", name)
            if m and m.group(1) in panel_ids and values.get("plugin") in types:
                return values["plugin"]
        return ""

    # ------------------------------------------------------------------ change
    def apply(self, ident: str) -> tuple[bool, str]:
        item = next((i for i in self.list(current="") if i["id"] == ident), None)
        if item is None:
            return False, t("look_not_found")
        if not item["installed"]:
            return False, t("launcher_not_installed", name=item["name"])
        if item["source"] == "bundled":                # shipped with the app: put it in the user's account first
            reason = self._install_package(Path(item["path"]), ident)
            if reason:
                return False, t("install_failed", reason=reason)
        ok, out = self.evaluate(f"replaceMainuanLauncher({json.dumps(ident)});", timeout=60)
        if not ok:
            return False, t("look_failed", name=item["name"]) + f" {out}"
        info = self._json(out, "ok") or {}
        if info.get("ok") is False:
            code = str(info.get("code", ""))
            return False, t("launcher_no_panel") if code == "no-panel" else t("look_failed", name=item["name"])
        for _ in range(APPLY_ATTEMPTS):              # the new widget is built asynchronously
            if self.current() == ident:
                return True, t("launcher_applied", name=item["name"])
            self.env.sleep(self.apply_delay)
        return False, t("launcher_unconfirmed", name=item["name"])

    def remove(self, ident: str) -> tuple[bool, str]:
        item = next((i for i in self.list() if i["id"] == ident), None)
        if item is None:
            return False, t("look_not_found")
        if item["current"]:
            return False, t("remove_in_use")
        if not item["removable"]:
            return False, t("remove_system")
        tool = self.env.find_tool("kpackagetool6")
        if tool:
            rc, out, err = self.env.run([tool, "-t", "Plasma/Applet", "-r", ident], timeout=60)
            if rc == 0:
                return True, t("look_removed", name=item["name"])
        path = Path(item["path"])
        user_root = (self.env.user_data / "plasma" / "plasmoids").resolve()
        try:
            if path.resolve().parent != user_root:
                return False, t("remove_system")
            shutil.rmtree(path)
        except OSError as exc:
            return False, t("remove_failed", reason=exc.strerror or exc)
        return True, t("look_removed", name=item["name"])

    # ------------------------------------------------------------------ install from file
    def install_file(self, source: str) -> tuple[bool, str]:
        src = Path(source)
        if not src.is_file():
            return False, t("add_not_found", name=src.name)
        from .look import Look
        tmp = Path(tempfile.mkdtemp(prefix="mainuan-launcher-"))
        try:
            err = Look(self.env)._extract(src, tmp)            # the same safe unpacking as the other pages
            if err:
                return False, err
            package = self._find_package(tmp)
            if package is None:
                return False, t("launcher_bad_file")
            meta = _plugin_meta(package)
            if meta is None:
                return False, t("launcher_bad_file")
            if not is_launcher(meta):
                return False, t("launcher_not_launcher", name=meta["name"])
            ident = meta["id"]
            if not re.fullmatch(r"[\w.\-]+", ident):
                return False, t("install_unsafe")
            reason = self._install_package(package, ident)
            if reason:
                return False, t("install_failed", reason=reason)
            return True, t("look_installed", name=meta["name"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @staticmethod
    def _find_package(root: Path) -> Optional[Path]:
        for depth in range(0, 3):
            pattern = "/".join(["*"] * depth) + ("/" if depth else "")
            for name in ("metadata.json", "metadata.desktop"):
                hits = sorted(root.glob(pattern + name))
                if hits:
                    return hits[0].parent
        return None

    # ------------------------------------------------------------------ KDE store
    def knsrc_path(self) -> str:
        for folder in [Path("/usr/share/knsrcfiles"), Path("/usr/local/share/knsrcfiles")] + \
                [d / "knsrcfiles" for d in self.env.data_dirs]:
            if (folder / STORE_KNSRC).is_file():
                return str(folder / STORE_KNSRC)
        return ""

    def store_url(self, store_id: str) -> str:
        return f"kns://{STORE_KNSRC}/{STORE_PROVIDER}/{store_id}" if re.fullmatch(r"\d+", store_id or "") else ""

    def start_store(self, store_id: str = ""):
        """The KDE store on launchers, or on one entry: (True, process, log) or (False, message, None)."""
        rc_path = self.knsrc_path()
        if not rc_path:
            return False, t("install_no_store"), None
        tool = self.env.find_tool("knewstuff-dialog6") or self.env.find_tool("knewstuff-dialog")
        if tool is None:
            return False, t("install_no_knewstuff"), None
        target = self.store_url(store_id) or rc_path
        child_env = dict(os.environ)
        for name in ("QT_QUICK_CONTROLS_STYLE", "QT_QUICK_CONTROLS_CONF"):
            child_env.pop(name, None)
        log = self.env.home / ".cache" / "mainuan-aparencia" / "store.log"
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "wb") as handle:
                proc = subprocess.Popen([tool, target], stdin=subprocess.DEVNULL, stdout=handle, stderr=handle,
                                        env=child_env, start_new_session=True)
        except OSError as exc:
            return False, t("install_failed", reason=getattr(exc, "strerror", None) or exc), None
        return True, proc, str(log)


__all__ = ["Launchers", "is_launcher", "BUILTIN", "SHIPPED", "STORE_ONLY", "_detail"]

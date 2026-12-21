"""Authentication screen (SDDM): list, apply and install themes, as System Settings does.
Changing the theme is a system-wide change, so the write is done by the helper through pkexec."""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import tarfile
import tempfile
from pathlib import Path
from typing import Optional

from .core import Env, _detail, read_ini
from .i18n import t

SDDM_THEMES = Path(os.environ.get("MAINUAN_SDDM_THEMES", "/usr/share/sddm/themes"))
SDDM_BINARY = "/usr/bin/sddm"
HELPER = "/usr/lib/mainuan-aparencia/helper.py"
THEME_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
MAX_THEME_BYTES = 200 * 1024 * 1024


def _conf_files() -> list[Path]:
    """SDDM reads these in this order; the last one that sets a key wins."""
    files: list[Path] = []
    for base in (Path("/usr/lib/sddm/sddm.conf.d"), Path("/etc/sddm.conf.d")):
        try:
            files += sorted(p for p in base.iterdir() if p.suffix == ".conf")
        except OSError:
            pass
    files.append(Path("/etc/sddm.conf"))
    return files


class Sddm:
    def __init__(self, env: Optional[Env] = None, themes_dir: Path = SDDM_THEMES):
        self.env = env or Env()
        self.themes_dir = Path(themes_dir)

    def available(self) -> bool:
        return Path(SDDM_BINARY).exists() or self.themes_dir.is_dir()

    def current(self) -> str:
        value = ""
        for path in _conf_files():
            found = read_ini(path).get("Theme", {}).get("Current", "")
            if found:
                value = found
        if value:
            return value
        for fallback in ("breeze", "maldives", "elarun"):
            if (self.themes_dir / fallback).is_dir():
                return fallback
        return ""

    def _user_dir(self) -> Path:
        return self.env.user_data / "sddm" / "themes"

    def list_themes(self) -> list[dict]:
        current = self.current().lower()
        items, seen = [], set()
        for root, system in ((self.themes_dir, True), (self._user_dir(), False)):
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir() or entry.name in seen or not THEME_NAME.match(entry.name):
                    continue
                meta = read_ini(entry / "metadata.desktop").get("SddmGreeterTheme", {})
                if not meta and not (entry / "Main.qml").is_file():
                    continue
                seen.add(entry.name)
                preview = ""
                for rel in (meta.get("Screenshot", ""), "preview.png", "preview.jpg", "screenshot.png"):
                    if rel and (entry / rel).is_file():
                        preview = str(entry / rel)
                        break
                items.append({"id": entry.name, "name": meta.get("Name", entry.name), "path": str(entry),
                              "current": entry.name.lower() == current and system, "source": "system" if system else "user",
                              "removable": False, "preview": preview, "colors": [], "icons": [], "description": meta.get("Description", ""),
                              "needsInstall": not system})
        items.sort(key=lambda i: (not i["current"], i["name"].lower()))
        return items

    # ------------------------------------------------------------------ privileged steps
    def _run_helper(self, op: dict, ok_key: str) -> tuple[bool, str]:
        pkexec = self.env.find_tool("pkexec")
        if pkexec is None:
            return False, t("tool_missing", tool="pkexec")
        python = shutil.which("python3") or "/usr/bin/python3"
        fd, ops = tempfile.mkstemp(prefix="mainuan-ops-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"ops": [op]}, handle)
            os.chmod(ops, 0o600)
            rc, out, err = self.env.run([pkexec, python, HELPER, "--run-ops", ops], timeout=600)
        finally:
            try:
                os.unlink(ops)
            except OSError:
                pass
        if rc != 0:
            detail = _detail(err, out)
            return False, t("sddm_failed") + (f" {detail}" if detail else "")
        return True, t(ok_key)

    @staticmethod
    def _pack(directory: Path) -> bytes:
        """Plain tar of a theme folder (regular files and folders only); the helper unpacks it as root."""
        buffer = io.BytesIO()
        total = 0
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            for path in sorted(directory.rglob("*")):
                if path.is_symlink():
                    continue
                rel = path.relative_to(directory).as_posix()
                if path.is_dir():
                    info = tarfile.TarInfo(rel)
                    info.type, info.mode = tarfile.DIRTYPE, 0o755
                    tar.addfile(info)
                elif path.is_file():
                    total += path.stat().st_size
                    if total > MAX_THEME_BYTES:
                        raise OSError("too big")
                    info = tar.gettarinfo(str(path), rel)
                    info.uid = info.gid = 0
                    info.uname = info.gname = ""
                    info.mode = 0o644
                    with open(path, "rb") as handle:
                        tar.addfile(info, handle)
        return buffer.getvalue()

    def apply(self, theme_id: str) -> tuple[bool, str]:
        item = next((i for i in self.list_themes() if i["id"] == theme_id), None)
        if item is None or not THEME_NAME.match(theme_id):
            return False, t("look_not_found")
        if item["needsInstall"]:
            ok, message = self._install_dir(Path(item["path"]))
            if not ok:
                return False, message
        return self._run_helper({"op": "set_sddm_theme", "theme": theme_id}, "sddm_applied")

    def _install_dir(self, folder: Path) -> tuple[bool, str]:
        if not THEME_NAME.match(folder.name):
            return False, t("install_bad_file")
        fd, tar_path = tempfile.mkstemp(prefix="mainuan-theme-", suffix=".tar")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(self._pack(folder))
            os.chmod(tar_path, 0o600)
            return self._run_helper({"op": "install_sddm_theme", "name": folder.name, "tar": tar_path}, "look_installed_sddm")
        except OSError as exc:
            return False, t("install_failed", reason=getattr(exc, "strerror", None) or exc)
        finally:
            try:
                os.unlink(tar_path)
            except OSError:
                pass

    def install_file(self, source: str) -> tuple[bool, str]:
        """Install a theme from an archive: unpack it as the user, then let the helper copy the folder."""
        from .look import Look
        src = Path(source)
        if not src.is_file():
            return False, t("add_not_found", name=src.name)
        if not Look._is_archive(src):
            return False, t("install_bad_file")
        tmp = Path(tempfile.mkdtemp(prefix="mainuan-sddm-"))
        try:
            look = Look(self.env)
            err = look._extract(src, tmp)
            if err:
                return False, err
            themes = [p.parent for p in tmp.rglob("metadata.desktop") if (p.parent / "Main.qml").is_file()]
            if not themes:
                return False, t("sddm_bad_theme")
            names = []
            for folder in themes[:5]:
                final = tmp / "_ready" / re.sub(r"[^A-Za-z0-9._+-]", "_", folder.name if folder != tmp else src.stem)
                shutil.copytree(folder, final, symlinks=False, ignore=shutil.ignore_patterns(".*"))
                ok, message = self._install_dir(final)
                if not ok:
                    return False, message
                names.append(final.name)
            return True, t("look_installed", name=", ".join(names))
        except OSError as exc:
            return False, t("install_failed", reason=getattr(exc, "strerror", None) or exc)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

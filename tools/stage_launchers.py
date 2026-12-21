#!/usr/bin/env python3
"""Copy the application launchers Mainuan Aparência ships into the package tree.

usage: stage_launchers.py <folder with the cloned launchers> <package root>

Each launcher goes to usr/share/mainuan-aparencia/plasmoids/<plugin id> (not the system plasmoid
folder, so it never clashes with another package that ships the same launcher) (metadata + contents only),
its licence and origin to usr/share/doc/mainuan-aparencia/launchers/<plugin id>/, and a
small preview picture (when the project has one) to usr/share/mainuan-aparencia/launchers/.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

# folder, plugin id, upstream, licence (SPDX), preview picture inside the project
LAUNCHERS = [
    ("naykkalak_fenestra-menu-11", "org.fenestra.menu11", "https://github.com/naykkalak/fenestra-menu-11",
     "GPL-3.0-or-later", "docs/fenestra-menu-11.png"),
    ("zayronxio_DeepinMenu.Classic", "DeepinMenu.Classic", "https://github.com/zayronxio/DeepinMenu.Classic",
     "AGPL-3.0-or-later", ""),
    ("TahoeLauncher", "TahoeLauncher", "https://github.com/EliverLara/TahoeLauncher", "GPL-2.0-only",
     "images/preview.png"),
    ("plasma-drawer", "p-connor.plasma-drawer", "https://github.com/p-connor/plasma-drawer", "GPL-3.0-or-later",
     "screenshots/manjaro-default.png"),
    ("eisteed_menu-11-next", "menu.11.next", "https://github.com/eisteed/menu-11-next", "GPL-2.0-or-later", ""),
    ("Windows7StartMenu4KDE", "Windows7StartMenu4KDE", "https://github.com/walterdemacedorodrigues/Windows7StartMenu4KDE",
     "AGPL-3.0-or-later", ""),
    ("zayronxio_Start.Next", "Start.Next.Menu", "https://github.com/zayronxio/Start.Next", "GPL-2.0-or-later", ""),
]
LICENCE_FILES = ("LICENSE", "LICENCE", "COPYING", "LICENSE.md")
GPL_TEXTS = {"GPL-2.0": "/usr/share/common-licenses/GPL-2", "GPL-3.0": "/usr/share/common-licenses/GPL-3"}


def desktop_to_json(path: Path) -> dict:
    """metadata.desktop -> metadata.json (the fields Plasma 6 reads)."""
    entry: dict = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith(("#", "[")):
            k, v = line.split("=", 1)
            entry[k.strip()] = v.strip()
    plugin = {
        "Id": entry["X-KDE-PluginInfo-Name"], "Name": entry.get("Name", ""),
        "Description": entry.get("Comment", ""), "Icon": entry.get("Icon", ""),
        "Category": entry.get("X-KDE-PluginInfo-Category", ""), "Version": entry.get("X-KDE-PluginInfo-Version", ""),
        "Website": entry.get("X-KDE-PluginInfo-Website", ""), "License": "GPL-3.0-or-later",
        "Authors": [{"Name": entry.get("X-KDE-PluginInfo-Author", ""), "Email": entry.get("X-KDE-PluginInfo-Email", "")}],
        "FormFactors": ["desktop"],
    }
    for k, v in entry.items():
        if k.startswith(("Name[", "Comment[")):
            plugin[k.replace("Comment[", "Description[")] = v
    data = {"KPlugin": plugin, "KPackageStructure": "Plasma/Applet",
            "X-Plasma-API-Minimum-Version": entry.get("X-Plasma-API-Minimum-Version", "6.0")}
    if entry.get("X-Plasma-Provides"):
        data["X-Plasma-Provides"] = [p for p in entry["X-Plasma-Provides"].split(",") if p]
    return data


def main(src_root: Path, pkg: Path) -> None:
    plasmoids = pkg / "usr/share/mainuan-aparencia/plasmoids"
    docs = pkg / "usr/share/doc/mainuan-aparencia/launchers"
    previews = pkg / "usr/share/mainuan-aparencia/launchers"
    for folder in (plasmoids, docs, previews):
        folder.mkdir(parents=True, exist_ok=True)
    for name, ident, url, licence, preview in LAUNCHERS:
        src = src_root / name
        dest = plasmoids / ident
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir()
        shutil.copytree(src / "contents", dest / "contents")
        meta = src / "metadata.json"
        data = json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else desktop_to_json(src / "metadata.desktop")
        if data["KPlugin"]["Id"] != ident:
            raise SystemExit(f"{name}: id {data['KPlugin']['Id']} != {ident}")
        data["KPlugin"].setdefault("License", licence)
        if not data["KPlugin"].get("License"):
            data["KPlugin"]["License"] = licence
        (dest / "metadata.json").write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
        # licence and origin
        doc = docs / ident
        doc.mkdir(exist_ok=True)
        lic = next((src / f for f in LICENCE_FILES if (src / f).is_file()), None)
        if lic is not None:
            shutil.copyfile(lic, doc / "LICENSE")
        try:
            rev = subprocess.run(["git", "-C", str(src), "log", "-1", "--format=%H %cs"], capture_output=True,
                                 text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            rev = ""
        authors = ", ".join(a.get("Name", "") for a in data["KPlugin"].get("Authors", []) if a.get("Name"))
        (doc / "SOURCE").write_text(
            f"{data['KPlugin'].get('Name', ident)} ({ident})\nAuthor: {authors}\nUpstream: {url}\nRevision: {rev}\n"
            f"Licence: {licence}\n" + ("" if lic else
            "The project ships no licence file; its metadata names the licence above, whose full text is in "
            "/usr/share/common-licenses.\n") + "Packaged unmodified (only metadata.json added where the project "
            "has metadata.desktop alone).\n", encoding="utf-8")
        for f in dest.rglob("*"):
            f.chmod(0o755 if f.is_dir() else 0o644)
        if preview and (src / preview).is_file():
            subprocess.run(["convert", str(src / preview), "-resize", "640x400>", "-quality", "84",
                            str(previews / f"{ident}.jpg")], check=True)
        print("staged", ident)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

"""Packages the program uses but does not require: they can be installed from the program itself
(administrator password through the pkexec helper), so a missing one is never a dead end."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from .core import Env, _detail
from .i18n import t

HELPER = "/usr/lib/mainuan-aparencia/helper.py"
PACKAGES = {
    "store": ["knewstuff-dialog", "qml6-module-org-kde-newstuff"],
    "login": ["plasma-login-manager"],
    "sddm": ["sddm", "kde-config-sddm"],
    "widgets": ["python3-pyside6.qtwidgets", "python3-pyside6.qtsvg"],
}


def install(env: Env, group: str) -> tuple[bool, str]:
    names = PACKAGES.get(group)
    if not names:
        return False, t("pkg_failed")
    pkexec = env.find_tool("pkexec")
    if pkexec is None:
        return False, t("tool_missing", tool="pkexec")
    fd, ops = tempfile.mkstemp(prefix="mainuan-ops-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"ops": [{"op": "install_packages", "packages": names}]}, handle)
        os.chmod(ops, 0o600)
        rc, out, err = env.run([pkexec, shutil.which("python3") or "/usr/bin/python3", HELPER, "--run-ops", ops], timeout=1800)
    finally:
        try:
            os.unlink(ops)
        except OSError:
            pass
    if rc != 0:
        detail = _detail(err, out)
        return False, t("pkg_failed") + (f" {detail}" if detail else "")
    return True, t("pkg_installed")


def installable(env: Env, group: str) -> bool:
    """True when the repositories of this system offer the packages of a group (apt-cache policy)."""
    names = PACKAGES.get(group)
    tool = env.find_tool("apt-cache")
    if not names or tool is None:
        return False
    rc, out, _ = env.run([tool, "policy", names[0]], timeout=15)
    return rc == 0 and "Candidate:" in out and "Candidate: (none)" not in out

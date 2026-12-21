#!/usr/bin/python3
"""Mainuan Aparência: the one step that needs administrator rights.

Run through pkexec only (`pkexec python3 helper.py --run-ops FILE`). It accepts a closed list of
operations, reads the picture with the rights of the user who asked, and checks everything before
it writes. Currently: set the picture of the Plasma Login Manager screen.
"""
import grp
import hashlib
import io
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tarfile

CONF = os.environ.get("MAINUAN_HELPER_CONF", "/etc/plasmalogin.conf")
WALLPAPERS = os.environ.get("MAINUAN_HELPER_DIR", "/var/lib/plasmalogin/wallpapers")
SECTION = "Greeter][Wallpaper][org.kde.image][General"
MAX_BYTES = 64 * 1024 * 1024
SDDM_THEMES = os.environ.get("MAINUAN_HELPER_SDDM_THEMES", "/usr/share/sddm/themes")
SDDM_CONFD = os.environ.get("MAINUAN_HELPER_SDDM_CONFD", "/etc/sddm.conf.d")
SDDM_CONF = os.environ.get("MAINUAN_HELPER_SDDM_CONF", "/etc/sddm.conf")
THEME_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
MAX_THEME_BYTES = 200 * 1024 * 1024
MAX_THEME_FILES = 20000
MAGIC = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"BM", "bmp"))


def fail(message: str, code: int = 1):
    print(message, file=sys.stderr)
    sys.exit(code)


def image_extension(head: bytes):
    for magic, ext in MAGIC:
        if head.startswith(magic):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def read_as_user(path: str, uid: int, gid: int, limit: int = MAX_BYTES) -> bytes:
    """Read the file with the rights of the user that asked (root must not leak other files)."""
    os.setegid(gid)
    os.seteuid(uid)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size <= 0 or info.st_size > limit:
                fail("It is not a picture that can be used")
            with os.fdopen(fd, "rb", closefd=False) as handle:
                return handle.read(limit + 1)
        finally:
            os.close(fd)
    except OSError:
        fail("It is not a picture that can be used")
    finally:
        os.seteuid(0)
        os.setegid(0)


def merge_conf(image_url: str) -> None:
    try:
        with open(CONF, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except FileNotFoundError:
        lines = []
    out, section, done = [], None, False
    for raw in lines:
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            if section == SECTION and not done:
                out.append(f"Image={image_url}")
                done = True
            section = line[1:-1]
            out.append(raw)
            continue
        if section == SECTION and line.partition("=")[0].strip() == "Image":
            if not done:
                out.append(f"Image={image_url}")
                done = True
            continue
        out.append(raw)
    if not done:
        if section == SECTION:
            out.append(f"Image={image_url}")
        else:
            if out and out[-1].strip():
                out.append("")
            out += [f"[{SECTION}]", f"Image={image_url}"]
    tmp = CONF + ".mainuan-tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out) + "\n")
    os.chmod(tmp, 0o644)
    os.replace(tmp, CONF)


def set_login_wallpaper(path: str, uid: int, gid: int) -> None:
    if not isinstance(path, str) or not os.path.isabs(path):
        fail("It is not a picture that can be used")
    data = read_as_user(path, uid, gid)
    ext = image_extension(data[:16])
    if ext is None or len(data) > MAX_BYTES:
        fail("It is not a picture that can be used")
    name = f"mainuan-{hashlib.sha256(data).hexdigest()[:12]}.{ext}"
    owner = None
    try:
        owner = (pwd.getpwnam("plasmalogin").pw_uid, grp.getgrnam("plasmalogin").gr_gid)
    except KeyError:
        pass
    os.makedirs(WALLPAPERS, mode=0o755, exist_ok=True)
    target = os.path.join(WALLPAPERS, name)
    with open(target + ".tmp", "wb") as handle:
        handle.write(data)
    os.chmod(target + ".tmp", 0o644)
    os.replace(target + ".tmp", target)
    if owner:
        os.chown(WALLPAPERS, *owner)
        os.chown(target, *owner)
    merge_conf("file://" + target)
    for old in os.listdir(WALLPAPERS):                     # only the pictures this program made
        if old.startswith("mainuan-") and old != name:
            try:
                os.unlink(os.path.join(WALLPAPERS, old))
            except OSError:
                pass


def set_ini_value(path: str, section: str, key: str, value: str, create: bool = True) -> None:
    """Set one key of an ini file keeping everything else."""
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except FileNotFoundError:
        if not create:
            return
        lines = []
    out, current, done = [], None, False
    for raw in lines:
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            if current == section and not done:
                out.append(f"{key}={value}")
                done = True
            current = line[1:-1]
            out.append(raw)
            continue
        if current == section and line.partition("=")[0].strip() == key:
            if not done:
                out.append(f"{key}={value}")
                done = True
            continue
        out.append(raw)
    if not done:
        if current == section:
            out.append(f"{key}={value}")
        else:
            if out and out[-1].strip():
                out.append("")
            out += [f"[{section}]", f"{key}={value}"]
    os.makedirs(os.path.dirname(path) or ".", mode=0o755, exist_ok=True)
    tmp = path + ".mainuan-tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out) + "\n")
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def has_theme_key(path: str) -> bool:
    try:
        with open(path, encoding="utf-8") as handle:
            section = None
            for raw in handle:
                line = raw.strip()
                if line.startswith("[") and line.endswith("]"):
                    section = line[1:-1]
                elif section == "Theme" and line.partition("=")[0].strip() == "Current":
                    return True
    except OSError:
        pass
    return False


def set_sddm_theme(name: str) -> None:
    if not isinstance(name, str) or not THEME_NAME.match(name):
        fail("It is not a theme that can be used")
    if not os.path.isfile(os.path.join(SDDM_THEMES, name, "Main.qml")) and \
            not os.path.isfile(os.path.join(SDDM_THEMES, name, "metadata.desktop")):
        fail("It is not a theme that can be used")
    set_ini_value(os.path.join(SDDM_CONFD, "kde_settings.conf"), "Theme", "Current", name)
    if has_theme_key(SDDM_CONF):                      # /etc/sddm.conf is read last and would win
        set_ini_value(SDDM_CONF, "Theme", "Current", name, create=False)


def install_sddm_theme(name: str, tar_path: str, uid: int, gid: int) -> None:
    """Unpack a theme (plain tar made by the program) into the SDDM themes folder, checking every entry."""
    if not isinstance(name, str) or not THEME_NAME.match(name) or not isinstance(tar_path, str) \
            or not os.path.isabs(tar_path):
        fail("It is not a theme that can be used")
    data = read_as_user(tar_path, uid, gid, MAX_THEME_BYTES)
    if len(data) > MAX_THEME_BYTES:
        fail("It is not a theme that can be used")
    os.makedirs(SDDM_THEMES, mode=0o755, exist_ok=True)
    staging = os.path.join(SDDM_THEMES, f".mainuan-{name}.new")
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging, mode=0o755)
    total = count = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            for member in tar:
                count += 1
                total += max(member.size, 0)
                parts = member.name.split("/")
                if count > MAX_THEME_FILES or total > MAX_THEME_BYTES or member.name.startswith("/") \
                        or any(p in ("", ".", "..") for p in parts):
                    raise ValueError("unsafe")
                target = os.path.join(staging, *parts)
                if member.isdir():
                    os.makedirs(target, mode=0o755, exist_ok=True)
                elif member.isfile():
                    os.makedirs(os.path.dirname(target), mode=0o755, exist_ok=True)
                    source = tar.extractfile(member)
                    with open(target, "wb") as handle:
                        shutil.copyfileobj(source, handle)
                    os.chmod(target, 0o644)
                else:
                    raise ValueError("unsafe")        # links, devices and fifos are never accepted
        if not os.path.isfile(os.path.join(staging, "Main.qml")) or \
                not os.path.isfile(os.path.join(staging, "metadata.desktop")):
            raise ValueError("not a theme")
        final = os.path.join(SDDM_THEMES, name)
        backup = os.path.join(SDDM_THEMES, f".mainuan-{name}.old")
        shutil.rmtree(backup, ignore_errors=True)
        if os.path.isdir(final):
            os.rename(final, backup)
        os.rename(staging, final)
        shutil.rmtree(backup, ignore_errors=True)
    except (tarfile.TarError, ValueError, OSError):
        shutil.rmtree(staging, ignore_errors=True)
        fail("It is not a theme that can be used")


ALLOWED_PACKAGES = {"knewstuff-dialog", "plasma-login-manager", "sddm", "kde-config-sddm", "python3-pyside6.qtwidgets",
                    "python3-pyside6.qtsvg", "qml6-module-org-kde-newstuff"}


def install_packages(names) -> None:
    """Install some of the packages the program recommends (only these names are accepted)."""
    if not isinstance(names, list) or not names or any(n not in ALLOWED_PACKAGES for n in names):
        fail("It is not a package that can be installed")
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")
    apt = shutil.which("apt-get") or "/usr/bin/apt-get"
    failures = []
    for name in names:                       # one by one: a name missing from the repositories must not stop the others
        try:
            proc = subprocess.run([apt, "-o", "DPkg::Lock::Timeout=120", "install", "-y", "--no-install-recommends", name],
                                  env=env, capture_output=True, text=True, timeout=1500, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as exc:
            failures.append(f"{name}: {exc}")
            continue
        if proc.returncode != 0:
            tail = " ".join((proc.stderr or proc.stdout or "").strip().splitlines()[-2:])
            failures.append(f"{name}: {tail}"[:200])
    if len(failures) == len(names):
        fail(" | ".join(failures)[:400])


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] != "--run-ops":
        fail("This mode is only for pkexec")
    if os.geteuid() != 0 or "PKEXEC_UID" not in os.environ:
        fail("This mode is only for pkexec")
    try:
        uid = int(os.environ["PKEXEC_UID"])
        gid = pwd.getpwuid(uid).pw_gid
    except (ValueError, KeyError):
        fail("This mode is only for pkexec")
    ops_path = sys.argv[2]
    info = os.lstat(ops_path)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_mode & 0o022:
        fail("The administrator step did not finish.")
    with open(ops_path, encoding="utf-8") as handle:
        ops = json.load(handle).get("ops", [])
    if not isinstance(ops, list) or len(ops) != 1 or not isinstance(ops[0], dict):
        fail("The administrator step did not finish.")
    op = ops[0]
    if op.get("op") == "set_login_wallpaper":
        set_login_wallpaper(op.get("path"), uid, gid)
    elif op.get("op") == "install_packages":
        install_packages(op.get("packages"))
    elif op.get("op") == "set_sddm_theme":
        set_sddm_theme(op.get("theme"))
    elif op.get("op") == "install_sddm_theme":
        install_sddm_theme(op.get("name"), op.get("tar"), uid, gid)
    else:
        fail("The administrator step did not finish.")


if __name__ == "__main__":
    main()

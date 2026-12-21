"""Qt bridge: exposes the core logic to QML as `systemService` and `layoutService`."""
from __future__ import annotations

import threading
import subprocess
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Property, QFileSystemWatcher, QObject, Qt, QTimer, QUrl, Signal, Slot

from . import __version__, core, i18n, packages
from .desktop import KWinTools, Login, Panels
from .launchers import Launchers
from .look import KINDS, Look
from .sddm import Sddm

# Theme, wallpaper and layout operations all talk to plasmashell: run one at a time.
_OPERATION_LOCK = threading.Lock()


def _to_path(value) -> str:
    if isinstance(value, QUrl):
        return value.toLocalFile()
    text = str(value)
    if text.startswith("file:"):
        return QUrl(text).toLocalFile()
    return text


def _url(path: str) -> str:
    return QUrl.fromLocalFile(path).toString()


def _plain(value):
    """QML hands lists and objects over as QJSValue; turn them into plain Python values."""
    convert = getattr(value, "toVariant", None)
    return convert() if callable(convert) else value


class _Worker(QObject):
    """Runs a blocking function on a Python thread and delivers the result on the Qt thread."""
    done = Signal(object)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._callback: Optional[Callable] = None
        self.done.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def start(self, work: Callable, callback: Callable) -> bool:
        if not _OPERATION_LOCK.acquire(blocking=False):
            return False
        self._callback = callback

        def target():
            try:
                result = work()
            except Exception as exc:  # never let a worker thread die silently
                result = (False, f"Erro: {exc}")
            finally:
                _OPERATION_LOCK.release()
            self.done.emit(result)

        threading.Thread(target=target, daemon=True).start()
        return True

    @Slot(object)
    def _deliver(self, result) -> None:
        callback, self._callback = self._callback, None
        if callback:
            callback(result)


class Translator(QObject):
    """Texts for QML. The language is chosen once from the system, there is no setting."""

    @Slot(str, result=str)
    def t(self, key: str) -> str:
        return i18n.t(key)

    @Slot(str, "QVariant", result=str)
    def tf(self, key: str, args) -> str:
        args = _plain(args)
        return i18n.tf(key, args if isinstance(args, (list, tuple)) else [args])

    language = Property(str, lambda self: i18n.language(), constant=True)


class SystemService(QObject):
    stateChanged = Signal()
    busyChanged = Signal()
    messageChanged = Signal()
    wallpapersChanged = Signal()

    def __init__(self, appearance: Optional[core.Appearance] = None, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._ap = appearance or core.Appearance()
        self._worker = _Worker(self)
        self._busy = False
        self._message = ""
        self._message_error = False
        self._dark = False
        self._theme_known = False
        self._accent_id = core.DEFAULT_ACCENT
        self._accent_color = ""
        self._style = "solid"
        self._styles: list[str] = []
        self._style_available = False
        self._wallpapers: list[dict] = []
        self._current_wallpaper = ""

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self.refresh)
        # Follow the system when the theme changes outside this app (system settings, day/night switch).
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._on_file_changed)
        self._watcher.directoryChanged.connect(self._on_file_changed)
        self._watch_paths()
        self.refresh()
        self.refreshWallpapers()

    # -- watching ----------------------------------------------------------------
    def _watch_paths(self) -> None:
        env = self._ap.env
        wanted = [str(env.config_dir), str(env.config_dir / "kdeglobals"), str(env.appletsrc)]
        known = set(self._watcher.files()) | set(self._watcher.directories())
        for path in wanted:
            if path not in known and Path(path).exists():
                self._watcher.addPath(path)

    @Slot(str)
    def _on_file_changed(self, _path: str) -> None:
        self._watch_paths()  # an atomic replace drops the watch of the old inode
        self._timer.start()

    # -- state ---------------------------------------------------------------------
    @Slot()
    def refresh(self) -> None:
        ap = self._ap
        data = ap.kdeglobals()
        known = "Colors:Window" in data or "ColorScheme" in data.get("General", {})
        if known:
            dark = ap.is_dark()
        else:  # not a KDE session: ask Qt for the platform colour scheme
            try:
                from PySide6.QtGui import QGuiApplication
                dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
            except Exception:
                dark = False
        values = (dark, known, ap.accent_id(), ap.accent_color(), ap.current_style(),
                  ap.installed_visual_styles(), ap.visual_style_available(), ap.current_wallpaper())
        current = (self._dark, self._theme_known, self._accent_id, self._accent_color, self._style,
                   self._styles, self._style_available, self._current_wallpaper)
        if values == current:
            return
        (self._dark, self._theme_known, self._accent_id, self._accent_color, self._style,
         self._styles, self._style_available, self._current_wallpaper) = values
        self.stateChanged.emit()

    @Slot()
    def refreshWallpapers(self) -> None:
        items = []
        for entry in self._ap.list_wallpapers():
            items.append({**entry, "url": _url(entry["path"]), "thumbUrl": _url(entry["thumb"])})
        self._wallpapers = items
        self.wallpapersChanged.emit()

    def _set_busy(self, value: bool) -> None:
        if self._busy != value:
            self._busy = value
            self.busyChanged.emit()

    def _set_message(self, text: str, error: bool = False) -> None:
        self._message, self._message_error = text, error
        self.messageChanged.emit()

    def _run(self, work: Callable[[], "tuple[bool, str]"]) -> None:
        if self._busy or not self._worker.start(work, self._finished):
            self._set_message(i18n.t("busy"), True)
            return
        self._set_busy(True)

    def _finished(self, result) -> None:
        ok, message = result
        self._set_busy(False)
        self._set_message(message, not ok)
        self.refresh()
        self.refreshWallpapers()

    # -- properties ------------------------------------------------------------------
    darkTheme = Property(bool, lambda self: self._dark, notify=stateChanged)
    themeKnown = Property(bool, lambda self: self._theme_known, notify=stateChanged)
    accentId = Property(str, lambda self: self._accent_id, notify=stateChanged)
    accentColor = Property(str, lambda self: self._accent_color, notify=stateChanged)
    visualStyle = Property(str, lambda self: self._style, notify=stateChanged)
    installedVisualStyles = Property("QVariantList", lambda self: list(self._styles), notify=stateChanged)
    visualStyleAvailable = Property(bool, lambda self: self._style_available, notify=stateChanged)
    currentWallpaper = Property(str, lambda self: self._current_wallpaper, notify=stateChanged)
    busy = Property(bool, lambda self: self._busy, notify=busyChanged)
    lastMessage = Property(str, lambda self: self._message, notify=messageChanged)
    lastMessageIsError = Property(bool, lambda self: self._message_error, notify=messageChanged)
    appVersion = Property(str, lambda self: __version__, constant=True)
    wallpapers = Property("QVariantList", lambda self: list(self._wallpapers), notify=wallpapersChanged)
    accentProfiles = Property("QVariantList", lambda self: [
        {"id": a["id"], "name": core.accent_name(a), "color": a["color"]} for a in core.ACCENTS], constant=True)
    logoSource = Property(str, lambda self: _url(str(self._ap.env.share / "logoMainuan.png")), constant=True)

    # -- actions ---------------------------------------------------------------------
    @Slot(str)
    def setTheme(self, value: str) -> None:
        self._set_message(i18n.t("msg_applying_theme"))
        self._run(lambda: self._ap.set_theme(value))

    @Slot(str)
    def setAccent(self, accent_id: str) -> None:
        self._set_message(i18n.t("msg_applying_accent"))
        self._run(lambda: self._ap.set_accent(accent_id))

    @Slot(str)
    def setVisualStyle(self, style: str) -> None:
        self._set_message(i18n.t("msg_applying_style"))
        self._run(lambda: self._ap.set_visual_style(style))

    @Slot(str)
    def setWallpaper(self, path: str) -> None:
        def work():
            ok, message = self._ap.set_wallpaper(_to_path(path))
            return (True, i18n.t("wallpaper_applied")) if ok else (False, message[:1].upper() + message[1:])
        self._set_message(i18n.t("msg_applying_wallpaper"))
        self._run(work)

    @Slot("QVariant")
    def addWallpapers(self, urls) -> None:
        urls = _plain(urls)
        paths = [_to_path(item) for item in (urls if isinstance(urls, (list, tuple)) else [urls] if urls else [])]
        if not paths:
            return
        added, errors = 0, []
        for path in paths:
            ok, info = self._ap.add_wallpaper(path)
            if ok:
                added += 1
            else:
                errors.append(info)
        if added:
            text = i18n.t("wp_added_one" if added == 1 else "wp_added_many", n=added)
            if errors:
                text += i18n.t("wp_not_added", errors=" ".join(errors))
        else:
            text = " ".join(errors)
        self._set_message(text, not added)
        self.refreshWallpapers()

    @Slot(str)
    def removeWallpaper(self, path: str) -> None:
        ok, message = self._ap.remove_wallpaper(_to_path(path))
        self._set_message(message, not ok)
        self.refreshWallpapers()


class LayoutService(QObject):
    changed = Signal()
    busyChanged = Signal()
    messageChanged = Signal()
    _queried = Signal(object)

    def __init__(self, layouts: Optional[core.Layouts] = None, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._lay = layouts or core.Layouts()
        self._worker = _Worker(self)
        self._busy = False
        self._available = False
        self._active = ""
        self._message = ""
        self._error = False
        self._has_backup = self._lay.has_backup
        self._queried.connect(self._on_queried, Qt.ConnectionType.QueuedConnection)

    # -- properties --------------------------------------------------------------------
    available = Property(bool, lambda self: self._available, notify=changed)
    activeLayout = Property(str, lambda self: self._active, notify=changed)
    hasBackup = Property(bool, lambda self: self._has_backup, notify=changed)
    busy = Property(bool, lambda self: self._busy, notify=busyChanged)
    message = Property(str, lambda self: self._message, notify=messageChanged)
    messageIsError = Property(bool, lambda self: self._error, notify=messageChanged)
    layouts = Property("QVariantList", lambda self: core.layouts_info(), constant=True)

    def _set_message(self, text: str, error: bool = False) -> None:
        self._message, self._error = text, error
        self.messageChanged.emit()

    def _set_busy(self, value: bool) -> None:
        if self._busy != value:
            self._busy = value
            self.busyChanged.emit()

    # -- refresh (asks Plasma which layout is active) -------------------------------------
    @Slot()
    def refresh(self) -> None:
        if self._busy:
            return

        def query():
            if not _OPERATION_LOCK.acquire(blocking=False):
                return
            try:
                available = self._lay.available()
                active = self._lay.describe()[1] if available else ""
            except Exception:
                available, active = False, ""
            finally:
                _OPERATION_LOCK.release()
            self._queried.emit((available, active))

        threading.Thread(target=query, daemon=True).start()

    @Slot(object)
    def _on_queried(self, result) -> None:
        available, active = result
        self._available, self._active = available, active
        self._has_backup = self._lay.has_backup
        self.changed.emit()

    # -- actions -----------------------------------------------------------------------------
    def _run(self, work: Callable[[], "tuple[bool, str]"]) -> None:
        if self._busy or not self._worker.start(work, self._finished):
            self._set_message(i18n.t("busy"), True)
            return
        self._set_busy(True)

    def _finished(self, result) -> None:
        ok, message = result
        self._set_busy(False)
        self._set_message(message, not ok)
        self._has_backup = self._lay.has_backup
        self.changed.emit()
        self.refresh()

    @Slot(str)
    def apply(self, layout_id: str) -> None:
        self._set_message(i18n.t("msg_applying_layout", name=core.layout_name(layout_id) if layout_id in core.LAYOUT_IDS else ""))
        self._run(lambda: self._lay.apply(layout_id))

    @Slot()
    def restoreBackup(self) -> None:
        self._set_message(i18n.t("msg_restoring"))
        self._run(self._lay.restore_backup)


class LookService(QObject):
    """Pages ported from Soplos Look Manager: themes, panels, desktops, effects, rules, login..."""
    busyChanged = Signal()
    messageChanged = Signal()
    foldedChanged = Signal()
    listed = Signal(str, "QVariantList")
    packagesChanged = Signal()
    storeRunningChanged = Signal()
    loadedMap = Signal(str, "QVariantMap")
    _ready = Signal(str, object)

    def __init__(self, look: Look, panels: Panels, kwin: KWinTools, login: Login, system: "SystemService",
                 sddm: Optional[Sddm] = None, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._look, self._panels, self._kwin, self._login, self._system = look, panels, kwin, login, system
        self._sddm = sddm or Sddm(look.env)
        self._launchers = Launchers(look.env)
        self._store_proc = None
        self._store_kind = ""
        self._store_log = ""
        self._store_timer = QTimer(self)
        self._store_timer.setInterval(1000)
        self._store_timer.timeout.connect(self._poll_store)
        self._worker = _Worker(self)
        self._busy = False
        self._message = ""
        self._error = False
        self._ready.connect(self._on_ready, Qt.ConnectionType.QueuedConnection)

    # -- properties -------------------------------------------------------------------
    busy = Property(bool, lambda self: self._busy, notify=busyChanged)
    lastMessage = Property(str, lambda self: self._message, notify=messageChanged)
    lastMessageIsError = Property(bool, lambda self: self._error, notify=messageChanged)
    foldedGroups = Property("QVariantList", lambda self: list(self._look.ap.read_state().get("folded_groups", [])),
                            notify=foldedChanged)
    loginAvailable = Property(bool, lambda self: self._login.available(), notify=packagesChanged)
    sddmAvailable = Property(bool, lambda self: self._sddm.available(), notify=packagesChanged)
    storeAvailable = Property(bool, lambda self: self._look.store_module() or self._look.store_tool() is not None, notify=packagesChanged)
    storeModule = Property(bool, lambda self: self._look.store_module(), notify=packagesChanged)
    storeRunning = Property(bool, lambda self: self._store_proc is not None, notify=storeRunningChanged)

    @Slot(str, bool)
    def setGroupFolded(self, group: str, folded: bool) -> None:
        current = set(self._look.ap.read_state().get("folded_groups", []))
        (current.add if folded else current.discard)(group)
        self._look.ap.write_state(folded_groups=sorted(current))
        self.foldedChanged.emit()

    def _set_message(self, text: str, error: bool = False) -> None:
        self._message, self._error = text, error
        self.messageChanged.emit()

    @Slot()
    def clearMessage(self) -> None:
        self._set_message("")

    # -- loading (read-only, never blocked by a running change) ----------------------------------
    @Slot(str)
    def load(self, kind: str) -> None:
        def work():
            try:
                return self._load_payload(kind)
            except Exception:            # a broken theme folder must not take the page down
                return [] if kind not in ("behavior", "desktops", "login") else {}
        def target():
            self._ready.emit(kind, work())
        threading.Thread(target=target, daemon=True).start()

    def _decorate(self, items: list[dict]) -> list[dict]:
        for item in items:
            item["previewUrl"] = _url(item["preview"]) if item.get("preview") else ""
            item["iconUrls"] = [_url(p) for p in item.get("icons", [])]
        return items

    def _load_payload(self, kind: str):
        if kind in KINDS:
            return self._decorate(self._look.list_kind(kind))
        if kind == "sddm":
            return self._decorate(self._sddm.list_themes())
        if kind == "launchers":
            return self._decorate(self._launchers.list())
        if kind == "effects":
            return self._kwin.list_effects()
        if kind == "scripts":
            return self._kwin.list_scripts()
        if kind == "rules":
            return self._kwin.list_rules()
        if kind == "widgets":
            return self._panels.widget_catalog()
        if kind == "panels":
            ok, panels = self._panels.read()
            return {"available": ok, "panels": panels}
        if kind == "desktops":
            return self._kwin.desktops()
        if kind == "behavior":
            return {"spec": self._kwin.behavior_spec(), "values": self._kwin.behavior_values()}
        if kind == "login":
            images = [dict(w, url=_url(w["path"]), thumbUrl=_url(w["thumb"]))
                      for w in self._look.ap.list_wallpapers()
                      if not w["path"].lower().endswith(".svg")]
            return {"available": self._login.available(), "current": self._login.current(), "images": images}
        return []

    # -- application styles: real widgets drawn with each style (done here, on the Qt GUI thread) ------------
    def _style_previews(self, items: list) -> list:
        try:
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QProgressBar,
                                           QPushButton, QRadioButton, QSlider, QSpinBox, QStyleFactory, QTabWidget, QWidget)
            if not isinstance(QApplication.instance(), QApplication):
                return items
        except ImportError:
            return items
        keys = {k.lower(): k for k in QStyleFactory.keys()}
        known = {i["id"].lower() for i in items}
        for lower, key in keys.items():
            if lower not in known:
                items.append(dict(items[0], id=lower, name=key, current=False, preview="", previewUrl="",
                                  path=items[0]["path"]) if items else {})
        items[:] = [i for i in items if i]
        palette = QGuiApplication.palette()
        tag = palette.window().color().name().lstrip("#") + palette.highlight().color().name().lstrip("#")
        cache = Path.home() / ".cache" / "mainuan-aparencia" / "styles"
        for item in items:
            key = keys.get(item["id"].lower())
            if not key:
                continue
            target = cache / f"{key.lower()}-{tag}-{i18n.language()}-v3.png"
            if not target.is_file():
                try:
                    cache.mkdir(parents=True, exist_ok=True)
                    style = QStyleFactory.create(key)
                    root = QTabWidget()
                    page = QWidget()
                    root.addTab(page, f"{i18n.t('prev_page')} 1")
                    root.addTab(QWidget(), f"{i18n.t('prev_page')} 2")
                    grid = QGridLayout(page)
                    grid.setContentsMargins(10, 10, 10, 10)
                    grid.setHorizontalSpacing(12)
                    check = QCheckBox(i18n.t("prev_option"))
                    check.setChecked(True)
                    radio1, radio2 = QRadioButton(i18n.t("prev_exclusive")), QRadioButton(i18n.t("prev_exclusive"))
                    radio1.setChecked(True)
                    combo = QComboBox()
                    combo.addItem(i18n.t("prev_list"))
                    button, spin = QPushButton(i18n.t("prev_button")), QSpinBox()
                    row = QHBoxLayout()
                    row.addWidget(button)
                    row.addWidget(spin)
                    slider, bar = QSlider(Qt.Orientation.Horizontal), QProgressBar()
                    slider.setValue(35)
                    bar.setValue(70)
                    grid.addWidget(check, 0, 0)
                    grid.addWidget(combo, 0, 1)
                    grid.addWidget(radio1, 1, 0)
                    grid.addLayout(row, 1, 1)
                    grid.addWidget(radio2, 2, 0)
                    grid.addWidget(bar, 2, 1)
                    grid.addWidget(slider, 3, 0, 1, 2)
                    for widget in [root] + root.findChildren(QWidget):
                        widget.setStyle(style)
                        widget.setPalette(palette)
                    # shown off screen so every part is laid out and drawn (a widget that was never shown paints only its frame)
                    root.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
                    root.resize(380, 215)
                    root.show()
                    QApplication.processEvents()
                    root.grab().save(str(target), "PNG")
                    root.close()
                    root.deleteLater()
                except Exception:
                    continue
            item["previewUrl"] = _url(str(target))
        items.sort(key=lambda i: (not i["current"], i["name"].lower()))
        return items

    def _plasma_previews(self, items: list) -> list:
        """System Settings shows each Plasma style as its own clock. The clock is an SVG of the theme: its
        parts are drawn here (QtSvg) into a small picture, cached on disk."""
        try:
            from PySide6.QtCore import QRectF
            from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
            from PySide6.QtSvg import QSvgRenderer
        except ImportError:
            return items
        palette = QGuiApplication.palette()
        window = palette.window().color()
        cache = Path.home() / ".cache" / "mainuan-aparencia" / "plasma"
        default_dir = next((Path(p) for p in ("/usr/share/plasma/desktoptheme/default",) if Path(p).is_dir()), None)
        for item in items:
            if item.get("previewUrl"):
                continue
            theme = Path(item["path"])
            svg = next((theme / "widgets" / n for n in ("clock.svgz", "clock.svg") if (theme / "widgets" / n).is_file()), None)
            if svg is None and default_dir is not None:
                svg = next((default_dir / "widgets" / n for n in ("clock.svgz", "clock.svg") if (default_dir / "widgets" / n).is_file()), None)
            if svg is None:
                continue
            colors = item.get("colors") or []
            bg = QColor(colors[0]) if colors and colors[0] else window
            target = cache / f"{item['id']}-{int(svg.stat().st_mtime)}-{bg.name().lstrip('#')}-v3.png"
            if not target.is_file():
                try:
                    renderer = QSvgRenderer(str(svg))
                    if not renderer.isValid() or not renderer.elementExists("ClockFace"):
                        continue
                    cache.mkdir(parents=True, exist_ok=True)
                    image = QImage(320, 200, QImage.Format.Format_ARGB32_Premultiplied)
                    image.fill(0)
                    painter = QPainter(image)
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(bg)                                   # the panel the clock sits on
                    painter.drawRoundedRect(QRectF(36, 20, 248, 160), 6, 6)
                    face = renderer.boundsOnElement("ClockFace")
                    scale = 118.0 / max(face.width(), face.height(), 1.0)
                    renderer.render(painter, "ClockFace", QRectF(160 - face.width() * scale / 2, 100 - face.height() * scale / 2,
                                                                 face.width() * scale, face.height() * scale))

                    def hand(element: str, hint: str, angle: float) -> None:
                        """A hand is placed by its pivot (not by where it lies in the SVG sheet): the pivot is on the
                        face centre; the hint element says how far the pivot is from the hand's lower end."""
                        if not renderer.elementExists(element):
                            return
                        box = renderer.boundsOnElement(element)
                        width, height = box.width() * scale, box.height() * scale
                        below = renderer.boundsOnElement(hint).height() * scale if renderer.elementExists(hint) else height / 2
                        painter.save()
                        painter.translate(160, 100)
                        painter.rotate(angle)
                        renderer.render(painter, element, QRectF(-width / 2, -(height - below), width, height))
                        painter.restore()
                    hand("HourHand", "hint-hourhand-rotation-center-offset", 304.0)
                    hand("MinuteHand", "hint-minutehand-rotation-center-offset", 48.0)
                    if renderer.elementExists("HandCenterScrew"):
                        screw = renderer.boundsOnElement("HandCenterScrew")
                        renderer.render(painter, "HandCenterScrew", QRectF(160 - screw.width() * scale / 2, 100 - screw.height() * scale / 2,
                                                                           screw.width() * scale, screw.height() * scale))
                    painter.end()
                    image.save(str(target), "PNG")
                except Exception:
                    continue
            item["previewUrl"] = _url(str(target))
        return items

    @Slot(str, result=bool)
    def packageInstallable(self, group: str) -> bool:
        return packages.installable(self._look.env, group)

    @Slot(str, result=str)
    def knsrcFor(self, kind: str) -> str:
        if kind == "launchers":
            return Path(self._launchers.knsrc_path()).name if self._launchers.knsrc_path() else ""
        return self._look.knsrc_for(kind)

    @Slot(str)
    def playSound(self, path: str) -> None:
        ok, message = self._look.play_sample(_to_path(path))
        if not ok:
            self._set_message(message, True)

    @Slot(str, object)
    def _on_ready(self, kind: str, payload) -> None:
        if isinstance(payload, list):
            if kind == "appstyle":
                payload = self._style_previews(payload)
            elif kind == "plasmastyle":
                payload = self._plasma_previews(payload)
            self.listed.emit(kind, payload)
        else:
            self.loadedMap.emit(kind, payload)

    # -- changes (one at a time) ----------------------------------------------------------------
    def _job(self, work: Callable[[], "tuple[bool, str]"], reload: tuple = ()) -> None:
        if self._busy or not self._worker.start(work, lambda result: self._finished(result, reload)):
            self._set_message(i18n.t("busy"), True)
            return
        self._set_busy(True)

    def _set_busy(self, value: bool) -> None:
        if self._busy != value:
            self._busy = value
            self.busyChanged.emit()

    def _finished(self, result, reload: tuple) -> None:
        ok, message = result
        self._set_busy(False)
        self._set_message(message, not ok)
        self.packagesChanged.emit()
        for kind in reload:
            self.load(kind)
        self._system.refresh()

    @Slot(str, str, "QVariant")
    def apply(self, kind: str, ident: str, options) -> None:
        options = _plain(options)
        opts = dict(options) if isinstance(options, dict) else {}
        if kind == "sddm":
            self._job(lambda: self._sddm.apply(ident), (kind,))
            return
        if kind == "launchers":
            self._job(lambda: self._launchers.apply(ident), (kind,))
            return
        self._job(lambda: self._look.apply(kind, ident, opts), (kind,))

    @Slot(str, str)
    def remove(self, kind: str, ident: str) -> None:
        if kind == "launchers":
            self._job(lambda: self._launchers.remove(ident), (kind,))
            return
        self._job(lambda: self._look.remove(kind, ident), (kind,))

    @Slot(str, "QVariant")
    def installFile(self, kind: str, url) -> None:
        url = _plain(url)
        path = _to_path(url if not isinstance(url, (list, tuple)) else (url[0] if url else ""))
        if kind == "sddm":
            self._job(lambda: self._sddm.install_file(path), (kind,))
            return
        if kind == "launchers":
            self._job(lambda: self._launchers.install_file(path), (kind,))
            return
        self._job(lambda: self._look.install_file(kind, path), (kind,))

    @Slot(str)
    def getNew(self, kind: str) -> None:
        self._open_store(kind, "")

    @Slot(str)
    def getLauncher(self, store_id: str) -> None:
        """The store page of one launcher (one that is only in the KDE store)."""
        self._open_store("launchers", store_id)

    def _open_store(self, kind: str, store_id: str) -> None:
        """Open the KDE store. It runs on its own: the program stays usable while it is open and the list
        is reloaded when the store is closed."""
        if self._store_proc is not None:
            try:
                self._store_proc.terminate()                   # a store that never showed up must not block the next try
            except OSError:
                pass
            self._store_proc = None
            self.storeRunningChanged.emit()
        if kind == "launchers":
            ok, result, log = self._launchers.start_store(store_id)
        else:
            ok, result, log = self._look.start_store(kind)
        if not ok:
            self._set_message(result, True)
            return
        self._store_proc, self._store_kind, self._store_log = result, kind, log
        self._store_entry = store_id
        self.storeRunningChanged.emit()
        self._set_message(i18n.t("store_opened"), False)
        self._store_timer.start()

    def _poll_store(self) -> None:
        proc = self._store_proc
        if proc is None:
            self._store_timer.stop()
            return
        code = proc.poll()
        if code is None:
            return
        self._store_timer.stop()
        kind, self._store_proc = self._store_kind, None
        self.storeRunningChanged.emit()
        entry, self._store_entry = getattr(self, "_store_entry", ""), ""
        if code != 0 and entry:
            self._open_store(kind, "")             # this store program cannot open one entry: open the category
            return
        if code != 0:
            try:
                tail = " ".join(Path(self._store_log).read_text(errors="replace").strip().splitlines()[-2:])[:240]
            except OSError:
                tail = ""
            self._set_message(i18n.t("store_failed") + (f" {tail}" if tail else ""), True)
        else:
            self._set_message("")
        self.load(kind)

    @Slot(str)
    def installPackages(self, group: str) -> None:
        reload = {"login": ("login",), "sddm": ("sddm",)}.get(group, ())
        self._job(lambda: packages.install(self._look.env, group), reload)

    @Slot(str, str, bool)
    def setEnabled(self, kind: str, ident: str, enabled: bool) -> None:
        action = self._kwin.set_effect if kind == "effects" else self._kwin.set_script
        self._job(lambda: action(ident, enabled), (kind,))

    # panels
    @Slot(int, "QVariant")
    def panelApply(self, panel_id: int, cfg) -> None:
        self._job(lambda: self._panels.apply(panel_id, dict(cfg)), ("panels",))

    @Slot(str)
    def panelAdd(self, template: str) -> None:
        self._job(lambda: self._panels.add_panel(template), ("panels",))

    @Slot(int)
    def panelRemove(self, panel_id: int) -> None:
        self._job(lambda: self._panels.remove_panel(panel_id), ("panels",))

    @Slot(int, str)
    def elementAdd(self, panel_id: int, widget_type: str) -> None:
        self._job(lambda: self._panels.add_element(panel_id, widget_type), ("panels",))

    @Slot(int, int)
    def elementRemove(self, panel_id: int, widget_id: int) -> None:
        self._job(lambda: self._panels.remove_element(panel_id, widget_id), ("panels",))

    # virtual desktops
    @Slot(str)
    def desktopAdd(self, name: str) -> None:
        self._job(lambda: self._kwin.add_desktop(name), ("desktops",))

    @Slot(str)
    def desktopRemove(self, ident: str) -> None:
        self._job(lambda: self._kwin.remove_desktop(ident), ("desktops",))

    @Slot(str, str)
    def desktopRename(self, ident: str, name: str) -> None:
        self._job(lambda: self._kwin.rename_desktop(ident, name), ("desktops",))

    @Slot(int)
    def desktopRows(self, rows: int) -> None:
        self._job(lambda: self._kwin.set_rows(rows), ("desktops",))

    @Slot(bool)
    def desktopWrap(self, wrap: bool) -> None:
        self._job(lambda: self._kwin.set_wrap(wrap), ("desktops",))

    # window behaviour and rules
    @Slot(str, "QVariant")
    def behaviorSet(self, ident: str, value) -> None:
        value = _plain(value)
        self._job(lambda: self._kwin.set_behavior(ident, value))   # the page keeps its own copy: no reload

    @Slot("QVariant")
    def ruleSave(self, rule) -> None:
        self._job(lambda: self._kwin.save_rule(dict(rule)), ("rules",))

    @Slot(str, bool)
    def ruleEnable(self, uid: str, enabled: bool) -> None:
        self._job(lambda: self._kwin.set_rule_enabled(uid, enabled), ("rules",))

    @Slot(str)
    def ruleRemove(self, uid: str) -> None:
        self._job(lambda: self._kwin.remove_rule(uid), ("rules",))

    # login screen
    @Slot(str)
    def loginApply(self, path: str) -> None:
        self._job(lambda: self._login.apply(_to_path(path)), ("login",))

"""Application entry point."""
from __future__ import annotations

import glob
import os
import signal
import sys
from pathlib import Path

from . import __version__, core, i18n


def _pick_quick_style() -> str:
    for pattern in ("/usr/lib/*/qt6/qml/org/kde/desktop", "/usr/lib/qt6/qml/org/kde/desktop"):
        if glob.glob(pattern):
            return "org.kde.desktop"
    return "Fusion"


class _KdeCatalogs:
    """Real translations for KDE's own QML (the store window): the .mo files that KDE installs."""

    def __init__(self):
        self._cache = {}

    def _catalog(self, domain: str):
        import gettext
        if domain not in self._cache:
            code = i18n.language().replace("-", "_")
            languages = [code, code.split("_")[0]]
            try:
                self._cache[domain] = gettext.translation(domain, "/usr/share/locale", languages=languages) if domain \
                    else gettext.NullTranslations()
            except OSError:
                self._cache[domain] = gettext.NullTranslations()
        return self._cache[domain]

    def single(self, domain: str, context: str, text: str) -> str:
        catalog = self._catalog(domain)
        return catalog.pgettext(context, text) if context else catalog.gettext(text)

    def plural(self, domain: str, context: str, singular: str, plural: str, n: int) -> str:
        catalog = self._catalog(domain)
        return catalog.npgettext(context, singular, plural, n) if context else catalog.ngettext(singular, plural, n)


_KDE_I18N_JS = r"""
(function (bridge) {
  function sub(s, a) { return String(s).replace(/%(\d+)/g, function (m, i) { var v = a[i - 1]; return v === undefined ? m : v; }); }
  var rest = function (args, from) { return Array.prototype.slice.call(args, from); };
  var g = {};
  g.i18n = function (t) { return sub(bridge.tr("", "", t), rest(arguments, 1)); };
  g.i18nc = function (c, t) { return sub(bridge.tr("", c, t), rest(arguments, 2)); };
  g.i18np = function (s, p, n) { return sub(bridge.trn("", "", s, p, n), [n].concat(rest(arguments, 3))); };
  g.i18ncp = function (c, s, p, n) { return sub(bridge.trn("", c, s, p, n), [n].concat(rest(arguments, 4))); };
  g.i18nd = function (d, t) { return sub(bridge.tr(d, "", t), rest(arguments, 2)); };
  g.i18ndc = function (d, c, t) { return sub(bridge.tr(d, c, t), rest(arguments, 3)); };
  g.i18ndp = function (d, s, p, n) { return sub(bridge.trn(d, "", s, p, n), [n].concat(rest(arguments, 4))); };
  g.i18ndcp = function (d, c, s, p, n) { return sub(bridge.trn(d, c, s, p, n), [n].concat(rest(arguments, 5))); };
  ["i18n", "i18nc", "i18np", "i18ncp", "i18nd", "i18ndc", "i18ndp", "i18ndcp"].forEach(function (k) { g["x" + k] = g[k]; });
  return g;
})
"""


def _kde_i18n(engine, context) -> None:
    """KDE's QML (the Get New window, Kirigami) calls i18n(), i18nd()... which KDE programs get from
    KLocalizedContext. Without them its texts and buttons stay empty, so they are provided here."""
    try:
        from PySide6.QtCore import QObject, Slot

        catalogs = _KdeCatalogs()

        class Bridge(QObject):
            @Slot(str, str, str, result=str)
            def tr(self, domain, context_, text):
                try:
                    return catalogs.single(domain, context_, text)
                except Exception:
                    return text

            @Slot(str, str, str, str, int, result=str)
            def trn(self, domain, context_, singular, plural, n):
                try:
                    return catalogs.plural(domain, context_, singular, plural, n)
                except Exception:
                    return singular if n == 1 else plural

        bridge = Bridge(engine)
        factory = engine.evaluate(_KDE_I18N_JS)
        functions = factory.call([engine.newQObject(bridge)])
        for name in ("i18n", "i18nc", "i18np", "i18ncp", "i18nd", "i18ndc", "i18ndp", "i18ndcp",
                     "xi18n", "xi18nc", "xi18np", "xi18ncp", "xi18nd", "xi18ndc", "xi18ndp", "xi18ndcp"):
            context.setContextProperty(name, functions.property(name))
    except Exception as exc:                       # the program works without them; only KDE's windows lose texts
        print(f"mainuan-aparencia: sem funções i18n do KDE ({exc})", file=sys.stderr)


def _locale_hints() -> list[str]:
    """Languages chosen in System Settings (plasma-localerc), for sessions that do not export LANGUAGE."""
    try:
        data = core.Env().read_config("plasma-localerc")
    except Exception:
        return []
    hints = [p for p in data.get("Translations", {}).get("LANGUAGE", "").split(":") if p]
    lang = data.get("Formats", {}).get("LANG", "")
    return hints + ([lang] if lang else [])


def main() -> int:
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", _pick_quick_style())
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication, QIcon
    try:                                  # widgets are only used to draw the previews of the application styles
        from PySide6.QtWidgets import QApplication as _Application
    except ImportError:
        _Application = QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    from PySide6.QtCore import QLocale

    from .backend import LayoutService, LookService, SystemService, Translator
    from .desktop import KWinTools, Login, Panels
    from .look import Look
    from .sddm import Sddm

    # Language: automatic, from the system (LANGUAGE, Qt UI languages, LC_ALL, LC_MESSAGES, LANG).
    i18n.set_language(i18n.detect(_locale_hints() + list(QLocale.system().uiLanguages())))

    app = _Application(sys.argv)
    app.setApplicationName("mainuan-aparencia")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("org.mainuan.Aparencia")
    logo = core.SHARE_DIR / "logoMainuan.png"
    app.setWindowIcon(QIcon.fromTheme("mainuan-aparencia", QIcon(str(logo))))
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    env = core.Env()
    appearance = core.Appearance(env)
    translator = Translator()
    system = SystemService(appearance)
    layouts = LayoutService(core.Layouts(env, appearance))
    look = LookService(Look(env, appearance), Panels(env), KWinTools(env, appearance), Login(env), system, Sddm(env))

    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("systemService", system)
    context.setContextProperty("layoutService", layouts)
    context.setContextProperty("layoutModel", layouts.layouts)
    context.setContextProperty("ui18n", translator)
    _kde_i18n(engine, context)
    context.setContextProperty("lookService", look)
    engine.load(QUrl.fromLocalFile(str(core.SHARE_DIR / "qml" / "Main.qml")))
    if not engine.rootObjects():
        print("mainuan-aparencia: não foi possível carregar a interface (módulos QML em falta?).", file=sys.stderr)
        return 1
    layouts.refresh()
    return app.exec()

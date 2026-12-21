"""Stage Win11OS and MacTahoe Liquid theme files into the package tree (system-wide /usr/share)."""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

# Usage: python3 tools/stage_themes.py <Win11OS-kde-main> <macos-tahoe-liquid-kde> <MacTahoeLiquidKde-Icons folder>
# Copies the theme files into package/usr/share. Run it only to refresh the themes; the repository
# already contains the staged files.
if len(sys.argv) != 4:
    sys.exit(__doc__ + "\nusage: stage_themes.py <Win11OS-kde-main> <macos-tahoe-liquid-kde> <icons-folder>")
PKG = Path(__file__).resolve().parent.parent / 'package'
SHARE = PKG / 'usr/share'
DOC = SHARE / 'doc/mainuan-aparencia/themes'
WIN = Path(sys.argv[1])
GH = Path(sys.argv[2])
OFF = GH / 'src/offline'
ICONS = Path(sys.argv[3])

def copytree(src, dst):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)

def strip_groups(text, groups, keys=()):
    """Remove whole [file][group] sections and single keys from a look-and-feel defaults file."""
    out, skip = [], False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('['):
            skip = s in groups
        if skip:
            continue
        if s.split('=', 1)[0] in keys:
            continue
        out.append(line)
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(out)).strip() + '\n'

NOTE = ("# Mainuan Aparência 2.1.0 (2026-12-19): copy modified for Mainuan. Icon, cursor and window-button\n"
        "# keys are handled by Mainuan Aparência (see /usr/share/doc/mainuan-aparencia/themes).\n")

# ------------------------------------------------------------------ Win11OS
for sub in ('aurorae/themes', 'color-schemes', 'Kvantum', 'plasma/desktoptheme', 'plasma/look-and-feel', 'wallpapers'):
    (SHARE / sub).mkdir(parents=True, exist_ok=True)
for d in (WIN / 'aurorae').iterdir():
    copytree(d, SHARE / 'aurorae/themes' / d.name)
for f in (WIN / 'color-schemes').glob('*.colors'):
    shutil.copy2(f, SHARE / 'color-schemes' / f.name)
for d in (WIN / 'Kvantum').iterdir():
    copytree(d, SHARE / 'Kvantum' / d.name)
for d in (WIN / 'plasma/desktoptheme').iterdir():
    copytree(d, SHARE / 'plasma/desktoptheme' / d.name)
for d in (WIN / 'plasma/look-and-feel').iterdir():
    if not d.is_dir():
        continue
    dst = SHARE / 'plasma/look-and-feel' / d.name
    copytree(d, dst)
    meta = json.loads((dst / 'metadata.json').read_text())
    meta.pop('X-KPackage-Dependencies', None)           # no downloads from the KDE store when applied
    (dst / 'metadata.json').write_text(json.dumps(meta, ensure_ascii=False, indent=4) + '\n')
    md = dst / 'metadata.desktop'
    if md.is_file():
        md.write_text('\n'.join(l for l in md.read_text().splitlines() if not l.startswith('X-KPackage-Dependencies')) + '\n')
    defaults = dst / 'contents/defaults'
    # The Win11 icon theme and Win10OS/ArcDusk cursors are separate projects that are not installed: keep the
    # user's icons and cursor; window buttons stay as the user has them (KDE default: on the right).
    defaults.write_text(NOTE + strip_groups(defaults.read_text(), {'[kcminputrc][Mouse]', '[kdeglobals][Icons]'},
                                            ('ButtonsOnLeft', 'ButtonsOnRight')))
win_doc = DOC / 'Win11OS-kde'
win_doc.mkdir(parents=True, exist_ok=True)
for f in ('LICENSE', 'AUTHORS', 'README.md'):
    shutil.copy2(WIN / f, win_doc / f)

# ------------------------------------------------------------------ MacTahoe Liquid KDE
sys.path.insert(0, str(GH / 'src/scripts'))
try:
    from window_controls import assemble_aurorae
except Exception as exc:                 # fall back to the same steps done by hand
    print('assemble_aurorae import failed:', exc)
    assemble_aurorae = None
for mode in ('Dark', 'Light'):
    name = f'MacTahoeLiquidKde-{mode}'
    dst = SHARE / 'aurorae/themes' / name
    if dst.exists():
        shutil.rmtree(dst)
    if assemble_aurorae:
        assemble_aurorae(OFF / 'aurorae', dst, mode, 'MacTahoe')
    else:
        dst.mkdir(parents=True)
        shutil.copy2(OFF / 'aurorae' / name / 'decoration.svg', dst / 'decoration.svg')
        shutil.copy2(OFF / 'aurorae' / f'{name}rc', dst / f'{name}rc')
        for icon in (OFF / 'aurorae' / f'icons-{mode}').glob('*.svg'):
            shutil.copy2(icon, dst / icon.name)
        for fn in ('metadata.desktop', 'metadata.json'):
            (dst / fn).write_text((OFF / 'aurorae' / fn).read_text().replace('theme_name', name))
    copytree(OFF / 'plasma-theme' / name, SHARE / 'plasma/desktoptheme' / name)
for f in (OFF / 'color-schemes').glob('*.colors'):
    shutil.copy2(f, SHARE / 'color-schemes' / f.name)
copytree(OFF / 'kvantum/mac-tahoe-liquid-kde', SHARE / 'Kvantum/mac-tahoe-liquid-kde')
# Kvantum looks for <theme>/<theme>.kvconfig: give the dark skin its own folder.
dark = SHARE / 'Kvantum/mac-tahoe-liquid-kdeDark'
dark.mkdir(exist_ok=True)
for f in (SHARE / 'Kvantum/mac-tahoe-liquid-kde').glob('mac-tahoe-liquid-kdeDark.*'):
    shutil.move(str(f), dark / f.name)
for mode in ('Dark', 'Light'):
    src = OFF / 'look-and-feel' / f'MacTahoeLiquidKde-{mode}'
    meta = json.loads((src / 'metadata.json').read_text())
    dst = SHARE / 'plasma/look-and-feel' / meta['KPlugin']['Id']
    copytree(src, dst)
    shutil.rmtree(dst / 'contents/layouts', ignore_errors=True)    # its panels need plasmoids that are not shipped
    defaults = dst / 'contents/defaults'
    text = strip_groups(defaults.read_text(), set(), ('ButtonsOnLeft', 'ButtonsOnRight'))
    text = text.replace('widgetStyle=MacTahoe', 'widgetStyle=Breeze')      # the MacTahoe Qt style is a native build
    defaults.write_text(NOTE + text)
with tempfile.TemporaryDirectory() as tmp:
    import tarfile, zstandard
    with open(OFF / 'cursors/MacTahoeLiquidKde-Cursors.tar.zst', 'rb') as fh:
        with zstandard.ZstdDecompressor().stream_reader(fh) as reader:
            with tarfile.open(fileobj=reader, mode='r|') as tar:
                tar.extractall(tmp, filter='tar')
    for name in ('MacTahoeLiquidKde', 'MacTahoeLiquidKde-Dark'):
        copytree(Path(tmp) / name, SHARE / 'icons' / name)
for name in ('MacTahoeLiquidKde-Icons', 'MacTahoeLiquidKde-Icons-dark'):
    copytree(ICONS / name, SHARE / 'icons' / name)
mac_doc = DOC / 'macos-tahoe-liquid-kde'
mac_doc.mkdir(parents=True, exist_ok=True)
for f in ('LICENSE', 'NOTICE', 'LICENSING.md', 'THIRD_PARTY_NOTICES.md', 'VERSION'):
    shutil.copy2(GH / f, mac_doc / f)
copytree(GH / 'LICENSES', mac_doc / 'LICENSES')
print('staged')

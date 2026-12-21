#!/usr/bin/env python3
"""Illustrated previews for the launchers that have no screenshot of their own.

usage: draw_launcher_previews.py <output folder>

Each picture is a drawing (not a screenshot) of the launcher's layout: a desktop, its panel and the
open menu, in the 640x400 size the other previews use. Launchers with a real screenshot in their
project (Tahoe Launcher, Fenestra Menu 11, Plasma Drawer) are not drawn here.
"""
import math
import sys
from pathlib import Path

import cairocffi as cairo

W, H = 640, 400
PALETTE = ["#e8524a", "#f2a33a", "#f4d03f", "#58c46a", "#2fb5c9", "#3d8fe0", "#7a6ae0", "#c85cc7", "#8a94a6"]


def rgb(hexa: str, a: float = 1.0):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def rrect(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def fill(cr, color, a=1.0):
    cr.set_source_rgba(*rgb(color, a))
    cr.fill()


def box(cr, x, y, w, h, r, color, a=1.0):
    rrect(cr, x, y, w, h, r)
    fill(cr, color, a)


def outline(cr, x, y, w, h, r, color, a=1.0, width=1.0):
    rrect(cr, x + .5, y + .5, w - 1, h - 1, r)
    cr.set_source_rgba(*rgb(color, a))
    cr.set_line_width(width)
    cr.stroke()


def app_icon(cr, x, y, s, i, round_=False):
    color = PALETTE[i % len(PALETTE)]
    if round_:
        cr.arc(x + s / 2, y + s / 2, s / 2, 0, 2 * math.pi)
        fill(cr, color)
    else:
        box(cr, x, y, s, s, s * 0.24, color)
    box(cr, x + s * .3, y + s * .3, s * .4, s * .4, s * .1, "#ffffff", .85)


def text_line(cr, x, y, w, h=6, color="#ffffff", a=.75):
    box(cr, x, y, w, h, h / 2, color, a)


def desktop(cr, panel="bottom", dark=True):
    grad = cairo.LinearGradient(0, 0, W, H)
    grad.add_color_stop_rgb(0, *rgb("#0d3b4f")[:3])
    grad.add_color_stop_rgb(.55, *rgb("#14707a")[:3])
    grad.add_color_stop_rgb(1, *rgb("#1d2b45")[:3])
    cr.set_source(grad)
    cr.paint()
    for cx, cy, rad, col, a in ((520, 80, 170, "#2fb5c9", .18), (90, 330, 200, "#7a6ae0", .14)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, rad)
        rg.add_color_stop_rgba(0, *rgb(col, a))
        rg.add_color_stop_rgba(1, *rgb(col, 0))
        cr.set_source(rg)
        cr.paint()
    if panel == "bottom":
        box(cr, 0, H - 34, W, 34, 0, "#15181f", .92)
        return (8, H - 30, 26)          # launcher button position
    return None


def launcher_button(cr, x, y, s, color="#2fb5c9"):
    cr.arc(x + s / 2, y + s / 2, s / 2, 0, 2 * math.pi)
    fill(cr, color)
    box(cr, x + s * .3, y + s * .3, s * .4, s * .4, 2, "#ffffff", .9)


def panel_tasks(cr, start=48, centre=False, count=6):
    s, gap = 22, 10
    total = count * (s + gap)
    x0 = (W - total) / 2 if centre else start
    for i in range(count):
        app_icon(cr, x0 + i * (s + gap), H - 28, s, i + 2)
    text_line(cr, W - 70, H - 21, 50, 8, "#ffffff", .7)


def search(cr, x, y, w, h=24, light=False):
    box(cr, x, y, w, h, h / 2, "#ffffff" if light else "#ffffff", .9 if light else .10)
    cr.arc(x + 14, y + h / 2, 5, 0, 2 * math.pi)
    cr.set_source_rgba(*rgb("#7c8594" if light else "#cfd6e0"))
    cr.set_line_width(1.6)
    cr.stroke()
    text_line(cr, x + 26, y + h / 2 - 3, w * .35, 6, "#7c8594" if light else "#ffffff", .5)


def power_row(cr, x, y, n=3, color="#ffffff", a=.7):
    for i in range(n):
        cr.arc(x + i * 22, y, 7, 0, 2 * math.pi)
        cr.set_source_rgba(*rgb(color, a))
        cr.set_line_width(1.8)
        cr.stroke()


# ---------------------------------------------------------------------------------------- launchers
def kickoff(cr):
    bx, by, bs = desktop(cr)
    panel_tasks(cr)
    x, y, w, h = 8, 52, 330, 308
    box(cr, x, y, w, h, 10, "#232831", .97)
    cr.arc(x + 26, y + 26, 13, 0, 2 * math.pi)
    fill(cr, "#5e81ac")
    text_line(cr, x + 46, y + 22, 80, 8)
    search(cr, x + 150, y + 14, 168)
    cats = 7
    for i in range(cats):
        yy = y + 56 + i * 30
        if i == 0:
            box(cr, x + 8, yy - 6, 118, 26, 5, "#2fb5c9", .35)
        app_icon(cr, x + 14, yy, 14, i + 4, round_=False)
        text_line(cr, x + 36, yy + 4, 70 - (i % 3) * 10)
    cr.rectangle(x + 132, y + 50, 1, h - 92)
    fill(cr, "#ffffff", .1)
    for i in range(7):
        yy = y + 56 + i * 30
        app_icon(cr, x + 144, yy, 18, i)
        text_line(cr, x + 170, yy + 6, 90 + (i % 2) * 30)
    box(cr, x, y + h - 38, w, 38, 0, "#1b1f26", .9)
    text_line(cr, x + 14, y + h - 22, 60, 7, "#ffffff", .6)
    power_row(cr, x + w - 64, y + h - 19)
    launcher_button(cr, bx, by, bs)
    box(cr, bx - 2, by - 2, bs + 4, bs + 4, 6, "#2fb5c9", .25)


def kicker(cr):
    bx, by, bs = desktop(cr)
    panel_tasks(cr)
    x, y, w, h = 8, 110, 200, 250
    box(cr, x, y, w, h, 6, "#232831", .97)
    for i in range(8):
        yy = y + 10 + i * 29
        if i == 2:
            box(cr, x + 4, yy - 4, w - 8, 26, 4, "#2fb5c9", .4)
        app_icon(cr, x + 12, yy, 18, i + 3)
        text_line(cr, x + 38, yy + 6, 80 + (i % 3) * 18)
        cr.move_to(x + w - 16, yy + 5)
        cr.line_to(x + w - 11, yy + 9)
        cr.line_to(x + w - 16, yy + 13)
        cr.set_source_rgba(1, 1, 1, .6)
        cr.set_line_width(1.5)
        cr.stroke()
    sx, sy = x + w + 2, y + 62
    box(cr, sx, sy, 190, 190, 6, "#262c36", .98)
    for i in range(6):
        yy = sy + 10 + i * 29
        app_icon(cr, sx + 12, yy, 18, i)
        text_line(cr, sx + 38, yy + 6, 100 + (i % 2) * 20)
    search(cr, x, y - 32, w, 26)
    launcher_button(cr, bx, by, bs)


def dashboard(cr):
    desktop(cr, panel=None)
    cr.rectangle(0, 0, W, H)
    fill(cr, "#0b0f16", .72)
    search(cr, W / 2 - 150, 22, 300, 28)
    s, gx, gy = 40, 78, 76
    for r in range(4):
        for c in range(6):
            x, y = 52 + c * gx, 80 + r * gy
            app_icon(cr, x, y, s, r * 6 + c)
            text_line(cr, x - 4, y + s + 10, s + 8, 6, "#ffffff", .6)
    for i in range(9):
        yy = 80 + i * 30
        text_line(cr, W - 120, yy, 80 - (i % 3) * 12, 7, "#ffffff", .9 if i == 0 else .55)
    cr.rectangle(W - 138, 74, 1, 270)
    fill(cr, "#ffffff", .15)


def deepin_classic(cr):
    bx, by, bs = desktop(cr)
    panel_tasks(cr)
    x, y, w, h = 8, 46, 420, 314
    box(cr, x, y, w, h, 12, "#1e2230", .95)
    search(cr, x + 14, y + 14, w - 28, 26)
    # left: category column
    for i in range(8):
        yy = y + 58 + i * 26
        if i == 1:
            box(cr, x + 10, yy - 5, 110, 22, 6, "#0081ff", .55)
        cr.arc(x + 22, yy + 6, 6, 0, 2 * math.pi)
        fill(cr, PALETTE[(i + 5) % 9])
        text_line(cr, x + 36, yy + 3, 60 + (i % 3) * 12)
    cr.rectangle(x + 128, y + 52, 1, h - 96)
    fill(cr, "#ffffff", .1)
    # right: app list in two columns
    for c in range(2):
        for i in range(8):
            xx, yy = x + 140 + c * 136, y + 56 + i * 28
            app_icon(cr, xx, yy, 20, i + c * 3)
            text_line(cr, xx + 28, yy + 7, 70 + (i % 2) * 18)
    box(cr, x, y + h - 40, w, 40, 0, "#171a25", .9)
    cr.arc(x + 26, y + h - 20, 11, 0, 2 * math.pi)
    fill(cr, "#5e81ac")
    text_line(cr, x + 44, y + h - 23, 70)
    power_row(cr, x + w - 70, y + h - 20)
    launcher_button(cr, bx, by, bs, "#0081ff")


def menu11(cr, accent="#3d8fe0", title_rows=True):
    desktop(cr)
    panel_tasks(cr, centre=True, count=7)
    launcher_button(cr, (W - 7 * 32) / 2 - 34, H - 30, 26, accent)
    x, y, w, h = W / 2 - 170, 30, 340, 330
    box(cr, x, y, w, h, 12, "#262a33", .97)
    search(cr, x + 18, y + 16, w - 36, 26)
    text_line(cr, x + 22, y + 58, 50, 8, "#ffffff", .9)
    box(cr, x + w - 80, y + 54, 58, 16, 8, "#ffffff", .12)
    for r in range(3):
        for c in range(6):
            xx, yy = x + 26 + c * 50, y + 82 + r * 52
            app_icon(cr, xx, yy, 26, r * 6 + c)
            text_line(cr, xx - 4, yy + 32, 34, 5, "#ffffff", .5)
    if title_rows:
        text_line(cr, x + 22, y + 244, 90, 8, "#ffffff", .9)
        for i in range(2):
            for c in range(2):
                xx, yy = x + 22 + c * 150, y + 264 + i * 26
                box(cr, xx, yy, 18, 18, 4, "#ffffff", .25)
                text_line(cr, xx + 26, yy + 3, 90, 6)
                text_line(cr, xx + 26, yy + 12, 50, 4, "#ffffff", .4)
    box(cr, x, y + h - 30, w, 30, 0, "#1f232b", .9)
    cr.arc(x + 26, y + h - 15, 9, 0, 2 * math.pi)
    fill(cr, "#5e81ac")
    text_line(cr, x + 42, y + h - 18, 60)
    power_row(cr, x + w - 24, y + h - 15, 1)


def start_next(cr):
    desktop(cr)
    panel_tasks(cr, centre=True, count=7)
    launcher_button(cr, (W - 7 * 32) / 2 - 34, H - 30, 26, "#2fb5c9")
    x, y, w, h = W / 2 - 200, 34, 400, 324
    box(cr, x, y, w, h, 14, "#20242d", .96)
    # left rail: user and shortcuts
    box(cr, x, y, 58, h, 14, "#191c24", .95)
    cr.arc(x + 29, y + 30, 14, 0, 2 * math.pi)
    fill(cr, "#5e81ac")
    for i in range(5):
        box(cr, x + 19, y + 70 + i * 34, 20, 20, 5, "#ffffff", .22)
    power_row(cr, x + 29, y + h - 24, 1)
    search(cr, x + 72, y + 16, w - 88, 26)
    text_line(cr, x + 74, y + 58, 60, 8, "#ffffff", .9)
    for r in range(3):
        for c in range(5):
            xx, yy = x + 82 + c * 62, y + 80 + r * 60
            app_icon(cr, xx, yy, 32, r * 5 + c + 1)
            text_line(cr, xx - 2, yy + 38, 36, 5, "#ffffff", .5)
    text_line(cr, x + 74, y + 268, 70, 8, "#ffffff", .9)
    for c in range(3):
        box(cr, x + 74 + c * 104, y + 286, 96, 24, 6, "#ffffff", .08)
        box(cr, x + 80 + c * 104, y + 291, 14, 14, 3, PALETTE[c + 4])
        text_line(cr, x + 100 + c * 104, y + 295, 52, 6)


def windows7(cr):
    bx, by, bs = desktop(cr)
    box(cr, 0, H - 34, W, 34, 0, "#1c3550", .92)
    panel_tasks(cr, start=56)
    x, y, w, h = 4, 60, 380, 300
    box(cr, x, y, w, h, 8, "#2a4d6e", .92)
    outline(cr, x, y, w, h, 8, "#9fc4e8", .6, 1.2)
    # left white list
    box(cr, x + 8, y + 8, 220, h - 16, 4, "#f6f8fb")
    for i in range(8):
        yy = y + 18 + i * 28
        app_icon(cr, x + 16, yy, 20, i)
        text_line(cr, x + 44, yy + 7, 90 + (i % 3) * 20, 6, "#2b2f36", .75)
    cr.rectangle(x + 14, y + h - 64, 208, 1)
    fill(cr, "#c9d3de")
    text_line(cr, x + 18, y + h - 52, 80, 6, "#2b2f36", .7)
    search(cr, x + 14, y + h - 38, 208, 22, light=True)
    # right column
    cr.arc(x + 300, y + 34, 22, 0, 2 * math.pi)
    fill(cr, "#ffffff", .9)
    cr.arc(x + 300, y + 34, 18, 0, 2 * math.pi)
    fill(cr, "#e0913a")
    for i in range(8):
        text_line(cr, x + 246, y + 74 + i * 24, 70 + (i % 2) * 20, 7, "#ffffff", .85)
    box(cr, x + 246, y + h - 34, 70, 22, 4, "#b8d4ef", .85)
    text_line(cr, x + 256, y + h - 26, 40, 6, "#2b2f36", .8)
    box(cr, x + 318, y + h - 34, 22, 22, 4, "#b8d4ef", .85)
    # the start orb
    rg = cairo.RadialGradient(26, H - 17, 2, 26, H - 17, 18)
    rg.add_color_stop_rgb(0, *rgb("#9ee7ff")[:3])
    rg.add_color_stop_rgb(1, *rgb("#1f6fb8")[:3])
    cr.arc(26, H - 17, 17, 0, 2 * math.pi)
    cr.set_source(rg)
    cr.fill()
    for i, col in enumerate(("#f25022", "#7fba00", "#00a4ef", "#ffb900")):
        box(cr, 19 + (i % 2) * 8, H - 24 + (i // 2) * 8, 6.5, 6.5, 1, col)


def orbit(cr):
    desktop(cr, panel=None)
    box(cr, 0, 0, W, 26, 0, "#15181f", .9)
    launcher_button(cr, 6, 3, 20)
    text_line(cr, W - 70, 10, 50, 7, "#ffffff", .7)
    box(cr, 0, 26, 52, H - 26, 0, "#15181f", .85)
    for i in range(7):
        app_icon(cr, 13, 40 + i * 40, 26, i + 2)
    # the menu: a ring of applications around the search
    cx, cy, rad = 340, 210, 130
    cr.arc(cx, cy, rad + 46, 0, 2 * math.pi)
    fill(cr, "#1e2230", .9)
    cr.arc(cx, cy, rad, 0, 2 * math.pi)
    cr.set_source_rgba(1, 1, 1, .12)
    cr.set_line_width(2)
    cr.stroke()
    for i in range(12):
        ang = i * 2 * math.pi / 12 - math.pi / 2
        app_icon(cr, cx + rad * math.cos(ang) - 17, cy + rad * math.sin(ang) - 17, 34, i, round_=True)
    cr.arc(cx, cy, 56, 0, 2 * math.pi)
    fill(cr, "#2a3040")
    cr.arc(cx, cy - 10, 16, 0, 2 * math.pi)
    fill(cr, "#5e81ac")
    text_line(cr, cx - 30, cy + 14, 60, 7)
    power_row(cr, cx - 22, cy + 32, 3)


DRAWINGS = {
    "org.kde.plasma.kickoff": kickoff,
    "org.kde.plasma.kicker": kicker,
    "org.kde.plasma.kickerdash": dashboard,
    "DeepinMenu.Classic": deepin_classic,
    "menu.11.next": menu11,
    "Start.Next.Menu": start_next,
    "Windows7StartMenu4KDE": windows7,
    "Orbit.Start.Menu": orbit,
}


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for ident, draw in DRAWINGS.items():
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        cr = cairo.Context(surface)
        cr.set_antialias(cairo.ANTIALIAS_BEST)
        draw(cr)
        png = out / f"{ident}.png"
        surface.write_to_png(str(png))
        import subprocess                      # JPEG like the screenshots of the other launchers
        subprocess.run(["convert", str(png), "-quality", "86", str(out / f"{ident}.jpg")], check=True)
        png.unlink()
        print("drawn", ident)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

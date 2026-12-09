"""Процедурная генерация спрайтов игры «Астероиды» (лаб. 3.4).

Спрайты рисуются средствами Pillow при старте программы:
корабль в двух состояниях (двигатели выкл/вкл), астероиды
трёх размеров, предповёрнутые на ANG_BUCKETS углов, их
полупрозрачные копии для динамического фона, кадры анимации
взрыва, сердечко для отображения жизней. Статичный звёздный
фон генерируется под конкретный размер поля через
SpriteBank.make_starfield(w, h).
"""

import math
import random

from PIL import Image, ImageDraw, ImageTk

import config as cfg


def _rotate_bank(base, buckets):
    """Вернуть список поворотов base под экранные углы.

    Аргументы:
        base -- исходное изображение (RGBA, квадрат);
        buckets -- количество предвычисляемых углов.
    """
    step = 360.0 / buckets
    return [base.rotate(-i * step, resample=Image.BICUBIC)
            for i in range(buckets)]


def _ship_base(thrust):
    """Нарисовать корабль, направленный вдоль оси +x.

    Аргумент thrust -- True добавить пламя двигателей.
    """
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if thrust:
        d.polygon([(12, 26), (2, 32), (12, 38)], fill=cfg.COLOR_FLAME)
    d.polygon([(54, 32), (10, 20), (16, 32), (10, 44)],
              fill=cfg.COLOR_SHIP, outline=cfg.COLOR_CRATER)
    return img


def _rock_base(size):
    """Нарисовать астероид размера size (0..2) с кратерами."""
    side = cfg.ROCK_CANVAS[size]
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = side / 2
    r = cfg.ROCK_RADII[size] * 0.85
    pts = []
    for i in range(10):
        a = i * math.tau / 10
        rr = r * random.uniform(0.8, 1.15)
        pts.append((c + math.cos(a) * rr, c + math.sin(a) * rr))
    d.polygon(pts, fill=cfg.COLOR_ROCK, outline=cfg.COLOR_CRATER)
    for _ in range(2):
        ex = random.uniform(c - r / 2, c + r / 2)
        ey = random.uniform(c - r / 2, c + r / 2)
        er = random.uniform(1.5, max(2.0, r / 4))
        d.ellipse([ex - er, ey - er, ex + er, ey + er],
                  fill=cfg.COLOR_CRATER)
    return img


def _ghost(base):
    """Полупрозрачная копия спрайта для динамического фона."""
    g = base.copy()
    g.putalpha(g.getchannel("A").point(lambda v: v * 32 // 100))
    return g


def _boom_frame(frame):
    """Кадр анимации взрыва: кольцо, осколки, ядро."""
    side, c = 72, 36
    u = frame / (cfg.BOOM_FRAMES - 1)
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = tuple(int(cfg.COLOR_BOOM[i] +
                    (cfg.COLOR_BOOM_HOT[i] - cfg.COLOR_BOOM[i]) * u)
                for i in range(3))
    alpha = int(255 * (1 - 0.75 * u))
    r = 8 + 26 * u
    d.ellipse([c - r, c - r, c + r, c + r], outline=col + (alpha,))
    d.ellipse([c - r + 2, c - r + 2, c + r - 2, c + r - 2],
              outline=col + (alpha,))
    for i in range(8):
        a = i * math.tau / 8 + 0.3
        r0, r1 = 6 + 18 * u, 12 + 26 * u
        d.line([c + math.cos(a) * r0, c + math.sin(a) * r0,
                c + math.cos(a) * r1, c + math.sin(a) * r1],
               fill=col + (alpha,), width=2)
    if u < 0.6:
        cr = 9 * (1 - u) + 2
        d.ellipse([c - cr, c - cr, c + cr, c + cr],
                  fill=(255, 255, 255, int(255 * (1 - u))))
    return img


def _heart_base(size, color):
    """Нарисовать сердечко по параметрическому уравнению сердца.

    Аргументы:
        size -- сторона изображения, px;
        color -- RGB-кортеж цвета заливки.
    Точки уравнения автоцентрируются и масштабируются, поэтому
    спрайт корректен при любом size.
    """
    raw = []
    for i in range(120):
        t = i * math.tau / 120
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        raw.append((x, y))
    xs = [p[0] for p in raw]
    ys = [p[1] for p in raw]
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    scale = (size - 2) / max(maxx - minx, maxy - miny)
    cx = (minx + maxx) / 2
    cy = (miny + maxy) / 2
    pts = [(size / 2 + (x - cx) * scale,
            size / 2 - (y - cy) * scale) for x, y in raw]
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(img).polygon(pts, fill=color)
    return img


def _starfield(w, h):
    """Статичный фон заданного размера: небо со звёздами и туманностями."""
    img = Image.new("RGB", (w, h), cfg.COLOR_BG)
    d = ImageDraw.Draw(img)
    for _ in range(3):
        x = random.uniform(0, w)
        y = random.uniform(0, h)
        r = random.uniform(90, 160)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(10, 16, 34))
    for _ in range(cfg.STAR_COUNT):
        x = random.uniform(0, w)
        y = random.uniform(0, h)
        b = random.uniform(0.25, 1.0)
        col = tuple(int(v * b) for v in cfg.COLOR_STAR)
        r = random.choice((0.5, 0.5, 1.0, 1.5))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    return img


class SpriteBank:
    """Хранилище всех спрайтов игры с выдачей кадров по углу.

    Методы:
        ship(thrust, angle)  -- кадр корабля;
        rock(size, angle)    -- кадр астероида;
        ghost(size)          -- полупрозрачный астероид фона;
        boom(frame)          -- кадр взрыва;
        heart()              -- спрайт сердечка;
        make_starfield(w, h) -- статичный фон под размер поля.
    """

    def __init__(self, master):
        self._master = master
        buckets = cfg.ANG_BUCKETS
        self._ship = []
        for thrust in (False, True):
            bank = _rotate_bank(_ship_base(thrust), buckets)
            self._ship.append([ImageTk.PhotoImage(i, master=master)
                               for i in bank])
        self._rocks = []
        self._ghosts = []
        for size in range(3):
            base = _rock_base(size)
            bank = _rotate_bank(base, buckets)
            self._rocks.append([ImageTk.PhotoImage(i, master=master)
                                for i in bank])
            self._ghosts.append(ImageTk.PhotoImage(_ghost(base),
                                                   master=master))
        self._boom = [ImageTk.PhotoImage(_boom_frame(f), master=master)
                      for f in range(cfg.BOOM_FRAMES)]
        self._heart = ImageTk.PhotoImage(
            _heart_base(cfg.HEART_SIZE, cfg.COLOR_HEART), master=master)

    def make_starfield(self, w, h):
        """Сгенерировать статичный фон под текущий размер поля."""
        return ImageTk.PhotoImage(_starfield(w, h), master=self._master)

    @staticmethod
    def _bucket(angle):
        """Индекс предвычисленного угла для экранного угла angle."""
        step = math.tau / cfg.ANG_BUCKETS
        return int((angle % math.tau) / step) % cfg.ANG_BUCKETS

    def ship(self, thrust, angle):
        """Кадр корабля: состояние thrust, ориентация angle."""
        return self._ship[thrust][self._bucket(angle)]

    def rock(self, size, angle):
        """Кадр астероида размера size с ориентацией angle."""
        return self._rocks[size][self._bucket(angle)]

    def ghost(self, size):
        """Полупрозрачный астероид фона размера size."""
        return self._ghosts[size]

    def boom(self, frame):
        """Кадр анимации взрыва номер frame."""
        return self._boom[frame]

    def heart(self):
        """Спрайт сердечка для отображения жизней."""
        return self._heart

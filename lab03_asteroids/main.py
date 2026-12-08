"""
Лабораторная работа №3. Простые игры. Вариант: «Простые астероиды».

Классическая аркада Asteroids (Atari, 1979):
  - корабль вращается, ускоряется тягой с инерцией, стреляет;
  - астероиды трёх размеров: крупный -> два средних -> два мелких -> исчезают;
  - экран тороидальный (вылетел за край — появился с противоположного);
  - очки: 20 / 50 / 100 за астероиды, 200 за тарелку, +жизнь каждые 10000;
  - волны: с каждой волной больше астероидов и выше их скорость;
  - со 2-й волны появляется летающая тарелка, стреляющая в корабль;
  - гиперпрыжок (Shift) — телепорт с короткой неуязвимостью и перезарядкой;
  - 3 жизни (зависит от сложности), взрыв корабля, возрождение с мерцанием.

Технические решения:
  - ООП: Ship, Asteroid, Bullet, Saucer, Particle, Pop, Sfx, Game;
  - физика — полунеявный метод Эйлера, независимый от FPS (dt- clamp);
  - столкновения — окружности (квадрат расстояния, без sqrt);
  - звук — WAV синтезируется модулем wave при старте (выстрел, взрывы,
    «сердцебиение» с ускорением, тарелка), воспроизведение paplay/aplay
    (Linux) или winsound (Windows); при отсутствии плеера — тихий режим;
  - рекорд сохраняется в ~/.cache/lab03_asteroids_hi.txt.

Управление (работает и в русской раскладке):
  Left/Right или A/D (Ф/В) — поворот
  Up или W (Ц)             — тяга
  Space                    — огонь
  Shift или H (Р)          — гиперпрыжок
  P (З)                    — пауза
  M (Ь)                    — звук вкл/выкл
  1/2/3                    — сложность в меню
  Enter                    — старт / заново
  Esc                      — выход
"""

import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
import tkinter as tk
from pathlib import Path

# ------------------------------- палитра ------------------------------------

BG = "#05070f"
PANEL = "#0b1020"
FIELD = "#141d33"
TEXT = "#c7d3ee"
DIM = "#5a6b8c"
ACCENT = "#4cc9f0"     # циан — корабль-союзник, UI
HOT = "#f72585"        # маджента — враг (тарелка, её снаряды)
AMBER = "#ffb703"      # янтарь — очки, призыв к действию
GREEN = "#3ddc97"      # успех — рекорд, звук
ORANGE = "#ff6b35"     # пламя тяги
SHIP_C = "#e8f1ff"     # корпус корабля
ROCK = "#8fa3c7"       # камень астероидов


def hex2rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


BG_RGB = hex2rgb(BG)
AMBER_RGB = hex2rgb(AMBER)
ACCENT_RGB = hex2rgb(ACCENT)
SHIP_RGB = hex2rgb(SHIP_C)
ORANGE_RGB = hex2rgb(ORANGE)
HOT_RGB = hex2rgb(HOT)


def mix(a, b, u):
    u = max(0.0, min(1.0, u))
    return tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3))


def fmt(c):
    return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"


def rot(px, py, a):
    c, s = math.cos(a), math.sin(a)
    return px * c - py * s, px * s + py * c


# ------------------------------- параметры ----------------------------------

FRAME_MS = 16
TURN = 4.4                 # рад/с
THRUST = 430.0             # px/s^2
DRAG = 0.65                # затухание скорости корабля
MAX_V = 430.0
BULLET_V = 640.0
BULLET_TTL = 0.95
FIRE_CD = 0.22
MAX_BULLETS = 4
HYPER_CD = 3.0
RESPAWN_DELAY = 1.6
INVULN = 2.5
EXTRA_LIFE = 10000
SHIP_R = 11                # хитбокс меньше визуала — прощающий

AST = {3: dict(r=46, score=20, sp=(35, 80)),
       2: dict(r=25, score=50, sp=(55, 120)),
       1: dict(r=13, score=100, sp=(85, 170))}

DIFFS = [("ЛЁГКАЯ", 5, 0.85, 26.0),
         ("НОРМАЛЬНАЯ", 3, 1.00, 20.0),
         ("ХАРДКОР", 2, 1.18, 14.0)]

HI_PATH = Path.home() / ".cache" / "lab03_asteroids_hi.txt"


def load_hi():
    try:
        return int(HI_PATH.read_text().strip())
    except (OSError, ValueError):
        return 0


def save_hi(v):
    try:
        HI_PATH.parent.mkdir(parents=True, exist_ok=True)
        HI_PATH.write_text(str(v))
    except OSError:
        pass


# --------------------------------- звук -------------------------------------

RATE = 22050


def _sweep(dur, f0, f1, vol, shape="sq"):
    out, ph, n = [], 0.0, int(RATE * dur)
    for i in range(n):
        u = i / n
        ph += 2 * math.pi * (f0 + (f1 - f0) * u) / RATE
        s = math.sin(ph)
        if shape == "sq":
            s = 1.0 if s > 0 else -1.0
        out.append(s * vol * (1 - u))
    return out


def _tone(f, dur, vol):
    return [math.sin(2 * math.pi * f * i / RATE) * vol * (1 - i / (RATE * dur)) ** 2
            for i in range(int(RATE * dur))]


def _noise(dur, vol, k):
    out, v, n = [], 0.0, int(RATE * dur)
    for i in range(n):
        u = i / n
        v = v * k + random.uniform(-1, 1) * (1 - k)
        out.append(v * vol * (1 - u) ** 1.5)
    return out


class Sfx:
    """Синтез ретро-звуков в WAV (stdlib wave) + асинхронное воспроизведение."""

    def __init__(self):
        self.enabled = False
        self.muted = False
        self.player = None
        self.dir = None
        self.procs = []
        self.sounds = {}
        self._win = None
        if sys.platform == "win32":
            try:
                import winsound
                self._win = winsound
                self.player = "win"
            except ImportError:
                return
        else:
            for p in ("paplay", "aplay"):
                if shutil.which(p):
                    self.player = p
                    break
            if not self.player:
                return
        self.dir = tempfile.mkdtemp(prefix="lab03_sfx_")
        self._build()
        self.enabled = True

    def _write(self, name, samples):
        path = os.path.join(self.dir, name + ".wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(b"".join(
                struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767))
                for s in samples))
        self.sounds[name] = path

    def _build(self):
        self._write("shoot", _sweep(0.12, 950, 240, 0.5))
        self._write("eshoot", _sweep(0.14, 480, 160, 0.35))
        self._write("bang3", _noise(0.50, 0.9, 0.78))
        self._write("bang2", _noise(0.34, 0.75, 0.55))
        self._write("bang1", _noise(0.22, 0.6, 0.32))
        self._write("die", _noise(0.7, 0.9, 0.6) + _sweep(0.6, 320, 50, 0.5))
        self._write("thrust", _noise(0.16, 0.4, 0.86))
        self._write("beat_a", _tone(58, 0.11, 0.7))
        self._write("beat_b", _tone(46, 0.11, 0.7))
        self._write("hyper", _sweep(0.2, 180, 1300, 0.45, "sin"))
        self._write("extra", _tone(523, 0.1, 0.5) + _tone(659, 0.1, 0.5)
                    + _tone(784, 0.16, 0.5))
        self._write("wave", _tone(392, 0.13, 0.5) + _tone(587, 0.18, 0.5))
        self._write("saucer", _sweep(0.06, 640, 640, 0.3)
                    + _sweep(0.06, 860, 860, 0.3))

    def play(self, name):
        if not self.enabled or self.muted:
            return
        self.procs = [p for p in self.procs if p.poll() is None]
        if len(self.procs) >= 8:
            return
        path = self.sounds.get(name)
        if not path:
            return
        if self.player == "win":
            self._win.PlaySound(path, self._win.SND_FILENAME | self._win.SND_ASYNC)
        else:
            try:
                self.procs.append(subprocess.Popen(
                    [self.player, path],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            except OSError:
                self.enabled = False

    def toggle(self):
        if self.enabled:
            self.muted = not self.muted

    def close(self):
        for p in self.procs:
            if p.poll() is None:
                p.terminate()
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)


# ------------------------------ сущности ------------------------------------

class Particle:
    """Осколок взрыва: короткая светящаяся точка с затуханием в фон."""

    def __init__(self, cv, x, y, vx, vy, life, col, size=2):
        self.cv, self.x, self.y, self.vx, self.vy = cv, x, y, vx, vy
        self.t, self.life, self.col = 0.0, life, col
        self.item = cv.create_line(x, y, x + 0.5, y, capstyle=tk.ROUND,
                                   width=size, fill=fmt(col))

    def step(self, dt, ox, oy):
        self.t += dt
        d = math.exp(-1.8 * dt)
        self.vx *= d
        self.vy *= d
        self.x += self.vx * dt
        self.y += self.vy * dt
        u = self.t / self.life
        if u >= 1:
            return False
        self.cv.coords(self.item, self.x - 0.5 + ox, self.y + oy,
                       self.x + ox, self.y + oy)
        self.cv.itemconfigure(self.item, fill=fmt(mix(self.col, BG_RGB, u)))
        return True

    def destroy(self):
        self.cv.delete(self.item)


class Pop:
    """Всплывающие очки '+100' на месте уничтожения."""

    def __init__(self, cv, x, y, text, col=AMBER_RGB):
        self.cv, self.x, self.y, self.t, self.col = cv, x, y, 0.0, col
        self.item = cv.create_text(x, y, text=text, fill=fmt(col),
                                   font=("Courier", 11, "bold"))

    def step(self, dt, ox, oy):
        self.t += dt
        self.y -= 30 * dt
        u = self.t / 0.8
        if u >= 1:
            return False
        self.cv.coords(self.item, self.x + ox, self.y + oy)
        self.cv.itemconfigure(self.item, fill=fmt(mix(self.col, BG_RGB, u)))
        return True

    def destroy(self):
        self.cv.delete(self.item)


class Ship:
    """Корабль: треугольник с вырезом, пламя тяги, мерцание неуязвимости."""

    BODY = ((18, 0), (-12, 10), (-7, 0), (-12, -10))

    def __init__(self, cv, x, y):
        self.cv = cv
        self.x, self.y, self.a = x, y, -math.pi / 2
        self.vx = self.vy = 0.0
        self.dead = False
        self.visible = False
        self.invuln = 0.0
        self.fire_cd = 0.0
        self.hyper_cd = 0.0
        self.body = cv.create_polygon(0, 0, 0, 0, 0, 0, outline=SHIP_C,
                                      fill="", width=2, state="hidden")
        self.flame = cv.create_polygon(0, 0, 0, 0, 0, 0, outline=ORANGE,
                                       fill="", width=2, state="hidden")

    def reset(self, x, y):
        self.x, self.y, self.a = x, y, -math.pi / 2
        self.vx = self.vy = 0.0
        self.dead = False
        self.invuln = INVULN
        self.fire_cd = 0.0

    def nose(self):
        return self.x + math.cos(self.a) * 18, self.y + math.sin(self.a) * 18

    def sync(self, ox, oy, thrusting, t):
        if not self.visible or self.dead:
            self.cv.itemconfigure(self.body, state="hidden")
            self.cv.itemconfigure(self.flame, state="hidden")
            return
        pts = []
        for px, py in self.BODY:
            rx, ry = rot(px, py, self.a)
            pts += [self.x + rx + ox, self.y + ry + oy]
        self.cv.coords(self.body, *pts)
        blink = self.invuln > 0 and int(t * 12) % 2 == 0
        self.cv.itemconfigure(self.body,
                              state="hidden" if blink else "normal")
        if thrusting and not blink:
            flick = random.uniform(6, 13)
            fp = []
            for px, py in ((-9, 5), (-9 - flick, 0), (-9, -5)):
                rx, ry = rot(px, py, self.a)
                fp += [self.x + rx + ox, self.y + ry + oy]
            self.cv.coords(self.flame, *fp)
            self.cv.itemconfigure(self.flame, state="normal")
        else:
            self.cv.itemconfigure(self.flame, state="hidden")


class Bullet:
    def __init__(self, cv, x, y, vx, vy, ttl, col, size=4):
        self.cv, self.x, self.y, self.vx, self.vy = cv, x, y, vx, vy
        self.ttl, self.dead = ttl, False
        self.item = cv.create_line(x, y, x + 0.5, y, capstyle=tk.ROUND,
                                   width=size, fill=col)

    def step(self, dt, W, H):
        self.ttl -= dt
        self.x = (self.x + self.vx * dt) % W
        self.y = (self.y + self.vy * dt) % H
        return self.ttl > 0 and not self.dead

    def sync(self, ox, oy):
        self.cv.coords(self.item, self.x - 0.5 + ox, self.y + oy,
                       self.x + ox, self.y + oy)

    def destroy(self):
        self.cv.delete(self.item)


class Asteroid:
    """Неправильный многоугольник: вершины с джиттером радиуса, вращение."""

    def __init__(self, cv, x, y, size, mult, vx=None, vy=None):
        self.cv, self.x, self.y, self.size = cv, x, y, size
        self.r = AST[size]["r"] * random.uniform(0.9, 1.1)
        if vx is None:
            sp = random.uniform(*AST[size]["sp"]) * mult
            a = random.uniform(0, math.tau)
            vx, vy = math.cos(a) * sp, math.sin(a) * sp
        self.vx, self.vy = vx, vy
        self.a = random.uniform(0, math.tau)
        self.spin = random.uniform(-1.2, 1.2)
        n = random.randint(10, 13)
        self.verts = [(i * math.tau / n, self.r * random.uniform(0.72, 1.28))
                      for i in range(n)]
        self.dead = False
        self.item = cv.create_polygon([0, 0] * n, outline=ROCK, fill="",
                                      width=2)

    def step(self, dt, W, H):
        self.x = (self.x + self.vx * dt) % W
        self.y = (self.y + self.vy * dt) % H
        self.a += self.spin * dt

    def sync(self, ox, oy):
        pts = []
        for ang, rr in self.verts:
            pts += [self.x + math.cos(self.a + ang) * rr + ox,
                    self.y + math.sin(self.a + ang) * rr + oy]
        self.cv.coords(self.item, *pts)

    def children(self, mult):
        """Два осколка меньшего размера: скорость родителя ± разворот."""
        if self.size <= 1:
            return []
        base = math.atan2(self.vy, self.vx)
        sp = max(50.0, math.hypot(self.vx, self.vy) * 1.25 + 25)
        out = []
        for sgn in (-1, 1):
            a = base + sgn * random.uniform(0.5, 1.0)
            out.append(Asteroid(self.cv, self.x, self.y, self.size - 1, mult,
                                math.cos(a) * sp, math.sin(a) * sp))
        return out

    def destroy(self):
        self.cv.delete(self.item)


class Saucer:
    """Летающая тарелка: зигзаг, прицельные выстрелы, уходит за край."""

    HULL = ((-18, 0), (-8, -7), (8, -7), (18, 0), (8, 7), (-8, 7))
    DOME = ((-5, -7), (5, -7), (3, -12), (-3, -12))

    def __init__(self, cv, W, H, wave):
        self.cv, self.W, self.H = cv, W, H
        side = random.choice((-1, 1))
        self.x = -30 if side > 0 else W + 30
        self.y = random.uniform(60, H - 60)
        self.vx = side * min(200.0, 100.0 + 8 * wave)
        self.vy = 0.0
        self.zig_t = random.uniform(0.7, 1.3)
        self.shoot_t = 1.0
        self.warble_t = 0.0
        self.r = 16
        self.dead = False
        self.hull = cv.create_polygon([0, 0] * 6, outline=HOT, fill="", width=2)
        self.dome = cv.create_polygon([0, 0] * 4, outline=HOT, fill="", width=2)

    def step(self, dt):
        self.x += self.vx * dt
        self.zig_t -= dt
        if self.zig_t <= 0:
            self.zig_t = random.uniform(0.7, 1.3)
            self.vy = random.choice((-80.0, 0.0, 80.0))
        self.y = max(40.0, min(self.H - 40.0, self.y + self.vy * dt))
        self.shoot_t -= dt
        self.warble_t -= dt
        return -40 < self.x < self.W + 40 and not self.dead

    def sync(self, ox, oy):
        for item, shape in ((self.hull, self.HULL), (self.dome, self.DOME)):
            pts = []
            for px, py in shape:
                pts += [self.x + px + ox, self.y + py + oy]
            self.cv.coords(item, *pts)

    def destroy(self):
        self.cv.delete(self.hull)
        self.cv.delete(self.dome)


# -------------------------------- игра --------------------------------------

class Game:
    def __init__(self, root):
        self.root = root
        self.cv = tk.Canvas(root, bg=BG, highlightthickness=0)
        self.cv.pack(fill=tk.BOTH, expand=True)
        self.W, self.H = 1000, 700
        self.sfx = Sfx()

        self.state = "MENU"
        self.diff = 1
        self.score = 0
        self.hi = load_hi()
        self.lives = 0
        self.wave = 0
        self.wave_total = 1
        self.extra_at = EXTRA_LIFE
        self.keys = set()
        self.asteroids = []
        self.bullets = []
        self.ebullets = []
        self.particles = []
        self.pops = []
        self.pending = []
        self.saucer = None
        self.saucer_t = 0.0
        self.ship = Ship(self.cv, self.W / 2, self.H / 2)
        self.respawn_t = 0.0
        self.shake = 0.0
        self.beat_t = 0.0
        self.beat_hi = False
        self.banner_t = 0.0
        self.thrust_snd_t = 0.0
        self.new_record = False
        self.fps = 60.0

        self._make_hud()
        self._make_menu()
        self._make_over()
        self._make_pause()
        self._stars()
        self._layout()

        for i in range(6):
            self.asteroids.append(Asteroid(
                self.cv, random.uniform(0, self.W), random.uniform(0, self.H),
                random.choice((2, 3)), 0.6))

        root.bind("<KeyPress>", self._key_down)
        root.bind("<KeyRelease>", self._key_up)
        self.cv.bind("<Configure>", self._resize)
        self.cv.tag_bind("mute", "<Button-1>", lambda e: self._toggle_mute())
        self.cv.tag_bind("start", "<Button-1>", lambda e: self._start())
        for i in range(3):
            self.cv.tag_bind(f"diff{i}", "<Button-1>",
                             lambda e, k=i: self._set_diff(k))

        self.last = time.perf_counter()
        self._tick()

    # ------------------------------ интерфейс -------------------------------

    def _make_hud(self):
        c = self.cv
        self.t_score = c.create_text(0, 0, anchor="nw", fill=TEXT,
                                     font=("Courier", 22, "bold"), text="")
        self.t_hi = c.create_text(0, 0, anchor="n", fill=DIM,
                                  font=("Courier", 13, "bold"), text="")
        self.t_wave = c.create_text(0, 0, anchor="ne", fill=ACCENT,
                                    font=("Courier", 13, "bold"), text="")
        self.t_mute = c.create_text(0, 0, anchor="ne", fill=GREEN,
                                    font=("Courier", 11, "bold"), text="",
                                    tags="mute")
        self.t_fps = c.create_text(0, 0, anchor="sw", fill=DIM,
                                   font=("Courier", 9), text="")
        self.t_hint = c.create_text(0, 0, anchor="s", fill=DIM,
                                    font=("Courier", 10),
                                    text="P — пауза · M — звук · ESC — выход")
        self.t_banner = c.create_text(0, 0, fill=ACCENT,
                                      font=("Courier", 30, "bold"),
                                      text="", state="hidden")
        self._update_mute_label()

    def _update_mute_label(self):
        if not self.sfx.enabled:
            txt, col = "♪ ЗВУК: НЕТ", DIM
        elif self.sfx.muted:
            txt, col = "♪ ЗВУК: ВЫКЛ", DIM
        else:
            txt, col = "♪ ЗВУК: ВКЛ", GREEN
        self.cv.itemconfigure(self.t_mute, text=txt, fill=col)

    def _make_menu(self):
        c = self.cv
        self.m_title = c.create_text(0, 0, fill=ACCENT,
                                     font=("Courier", 46, "bold"),
                                     text="АСТЕРОИДЫ", tags="menu")
        self.m_sub = c.create_text(0, 0, fill=DIM, font=("Courier", 12),
                                   text="ЛАБОРАТОРНАЯ 3 · ПРОСТЫЕ ИГРЫ",
                                   tags="menu")
        self.m_ctrl = c.create_text(
            0, 0, fill=TEXT, font=("Courier", 12), justify="center",
            text="← → — поворот    ↑ — тяга    SPACE — огонь\n"
                 "SHIFT — гиперпрыжок    P — пауза    M — звук",
            tags="menu")
        self.m_diffl = c.create_text(0, 0, fill=DIM, font=("Courier", 11),
                                     text="СЛОЖНОСТЬ — клавиши 1 / 2 / 3",
                                     tags="menu")
        self.m_btns = []
        for i, (name, _, _, _) in enumerate(DIFFS):
            r = c.create_rectangle(0, 0, 0, 0, outline=DIM, fill=PANEL,
                                   width=1, tags=("menu", f"diff{i}"))
            t = c.create_text(0, 0, fill=TEXT, font=("Courier", 12, "bold"),
                              text=name, tags=("menu", f"diff{i}"))
            self.m_btns.append((r, t))
        self.m_go = c.create_text(0, 0, fill=AMBER,
                                  font=("Courier", 17, "bold"),
                                  text="ENTER — НАЧАТЬ ИГРУ",
                                  tags=("menu", "start"))
        self.m_hi = c.create_text(0, 0, fill=GREEN, font=("Courier", 12, "bold"),
                                  text="", tags="menu")
        self._set_diff(self.diff)

    def _make_over(self):
        c = self.cv
        self.o_title = c.create_text(0, 0, fill=HOT,
                                     font=("Courier", 38, "bold"),
                                     text="ИГРА ОКОНЧЕНА", tags="over",
                                     state="hidden")
        self.o_score = c.create_text(0, 0, fill=TEXT,
                                     font=("Courier", 20, "bold"), text="",
                                     tags="over", state="hidden")
        self.o_rec = c.create_text(0, 0, fill=GREEN,
                                   font=("Courier", 14, "bold"), text="",
                                   tags="over", state="hidden")
        self.o_go = c.create_text(0, 0, fill=AMBER,
                                  font=("Courier", 15, "bold"),
                                  text="ENTER — ЗАНОВО · ESC — ВЫХОД",
                                  tags=("over", "start"), state="hidden")

    def _make_pause(self):
        self.p_title = self.cv.create_text(0, 0, fill=ACCENT,
                                           font=("Courier", 34, "bold"),
                                           text="ПАУЗА", tags="pause",
                                           state="hidden")
        self.p_sub = self.cv.create_text(0, 0, fill=DIM,
                                         font=("Courier", 12),
                                         text="P — продолжить", tags="pause",
                                         state="hidden")

    def _stars(self):
        self.cv.delete("star")
        for _ in range(110):
            x, y = random.uniform(0, self.W), random.uniform(0, self.H)
            r = random.uniform(0.6, 1.5)
            col = fmt(mix(hex2rgb(TEXT), BG_RGB, random.uniform(0.45, 0.85)))
            self.cv.create_oval(x - r, y - r, x + r, y + r, fill=col,
                                outline="", tags="star")
        self.cv.tag_lower("star")

    def _layout(self):
        W, H, c = self.W, self.H, self.cv
        c.coords(self.t_score, 16, 10)
        c.coords(self.t_hi, W / 2, 12)
        c.coords(self.t_wave, W - 16, 34)
        c.coords(self.t_mute, W - 16, 12)
        c.coords(self.t_fps, 12, H - 8)
        c.coords(self.t_hint, W / 2, H - 10)
        c.coords(self.t_banner, W / 2, H * 0.32)
        c.coords(self.m_title, W / 2, H * 0.18)
        c.coords(self.m_sub, W / 2, H * 0.26)
        c.coords(self.m_ctrl, W / 2, H * 0.42)
        c.coords(self.m_diffl, W / 2, H * 0.55)
        bw, gap = 160, 24
        x0 = W / 2 - (3 * bw + 2 * gap) / 2
        for i, (r, t) in enumerate(self.m_btns):
            x = x0 + i * (bw + gap)
            c.coords(r, x, H * 0.60, x + bw, H * 0.60 + 36)
            c.coords(t, x + bw / 2, H * 0.60 + 18)
        c.coords(self.m_go, W / 2, H * 0.78)
        c.coords(self.m_hi, W / 2, H * 0.87)
        c.coords(self.o_title, W / 2, H * 0.30)
        c.coords(self.o_score, W / 2, H * 0.44)
        c.coords(self.o_rec, W / 2, H * 0.52)
        c.coords(self.o_go, W / 2, H * 0.66)
        c.coords(self.p_title, W / 2, H * 0.42)
        c.coords(self.p_sub, W / 2, H * 0.50)
        self._draw_lives()

    def _draw_lives(self):
        self.cv.delete("lives")
        for i in range(min(self.lives, 8)):
            x = 24 + i * 24
            pts = []
            for px, py in Ship.BODY:
                rx, ry = rot(px * 0.55, py * 0.55, -math.pi / 2)
                pts += [x + rx, 62 + ry]
            self.cv.create_polygon(pts, outline=SHIP_C, fill="", width=1.5,
                                   tags="lives")

    def _set_diff(self, k):
        self.diff = k
        for i, (r, t) in enumerate(self.m_btns):
            sel = i == k
            self.cv.itemconfigure(r, outline=ACCENT if sel else DIM,
                                  fill=FIELD if sel else PANEL,
                                  width=2 if sel else 1)
            self.cv.itemconfigure(t, fill=ACCENT if sel else TEXT)

    def _show(self, tag, on):
        self.cv.itemconfigure(tag, state="normal" if on else "hidden")

    # ------------------------------- ввод -----------------------------------

    def _key_down(self, e):
        ks, ch = e.keysym, (e.char or "").lower()
        if ks == "Escape":
            self.root.destroy()
            return
        if ks in ("Return", "KP_Enter"):
            if self.state in ("MENU", "OVER"):
                self._start()
            return
        if ch in ("m", "ь"):
            self._toggle_mute()
            return
        if self.state == "MENU":
            if ch in ("1", "2", "3"):
                self._set_diff(int(ch) - 1)
            return
        if self.state == "PAUSED":
            if ch in ("p", "з") or ks == "space":
                self._resume()
            return
        if self.state != "PLAYING":
            return
        if ch in ("p", "з"):
            self._pause()
        elif ks == "space":
            self.keys.add("fire")
        elif ks == "Left" or ch in ("a", "ф"):
            self.keys.add("left")
        elif ks == "Right" or ch in ("d", "в"):
            self.keys.add("right")
        elif ks == "Up" or ch in ("w", "ц"):
            self.keys.add("thrust")
        elif ks in ("Shift_L", "Shift_R") or ch in ("h", "р"):
            self._hyper()

    def _key_up(self, e):
        ks, ch = e.keysym, (e.char or "").lower()
        if ks == "space":
            self.keys.discard("fire")
        if ks == "Left" or ch in ("a", "ф"):
            self.keys.discard("left")
        if ks == "Right" or ch in ("d", "в"):
            self.keys.discard("right")
        if ks == "Up" or ch in ("w", "ц"):
            self.keys.discard("thrust")

    def _toggle_mute(self):
        self.sfx.toggle()
        self._update_mute_label()
        self.root.focus_set()

    # ----------------------------- состояния --------------------------------

    def _clear_entities(self):
        for lst in (self.asteroids, self.bullets, self.ebullets,
                    self.particles, self.pops):
            for it in lst:
                it.destroy()
            lst.clear()
        if self.saucer:
            self.saucer.destroy()
            self.saucer = None
        self.pending.clear()

    def _start(self):
        if self.state == "PLAYING":
            return
        self._clear_entities()
        self.keys.clear()
        self.score = 0
        self.lives = DIFFS[self.diff][1]
        self.wave = 0
        self.extra_at = EXTRA_LIFE
        self.new_record = False
        self.shake = 0.0
        self.ship.visible = True
        self.ship.reset(self.W / 2, self.H / 2)
        self._show("menu", False)
        self._show("over", False)
        self._show("pause", False)
        self._draw_lives()
        self.state = "PLAYING"
        self.root.focus_set()
        self._next_wave()

    def _next_wave(self):
        self.wave += 1
        self.banner_t = 1.6
        self.cv.itemconfigure(self.t_banner, text=f"ВОЛНА {self.wave}")
        self.sfx.play("wave")
        count = min(3 + self.wave, 11)
        self.wave_total = count * 3
        mult = min(1.9, 1 + 0.07 * (self.wave - 1)) * DIFFS[self.diff][2]
        for _ in range(count):
            for _try in range(40):
                x, y = random.uniform(0, self.W), random.uniform(0, self.H)
                if math.hypot(x - self.ship.x, y - self.ship.y) > 220:
                    break
            self.asteroids.append(Asteroid(self.cv, x, y, 3, mult))
        self.beat_t = 0.5
        self.saucer_t = DIFFS[self.diff][3] * random.uniform(0.6, 1.0)

    def _pause(self):
        self.state = "PAUSED"
        self.keys.clear()
        self._show("pause", True)

    def _resume(self):
        self.state = "PLAYING"
        self._show("pause", False)

    def _gameover(self):
        self.state = "OVER"
        self.keys.clear()
        self.new_record = self.score > self.hi
        if self.new_record:
            self.hi = self.score
            save_hi(self.hi)
        self.cv.itemconfigure(self.o_score,
                              text=f"СЧЁТ {self.score:06d} · ВОЛНА {self.wave}")
        self.cv.itemconfigure(self.o_rec,
                              text="★ НОВЫЙ РЕКОРД! ★" if self.new_record
                              else f"РЕКОРД {self.hi:06d}")
        self._show("over", True)
        self._show("menu", False)

    # ------------------------------ действия --------------------------------

    def _burst(self, x, y, n, cols, sp=(60, 260), life=(0.4, 1.0)):
        if len(self.particles) > 140:
            return
        for _ in range(n):
            a = random.uniform(0, math.tau)
            v = random.uniform(*sp)
            self.particles.append(Particle(
                self.cv, x, y, math.cos(a) * v, math.sin(a) * v,
                random.uniform(*life), random.choice(cols),
                random.choice((2, 2, 3))))

    def _fire(self):
        s = self.ship
        if s.dead or s.fire_cd > 0 or len(self.bullets) >= MAX_BULLETS:
            return
        nx, ny = s.nose()
        self.bullets.append(Bullet(
            self.cv, nx, ny,
            math.cos(s.a) * BULLET_V + s.vx * 0.5,
            math.sin(s.a) * BULLET_V + s.vy * 0.5,
            BULLET_TTL, ACCENT))
        s.fire_cd = FIRE_CD
        self.sfx.play("shoot")

    def _hyper(self):
        s = self.ship
        if s.dead or s.hyper_cd > 0:
            return
        self._burst(s.x, s.y, 12, [ACCENT_RGB], sp=(40, 160))
        s.x = random.uniform(40, self.W - 40)
        s.y = random.uniform(40, self.H - 40)
        s.vx *= 0.25
        s.vy *= 0.25
        s.invuln = max(s.invuln, 1.0)
        s.hyper_cd = HYPER_CD
        self._burst(s.x, s.y, 12, [ACCENT_RGB], sp=(40, 160))
        self.sfx.play("hyper")

    def _kill_ship(self):
        s = self.ship
        if s.dead or s.invuln > 0:
            return
        s.dead = True
        self.lives -= 1
        self._draw_lives()
        self._burst(s.x, s.y, 30, [SHIP_RGB, ACCENT_RGB, ORANGE_RGB],
                    sp=(60, 300), life=(0.5, 1.2))
        self.shake = 14.0
        self.respawn_t = RESPAWN_DELAY
        self.sfx.play("die")

    def _kill_rock(self, a, scored):
        a.dead = True
        self.pending.extend(a.children(DIFFS[self.diff][2]))
        self._burst(a.x, a.y, 6 + a.size * 5,
                    [hex2rgb(ROCK), ACCENT_RGB], sp=(40, 200))
        self.shake = max(self.shake, 1.5 + a.size * 1.6)
        self.sfx.play(f"bang{a.size}")
        if scored:
            pts = AST[a.size]["score"]
            self.score += pts
            self.pops.append(Pop(self.cv, a.x, a.y, f"+{pts}"))

    # ------------------------------ обновление ------------------------------

    def _update(self, dt):
        W, H, s = self.W, self.H, self.ship
        mult = min(1.9, 1 + 0.07 * (self.wave - 1)) * DIFFS[self.diff][2]

        # корабль
        thrusting = False
        if not s.dead:
            if "left" in self.keys:
                s.a -= TURN * dt
            if "right" in self.keys:
                s.a += TURN * dt
            if "thrust" in self.keys:
                thrusting = True
                s.vx += math.cos(s.a) * THRUST * dt
                s.vy += math.sin(s.a) * THRUST * dt
                self.thrust_snd_t -= dt
                if self.thrust_snd_t <= 0:
                    self.sfx.play("thrust")
                    self.thrust_snd_t = 0.18
            d = math.exp(-DRAG * dt)
            s.vx *= d
            s.vy *= d
            sp = math.hypot(s.vx, s.vy)
            if sp > MAX_V:
                s.vx *= MAX_V / sp
                s.vy *= MAX_V / sp
            s.x = (s.x + s.vx * dt) % W
            s.y = (s.y + s.vy * dt) % H
            if "fire" in self.keys:
                self._fire()
            s.fire_cd = max(0.0, s.fire_cd - dt)
            s.hyper_cd = max(0.0, s.hyper_cd - dt)
            s.invuln = max(0.0, s.invuln - dt)
        else:
            self.respawn_t -= dt
            if self.respawn_t <= 0:
                if self.lives <= 0:
                    self._gameover()
                    return
                cx, cy = W / 2, H / 2
                safe = all(math.hypot(a.x - cx, a.y - cy) > a.r + 110
                           for a in self.asteroids)
                if self.saucer and math.hypot(self.saucer.x - cx,
                                              self.saucer.y - cy) < 160:
                    safe = False
                if safe:
                    s.reset(cx, cy)
                else:
                    self.respawn_t = 0.2
        self._thrusting = thrusting

        # снаряды
        self.bullets = [b for b in self.bullets if self._step_del(
            b, b.step(dt, W, H))]
        self.ebullets = [b for b in self.ebullets if self._step_del(
            b, b.step(dt, W, H))]

        # астероиды
        for a in self.asteroids:
            a.step(dt, W, H)

        # тарелка
        if self.saucer:
            if not self.saucer.step(dt):
                self.saucer.destroy()
                self.saucer = None
            else:
                if self.saucer.warble_t <= 0:
                    self.sfx.play("saucer")
                    self.saucer.warble_t = 0.5
                if self.saucer.shoot_t <= 0:
                    self.saucer.shoot_t = max(0.65, 1.15 - 0.05 * self.wave)
                    if s.dead:
                        ang = random.uniform(0, math.tau)
                    else:
                        spread = max(0.06, 0.4 - 0.03 * self.wave)
                        ang = math.atan2(s.y - self.saucer.y,
                                         s.x - self.saucer.x)
                        ang += random.uniform(-spread, spread)
                    self.ebullets.append(Bullet(
                        self.cv, self.saucer.x, self.saucer.y,
                        math.cos(ang) * 300, math.sin(ang) * 300,
                        1.6, HOT, 4))
                    self.sfx.play("eshoot")
        elif self.wave >= 2:
            self.saucer_t -= dt
            if self.saucer_t <= 0:
                self.saucer = Saucer(self.cv, W, H, self.wave)
                self.saucer_t = DIFFS[self.diff][3] * random.uniform(0.8, 1.3)
                self.sfx.play("saucer")

        # столкновения: снаряды игрока
        for b in self.bullets:
            if b.dead:
                continue
            for a in self.asteroids:
                if a.dead:
                    continue
                dx, dy = b.x - a.x, b.y - a.y
                if dx * dx + dy * dy < (a.r + 3) ** 2:
                    b.dead = True
                    self._kill_rock(a, True)
                    break
            if not b.dead and self.saucer:
                dx, dy = b.x - self.saucer.x, b.y - self.saucer.y
                if dx * dx + dy * dy < (self.saucer.r + 3) ** 2:
                    b.dead = True
                    self.score += 200
                    self.pops.append(Pop(self.cv, self.saucer.x,
                                         self.saucer.y, "+200", HOT_RGB))
                    self._burst(self.saucer.x, self.saucer.y, 24,
                                [HOT_RGB, AMBER_RGB], sp=(60, 280))
                    self.shake = max(self.shake, 8.0)
                    self.sfx.play("bang3")
                    self.saucer.destroy()
                    self.saucer = None

        # снаряды тарелки ломают астероиды и убивают корабль
        for b in self.ebullets:
            if b.dead:
                continue
            for a in self.asteroids:
                if a.dead:
                    continue
                dx, dy = b.x - a.x, b.y - a.y
                if dx * dx + dy * dy < (a.r + 3) ** 2:
                    b.dead = True
                    self._kill_rock(a, False)
                    break
            if not b.dead and not s.dead and s.invuln <= 0:
                dx, dy = b.x - s.x, b.y - s.y
                if dx * dx + dy * dy < (SHIP_R + 3) ** 2:
                    b.dead = True
                    self._kill_ship()

        # корабль против астероидов и тарелки
        if not s.dead and s.invuln <= 0:
            for a in self.asteroids:
                if a.dead:
                    continue
                dx, dy = s.x - a.x, s.y - a.y
                if dx * dx + dy * dy < (a.r + SHIP_R) ** 2:
                    self._kill_rock(a, False)
                    self._kill_ship()
                    break
            if not s.dead and self.saucer:
                dx, dy = s.x - self.saucer.x, s.y - self.saucer.y
                if dx * dx + dy * dy < (self.saucer.r + SHIP_R) ** 2:
                    self._kill_ship()

        # фильтрация погибших
        self.bullets = [b for b in self.bullets if self._keep(b)]
        self.ebullets = [b for b in self.ebullets if self._keep(b)]
        self.asteroids = [a for a in self.asteroids if self._keep(a)]
        if self.pending:
            self.asteroids.extend(self.pending)
            self.pending.clear()

        # дополнительная жизнь
        while self.score >= self.extra_at:
            self.lives += 1
            self.extra_at += EXTRA_LIFE
            self._draw_lives()
            self.banner_t = 1.4
            self.cv.itemconfigure(self.t_banner, text="+1 КОРАБЛЬ")
            self.sfx.play("extra")

        # сердцебиение: темп растёт по мере отчистки волны
        mass = sum(a.size for a in self.asteroids)
        if mass > 0:
            self.beat_t -= dt
            if self.beat_t <= 0:
                ratio = min(1.0, mass / max(1, self.wave_total))
                self.beat_t = 0.3 + 0.8 * ratio
                self.beat_hi = not self.beat_hi
                self.sfx.play("beat_a" if self.beat_hi else "beat_b")

        # следующая волна
        if not self.asteroids:
            self._next_wave()

        self.banner_t = max(0.0, self.banner_t - dt)

    def _step_del(self, obj, alive):
        if alive:
            return True
        obj.destroy()
        return False

    def _keep(self, obj):
        if obj.dead:
            obj.destroy()
            return False
        return True

    def _ambient(self, dt):
        """Фоновое движение астероидов и частиц в меню / после проигрыша."""
        for a in self.asteroids:
            a.step(dt, self.W, self.H)
        self.particles = [p for p in self.particles
                          if p.step(dt, 0, 0) or self._del(p)]
        self.pops = [p for p in self.pops
                     if p.step(dt, 0, 0) or self._del(p)]

    def _del(self, obj):
        obj.destroy()
        return False

    # ------------------------------- рендер ---------------------------------

    def _render(self, dt, now):
        self.shake *= math.exp(-6 * dt)
        ox = random.uniform(-1, 1) * self.shake
        oy = random.uniform(-1, 1) * self.shake

        for a in self.asteroids:
            a.sync(ox, oy)
        for b in self.bullets:
            b.sync(ox, oy)
        for b in self.ebullets:
            b.sync(ox, oy)
        if self.saucer:
            self.saucer.sync(ox, oy)
        if self.state == "PLAYING":
            self.ship.sync(ox, oy, self._thrusting, now)
            for p in self.particles:
                pass  # позиции обновлены в step; сдвиг тряски не критичен
        self.cv.itemconfigure(self.t_banner,
                              state="normal" if self.banner_t > 0
                              and self.state == "PLAYING" else "hidden")

        self.cv.itemconfigure(self.t_score, text=f"{self.score:06d}")
        self.cv.itemconfigure(self.t_hi,
                              text=f"РЕКОРД {max(self.hi, self.score):06d}")
        self.cv.itemconfigure(self.t_wave,
                              text=f"ВОЛНА {self.wave}" if self.wave else "")
        self.cv.itemconfigure(self.t_fps, text=f"FPS {self.fps:.0f}")

        if self.state in ("MENU", "OVER"):
            pulse = 0.5 + 0.5 * math.sin(now * 3.2)
            col = fmt(mix(BG_RGB, AMBER_RGB, 0.45 + 0.55 * pulse))
            self.cv.itemconfigure(self.m_go if self.state == "MENU"
                                  else self.o_go, fill=col)
        if self.state == "MENU":
            self.cv.itemconfigure(self.m_hi, text=f"РЕКОРД: {self.hi:06d}")

    # ---------------------------- главный цикл ------------------------------

    def _tick(self):
        now = time.perf_counter()
        dt = min(now - self.last, 0.05)
        self.last = now
        if dt > 0:
            self.fps = self.fps * 0.9 + (1.0 / dt) * 0.1

        if self.state == "PLAYING":
            self.particles = [p for p in self.particles
                              if p.step(dt, 0, 0) or self._del(p)]
            self.pops = [p for p in self.pops
                         if p.step(dt, 0, 0) or self._del(p)]
            self._update(dt)
        elif self.state in ("MENU", "OVER"):
            self._ambient(dt)

        self._render(dt, now)
        self.root.after(FRAME_MS, self._tick)

    def _resize(self, e):
        if e.width == self.W and e.height == self.H:
            return
        if self.W > 0 and self.H > 0:
            rx, ry = e.width / self.W, e.height / self.H
            for lst in (self.asteroids, self.bullets, self.ebullets,
                        self.particles, self.pops):
                for it in lst:
                    it.x *= rx
                    it.y *= ry
            self.ship.x *= rx
            self.ship.y *= ry
            if self.saucer:
                self.saucer.x *= rx
                self.saucer.y *= ry
                self.saucer.W, self.saucer.H = e.width, e.height
        self.W, self.H = e.width, e.height
        self._stars()
        self._layout()


def main():
    root = tk.Tk()
    root.title("Астероиды — лабораторная 3")
    root.minsize(900, 620)
    root.configure(bg=BG)
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"1000x700+{(sw - 1000) // 2}+{(sh - 700) // 2}")
    game = Game(root)
    try:
        root.mainloop()
    finally:
        game.sfx.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()
        input("Нажмите Enter для выхода...")

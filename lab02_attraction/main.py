"""
Лабораторная работа №2. Сложная анимация. Вариант: «Притяжение» (113).

Базовое задание:
  Система частиц, каждая из которых притягивается к своему месту на экране.
  Одновременно каждая частица отталкивается от курсора мыши —
  курсор «разбрасывает» частицы от себя.

Физика:
  - притяжение — сила упругой пружины toward целевой точки (закон Гука);
  - отталкивание — сила, линейно убывающая с расстоянием внутри радиуса мыши;
  - трение среды — экспоненциальное затухание скорости;
  - интегрирование — полунеявный метод Эйлера, независимый от FPS.

Дизайнерские расширения (в рамках творческого подхода к базовому заданию):
  - постоянно видимая панель управления: 6 слайдеров + 3 переключателя + кнопки;
  - ударная волна по клику мыши (импульс + расходящееся кольцо);
  - шлейфы частиц, окраска по скорости, кольцо радиуса отталкивания;
  - экспорт кадра в EPS средствами стандартной библиотеки.

Дополнительные задания 1–2 из методички не выполняются (по выбору автора).

Управление:
  мышь          — отталкивание частиц
  клик ЛКМ      — ударная волна
  клик ПКМ      — перемешать цели
  Space         — пауза / продолжить
  S / Ы         — разбросать все частицы
  T / Е         — перемешать цели
  R / К         — сброс параметров
  Esc           — выход
"""

import math
import random
import time
import tkinter as tk
from collections import deque
from pathlib import Path

# ------------------------------- палитра ------------------------------------

BG = "#05070f"
PANEL = "#0b1020"
FIELD = "#141d33"
BORDER = "#1c2740"
TEXT = "#c7d3ee"
DIM = "#5a6b8c"
ACCENT = "#4cc9f0"
HOT = "#f72585"
COOL = "#38bdf8"
MID = "#a78bfa"
AMBER = "#ffb703"
GREEN = "#3ddc97"
ORANGE = "#ff6b35"

PALETTE = [ACCENT, HOT, AMBER, GREEN, MID, ORANGE]


def hex2rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


BG_RGB = hex2rgb(BG)
COOL_RGB, MID_RGB, HOT_RGB = hex2rgb(COOL), hex2rgb(MID), hex2rgb(HOT)
ACCENT_RGB = hex2rgb(ACCENT)
PALETTE_RGB = [hex2rgb(c) for c in PALETTE]


def mix(a: tuple, b: tuple, u: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3))


def fmt(c: tuple) -> str:
    return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"


def speed_color(t: float) -> tuple:
    if t < 0.5:
        return mix(COOL_RGB, MID_RGB, t * 2)
    return mix(MID_RGB, HOT_RGB, (t - 0.5) * 2)


# ------------------------------- параметры ----------------------------------

WINDOW_W, WINDOW_H = 1000, 700
PANEL_W = 260
FRAME_MS = 16
TRAIL_LEN = 9
MAX_SPEED = 1600.0
WAVE_TIME = 0.45
WAVE_IMPULSE = 950.0

DEFAULTS = dict(attr=25.0, rep=5200.0, rad=150, fric=1.5,
                count=300, size=2.0)


# -------------------------------- частица -----------------------------------

class Particle:
    """Частица: позиция, скорость, нормализованная цель и элементы холста."""

    __slots__ = ("nx", "ny", "x", "y", "vx", "vy", "base",
                 "dot", "trail_item", "trail")

    def __init__(self, canvas: tk.Canvas, w: int, h: int):
        self.nx = random.uniform(0.06, 0.94)
        self.ny = random.uniform(0.06, 0.94)
        self.x = random.uniform(0, w)
        self.y = random.uniform(0, h)
        # Начальный импульс, чтобы частицы сразу двигались
        angle = random.uniform(0, math.tau)
        speed = random.uniform(150, 350)
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        self.base = random.choice(PALETTE_RGB)
        self.trail = deque(maxlen=TRAIL_LEN)
        self.trail_item = canvas.create_line(0, 0, 0, 0, fill=FIELD,
                                             width=1, joinstyle=tk.ROUND)
        self.dot = canvas.create_line(0, 0, 0.5, 0, capstyle=tk.ROUND,
                                      width=4, fill=ACCENT)

    def new_target(self):
        self.nx = random.uniform(0.06, 0.94)
        self.ny = random.uniform(0.06, 0.94)

    def scatter(self, w: int, h: int):
        self.x = random.uniform(0, w)
        self.y = random.uniform(0, h)
        self.vx = self.vy = 0.0
        self.trail.clear()

    def destroy(self, canvas: tk.Canvas):
        canvas.delete(self.dot)
        canvas.delete(self.trail_item)


# ------------------------------- приложение ---------------------------------

class AttractionApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Притяжение — лабораторная 2")
        root.minsize(800, 600)
        root.configure(bg=BG)

        # Центрируем окно на экране
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        x = (screen_w - WINDOW_W) // 2
        y = (screen_h - WINDOW_H) // 2
        root.geometry(f"{WINDOW_W}x{WINDOW_H}+{x}+{y}")

        self.v_attr = tk.DoubleVar(value=DEFAULTS["attr"])
        self.v_rep = tk.DoubleVar(value=DEFAULTS["rep"])
        self.v_rad = tk.IntVar(value=DEFAULTS["rad"])
        self.v_fric = tk.DoubleVar(value=DEFAULTS["fric"])
        self.v_count = tk.IntVar(value=DEFAULTS["count"])
        self.v_size = tk.DoubleVar(value=DEFAULTS["size"])
        self.v_trails = tk.BooleanVar(value=True)
        self.v_speedcolor = tk.BooleanVar(value=True)
        self.v_ring = tk.BooleanVar(value=True)

        panel = tk.Frame(root, bg=PANEL, width=PANEL_W)
        panel.pack(side=tk.RIGHT, fill=tk.Y)
        panel.pack_propagate(False)
        self._build_panel(panel)

        self.canvas = tk.Canvas(root, bg=BG, highlightthickness=0,
                                cursor="crosshair")
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.w, self.h = WINDOW_W - PANEL_W, WINDOW_H

        self.particles: list[Particle] = []
        self.waves: list[dict] = []
        self.paused = False
        self.mouse_x = self.mouse_y = -1e4
        self.mouse_active = False
        self._trails_state = True
        self.flash_text = ""
        self.flash_until = 0.0

        self.hud = self.canvas.create_text(12, 10, anchor="nw", fill=DIM,
                                           font=("TkDefaultFont", 11), text="")
        self.hint = self.canvas.create_text(
            self.w / 2, self.h - 14, anchor="s", fill=DIM,
            font=("TkDefaultFont", 10),
            text="мышь — отталкивание · клик — волна · ПКМ — цели · "
                 "Space — пауза · S — разбросать · T — цели · R — сброс · Esc — выход")
        self.ring = self.canvas.create_oval(-100, -100, -90, -90,
                                            outline=ACCENT, dash=(6, 4),
                                            state="hidden")

        self._set_count(DEFAULTS["count"])

        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Enter>", self._on_enter)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Button-3>", lambda e: self._reshuffle())
        root.bind("<KeyPress>", self._on_key)

        self.last_t = time.perf_counter()
        self.fps = 60.0
        self._tick()

    # ------------------------- панель управления ----------------------------

    def _build_panel(self, p: tk.Frame):
        pad = dict(padx=14, anchor="w")
        tk.Label(p, text="УПРАВЛЕНИЕ", bg=PANEL, fg=ACCENT,
                 font=("TkDefaultFont", 12, "bold")).pack(pady=(14, 8), **pad)

        self._slider(p, "Притяжение (жёсткость)", self.v_attr, 2, 60, 1)
        self._slider(p, "Отталкивание (сила)", self.v_rep, 500, 12000, 100)
        self._slider(p, "Радиус отталкивания", self.v_rad, 40, 320, 5)
        self._slider(p, "Трение среды", self.v_fric, 0.5, 9, 0.1)
        self._slider(p, "Количество частиц", self.v_count, 50, 700, 10,
                     command=lambda s: self._set_count(int(float(s))))
        self._slider(p, "Размер частиц", self.v_size, 1, 5, 0.5)

        tk.Frame(p, bg=BORDER, height=1).pack(fill=tk.X, padx=14, pady=8)

        self._check(p, "Шлейфы", self.v_trails)
        self._check(p, "Цвет по скорости", self.v_speedcolor)
        self._check(p, "Кольцо радиуса мыши", self.v_ring)

        tk.Frame(p, bg=BORDER, height=1).pack(fill=tk.X, padx=14, pady=8)

        row1 = tk.Frame(p, bg=PANEL)
        row1.pack(fill=tk.X, padx=14)
        self.pause_btn = self._btn(row1, "Пауза",
                                   lambda: self._set_paused(not self.paused))
        self.pause_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4))
        self._btn(row1, "Разбросать", self._scatter).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0))

        row2 = tk.Frame(p, bg=PANEL)
        row2.pack(fill=tk.X, padx=14, pady=6)
        self._btn(row2, "Перемешать цели", self._reshuffle).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4))
        self._btn(row2, "Сброс", self._reset).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0))

        self._btn(p, "Снимок EPS", self._snapshot).pack(
            fill=tk.X, padx=14, pady=(0, 8))

        tk.Label(p, text="Все параметры применяются мгновенно.\n"
                         "Снимок сохраняется в screenshots/.",
                 bg=PANEL, fg=DIM, justify="left",
                 font=("TkDefaultFont", 9)).pack(padx=14, anchor="w")

    def _slider(self, parent, label, var, frm, to, res, command=None):
        tk.Label(parent, text=label, bg=PANEL, fg=TEXT,
                 font=("TkDefaultFont", 10)).pack(padx=14, anchor="w")
        tk.Scale(parent, variable=var, from_=frm, to=to, resolution=res,
                 orient=tk.HORIZONTAL, bg=PANEL, fg=TEXT, troughcolor=FIELD,
                 activebackground=ACCENT, highlightthickness=0, bd=0,
                 sliderrelief=tk.FLAT, font=("TkDefaultFont", 9),
                 command=command).pack(fill=tk.X, padx=12)

    def _check(self, parent, label, var):
        tk.Checkbutton(parent, text=label, variable=var, bg=PANEL, fg=TEXT,
                       selectcolor=FIELD, activebackground=PANEL,
                       activeforeground=ACCENT, highlightthickness=0,
                       font=("TkDefaultFont", 10)).pack(padx=14, anchor="w")

    def _btn(self, parent, text, cmd):
        return tk.Button(parent, text=text, command=cmd, bg=FIELD, fg=TEXT,
                         activebackground=ACCENT, activeforeground=BG,
                         relief=tk.FLAT, bd=0, padx=8, pady=6, cursor="hand2",
                         font=("TkDefaultFont", 10))

    # ------------------------------ события ---------------------------------

    def _on_resize(self, e):
        if self.w > 0 and self.h > 0 and (e.width != self.w or e.height != self.h):
            rx, ry = e.width / self.w, e.height / self.h
            for p in self.particles:
                p.x *= rx
                p.y *= ry
                p.trail.clear()
        self.w, self.h = e.width, e.height
        self.canvas.coords(self.hint, self.w / 2, self.h - 14)
        if self.paused:
            for p in self.particles:
                self._render(p)

    def _on_motion(self, e):
        self.mouse_x, self.mouse_y = e.x, e.y

    def _on_enter(self, e):
        self.mouse_active = True
        self.mouse_x, self.mouse_y = e.x, e.y

    def _on_leave(self, e):
        self.mouse_active = False

    def _on_click(self, e):
        rw = self.v_rad.get() * 1.6
        for p in self.particles:
            dx, dy = p.x - e.x, p.y - e.y
            d = math.hypot(dx, dy)
            if d < rw:
                if d < 1.0:
                    dx, dy, d = 1.0, 0.0, 1.0
                k = WAVE_IMPULSE * (1.0 - d / rw)
                p.vx += dx / d * k
                p.vy += dy / d * k
        item = self.canvas.create_oval(e.x, e.y, e.x, e.y,
                                       outline=ACCENT, width=3)
        self.waves.append(dict(x=e.x, y=e.y, age=0.0, item=item))
        self._raise_overlays()

    def _on_key(self, e):
        ks, ch = e.keysym, (e.char or "").lower()
        if ks == "space":
            self._set_paused(not self.paused)
        elif ch in ("s", "ы"):
            self._scatter()
        elif ch in ("t", "е"):
            self._reshuffle()
        elif ch in ("r", "к"):
            self._reset()
        elif ks == "Escape":
            self.root.destroy()

    # ------------------------------ действия --------------------------------

    def _set_paused(self, v: bool):
        self.paused = v
        self.pause_btn.config(text="Продолжить" if v else "Пауза")

    def _set_count(self, n: int):
        n = max(50, min(700, n))
        while len(self.particles) < n:
            p = Particle(self.canvas, self.w, self.h)
            self.particles.append(p)
            self._render(p)
        while len(self.particles) > n:
            self.particles.pop().destroy(self.canvas)
        self._raise_overlays()

    def _scatter(self):
        for p in self.particles:
            a = random.uniform(0, math.tau)
            m = random.uniform(500, 1100)
            p.vx += math.cos(a) * m
            p.vy += math.sin(a) * m

    def _reshuffle(self):
        for p in self.particles:
            p.new_target()
        self._flash("Цели перемешаны")

    def _reset(self):
        self.v_attr.set(DEFAULTS["attr"])
        self.v_rep.set(DEFAULTS["rep"])
        self.v_rad.set(DEFAULTS["rad"])
        self.v_fric.set(DEFAULTS["fric"])
        self.v_size.set(DEFAULTS["size"])
        self.v_trails.set(True)
        self.v_speedcolor.set(True)
        self.v_ring.set(True)
        self.v_count.set(DEFAULTS["count"])
        for p in self.particles:
            p.new_target()
            p.scatter(self.w, self.h)
        for w in self.waves:
            self.canvas.delete(w["item"])
        self.waves.clear()
        self._set_paused(False)
        self._flash("Сброс к начальным параметрам")

    def _snapshot(self):
        try:
            out = Path(__file__).resolve().parent / "screenshots"
            out.mkdir(exist_ok=True)
            path = out / time.strftime("frame_%Y%m%d_%H%M%S.eps")
            self.canvas.postscript(file=str(path), colormode="color")
            self._flash(f"Кадр сохранён: {path.name}")
        except (OSError, tk.TclError):
            self._flash("Не удалось сохранить кадр")

    def _flash(self, msg: str):
        self.flash_text = msg
        self.flash_until = time.perf_counter() + 2.2

    def _raise_overlays(self):
        self.canvas.tag_raise(self.ring)
        for w in self.waves:
            self.canvas.tag_raise(w["item"])
        self.canvas.tag_raise(self.hud)
        self.canvas.tag_raise(self.hint)

    # ------------------------------ физика ----------------------------------

    def _physics(self, dt: float):
        k = self.v_attr.get()
        rep = self.v_rep.get()
        rad = self.v_rad.get()
        damp = math.exp(-self.v_fric.get() * dt)
        mx, my = self.mouse_x, self.mouse_y
        mouse = self.mouse_active
        trails = self.v_trails.get()

        for p in self.particles:
            ax = k * (p.nx * self.w - p.x)
            ay = k * (p.ny * self.h - p.y)

            if mouse:
                dx, dy = p.x - mx, p.y - my
                d2 = dx * dx + dy * dy
                if d2 < rad * rad:
                    d = math.sqrt(d2)
                    if d < 1.0:
                        dx, dy, d = 1.0, 0.0, 1.0
                    f = rep * (1.0 - d / rad)
                    ax += f * dx / d
                    ay += f * dy / d

            p.vx = (p.vx + ax * dt) * damp
            p.vy = (p.vy + ay * dt) * damp
            sp2 = p.vx * p.vx + p.vy * p.vy
            if sp2 > MAX_SPEED * MAX_SPEED:
                s = MAX_SPEED / math.sqrt(sp2)
                p.vx *= s
                p.vy *= s
            p.x += p.vx * dt
            p.y += p.vy * dt

            if trails:
                p.trail.append((p.x, p.y))
            self._render(p)

    def _render(self, p: Particle):
        size = self.v_size.get()
        if self.v_speedcolor.get():
            t = min(1.0, math.hypot(p.vx, p.vy) / 900.0)
            col = speed_color(t)
        else:
            col = p.base
        self.canvas.coords(p.dot, p.x - 0.5, p.y, p.x, p.y)
        self.canvas.itemconfigure(p.dot, width=size * 2, fill=fmt(col))
        if self.v_trails.get() and len(p.trail) >= 2:
            pts = [c for xy in p.trail for c in xy]
            self.canvas.coords(p.trail_item, *pts)
            self.canvas.itemconfigure(p.trail_item,
                                      width=max(1, int(size * 0.8)),
                                      fill=fmt(mix(col, BG_RGB, 0.68)))

    def _update_waves(self, dt: float):
        rad = self.v_rad.get()
        alive = []
        for w in self.waves:
            w["age"] += dt
            u = w["age"] / WAVE_TIME
            if u >= 1.0:
                self.canvas.delete(w["item"])
                continue
            r = rad * (0.25 + 1.35 * u)
            self.canvas.coords(w["item"], w["x"] - r, w["y"] - r,
                               w["x"] + r, w["y"] + r)
            self.canvas.itemconfigure(w["item"],
                                      outline=fmt(mix(ACCENT_RGB, BG_RGB, u)),
                                      width=max(1, 3 * (1 - u)))
            alive.append(w)
        self.waves = alive

    def _update_ring(self):
        show = self.v_ring.get() and self.mouse_active
        if show:
            r = self.v_rad.get()
            self.canvas.coords(self.ring, self.mouse_x - r, self.mouse_y - r,
                               self.mouse_x + r, self.mouse_y + r)
            self.canvas.itemconfigure(self.ring, state="normal")
        else:
            self.canvas.itemconfigure(self.ring, state="hidden")

    def _sync_trails(self):
        want = self.v_trails.get()
        if want != self._trails_state:
            state = "normal" if want else "hidden"
            for p in self.particles:
                self.canvas.itemconfigure(p.trail_item, state=state)
            self._trails_state = want

    def _tick(self):
        now = time.perf_counter()
        dt = min(now - self.last_t, 0.05)
        self.last_t = now
        if dt > 0:
            self.fps = self.fps * 0.9 + (1.0 / dt) * 0.1

        if not self.paused:
            self._physics(dt)
            self._update_waves(dt)
        self._sync_trails()
        self._update_ring()

        state = "ПАУЗА" if self.paused else "полёт"
        hud = f"{state} · частиц: {len(self.particles)} · FPS: {self.fps:.0f}"
        if now < self.flash_until:
            hud += " · " + self.flash_text
        self.canvas.itemconfigure(self.hud, text=hud)

        self.root.after(FRAME_MS, self._tick)


def main():
    try:
        root = tk.Tk()
        AttractionApp(root)
        root.mainloop()
    except Exception as e:
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()
        input("Нажмите Enter для выхода...")


if __name__ == "__main__":
    main()

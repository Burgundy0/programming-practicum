"""
Лабораторная работа №1. Простая анимация. Вариант: «Звёздное поле».

Звёзды появляются в случайных местах и разлетаются от центра экрана,
создавая ощущение полёта наблюдателя сквозь звёздное поле.

Реализовано:
  Базовое задание — случайные звёзды, движение от центра, разные размеры и цвета.
  Доп. 1 — псевдо-3D: у звезды есть глубина z, размер и яркость зависят от неё.
  Доп. 2 — скорость движения регулируется с клавиатуры.
  Доп. 3 — направление движения регулируется мышью (точка схода следует за курсором).

Управление:
  Up / Down (или W / S)  — быстрее / медленнее
  + / -                  — больше / меньше звёзд
  Space                  — пауза
  R                      — сброс
  Esc                    — выход
"""

import random
import time
import tkinter as tk

# ------------------------------- параметры ----------------------------------

WINDOW_W, WINDOW_H = 1000, 700
STAR_COUNT_DEFAULT = 350
STAR_COUNT_MIN, STAR_COUNT_MAX = 50, 900

Z_FAR = 1.0            # дальняя плоскость: здесь звезда рождается
Z_NEAR = 0.03          # ближняя плоскость: ближе — звезда «пролетела» мимо камеры
SPEED_DEFAULT = 0.30   # единиц глубины в секунду
SPEED_MIN, SPEED_MAX = 0.02, 2.5
SPEED_STEP = 1.25      # множитель скорости при нажатии клавиш

FRAME_MS = 16          # период кадра, ~60 FPS

# Палитра приближена к реальным цветам звёзд: белый, голубой, жёлтый, оранжевый.
# Число рядом с цветом — вес (как часто он встречается).
PALETTE = [
    ("#ffffff", 40),
    ("#aabfff", 20),
    ("#d4fbff", 15),
    ("#ffe9c4", 12),
    ("#ffd2a1", 8),
    ("#ff9e80", 5),
]


def _hex_to_rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


PALETTE_RGB = [_hex_to_rgb(c) for c, _ in PALETTE]
PALETTE_WEIGHTS = [w for _, w in PALETTE]


# --------------------------------- звезда -----------------------------------

class Star:
    """Одна звезда: мировые координаты (x, y, z) и её элемент на холсте."""

    __slots__ = ("x", "y", "z", "px", "py", "color", "item")

    def __init__(self, canvas: tk.Canvas):
        # Звезда рисуется коротким отрезком со скруглёнными концами:
        # на малой скорости это точка, на большой — световой штрих.
        self.item = canvas.create_line(0, 0, 0, 0, capstyle=tk.ROUND, fill="#ffffff")
        self.reset(far_only=False)

    def reset(self, far_only: bool = True):
        """Рождение звезды. far_only=False — для стартового заполнения экрана."""
        self.x = random.uniform(-1.0, 1.0)
        self.y = random.uniform(-1.0, 1.0)
        self.z = Z_FAR if far_only else random.uniform(Z_NEAR, Z_FAR)
        self.color = random.choices(PALETTE_RGB, weights=PALETTE_WEIGHTS, k=1)[0]
        self.px = None  # предыдущая экранная позиция (для штриха)
        self.py = None


# ------------------------------- приложение ---------------------------------

class StarfieldApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Звёздное поле — лабораторная 1")
        root.minsize(400, 300)

        self.canvas = tk.Canvas(root, width=WINDOW_W, height=WINDOW_H,
                                bg="#05070f", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.w, self.h = WINDOW_W, WINDOW_H
        self.speed = SPEED_DEFAULT
        self.paused = False
        self.stars: list[Star] = []

        # Точка схода — центр, от которого разлетаются звёзды.
        # Плавно следует за курсором мыши (доп. задание 3).
        self.cx, self.cy = self.w / 2, self.h / 2
        self.target_cx, self.target_cy = self.cx, self.cy

        self.hud = self.canvas.create_text(12, 10, anchor="nw", fill="#8fa3c8",
                                           font=("TkDefaultFont", 11), text="")
        self.hint = self.canvas.create_text(self.w / 2, self.h - 16, anchor="s",
                                            fill="#5a6b8c", font=("TkDefaultFont", 10),
                                            text="↑/↓ — скорость · +/− — звёзды · мышь — направление · "
                                                 "Space — пауза · R — сброс · Esc — выход")

        self._set_star_count(STAR_COUNT_DEFAULT)

        # Обработка событий: resize, мышь, клавиатура
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Motion>", self._on_mouse)
        root.bind("<KeyPress>", self._on_key)

        self.last_t = time.perf_counter()
        self.fps = 0.0
        self._tick()

    # ------------------------- обработчики событий --------------------------

    def _on_resize(self, event):
        self.w, self.h = event.width, event.height
        self.canvas.coords(self.hint, self.w / 2, self.h - 16)

    def _on_mouse(self, event):
        self.target_cx, self.target_cy = event.x, event.y

    def _on_key(self, event):
        ks = event.keysym
        ch = (event.char or "").lower()
        # Буквы дублируются на русской раскладке: W→Ц, S→Ы, R→К
        if ks == "Up" or ch in ("w", "ц"):
            self.speed = min(self.speed * SPEED_STEP, SPEED_MAX)
        elif ks == "Down" or ch in ("s", "ы"):
            self.speed = max(self.speed / SPEED_STEP, SPEED_MIN)
        elif ks in ("plus", "equal", "KP_Add"):
            self._set_star_count(len(self.stars) + 50)
        elif ks in ("minus", "KP_Subtract"):
            self._set_star_count(len(self.stars) - 50)
        elif ks == "space":
            self.paused = not self.paused
        elif ch in ("r", "к"):
            self._reset()
        elif ks == "Escape":
            self.root.destroy()

    # ------------------------------ логика ----------------------------------

    def _set_star_count(self, n: int):
        n = max(STAR_COUNT_MIN, min(STAR_COUNT_MAX, n))
        while len(self.stars) < n:
            self.stars.append(Star(self.canvas))
        while len(self.stars) > n:
            star = self.stars.pop()
            self.canvas.delete(star.item)

    def _reset(self):
        self.speed = SPEED_DEFAULT
        self.paused = False
        self.cx = self.target_cx = self.w / 2
        self.cy = self.target_cy = self.h / 2
        self._set_star_count(STAR_COUNT_DEFAULT)
        for s in self.stars:
            s.reset(far_only=False)

    def _update_stars(self, dt: float):
        scale = min(self.w, self.h) * 0.5
        margin = 60  # запас за границей экрана, чтобы штрихи не обрывались резко

        for s in self.stars:
            # Движение: звезда приближается к наблюдателю (z уменьшается)
            s.z -= self.speed * dt

            # Сброс ДО проекции, если звезда пролетела мимо камеры
            if s.z <= Z_NEAR:
                s.reset()
                continue

            # Перспективная проекция: чем меньше z, тем дальше от центра
            sx = self.cx + (s.x / s.z) * scale
            sy = self.cy + (s.y / s.z) * scale

            # Защита от NaN/Inf (на всякий случай)
            if not (sx == sx and sy == sy):  # NaN check
                s.reset()
                continue
            if abs(sx) > 1e6 or abs(sy) > 1e6:  # Inf check
                s.reset()
                continue

            # Улетела за экран — рождается заново вдали
            if not (-margin <= sx <= self.w + margin and -margin <= sy <= self.h + margin):
                s.reset()
                continue

            # Размер и яркость зависят от расстояния (доп. задание 1).
            # В tkinter нет прозрачности, поэтому яркость имитируется
            # смешением цвета звезды с чёрным фоном.
            nearness = 1.0 - s.z / Z_FAR          # 0 (далеко) .. 1 (близко)
            radius = 0.4 + nearness * 3.0
            bright = 0.25 + 0.75 * nearness
            r, g, b = s.color
            fill = f"#{int(r * bright):02x}{int(g * bright):02x}{int(b * bright):02x}"

            # Штрих от предыдущей позиции к текущей.
            # Минимальная длина 0.5 px, чтобы медленная звезда была видна как точка.
            x1, y1 = (s.px, s.py) if s.px is not None else (sx, sy)
            if abs(sx - x1) < 0.5 and abs(sy - y1) < 0.5:
                x1, y1 = sx - 0.5, sy

            self.canvas.coords(s.item, x1, y1, sx, sy)
            self.canvas.itemconfigure(s.item, width=radius * 2, fill=fill)
            s.px, s.py = sx, sy

    def _update_hud(self):
        status = "ПАУЗА" if self.paused else "полёт"
        self.canvas.itemconfigure(
            self.hud,
            text=f"{status} · скорость: {self.speed:.2f} · звёзд: {len(self.stars)} · FPS: {self.fps:.0f}")

    # ---------------------------- главный цикл ------------------------------

    def _tick(self):
        now = time.perf_counter()
        dt = min(now - self.last_t, 0.05)  # защита от скачка после лага/паузы
        self.last_t = now
        if dt > 0:
            self.fps = self.fps * 0.9 + (1.0 / dt) * 0.1

        # Плавный поворот: точка схода догоняет курсор
        k = min(1.0, dt * 4)
        self.cx += (self.target_cx - self.cx) * k
        self.cy += (self.target_cy - self.cy) * k

        if not self.paused:
            self._update_stars(dt)
        self._update_hud()

        self.root.after(FRAME_MS, self._tick)


def main():
    root = tk.Tk()
    StarfieldApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

"""Главная программа игры «Астероиды» (лабораторная 3.4).

Модуль создаёт окно, содержит класс Game (состояния, ввод,
столкновения, HUD) и точку входа. Сущности импортируются из
entities, спрайты из sprites, параметры из config.
"""

import random
import time
import tkinter as tk
from pathlib import Path

import config as cfg
from entities import Asteroid, Explosion, GhostRock, Rocket, Ship
from sprites import SpriteBank

# Путь к файлу рекорда (скрытая папка в домашнем каталоге).
HI_PATH = Path.home() / ".cache" / "lab04_asteroids_hi.txt"


def load_hi():
    """Загрузить рекорд из файла; если файла нет -- вернуть 0."""
    try:
        return int(HI_PATH.read_text().strip())
    except (OSError, ValueError):
        return 0


def save_hi(value):
    """Сохранить рекорд в файл, создавая каталог при необходимости."""
    try:
        HI_PATH.parent.mkdir(parents=True, exist_ok=True)
        HI_PATH.write_text(str(value))
    except OSError:
        pass


class Game:
    """Контроллер игры: состояния, ввод, столкновения, HUD.

    Состояния:
        splash -- заставка; фон движется, счёт и жизни видны;
        play   -- игровой процесс.
    После гибели при нулевом запасе жизней игра возвращается
    в splash, сохраняя счёт и жизни на экране.

    Игровое поле растягивается на весь размер окна (canvas
    pack(fill=BOTH, expand=True)). Фактические размеры хранятся
    в self.W, self.H и обновляются при <Configure>.
    """

    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, bg=cfg.HEX_BG, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.bank = SpriteBank(root)
        self.W = cfg.WINDOW_WIDTH
        self.H = cfg.WINDOW_HEIGHT
        self.state = "splash"
        self.score = 0
        self.lives = cfg.START_LIVES
        self.hi = load_hi()
        self.new_record = False
        self.keys = set()
        self.ship = None
        self.rockets = []
        self.asteroids = []
        self.booms = []
        self.ghosts = []
        self.spawn_t = 0.0
        self.last = time.perf_counter()
        self._build_background()
        self._build_hud()
        self._build_splash()
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Configure>", self._on_resize)
        root.bind("<KeyPress>", self._on_press)
        root.bind("<KeyRelease>", self._on_release)
        self._tick()

    # ------------------------------ оформление ------------------------------

    def _build_background(self):
        """Статичный фон текущего размера и астероиды динамического слоя."""
        self.canvas.delete("bg")
        self.bg_img = self.bank.make_starfield(self.W, self.H)
        self.canvas.create_image(0, 0, anchor="nw", image=self.bg_img,
                                 tags="bg")
        self.canvas.tag_lower("bg")
        self.ghosts = []
        for _ in range(cfg.GHOST_COUNT):
            self.ghosts.append(GhostRock(
                self.canvas, self.bank,
                random.uniform(0, self.W), random.uniform(0, self.H),
                random.randrange(3)))

    def _build_hud(self):
        """Счёт, рекорд и сердечки жизней (видны во всех состояниях)."""
        self.score_text = self.canvas.create_text(
            16, 10, anchor="nw", fill=cfg.HEX_TEXT,
            font=("Courier", 20, "bold"), text="СЧЁТ 000000")
        self.hi_text = self.canvas.create_text(
            16, 42, anchor="nw", fill=cfg.HEX_DIM,
            font=("Courier", 12), text=f"РЕКОРД {self.hi:06d}")
        self._draw_lives()

    def _draw_lives(self):
        """Перерисовать сердечки-жизни под строкой рекорда."""
        self.canvas.delete("lives")
        for i in range(self.lives):
            x = 24 + i * 22
            self.canvas.create_image(x, 72, image=self.bank.heart(),
                                     tags="lives")

    def _build_splash(self):
        """Создать заставку, подгоняя рамку под реальный размер текста.

        Прямоугольник рисуется первым (чтобы лежать под надписями),
        затем создаются все текстовые строки, их суммарный bounding
        box измеряется через canvas.bbox, и рамка растягивается на
        него с отступом SPLASH_PAD. Так текст гарантированно влезает
        при любом DPI и любом масштабе экрана.
        """
        self.canvas.delete("splash")
        cx = self.W / 2
        cy = self.H / 2
        self.splash_box = (cx - cfg.SPLASH_W / 2, cy - cfg.SPLASH_H / 2,
                           cx + cfg.SPLASH_W / 2, cy + cfg.SPLASH_H / 2)
        self.canvas.create_rectangle(*self.splash_box, fill=cfg.HEX_PANEL,
                                     outline=cfg.HEX_ACCENT, width=2,
                                     tags=("splash", "splash_bg"))
        self.canvas.create_text(cx, cy - 48, fill=cfg.HEX_ACCENT,
                                font=("Courier", 30, "bold"),
                                text="АСТЕРОИДЫ",
                                tags=("splash", "splash_text"))
        self.splash_note = self.canvas.create_text(
            cx, cy + 4, fill=cfg.HEX_DIM, font=("Courier", 12),
            text="", tags=("splash", "splash_text"))
        self.canvas.create_text(
            cx, cy + 34, fill=cfg.HEX_TEXT, font=("Courier", 13),
            text="Щёлкните по заставке, чтобы начать",
            tags=("splash", "splash_text"))
        self.canvas.create_text(
            cx, cy + 62, fill=cfg.HEX_DIM, font=("Courier", 11),
            text="Space — огонь · стрелки — поворот и тяга",
            tags=("splash", "splash_text"))
        self._fit_splash_box()

    def _fit_splash_box(self):
        """Растянуть рамку заставки под суммарный bbox надписей."""
        x0 = y0 = x1 = y1 = None
        for it in self.canvas.find_withtag("splash_text"):
            b = self.canvas.bbox(it)
            if not b:
                continue
            if x0 is None:
                x0, y0, x1, y1 = b
            else:
                x0 = min(x0, b[0])
                y0 = min(y0, b[1])
                x1 = max(x1, b[2])
                y1 = max(y1, b[3])
        if x0 is None:
            return
        pad = cfg.SPLASH_PAD
        box = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
        self.splash_box = box
        rect = self.canvas.find_withtag("splash_bg")
        if rect:
            self.canvas.coords(rect[0], *box)

    def _restore_note(self):
        """Восстановить строку итога на заставке после пересоздания."""
        if self.new_record:
            self.canvas.itemconfigure(
                self.splash_note,
                text=f"★ НОВЫЙ РЕКОРД! ★ · счёт {self.score}")
        elif self.score > 0:
            self.canvas.itemconfigure(
                self.splash_note, text=f"Игра окончена · счёт {self.score}")
        self._fit_splash_box()

    def _on_resize(self, event):
        """Масштабировать позиции и перестроить фон и заставку."""
        if event.width == self.W and event.height == self.H:
            return
        if self.W > 0 and self.H > 0:
            rx = event.width / self.W
            ry = event.height / self.H
            for obj in self.asteroids + self.rockets + self.ghosts:
                obj.x *= rx
                obj.y *= ry
            if self.ship is not None:
                self.ship.x *= rx
                self.ship.y *= ry
        self.W = event.width
        self.H = event.height
        self._build_background()
        self._build_splash()
        if self.state == "splash":
            self._restore_note()
        else:
            self.canvas.itemconfigure("splash", state="hidden")

    # -------------------------------- ввод ----------------------------------

    def _on_click(self, event):
        """Старт только по щелчку внутри прямоугольника заставки."""
        if self.state != "splash":
            return
        x0, y0, x1, y1 = self.splash_box
        if x0 <= event.x <= x1 and y0 <= event.y <= y1:
            self._start()

    def _on_press(self, event):
        """Запомнить нажатые клавиши; Space выпускает ракету."""
        if self.state != "play":
            return
        if event.keysym == "space":
            self._fire()
        elif event.keysym == "Left":
            self.keys.add("left")
        elif event.keysym == "Right":
            self.keys.add("right")
        elif event.keysym == "Up":
            self.keys.add("thrust")

    def _on_release(self, event):
        """Отпустить клавиши управления."""
        if event.keysym == "Left":
            self.keys.discard("left")
        elif event.keysym == "Right":
            self.keys.discard("right")
        elif event.keysym == "Up":
            self.keys.discard("thrust")

    # ----------------------------- состояния --------------------------------

    def _start(self):
        """Новая партия: корабль в центре, счёт и жизни сброшены."""
        for obj in self.rockets + self.asteroids + self.booms:
            obj.destroy()
        self.rockets = []
        self.asteroids = []
        self.booms = []
        self.keys.clear()
        self.score = 0
        self.lives = cfg.START_LIVES
        self.new_record = False
        self.ship = Ship(self.canvas, self.bank,
                         self.W / 2, self.H / 2)
        self.spawn_t = 0.8
        self.canvas.itemconfigure("splash", state="hidden")
        self.state = "play"
        self._draw_lives()

    def _game_over(self):
        """Конец игры: заставка снова, счёт и жизни остаются."""
        self.state = "splash"
        self.keys.clear()
        self.ship.destroy()
        self.ship = None
        for obj in self.rockets + self.asteroids + self.booms:
            obj.destroy()
        self.rockets = []
        self.asteroids = []
        self.booms = []
        if self.score > self.hi:
            self.hi = self.score
            save_hi(self.hi)
            self.new_record = True
        self._restore_note()
        self.canvas.itemconfigure("splash", state="normal")

    def _lose_life(self):
        """Гибель корабля: жизнь минус один либо конец игры."""
        if self.lives == 0:
            self._game_over()
            return
        self.lives -= 1
        self._draw_lives()
        self.ship.respawn()

    # ------------------------------ механика --------------------------------

    def _fire(self):
        """Выпустить ракету из носа корабля, если позволяет лимит."""
        if self.ship is None or len(self.rockets) >= cfg.MAX_ROCKETS:
            return
        nx, ny = self.ship.nose()
        self.rockets.append(Rocket(self.canvas, nx, ny, self.ship.angle))

    def _spawn_asteroid(self):
        """Создать астероид случайного размера вдали от корабля."""
        x = y = 0.0
        for _ in range(30):
            x = random.uniform(0, self.W)
            y = random.uniform(0, self.H)
            dx = x - self.ship.x
            dy = y - self.ship.y
            if dx * dx + dy * dy > 160 * 160:
                break
        self.asteroids.append(Asteroid(self.canvas, self.bank, x, y,
                                       random.randrange(3)))

    def _collide(self):
        """Столкновения: ракета-астероид и корабль-астероид."""
        for r in self.rockets:
            if r.spent:
                continue
            for a in self.asteroids:
                if a.spent:
                    continue
                if r.hits(a, a.radius + 3):
                    r.spent = True
                    a.spent = True
                    self.booms.append(Explosion(self.canvas, self.bank,
                                                a.x, a.y))
                    self.score += 1
                    break
        if self.ship.grace > 0:
            return
        for a in self.asteroids:
            if a.spent:
                continue
            if self.ship.hits(a, a.radius + cfg.SHIP_RADIUS):
                a.spent = True
                self.booms.append(Explosion(self.canvas, self.bank,
                                            a.x, a.y))
                self._lose_life()
                break

    @staticmethod
    def _keep_rocket(rocket):
        """Оставить ракету, если не отжила и не потрачена."""
        if rocket.expired():
            rocket.destroy()
            return False
        return True

    @staticmethod
    def _keep_rock(rock):
        """Оставить астероид, если не помечен потраченным."""
        if rock.spent:
            rock.destroy()
            return False
        return True

    # ---------------------------- главный цикл ------------------------------

    def _step(self, dt, now):
        """Игровой шаг: корабль, ракеты, астероиды, столкновения."""
        turn = ("right" in self.keys) - ("left" in self.keys)
        self.ship.update(dt, turn, "thrust" in self.keys, self.W, self.H)
        self.ship.blink(now)
        for r in self.rockets:
            r.update(dt, self.W, self.H)
            r.place()
        for a in self.asteroids:
            a.update(dt, self.W, self.H)
        self.spawn_t -= dt
        if self.spawn_t <= 0 and len(self.asteroids) < cfg.MAX_ASTEROIDS:
            self.spawn_t = cfg.SPAWN_PERIOD * random.uniform(0.7, 1.3)
            self._spawn_asteroid()
        self._collide()
        self.rockets = [r for r in self.rockets if self._keep_rocket(r)]
        self.asteroids = [a for a in self.asteroids if self._keep_rock(a)]
        self.booms = [b for b in self.booms if b.update(dt)]
        self.canvas.itemconfigure(self.score_text,
                                  text=f"СЧЁТ {self.score:06d}")
        self.canvas.itemconfigure(
            self.hi_text, text=f"РЕКОРД {max(self.hi, self.score):06d}")

    def _tick(self):
        """Кадр: фон движется всегда, игровой шаг только в play."""
        now = time.perf_counter()
        dt = min(now - self.last, 0.05)
        self.last = now
        for g in self.ghosts:
            g.update(dt, self.W, self.H)
        if self.state == "play":
            self._step(dt, now)
        self.root.after(cfg.FRAME_MS, self._tick)


def main():
    """Создать окно и запустить главный цикл игры."""
    root = tk.Tk()
    root.title("Астероиды — лабораторная 3.4")
    root.configure(bg=cfg.HEX_BG)
    Game(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Ошибка: {exc}")
        import traceback
        traceback.print_exc()
        input("Нажмите Enter для выхода...")

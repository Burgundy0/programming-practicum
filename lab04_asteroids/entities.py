"""Игровые сущности «Астероидов» (лабораторная 3.4).

Иерархия классов: базовый Entity задаёт позицию, скорость,
тороидальный перенос и работу с элементом холста. Наследники
уточняют поведение и выбор спрайта: Ship, Rocket, Asteroid,
GhostRock. Отдельно стоит Explosion -- покадровая анимация
взрыва без физики.
"""

import math
import random
import tkinter as tk

import config as cfg


class Entity:
    """Базовый подвижный объект на тороидальном поле."""

    def __init__(self, canvas, x, y, vx, vy):
        self.canvas = canvas
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.item = None
        self.spent = False  # пометка на удаление после столкновения

    def move(self, dt, w, h):
        """Сдвиг по скорости с тороидальным переносом."""
        self.x = (self.x + self.vx * dt) % w
        self.y = (self.y + self.vy * dt) % h

    def place(self, image=None):
        """Синхронизировать элемент холста с позицией и спрайтом."""
        if self.item is None:
            return
        self.canvas.coords(self.item, self.x, self.y)
        if image is not None:
            self.canvas.itemconfigure(self.item, image=image)

    def hits(self, other, dist):
        """True, если центр other ближе dist (по квадрату)."""
        dx = self.x - other.x
        dy = self.y - other.y
        return dx * dx + dy * dy < dist * dist

    def destroy(self):
        """Удалить элемент холста."""
        if self.item is not None:
            self.canvas.delete(self.item)
            self.item = None


class Ship(Entity):
    """Корабль игрока: вращение, тяга, возрождение, неуязвимость."""

    def __init__(self, canvas, bank, x, y):
        super().__init__(canvas, x, y, 0.0, 0.0)
        self.bank = bank
        self.angle = -math.pi / 2
        self.thrusting = False
        self.grace = cfg.GRACE_TIME
        self.item = canvas.create_image(x, y,
                                        image=bank.ship(False, self.angle))

    def update(self, dt, turn, thrust, w, h):
        """Шаг физики: поворот turn (-1/0/1), тяга thrust."""
        self.angle = (self.angle + turn * cfg.TURN_SPEED * dt) % math.tau
        self.thrusting = thrust
        if thrust:
            self.vx += math.cos(self.angle) * cfg.THRUST_ACCEL * dt
            self.vy += math.sin(self.angle) * cfg.THRUST_ACCEL * dt
        else:
            k = math.exp(-cfg.DRAG_COEF * dt)
            self.vx *= k
            self.vy *= k
            if math.hypot(self.vx, self.vy) < cfg.STOP_EPS:
                self.vx = 0.0
                self.vy = 0.0
        sp = math.hypot(self.vx, self.vy)
        if sp > cfg.MAX_SPEED:
            self.vx *= cfg.MAX_SPEED / sp
            self.vy *= cfg.MAX_SPEED / sp
        self.move(dt, w, h)
        self.grace = max(0.0, self.grace - dt)
        self.place(self.bank.ship(thrust, self.angle))

    def blink(self, now):
        """Мерцание спрайта в период неуязвимости."""
        if self.item is None:
            return
        hidden = self.grace > 0 and int(now * 12) % 2 == 0
        self.canvas.itemconfigure(self.item,
                                  state="hidden" if hidden else "normal")

    def nose(self):
        """Координаты носа корабля для вылета ракеты."""
        return (self.x + math.cos(self.angle) * 20,
                self.y + math.sin(self.angle) * 20)

    def respawn(self):
        """Возродить неподвижным в центре поля с неуязвимостью."""
        self.x = self.canvas.winfo_width() / 2
        self.y = self.canvas.winfo_height() / 2
        self.vx = 0.0
        self.vy = 0.0
        self.angle = -math.pi / 2
        self.grace = cfg.GRACE_TIME
        self.canvas.itemconfigure(self.item, state="normal")
        self.place(self.bank.ship(False, self.angle))


class Rocket(Entity):
    """Ракета: летит по ориентации корабля, живёт ROCKET_TTL."""

    def __init__(self, canvas, x, y, angle):
        vx = math.cos(angle) * cfg.ROCKET_SPEED
        vy = math.sin(angle) * cfg.ROCKET_SPEED
        super().__init__(canvas, x, y, vx, vy)
        self.ux = math.cos(angle)
        self.uy = math.sin(angle)
        self.ttl = cfg.ROCKET_TTL
        self.item = canvas.create_line(0, 0, 0, 0, fill=cfg.HEX_ACCENT,
                                       width=3, capstyle=tk.ROUND)

    def update(self, dt, w, h):
        """Уменьшить время жизни и сдвинуться."""
        self.ttl -= dt
        self.move(dt, w, h)

    def place(self, image=None):
        """Отрисовать отрезок вдоль направления полёта."""
        if self.item is None:
            return
        self.canvas.coords(self.item,
                           self.x - self.ux * 6, self.y - self.uy * 6,
                           self.x + self.ux * 6, self.y + self.uy * 6)

    def expired(self):
        """True, если ракета отжила или потрачена."""
        return self.ttl <= 0 or self.spent


class Asteroid(Entity):
    """Астероид: случайные линейная и угловая скорости."""

    def __init__(self, canvas, bank, x, y, size):
        speed = random.uniform(*cfg.AST_SPEED)
        a = random.uniform(0, math.tau)
        super().__init__(canvas, x, y,
                         math.cos(a) * speed, math.sin(a) * speed)
        self.bank = bank
        self.size = size
        self.angle = random.uniform(0, math.tau)
        self.spin = random.uniform(*cfg.AST_SPIN)
        self.item = canvas.create_image(x, y,
                                        image=bank.rock(size, self.angle))

    @property
    def radius(self):
        """Радиус столкновения текущего размера."""
        return cfg.ROCK_RADII[self.size]

    def update(self, dt, w, h):
        """Повернуться, сдвинуться, обновить спрайт."""
        self.angle = (self.angle + self.spin * dt) % math.tau
        self.move(dt, w, h)
        self.place(self.bank.rock(self.size, self.angle))


class GhostRock(Entity):
    """Полупрозрачный астероид динамического фона, дрейф влево."""

    def __init__(self, canvas, bank, x, y, size):
        super().__init__(canvas, x, y, -cfg.GHOST_SPEED, 0.0)
        self.bank = bank
        self.size = size
        self.item = canvas.create_image(x, y, image=bank.ghost(size))

    def update(self, dt, w, h):
        """Сдвинуться влево и остаться на холсте."""
        self.move(dt, w, h)
        self.place()


class Explosion:
    """Покадровая анимация взрыва в точке гибели объекта."""

    def __init__(self, canvas, bank, x, y):
        self.canvas = canvas
        self.bank = bank
        self.frame = 0
        self.timer = 0.0
        self.item = canvas.create_image(x, y, image=bank.boom(0))

    def update(self, dt):
        """Продвинуть кадр; False, когда анимация завершена."""
        self.timer += dt * 1000
        if self.timer >= cfg.BOOM_STEP_MS:
            self.timer = 0.0
            self.frame += 1
            if self.frame >= cfg.BOOM_FRAMES:
                self.destroy()
                return False
            self.canvas.itemconfigure(self.item,
                                      image=self.bank.boom(self.frame))
        return True

    def destroy(self):
        """Удалить элемент холста."""
        if self.item is not None:
            self.canvas.delete(self.item)
            self.item = None

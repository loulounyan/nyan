#!/usr/bin/env python3
"""
NEON BLAST TETRIS  -  演出もりもりテトリス

  pip install pygame
  python neon_blast_tetris.py

操作
  ← →      移動 (長押しでオートリピート)
  ↓        ソフトドロップ
  ↑ / X    右回転        Z / Ctrl  左回転
  SPACE    ハードドロップ
  C / Shift ホールド
  P ポーズ / M BGM切替 / R リスタート / ESC 終了
"""
import array
import colorsys
import math
import os
import random
import sys

import pygame

# ============================================================ 設定
COLS, ROWS, CELL = 10, 20, 32
BX, BY = 270, 60
WIDTH, HEIGHT = 840, 740
FPS = 60
DAS, ARR = 0.16, 0.035
LOCK_DELAY = 0.5
CLEAR_TIME = 0.6

COLORS = {
    "I": (0, 240, 255), "O": (255, 230, 0), "T": (190, 60, 255),
    "S": (60, 255, 90), "Z": (255, 50, 70), "J": (60, 110, 255), "L": (255, 150, 20),
}
SHAPES = {
    "I": [[0, 0, 0, 0], [1, 1, 1, 1], [0, 0, 0, 0], [0, 0, 0, 0]],
    "O": [[1, 1], [1, 1]],
    "T": [[0, 1, 0], [1, 1, 1], [0, 0, 0]],
    "S": [[0, 1, 1], [1, 1, 0], [0, 0, 0]],
    "Z": [[1, 1, 0], [0, 1, 1], [0, 0, 0]],
    "J": [[1, 0, 0], [1, 1, 1], [0, 0, 0]],
    "L": [[0, 0, 1], [1, 1, 1], [0, 0, 0]],
}
ORDER = "IOTSZJL"
KICKS = [(0, 0), (-1, 0), (1, 0), (0, -1), (-2, 0), (2, 0), (-1, -1), (1, -1)]

RAINBOW = [tuple(int(c * 255) for c in colorsys.hsv_to_rgb(i / 36, 0.85, 1.0)) for i in range(36)]
HI_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".neon_tetris_best")


# ============================================================ ユーティリティ
def rainbow(x):
    return RAINBOW[int(x * 36) % 36]


def shade(c, k):
    return (max(0, min(255, int(c[0] * k))), max(0, min(255, int(c[1] * k))), max(0, min(255, int(c[2] * k))))


def mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def rot_cw(m):
    return [list(r) for r in zip(*m[::-1])]


def rot_ccw(m):
    return [list(r) for r in zip(*m)][::-1]


_glow_cache = {}


def glow(radius, color, k=1.0):
    """加算合成用のグロー(光のにじみ)スプライト"""
    key = (radius, color, k)
    s = _glow_cache.get(key)
    if s is None:
        s = pygame.Surface((radius * 2, radius * 2))
        for r in range(radius, 0, -1):
            t = (1 - r / radius) ** 2 * k
            pygame.draw.circle(s, (int(color[0] * t), int(color[1] * t), int(color[2] * t)), (radius, radius), r)
        _glow_cache[key] = s
    return s


_cell_cache = {}


def cell_sprite(color, size=CELL):
    key = (color, size)
    s = _cell_cache.get(key)
    if s is None:
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.rect(s, shade(color, 0.35), (0, 0, size, size), border_radius=4)
        pygame.draw.rect(s, shade(color, 0.85), (2, 2, size - 4, size - 4), border_radius=3)
        pygame.draw.rect(s, mix(color, (255, 255, 255), 0.35), (5, 5, size - 10, size - 10), border_radius=2)
        pygame.draw.rect(s, (255, 255, 255, 150), (5, 5, size - 10, 3))
        pygame.draw.rect(s, (255, 255, 255, 80), (5, 5, 3, size - 10))
        pygame.draw.rect(s, mix(color, (255, 255, 255), 0.6), (0, 0, size, size), 1, border_radius=4)
        _cell_cache[key] = s
    return s


_fonts = {}


def font(size):
    f = _fonts.get(size)
    if f is None:
        f = pygame.font.SysFont("arialblack,arial,helvetica,dejavusans", size, bold=True)
        _fonts[size] = f
    return f


_text_cache = {}


def text_surf(txt, size, color, outline=True):
    key = (txt, size, color, outline)
    s = _text_cache.get(key)
    if s is None:
        base = font(size).render(txt, True, color)
        if outline:
            o = font(size).render(txt, True, (0, 0, 0))
            w, h = base.get_size()
            s = pygame.Surface((w + 4, h + 4), pygame.SRCALPHA)
            for dx, dy in ((0, 0), (4, 0), (0, 4), (4, 4), (2, 0), (2, 4), (0, 2), (4, 2)):
                s.blit(o, (dx, dy))
            s.blit(base, (2, 2))
        else:
            s = base
        if len(_text_cache) > 800:
            _text_cache.clear()
        _text_cache[key] = s
    return s


def draw_text(surf, txt, size, color, pos, anchor="topleft", outline=True):
    s = text_surf(txt, size, color, outline)
    r = s.get_rect(**{anchor: pos})
    surf.blit(s, r)
    return r


# ============================================================ サウンド(外部ファイル不要・全部自前合成)
NOTE = {"A4": 440.0, "B4": 493.88, "C5": 523.25, "D5": 587.33, "E5": 659.25,
        "F5": 698.46, "G5": 783.99, "A5": 880.0, "R": 0}


class Sounds:
    def __init__(self):
        self.ok = False
        self.fx = {}
        self.bgm = None
        self.bgm_ch = None
        self.music = True
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1, 512)
            self.rate, fmt, self.ch = pygame.mixer.get_init()
            if fmt != -16:
                return
            self.build()
            self.ok = True
        except Exception as e:  # 音が出なくても遊べる
            print("sound disabled:", e)

    def render(self, notes):
        buf = array.array("h")
        phase = 0.0
        rate = self.rate
        for freq, dur, wave, vol, slide, ep in notes:
            n = max(1, int(rate * dur))
            for i in range(n):
                t = i / n
                if freq:
                    phase += freq * (1 + slide * t) / rate
                    ph = phase % 1.0
                    if wave == "sq":
                        v = 1.0 if ph < 0.5 else -1.0
                    elif wave == "saw":
                        v = 2 * ph - 1
                    elif wave == "noise":
                        v = random.uniform(-1, 1)
                    else:
                        v = math.sin(ph * math.tau)
                    v *= vol * ((1 - t) ** ep) * min(1.0, i / 60) * 30000
                else:
                    v = 0
                s = int(v)
                if self.ch == 1:
                    buf.append(s)
                else:
                    buf.extend([s] * self.ch)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def build(self):
        f = self.fx
        f["move"] = self.render([(520, 0.03, "sq", 0.12, 0, 1)])
        f["rotate"] = self.render([(660, 0.06, "sq", 0.16, 0.5, 1)])
        f["hold"] = self.render([(300, 0.10, "sin", 0.35, 1.0, 1)])
        f["lock"] = self.render([(130, 0.12, "sin", 0.5, -0.5, 1.5)])
        f["hard"] = self.render([(0.0 + 80, 0.07, "noise", 0.35, 0, 2), (70, 0.2, "sin", 0.7, -0.6, 1.5)])
        arp = [523, 659, 784, 1047, 1319]
        for n in (1, 2, 3, 4):
            notes = [(a, 0.06, "sq", 0.2, 0, 1) for a in arp[: n + 1]]
            if n == 4:
                notes += [(1047, 0.3, "saw", 0.22, 0.0, 1.2)]
            f[f"clear{n}"] = self.render(notes)
        f["combo"] = self.render([(900, 0.05, "sq", 0.15, 0.5, 1), (1200, 0.08, "sq", 0.15, 0, 1)])
        f["level"] = self.render([(a, 0.09, "saw", 0.2, 0, 1) for a in (392, 523, 659, 784, 1047, 1319)])
        f["perfect"] = self.render([(a, 0.07, "sq", 0.2, 0, 1) for a in (523, 659, 784, 1047, 1319, 1568, 2093)])
        f["over"] = self.render([(440, 0.6, "saw", 0.3, -0.8, 0.8)])
        f["go"] = self.render([(440, 0.08, "sq", 0.18, 0, 1), (660, 0.12, "sq", 0.18, 0, 1)])
        # BGM: ロシア民謡「コロベイニキ」(パブリックドメイン)を矩形波で
        beat = 0.36
        mel = [("E5", 1), ("B4", .5), ("C5", .5), ("D5", 1), ("C5", .5), ("B4", .5), ("A4", 1), ("A4", .5), ("C5", .5),
               ("E5", 1), ("D5", .5), ("C5", .5), ("B4", 1.5), ("C5", .5), ("D5", 1), ("E5", 1), ("C5", 1), ("A4", 1),
               ("A4", 1), ("R", 1),
               ("D5", 1.5), ("F5", .5), ("A5", 1), ("G5", .5), ("F5", .5), ("E5", 1.5), ("C5", .5), ("E5", 1),
               ("D5", .5), ("C5", .5), ("B4", 1), ("B4", .5), ("C5", .5), ("D5", 1), ("E5", 1), ("C5", 1), ("A4", 1),
               ("A4", 1), ("R", 1)]
        self.bgm = self.render([(NOTE[n], b * beat, "sq", 0.09, 0, 0.5) for n, b in mel])

    def play(self, name):
        if self.ok and name in self.fx:
            self.fx[name].play()

    def play_bgm(self):
        if self.ok and self.bgm and self.music:
            self.stop_bgm()
            self.bgm_ch = self.bgm.play(loops=-1)

    def stop_bgm(self, fade=0):
        if self.ok and self.bgm:
            if fade:
                self.bgm.fadeout(fade)
            else:
                self.bgm.stop()

    def toggle_music(self, playing):
        self.music = not self.music
        if not self.music:
            self.stop_bgm()
        elif playing:
            self.play_bgm()

    def pause(self, p):
        if self.ok:
            (pygame.mixer.pause if p else pygame.mixer.unpause)()


# ============================================================ エフェクト管理
class FX:
    def __init__(self):
        self.parts, self.rings, self.texts, self.streaks, self.timers = [], [], [], [], []
        self.shake = 0.0
        self.flash = 0.0
        self.flash_color = (255, 255, 255)
        self.zoom = 0.0

    def burst(self, x, y, color, n=20, speed=300, size=4, life=(0.4, 1.0), grav=500):
        """color=None で虹色"""
        if len(self.parts) > 1800:
            return
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(0.15, 1.0) * speed
            l = random.uniform(*life)
            c = color if color else random.choice(RAINBOW)
            self.parts.append([x, y, math.cos(a) * s, math.sin(a) * s, l, l, c, size * random.uniform(0.6, 1.3), grav])

    def ring(self, x, y, color, maxr=160, life=0.6, width=5):
        self.rings.append([x, y, maxr, life, life, color, width])

    def popup(self, txt, x, y, color, size=48, life=1.4, vy=-40, pop=True):
        self.texts.append([txt, x, y, life, life, color, size, vy, pop])

    def after(self, delay, fn):
        self.timers.append([delay, fn])

    def streak(self, x, y1, y2, w, color, life=0.35):
        self.streaks.append([x, y1, y2, w, life, life, color])

    def update(self, dt):
        for p in self.parts:
            p[2] *= 0.985
            p[3] += p[8] * dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt
        self.parts = [p for p in self.parts if p[4] > 0]
        for r in self.rings:
            r[3] -= dt
        self.rings = [r for r in self.rings if r[3] > 0]
        for t in self.texts:
            t[3] -= dt
            t[2] += t[7] * dt
        self.texts = [t for t in self.texts if t[3] > 0]
        for s in self.streaks:
            s[4] -= dt
        self.streaks = [s for s in self.streaks if s[4] > 0]
        for t in self.timers:
            t[0] -= dt
        due = [t for t in self.timers if t[0] <= 0]
        self.timers = [t for t in self.timers if t[0] > 0]
        for t in due:
            t[1]()
        self.shake *= math.exp(-dt * 9)
        self.zoom *= math.exp(-dt * 8)
        self.flash *= math.exp(-dt * 6)

    def draw(self, canvas):
        for x, y1, y2, w, life, ml, color in self.streaks:
            t = life / ml
            ww = max(1, int(w * t))
            h = max(1, int(y2 - y1))
            s = pygame.Surface((ww, h))
            s.fill(shade(color, 0.55 * t))
            canvas.blit(s, (x + (w - ww) / 2, y1), special_flags=pygame.BLEND_RGB_ADD)
        for p in self.parts:
            t = p[4] / p[5]
            r = int(p[7] * t * 1.5) + 1
            g = glow(r * 3, p[6])
            canvas.blit(g, (p[0] - r * 3, p[1] - r * 3), special_flags=pygame.BLEND_RGB_ADD)
        for x, y, maxr, life, ml, color, w in self.rings:
            prog = 1 - life / ml
            r = maxr * (1 - (1 - prog) ** 3)
            fade = 1 - prog
            pygame.draw.circle(canvas, shade(color, 0.3 + 0.7 * fade), (int(x), int(y)), max(2, int(r)),
                               max(1, int(w * fade)))

    def draw_texts(self, canvas):
        for txt, x, y, life, ml, color, size, vy, pop in self.texts:
            age = ml - life
            sc = 1.0
            if pop:
                sc = 1 + 0.9 * max(0.0, 1 - age / 0.22) ** 2
            sc *= 1 + 0.02 * math.sin(age * 14)
            s = pygame.transform.rotozoom(text_surf(txt, size, color), math.sin(age * 6) * 2, sc)
            s.set_alpha(int(255 * min(1.0, life / 0.5)))
            canvas.blit(s, s.get_rect(center=(int(x), int(y))))


# ============================================================ 背景
class Background:
    def __init__(self):
        self.stars = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(0.15, 1)] for _ in range(150)]
        self.t = 0.0
        self.beat = 0.0
        self.pulse = 0.0
        self.rings = []

    def update(self, dt, level, active):
        self.t += dt
        bpm = (100 + level * 6) if active else 70
        self.beat += dt
        if self.beat >= 60 / bpm:
            self.beat = 0
            self.pulse = 1.0
            self.rings.append(0.0)
        self.pulse = max(0.0, self.pulse - dt * 3)
        spd = (1 + 0.12 * level) * (1 + 0.6 * self.pulse)
        for s in self.stars:
            s[1] += dt * (30 + 300 * s[2] * s[2]) * spd
            if s[1] > HEIGHT:
                s[0], s[1] = random.uniform(0, WIDTH), -20
        self.rings = [r + dt * 380 for r in self.rings if r < 950]

    def draw(self, canvas, level):
        hue = (self.t * 0.015 + level * 0.07) % 1
        top = tuple(int(c * 255 * 0.22) for c in colorsys.hsv_to_rgb(hue, 0.8, 1))
        bot = tuple(int(c * 255 * (0.07 + 0.05 * self.pulse)) for c in colorsys.hsv_to_rgb((hue + 0.15) % 1, 0.9, 1))
        for y in range(0, HEIGHT, 8):
            pygame.draw.rect(canvas, mix(top, bot, y / HEIGHT), (0, y, WIDTH, 8))
        cx, cy = BX + COLS * CELL // 2, BY + ROWS * CELL // 2
        col = tuple(int(c * 255) for c in colorsys.hsv_to_rgb((hue + 0.5) % 1, 0.7, 1))
        for r in self.rings:
            pygame.draw.circle(canvas, shade(col, 0.4 * (1 - r / 950)), (cx, cy), int(r), 3)
        for x, y, z in self.stars:
            b = int(80 + 175 * z)
            ln = 2 + z * 16 * (1 + self.pulse)
            pygame.draw.line(canvas, (b, b, min(255, b + 40)), (x, y), (x, y - ln), 1 if z < 0.7 else 2)


# ============================================================ ピース
class Piece:
    def __init__(self, kind):
        self.kind = kind
        self.m = [row[:] for row in SHAPES[kind]]
        self.x = (COLS - len(self.m[0])) // 2
        top = min(r for r, row in enumerate(self.m) if any(row))
        self.y = -top
        self.px, self.py = float(self.x), float(self.y)


# ============================================================ ゲーム本体
class Game:
    def __init__(self):
        self.sounds = Sounds()
        self.bg = Background()
        self.fx = FX()
        self.t = 0.0
        self.state = "title"
        self.paused = False
        self.best = self.load_best()
        self.deco = [self.new_deco(random.uniform(0, HEIGHT)) for _ in range(16)]
        self.board_bg = pygame.Surface((COLS * CELL, ROWS * CELL), pygame.SRCALPHA)
        self.board_bg.fill((5, 6, 20, 175))
        self.flash_surf = pygame.Surface((WIDTH, HEIGHT))
        self.vig = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for i in range(70):
            pygame.draw.rect(self.vig, (0, 0, 0, int(150 * (1 - i / 70) ** 2)), (i, i, WIDTH - 2 * i, HEIGHT - 2 * i), 1)
        self.scan = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for y in range(0, HEIGHT, 3):
            pygame.draw.line(self.scan, (0, 0, 0, 38), (0, y), (WIDTH, y))
        self.reset()

    # ---------- ハイスコア
    def load_best(self):
        try:
            with open(HI_FILE) as f:
                return int(f.read().strip())
        except Exception:
            return 0

    def save_best(self):
        try:
            with open(HI_FILE, "w") as f:
                f.write(str(self.best))
        except Exception:
            pass

    # ---------- 初期化
    def reset(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.bag = []
        self.queue = [self.draw_kind() for _ in range(5)]
        self.hold, self.hold_used = None, False
        self.score, self.disp_score = 0, 0.0
        self.lines, self.level = 0, 1
        self.combo, self.b2b = -1, False
        self.fall_t = self.lock_t = 0.0
        self.lock_resets, self.lowest = 0, -99
        self.das = self.arr_t = 0.0
        self.hdir = 0
        self.clear_rows, self.clear_t = [], 0.0
        self.over_t = 0.0
        self.cur = None
        self.fx = FX()

    def start(self):
        self.reset()
        self.state = "play"
        self.paused = False
        self.sounds.play("go")
        self.sounds.play_bgm()
        self.fx.popup("READY?  GO!", BX + COLS * CELL / 2, BY + 200, (255, 255, 255), 56, 1.3)
        self.fx.flash, self.fx.flash_color = 0.6, (120, 160, 255)
        self.spawn()

    def draw_kind(self):
        if not self.bag:
            self.bag = list(ORDER)
            random.shuffle(self.bag)
        return self.bag.pop()

    def spawn(self, kind=None):
        if kind is None:
            kind = self.queue.pop(0)
            self.queue.append(self.draw_kind())
        self.cur = Piece(kind)
        self.fall_t = self.lock_t = 0.0
        self.lock_resets, self.lowest = 0, self.cur.y
        if self.collide(self.cur.m, self.cur.x, self.cur.y):
            self.game_over()

    # ---------- 判定
    def collide(self, m, x, y):
        for r, row in enumerate(m):
            for c, v in enumerate(row):
                if v:
                    gx, gy = x + c, y + r
                    if gx < 0 or gx >= COLS or gy >= ROWS:
                        return True
                    if gy >= 0 and self.grid[gy][gx]:
                        return True
        return False

    def ghost_y(self):
        p = self.cur
        y = p.y
        while not self.collide(p.m, p.x, y + 1):
            y += 1
        return y

    def cell_center(self, gx, gy):
        return BX + gx * CELL + CELL / 2, BY + gy * CELL + CELL / 2

    def gravity(self):
        return max(0.012, (0.8 - (self.level - 1) * 0.007) ** (self.level - 1))

    # ---------- 操作
    def touched(self):
        if self.lock_t > 0 and self.lock_resets < 15:
            self.lock_t = 0.0
            self.lock_resets += 1

    def move(self, dx):
        p = self.cur
        if p and not self.collide(p.m, p.x + dx, p.y):
            p.x += dx
            self.touched()
            self.sounds.play("move")
            cx, cy = self.cell_center(p.x + len(p.m[0]) / 2 - 0.5, p.y + len(p.m) / 2)
            self.fx.burst(cx - dx * 40, cy, COLORS[p.kind], n=3, speed=120, size=3, life=(0.2, 0.4), grav=100)
            return True
        return False

    def rotate(self, d):
        p = self.cur
        m = rot_cw(p.m) if d > 0 else rot_ccw(p.m)
        for dx, dy in KICKS:
            if not self.collide(m, p.x + dx, p.y + dy):
                p.m, p.x, p.y = m, p.x + dx, p.y + dy
                self.touched()
                self.sounds.play("rotate")
                cx, cy = self.cell_center(p.x + len(m[0]) / 2 - 0.5, p.y + len(m) / 2 - 0.5)
                self.fx.burst(cx, cy, COLORS[p.kind], n=8, speed=180, size=3, life=(0.2, 0.5), grav=0)
                self.fx.ring(cx, cy, COLORS[p.kind], maxr=50, life=0.25, width=3)
                return

    def do_hold(self):
        if self.hold_used:
            return
        p = self.cur
        cx, cy = self.cell_center(p.x + 1.5, p.y + 1)
        self.fx.burst(cx, cy, COLORS[p.kind], n=24, speed=300, size=4)
        self.fx.ring(cx, cy, COLORS[p.kind], maxr=120, life=0.4)
        self.sounds.play("hold")
        kind, self.hold = p.kind, (self.hold or None)
        old = self.hold
        self.hold = kind
        self.spawn(old)
        self.hold_used = True

    def hard_drop(self):
        p = self.cur
        y0, gy = p.y, self.ghost_y()
        dist = gy - y0
        for c in range(len(p.m[0])):
            rows = [r for r in range(len(p.m)) if p.m[r][c]]
            if not rows:
                continue
            x = BX + (p.x + c) * CELL
            ytop = max(BY, BY + (y0 + min(rows)) * CELL)
            ybot = BY + (gy + max(rows) + 1) * CELL
            if ybot > ytop:
                self.fx.streak(x, ytop, ybot, CELL, COLORS[p.kind])
                for _ in range(min(6, 2 + dist // 3)):
                    self.fx.burst(x + random.uniform(0, CELL), random.uniform(ytop, ybot), COLORS[p.kind],
                                  n=1, speed=60, size=3, life=(0.3, 0.7), grav=-50)
            self.fx.burst(x + CELL / 2, ybot, COLORS[p.kind], n=14, speed=300, size=4, life=(0.3, 0.8), grav=450)
        cx = BX + (p.x + len(p.m[0]) / 2) * CELL
        self.fx.ring(cx, BY + (gy + len(p.m)) * CELL - CELL, COLORS[p.kind], maxr=140, life=0.45)
        self.fx.shake += 7 + min(dist, 20) * 0.4
        self.fx.zoom += 0.012
        self.score += 2 * dist
        p.y = gy
        p.py = gy
        self.sounds.play("hard")
        self.lock(hard=True)

    # ---------- ロック・ライン消去
    def lock(self, hard=False):
        p = self.cur
        cells, over = [], False
        for r, row in enumerate(p.m):
            for c, v in enumerate(row):
                if v:
                    gx, gy = p.x + c, p.y + r
                    if gy < 0:
                        over = True
                        continue
                    self.grid[gy][gx] = p.kind
                    cells.append((gx, gy))
        for gx, gy in cells:
            cx, cy = self.cell_center(gx, gy)
            self.fx.burst(cx, cy, COLORS[p.kind], n=4, speed=160, size=3, life=(0.2, 0.6))
        if not hard:
            self.fx.shake += 2.5
            self.sounds.play("lock")
        self.cur = None
        if over:
            self.game_over()
            return
        full = [r for r in range(ROWS) if all(self.grid[r])]
        if full:
            self.start_clear(full)
        else:
            self.combo = -1
            self.hold_used = False
            self.spawn()

    def start_clear(self, rows):
        n = len(rows)
        self.state = "clearing"
        self.clear_rows, self.clear_t = rows, 0.0
        self.combo += 1
        cx = BX + COLS * CELL / 2
        cy = BY + (sum(rows) / n) * CELL + CELL / 2
        names = {1: "SINGLE", 2: "DOUBLE", 3: "TRIPLE", 4: "TETRIS!!"}
        pcol = {1: (200, 230, 255), 2: (120, 255, 160), 3: (255, 220, 80), 4: (255, 80, 200)}[n]
        self.fx.popup(names[n], cx, cy - 10, pcol, [0, 40, 48, 56, 76][n], 1.5)
        self.fx.flash, self.fx.flash_color = [0, 0.25, 0.4, 0.55, 0.95][n], pcol
        self.fx.shake += [0, 4, 9, 14, 30][n]
        self.fx.zoom += [0, 0.01, 0.02, 0.035, 0.08][n]
        for r in rows:
            self.fx.ring(cx, BY + r * CELL + CELL / 2, pcol, maxr=200 + 60 * n, life=0.7, width=6)
        base = [0, 100, 300, 500, 800][n] * self.level
        if n == 4:
            if self.b2b:
                base = int(base * 1.5)
                self.fx.popup("BACK-TO-BACK!", cx, cy + 55, (255, 215, 0), 34, 1.6)
            self.b2b = True
        else:
            self.b2b = False
        if self.combo >= 1:
            base += 50 * self.combo * self.level
            self.fx.popup(f"{self.combo} COMBO!", cx, cy - 70, rainbow(self.t), 38 + min(self.combo, 8) * 2, 1.4)
            self.sounds.play("combo")
        self.score += base
        self.sounds.play(f"clear{n}")

    def update_clear(self, dt):
        self.clear_t += dt
        prog = min(1.0, self.clear_t / CLEAR_TIME)
        col = int(prog * COLS)
        for r in self.clear_rows:
            x, y = self.cell_center(min(col, COLS - 1), r)
            self.fx.burst(x, y, None, n=3, speed=260, size=3, life=(0.2, 0.6), grav=-80)
        if self.clear_t >= CLEAR_TIME:
            self.finish_clear()

    def finish_clear(self):
        rows = self.clear_rows
        n = len(rows)
        for r in rows:
            for c in range(COLS):
                x, y = self.cell_center(c, r)
                k = self.grid[r][c]
                self.fx.burst(x, y, COLORS[k] if k else None, n=5 + n * 2, speed=250 + 80 * n, size=4 + n * 0.5,
                              life=(0.5, 1.2), grav=600)
                if random.random() < 0.3:
                    self.fx.burst(x, y, None, n=2, speed=400, size=3)
        keep = [row for i, row in enumerate(self.grid) if i not in rows]
        self.grid = [[None] * COLS for _ in rows] + keep
        old = self.level
        self.lines += n
        self.level = self.lines // 10 + 1
        self.clear_rows = []
        self.state = "play"
        if self.level > old:
            self.level_up()
        if not any(any(row) for row in self.grid):
            self.perfect_clear()
        self.hold_used = False
        self.spawn()

    def level_up(self):
        cx, cy = BX + COLS * CELL / 2, BY + ROWS * CELL / 2
        self.fx.popup(f"LEVEL {self.level}!", cx, cy - 60, (255, 255, 255), 64, 1.8, pop=True)
        self.sounds.play("level")
        self.fx.flash, self.fx.flash_color = 0.8, (255, 255, 255)
        self.fx.zoom += 0.05
        for i in range(5):
            self.fx.after(i * 0.12, lambda i=i: self.fx.ring(cx, cy, rainbow(i / 5), maxr=500, life=0.9, width=8))
        for _ in range(8):
            self.fx.burst(random.choice((BX, BX + COLS * CELL)), random.uniform(BY, BY + ROWS * CELL), None,
                          n=25, speed=400, size=4, life=(0.6, 1.4), grav=250)

    def perfect_clear(self):
        cx, cy = BX + COLS * CELL / 2, BY + ROWS * CELL / 2
        self.score += 3000 * self.level
        self.fx.popup("PERFECT CLEAR!!", cx, cy - 20, (255, 235, 90), 56, 2.5)
        self.sounds.play("perfect")
        self.fx.flash, self.fx.flash_color = 1.0, (255, 235, 120)
        for i in range(12):
            def shot():
                x = random.uniform(BX, BX + COLS * CELL)
                y = random.uniform(BY, BY + ROWS * CELL * 0.7)
                c = random.choice(RAINBOW)
                self.fx.burst(x, y, c, n=60, speed=420, size=5, life=(0.7, 1.5), grav=200)
                self.fx.ring(x, y, c, maxr=150, life=0.6)
                self.fx.shake += 4
            self.fx.after(0.15 * i, shot)

    def game_over(self):
        self.state = "over"
        self.cur = None
        self.over_t = 0.0
        self.sounds.stop_bgm(600)
        self.sounds.play("over")
        for r in range(ROWS):
            for c in range(COLS):
                k = self.grid[r][c]
                if k:
                    x, y = self.cell_center(c, r)
                    self.fx.burst(x, y, COLORS[k], n=6, speed=450, size=4, life=(0.6, 1.6), grav=700)
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.fx.shake += 32
        self.fx.zoom += 0.06
        self.fx.flash, self.fx.flash_color = 0.9, (255, 40, 40)
        if self.score > self.best:
            self.best = self.score
            self.save_best()

    # ---------- 入力・更新
    def handle(self, e):
        if e.type == pygame.QUIT:
            pygame.quit()
            sys.exit()
        if e.type != pygame.KEYDOWN:
            return
        k = e.key
        if k == pygame.K_ESCAPE:
            pygame.quit()
            sys.exit()
        if k == pygame.K_m:
            self.sounds.toggle_music(self.state in ("play", "clearing") and not self.paused)
            return
        if self.state == "title":
            if k in (pygame.K_SPACE, pygame.K_RETURN):
                self.start()
            return
        if k == pygame.K_r or (self.state == "over" and k in (pygame.K_RETURN, pygame.K_SPACE) and self.over_t > 0.8):
            self.start()
            return
        if k == pygame.K_p and self.state != "over":
            self.paused = not self.paused
            self.sounds.pause(self.paused)
            return
        if self.paused or self.state != "play" or not self.cur:
            return
        if k in (pygame.K_UP, pygame.K_x):
            self.rotate(1)
        elif k in (pygame.K_z, pygame.K_LCTRL):
            self.rotate(-1)
        elif k == pygame.K_SPACE:
            self.hard_drop()
        elif k in (pygame.K_c, pygame.K_LSHIFT, pygame.K_RSHIFT):
            self.do_hold()

    def update(self, dt, keys):
        self.t += dt
        active = self.state in ("play", "clearing") and not self.paused
        self.bg.update(dt, self.level, active)
        if self.state == "title":
            for d in self.deco:
                d[2] += d[3] * dt
                if d[2] > HEIGHT + 100:
                    d[:] = self.new_deco(-100)
            return
        if self.paused:
            return
        self.fx.update(dt)
        if self.disp_score < self.score:
            self.disp_score = min(self.score, self.disp_score + max(1.0, (self.score - self.disp_score) * dt * 8))
        if self.state == "play":
            self.update_play(dt, keys)
        elif self.state == "clearing":
            self.update_clear(dt)
        elif self.state == "over":
            self.over_t += dt
            if random.random() < 0.5:
                self.fx.burst(random.uniform(BX, BX + COLS * CELL), BY + ROWS * CELL, (255, 70, 50),
                              n=1, speed=60, size=4, life=(1, 2), grav=-120)

    def update_play(self, dt, keys):
        p = self.cur
        if not p:
            return
        d = int(bool(keys[pygame.K_RIGHT])) - int(bool(keys[pygame.K_LEFT]))
        if d == 0:
            self.hdir = 0
            self.das = self.arr_t = 0.0
        elif d != self.hdir:
            self.hdir, self.das, self.arr_t = d, 0.0, 0.0
            self.move(d)
        else:
            self.das += dt
            if self.das >= DAS:
                self.arr_t += dt
                while self.arr_t >= ARR:
                    self.arr_t -= ARR
                    if not self.move(d):
                        break
        soft = bool(keys[pygame.K_DOWN])
        interval = self.gravity()
        if soft:
            interval = min(interval, 0.03)
        self.fall_t += dt
        while self.fall_t >= interval:
            if not self.collide(p.m, p.x, p.y + 1):
                p.y += 1
                self.fall_t -= interval
                if soft:
                    self.score += 1
                    cx, cy = self.cell_center(p.x + len(p.m[0]) / 2 - 0.5, p.y + len(p.m) - 1)
                    self.fx.burst(cx, cy, COLORS[p.kind], n=2, speed=100, size=3, life=(0.2, 0.5), grav=-100)
                if p.y > self.lowest:
                    self.lowest = p.y
                    self.lock_resets = 0
            else:
                self.fall_t = 0.0
                break
        if self.collide(p.m, p.x, p.y + 1):
            self.lock_t += dt
            if self.lock_t >= LOCK_DELAY:
                self.lock()
                return
        else:
            self.lock_t = 0.0
        k = min(1.0, dt * 35)
        p.px += (p.x - p.px) * k
        p.py += (p.y - p.py) * k

    # ---------- タイトル用の背景ブロック
    def new_deco(self, y):
        kind = random.choice(ORDER)
        m = SHAPES[kind]
        for _ in range(random.randint(0, 3)):
            m = rot_cw(m)
        return [kind, random.uniform(0, WIDTH - 100), y, random.uniform(40, 160), m]

    # ============================================================ 描画
    def draw(self, canvas):
        self.bg.draw(canvas, self.level)
        if self.state == "title":
            self.draw_title(canvas)
        else:
            self.draw_board(canvas)
            self.draw_hud(canvas)
            self.fx.draw(canvas)
            self.fx.draw_texts(canvas)
            if self.state == "over":
                self.draw_over(canvas)
            if self.paused:
                s = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
                s.fill((0, 0, 20, 170))
                canvas.blit(s, (0, 0))
                draw_text(canvas, "PAUSED", 80, (255, 255, 255), (WIDTH // 2, HEIGHT // 2 - 20), "center")
                draw_text(canvas, "press P to resume", 24, (170, 190, 255), (WIDTH // 2, HEIGHT // 2 + 50), "center")

    def draw_title(self, canvas):
        for kind, x, y, sp, m in self.deco:
            sprite = cell_sprite(shade(COLORS[kind], 0.55), 28)
            for r, row in enumerate(m):
                for c, v in enumerate(row):
                    if v:
                        canvas.blit(sprite, (x + c * 28, y + r * 28))
        word = "TETRIS"
        total = 6 * 112
        x0 = WIDTH // 2 - total // 2 + 56
        for i, ch in enumerate(word):
            col = rainbow(self.t * 0.4 + i * 0.12)
            y = 270 + math.sin(self.t * 3 + i * 0.7) * 18
            s = text_surf(ch, 140, col)
            canvas.blit(glow(90, col, 0.35), (x0 + i * 112 - 90, y - 90 + 70), special_flags=pygame.BLEND_RGB_ADD)
            canvas.blit(s, s.get_rect(center=(x0 + i * 112, y + 70)))
        draw_text(canvas, "N E O N   B L A S T", 38, rainbow(self.t * 0.3 + 0.5), (WIDTH // 2, 150), "center")
        if int(self.t * 2) % 2 == 0:
            draw_text(canvas, "PRESS  SPACE  TO  START", 34, (255, 255, 255), (WIDTH // 2, 500), "center")
        lines = ["LEFT/RIGHT move    DOWN soft drop    UP / X rotate    Z rotate back",
                 "SPACE hard drop    C / SHIFT hold    P pause    M music    R restart"]
        for i, l in enumerate(lines):
            draw_text(canvas, l, 17, (150, 170, 230), (WIDTH // 2, 600 + i * 28), "center", outline=False)
        if self.best:
            draw_text(canvas, f"BEST  {self.best}", 28, (255, 215, 0), (WIDTH // 2, 555), "center")

    def box(self, canvas, rect, title=None):
        s = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
        pygame.draw.rect(s, (8, 10, 30, 175), (0, 0, rect[2], rect[3]), border_radius=10)
        canvas.blit(s, (rect[0], rect[1]))
        pygame.draw.rect(canvas, shade(rainbow(self.t * 0.15), 0.8), rect, 2, border_radius=10)
        if title:
            draw_text(canvas, title, 18, (150, 170, 255), (rect[0] + rect[2] // 2, rect[1] + 6), "midtop")

    def draw_board(self, canvas):
        col = rainbow(self.t * 0.2)
        pulse = self.bg.pulse
        for i in range(1, 9):
            pygame.draw.rect(canvas, shade(col, (0.35 + 0.35 * pulse) * (1 - i / 9)),
                             (BX - i, BY - i, COLS * CELL + 2 * i, ROWS * CELL + 2 * i), 1, border_radius=6)
        canvas.blit(self.board_bg, (BX, BY))
        gc = (28, 34, 70)
        for i in range(COLS + 1):
            pygame.draw.line(canvas, gc, (BX + i * CELL, BY), (BX + i * CELL, BY + ROWS * CELL))
        for i in range(ROWS + 1):
            pygame.draw.line(canvas, gc, (BX, BY + i * CELL), (BX + COLS * CELL, BY + i * CELL))
        pygame.draw.rect(canvas, col, (BX - 2, BY - 2, COLS * CELL + 4, ROWS * CELL + 4), 2, border_radius=4)

        gr = 24 + 4 * int(pulse * 2)
        for r in range(ROWS):
            if r in self.clear_rows:
                continue
            for c in range(COLS):
                k = self.grid[r][c]
                if k:
                    cx, cy = self.cell_center(c, r)
                    canvas.blit(glow(gr, COLORS[k], 0.3), (cx - gr, cy - gr), special_flags=pygame.BLEND_RGB_ADD)
        for r in range(ROWS):
            if r in self.clear_rows:
                continue
            for c in range(COLS):
                k = self.grid[r][c]
                if k:
                    canvas.blit(cell_sprite(COLORS[k]), (BX + c * CELL, BY + r * CELL))

        for r in self.clear_rows:
            for c in range(COLS):
                t = self.clear_t
                colr = (255, 255, 255) if int(t * 24) % 2 == 0 else rainbow(c / COLS + t * 2)
                sz = int(CELL * (1 + 0.3 * math.sin(min(1.0, t / CLEAR_TIME) * math.pi)))
                cx, cy = self.cell_center(c, r)
                canvas.blit(glow(40, colr, 0.6), (cx - 40, cy - 40), special_flags=pygame.BLEND_RGB_ADD)
                pygame.draw.rect(canvas, colr, (cx - sz / 2, cy - sz / 2, sz, sz), border_radius=4)

        p = self.cur
        if p and self.state == "play":
            gy = self.ghost_y()
            col_p = COLORS[p.kind]
            for r, row in enumerate(p.m):
                for c, v in enumerate(row):
                    if v and gy + r >= 0:
                        pygame.draw.rect(canvas, shade(col_p, 0.85), (BX + (p.x + c) * CELL + 1, BY + (gy + r) * CELL + 1,
                                                                      CELL - 2, CELL - 2), 2, border_radius=4)
            lock_flash = self.lock_t / LOCK_DELAY
            for r, row in enumerate(p.m):
                for c, v in enumerate(row):
                    if v and p.y + r >= 0:
                        x = BX + (p.px + c) * CELL
                        y = BY + (p.py + r) * CELL
                        canvas.blit(glow(46, col_p, 0.55), (x + CELL / 2 - 46, y + CELL / 2 - 46),
                                    special_flags=pygame.BLEND_RGB_ADD)
                        canvas.blit(cell_sprite(col_p), (x, y))
                        if lock_flash > 0.05:
                            f = pygame.Surface((CELL, CELL))
                            f.fill(shade((255, 255, 255), lock_flash * 0.5))
                            canvas.blit(f, (x, y), special_flags=pygame.BLEND_RGB_ADD)

    def draw_mini(self, canvas, kind, cx, cy, size, dim=False):
        m = SHAPES[kind]
        rs = [r for r, row in enumerate(m) if any(row)]
        cs = [c for c in range(len(m[0])) if any(row[c] for row in m)]
        w, h = (max(cs) - min(cs) + 1) * size, (max(rs) - min(rs) + 1) * size
        ox, oy = cx - w / 2, cy - h / 2
        col = shade(COLORS[kind], 0.35 if dim else 1.0)
        sprite = cell_sprite(col, size)
        if not dim:
            canvas.blit(glow(int(size * 3), col, 0.35), (cx - size * 3, cy - size * 3), special_flags=pygame.BLEND_RGB_ADD)
        for r, row in enumerate(m):
            for c, v in enumerate(row):
                if v:
                    canvas.blit(sprite, (ox + (c - min(cs)) * size, oy + (r - min(rs)) * size))

    def stat(self, canvas, label, value, y, h, color=(255, 255, 255)):
        self.box(canvas, (30, y, 210, h), label)
        draw_text(canvas, value, 34, color, (225, y + h - 14), "bottomright")

    def draw_hud(self, canvas):
        self.box(canvas, (30, 60, 210, 130), "HOLD")
        if self.hold:
            self.draw_mini(canvas, self.hold, 135, 135, 26, self.hold_used)
        self.stat(canvas, "SCORE", str(int(self.disp_score)), 205, 100, (255, 255, 255))
        draw_text(canvas, f"BEST {self.best}", 16, (255, 215, 0), (225, 205 + 28), "topright", outline=False)
        self.stat(canvas, "LEVEL", str(self.level), 320, 75, rainbow(self.t * 0.5))
        self.stat(canvas, "LINES", str(self.lines), 410, 75)
        if self.combo >= 1:
            sc = 1 + 0.15 * math.sin(self.t * 12)
            s = pygame.transform.rotozoom(text_surf(f"COMBO x{self.combo}", 30, rainbow(self.t * 2)), 0, sc)
            canvas.blit(s, s.get_rect(center=(135, 520)))
        if self.b2b:
            draw_text(canvas, "BACK-TO-BACK", 20, (255, 215, 0), (135, 560), "center")
        self.box(canvas, (620, 60, 200, 380), "NEXT")
        for i in range(3):
            self.draw_mini(canvas, self.queue[i], 720, 140 + i * 105, 24 if i else 28)
        lines = ["LEFT/RIGHT  move", "DOWN  soft drop", "UP / X  rotate", "Z  rotate back", "SPACE  hard drop",
                 "C / SHIFT  hold", "P pause  M music", "R restart"]
        for i, l in enumerate(lines):
            draw_text(canvas, l, 14, (130, 150, 210), (625, 470 + i * 21), outline=False)

    def draw_over(self, canvas):
        cx = BX + COLS * CELL // 2
        s = pygame.Surface((COLS * CELL, ROWS * CELL), pygame.SRCALPHA)
        s.fill((20, 0, 0, min(150, int(self.over_t * 200))))
        canvas.blit(s, (BX, BY))
        if self.over_t > 0.3:
            sc = 1 + 0.05 * math.sin(self.t * 6)
            g = pygame.transform.rotozoom(text_surf("GAME OVER", 52, (255, 70, 70)), 0, sc)
            canvas.blit(g, g.get_rect(center=(cx, BY + 230)))
            draw_text(canvas, f"SCORE  {self.score}", 30, (255, 255, 255), (cx, BY + 300), "center")
            if self.score >= self.best and self.score > 0:
                draw_text(canvas, "NEW RECORD!", 30, rainbow(self.t * 2), (cx, BY + 345), "center")
            if self.over_t > 0.8 and int(self.t * 2) % 2 == 0:
                draw_text(canvas, "ENTER / R  RETRY", 24, (255, 255, 255), (cx, BY + 410), "center")

    # ---------- 画面出力(フラッシュ・ビネット・シェイク・ズームパンチ)
    def present(self, screen, canvas):
        fx = self.fx
        if fx.flash > 0.01:
            self.flash_surf.fill(shade(fx.flash_color, min(1.0, fx.flash) * 0.8))
            canvas.blit(self.flash_surf, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        canvas.blit(self.vig, (0, 0))
        canvas.blit(self.scan, (0, 0))
        ox = oy = 0
        if fx.shake > 0.3:
            amp = min(fx.shake, 40)
            ox, oy = int(random.uniform(-amp, amp)), int(random.uniform(-amp, amp))
        if fx.zoom > 0.003:
            k = 1 + min(fx.zoom, 0.15)
            w, h = int(WIDTH * k), int(HEIGHT * k)
            screen.blit(pygame.transform.scale(canvas, (w, h)), ((WIDTH - w) // 2 + ox, (HEIGHT - h) // 2 + oy))
        else:
            screen.fill((0, 0, 0))
            screen.blit(canvas, (ox, oy))


# ============================================================ メイン
def main():
    pygame.mixer.pre_init(22050, -16, 1, 512)
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("NEON BLAST TETRIS")
    clock = pygame.time.Clock()
    canvas = pygame.Surface((WIDTH, HEIGHT))
    screen.fill((0, 0, 0))
    draw_text(screen, "LOADING...", 40, (255, 255, 255), (WIDTH // 2, HEIGHT // 2), "center")
    pygame.display.flip()
    game = Game()
    while True:
        dt = min(clock.tick(FPS) / 1000.0, 0.05)
        for e in pygame.event.get():
            game.handle(e)
        game.update(dt, pygame.key.get_pressed())
        game.draw(canvas)
        game.present(screen, canvas)
        pygame.display.flip()


if __name__ == "__main__":
    main()

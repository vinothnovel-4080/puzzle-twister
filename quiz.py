"""Draws the quiz reels for the 5:47 pm slot (planned in trends.json, content in quiz_bank.py):
  quiz_flags    guess the flag, 5 rounds from easy to impossible
  quiz_higher   which country has more people / more land, 5 rounds
  quiz_missing  what's missing, 3 memory rounds
Every answer is shown in the reel, and it ends with "comment your score".

Every frame is drawn (30 fps), so cards pop in, timers run smoothly and scores count up.
trend.py calls build(); to draw some by hand: python quiz.py <post id ...> [--stills]
Env: TREND_OUT, EMOJI_FONT, FONT_DIR, KOKORO_DIR, REELS_TMP, FFMPEG (default: ffmpeg)
"""
import hashlib, math, os, subprocess, sys
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFilter
import reels as B
import trend as TR
import trends_common as T
import quiz_bank as Q
R = B.R

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = TR.OUT
FLAGS = os.path.join(HERE, "flags")
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
W, H, FPS, SR = 1080, 1920, 30, B.SR
LANCZOS = TR.LANCZOS
WHITE, INK = R.WHITE, R.INK
GREEN, RED, YELLOW = (34, 190, 110), (235, 80, 80), (255, 210, 60)


# ---------------- drawing helpers ----------------
def ease(x):
    """0..1 with a small overshoot, for pop-ins."""
    x = min(1.0, max(0.0, x))
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


def mix_col(a, b, k):
    return tuple(int(x * (1 - k) + y * k) for x, y in zip(a, b))


_bg = {}
def background(c1, c2):
    key = (c1, c2)
    if key not in _bg:
        g = np.linspace(0, 1, H)[:, None, None]
        a = np.array(c1)[None, None] * (1 - g) + np.array(c2)[None, None] * g
        img = Image.fromarray(np.repeat(a, W, axis=1).astype(np.uint8))
        yy, xx = np.mgrid[0:H, 0:W]
        glow = 34 * np.exp(-((xx - 120) ** 2 + (yy - 180) ** 2) / (2 * 380 ** 2)) \
            + 26 * np.exp(-((xx - 1000) ** 2 + (yy - 1750) ** 2) / (2 * 380 ** 2))
        img.paste(WHITE, (0, 0), Image.fromarray(glow.astype(np.uint8)))
        _bg[key] = img
    return _bg[key].copy()


_rr = {}
def box(img, xy, radius, fill, shadow=True):
    """Smooth rounded rectangle with a soft shadow."""
    x0, y0, x1, y1 = (int(v) for v in xy)
    w, h = x1 - x0, y1 - y0
    if w < 4 or h < 4:
        return
    key = (w, h, radius)
    if key not in _rr:
        m = Image.new("L", (w * 2, h * 2), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=radius * 2, fill=255)
        m = m.resize((w, h), LANCZOS)
        s = Image.new("L", (w + 60, h + 60), 0)
        s.paste(m.point(lambda v: v * 70 // 255), (30, 30))
        _rr[key] = (m, s.filter(ImageFilter.GaussianBlur(12)))
        if len(_rr) > 400:
            _rr.pop(next(iter(_rr)))
    m, s = _rr[key]
    if shadow:
        img.paste((0, 0, 0), (x0 - 30, y0 - 18), s)
    img.paste(fill, (x0, y0), m)


def fit(d, text, size, maxw, path=None):
    path = path or R.BOLD
    while size > 20 and d.textlength(text, font=R.font(path, size)) > maxw:
        size -= 2
    return R.font(path, size)


def text(img, cx, cy, s, size, fill=WHITE, maxw=960, path=None):
    d = ImageDraw.Draw(img)
    R.ctext(d, cx, cy, s, fit(d, s, size, maxw, path), fill)


def header(img, l1, l2, acc, y=235):
    text(img, W / 2, y - 95, "PUZZLE TWISTER", 34, mix_col(WHITE, acc, 0.25))
    text(img, W / 2, y, l1, 82)
    if l2:
        text(img, W / 2, y + 98, l2, 58, acc)


def timer_bar(img, left, y, acc):
    """left: 1 -> 0"""
    x0, x1 = 110, W - 110
    box(img, (x0, y, x1, y + 30), 15, (10, 14, 34), shadow=False)
    w = (x1 - x0) * max(0, min(1, left))
    if w > 30:
        ImageDraw.Draw(img).rounded_rectangle([x0, y, x0 + w, y + 30], radius=15,
                                              fill=RED if left < 0.3 else acc)


def dots(img, n, i, y, acc):
    """Progress dots: which round we're on."""
    d = ImageDraw.Draw(img)
    for k in range(n):
        cx = W / 2 + (k - (n - 1) / 2) * 64
        r = 20 if k == i else 13
        d.ellipse([cx - r, y - r, cx + r, y + r], fill=acc if k <= i else (70, 78, 116))


def emoji(img, ch, cx, cy, size, angle=0):
    if size < 6:
        return
    e = TR.emoji_img(ch, int(size))
    if angle:
        e = e.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    img.paste(e, (int(cx - e.width / 2), int(cy - e.height / 2)), e)


def score_rows(img, t, rows):
    """End card: what each score means, sliding in one by one."""
    for i, (s, n, e) in enumerate(rows):
        kk = min(1, max(0, (t - 0.12 * i) / 0.25))
        y, dx = 580 + i * 220, int(700 * (1 - kk) ** 2)
        box(img, (110 + dx, y, 970 + dx, y + 180), 36, WHITE)
        emoji(img, e, 210 + dx, y + 90, 110)
        d = ImageDraw.Draw(img)
        d.text((310 + dx, y + 24), s, font=R.font(R.BOLD, 62), fill=INK)
        d.text((312 + dx, y + 108), n, font=R.font(R.SEMI, 38), fill=R.MUTED)


# ---------------- sound ----------------
def ding():
    return 0.32 * (B.note(1046, 0.7, "bell") + B.note(1568, 0.7, "bell"))


def whoosh():
    n = int(0.28 * SR)
    x = np.random.default_rng(3).standard_normal(n)
    x = np.convolve(x, np.ones(14) / 14, "same") * np.sin(np.linspace(0, np.pi, n)) ** 2
    return (0.55 * x).astype(np.float32)


def pop():
    t = np.arange(int(0.09 * SR)) / SR
    return (0.4 * np.sin(2 * np.pi * (420 + 2600 * t) * t) * np.exp(-t * 38)).astype(np.float32)


def say(s, voice=None, speed=1.08):
    """Speak a line; clips are kept in the temp folder so rebuilding is quick."""
    fp = os.path.join(B.TMP, "say_" + hashlib.md5(f"{voice}|{speed}|{s}".encode()).hexdigest()[:12] + ".npy")
    if os.path.exists(fp):
        return np.load(fp)
    old, B.VOICE = B.VOICE, voice or "af_heart"
    try:
        v = B.tts(s, speed)
    finally:
        B.VOICE = old
    v = v / np.max(np.abs(v))
    part = f"{fp[:-4]}_{os.getpid()}.npy"      # several reels are drawn at once: never share a half-written file
    np.save(part, v)
    try:
        os.replace(part, fp)
    except PermissionError:                    # Windows: another process is reading the same clip
        os.remove(part)
    return v


def secs(clip):
    return len(clip) / SR


class Reel:
    """Scenes in order, each (seconds, draw(t) -> image), plus sounds at absolute times."""
    def __init__(self, name, seed):
        self.name, self.seed, self.t = name, seed, 0.0
        self.scenes, self.vo, self.fx, self.stills = [], [], [], []

    def scene(self, dur, draw, still=0.8):
        dur = round(dur * FPS) / FPS
        self.scenes.append((dur, draw))
        self.stills.append((draw, dur * still))
        self.t += dur

    def voice(self, clip, at=0.0):
        self.vo.append((clip, self.t + at))

    def sound(self, clip, at=0.0):
        self.fx.append((clip, self.t + at))

    def ticks(self, start, dur):
        for i in range(int(dur)):
            left = dur - i
            self.sound((0.4 if left <= 3 else 0.16) * B.tick(), start + i)

    def audio(self, path):
        n = int(self.t * SR)
        B.TOTAL = self.t
        m = B.music(self.seed)
        m = np.pad(m, (0, max(0, n - len(m))))[:n]
        m = m / np.max(np.abs(m)) * 0.26
        vo, fx = np.zeros(n, np.float32), np.zeros(n, np.float32)
        for c, t in self.vo:
            assert t + secs(c) <= self.t + 0.05, f"{self.name}: voice at {t:.1f}s runs past the end"
            B.add(vo, c, t)
        ends = sorted((t, t + secs(c)) for c, t in self.vo)
        for (_, e), (s, _) in zip(ends, ends[1:]):
            assert s >= e - 0.02, f"{self.name}: two voices overlap at {s:.1f}s"
        for c, t in self.fx:
            B.add(fx, c, t)
        k = int(0.15 * SR)
        env = np.convolve(np.abs(vo), np.ones(k) / k, mode="same")
        out = m * (1 - 0.7 * np.clip(env / 0.02, 0, 1)) + vo * 0.85 + fx
        f = int(0.4 * SR)
        out[-f:] *= np.linspace(1, 0, f)
        sf.write(path, out / max(1.0, np.max(np.abs(out)) / 0.95), SR)

    def render(self, stills_only=False):
        os.makedirs(OUT, exist_ok=True)
        ims = [dr(t).resize((360, 640), LANCZOS) for dr, t in self.stills]
        cols = 6
        sheet = Image.new("RGB", (cols * 370, math.ceil(len(ims) / cols) * 650), (90, 90, 90))
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % cols) * 370 + 5, (i // cols) * 650 + 5))
        sheet.save(os.path.join(B.TMP, self.name + "_sheet.png"))
        if stills_only:
            print(f"{self.name}: {self.t:.1f}s planned", flush=True)
            return
        wav = os.path.join(B.TMP, self.name + ".wav")
        self.audio(wav)
        mp4 = os.path.join(OUT, self.name + ".mp4")
        p = subprocess.Popen([FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast",
                              "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                              "-movflags", "+faststart", mp4], stdin=subprocess.PIPE)
        for dur, draw in self.scenes:
            for i in range(round(dur * FPS)):
                p.stdin.write(draw(i / FPS).tobytes())
        p.stdin.close()
        assert p.wait() == 0, "ffmpeg failed"
        print(f"{self.name}: {self.t:.1f}s -> {mp4}", flush=True)


# ---------------- 1. guess the flag ----------------
def flag_img(code, w=700, h=440):
    im = Image.open(os.path.join(FLAGS, code + ".png")).convert("RGBA")
    im = Image.alpha_composite(Image.new("RGBA", im.size, WHITE + (255,)), im).convert("RGB")  # Nepal
    s = min(w / im.width, h / im.height)
    return im.resize((int(im.width * s), int(im.height * s)), LANCZOS)


def flags(p):
    r = Reel(T.file_stem(p), p["id"])
    title, rounds = p["title"], [(Q.LEVELS[i], x["flag"], x["choices"], x["choices"].index(x["answer"]))
                                 for i, x in enumerate(p["rounds"])]
    acc, bg = YELLOW, ((26, 42, 108), (14, 18, 48))
    fl = {c: flag_img(c) for _, c, _, _ in rounds}

    def paste_flag(img, code, cx, cy, k=1.0):
        im = fl[code]
        if k != 1:
            im = im.resize((max(2, int(im.width * k)), max(2, int(im.height * k))), LANCZOS)
        x, y = int(cx - im.width / 2), int(cy - im.height / 2)
        box(img, (x - 10, y - 10, x + im.width + 10, y + im.height + 10), 14, WHITE)
        img.paste(im, (x, y))

    hook = say(p["hook"])

    def intro(t):
        img = background(*bg)
        header(img, title, "CAN YOU GET 5 / 5?", acc, 330)
        for i, (_, c, _, _) in enumerate(rounds):
            k = ease((t + 0.35 - i * 0.12) / 0.35)
            x, y = [(300, 700), (780, 700), (300, 990), (780, 990), (540, 1290)][i]
            if k > 0.05:
                if i < 4:
                    paste_flag(img, c, x, y, 0.55 * k)
                else:
                    box(img, (x - 190 * k, y - 115 * k, x + 190 * k, y + 115 * k), 16, acc)
                    text(img, x, y, "?", int(150 * k) + 1, INK)
        text(img, W / 2, 1490, "The last one is almost impossible", 44)
        return img
    r.voice(hook, 0.1)
    r.scene(secs(hook) + 0.35, intro)

    for i, (level, code, opts, right) in enumerate(rounds):
        think, ans = 4.0, say(opts[right] + "!")
        show = max(1.4, secs(ans) + 0.5)

        def draw(t, revealed=False, i=i, level=level, code=code, opts=opts, right=right, think=think):
            img = background(*bg)
            header(img, title, level, acc)
            dots(img, 5, i, 420, acc)
            paste_flag(img, code, W / 2, 730, 1.0 if revealed else 0.75 + 0.25 * ease(t / 0.3))
            for k, o in enumerate(opts):
                y = 1010 + k * 145
                dx = 0 if revealed else int(500 * (1 - min(1, max(0, (t - 0.08 * k) / 0.22))) ** 2)
                good = revealed and k == right
                fill = GREEN if good else (mix_col(WHITE, INK, 0.55) if revealed else WHITE)
                grow = 14 * ease(t / 0.25) if good else 0
                box(img, (140 + dx - grow, y - grow / 2, 940 + dx + grow, y + 115 + grow / 2), 57, fill)
                d = ImageDraw.Draw(img)
                d.ellipse([158 + dx, y + 14, 245 + dx, y + 101], fill=WHITE if good else bg[0])
                R.ctext(d, 201 + dx, y + 58, "ABC"[k], R.font(R.BOLD, 48), GREEN if good else WHITE)
                R.ctext(d, 570 + dx, y + 58, o, R.font(R.BOLD, 54), WHITE if good else INK)
            if not revealed:
                timer_bar(img, 1 - t / think, 1480, acc)
            else:
                text(img, W / 2, 1495, "Got it? +1 point", 50, acc)
            return img
        r.sound(whoosh())
        r.ticks(0, 4)
        r.scene(think, draw, 0.6)
        r.sound(ding())
        r.voice(ans, 0.1)
        r.scene(show, lambda t, f=draw: f(t, True))

    end = say("How many did you get? Comment your score, and challenge a friend!")

    def outro(t):
        img = background(*bg)
        header(img, "YOUR SCORE?", "BE HONEST!", acc, 330)
        k = ease(t / 0.35)
        score_rows(img, t, [("5 / 5", "Geography genius", "🏆"), ("3 - 4", "World traveller", "✈"),
                            ("0 - 2", "Time for a new map", "🗺")])
        text(img, W / 2, 1330, "COMMENT YOUR SCORE", int(66 * k) + 1, acc)
        text(img, W / 2, 1425, "and challenge a friend", 46)
        return img
    r.voice(end, 0.15)
    r.scene(secs(end) + 0.7, outro)
    return r


# ---------------- 2. which has more people? ----------------
HIGHER = {"people": dict(l1="WHICH COUNTRY HAS", l2="MORE PEOPLE?", short="MORE PEOPLE?", source="Population: World Bank, 2024",
                         hook="Which country has more people? Watch out for round five!"),
          "land": dict(l1="WHICH COUNTRY", l2="IS BIGGER?", short="WHICH IS BIGGER?", source="Land area: World Bank, 2022",
                       hook="Which country is bigger? Maps can fool you, so watch out for round five!")}


def higher(p):
    r = Reel(T.file_stem(p), p["id"])
    m, h = p["metric"], HIGHER[p["metric"]]
    pairs = [tuple((Q.COUNTRIES[c][0], c, Q.value(m, c)) for c in x) for x in p["rounds"]]
    acc, bg = (90, 230, 200), ((12, 84, 96), (10, 26, 54))
    fl = {c: flag_img(c, 300, 210) for pr in pairs for _, c, _ in pr}
    top, bot = (235, 98, 84), (60, 118, 235)

    def panel(img, y, side, col, dx=0, num=None, state=None, k=1.0):
        name, code, _ = side
        fill = {None: col, "win": GREEN, "lose": mix_col(col, INK, 0.65)}[state]
        g = 12 * k if state == "win" else 0
        box(img, (80 + dx - g, y - g, 1000 + dx + g, y + 400 + g), 48, fill)
        im = fl[code]
        x0, y0 = int(280 + dx - im.width / 2), int(y + 200 - im.height / 2)
        box(img, (x0 - 8, y0 - 8, x0 + im.width + 8, y0 + im.height + 8), 10, WHITE)
        img.paste(im, (x0, y0))
        text(img, 720 + dx, y + (200 if num is None else 145), name, 82, maxw=480)
        if num is not None:
            text(img, 720 + dx, y + 265, num, 58, YELLOW if state == "win" else WHITE, maxw=480)

    hook = say(h["hook"])

    def intro(t):
        img = background(*bg)
        header(img, h["l1"], h["l2"], acc, 290)
        k = ease((t + 0.2) / 0.35)
        panel(img, 500, pairs[4][0], top, int(-900 * (1 - k)))
        panel(img, 960, pairs[4][1], bot, int(900 * (1 - k)))
        ImageDraw.Draw(img).ellipse([460, 850, 620, 1010], fill=WHITE)
        text(img, 540, 930, "VS", 68, INK)
        text(img, W / 2, 1460, "5 rounds. Watch out for the last one!", 46)
        return img
    r.voice(hook, 0.1)
    r.scene(secs(hook) + 0.35, intro)

    for i, (a, b) in enumerate(pairs):
        win = 0 if a[2] > b[2] else 1
        name = (a, b)[win][0]
        ans, think = say(Q.SPOKEN.get(name, name) + "!"), 3.0
        show = max(1.9, secs(ans) + 0.6)

        def ask(t, i=i, a=a, b=b, think=think):
            img = background(*bg)
            header(img, h["short"], f"ROUND {i + 1} OF 5", acc)
            dots(img, 5, i, 420, acc)
            k = ease(t / 0.3)
            panel(img, 500, a, top, int(-900 * (1 - k)))
            panel(img, 960, b, bot, int(900 * (1 - k)))
            ImageDraw.Draw(img).ellipse([460, 850, 620, 1010], fill=WHITE)
            n = max(1, math.ceil(think - t))
            text(img, 540, 930, str(n), 84, RED if n == 1 else INK)
            timer_bar(img, 1 - t / think, 1450, acc)
            return img

        def reveal(t, i=i, a=a, b=b, win=win):
            img = background(*bg)
            header(img, h["short"], f"ROUND {i + 1} OF 5", acc)
            dots(img, 5, i, 420, acc)
            c, k = 1 - (1 - min(1, t / 0.7)) ** 3, ease(t / 0.3)
            panel(img, 500, a, top, 0, Q.amount(m, max(1000, a[2] * c)), "win" if win == 0 else "lose", k)
            panel(img, 960, b, bot, 0, Q.amount(m, max(1000, b[2] * c)), "win" if win == 1 else "lose", k)
            emoji(img, "✅", 940, (500, 960)[win] + 10, 120 * k)
            return img
        r.sound(whoosh())
        r.ticks(0, 3)
        r.scene(think, ask, 0.5)
        r.sound(ding())
        r.voice(ans, 0.1)
        r.scene(show, reveal)

    end = say("Did you get all five? Comment your score, and send this to a friend!")

    def outro(t):
        img = background(*bg)
        header(img, "HOW MANY DID", "YOU GET RIGHT?", acc, 330)
        k = ease(t / 0.4)
        box(img, (540 - 330 * k, 850 - 330 * k, 540 + 330 * k, 850 + 330 * k), 60, WHITE)
        text(img, 540, 800, "? / 5", int(210 * k) + 1, INK, maxw=560)
        if t > 0.35:
            text(img, 540, 1010, "your score", 52, R.MUTED)
        text(img, W / 2, 1310, "COMMENT IT BELOW", 68, acc)
        text(img, W / 2, 1400, "and send this to a friend", 46)
        text(img, W / 2, 1480, h["source"], 30, mix_col(WHITE, bg[1], 0.35), path=R.SEMI)
        return img
    r.voice(end, 0.15)
    r.scene(secs(end) + 0.7, outro)
    return r


# ---------------- 3. what's missing? ----------------
def missing(p):
    r = Reel(T.file_stem(p), p["id"])
    rounds, what = p["rounds"], {"MIXED": "THINGS", "ANIMALS": "ANIMALS", "FOOD": "FOODS"}[p["theme"]]
    acc, bg = (255, 170, 215), ((92, 40, 130), (28, 14, 58))

    def tray(img, items, cols, k=1.0, hole=None, glow=0.0):
        rows = math.ceil(len(items) / cols)
        box(img, (70, 480, 1010, 1420), 56, (255, 248, 238))
        cw, ch = 880 / cols, 880 / rows
        size = min(cw, ch) * 0.70
        for j, e in enumerate(items):
            rr, cc = divmod(j, cols)
            n = min(cols, len(items) - rr * cols)
            cx = 540 + (cc - (n - 1) / 2) * cw
            cy = 510 + ch * (rr + 0.5)
            if e == hole:
                g = size * 0.66
                box(img, (cx - g, cy - g, cx + g, cy + g), 34, mix_col((255, 248, 238), YELLOW, glow))
                emoji(img, e, cx, cy, size * (0.5 + 0.5 * ease(glow)))
            else:
                emoji(img, e, cx, cy, size * k)

    hook = say("Something will disappear! Can you beat all three rounds?")

    def intro(t):
        img = background(*bg)
        header(img, "WHAT'S MISSING?", "CAN YOU BEAT ROUND 3?", acc, 290)
        tray(img, rounds[1]["before"], 3, 0.6 + 0.4 * ease((t + 0.25) / 0.4))
        return img
    r.voice(hook, 0.1)
    r.scene(secs(hook) + 0.35, intro)

    for i, x in enumerate(rounds):
        items, after, gone, name = x["before"], x["after"], x["gone"], x["name"]
        cols = [2, 3, 3][i]
        look, think = [3.0, 4.0, 5.0][i], [3.0, 4.0, 4.0][i]

        def memorise(t, i=i, items=items, cols=cols, look=look):
            img = background(*bg)
            header(img, "REMEMBER THESE", f"ROUND {i + 1}  ·  {len(items)} {what}", acc)
            dots(img, 3, i, 420, acc)
            tray(img, items, cols, ease((t + 0.05) / 0.3))
            timer_bar(img, 1 - t / look, 1470, acc)
            return img

        def shut(t, items=items, after=after, cols=cols, i=i):
            img = background(*bg)
            header(img, "WATCH CLOSELY", "ONE THING IS LEAVING", acc)
            dots(img, 3, i, 420, acc)
            tray(img, items if t < 0.3 else after, cols)
            c = min(1, t / 0.25) if t < 0.35 else max(0, 1 - (t - 0.35) / 0.25)
            h = int(470 * c)
            if h > 2:
                d = ImageDraw.Draw(img)
                full = Image.new("L", (940, 940), 0)
                fd = ImageDraw.Draw(full)
                fd.rounded_rectangle([0, 0, 939, 939], radius=56, fill=255)
                fd.rectangle([0, h, 940, 940 - h], fill=0)
                img.paste((150, 84, 200), (70, 480), full)
                if h < 470:
                    d.line([70, 480 + h, 1010, 480 + h], fill=acc, width=8)
                    d.line([70, 1420 - h, 1010, 1420 - h], fill=acc, width=8)
            return img

        def ask(t, after=after, cols=cols, i=i, think=think):
            img = background(*bg)
            header(img, "WHAT'S MISSING?", f"{max(1, math.ceil(think - t))}", acc)
            dots(img, 3, i, 420, acc)
            tray(img, after, cols)
            timer_bar(img, 1 - t / think, 1470, acc)
            return img
        r.sound(pop())
        r.scene(look, memorise, 0.5)
        r.sound(whoosh(), 0.05)
        r.scene(0.6, shut, 0.35)
        r.ticks(0, think)
        r.scene(think, ask, 0.4)
        ans = say(f"The {name}!")

        def reveal(t, items=items, cols=cols, gone=gone, i=i, name=name):
            img = background(*bg)
            header(img, "THEY WERE THE" if name in Q.PLURAL else "IT WAS THE", name.upper(), YELLOW)
            dots(img, 3, i, 420, acc)
            tray(img, items, cols, 1.0, gone, min(1, t / 0.3))
            return img
        r.sound(ding())
        r.voice(ans, 0.1)
        r.scene(max(1.4, secs(ans) + 0.5), reveal)

    end = say("How many did you get right? Comment your score, and challenge a friend!")

    def outro(t):
        img = background(*bg)
        header(img, "HOW MANY DID", "YOU GET RIGHT?", acc, 330)
        score_rows(img, t, [("3 / 3", "Photographic memory", "🏆"), ("2 / 3", "Sharp mind", "🧠"),
                            ("0 - 1", "Watch it again!", "🔁")])
        text(img, W / 2, 1330, "COMMENT YOUR SCORE", int(66 * ease(t / 0.35)) + 1, acc)
        text(img, W / 2, 1425, "and challenge a friend", 46)
        return img
    r.voice(end, 0.15)
    r.scene(secs(end) + 0.7, outro)
    return r


MAKE = {"quiz_flags": flags, "quiz_higher": higher, "quiz_missing": missing}


def build(data, p, stills_only=False):
    r = MAKE[p["kind"]](p)
    r.render(stills_only)
    # cover: the opening screen once everything has popped in, with the puzzle number
    dur, draw = r.scenes[0]
    img = draw(dur)
    box(img, (W / 2 - 110, 1580, W / 2 + 110, 1665), 42, WHITE, shadow=False)
    text(img, W / 2, 1622, f"#{p['id']}", 48, INK)
    img.save(os.path.join(OUT, r.name + "_cover.jpg"), "JPEG", quality=90)
    with open(os.path.join(OUT, r.name + ".txt"), "w", encoding="utf-8") as f:
        f.write(T.caption(data, p) + "\n")


if __name__ == "__main__":
    data, ids = T.load(), {int(a) for a in sys.argv[1:] if not a.startswith("--")}
    for post in data["posts"]:
        if post["kind"] in MAKE and (not ids or post["id"] in ids):
            build(data, post, "--stills" in sys.argv)

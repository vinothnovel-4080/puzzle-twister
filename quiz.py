"""Draws the quiz reels for the 5:47 pm slot (planned in trends.json, content in quiz_bank.py):
  quiz_flags    guess the flag, 5 rounds from easy to impossible
  quiz_higher   which country has more people / more land, 5 rounds
  quiz_missing  what's missing, 3 memory rounds
  quiz_facts    fact table: 12 clues, each answer hidden under a strip and revealed in turn
  quiz_words    unscramble the word: 5 rounds, a picture clue halfway, letters fly into place
Every answer is shown in the reel, and it ends with "comment your score" and "follow for new puzzles".

Every frame is drawn (30 fps), so cards pop in, timers run smoothly and scores count up.
trend.py calls build(); to draw some by hand: python quiz.py <post id ...> [--stills]
Env: TREND_OUT, EMOJI_FONT, FONT_DIR, KOKORO_DIR, REELS_TMP, FFMPEG (default: ffmpeg)
"""
import hashlib, math, os, random, subprocess, sys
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
        m = self.music(self.t) if getattr(self, "music", None) else B.music(self.seed)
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


def ending(r, line, outro, y=1560, late=None, voice=None):
    """Last scene: ask for the score, then the follow button pops in as the voice asks to follow.
    late: what to draw once the button is there, when it has to take something's place."""
    ask = (voice or say)("Follow for new puzzles every day!")
    at = 0.15 + secs(line) + 0.2

    def draw(t):
        if t < at - 0.1:
            return outro(t)
        img = (late or outro)(t)
        TR.follow_pill(img, y, ease((t - at + 0.1) / 0.35))
        return img
    r.voice(line, 0.15)
    r.voice(ask, at)
    r.sound(pop(), at - 0.1)
    r.scene(at + secs(ask) + 0.6, draw, 0.9)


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
    ending(r, end, outro)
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
    ending(r, end, outro, 1590)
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
    ending(r, end, outro)
    return r


# ---------------- 3. fact table: answers hidden under strips, revealed one by one ----------------
def lines2(d, s, size, maxw):
    """Split a clue over two lines when it doesn't fit on one."""
    f = R.font(R.BOLD, size)
    if d.textlength(s, font=f) <= maxw:
        return [s]
    w = s.split()
    best = min(range(1, len(w)), key=lambda k: abs(len(" ".join(w[:k])) - len(" ".join(w[k:]))))
    return [" ".join(w[:best]), " ".join(w[best:])]


FACT_LOOK = {"facts": ((120, 220, 150), ((20, 70, 90), (10, 24, 44)), (70, 170, 120)),
             "facts_food": ((255, 190, 90), ((120, 50, 30), (40, 16, 20)), (235, 140, 60)),
             "facts_world": ((110, 190, 255), ((24, 50, 120), (10, 16, 46)), (60, 120, 220))}


def facts(key="facts", stem=None):
    name, title, sub, col, hook_line, rows = Q.FACT_SETS[key]
    r = Reel(stem or name, sum(map(ord, name)) % 97)
    acc, bg, cover = FACT_LOOK[key]
    flags_ = {e: flag_img(e, 110, 68) for _, e, _ in rows if len(e) == 2 and e.isupper()}
    x0, xm, x1, y0, rh = 50, 590, 1030, 470, 102
    base = Image.new("RGB", (x1 - x0, rh * len(rows)), WHITE)
    d = ImageDraw.Draw(base)
    for i, (clue, _, _) in enumerate(rows):
        y = i * rh
        if i % 2:
            d.rectangle([0, y, xm - x0, y + rh], fill=(236, 244, 250))
        ls = lines2(d, clue, 34, xm - x0 - 40)
        size = 34 if len(ls) == 1 else 30
        for k, l in enumerate(ls):
            R.ctext(d, (xm - x0) / 2, y + rh / 2 + (k - (len(ls) - 1) / 2) * 38, l, R.font(R.BOLD, size), INK)
        d.line([0, y, x1 - x0, y], fill=(40, 60, 80), width=3)
    d.line([xm - x0, 0, xm - x0, rh * len(rows)], fill=(40, 60, 80), width=3)

    def table(img, shown, now=None, k=1.0, glow=0.0):
        """shown: rows already revealed; now: row being asked/revealed, k = how far its strip has slid away."""
        box(img, (x0 - 6, y0 - 76, x1 + 6, y0 + rh * len(rows) + 6), 20, (40, 60, 80))
        hd = ImageDraw.Draw(img)
        R.ctext(hd, (x0 + xm) / 2, y0 - 38, "CLUE", R.font(R.BOLD, 38), WHITE)
        R.ctext(hd, (xm + x1) / 2, y0 - 38, col, R.font(R.BOLD, 38), WHITE)
        img.paste(base, (x0, y0))
        d = ImageDraw.Draw(img)
        for i, (_, e, name) in enumerate(rows):
            y = y0 + i * rh
            if i == now:
                d.rectangle([x0 + 3, y + 3, xm - 2, y + rh - 2], outline=YELLOW, width=7)
            if i in shown or (i == now and k > 0):
                if i == now and glow:
                    d.rectangle([xm + 2, y + 2, x1 - 2, y + rh - 1], fill=mix_col(WHITE, YELLOW, 0.6 * glow))
                if e in flags_:
                    f = flags_[e]
                    img.paste(f, (int(xm + 70 - f.width / 2), int(y + rh / 2 - f.height / 2)))
                    fx, fy = int(xm + 70 - f.width / 2), int(y + rh / 2 - f.height / 2)
                    ImageDraw.Draw(img).rectangle([fx - 2, fy - 2, fx + f.width + 1, fy + f.height + 1], outline=(150, 160, 175), width=2)
                else:
                    emoji(img, e, xm + 70, y + rh / 2, 76)
                R.ctext(d, xm + 130 + (x1 - xm - 130) / 2, y + rh / 2 + 2, name, fit(d, name, 42, 290), INK)
            if not (i in shown) and not (i == now and k >= 1):
                left = xm + 2 + (x1 - xm - 4) * (k if i == now else 0)
                if left < x1 - 4:
                    d.rectangle([left, y + 2, x1 - 2, y + rh - 1], fill=cover)
                    if i != now or k == 0:
                        R.ctext(d, (left + x1) / 2, y + rh / 2, "?", R.font(R.BOLD, 52), WHITE)

    def pointer(img, i, t):
        emoji(img, "👈", x1 - 20 + 12 * math.sin(t * 9), y0 + i * rh + rh / 2, 90)

    hook = say(hook_line)

    def intro(t):
        img = background(*bg)
        header(img, title, sub.upper(), acc, 250)
        table(img, set())
        return img
    r.voice(hook, 0.1)
    r.scene(secs(hook) + 0.3, intro)
    shown = set()
    for i, (_, e, name) in enumerate(rows):
        think = 2.2 if i < 6 else 2.8
        v = say(name + "!")

        def ask(t, i=i, sh=frozenset(shown), think=think):
            img = background(*bg)
            header(img, title, f"{i + 1} / {len(rows)}", acc, 250)
            table(img, sh, i, 0)
            pointer(img, i, t)
            timer_bar(img, 1 - t / think, 1740, acc)
            return img

        def reveal(t, i=i, sh=frozenset(shown)):
            img = background(*bg)
            header(img, title, f"{i + 1} / {len(rows)}", acc, 250)
            table(img, sh, i, min(1, (t / 0.3) ** 0.7), max(0, 1 - t / 0.9))
            return img
        r.sound(pop())
        r.ticks(0, int(think))
        r.scene(think, ask, 0.7)
        r.sound(whoosh())
        r.voice(v, 0.08)
        r.scene(max(1.0, secs(v) + 0.3), reveal)
        shown.add(i)

    end = say("How many did you get? Comment your score out of twelve!")

    def outro(t):
        img = background(*bg)
        header(img, "HOW MANY DID", "YOU GET? COMMENT /12", acc, 250)
        table(img, shown)
        return img

    def late(t):                                  # the table fills the screen: follow button goes on top
        img = background(*bg)
        text(img, W / 2, 190, "NEW PUZZLES EVERY DAY", 66)
        table(img, shown)
        return img
    r.sound(ding())
    ending(r, end, outro, 305, late)
    return r


# ---------------- 4. unscramble the word: tiles fly into place ----------------
def scramble(word, rng):
    """Order of letters shown: no letter stays in its place, so the word is never given away."""
    idx = list(range(len(word)))
    while True:
        rng.shuffle(idx)
        if all(word[a] != word[b] for b, a in enumerate(idx)):
            return idx


def unscramble(key="unscramble", stem=None):
    name, line2, hook_line, (acc, bg), WORDS = Q.WORD_SETS[key]
    r = Reel(stem or name, sum(map(ord, name)) % 97)
    rng = random.Random(name + "-1")
    hook = say(hook_line)
    pics = {}
    for _, _, h in WORDS:
        if h and len(h) == 2 and h.isupper():
            pics[h] = flag_img(h, 260, 170)
    levels = ["EASY", "EASY", "MEDIUM", "HARD", "GENIUS"]

    def tiles(img, word, order, k=0.0, solved=False, bounce=0.0):
        n = len(word)
        tw = min(150, (960 - 12 * (n - 1)) / n)
        xs = [540 + (j - (n - 1) / 2) * (tw + 12) for j in range(n)]
        y = 960
        for slot, src in enumerate(order):         # tile showing word[src] starts at slot, ends at src
            kk = min(1, max(0, (k - 0.05 * src) / 0.6))
            e = kk * kk * (3 - 2 * kk)
            x = xs[slot] + (xs[src] - xs[slot]) * e
            yy = y - 160 * math.sin(math.pi * e) * (1 if (slot + src) % 2 else -0.6) - bounce * 30 * math.sin(src + bounce * 9)
            col = GREEN if solved else WHITE
            box(img, (x - tw / 2, yy - tw * 0.6, x + tw / 2, yy + tw * 0.6), int(tw * 0.18), col)
            text(img, x, yy + 2, word[src], int(tw * 0.62), WHITE if solved else INK)

    def intro(t):
        img = background(*bg)
        header(img, "UNSCRAMBLE", line2, acc, 330)
        w0 = WORDS[0][0]
        tiles(img, w0, scramble(w0, random.Random(1)), bounce=min(1, t))
        text(img, W / 2, 1300, "5 rounds · they get harder", 50)
        return img
    r.voice(hook, 0.1)
    r.scene(secs(hook) + 0.3, intro)
    for i, (word, hint, pic) in enumerate(WORDS):
        order = scramble(word, rng)
        think = 5.0 + i
        v = say(word.capitalize() + "!")

        def ask(t, i=i, word=word, order=order, hint=hint, think=think, pic=pic):
            img = background(*bg)
            header(img, f"ROUND {i + 1}", levels[i], acc)
            dots(img, 5, i, 420, acc)
            tiles(img, word, order, bounce=max(0, 1 - t / 0.4))
            text(img, W / 2, 1200, f"{len(word)} letters", 46, mix_col(WHITE, acc, 0.4))
            if t > think / 2:
                text(img, W / 2, 1290, f"Hint: {hint}", 50, YELLOW)
                if pic:                           # picture clue pops in above the tiles
                    k = ease((t - think / 2) / 0.3)
                    if pic in pics:
                        f = pics[pic].resize((max(2, int(pics[pic].width * k)), max(2, int(pics[pic].height * k))))
                        box(img, (540 - f.width / 2 - 8, 690 - f.height / 2 - 8, 540 + f.width / 2 + 8, 690 + f.height / 2 + 8), 12, WHITE)
                        img.paste(f, (int(540 - f.width / 2), int(690 - f.height / 2)))
                    else:
                        emoji(img, pic, 540, 690, 190 * k)
            timer_bar(img, 1 - t / think, 1420, acc)
            n = max(1, math.ceil(think - t))
            text(img, W / 2, 1530, str(n), 90, RED if n <= 2 else WHITE)
            return img

        def solve(t, i=i, word=word, order=order, pic=pic):
            img = background(*bg)
            header(img, f"ROUND {i + 1}", levels[i], acc)
            dots(img, 5, i, 420, acc)
            k = min(1.25, t / 0.9)
            tiles(img, word, order, k, solved=k >= 1.25)
            if k >= 1.25:
                text(img, W / 2, 1240, "Got it? +1 point", 52, YELLOW)
            if pic in pics:
                f = pics[pic]
                box(img, (540 - f.width / 2 - 8, 690 - f.height / 2 - 8, 540 + f.width / 2 + 8, 690 + f.height / 2 + 8), 12, WHITE)
                img.paste(f, (int(540 - f.width / 2), int(690 - f.height / 2)))
            elif pic:
                emoji(img, pic, 540, 690, 190)
            return img
        r.sound(pop())
        r.ticks(0, int(think))
        r.scene(think, ask, 0.75)
        r.sound(whoosh())
        r.sound(ding(), 1.1)
        r.voice(v, 1.15)
        r.scene(1.15 + secs(v) + 0.5, solve, 0.9)

    end = say("How many did you get? Comment your score, and challenge a friend!")

    def outro(t):
        img = background(*bg)
        header(img, "YOUR SCORE?", "BE HONEST!", acc, 330)
        score_rows(img, t, [("5 / 5", "Word wizard", "🏆"), ("3 - 4", "Sharp mind", "🧠"), ("0 - 2", "Try again tomorrow", "🔁")])
        text(img, W / 2, 1330, "COMMENT YOUR SCORE", int(66 * ease(t / 0.35)) + 1, acc)
        text(img, W / 2, 1425, "and challenge a friend", 46)
        return img
    ending(r, end, outro)
    return r


# ---------------- 6. New Year wish (no puzzle) ----------------
FIRE = [(255, 90, 90), (255, 210, 70), (120, 220, 255), (190, 120, 255), (120, 255, 160), (255, 150, 220)]


def fireworks(img, t, bursts):
    """bursts: (start, x, y, colour index). Sparks fly out, slow down, fall and fade."""
    d = ImageDraw.Draw(img)
    for k, (t0, x, y, c) in enumerate(bursts):
        a = t - t0
        if not 0 <= a < 1.6:
            continue
        col, fade = FIRE[c % len(FIRE)], max(0, 1 - a / 1.6)
        for j in range(36):
            ang = j / 36 * 2 * math.pi + k
            dist = 260 * (1 - math.exp(-a * 3.2)) * (0.75 + 0.25 * ((j * 7) % 5) / 4)
            px, py = x + math.cos(ang) * dist, y + math.sin(ang) * dist + 120 * a * a
            r = 7 * fade + 1
            d.ellipse([px - r, py - r, px + r, py + r], fill=mix_col((20, 20, 40), col, fade))


def party_music(total, seed=27):
    """Bright festive music for the wishes: 124 bpm, major key, bell tune, claps and a shaker."""
    bpm, root = 124, 293.66                       # D major
    beat = 60 / bpm
    buf = np.zeros(int((total + 2) * SR), np.float32)
    rng = np.random.default_rng(seed)
    prog = [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)]   # I V vi IV
    tune = [0, 2, 1, 2, 3, 2, 1, 0]                # a bouncy bell line over each chord
    hz = lambda s: root * 2 ** (s / 12)
    clap = rng.standard_normal(int(0.12 * SR)).astype(np.float32)
    clap = np.diff(clap, prepend=0) * np.exp(-np.arange(len(clap)) / SR * 35)
    shake = rng.standard_normal(int(0.04 * SR)).astype(np.float32)
    shake = np.diff(shake, prepend=0) * np.exp(-np.arange(len(shake)) / SR * 120)
    t, bar = 0.0, 0
    while t < total + 1:
        ch = prog[bar % 4]
        tones = [hz(x) for x in ch] + [hz(ch[0] + 12)]
        for b in range(4):
            at = t + b * beat
            B.add(buf, 0.55 * B.note(hz(ch[0] - 24), beat * 0.5, "bass"), at)
            B.add(buf, 0.35 * B.note(hz(ch[0] - 12), beat * 0.4, "bass"), at + beat / 2)
            for k in range(2):
                f = tones[tune[(b * 2 + k + bar) % 8]] * 2
                B.add(buf, 0.20 * B.note(f, beat * 0.9, "bell"), at + k * beat / 2)
            for k in range(4):
                B.add(buf, 0.07 * shake, at + k * beat / 4)
            if b % 2:
                B.add(buf, 0.22 * clap, at)
            B.add(buf, 0.10 * (B.note(tones[1], beat, "pluck") + B.note(tones[2], beat, "pluck")), at)
        t += 4 * beat
        bar += 1
    return buf


def cheer(s):
    """The wishes' voice: Bella, brighter and a little faster than the puzzle voice."""
    return say(s, "af_bella", 1.14)


PARTY = [(255, 64, 129), (255, 171, 64), (255, 235, 59), (105, 240, 174), (64, 196, 255), (179, 136, 255), (255, 255, 255)]


def confetti(img, t, n=110, seed=5):
    """Colourful paper pieces falling, swaying and spinning."""
    rng, d = random.Random(seed), ImageDraw.Draw(img)
    for _ in range(n):
        x0, sp, ph = rng.uniform(0, W), rng.uniform(160, 330), rng.uniform(0, 6.3)
        w, h, col, spin = rng.uniform(14, 26), rng.uniform(8, 14), rng.choice(PARTY), rng.uniform(2, 6)
        y = (rng.uniform(-H, H) + sp * t) % (H + 80) - 40
        x = x0 + 40 * math.sin(t * 1.6 + ph)
        a, sq = t * spin + ph, abs(math.cos(t * spin * 0.7 + ph))      # flips as it falls
        pts = [(x + math.cos(a) * dx * w / 2 - math.sin(a) * dy * h / 2 * sq,
                y + math.sin(a) * dx * w / 2 + math.cos(a) * dy * h / 2 * sq) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        d.polygon(pts, fill=col)


def balloons(img, t, seed=9, n=8, start=0.0):
    rng, d = random.Random(seed), ImageDraw.Draw(img)
    for i in range(n):
        x, sp, col, ph = rng.uniform(80, W - 80), rng.uniform(260, 420), rng.choice(PARTY[:6]), rng.uniform(0, 6.3)
        y = H + 150 + rng.uniform(0, 500) - sp * max(0, t - start)
        if y < -200:
            continue
        x += 30 * math.sin(t * 1.4 + ph)
        d.line([(x, y + 95), (x + 12 * math.sin(t * 2 + ph), y + 260)], fill=(255, 255, 255), width=3)
        d.ellipse([x - 62, y - 80, x + 62, y + 90], fill=col)
        d.polygon([(x - 10, y + 100), (x + 10, y + 100), (x, y + 86)], fill=col)
        d.ellipse([x - 38, y - 55, x - 14, y - 15], fill=mix_col(col, WHITE, 0.6))


def pop_text(img, cx, cy, s, size, fill, stroke=(60, 20, 90), maxw=980):
    """Big text with a dark outline and a drop shadow, so it reads on bright colours."""
    d = ImageDraw.Draw(img)
    f = fit(d, s, size, maxw)
    sw = max(2, f.size // 14)
    d.text((cx + sw, cy + sw * 1.5), s, font=f, fill=(40, 10, 60), anchor="mm", stroke_width=sw, stroke_fill=(40, 10, 60))
    d.text((cx, cy), s, font=f, fill=fill, anchor="mm", stroke_width=sw, stroke_fill=stroke)


def sparks(img, t, bursts):
    """Fireworks that stay bright on a colourful sky: sparks shrink instead of darkening."""
    d = ImageDraw.Draw(img)
    for k, (t0, x, y, c) in enumerate(bursts):
        a = t - t0
        if not 0 <= a < 1.5:
            continue
        col, fade = PARTY[c % 6], 1 - a / 1.5
        for j in range(40):
            ang = j / 40 * 2 * math.pi + k
            dist = 280 * (1 - math.exp(-a * 3.4)) * (0.7 + 0.3 * ((j * 7) % 5) / 4)
            px, py = x + math.cos(ang) * dist, y + math.sin(ang) * dist + 110 * a * a
            r = 9 * fade + 1
            d.ellipse([px - r, py - r, px + r, py + r], fill=col)
            if j % 2:
                d.ellipse([px - r / 2, py - r / 2, px + r / 2, py + r / 2], fill=WHITE)


DIGIT = [(255, 64, 129), (255, 235, 59), (105, 240, 174), (64, 196, 255)]


def year(img, cy, roll, size=250):
    """'2026' -> '2027', each digit its own colour; the last digit rolls up like a counter (roll 0..1)."""
    gap = size * 0.7
    xs = [W / 2 + (i - 1.5) * gap for i in range(4)]
    for x, ch, col in zip(xs[:3], "202", DIGIT):
        pop_text(img, x, cy, ch, size, col)
    e = roll * roll * (3 - 2 * roll)
    cw, chh = int(gap) + 40, int(size * 1.35)
    layer = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    for s, dy in (("6", -e * chh), ("7", (1 - e) * chh)):
        pop_text(layer, cw / 2, chh / 2 + dy, s, size, DIGIT[3] + (255,), (60, 20, 90, 255))
    img.paste(layer, (int(xs[3] - cw / 2), int(cy - chh / 2)), layer)


def newyear_wish(p):
    r = Reel(T.file_stem(p), 2027)
    r.music = party_music
    look = {"bye": ((123, 31, 162), (233, 30, 99)), "3": ((255, 87, 34), (233, 30, 99)),
            "2": ((0, 188, 212), (63, 81, 181)), "1": ((156, 39, 176), (255, 64, 129)),
            "hny": ((255, 64, 129), (255, 152, 0)), "wish": ((0, 191, 165), (41, 98, 255)),
            "end": ((240, 50, 140), (110, 40, 200))}

    def sky(key, t, n=110):
        img = background(*look[key])
        confetti(img, t, n)
        return img

    bye = cheer("Bye bye, twenty twenty-six!")

    def goodbye(t):
        img = sky("bye", t, 60)
        k = ease(t / 0.4)
        pop_text(img, W / 2, 640, "BYE BYE", int(110 * k) + 1, WHITE)
        year(img, 880, 0)
        pop_text(img, W / 2, 1130, "Thanks for a fun year!", 58, (255, 235, 59))
        emoji(img, "👋", W / 2, 1380, 200 * ease((t - 0.3) / 0.35), 15 * math.sin(t * 9))
        return img
    r.voice(bye, 0.2)
    r.sound(whoosh(), 0.1)
    r.scene(secs(bye) + 0.6, goodbye, 0.9)

    for n in ("3", "2", "1"):
        v = cheer({"3": "Three!", "2": "Two!", "1": "One!"}[n])

        def count(t, n=n):
            img = sky(n, t, 70)
            year(img, 300, 0, 150)
            k = ease(t / 0.28)
            d = ImageDraw.Draw(img)
            rad = max(2, 330 * k)
            d.ellipse([540 - rad, 960 - rad, 540 + rad, 960 + rad], fill=WHITE)
            rr = rad * 0.86
            d.ellipse([540 - rr, 960 - rr, 540 + rr, 960 + rr], fill=look[n][0])
            pop_text(img, W / 2, 960, n, int(400 * k) + 1, (255, 235, 59))
            return img
        r.sound(0.5 * pop())
        r.voice(v, 0.05)
        r.scene(max(1.0, secs(v) + 0.2), count, 0.6)

    hny = cheer("Happy New Year!")
    bursts = [(0.45, 230, 380, 0), (0.7, 850, 330, 1), (1.0, 540, 1500, 2), (1.3, 190, 1250, 3),
              (1.6, 890, 1300, 4), (1.9, 540, 280, 5), (2.3, 280, 620, 1), (2.6, 800, 680, 0), (2.9, 540, 1650, 3)]

    def reveal(t):
        img = sky("hny", t, 140)
        balloons(img, t, start=0.4)
        sparks(img, t, bursts)
        year(img, 980, min(1, t / 0.55), 300)
        k = ease((t - 0.45) / 0.4)
        if k > 0:
            pop_text(img, W / 2, 690, "HAPPY NEW YEAR", int(118 * k) + 1, WHITE)
            pop_text(img, W / 2, 1250, "from Puzzle Twister", int(60 * k) + 1, (255, 235, 59))
            emoji(img, "🥳", 200, 1450, 170 * k, 10 * math.sin(t * 5))
            emoji(img, "🎉", 880, 1450, 170 * k, -10 * math.sin(t * 5))
        return img
    r.sound(ding(), 0.5)
    for t0, *_ in bursts:
        r.sound(pop(), t0)
    r.voice(hny, 0.55)
    r.cover = reveal
    r.scene(max(3.5, 0.55 + secs(hny) + 0.9), reveal, 0.85)

    wishes = [("😊", "Happiness", "every single day", (255, 64, 129)),
              ("💪", "Good health", "for you and your family", (255, 152, 0)),
              ("🌟", "Success", "in everything you try", (124, 77, 255)),
              ("🧠", "A sharp mind", "ready for every challenge", (0, 150, 136))]
    v = cheer("Wishing you lots of happiness, good health, and success in twenty twenty-seven!")

    def wish(t):
        img = sky("wish", t, 80)
        pop_text(img, W / 2, 280, "WISHING YOU", 70, WHITE)
        pop_text(img, W / 2, 395, "IN 2027", 100, (255, 235, 59))
        for i, (e, a, b, col) in enumerate(wishes):
            kk = min(1, max(0, (t - 0.35 * i) / 0.3))
            if kk <= 0:
                continue
            y, dx = 560 + i * 250, int(800 * (1 - kk) ** 2) * (1 if i % 2 else -1)
            g = 8 * ease(kk) if kk < 1 else 0
            box(img, (90 + dx - g, y - g, 990 + dx + g, y + 210 + g), 44, col)
            ImageDraw.Draw(img).ellipse([140 + dx, y + 35, 280 + dx, y + 175], fill=WHITE)
            emoji(img, e, 210 + dx, y + 105, 110)
            d = ImageDraw.Draw(img)
            d.text((320 + dx, y + 36), a, font=R.font(R.BOLD, 66), fill=WHITE)
            d.text((322 + dx, y + 124), b, font=R.font(R.SEMI, 40), fill=mix_col(WHITE, col, 0.15))
        return img
    r.sound(whoosh())
    for i in range(4):
        r.sound(0.6 * pop(), 0.35 * i + 0.1)
    r.voice(v, 0.3)
    r.scene(max(4.4, 0.3 + secs(v) + 0.6), wish, 0.95)

    end = cheer("Thank you for puzzling with us! Comment your wish for twenty twenty-seven!")
    show = [(0.3 + 0.7 * j, 180 + (j * 370) % 720, 170 + (j * 170) % 260, j) for j in range(12)]

    def outro(t):
        img = sky("end", t, 120)
        balloons(img, t, seed=4, n=6)
        sparks(img, t, show)
        k = ease(t / 0.35)
        pop_text(img, W / 2, 620, "THANK YOU", int(120 * k) + 1, WHITE)
        pop_text(img, W / 2, 745, "for puzzling with us!", 58, (255, 235, 59))
        box(img, (110, 880, 970, 1300), 54, WHITE)
        text(img, W / 2, 975, "What's your wish", 64, INK)
        text(img, W / 2, 1065, "for 2027?", 84, (233, 30, 99))
        emoji(img, "👇", W / 2, 1200, 110 + 8 * math.sin(t * 6))
        pop_text(img, W / 2, 1420, "Send this to someone you love", 48, WHITE)
        return img
    ending(r, end, outro, 1600, voice=cheer)
    return r


WISHES = {"newyear": newyear_wish}


MAKE = {"wish": lambda p: WISHES[p["set"]](p), "quiz_flags": flags, "quiz_higher": higher, "quiz_missing": missing,
        "quiz_facts": lambda p: facts(p["set"], T.file_stem(p)), "quiz_words": lambda p: unscramble(p["set"], T.file_stem(p))}


def build(data, p, stills_only=False):
    r = MAKE[p["kind"]](p)
    r.render(stills_only)
    # cover: the opening screen once everything has popped in, with the puzzle number
    dur, draw = r.scenes[0]
    if getattr(r, "cover", None):                        # wishes choose their own cover, with no number
        img = r.cover(2.4)
    else:
        img = draw(dur)
        by = 1800 if p["kind"] == "quiz_facts" else 1622     # fact tables fill the middle of the screen
        box(img, (W / 2 - 110, by - 42, W / 2 + 110, by + 43), 42, WHITE, shadow=False)
        text(img, W / 2, by, f"#{p['id']}", 48, INK)
    img.save(os.path.join(OUT, r.name + "_cover.jpg"), "JPEG", quality=90)
    with open(os.path.join(OUT, r.name + ".txt"), "w", encoding="utf-8") as f:
        f.write(T.caption(data, p) + "\n")


if __name__ == "__main__":
    data, ids = T.load(), {int(a) for a in sys.argv[1:] if not a.startswith("--")}
    for post in data["posts"]:
        if post["kind"] in MAKE and (not ids or post["id"] in ids):
            build(data, post, "--stills" in sys.argv)

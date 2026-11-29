"""Draw the Puzzle Twister app icon (1024 and 512 px). Env: FONT_DIR (Poppins fonts)."""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(os.environ.get("FONT_DIR", "fonts"), "")
N, SS = 1024, 2
n = N * SS
NAVY, NAVY2 = (17, 22, 48), (44, 36, 104)
PURPLE, PURPLE_D, YELLOW, WHITE, INK, CORAL, TEAL = (124, 92, 255), (88, 60, 210), (255, 206, 60), (255, 255, 255), (20, 22, 40), (255, 107, 87), (0, 186, 170)


def grown(mask, px):
    return mask.filter(ImageFilter.MaxFilter(int(px) | 1))


img = Image.new("RGB", (n, n), NAVY)
d = ImageDraw.Draw(img)
for y in range(n):
    k = y / n
    d.line([(0, y), (n, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(NAVY, NAVY2)))
glow = Image.new("L", (n, n), 0)
ImageDraw.Draw(glow).ellipse([n * .18, n * .10, n * .82, n * .74], fill=150)
img.paste(PURPLE, (0, 0), glow.filter(ImageFilter.GaussianBlur(n * .08)))

# jigsaw piece, rotated a little for the "twist"
p = Image.new("L", (n, n), 0)
pd = ImageDraw.Draw(p)
b0, b1, up = n * .27, n * .69, n * .05
k = n * .07
cx, cy = (b0 + b1) / 2, (b0 + b1) / 2 - up
pd.rounded_rectangle([b0, b0 - up, b1, b1 - up], radius=int(n * .06), fill=255)
pd.ellipse([cx - k, b0 - up - k * 1.45, cx + k, b0 - up + k * .55], fill=255)
pd.ellipse([b1 - k * .55, cy - k, b1 + k * 1.45, cy + k], fill=255)
pd.ellipse([b0 - k * .6, cy - k * .9, b0 + k * 1.2, cy + k * .9], fill=0)
p = p.rotate(-12, resample=Image.BICUBIC, center=(cx, cy))
img.paste((8, 10, 24), (int(n * .012), int(n * .02)), p.filter(ImageFilter.GaussianBlur(n * .02)))
img.paste(WHITE, (0, 0), grown(p, n * .016))
body = Image.new("RGB", (n, n), PURPLE)
shade = Image.new("L", (n, n), 0)
ImageDraw.Draw(shade).ellipse([n * .2, n * .45, n * 1.0, n * 1.0], fill=110)
body.paste(PURPLE_D, (0, 0), shade)
hi = Image.new("L", (n, n), 0)
ImageDraw.Draw(hi).ellipse([n * .33, n * .25, n * .52, n * .33], fill=80)
body.paste(WHITE, (0, 0), hi)
img.paste(body, (0, 0), p)

# twisted question mark, outlined by growing its mask (clean, no self-overlap)
q = Image.new("L", (n, n), 0)
ImageDraw.Draw(q).text((cx + n * .01, cy + n * .015), "?", font=ImageFont.truetype(F + "Poppins-Black.ttf", int(n * .40)),
                       fill=255, anchor="mm")
q = q.rotate(14, resample=Image.BICUBIC, center=(cx, cy))
img.paste(INK, (0, 0), grown(q, n * .024))
img.paste(YELLOW, (0, 0), q)

for x, y, r, c in ((.80, .22, .022, YELLOW), (.18, .30, .016, TEAL), (.84, .58, .014, CORAL), (.15, .62, .012, YELLOW)):
    X, Y, R = x * n, y * n, r * n
    d.polygon([(X, Y - R * 2.2), (X + R * .55, Y - R * .55), (X + R * 2.2, Y), (X + R * .55, Y + R * .55),
               (X, Y + R * 2.2), (X - R * .55, Y + R * .55), (X - R * 2.2, Y), (X - R * .55, Y - R * .55)], fill=c)

t = ImageFont.truetype(F + "Poppins-Black.ttf", int(n * .118))
d.text((n / 2, n * .805), "PUZZLE", font=t, fill=WHITE, anchor="mm", stroke_width=int(n * .008), stroke_fill=INK)
d.text((n / 2, n * .915), "TWISTER", font=t, fill=YELLOW, anchor="mm", stroke_width=int(n * .008), stroke_fill=INK)

img = img.resize((N, N), Image.LANCZOS)
img.save(os.path.join(HERE, "puzzle_twister_icon_1024.png"), optimize=True)
img.resize((512, 512), Image.LANCZOS).save(os.path.join(HERE, "puzzle_twister_icon_512.png"), optimize=True)
print("icon saved")

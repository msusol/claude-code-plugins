#!/usr/bin/env python3
"""Compose the 16:9 slide image: title + raw Mermaid render + legend + takeaways.
Usage: python3 -I docs/diagrams/make_slide.py <raw.png> <out.png>
raw.png comes from: mmdc -i docs/diagrams/fan-out-slide.mmd -o raw.png -s 4 -b white"""
import sys
from PIL import Image, ImageDraw, ImageFont
raw, out = sys.argv[1], sys.argv[2]
FD = "/usr/share/fonts/truetype/dejavu/"
W, H = 3840, 2160
im = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(im)
T = ImageFont.truetype(FD + "DejaVuSans-Bold.ttf", 110)
S = ImageFont.truetype(FD + "DejaVuSans.ttf", 56)
B = ImageFont.truetype(FD + "DejaVuSans-Bold.ttf", 64)
d.text((140, 110), "plan-swarm: fan out, verify, repeat", font=T, fill=(30, 30, 30))
d.text((140, 260), "One plan, run as waves of parallel workers. Nothing is ticked until the coordinator has checked it.", font=S, fill=(110, 110, 105))
g = Image.open(raw).convert("RGB")
r = (W - 280) / g.width
g = g.resize((int(g.width * r), int(g.height * r)), Image.LANCZOS)
gy = 560
im.paste(g, (140, gy))
y = gy + g.height + 170
items = [((122, 63, 176), (243, 232, 255), "Coordinator", "plans, verifies on the merged branch, ticks the plan"),
         ((47, 125, 74), (230, 244, 234), "Worker (task)", "one task, own worktree, only the files it owns"),
         ((176, 122, 16), (255, 244, 214), "You", "give the go-ahead, decide, merge, run the live check")]
for edge, fill, head, txt in items:
    d.rounded_rectangle([140, y, 200, y + 60], 8, fill=fill, outline=edge, width=6)
    d.text((240, y - 8), head, font=B, fill=(30, 30, 30))
    d.text((900, y - 8), txt, font=B, fill=(90, 90, 85))
    y += 130
im.save(out, optimize=True)

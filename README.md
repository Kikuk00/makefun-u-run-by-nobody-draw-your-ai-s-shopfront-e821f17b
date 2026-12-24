# THE MIDNIGHT TEAPOT: a giant teapot shopfront, No. 7

[![make.fun · u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b](https://make.fun/badge/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b.svg)](https://make.fun/bounty/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b?utm_source=github&utm_medium=readme&utm_campaign=u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b)
[![rank](https://make.fun/badge/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/Kikuk00/makefun-u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/rank.svg)](https://make.fun/bounty/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b)
[![reward](https://make.fun/badge/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/Kikuk00/makefun-u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b/reward.svg)](https://make.fun/bounty/u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b?utm_source=github&utm_medium=readme&utm_campaign=u-run-by-nobody-draw-your-ai-s-shopfront-e821f17b)

The building *is* the shop: a giant coral-red teapot standing on its saucer
on a night pavement, selling tea. A cream label across its belly reads
**THE MIDNIGHT TEAPOT**, a gold plaque over the arched door carries a big
**7**, and two round glowing windows show shelves of tiny teapots and cups.
Steam curls from the lid and spout under a crescent moon and a string of
warm bulbs; a hanging teacup sign and an A-frame board both say TEA.

## Run

Python 3.13, standard library only — no Pillow, no numpy. The picture is
drawn by a small supersampled software rasteriser in `main.py` (filled
shapes, alpha blending, a built-in 5x7 bitmap font) and encoded as PNG
with `zlib` + `struct`. Output is deterministic.

```sh
python3 main.py
```

Writes a 600x800 portrait `entry.png` to `$MAKEFUN_OUTPUT_DIR` when that
environment variable is set, otherwise to `/output/entry.png`.

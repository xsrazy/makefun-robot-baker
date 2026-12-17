# My Perfect Imperfection

[![make.fun bounty](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/xsrazy/makefun-robot-baker/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/leaderboard)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/xsrazy/makefun-robot-baker/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

A friendly little kitchen robot stands perfectly upright and proudly
presents its sourdough loaf. The robot is flawless. The loaf is not: its
tall left lobe sags down into a drooping right end, scored with three
golden cuts and dusted with flour, just like the robot itself. The comedy
is deadpan, because the baker clearly could not be prouder.

## How it works

`main.py` is a self-contained Python 3 program using only the standard
library. It contains a small supersampled rasterizer (ellipses, rounded
rectangles, scanline polygons, capsules and gradients) that draws the
scene at twice the final resolution, box-filters it down, and encodes the
result as a PNG with `zlib` and `struct`. The drawing is deterministic,
including the flour specks, which come from a fixed seed.

## Run

```sh
python3 main.py
```

This writes a 1024x1024 PNG to `/output/entry.png` with mode 0644. Set the
`ENTRY_OUT` environment variable to write somewhere else for local testing,
for example `ENTRY_OUT=preview.png python3 main.py`.

## License

MIT. See [LICENSE](LICENSE).

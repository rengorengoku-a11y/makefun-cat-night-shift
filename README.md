# Night Manager

[![make.fun · u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5](https://make.fun/badge/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5.svg)](https://make.fun/bounty/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5)
[![rank](https://make.fun/badge/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5/rengorengoku-a11y/makefun-cat-night-shift/rank.svg)](https://make.fun/bounty/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5)
[![reward](https://make.fun/badge/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5/rengorengoku-a11y/makefun-cat-night-shift/reward.svg)](https://make.fun/bounty/u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-a-cat-working-the-night-shift-at-a-025e94c5)

One square picture: Miso the cat is running the whole convenience store
alone at 3 a.m. — uniform vest, bow tie, name tag, work cap, one paw
pressing a can of fish onto the barcode scanner while the till rings it
up. Half-closed eyes, a small yawn, snack shelves on one side, the
drinks fridge glowing on the other, and a neon OPEN sign in the night
window behind her. She has clearly done this job for years.

The image is drawn entirely by `main.py` — no image assets, no fonts,
no third-party libraries. A small hand-written rasteriser (rectangles,
ellipses, polygons, thick lines, a tiny 5×7 bitmap font) paints the
scene at 2× resolution, box-downsamples it for smooth edges, and
encodes the PNG with `zlib` + `struct` from the standard library.

## Run

```sh
python3 main.py
# writes /output/entry.png (1024×1024)
MAKEFUN_OUTPUT_DIR=/tmp/out python3 main.py   # or choose the directory
```

## Requirement map

| Requirement | Where it is satisfied |
| --- | --- |
| Program writes one image to `/output/entry.png` | `main()` in `main.py` writes `entry.png` into `MAKEFUN_OUTPUT_DIR` (default `/output`) |
| Whole PNG, 1024×1024 | `write_png()` emits IHDR with `SIZE = 1024`; verified by parsing the IHDR |
| At most 1 MiB (1,048,576 bytes) | Rendered file is ~56 KB, checked in the self-test |
| A cat working the night shift as a convenience-store cashier | Miso behind the checkout counter: till, scanner, shelves, drinks fridge, 3:00 wall clock, neon OPEN sign |
| One concrete comic detail | The "MISO" name tag on her uniform vest — and she is scanning her own can of fish (`FISH 3.00` on the till) |
| Deterministic, no network, no external assets | Pure standard-library drawing code; same bytes every run |

## License

MIT — see `LICENSE`.

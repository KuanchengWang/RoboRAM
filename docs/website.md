# RoboRAM project page

The [RoboRAM project page](https://kuanchengwang.github.io/RoboRAM/) is published from the [`gh-pages` branch](https://github.com/KuanchengWang/RoboRAM/tree/gh-pages). The paths below are relative to that branch.

- `index.html`, `static/css/index.css`, `static/js/index.js`: the page.
- `static/data/real.json`: real-robot clips per task, method and test, with outcome labels.
- `static/data/sim.json`: simulation clips (RMBench-Δ, RoboMemArena-Δ).
- `static/videos/real/<task>/<method>/<test>-<IMG number>-<id>.mp4`: real-robot trials, cropped to the table, canonical overhead view, sped up 4×, 960×600 H.264. Each has a `.jpg` poster.
- `static/videos/sim/...`: simulation rollouts, 1280×720 H.264.

Preview locally with any static server that supports HTTP range requests (needed for video seeking).

Website adapted from the [Nerfies](https://github.com/nerfies/nerfies.github.io) template, licensed under
[CC BY-SA 4.0](http://creativecommons.org/licenses/by-sa/4.0/).

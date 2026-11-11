#!/usr/bin/env python3
"""
Hours chart SVG for a monthly Assist pack, in the standard geometry.

Turns milestone hours plus the package cap into the bar chart used on the
pack's spotlight page. The graph mirrors the dashboard milestone chart:
gridlines every 7 hours, a dashed cap line, rounded-top lime bars, and a
value label on every bar (the brand sheet allows lime as a data colour only
where every mark carries a direct value label).

GEOMETRY (fixed, from the first pack built by hand, October 2026):
    viewBox 520 x 256, plot x 30..510, baseline y=222, month labels y=244.
    0 to 21h is linear at 8px per hour, so gridlines sit at y 222, 166,
    110, 54. The band above 21h is COMPRESSED so the cap line sits near
    the bars rather than off the top of the chart: 21h to the cap maps
    into 18px when every bar is inside the cap (cap=28 puts the line at
    y=36), with the cap annotated on the right ("28h monthly cap").

    OVER-CAP MODE (set 11 Nov 2026, from a live pack whose tallest bar
    ran to 31.75h and buried the right-side cap note): where any bar
    exceeds the cap, the band EXTENDS instead of compressing, out to the
    next 7h multiple at or above the tallest bar (35h for 31.75). The
    band 21h..axis-top maps into the space y 54..20, gridlines continue
    every 7h (28, 35), and the cap line is drawn dashed at its own
    height and labelled on the left like any other gridline. There is no
    right-side cap text in this mode, because an over-cap bar at the
    right edge covers it; the pack's hours line under the chart carries
    the words "monthly package" instead.

The output is the inner SVG markup only (no <svg> wrapper): the template
owns the wrapper and the viewBox. Styling is by class (axis, bval, mlab),
defined in the shared brand sheet, so the chart inherits the official
palette and fonts like the rest of the pack.

USAGE
    python3 pack_chart.py --cap 28 "August=31.5" "September=18" "October=31.75"

    LABEL=HOURS per bar, in display order. --cap defaults to 28.
"""

import argparse
import re
import sys

VIEW_W, VIEW_H = 520, 256
PLOT_L, PLOT_R = 30, 510
BASE_Y = 222          # y of the 0h baseline
LABEL_Y = 244         # month labels below the baseline
PX_PER_HOUR = 8       # linear zone: 0 to 21h
LINEAR_TOP_H = 21     # hours at the top of the linear zone (y=54)
BAND_PX = 18          # compressed band height when all bars sit inside the cap
OVERCAP_TOP_Y = 20    # over-cap mode: the axis-top gridline sits here
LABEL_PAD = 6         # gap between a bar top and its value label


def fmt_hours(h):
    """31.75 -> '31.75h', 18.0 -> '18h'."""
    s = f"{h:g}"
    return f"{s}h"


def y_of(h, cap, k):
    """Map hours to y. Linear to 21h, compressed above it."""
    if h <= LINEAR_TOP_H:
        return BASE_Y - PX_PER_HOUR * h
    return (BASE_Y - PX_PER_HOUR * LINEAR_TOP_H) - k * (h - LINEAR_TOP_H)


def bar_path(cx, top, width):
    """Rounded-top bar from the baseline, radius 4, centred on cx."""
    r = 4
    x0, x1 = cx - width / 2, cx + width / 2
    return (f"M{x0:g},{BASE_Y:g} L{x0:g},{top + r:g} "
            f"Q{x0:g},{top:g} {x0 + r:g},{top:g} "
            f"L{x1 - r:g},{top:g} Q{x1:g},{top:g} {x1:g},{top + r:g} "
            f"L{x1:g},{BASE_Y:g} Z")


def main():
    ap = argparse.ArgumentParser(description="Monthly pack hours chart SVG")
    ap.add_argument("bars", nargs="+", metavar="LABEL=HOURS",
                    help="one per bar, in display order, e.g. 'October=31.75'")
    ap.add_argument("--cap", type=float, default=28.0,
                    help="monthly package cap in hours (default 28)")
    args = ap.parse_args()

    parsed = []
    for b in args.bars:
        m = re.match(r"^(.*?)=(\d+(?:\.\d+)?)$", b)
        if not m:
            ap.error(f"bar '{b}' is not LABEL=HOURS")
        parsed.append((m.group(1), float(m.group(2))))
    if not parsed:
        ap.error("no bars given")
    if args.cap <= LINEAR_TOP_H:
        ap.error(f"cap {args.cap}h is at or below the {LINEAR_TOP_H}h linear zone; "
                 "the compressed band needs headroom")

    hours = [h for _, h in parsed]
    max_h = max(hours)
    over_cap = max_h > args.cap

    if over_cap:
        # Axis extends to the next 7h multiple at or above the tallest bar.
        import math
        axis_top = max(int(math.ceil(max_h / 7.0)) * 7, int(math.ceil(args.cap / 7.0)) * 7)
        band_h = (BASE_Y - PX_PER_HOUR * LINEAR_TOP_H) - OVERCAP_TOP_Y  # 54 -> 20
        k = band_h / (axis_top - LINEAR_TOP_H)
    else:
        axis_top = LINEAR_TOP_H
        # The resting rate puts the whole 21h-to-cap band into BAND_PX.
        k = BAND_PX / (args.cap - LINEAR_TOP_H)

    cap_y = y_of(args.cap, args.cap, k)

    out = []
    # gridlines every 7h to the axis top, axis labels on the left
    for gh in range(0, axis_top + 1, 7):
        gy = y_of(gh, args.cap, k)
        if gh == int(args.cap) and gh % 7 == 0:
            # the cap line itself: dashed, in the over-cap mode labelled
            # on the left like any other gridline
            out.append(f'<line x1="{PLOT_L}" y1="{gy:g}" x2="{PLOT_R}" y2="{gy:g}" '
                       f'stroke="var(--secondary)" stroke-width="1" stroke-dasharray="4 3"/>')
            out.append(f'<text class="axis" x="{PLOT_L - 6}" y="{gy + 3:g}" '
                       f'text-anchor="end">{gh}</text>')
        else:
            out.append(f'<line x1="{PLOT_L}" y1="{gy:g}" x2="{PLOT_R}" y2="{gy:g}" '
                       f'stroke="var(--hairline)" stroke-width="1"/>')
            out.append(f'<text class="axis" x="{PLOT_L - 6}" y="{gy + 3:g}" '
                       f'text-anchor="end">{gh}</text>')

    if not over_cap:
        # cap line (not a gridline height in this mode) with the right-side note
        if int(args.cap) % 7 != 0 or args.cap != axis_top:
            out.append(f'<line x1="{PLOT_L}" y1="{cap_y:g}" x2="{PLOT_R}" y2="{cap_y:g}" '
                       f'stroke="var(--secondary)" stroke-width="1" stroke-dasharray="4 3"/>')
        out.append(f'<text class="axis" x="{PLOT_R}" y="{cap_y - 4:g}" '
                   f'text-anchor="end">{fmt_hours(args.cap)} monthly cap</text>')
    elif int(args.cap) % 7 != 0:
        # over-cap with a cap that is not itself a gridline height (e.g. 36h):
        # dashed line, labelled on the left
        out.append(f'<line x1="{PLOT_L}" y1="{cap_y:g}" x2="{PLOT_R}" y2="{cap_y:g}" '
                   f'stroke="var(--secondary)" stroke-width="1" stroke-dasharray="4 3"/>')
        out.append(f'<text class="axis" x="{PLOT_L - 6}" y="{cap_y + 3:g}" '
                   f'text-anchor="end">{fmt_hours(args.cap)}</text>')

    # bars, evenly spaced across the plot
    n = len(parsed)
    slot = (PLOT_R - PLOT_L) / n
    width = min(56, slot - 24)
    for i, (label, h) in enumerate(parsed):
        cx = PLOT_L + slot * (i + 0.5)
        top = y_of(h, args.cap, k)
        if h > 0:
            out.append(f'<path d="{bar_path(cx, top, width)}" fill="var(--lime)"/>')
        out.append(f'<text class="bval" x="{cx:g}" y="{top - LABEL_PAD:g}" '
                   f'text-anchor="middle">{fmt_hours(h)}</text>')
        out.append(f'<text class="mlab" x="{cx:g}" y="{LABEL_Y}" '
                   f'text-anchor="middle">{label.upper()}</text>')

    print("\n".join(out))


if __name__ == "__main__":
    main()

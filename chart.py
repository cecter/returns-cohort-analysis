"""An accessible, self-contained SVG. No script, web fonts or requests."""

from html import escape
from math import ceil, floor, log10

INK = "#152938"
TEAL = "#006856"
RUST = "#b7431e"
MUTED = "#546570"
RULE = "#d4dcd7"


def pct(x):
    return f"{100 * x:.1f}%"


def render(rows, as_of, days):
    bottom = 198 + 74 * len(rows)
    height = bottom + 87
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 {height}"
  width="1040" height="{height}" role="img" aria-labelledby="title description">
<title id="title">Unit returns by original order month, as of {as_of}</title>
<desc id="description">Green markers show observed rates. Stripes extend to the maximum if all remaining eligible units return. Orange diamonds compare event-month returns with sales in that month.</desc>
<defs>
  <pattern id="open" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
    <rect width="7" height="7" fill="#e2eee6"/>
    <rect width="2" height="7" fill="#83b8a8"/>
  </pattern>
</defs>
<rect width="1040" height="{height}" fill="#faf9f3"/>
<g font-family="Helvetica, Arial, sans-serif" font-size="16" fill="{INK}">''']
    add = parts.append

    def text(x, y, label, size=16, color=INK, weight=400, anchor="start"):
        add(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{escape(str(label))}</text>')

    def marker(x, y):
        add(f'<path d="M{x} {y-8} l8 8 -8 8 -8 -8Z" fill="{RUST}" stroke="#faf9f3" stroke-width="1.5"/>')

    left, span = 266, 418
    high = max(max(r.upper, r.calendar_ratio) for r in rows)
    unit = max(high / 5, 0.001)
    power = 10 ** floor(log10(unit))
    step = next(power * k for k in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if power * k >= unit)
    ticks = max(1, ceil(high / step - 1e-10))
    scale = span / (ticks * step)

    text(38, 42, "RETURNS     /     COHORT REVIEW", 14, TEAL, 700)
    text(1002, 42, f"{days}-day window    ·    Through {as_of}", 15, MUTED, anchor="end")
    text(36, 94, "Which units came back?", 42, INK, 700)
    add(f'<circle cx="45" cy="134" r="7" fill="{TEAL}"/>')
    text(63, 140, "Original order month", 16)
    add('<rect x="285" y="127" width="30" height="14" fill="url(#open)"/>')
    text(325, 140, "Still possible", 16)
    marker(496, 134)
    text(513, 140, "Returns booked this month ÷ units sold this month", 16)

    text(38, 186, "MONTH", 13, MUTED, 700)
    text(209, 186, "SOLD", 13, MUTED, 700, "end")
    text(876, 186, "COHORT", 13, TEAL, 700, "end")
    text(1002, 186, "CALENDAR", 13, RUST, 700, "end")
    for i in range(ticks + 1):
        x = left + span * i / ticks
        text(x, 186, f"{i * step * 100:g}%", 14, MUTED, anchor="middle")
        add(f'<path d="M{x} 198 V{bottom}" stroke="{RULE}" stroke-dasharray="3 5"/>')
    for j, row in enumerate(rows):
        top = 198 + 74 * j
        y = top + 37
        x = left + row.observed * scale
        end = left + row.upper * scale
        name = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(row.month[5:]) - 1]
        label = f"{name} {row.month[:4]}"
        add(f'<path d="M38 {top} H1002" stroke="{RULE}"/>')
        text(38, y - 3, label, 17, INK, 700)
        text(38, y + 18, row.status.capitalize(), 14, MUTED)
        text(209, y + 6, f"{row.sold:,}", anchor="end")
        add(f'<path d="M{left} {y-7} H{x}" stroke="{TEAL}" stroke-width="5"/>')
        if row.still_returnable:
            add(f'<rect x="{x}" y="{y-15}" width="{end-x}" height="16" fill="url(#open)"/>')
            add(f'<path d="M{end} {y-16} v18" stroke="{TEAL}" stroke-width="2"/>')
        add(f'<circle cx="{x}" cy="{y-7}" r="7" fill="{TEAL}"/>')
        marker(left + row.calendar_ratio * scale, y + 11)
        value = pct(row.observed)
        if row.still_returnable:
            value += " – " + pct(row.upper)
        text(876, y + 6, value, 17, TEAL, 700, "end")
        text(1002, y + 6, pct(row.calendar_ratio), 17, RUST, 700, "end")
    add(f'<path d="M38 {bottom} H1002" stroke="{INK}"/>')
    text(38, bottom + 34, "Open ranges hold the observed sales volume fixed. The upper limit assumes every eligible unit comes back.", 15, MUTED)
    text(38, bottom + 58, "Calendar ratios can move simply because sales volume changed between purchase and return.", 15, MUTED)
    add("</g></svg>")
    return "\n".join(parts) + "\n"

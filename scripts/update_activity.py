"""Render the profile's blue calendar from the public GitHub contribution grid."""

import argparse
import re
from calendar import month_abbr
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_CALENDAR = "https://github.com/users/seyunkims/contributions"
BLUE = ("#edf0f7", "#cdd8ff", "#94a9fa", "#516ce2", "#243ca9")
STATS_BLOCK = re.compile(
    r"(?<=<!-- activity-stats:start -->\n).*?(?=\n<!-- activity-stats:end -->)",
    re.DOTALL,
)
INLINE_BLOCK = re.compile(
    r"(?<=<!-- activity-grid:start -->\n).*?(?=\n<!-- activity-grid:end -->)",
    re.DOTALL,
)
DETAILS_BLOCK = re.compile(
    r"(?<=<!-- activity-details:start -->\n).*?(?=\n<!-- activity-details:end -->)",
    re.DOTALL,
)
TOTAL = re.compile(r"([\d,]+)\s+contributions?\s+in the last year", re.IGNORECASE)
DAY_COUNT = re.compile(r"^(No|[\d,]+)\s+contributions?\s+on\b", re.IGNORECASE)
TILE_DIR = "assets/activity-tiles"
WEEKDAY_LABELS = {1: "Mon", 3: "Wed", 5: "Fri"}
WAVE_PHASES = 8


class ContributionGrid(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.counts = {}
        self.tooltip_for = None
        self.tooltip_text = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "tool-tip" and fields.get("for", "").startswith("contribution-day-component-"):
            self.tooltip_for = fields["for"]
            self.tooltip_text = []
            return
        if tag != "td" or "ContributionCalendar-day" not in fields.get("class", "").split():
            return
        if "data-date" not in fields:
            return
        day = date.fromisoformat(fields["data-date"])
        level = int(fields["data-level"])
        if day in self.days or not 0 <= level < len(BLUE):
            raise ValueError(f"Unexpected GitHub contribution cell for {day}")
        self.days[day] = (level, fields["id"])

    def handle_data(self, data):
        if self.tooltip_for:
            self.tooltip_text.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tooltip_for:
            match = DAY_COUNT.match("".join(self.tooltip_text).strip())
            if match:
                value = match.group(1)
                self.counts[self.tooltip_for] = 0 if value.lower() == "no" else int(value.replace(",", ""))
            self.tooltip_for = None


def read_calendar(source):
    grid = ContributionGrid()
    grid.feed(source)
    total = TOTAL.search(source)
    days = sorted(grid.days)
    if (
        total is None
        or not 364 <= len(days) <= 367
        or (days[-1] - days[0]).days != len(days) - 1
    ):
        raise ValueError("GitHub did not return a complete public contribution calendar")
    if any(cell_id not in grid.counts for _, cell_id in grid.days.values()):
        raise ValueError("GitHub did not supply a contribution count for every day")
    return {
        day: (level, grid.counts[cell_id])
        for day, (level, cell_id) in grid.days.items()
    }, int(total.group(1).replace(",", ""))


def render_calendar(days):
    first, last = min(days), max(days)
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    columns = (last - sunday).days // 7 + 1
    left, top, width = 45, 30, 712
    gap = 3.1
    tile = (width - (columns - 1) * gap) / columns
    step = tile + gap
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 771 169" width="771" height="169" role="img" aria-labelledby="title desc">',
        '  <title id="title">GitHub Activity Log</title>',
        f'  <desc id="desc">{first}부터 {last}까지의 공개 GitHub 기여 기록을 파란색 다섯 단계로 표시합니다.</desc>',
        '  <rect x=".5" y=".5" width="770" height="168" rx="5" fill="#fff" stroke="#dfe3ec"/>',
        '  <g fill="#565c65" font-family="system-ui, sans-serif" font-size="11">',
    ]
    for day in sorted(days):
        if day.day == 1:
            week = (day - sunday).days // 7
            if week <= columns - 3:
                x = left + week * step
                lines.append(f'    <text x="{x:.2f}" y="20">{month_abbr[day.month]}</text>')
    for weekday, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        y = top + weekday * step + tile / 2
        lines.append(f'    <text x="12" y="{y:.2f}" dominant-baseline="central">{label}</text>')
    lines.append('  </g>')
    for day, (level, count) in sorted(days.items()):
        offset = (day - sunday).days
        week, weekday = divmod(offset, 7)
        x, y = left + week * step, top + weekday * step
        lines.append(
            f'  <rect x="{x:.2f}" y="{y:.2f}" width="{tile:.2f}" height="{tile:.2f}" '
            f'rx="2" fill="{BLUE[level]}"><title>{day.isoformat()} · 기여 {count:,}회</title></rect>'
        )
    lines += [
        '  <g fill="#565c65" font-family="system-ui, sans-serif" font-size="11">',
        '    <text x="668" y="155" text-anchor="end">Less</text>',
        '    <text x="757" y="155" text-anchor="end">More</text>',
        '  </g>',
    ]
    for number, color in enumerate(BLUE):
        lines.append(f'  <rect x="{674 + number * 11}" y="148" width="8" height="8" rx="2" fill="{color}"/>')
    return "\n".join((*lines, "</svg>", ""))


def render_inline_grid(days):
    first, last = min(days), max(days)
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    columns = (last - sunday).days // 7 + 1
    tile_width, tile_height, gutter = 13, 13, 33
    width = gutter + columns * tile_width
    svg_open = '<svg xmlns="http://www.w3.org/2000/svg"'
    labels_style = (
        '<style>text{fill:#565c65;font:11px system-ui,sans-serif}'
        '@media(prefers-color-scheme:dark){text{fill:#a6b0c0}}</style>'
    )

    months = []
    for day in sorted(days):
        column = (day - sunday).days // 7
        if day.day == 1 and column <= columns - 3:
            x = gutter + column * tile_width
            months.append(f'<text x="{x}" y="11">{month_abbr[day.month]}</text>')
    (ROOT / TILE_DIR / "months.svg").write_text(
        f'{svg_open} width="{width}" height="13">{labels_style}{"".join(months)}</svg>\n',
        encoding="utf-8",
    )

    def image(name, width, height, alt="", title=""):
        tooltip = f' title="{title}"' if title else ""
        return f'<img src="./{TILE_DIR}/{name}.svg" width="{width}" height="{height}" align="middle" alt="{alt}"{tooltip}>'

    def details_link(content, identifier="daily-activity", label=""):
        aria = f' aria-label="{label}"' if label else ""
        return f'<a href="#user-content-{identifier}" tabindex="-1"{aria}>{content}</a>'

    rows = [details_link(image("months", width, 13, "Months"))]
    for weekday in range(7):
        label = WEEKDAY_LABELS.get(weekday)
        cells = [details_link(image(label.lower() if label else "blank", gutter, tile_height, label or ""))]
        for column in range(columns):
            day = sunday + timedelta(days=7 * column + weekday)
            if day in days:
                level, count = days[day]
                tooltip = f"{day.isoformat()} · 기여 {count:,}회"
                phase = column * WAVE_PHASES // columns
                cell = image(f"{level}-wave-{phase}", tile_width, tile_height, title=tooltip)
                cells.append(details_link(cell, f"activity-{day.isoformat()}", tooltip))
            else:
                cells.append(details_link(image("blank", tile_width, tile_height)))
        rows.append("".join(cells))
    footer = image("blank", width - 117, 13) + image("legend", 117, 13, "Less to more")
    rows.append(details_link(footer))
    content = "\n".join(f"<div>{row}</div>" for row in rows)
    return f'<table><tr><td nowrap><sub>\n{content}\n</sub></td></tr></table>'


def render_daily_details(days):
    months = {}
    for day, (_, count) in sorted(days.items(), reverse=True):
        months.setdefault(day.strftime("%Y-%m"), []).append((day, count))
    lines = ['<details><summary id="daily-activity">일별 기여 기록</summary>']
    for month, records in months.items():
        year, number = month.split("-")
        lines.append(f'<details name="activity-month"><summary>{year}년 {int(number)}월</summary><ul>')
        for day, count in records:
            lines.append(f'<li id="activity-{day.isoformat()}">{day.isoformat()} · 기여 {count:,}회</li>')
        lines.append("</ul></details>")
    lines.append("</details>")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Render from a saved public GitHub response.")
    args = parser.parse_args()

    if args.source:
        source = args.source.read_text(encoding="utf-8")
    else:
        request = Request(PUBLIC_CALENDAR, headers={"Accept-Language": "en-US", "User-Agent": "seyunkims-profile-activity"})
        with urlopen(request, timeout=25) as response:
            source = response.read().decode("utf-8")

    days, total = read_calendar(source)
    latest = max(days)
    readme = ROOT / "README.md"
    noun = "contribution" if total == 1 else "contributions"
    summary = f"**{total:,} {noun} in the last year**"
    updated_readme, matches = STATS_BLOCK.subn(summary, readme.read_text(encoding="utf-8"))
    if matches != 1:
        raise ValueError("Expected one activity statistics block in README.md")

    image = render_calendar(days)
    grid = render_inline_grid(days)
    updated_readme, matches = INLINE_BLOCK.subn(lambda _: grid, updated_readme)
    if matches != 1:
        raise ValueError("Expected one inline activity grid block in README.md")
    updated_readme, matches = DETAILS_BLOCK.subn(lambda _: render_daily_details(days), updated_readme)
    if matches != 1:
        raise ValueError("Expected one daily activity details block in README.md")
    (ROOT / "assets" / "activity-log.svg").write_text(image, encoding="utf-8")
    readme.write_text(updated_readme, encoding="utf-8")
    print(f"Rendered {len(days)} days through {latest} ({total:,} contributions)")


if __name__ == "__main__":
    main()

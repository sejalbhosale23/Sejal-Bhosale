"""Rebuild the curated, one-page report for the supplied eight-station pack."""

import argparse
import base64
import io
from collections import Counter
from html import escape
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from checker import CHANNELS, analyze_pack, masked_frame, write_flags


def short_date(value):
    stamp = pd.Timestamp(value)
    return f"{stamp.day} {stamp:%b}"


def heating_chart(details):
    exposure = details["exposure_day"]
    day = details["day_excess"]
    night = details["night_excess"]
    before = day.loc[exposure - pd.Timedelta(days=14):exposure - pd.Timedelta(days=1)].dropna()
    day = day - before.median()
    night = night - night.reindex(before.index).median()
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.unicode_minus": False})
    figure, axis = plt.subplots(figsize=(7.1, 1.48), dpi=200)
    figure.subplots_adjust(left=0.075, right=0.99, bottom=0.23, top=0.81)
    axis.plot(day.index, day.rolling(3, min_periods=2).median(), color="#b12840", linewidth=1.9, label="Sunny / light wind")
    axis.plot(night.index, night.rolling(3, min_periods=2).median(), color="#146650", linewidth=1.5, linestyle="--", label="Dark periods")
    axis.axhline(0, color="#919998", linewidth=0.6)
    axis.axvline(exposure, color="#7d8583", linewidth=0.8, linestyle=":")
    axis.text(exposure + pd.Timedelta(hours=12), 4.65, "Painting noted", fontsize=7, color="#59615f", va="top")
    axis.set_ylim(-3.1, 5.0)
    axis.set_yticks([-2, 0, 2, 4], ["-2", "0", "+2", "+4"])
    axis.set_ylabel("Change (C)", fontsize=8)
    axis.set_xlim(day.index.min(), day.index.max())
    axis.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.SA, interval=2))
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    axis.grid(axis="y", color="#e2e7e4", linewidth=0.55)
    axis.tick_params(axis="both", length=0, labelsize=7.5, pad=4)
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color("#b9c4be")
    axis.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.04), ncol=2, frameon=False, borderaxespad=0, fontsize=8)
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", facecolor="white", metadata={"Software": "Ridgeline report"})
    plt.close(figure)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def render_report(analysis):
    stations, flags = analysis["stations"], analysis["flags"]
    if set(stations.index) != {f"S{number:02}" for number in range(1, 9)}:
        raise ValueError("This curated report is for the supplied S01-S08 pack; checker.py supports other packs")

    def finding(station_id, issue):
        matches = [flag for flag in flags if flag.station_id == station_id and flag.issue == issue]
        if not matches:
            raise ValueError(f"Report evidence missing: {station_id} / {issue}; review the narrative")
        return matches[0]

    pressure = finding("S02", "pressure baseline step")
    temperature = finding("S03", "sensor flatline")
    rain = finding("S04", "blocked gauge and release")
    humidity = finding("S05", "humidity saturation fault")
    finding("S05", "position disagreement")
    clock = finding("S06", "logger clock offset")
    wind = finding("S07", "wind scale change")
    gap = finding("S08", "missing records")
    finding("S08", "identical replay")
    garden = analysis["comparisons"]["S04"]
    farm = analysis["comparisons"]["S07"]
    hall = analysis["evidence"]["S08"]
    chart = heating_chart(garden)
    decisions = [
        ("S01", "Use", "use", "Retain all screened channels. Low air pressure is expected at this mountain site, not a fault."),
        ("S02", "Partial", "hold", f"Hold pressure from {short_date(pressure.start_utc)}. Keep temperature, humidity, wind, rain and sunlight."),
        ("S03", "Partial", "hold", f"Omit temperature {short_date(temperature.start_utc)} to {short_date(temperature.end_utc)}, plus four isolated bad readings. Keep other channels."),
        ("S04", "Visit first", "hold", f"Hold bright-period temperature from {short_date(garden['exposure_day'])}; hold rain {short_date(rain.start_utc)} to {short_date(rain.end_utc)}. Keep nights and other channels."),
        ("S05", "Partial", "hold", f"Hold humidity {short_date(humidity.start_utc)} to {short_date(humidity.end_utc)}. Weather otherwise usable; resolve the 20.5 km location disagreement before mapping."),
        ("S06", "Repair time", "repair", f"Add six hours to the post-reset source rows from {short_date(clock.start_utc)}. All 6,048 observations can then be retained; do not delete the repeated clock times."),
        ("S07", "Partial", "hold", f"Hold wind speed from {short_date(wind.start_utc)}: it falls to about a quarter of its former peer-relative scale. Keep direction and other channels."),
        ("S08", "Repair file", "repair", f"Remove {hall['exact_replays']} identical replay rows on 5 Apr. Leave {hall['missing_records']} missing readings ({short_date(gap.start_utc)} to {short_date(gap.end_utc)}) blank; never count them as dry weather."),
    ]
    rows = "\n".join(
        f'<tr><th scope="row"><b>{station_id}</b><span>{escape(stations.loc[station_id, "name"])}</span></th>'
        f'<td class="status {status_class}">{label}</td><td>{escape(decision)}</td></tr>'
        for station_id, label, status_class, decision in decisions
    )
    period = f"{short_date(analysis['start'])} - {short_date(analysis['end'])} {analysis['end']:%Y}"
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Ridgeline weather network: climate-data decisions and the next technician visit.">
<title>Ridgeline | Network health</title>
<style>
:root {{ --ink:#20312b; --muted:#5d6963; --line:#d6dfd9; --good:#146650; --hold:#a5263d; --repair:#345b99; }}
* {{ box-sizing:border-box; letter-spacing:0; }}
body {{ margin:0; color:var(--ink); background:#e9eeeb; font:13px/1.35 "Segoe UI", Calibri, sans-serif; }}
.sheet {{ max-width:210mm; margin:24px auto; padding:10mm 12mm; background:#fff; box-shadow:0 4px 22px #20312b12; }}
.masthead {{ display:flex; justify-content:space-between; gap:20px; padding-bottom:7px; border-bottom:2px solid var(--ink); font-size:10px; font-weight:700; text-transform:uppercase; }}
h1 {{ margin:12px 0 4px; font:normal 33px/1.08 Georgia, "Times New Roman", serif; }}
.standfirst {{ margin:0 0 13px; color:var(--muted); font-size:13px; }}
.recommendation {{ padding:10px 0 11px; border-top:1px solid var(--line); border-bottom:1px solid var(--line); display:grid; grid-template-columns:105px 1fr; gap:16px; }}
.eyebrow {{ font-size:10px; font-weight:700; text-transform:uppercase; color:var(--good); padding-top:3px; }}
.recommendation h2 {{ margin:0 0 4px; font:700 17px/1.2 "Segoe UI", Calibri, sans-serif; }}
.recommendation p {{ margin:0; }}
h2.section {{ margin:14px 0 7px; font:700 13px/1.2 "Segoe UI", Calibri, sans-serif; }}
table {{ width:100%; border-collapse:collapse; table-layout:fixed; font-size:11.5px; line-height:1.3; }}
col.station {{ width:24%; }} col.decision {{ width:15%; }}
thead th {{ text-align:left; padding:5px 8px 6px 0; font-size:9px; text-transform:uppercase; color:var(--muted); border-bottom:1px solid var(--ink); }}
tbody th, tbody td {{ border-bottom:1px solid var(--line); padding:6px 9px 6px 0; vertical-align:top; text-align:left; overflow-wrap:break-word; }}
tbody th {{ font-weight:400; }} tbody th b {{ font-size:12px; }} tbody th span {{ display:block; color:var(--muted); font-size:10px; margin-top:1px; }}
.status {{ font-weight:700; }} .use {{ color:var(--good); }} .hold {{ color:var(--hold); }} .repair {{ color:var(--repair); }}
.table-note {{ margin:6px 0 0; font-size:10px; color:var(--muted); }}
.evidence {{ margin-top:13px; }}
.evidence-head {{ display:flex; justify-content:space-between; gap:10px; align-items:baseline; }}
.evidence-head h2 {{ margin:0; font-size:13px; }} .evidence-head span {{ font-size:10px; color:var(--hold); font-weight:700; }}
figure {{ margin:3px 0 0; }} figure img {{ width:100%; height:auto; display:block; aspect-ratio:710/148; }}
figcaption {{ margin-top:1px; color:var(--muted); font-size:10px; line-height:1.3; }}
.visit {{ margin-top:12px; padding-top:10px; border-top:2px solid var(--ink); }}
.visit h2 {{ margin:0 0 7px; font-size:13px; }}
.visit-steps {{ display:grid; grid-template-columns:1fr 1.7fr 1.1fr; gap:15px; font-size:11px; line-height:1.32; }}
.visit-steps p {{ margin:0; }} .visit-steps b {{ display:block; font-size:10px; color:var(--good); margin-bottom:3px; }}
.runner-up {{ margin:8px 0 0; font-size:10.5px; }}
footer {{ margin-top:11px; padding-top:8px; border-top:1px solid var(--line); font-size:9.5px; line-height:1.35; color:var(--muted); }}
footer strong {{ color:var(--ink); }}
@page {{ size:A4; margin:10mm 12mm; }}
@media print {{ body {{ background:white; font-size:9.75pt; }} .sheet {{ max-width:none; margin:0; padding:0; box-shadow:none; }}
  tr, figure, .recommendation, .visit {{ break-inside:avoid; }} h2 {{ break-after:avoid; }}
  * {{ -webkit-print-color-adjust:exact; print-color-adjust:exact; }} }}
@media screen and (max-width:600px) {{ .sheet {{ margin:0; padding:22px 15px; box-shadow:none; }} h1 {{ font-size:29px; }}
  .masthead {{ font-size:9px; }} .recommendation {{ grid-template-columns:1fr; gap:4px; }}
  col.station {{ width:28%; }} col.decision {{ width:20%; }} table {{ font-size:11px; }}
  .visit-steps {{ grid-template-columns:1fr; gap:11px; font-size:12px; }} .evidence-head {{ display:block; }}
  .evidence-head span {{ display:block; margin-top:3px; }} footer {{ font-size:10px; }} }}
</style>
</head>
<body>
<main class="sheet">
  <header>
    <div class="masthead"><span>Ridgeline Schools Weather Network</span><span>{period}</span></div>
    <h1>Network health, station by station.</h1>
    <p class="standfirst">Eight stations. Six weeks. Keep the unaffected channels; do not discard whole stations.</p>
  </header>
  <section class="recommendation" aria-labelledby="recommendation-title">
    <div class="eyebrow">Next week's visit</div>
    <div><h2 id="recommendation-title">S04 &middot; Foothills Community Garden</h2>
    <p>Verify the temperature shield first, then test the cleared rain gauge. A growing daytime warm excess puts spring daily highs and averages at risk.</p></div>
  </section>
  <section aria-labelledby="summary-title">
    <h2 class="section" id="summary-title">What can go into the climate summary?</h2>
    <table>
      <colgroup><col class="station"><col class="decision"><col></colgroup>
      <thead><tr><th scope="col">Station</th><th scope="col">Decision</th><th scope="col">Use with these limits</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
    <p class="table-note">Dates are UTC and inclusive; flags.csv has exact intervals and source-row instructions. "Partial" applies only to the named channel. Brief bad GPS fixes do not by themselves invalidate weather.</p>
  </section>
  <section class="evidence" aria-labelledby="evidence-title">
    <div class="evidence-head"><h2 id="evidence-title">Why the Garden needs a reference check</h2><span>Daytime change: +{garden['day_growth_c']:.1f}&deg;C &nbsp; | &nbsp; Dark-period change: {garden['night_change_c']:+.1f}&deg;C</span></div>
    <figure>
      <img src="data:image/png;base64,{chart}" width="1420" height="296" alt="Garden temperature differences from nearby stations, relative to the pre-painting baseline: sunny-period excess rises, while the dark-period baseline changes much less.">
      <figcaption>Three-day medians of differences from nearby stations, relative to the pre-painting baseline; headline changes compare the final week with that baseline. Heating bias is suspected, not proved: genuine local exposure remains an alternative. A simultaneous shaded reference measurement is the deciding evidence.</figcaption>
    </figure>
  </section>
  <section class="visit" aria-labelledby="visit-title">
    <h2 id="visit-title">One hour at S04, during bright, light-wind weather</h2>
    <div class="visit-steps">
      <p><b>0-10 MIN &middot; INSPECT FIRST</b>Check shield vents, paint contamination and nearby reflections. Photograph the setup before changing it.</p>
      <p><b>10-45 MIN &middot; COMPARE</b>Run a calibrated, aspirated reference at the same height. Allow it to settle; log paired readings. Try a clean shield only if the comparison supports it, and record the response.</p>
      <p><b>45-60 MIN &middot; TEST RAIN</b>Use the gauge maker's measured-water test. Check free drainage and tip count; record exactly what changed.</p>
    </div>
    <p class="runner-up"><strong>Runner-up: S07.</strong> Its wind/peer ratio drops from {farm['ratio_before']:.2f} to {farm['ratio_after']:.2f}. Ask for the replacement model and logger scaling now; do not guess a multiplier. S04 comes first because temperature is central to the climate summary and one visit can check two channels.</p>
  </section>
  <footer><strong>Publication rule:</strong> daily averages need at least 90% valid readings, no gap over one hour, and matching days across stations. Require complete coverage for rain totals; omit full-period totals for S04 and S08. Six weeks is not a full-season normal; snowfall capture and calibration remain unverified.</footer>
</main>
</body>
</html>
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    args = parser.parse_args()
    analysis = analyze_pack(args.pack)
    report = render_report(analysis)
    Path("report.html").write_text(report, encoding="utf-8")
    write_flags(analysis["flags"], "flags.csv")
    print("Wrote report.html and matching flags.csv")
    print("Flag actions:", dict(Counter(flag.action for flag in analysis["flags"])))
    for station_id, frame in analysis["frames"].items():
        clean = masked_frame(station_id, frame, analysis["flags"])
        counts = {channel: int(clean[channel].notna().sum()) for channel in CHANNELS}
        print(station_id, "retained readings by channel:", counts)
    print("Garden evidence:", {key: value for key, value in analysis["comparisons"]["S04"].items() if not isinstance(value, pd.Series)})


if __name__ == "__main__":
    main()
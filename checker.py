"""Conservative, interval-based quality checks for Ridgeline-format weather packs."""

import argparse
import csv
import math
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pynmea2
from pvlib.solarposition import get_solarposition
from pvlib.atmosphere import alt2pres


TIME_FORMAT = "%Y-%m-%d %H:%M"
CHANNELS = (
    "temp_c", "rh_pct", "pressure_hpa", "wind_kmh", "wind_dir_deg", "rain_mm", "ghi_wm2"
)
FLAG_COLUMNS = ("station_id", "channel", "start_utc", "end_utc", "issue", "action", "note")


@dataclass(frozen=True)
class Flag:
    station_id: str
    channel: str
    start_utc: str
    end_utc: str
    issue: str
    action: str
    note: str


def true_runs(times, mask, interval_minutes=10):
    start = None
    step = timedelta(minutes=interval_minutes)
    for position in range(len(mask) + 1):
        active = position < len(mask) and bool(mask[position])
        gap = position > 0 and position < len(mask) and times[position] - times[position - 1] != step
        if start is not None and (not active or gap):
            yield start, position
            start = None
        if active and start is None:
            start = position


def constant_runs(times, values, interval_minutes=10, minimum_hours=48):
    start = 0
    step = timedelta(minutes=interval_minutes)
    for stop in range(1, len(values) + 1):
        continues = (
            stop < len(values)
            and math.isfinite(values[stop])
            and values[stop] == values[stop - 1]
            and times[stop] - times[stop - 1] == step
        )
        if continues:
            continue
        if math.isfinite(values[start]) and (times[stop - 1] - times[start] + step).total_seconds() >= minimum_hours * 3600:
            yield start, stop
        start = stop


def humidity_flags(station_id, times, humidity, temperature, sunlight, interval_minutes=10):
    flags = []
    for start, stop in true_runs(times, [value >= 99 for value in humidity], interval_minutes):
        temperatures = [value for value in temperature[start:stop] if math.isfinite(value)]
        bright_count = sum(value >= 500 for value in sunlight[start:stop])
        impossible = sum(value > 100 for value in humidity[start:stop])
        if (stop - start) * interval_minutes < 1440 or impossible < 0.05 * (stop - start):
            continue
        if not temperatures or max(temperatures) - min(temperatures) < 8 or bright_count < 12:
            continue
        flags.append(Flag(
            station_id, "rh_pct", times[start].strftime(TIME_FORMAT),
            times[stop - 1].strftime(TIME_FORMAT), "humidity saturation fault", "exclude",
            f"RH stays at {min(humidity[start:stop]):g}-{max(humidity[start:stop]):g}% for {stop - start} records "
            f"including {impossible} above 100% despite bright periods and a {max(temperatures) - min(temperatures):.1f} C temperature range; do not clip to 100%.",
        ))
    for start, stop in constant_runs(times, humidity, interval_minutes):
        temperatures = [value for value in temperature[start:stop] if math.isfinite(value)]
        bright_count = sum(value >= 500 for value in sunlight[start:stop])
        if not temperatures or max(temperatures) - min(temperatures) < 8 or bright_count < 12:
            continue
        flags.append(Flag(
            station_id, "rh_pct", times[start].strftime(TIME_FORMAT),
            times[stop - 1].strftime(TIME_FORMAT), "humidity flatline", "exclude",
            f"RH is exactly {humidity[start]:g}% for {stop - start} consecutive records while temperature spans "
            f"{max(temperatures) - min(temperatures):.1f} C and {bright_count} readings have sunlight >=500 W/m2; do not impute.",
        ))
    return flags


def write_flags(flags, destination):
    with Path(destination).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FLAG_COLUMNS)
        writer.writeheader()
        for flag in sorted(set(flags), key=lambda item: (item.station_id, item.start_utc, item.channel, item.issue)):
            writer.writerow(asdict(flag))


def interval_flags(station_id, channel, times, mask, interval_minutes, issue, action, note):
    return [Flag(station_id, channel, times[start].strftime(TIME_FORMAT), times[stop - 1].strftime(TIME_FORMAT),
                 issue, action, note(start, stop) if callable(note) else note)
            for start, stop in true_runs(times, mask, interval_minutes)]


def read_gps(path):
    records = []
    fixes = []
    errors = 0
    if not path.exists():
        return pd.DataFrame(), pd.DataFrame(), {"missing_file": True}
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            prefix, separator, sentence = line.strip().partition(",")
            try:
                logger = pd.Timestamp(prefix)
                message = pynmea2.parse(sentence, check=True)
                if message.sentence_type == "RMC":
                    valid = message.status == "A"
                    utc = pd.Timestamp(datetime.combine(message.datestamp, message.timestamp.replace(tzinfo=None)))
                    valid = valid and -90 <= message.latitude <= 90 and -180 <= message.longitude <= 180
                    records.append({"logger": logger, "utc": utc, "valid": valid,
                                    "lat": message.latitude if valid else math.nan,
                                    "lon": message.longitude if valid else math.nan,
                                    "offset_s": (logger - utc).total_seconds() if valid else math.nan,
                                    "source_line": line_number})
                elif message.sentence_type == "GGA":
                    if message.gps_qual > 0 and float(message.horizontal_dil or 99) <= 5:
                        fixes.append({"logger": logger, "altitude": float(message.altitude),
                                      "lat": message.latitude, "lon": message.longitude})
            except (ValueError, TypeError, AttributeError, pynmea2.ParseError):
                errors += 1
                if separator and sentence.startswith(("$GPRMC", "$GNRMC")):
                    try:
                        records.append({"logger": pd.Timestamp(prefix), "utc": pd.NaT, "valid": False,
                                        "lat": math.nan, "lon": math.nan, "offset_s": math.nan,
                                        "source_line": line_number})
                    except ValueError:
                        pass
    return pd.DataFrame(records), pd.DataFrame(fixes), {"invalid_sentences": errors, "missing_file": False}


def repair_clock(station_id, raw, gps, interval_minutes):
    corrected = raw.copy()
    flags = []
    if gps.empty or not gps.valid.any():
        return corrected, flags, {"clock": "unverified"}
    valid = gps.loc[gps.valid].copy()
    valid["offset_min"] = (valid.offset_s / 60).round().astype(int)
    groups = valid.offset_min.ne(valid.offset_min.shift()).cumsum()
    blocks = [group for _, group in valid.groupby(groups, sort=False)]
    stable = all(len(block) >= 3 and (block.offset_s - block.offset_min * 60).abs().max() <= 3 for block in blocks)
    if not stable:
        if valid.offset_s.abs().quantile(0.95) > 30:
            flags.append(Flag(station_id, "all", raw.timestamp_utc.min().strftime(TIME_FORMAT),
                              raw.timestamp_utc.max().strftime(TIME_FORMAT), "unresolved clock error", "exclude",
                              "Valid GPS indicates a non-constant clock error; timestamps remain logger-labelled and require manual alignment before use."))
        return corrected, flags, {"clock": "unresolved" if flags else "within 30 seconds"}
    boundaries = [0]
    offsets = [int(block.offset_min.iloc[0]) for block in blocks]
    step = pd.Timedelta(minutes=interval_minutes)
    differences = raw.timestamp_utc.diff().dt.total_seconds().to_numpy()
    for position in range(1, len(blocks)):
        jump = (offsets[position] - offsets[position - 1]) * 60
        candidates = np.flatnonzero(np.abs(differences - step.total_seconds() - jump) <= 3)
        previous_utc = blocks[position - 1].utc.iloc[-1]
        next_utc = blocks[position].utc.iloc[0]
        candidates = [int(candidate) for candidate in candidates
                      if candidate > boundaries[-1]
                      and previous_utc < raw.timestamp_utc.iloc[candidate] - pd.Timedelta(minutes=offsets[position]) <= next_utc]
        if len(candidates) != 1:
            flags.append(Flag(station_id, "all", raw.timestamp_utc.min().strftime(TIME_FORMAT),
                              raw.timestamp_utc.max().strftime(TIME_FORMAT), "unresolved clock boundary", "exclude",
                              "GPS shows a clock offset change but file order does not uniquely locate it; preserve both repeated timestamps and align manually."))
            return raw.copy(), flags, {"clock": "unresolved"}
        boundaries.append(candidates[0])
    boundaries.append(len(raw))
    for position, offset in enumerate(offsets):
        start, stop = boundaries[position:position + 2]
        if offset == 0:
            continue
        corrected.loc[start:stop - 1, "timestamp_utc"] = raw.timestamp_utc.iloc[start:stop] - pd.Timedelta(minutes=offset)
        block = blocks[position]
        flags.append(Flag(
            station_id, "all", corrected.timestamp_utc.iloc[start].strftime(TIME_FORMAT),
            corrected.timestamp_utc.iloc[stop - 1].strftime(TIME_FORMAT), "logger clock offset", "correct",
            f"{len(block)} valid RMC fixes put logger minus UTC at {offset:+d} min (<=3 s jitter); "
            f"add {-offset:+d} min to original CSV lines {start + 2}-{stop + 1} only, before deduplication; flag bounds are corrected UTC.",
        ))
    if not corrected.timestamp_utc.is_monotonic_increasing and any(offsets):
        return raw.copy(), [Flag(station_id, "all", raw.timestamp_utc.min().strftime(TIME_FORMAT),
                                raw.timestamp_utc.max().strftime(TIME_FORMAT), "unresolved clock ordering", "exclude",
                                "Proposed GPS correction does not restore file ordering; retain source records and resolve manually.")], {"clock": "unresolved"}
    return corrected, flags, {"clock": "corrected" if any(offsets) else "UTC verified", "valid_rmc": len(valid)}


def normalize_records(station_id, raw, gps, interval_minutes):
    repaired, flags, evidence = repair_clock(station_id, raw, gps, interval_minutes)
    exact = repaired.duplicated(subset=["timestamp_utc", *CHANNELS], keep="first")
    duplicate_times = pd.DatetimeIndex(repaired.loc[exact, "timestamp_utc"].unique()).sort_values()
    flags.extend(interval_flags(
        station_id, "all", duplicate_times, np.ones(len(duplicate_times), dtype=bool), interval_minutes,
        "identical replay", "correct",
        lambda start, stop: f"All seven measurements and timestamps match at {stop - start} repeated times; keep the first copy of each complete row and drop only byte-equivalent numeric replays.",
    ))
    repaired = repaired.loc[~exact]
    conflict = repaired.duplicated("timestamp_utc", keep=False)
    conflict_times = pd.DatetimeIndex(repaired.loc[conflict, "timestamp_utc"].unique()).sort_values()
    flags.extend(interval_flags(station_id, "all", conflict_times, np.ones(len(conflict_times), dtype=bool), interval_minutes,
                                "conflicting duplicate", "exclude",
                                "Different measurements share a timestamp after clock checks; exclude all copies at these times rather than guessing which is right."))
    frame = repaired.drop_duplicates("timestamp_utc", keep="first").set_index("timestamp_utc").sort_index()
    evidence.update({"raw_rows": len(raw), "exact_replays": int(exact.sum()), "conflicting_times": len(conflict_times)})
    return frame, flags, evidence


def distance_km(latitude, longitude, other_latitude, other_longitude):
    latitude, longitude, other_latitude, other_longitude = np.radians([latitude, longitude, other_latitude, other_longitude])
    haversine = np.sin((latitude - other_latitude) / 2) ** 2 + np.cos(latitude) * np.cos(other_latitude) * np.sin((longitude - other_longitude) / 2) ** 2
    return float(6371 * 2 * np.arcsin(np.sqrt(np.clip(haversine, 0, 1))))


def metadata_flags(station_id, metadata, frame, gps, fixes, gps_evidence):
    flags = []
    start, end = frame.index.min().strftime(TIME_FORMAT), frame.index.max().strftime(TIME_FORMAT)
    if gps.empty or not gps.valid.any():
        flags.append(Flag(station_id, "metadata", start, end, "GPS unavailable", "exclude",
                          "No checksum-valid active RMC fixes are available; location and clock lack GPS verification, which alone does not invalidate the weather measurements."))
        return flags
    valid = gps.loc[gps.valid]
    if len(valid) >= 24:
        latitude, longitude = valid.lat.median(), valid.lon.median()
        distance = distance_km(metadata.lat, metadata.lon, latitude, longitude)
        spread = max(valid.lat.quantile(0.95) - valid.lat.quantile(0.05), valid.lon.quantile(0.95) - valid.lon.quantile(0.05))
        if distance > 1 and spread < 0.002:
            flags.append(Flag(station_id, "metadata", start, end, "position disagreement", "exclude",
                              f"{len(valid)} active checksum-valid GPS fixes cluster at {latitude:.5f}, {longitude:.5f}, {distance:.1f} km from the install sheet; withhold location-dependent use until surveyed, not the weather series itself."))
    if len(fixes) >= 12 and abs(fixes.altitude.median() - metadata.elevation_m) > 100:
        flags.append(Flag(station_id, "metadata", start, end, "elevation disagreement", "exclude",
                          f"Good-quality GGA median elevation is {fixes.altitude.median():.0f} m versus install-sheet {metadata.elevation_m:g} m; check height datum and site identity before altitude-based products."))
    hours = gps.assign(hour=gps.logger.dt.floor("h")).groupby("hour").valid.any()
    for beginning, stop in true_runs(hours.index, (~hours).to_numpy(), 60):
        if stop - beginning >= 3:
            flags.append(Flag(station_id, "metadata", hours.index[beginning].strftime(TIME_FORMAT),
                              hours.index[stop - 1].strftime(TIME_FORMAT), "GPS integrity outage", "exclude",
                              f"{stop - beginning} successive hourly RMC observations fail checksum or active-fix validation; ignore those GPS sentences, not the weather rows by default."))
    return flags


def basic_flags(station_id, metadata, frame):
    flags = []
    times = frame.index
    interval = int(metadata.logger_interval_min)
    flags.extend(humidity_flags(station_id, times, frame.rh_pct.to_numpy(), frame.temp_c.to_numpy(), frame.ghi_wm2.to_numpy(), interval))
    limits = {"temp_c": (-90, 60), "rh_pct": (0, 100), "pressure_hpa": (300, 1100), "wind_kmh": (0, 250),
              "wind_dir_deg": (0, 360), "rain_mm": (0, 300 * interval / 60), "ghi_wm2": (-10, 1600)}
    for channel, (lower, upper) in limits.items():
        values = frame[channel].to_numpy()
        invalid = ~np.isfinite(values)
        flags.extend(interval_flags(station_id, channel, times, invalid, interval, "missing or nonnumeric value", "exclude",
                                    "The value is missing, nonnumeric or non-finite; preserve the gap rather than replacing it with zero."))
        outside = np.isfinite(values) & ((values < lower) | (values > upper))
        for flag in flags:
            if flag.channel == channel and flag.action == "exclude":
                outside &= ~((times >= flag.start_utc) & (times <= flag.end_utc))
        flags.extend(interval_flags(station_id, channel, times, outside, interval, "outside physical bounds", "exclude",
                                    lambda start, stop: f"Observed {np.nanmin(values[start:stop]):g} to {np.nanmax(values[start:stop]):g}, outside the conservative {lower:g} to {upper:g} screening range; do not clip."))
    temperature = frame.temp_c
    before, after = temperature.shift(), temperature.shift(-1)
    spikes = ((temperature - before).abs() > 8) & ((temperature - after).abs() > 8) & ((before - after).abs() < 3)
    steps = frame.index.to_series().diff().dt.total_seconds()
    spikes &= steps.eq(interval * 60) & steps.shift(-1).eq(interval * 60)
    spikes &= temperature.between(-90, 60)
    flags.extend(interval_flags(station_id, "temp_c", times, spikes.to_numpy(), interval, "isolated temperature spike", "exclude",
                                "Temperature departs by more than 8 C from both adjacent readings, which agree within 3 C; this single-record reversal is not sustained weather."))
    for channel, hours, evidence_channel, minimum_range in (("temp_c", 12, "ghi_wm2", 200), ("pressure_hpa", 24, "temp_c", 8)):
        for start, stop in constant_runs(times, frame[channel].to_numpy(), interval, hours):
            evidence = frame[evidence_channel].iloc[start:stop]
            if evidence.max() - evidence.min() >= minimum_range:
                flags.append(Flag(station_id, channel, times[start].strftime(TIME_FORMAT), times[stop - 1].strftime(TIME_FORMAT),
                                  "sensor flatline", "exclude", f"Exactly {frame[channel].iloc[start]:g} for {stop - start} consecutive records while {evidence_channel} varies by {evidence.max() - evidence.min():.1f}; retain other channels."))
    solar = get_solarposition(times.tz_localize("UTC") - pd.Timedelta(minutes=interval / 2), metadata.lat, metadata.lon,
                             altitude=metadata.elevation_m)
    dark_sun = (solar.elevation.to_numpy() < -6) & (frame.ghi_wm2.to_numpy() > 50)
    for start, stop in true_runs(times, dark_sun, interval):
        if (stop - start) * interval >= 60:
            flags.append(Flag(station_id, "ghi_wm2", times[start].strftime(TIME_FORMAT), times[stop - 1].strftime(TIME_FORMAT),
                              "sunlight in astronomical darkness", "exclude",
                              "Sunlight exceeds 50 W/m2 for at least an hour with the Sun more than 6 degrees below the horizon after clock checks; investigate timing or sensor offset."))
    return flags


def masked_frame(station_id, frame, flags):
    result = frame.copy()
    for flag in flags:
        if flag.station_id != station_id or flag.action != "exclude" or flag.channel == "metadata":
            continue
        mask = (result.index >= flag.start_utc) & (result.index <= flag.end_utc)
        selected = list(CHANNELS) if flag.channel == "all" else [flag.channel]
        result.loc[mask, selected] = np.nan
    return result


def read_maintenance(folder):
    path = folder / "maintenance_log.md"
    events = []
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            match = re.match(r"^(\d{4}-\d{2}-\d{2})\s+(\S+)\s+(.+)$", line)
            if match:
                events.append((pd.Timestamp(match[1]), match[2], match[3]))
    return events


def select_peers(station_id, stations):
    station = stations.loc[station_id]
    distances = {other_id: distance_km(station.lat, station.lon, other.lat, other.lon)
                 for other_id, other in stations.iterrows()
                 if other_id != station_id and abs(other.elevation_m - station.elevation_m) < 600}
    return [other_id for other_id in sorted(distances, key=distances.get) if distances[other_id] <= 120][:4]


def peer_table(frames, peers, channel, index):
    return pd.DataFrame({peer: frames[peer][channel].reindex(index) for peer in peers}, index=index)


def quorum_median(table, minimum=3):
    return table.median(axis=1).where(table.notna().sum(axis=1) >= minimum)


def pressure_step_flags(station_id, frame, peers, interval):
    if frame.empty or peers.shape[1] < 3:
        return []
    first_week = peers.loc[:peers.index.min() + pd.Timedelta(days=7)]
    reference = quorum_median(peers - first_week.median())
    residual = frame.pressure_hpa - reference
    local_change = frame.pressure_hpa.diff()
    peer_change = quorum_median(peers.diff())
    candidates = frame.index[(local_change.abs() >= 3) & ((local_change - peer_change).abs() >= 3)]
    accepted = []
    for stamp in candidates:
        before = residual.loc[stamp - pd.Timedelta(days=3):stamp - pd.Timedelta(minutes=interval)].dropna()
        after = residual.loc[stamp:stamp + pd.Timedelta(days=3)].dropna()
        if min(len(before), len(after)) * interval < 24 * 60:
            continue
        shift = after.median() - before.median()
        spread = max(after.quantile(0.75) - after.quantile(0.25), before.quantile(0.75) - before.quantile(0.25))
        if abs(shift) >= 4 and abs(shift) >= 2 * max(spread, 0.5):
            accepted.append((stamp, float(before.median()), float(after.median()), float(shift)))
    if not accepted:
        return []
    flags = []
    baseline = accepted[0][1]
    active = None
    for stamp, before, after, shift in accepted + [(frame.index[-1] + pd.Timedelta(minutes=interval), baseline, baseline, 0)]:
        recovered = abs(after - baseline) < 1.5
        if active is not None and recovered:
            start, change = active
            flags.append(Flag(station_id, "pressure_hpa", start.strftime(TIME_FORMAT),
                              (stamp - pd.Timedelta(minutes=interval)).strftime(TIME_FORMAT), "pressure baseline step", "exclude",
                              f"An abrupt local step persists as a {change:+.1f} hPa median shift relative to {', '.join(peers.columns)} over three-day windows; withhold this calibration regime until checked against a reference barometer."))
            active = None
        elif active is None and not recovered:
            active = (stamp, shift)
    return flags


def wind_scale_flags(station_id, frame, peers, interval, events):
    if frame.empty or peers.shape[1] < 3:
        return [], {}
    reference = quorum_median(peers)
    ratio = (frame.wind_kmh / reference).where(reference >= 5)
    daily = ratio.resample("D").median().where(ratio.resample("D").count() * interval >= 240)
    candidates = []
    for day in daily.index:
        before = daily.loc[day - pd.Timedelta(days=7):day - pd.Timedelta(days=1)].dropna()
        after = daily.loc[day:day + pd.Timedelta(days=6)].dropna()
        if len(before) < 5 or len(after) < 5 or before.median() <= 0 or after.median() <= 0:
            continue
        factor = after.median() / before.median()
        consistent = (after < before.median() / 1.8).all() if factor < 1 else (after > before.median() * 1.8).all()
        if consistent and (factor < 0.5 or factor > 2):
            candidates.append((day, float(before.median()), float(after.median()), float(factor)))
    if not candidates:
        return [], {"daily_ratio": daily}
    day, before, after, factor = candidates[0]
    matches = [(date, text) for date, station, text in events if station == station_id
               and abs((date - day).days) <= 2 and re.search(r"anemometer|wind", text, re.I)
               and re.search(r"fitt|swap|replac|brand|calibr", text, re.I)]
    start = max(frame.index.min(), min(day, matches[0][0])) if matches else day
    followup = daily.loc[day:]
    normal = followup.between(before / 1.5, before * 1.5)
    end = frame.index[-1]
    for beginning, stop in true_runs(normal.index, normal.to_numpy(), 1440):
        if stop - beginning >= 3:
            end = normal.index[beginning] - pd.Timedelta(minutes=interval)
            break
    context = f" near the {matches[0][0]:%Y-%m-%d} replacement note" if matches else ""
    flag = Flag(station_id, "wind_kmh", start.strftime(TIME_FORMAT), end.strftime(TIME_FORMAT), "wind scale change", "exclude",
                f"Daily speed/peer median changes from {before:.2f} to {after:.2f} ({factor:.2f}x), sustained at least five days{context}; exclude the whole change day onward and verify units/pulse factor rather than guessing a multiplier.")
    return [flag], {"daily_ratio": daily, "ratio_before": before, "ratio_after": after, "change_day": start}


def rain_timing_flags(station_id, frame, peers, interval, events):
    if frame.empty or peers.shape[1] < 3:
        return [], {}
    reference = quorum_median(peers)
    burst = (frame.rain_mm >= 30 * interval / 60) & (frame.rh_pct < 60) & (frame.ghi_wm2 > 300) & (reference <= 0.2)
    flags, details = [], {}
    for start, stop in true_runs(frame.index, burst.to_numpy(), interval):
        if (stop - start) * interval < 20:
            continue
        zero_start = start
        while zero_start > 0 and frame.rain_mm.iloc[zero_start - 1] == 0:
            if frame.index[zero_start] - frame.index[zero_start - 1] != pd.Timedelta(minutes=interval):
                break
            zero_start -= 1
        if (start - zero_start) * interval < 72 * 60:
            continue
        before = peers.iloc[zero_start:start]
        daily = before.resample("D").sum(min_count=1).where(before.resample("D").count() * interval >= 18 * 60)
        wet_days = quorum_median(daily)
        wet_days = wet_days[wet_days >= 2]
        matched = [text for date, station, text in events if station == station_id
                   and abs((date - frame.index[start].normalize()).days) <= 2
                   and re.search(r"gauge|funnel", text, re.I) and re.search(r"clean|clear|block|leav|nest", text, re.I)]
        if len(wet_days) < (2 if matched else 3):
            continue
        total = frame.rain_mm.iloc[start:stop].sum()
        context = " with a matching gauge-clearing note" if matched else ""
        flags.append(Flag(station_id, "rain_mm", frame.index[zero_start].strftime(TIME_FORMAT), frame.index[stop - 1].strftime(TIME_FORMAT),
                          "blocked gauge and release", "exclude",
                          f"Zero rain spans {len(wet_days)} peer-wet days, then {total:.1f} mm arrives in {(stop - start) * interval} min in dry sunny conditions{context}; conservatively exclude the preceding zero run and release, since blockage onset and retained water are unknown."))
        details = {"release_start": frame.index[start], "release_end": frame.index[stop - 1], "release_mm": float(total),
                   "peer_wet_days": len(wet_days), "uncertain_start": frame.index[zero_start]}
    return flags, details


def solar_heating_flags(station_id, frame, adjusted_peers, interval, events):
    if frame.empty or adjusted_peers.shape[1] < 3:
        return [], {}
    residual = frame.temp_c - quorum_median(adjusted_peers)
    bright = (frame.ghi_wm2 >= 400) & (frame.wind_kmh <= 15)
    dark = frame.ghi_wm2 < 5
    day = residual.where(bright).resample("D").median().where(residual.where(bright).resample("D").count() * interval >= 60)
    night = residual.where(dark).resample("D").median().where(residual.where(dark).resample("D").count() * interval >= 180)
    details = {"day_excess": day, "night_excess": night}
    for date, station, text in events:
        if station != station_id or not re.search(r"shield|paint|fence|exposure|siting", text, re.I):
            continue
        before = day.loc[date - pd.Timedelta(days=14):date - pd.Timedelta(days=1)].dropna()
        after = day.loc[date:].dropna()
        recent = after.loc[after.index.max() - pd.Timedelta(days=6):] if len(after) else after
        before_night = night.reindex(before.index).dropna()
        recent_night = night.reindex(recent.index).dropna()
        if min(len(before), len(recent), len(before_night), len(recent_night)) < 5:
            continue
        growth = recent.median() - before.median()
        night_change = recent_night.median() - before_night.median()
        trend = after.corr(pd.Series(np.arange(len(after)), index=after.index), method="spearman") if after.nunique() > 1 else 0.0
        immediate = after.iloc[:7].median() - before.median()
        if growth < 2 or growth - night_change < 2 or abs(night_change) > 1.5 or (trend < 0.6 and immediate < 2):
            continue
        mask = (frame.index >= date) & (frame.ghi_wm2.to_numpy() >= 200) & frame.temp_c.notna().to_numpy()
        note = (f"Sunny, low-wind temperature excess vs peers grows {growth:.1f} C after the {date:%Y-%m-%d} exposure note "
                f"while the dark-period change is {night_change:+.1f} C; suspected heating bias, not proven calibration, so exclude bright-period readings (GHI >=200) without a fixed correction.")
        flags = interval_flags(station_id, "temp_c", frame.index, mask, interval, "suspected solar heating", "exclude", note)
        details.update({"day_growth_c": float(growth), "night_change_c": float(night_change), "exposure_day": date,
                        "trend_spearman": float(trend)})
        return flags, details
    return [], details


def contextual_flags(stations, frames, flags, events):
    new_flags, comparisons = [], {}
    clean = {station_id: masked_frame(station_id, frame, flags) for station_id, frame in frames.items()}
    for station_id, metadata in stations.iterrows():
        frame = clean[station_id]
        if frame.empty:
            continue
        interval = int(metadata.logger_interval_min)
        peers = select_peers(station_id, stations)
        comparisons[station_id] = {"peers": peers}
        if metadata.elevation_m >= 1500 and frame.pressure_hpa.median() < 800:
            standard_pressure = alt2pres(metadata.elevation_m) / 100
            if abs(frame.pressure_hpa.median() - standard_pressure) < 40:
                new_flags.append(Flag(station_id, "pressure_hpa", frame.index[0].strftime(TIME_FORMAT), frame.index[-1].strftime(TIME_FORMAT),
                                      "low pressure at altitude", "keep",
                                      f"Median {frame.pressure_hpa.median():.1f} hPa is consistent with {metadata.elevation_m:g} m elevation (standard atmosphere {standard_pressure:.0f} hPa); this is station pressure, not a sea-level sensor fault."))
        if len(peers) < 3:
            continue
        pressure = peer_table(clean, peers, "pressure_hpa", frame.index)
        new_flags.extend(pressure_step_flags(station_id, frame, pressure, interval))
        wind = peer_table(clean, peers, "wind_kmh", frame.index)
        wind_flags, wind_evidence = wind_scale_flags(station_id, frame, wind, interval, events)
        new_flags.extend(wind_flags)
        comparisons[station_id].update(wind_evidence)
        rain = peer_table(clean, peers, "rain_mm", frame.index)
        rain_flags, rain_evidence = rain_timing_flags(station_id, frame, rain, interval, events)
        new_flags.extend(rain_flags)
        comparisons[station_id].update(rain_evidence)
        temperature = peer_table(clean, peers, "temp_c", frame.index)
        for peer in peers:
            temperature[peer] += 0.0065 * (stations.loc[peer, "elevation_m"] - metadata.elevation_m)
        heating_flags, heating_evidence = solar_heating_flags(station_id, frame, temperature, interval, events)
        new_flags.extend(heating_flags)
        comparisons[station_id].update(heating_evidence)
    return new_flags, comparisons


def analyze_pack(folder):
    folder = Path(folder)
    flags = []
    frames, evidence = {}, {}
    stations = pd.read_csv(folder / "stations.csv", dtype={"station_id": str}).set_index("station_id")
    if stations.empty or not stations.index.is_unique:
        raise ValueError("stations.csv must contain unique station IDs")
    for station_id, metadata in stations.iterrows():
        if not re.fullmatch(r"[A-Za-z0-9_-]+", station_id):
            raise ValueError(f"Unsafe station ID: {station_id}")
        interval = int(metadata.logger_interval_min)
        if interval <= 0 or interval != metadata.logger_interval_min:
            raise ValueError(f"{station_id}: logger_interval_min must be a positive integer")
        if not (-90 <= metadata.lat <= 90 and -180 <= metadata.lon <= 180 and math.isfinite(metadata.elevation_m)):
            raise ValueError(f"{station_id}: invalid installation coordinates or elevation")
        raw = pd.read_csv(folder / "data" / f"{station_id}.csv")
        raw["timestamp_utc"] = pd.to_datetime(raw.timestamp_utc, format=TIME_FORMAT, errors="raise")
        if raw.timestamp_utc.isna().any():
            raise ValueError(f"{station_id}: missing timestamp cannot be represented in flags.csv")
        for channel in CHANNELS:
            raw[channel] = pd.to_numeric(raw[channel], errors="coerce") if channel in raw else np.nan
        raw["source_row"] = np.arange(len(raw)) + 2
        gps, fixes, gps_evidence = read_gps(folder / "gps" / f"{station_id}.nmea")
        if raw.empty:
            frames[station_id] = raw.set_index("timestamp_utc")
            evidence[station_id] = {"raw_rows": 0, **gps_evidence}
            continue
        frame, structural, details = normalize_records(station_id, raw, gps, interval)
        frames[station_id] = frame
        evidence[station_id] = {**details, **gps_evidence}
        flags.extend(structural)
        flags.extend(metadata_flags(station_id, metadata, frame, gps, fixes, gps_evidence))
        flags.extend(basic_flags(station_id, metadata, frame))
    populated = [frame for frame in frames.values() if not frame.empty]
    if not populated:
        raise ValueError("No dated observations in this pack")
    start = pd.Series([frame.index.min() for frame in populated]).median()
    end = pd.Series([frame.index.max() for frame in populated]).median()
    for station_id, frame in frames.items():
        interval = int(stations.loc[station_id, "logger_interval_min"])
        installed = pd.Timestamp(stations.loc[station_id, "installed"])
        expected_start = max(start, installed).ceil(f"{interval}min")
        expected = pd.date_range(expected_start, end, freq=f"{interval}min")
        missing = ~expected.isin(frame.index)
        flags.extend(interval_flags(station_id, "all", expected, missing, interval, "missing records", "exclude",
                                    lambda beginning, stop: f"{stop - beginning} expected {interval}-minute records are absent between the network's median start/end dates; leave missing, never zero-fill."))
        evidence[station_id]["expected_records"] = len(expected)
        evidence[station_id]["missing_records"] = int(missing.sum())
    events = read_maintenance(folder)
    contextual, comparisons = contextual_flags(stations, frames, flags, events)
    flags.extend(contextual)
    return {"stations": stations, "frames": frames, "flags": flags, "evidence": evidence,
            "comparisons": comparisons, "events": events, "start": start, "end": end}


def check_pack(folder):
    return analyze_pack(folder)["flags"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path, help="Folder containing stations.csv, data/, gps/ and maintenance_log.md")
    args = parser.parse_args()
    try:
        flags = check_pack(args.pack)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"Cannot check pack: {error}\n")
    write_flags(flags, Path.cwd() / "flags.csv")
    print(f"Wrote {len(flags)} flags to {Path.cwd() / 'flags.csv'}")


if __name__ == "__main__":
    main()
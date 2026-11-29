import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pynmea2

from ai_logs.export_chat import read_journal, visible_export
from checker import (
    CHANNELS, FLAG_COLUMNS, constant_runs, humidity_flags, normalize_records, pressure_step_flags,
    rain_timing_flags, read_gps, repair_clock, solar_heating_flags, wind_scale_flags,
)


class HumidityTests(unittest.TestCase):
    def setUp(self):
        self.times = [datetime(2025, 1, 1) + timedelta(minutes=10 * index) for index in range(432)]

    def test_multi_day_flatline_with_changing_weather(self):
        flags = humidity_flags("X19", self.times, [100.0] * 432, [0.0, 15.0] * 216, [0.0, 700.0] * 216)
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].station_id, "X19")
        self.assertEqual(flags[0].start_utc, "2025-01-01 00:00")
        self.assertEqual(flags[0].end_utc, "2025-01-03 23:50")

    def test_short_saturation_is_not_a_sensor_fault(self):
        flags = humidity_flags("X19", self.times[:72], [100.0] * 72, [0.0, 15.0] * 36, [0.0, 700.0] * 36)
        self.assertEqual(flags, [])

    def test_missing_period_breaks_flatline(self):
        times = self.times[:216] + [time + timedelta(hours=1) for time in self.times[216:]]
        self.assertEqual(list(constant_runs(times, [100.0] * 432)), [])

    def test_no_sunlight_evidence_does_not_reject_fog(self):
        self.assertEqual(humidity_flags("X19", self.times, [100.0] * 432, [0.0, 15.0] * 216, [0.0] * 432), [])

    def test_jittering_values_above_saturation_are_one_fault(self):
        flags = humidity_flags("X19", self.times, [99.0, 100.0, 102.0, 105.0] * 108, [0.0, 15.0] * 216, [0.0, 700.0] * 216)
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].issue, "humidity saturation fault")

    def test_variable_valid_humidity_is_not_rejected(self):
        flags = humidity_flags("X19", self.times, [99.0, 100.0] * 216, [0.0, 15.0] * 216, [0.0, 700.0] * 216)
        self.assertEqual(flags, [])

    def test_empty_input(self):
        self.assertEqual(list(constant_runs([], [])), [])


class RecordTests(unittest.TestCase):
    def make_records(self):
        times = pd.date_range("2025-01-01", periods=72, freq="10min")
        raw = pd.DataFrame({channel: np.arange(72, dtype=float) for channel in CHANNELS})
        raw["timestamp_utc"] = times
        raw["source_row"] = np.arange(72) + 2
        return raw, times

    def test_clock_reset_preserves_conflicting_logger_timestamps(self):
        raw, times = self.make_records()
        raw.loc[36:, "timestamp_utc"] -= pd.Timedelta(hours=6)
        utc = pd.date_range("2025-01-01", periods=12, freq="h")
        offsets = np.array([0] * 6 + [-21600] * 6)
        gps = pd.DataFrame({"utc": utc, "logger": utc + pd.to_timedelta(offsets, unit="s"), "offset_s": offsets, "valid": True})
        repaired, flags, evidence = normalize_records("NEW", raw, gps, 10)
        self.assertEqual(list(repaired.index), list(times))
        self.assertEqual(len(repaired), 72)
        self.assertEqual(evidence["conflicting_times"], 0)
        self.assertEqual(flags[0].start_utc, "2025-01-01 06:00")
        self.assertIn("add +360 min", flags[0].note)

    def test_only_identical_rows_are_replays(self):
        raw, times = self.make_records()
        raw = pd.concat([raw, raw.iloc[[10]]], ignore_index=True)
        frame, flags, evidence = normalize_records("NEW", raw, pd.DataFrame(), 10)
        self.assertEqual(len(frame), 72)
        self.assertEqual(evidence["exact_replays"], 1)
        self.assertEqual(flags[0].issue, "identical replay")

    def test_conflicting_duplicates_are_not_silently_accepted(self):
        raw, times = self.make_records()
        conflict = raw.iloc[[10]].copy()
        conflict["temp_c"] = -25
        raw = pd.concat([raw, conflict], ignore_index=True)
        frame, flags, evidence = normalize_records("NEW", raw, pd.DataFrame(), 10)
        self.assertEqual(evidence["conflicting_times"], 1)
        self.assertEqual(flags[0].action, "exclude")
        self.assertEqual(flags[0].issue, "conflicting duplicate")

    def test_variable_clock_error_is_not_rounded_into_a_correction(self):
        raw, times = self.make_records()
        gps = pd.DataFrame({"utc": times[:12], "logger": times[:12], "offset_s": np.arange(12) * 17, "valid": True})
        frame, flags, evidence = repair_clock("NEW", raw, gps, 10)
        self.assertEqual(evidence["clock"], "unresolved")
        self.assertEqual(flags[0].action, "exclude")
        self.assertEqual(list(frame.timestamp_utc), list(times))


class PeerTests(unittest.TestCase):
    def setUp(self):
        self.times = pd.date_range("2025-02-01", periods=144 * 21, freq="10min")
        weather = np.sin(np.arange(len(self.times)) / 200) * 3
        self.frame = pd.DataFrame({"pressure_hpa": 820 + weather, "wind_kmh": 10.0}, index=self.times)
        self.pressure = pd.DataFrame({"A": 850 + weather, "B": 800 + weather, "C": 900 + weather, "D": 870 + weather}, index=self.times)
        self.wind = pd.DataFrame({"A": 10.0, "B": 10.0, "C": 10.0}, index=self.times)

    def test_persistent_local_pressure_step(self):
        self.frame.loc[self.times[144 * 7]:, "pressure_hpa"] += 6.5
        flags = pressure_step_flags("NEW", self.frame, self.pressure, 10)
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].start_utc, "2025-02-08 00:00")
        self.assertIn("+6.5 hPa", flags[0].note)

    def test_losing_high_altitude_peer_does_not_create_a_step(self):
        self.pressure.loc[self.times[144 * 7]:self.times[144 * 9], "C"] = np.nan
        self.assertEqual(pressure_step_flags("NEW", self.frame, self.pressure, 10), [])

    def test_regional_pressure_change_is_not_a_sensor_step(self):
        self.frame.loc[self.times[144 * 7]:, "pressure_hpa"] += 6.5
        self.pressure.loc[self.times[144 * 7]:] += 6.5
        self.assertEqual(pressure_step_flags("NEW", self.frame, self.pressure, 10), [])

    def test_return_to_original_pressure_baseline_ends_exclusion(self):
        self.frame.loc[self.times[144 * 5]:self.times[144 * 12 - 1], "pressure_hpa"] += 6.5
        flags = pressure_step_flags("NEW", self.frame, self.pressure, 10)
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].end_utc, "2025-02-12 23:50")

    def test_persistent_wind_scale_change(self):
        self.frame.loc[self.times[144 * 7]:, "wind_kmh"] /= 3.6
        flags, details = wind_scale_flags("NEW", self.frame, self.wind, 10, [])
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].action, "exclude")
        self.assertAlmostEqual(details["ratio_after"], 1 / 3.6)

    def test_one_calm_day_is_not_a_scale_change(self):
        self.frame.loc[self.times[144 * 7]:self.times[144 * 8 - 1], "wind_kmh"] /= 3.6
        flags, details = wind_scale_flags("NEW", self.frame, self.wind, 10, [])
        self.assertEqual(flags, [])


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.times = pd.date_range("2025-06-01", periods=144 * 28, freq="10min")
        daylight = (self.times.hour >= 8) & (self.times.hour < 17)
        self.frame = pd.DataFrame({"temp_c": 20.0, "rh_pct": 30.0, "wind_kmh": 5.0,
                                   "rain_mm": 0.0, "ghi_wm2": np.where(daylight, 600.0, 0.0)}, index=self.times)
        self.temperature = pd.DataFrame({"A": 20.0, "B": 20.0, "C": 20.0}, index=self.times)
        self.rain = pd.DataFrame({"A": 0.0, "B": 0.0, "C": 0.0}, index=self.times)

    def test_solar_heating_preserves_nighttime(self):
        age_days = (self.times - self.times[0]).total_seconds() / 86400
        growth = np.maximum(0, (age_days - 7) / 4)
        self.frame["temp_c"] += growth * (self.frame.ghi_wm2 > 0)
        events = [(pd.Timestamp("2025-06-08"), "NEW", "Painted fence and shield post")]
        flags, details = solar_heating_flags("NEW", self.frame, self.temperature, 10, events)
        self.assertGreater(len(flags), 0)
        for flag in flags:
            selected = self.frame.loc[flag.start_utc:flag.end_utc]
            self.assertTrue((selected.ghi_wm2 >= 200).all())
        self.assertAlmostEqual(details["night_change_c"], 0)

    def test_maintenance_note_alone_is_not_evidence_of_heating(self):
        events = [(pd.Timestamp("2025-06-08"), "NEW", "Painted fence and shield post")]
        flags, details = solar_heating_flags("NEW", self.frame, self.temperature, 10, events)
        self.assertEqual(flags, [])

    def test_blockage_and_delayed_release(self):
        self.frame.iloc[0, self.frame.columns.get_loc("rain_mm")] = 0.2
        for day in (3, 7):
            self.rain.iloc[144 * day:144 * day + 30] = 0.2
        burst = 144 * 10 + 12 * 6
        self.frame.iloc[burst:burst + 3, self.frame.columns.get_loc("rain_mm")] = 11.0
        events = [(pd.Timestamp("2025-06-11"), "NEW", "Cleared blocked gauge funnel")]
        flags, details = rain_timing_flags("NEW", self.frame, self.rain, 10, events)
        self.assertEqual(len(flags), 1)
        self.assertEqual(details["release_mm"], 33)
        self.assertEqual(flags[0].action, "exclude")

    def test_large_rain_alone_is_not_rejected(self):
        burst = 144 * 10 + 12 * 6
        self.frame.iloc[burst:burst + 3, self.frame.columns.get_loc("rain_mm")] = 11.0
        flags, details = rain_timing_flags("NEW", self.frame, self.rain, 10, [])
        self.assertEqual(flags, [])


class ContractTests(unittest.TestCase):
    def test_nmea_checksum_status_and_hemisphere(self):
        active = str(pynmea2.RMC("GP", "RMC", ["120000", "A", "4916.45", "S", "12311.12", "W", "0", "0", "010625", "", "", "A"]))
        invalid_fix = str(pynmea2.RMC("GP", "RMC", ["130000", "V", "", "", "", "", "", "", "010625", "", "", "N"]))
        corrupt = active[:-2] + ("FF" if active[-2:] != "FF" else "00")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "station.nmea"
            path.write_text(f"2025-06-01 12:00:00,{active}\n2025-06-01 13:00:00,{invalid_fix}\n2025-06-01 14:00:00,{corrupt}\n")
            gps, fixes, evidence = read_gps(path)
        self.assertEqual(int(gps.valid.sum()), 1)
        self.assertAlmostEqual(gps.iloc[0].lat, -49.2741666667)
        self.assertAlmostEqual(gps.iloc[0].lon, -123.1853333333)
        self.assertEqual(evidence["invalid_sentences"], 1)

    def make_pack(self, folder):
        (folder / "data").mkdir(parents=True)
        (folder / "gps").mkdir()
        station_ids = ["NORTH_A", "OTHER_B", "TEST_C", "CLOCK_D"]
        times = pd.date_range("2026-09-01", periods=144 * 14, freq="10min")
        metadata = []
        for station_id in station_ids:
            metadata.append({"station_id": station_id, "name": station_id, "lat": 40, "lon": -105,
                             "elevation_m": 1500, "installed": "2024-01-01", "logger_interval_min": 10})
            oscillation = np.sin(np.arange(len(times)) / 30)
            frame = pd.DataFrame({"timestamp_utc": times, "temp_c": 10 + oscillation * 5,
                                  "rh_pct": 60 - oscillation * 20, "pressure_hpa": 835 + oscillation * 2,
                                  "wind_kmh": 10 + oscillation * 2, "wind_dir_deg": 180, "rain_mm": 0.0, "ghi_wm2": 0.0})
            if station_id == "NORTH_A":
                frame.loc[144 * 7:, "pressure_hpa"] += 6.5
            if station_id == "OTHER_B":
                frame.loc[144 * 7:, "wind_kmh"] /= 3.6
            if station_id == "TEST_C":
                frame = frame.drop(index=range(144 * 3, 144 * 3 + 6))
                frame = pd.concat([frame, frame.iloc[[144 * 11]]], ignore_index=True)
            if station_id == "CLOCK_D":
                frame.loc[144 * 7:, "timestamp_utc"] -= pd.Timedelta(hours=6)
            frame.to_csv(folder / "data" / f"{station_id}.csv", index=False, date_format="%Y-%m-%d %H:%M")
            sentences = []
            for stamp in times[::6]:
                logger = stamp - pd.Timedelta(hours=6) if station_id == "CLOCK_D" and stamp >= times[144 * 7] else stamp
                message = pynmea2.RMC("GP", "RMC", [stamp.strftime("%H%M%S"), "A", "4000.000", "N", "10500.000", "W", "0", "0", stamp.strftime("%d%m%y"), "", "", "A"])
                sentences.append(f"{logger:%Y-%m-%d %H:%M:%S},{message}")
            (folder / "gps" / f"{station_id}.nmea").write_text("\n".join(sentences), encoding="ascii")
        pd.DataFrame(metadata).to_csv(folder / "stations.csv", index=False)
        (folder / "maintenance_log.md").write_text("No maintenance recorded.\n")
        return station_ids

    def test_unseen_ids_cli_cwd_source_integrity_and_determinism(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "pack with spaces"
            expected_ids = self.make_pack(folder)
            original = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.rglob("*") if path.is_file()}
            output = root / "results"
            output.mkdir()
            command = [sys.executable, str(Path(__file__).with_name("checker.py")), str(folder)]
            process = subprocess.run(command, cwd=output, capture_output=True, text=True, timeout=60)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertEqual(process.stderr, "")
            with (output / "flags.csv").open(newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(tuple(reader.fieldnames), FLAG_COLUMNS)
                flags = list(reader)
            issues = {(flag["station_id"], flag["issue"]) for flag in flags}
            for expected in (("NORTH_A", "pressure baseline step"), ("OTHER_B", "wind scale change"),
                             ("TEST_C", "identical replay"), ("TEST_C", "missing records"), ("CLOCK_D", "logger clock offset")):
                self.assertIn(expected, issues)
            self.assertTrue(all(flag["station_id"] in expected_ids for flag in flags))
            self.assertFalse(any(flag["issue"] == "conflicting duplicate" for flag in flags))
            self.assertFalse((folder / "flags.csv").exists())
            for path, digest in original.items():
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            first_output = (output / "flags.csv").read_bytes()
            repeat = subprocess.run(command, cwd=output, capture_output=True, text=True, timeout=60)
            self.assertEqual(repeat.returncode, 0, repeat.stderr)
            self.assertEqual((output / "flags.csv").read_bytes(), first_output)


class ChatExportTests(unittest.TestCase):
    def journal(self, records):
        return "\n".join(json.dumps(record) for record in records).encode("utf-8")

    def test_snapshot_set_and_append_preserve_saved_messages(self):
        original = {"sessionId": "test", "requests": [{"message": {"text": "Original prompt"}, "response": [{"value": "First reply"}]}]}
        records = [
            {"kind": 0, "v": original},
            {"kind": 1, "k": ["customTitle"], "v": "Saved title"},
            {"kind": 2, "k": ["requests", 0, "response"], "v": [{"value": "Later reply"}]},
        ]
        state, count = read_journal(self.journal(records))
        self.assertEqual(count, 3)
        self.assertEqual(state["requests"][0]["message"]["text"], "Original prompt")
        self.assertEqual([part["value"] for part in state["requests"][0]["response"]], ["First reply", "Later reply"])

    def test_string_updates_replay_without_rewriting(self):
        records = [
            {"kind": 0, "v": {"requests": [{"message": {"text": "Actual "}, "response": []}]}},
            {"kind": 2, "k": ["requests", 0, "message", "text"], "v": "prompt"},
        ]
        state, count = read_journal(self.journal(records))
        self.assertEqual(state["requests"][0]["message"]["text"], "Actual prompt")

    def test_visible_export_preserves_tools_without_internal_buffers(self):
        tool = {"kind": "toolInvocationSerialized", "toolId": "test_tool", "resultDetails": {"output": "Actual tool result"}}
        request = {"message": {"text": "Actual prompt"}, "outputBuffer": "PRIVATE_BUFFER_MARKER",
                   "response": [{"kind": "thinking", "value": "PRIVATE_REASONING_MARKER"}, {"value": "Actual reply"}, tool]}
        exported = visible_export({"requests": [request]}, "test-digest", 1)
        self.assertEqual(exported["requests"][0]["message"], request["message"])
        self.assertEqual(exported["requests"][0]["response"], [{"value": "Actual reply"}, tool])
        self.assertNotIn("PRIVATE_BUFFER_MARKER", json.dumps(exported))
        self.assertNotIn("PRIVATE_REASONING_MARKER", json.dumps(exported))
        self.assertEqual(exported["exportInfo"]["omittedInternalReasoningParts"], 1)

    def test_repeated_real_prompts_are_not_deduplicated(self):
        request = {"message": {"text": "Same actual prompt"}, "response": []}
        hidden = {"hiddenFromTranscript": True, "message": {"text": "Internal request"}, "response": []}
        exported = visible_export({"requests": [request, request, hidden]}, "test-digest", 1)
        self.assertEqual(len(exported["requests"]), 2)
        self.assertEqual(exported["exportInfo"]["omittedHiddenRequests"], 1)

    def test_unknown_operations_fail_instead_of_guessing(self):
        records = [{"kind": 0, "v": {"requests": [{}]}}, {"kind": 9, "k": ["requests"], "v": []}]
        with self.assertRaises(ValueError):
            read_journal(self.journal(records))


if __name__ == "__main__":
    unittest.main()
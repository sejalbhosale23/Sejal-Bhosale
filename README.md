Full name: Sejal Bhosale
Email: sejalbhosale5@gmail.com
Video: https://drive.google.com/drive/folders/1nS3yL-3XTtEwOG_yQd8FpoDbGYsbP9vP?usp=sharing

Run: python checker.py "ridgeline_data_pack (2)"

# Ridgeline Network Check

An offline, evidence-led checker and a curated report for the supplied pack. **The software and report are generated; the personal submission items below are unfinished.** No source measurements are changed or uploaded.

## Run

From this directory, using Python with pip (tested on Python 3.13.7):

```sh
python -m pip install -r requirements.txt
python checker.py "/path/to/any_pack"
```

The one checker command accepts a folder containing `stations.csv`, `data/`, `gps/` and `maintenance_log.md`, and writes [flags.csv](flags.csv) in the **current working directory**, not in the input pack. Quote paths containing spaces. On Windows, `py -3.13` can replace `python` when the Store alias interferes.

```sh
python -m unittest test_checker -v
python make_report.py "ridgeline_data_pack (2)"
```

The 28 tests include a separate synthetic pack with different station IDs/dates, GPS checksum and hemisphere cases, output-directory behavior, source-file hashes, deterministic output and faithful user-facing chat export. The report command regenerates [report.html](report.html) and matching flags for the supplied S01-S08 pack; its narrative is intentionally curated, not an automatic visit-ranking model. Open the HTML directly in a browser and print at 100% on A4. A generated [report.pdf](report.pdf) is also supplied; reprint it after changing the HTML.

## Checks

| Check | Evidence required and decision |
| --- | --- |
| Structure | Coerce missing/nonnumeric/non-finite channel values to missing; flag gaps on the installation-aware, 10-minute schedule inferred from the network's median start/end dates. Invalid or absent timestamps fail explicitly. |
| GPS and clock | Parse NMEA using `pynmea2`, require checksum and active RMC status, and compare full GPS date/time with logger time. Constant offsets need at least three valid fixes per regime and <=3 seconds of jitter. Locate changes from the source sequence before sorting; unresolved timing is withheld, not guessed. |
| Duplicates | After clock repair, remove only complete numeric row replays. Conflicting copies at one time are all excluded. S06's clock overlap is not a replay. |
| Physical screens | Temperature -90..60 C; RH 0..100%; station pressure 300..1100 hPa; wind 0..250 km/h; direction 0..360 degrees; rain 0..300 mm/hour equivalent; sunlight -10..1600 W/m2. These are broad screening limits, not calibration specifications. |
| Spikes and flatlines | Temperature must jump >8 C from both adjacent samples and return within 3 C. Temperature flatlines need >=12 hours plus changing sunlight; pressure flatlines need >=24 hours plus changing temperature. Zero rain, night sunlight and calm wind are not generic flatline faults. |
| Humidity | An exact >=48-hour flatline needs changing temperature and bright sunlight. A >=24-hour near-saturation run needs at least 5% impossible values, >=8 C temperature range and at least 12 bright samples; exclude the whole faulty episode rather than clipping RH to 100%. |
| Pressure step | Require a local >=3 hPa jump and a persistent >=4 hPa peer-relative change in three-day windows, exceeding twice the residual IQR. Centre each peer's baseline before combining it. Withhold the new regime, rather than subtracting an invented calibration offset. |
| Wind scale | A factor-of-two change in daily speed/peer ratios must persist on >=5 days. Peers must be windy enough for the ratio to be meaningful. Maintenance dates widen the exclusion to the whole replacement day. No automatic unit multiplier. |
| Rain timing | Several peer-wet days with a zero gauge, followed by a prolonged large release in sunny, dry conditions, support a blockage. A clearing note strengthens the call. Exclude the preceding zero run and release; the onset and retained water amount are uncertain. |
| Solar checks | `pvlib` evaluates darkness at each interval midpoint, after clock correction. An exposure note plus a >=2 C growing sunny-period excess, without a comparable dark-period shift, supports a **suspected** heating flag; retain dark readings and do not fit a correction. |
| Location and legitimate extremes | Compare stable, valid GPS clusters with installation coordinates; >1 km disagreement suspends location-dependent use, not all weather. Qualified GGA height disagreement is checked separately. Explicitly retain low station pressure explained by altitude. Brief invalid GPS fixes are ignored; >=3 consecutive invalid hourly RMC observations get a metadata flag. |

Peer checks use up to four stations within 120 km and 600 m elevation difference, with at least three valid peers at each comparison. Temperature comparison uses a 6.5 C/km screening adjustment, **not a correction to observations**. Thresholds are explicit, conservative heuristics, not tuned to station IDs or hard-coded fault dates.

## Reading The Flags

Bounds are inclusive interval-end timestamps. Apply source-row clock corrections **before** sorting or deduplication; their flag bounds describe corrected UTC. Original CSV line numbers include the header. If UTC cannot be resolved, the note explicitly warns that bounds retain uncertain logger labels. `exclude` applies only to the named channel (`all` means all weather channels); `metadata` applies only to the stated metadata/GPS use. An exclusion wins over an overlapping `keep`. A `correct` row gives the exact operation; the checker never edits the source pack.

For programmatic use, `analyze_pack()` returns the clock-normalized, deduplicated frames; `masked_frame()` then applies channel exclusions. The report's daily publication rule is a recommendation, not a claim that the checker computes a climate summary: >=90% valid observations, no gap over one hour, matching eligible days across stations, and complete coverage for rain totals.

## Limits And Unfinished Work

- A flag is an evidence-based decision, not proof of hardware failure. S04's heating cause and rain-blockage onset are uncertain; S05's two location sources cannot identify which is right. The report recommends a reference check at S04, with S07 as runner-up.
- Notes have dates but no timezone. Use them as day-level context, not exact repair times. Clock boundaries come from data order plus GPS. The full replacement/painting day is conservatively treated as suspect where stated.
- No independent calibration, site survey, snowfall-catch assessment, missing-data reconstruction or certified manufacturer limits were available. No pressure/wind recalibration or rain redistribution is invented. Unflagged data is provisionally usable, not certified fault-free.
- Peer and exposure heuristics may miss subtle faults, sparse/remote stations, undocumented changes or a network-wide shared error. Operating-window inference needs a real schedule in production. Non-constant clock drift is detected but not automatically repaired. No ML model is needed for this small, unlabeled dataset.
- The pack README attributes the underlying weather to ERA5/Open-Meteo; the restricted source pack and assignment PDF are deliberately excluded by [.gitignore](.gitignore). Only derived decisions/report and synthetic tests belong in the submission.

## Finish The Submission Yourself

1. Fill the first three lines of this README with your real name, email and video link.
2. Write your own [DECISIONS.md](DECISIONS.md), within 1.5 pages. It now contains a clearly labeled AI-assisted working draft for sections 1-4, not a claim of your independent work. Review the evidence and make your own choices; complete the solar-time working without code or AI, as required.
3. Refresh the real chat export after the final response. [ai_logs/copilot-chat.json](ai_logs/copilot-chat.json) is a mechanically recovered snapshot of saved user-facing messages and tool records, with a source hash and explicit coverage notes; it may not include the active turn's completion. [ai_logs/README.md](ai_logs/README.md) explains the final export and the omitted internal reasoning/buffers and external attachments. No invented conversation is used.
4. Make the three-minute recording with your own voice. Suggested evidence: S06 CSV lines 3409-3417 and the 24 March GPS 16:00/17:00 records for the clock repair; S04's before/after daylight-vs-dark differences and maintenance note for the uncertain call. Open the actual data locally, not just the report.
5. Review the files and create genuine Git commits as you develop your own decisions. No repository, commits, remote or fabricated development history were created automatically. Confirm `git status` contains no raw data before publishing under your required `firstname-lastname` repository name.
6. Follow the invitation's sharing/deadline rules, verify the recording link is viewable, and submit the form with your real college/contact details. No public upload or form submission has been performed.
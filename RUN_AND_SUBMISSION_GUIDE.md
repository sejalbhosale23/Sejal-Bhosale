# Aeron Assignment: Run, Code And Submission Guide

This is the single reference for running the project, understanding the code, checking the results and preparing the hand-in.

**Current status:** the checker, flags, printable report and automated tests are implemented. The decision document is an AI-assisted draft, and the saved chat is a snapshot. Personal writing, the unaided calculation, applicant details, recording and final submission still need completion. Nothing has been published automatically.

## 1. What The Program Does

The assignment asks the coordinator to decide which weather data can support a spring summary and where to send one technician. The implementation:

1. Reads station metadata, ten-minute weather records, raw GPS sentences and maintenance notes.
2. Resolves supported clock errors before handling duplicate timestamps.
3. Checks missing data, sensor faults, peer comparisons and location disagreements.
4. Writes channel-specific decisions into [flags.csv](flags.csv), with evidence and an action for each interval.
5. Uses the supplied pack's findings to generate [report.html](report.html), a coordinator-facing report with a visit recommendation and evidence chart.

The checker does not change the input pack. It normalizes and screens data in memory, but does not write cleaned measurement files or calculate a final climate summary. The report explains how the coordinator should use the results.

## 2. Quick Start On This Windows Computer

Open **Terminal > New Terminal** in VS Code and choose **PowerShell**. Run this block from top to bottom:

```powershell
Set-Location "C:\Users\2372573\Downloads\aeron\eron1-main"

$Python = "C:\Users\2372573\AppData\Local\Programs\Python\Python313\python.exe"

& $Python -m pip install -r .\requirements.txt
& $Python .\checker.py ".\ridgeline_data_pack (2)"
& $Python -m unittest test_checker -v
& $Python .\make_report.py ".\ridgeline_data_pack (2)"

Start-Process -FilePath ".\report.html"
```

What these commands do:

| Command | Result |
| --- | --- |
| `Set-Location` | Selects the submission root, rather than the outer workspace folder. |
| `$Python = ...` | Selects the verified Python 3.13 interpreter and avoids the Windows Store alias. |
| `-m pip install -r ...` | Installs the free libraries listed in [requirements.txt](requirements.txt); already installed compatible packages are reused. |
| Run [checker.py](checker.py) | Creates or replaces the flags CSV in the current working directory. |
| `-m unittest test_checker -v` | Runs all 28 tests, including a different-ID synthetic pack and the chat-export tests. |
| Run [make_report.py](make_report.py) | Creates or replaces the HTML report **and** its matching flags CSV. It does not regenerate the PDF. |
| `Start-Process` | Opens the self-contained HTML in the default browser. No web server is needed. |

The first install needs internet access to download packages. Analysis and report generation run locally without an API key, account, paid service or weather-data download.

For the supplied pack, the checker should report **46 flags**. The latest full test run passed **28 tests**. Exact terminal paths depend on the working directory.

> Generated outputs are overwritten when rerun. Keep the supplied-pack results at the repository root; use a separate output directory when experimenting with another pack.

## 3. Setup On Another Computer

Install Python 3.13 with pip. Python 3.13.7 is the version tested here. On Windows with the Python launcher installed, an isolated environment can be created without activating a PowerShell script:

```powershell
Set-Location "C:\path\to\your\repository"

py -3.13 -m venv .venv
$Python = (Resolve-Path ".\.venv\Scripts\python.exe").Path

& $Python -m pip install -r .\requirements.txt
& $Python .\checker.py "C:\path\to\your\data-pack"
```

Replace the example paths with real ones. No execution-policy change is needed because the commands call the environment's executable directly. After reopening the terminal, set `$Python` again.

If the correct interpreter is already available as `python`, the assignment's required one-command invocation is:

```sh
python checker.py "/path/to/data-pack"
```

Dependency installation is a one-time setup step, not part of the checker command.

### Dependencies

| Library | Why it is used |
| --- | --- |
| `pandas` | CSV parsing, time-indexed measurements, resampling and peer tables. |
| `numpy` | Numerical comparisons and array operations. The version bound avoids a compatibility warning encountered with pandas 2.x. |
| `pynmea2` | Standard NMEA parsing and checksum validation. |
| `pvlib` | Solar position and standard-atmosphere pressure calculations. |
| `matplotlib` | The data-derived chart embedded in the report. |
| `unittest` | Tests; included with Python, so it does not need pip installation. |
| `pypdf` | Optional local PDF validation only; not required by the checker and not included in the main requirements. |

## 4. Input Pack And File Map

Pass the **pack folder**, not one weather CSV and not its inner data directory. The expected layout is:

```text
data-pack/
    stations.csv
    maintenance_log.md
    data/
        S01.csv
        ...
    gps/
        S01.nmea
        ...
```

Station IDs are read from the metadata; they are not hard-coded into the checker. Matching weather and GPS filenames use those IDs. The report generator, unlike the checker, is curated specifically for the supplied S01-S08 pack.

The weather columns are `timestamp_utc`, `temp_c`, `rh_pct`, `pressure_hpa`, `wind_kmh`, `wind_dir_deg`, `rain_mm` and `ghi_wm2`. Timestamps label interval ends. Rain is the amount **in that interval**, not a cumulative counter. Pressure is **station pressure**, not sea-level pressure.

### Submission Files

| File | Contains / purpose | How it is produced |
| --- | --- | --- |
| [checker.py](checker.py) | Input parsing, clock handling, all quality-control rules and the flags CLI. | Source code. |
| [test_checker.py](test_checker.py) | Synthetic unit tests, full CLI contract tests and chat-export tests. | Source code; tests use temporary data, not a committed source pack. |
| [make_report.py](make_report.py) | Supplied-pack report narrative, HTML/CSS, chart generation and report CLI. | Source code. |
| [requirements.txt](requirements.txt) | Supported dependency ranges. | Configuration. |
| [flags.csv](flags.csv) | The checker decisions for the supplied pack. | Run the checker or report generator. |
| [report.html](report.html) | Self-contained coordinator report with an embedded chart. | Run the report generator. |
| [report.pdf](report.pdf) | Printable version, verified as one A4 page. | Print the HTML; reprint after changing it. |
| [DECISIONS.md](DECISIONS.md) | Disclosed AI-assisted draft of sections 1-4; the unaided calculation remains unfinished. | Applicant must produce the required personal final version. |
| [README.md](README.md) | Short run instructions, check definitions, limits and applicant/video placeholders. | Documentation; complete the first three lines before submission. |
| [ai_logs/export_chat.py](ai_logs/export_chat.py) | Reads a real VS Code saved-chat journal and exports its user-facing records. | Source code; it does not invent a conversation. |
| [ai_logs/copilot-chat.json](ai_logs/copilot-chat.json) | Saved conversation snapshot with provenance and stated omissions. | Run the exporter; refresh after the final chat response. |
| [ai_logs/README.md](ai_logs/README.md) | Export procedure, coverage limits and pointers to genuine AI mistakes. | Documentation. |
| [.gitignore](.gitignore) | Excludes raw input data, the assignment PDF, environment files and local diagnostics. | Configuration; exclusion rules do not remove files already tracked by Git. |

### Local-Only Files

These are present on this computer but ignored by Git and are not needed to run the submission:

| File | Purpose and caution |
| --- | --- |
| [.local/profile_pack.py](.local/profile_pack.py) | Early exploratory daily/GPS profile. It predates the clock-first fix and drops duplicate timestamps too early; do not use it to decide which S06 measurements survive. |
| [.local/compare.py](.local/compare.py) | Early peer-comparison probe. Its absolute-pressure peer median can show peer-availability artifacts; the final checker supersedes it. |
| [.local/validate_submission.py](.local/validate_submission.py) | Development check for PDF pagination, flags schema and the current draft handoff. It deliberately checks for the unfinished-author marker, so it is not a final submission-readiness test after the applicant completes the document. |

Other files under the local-only directory are diagnostic CSVs, intermediate output or an isolated browser print profile. Do not publish them or the restricted data pack.

## 5. Where The Code Lives

### Main Checker

All weather checking is in [checker.py](checker.py).

| Function / definition | Responsibility |
| --- | --- |
| `Flag`, `CHANNELS`, `FLAG_COLUMNS` | Defines the output record and valid measurement/output field names. |
| `main()` | Reads the pack argument, reports supported input errors and writes the output to the current directory. |
| `check_pack()` | Returns the flag list from a complete analysis. |
| `analyze_pack()` | Coordinates station loading, normalization, basic checks, network-window gaps and contextual checks. Returns metadata, frames, flags and evidence. |
| `read_gps()` | Parses RMC/GGA sentences, validates checksums and distinguishes usable from invalid fixes. |
| `repair_clock()` | Tests GPS-supported constant clock regimes and locates changes in the original record order. |
| `normalize_records()` | Repairs supported clock errors first, then distinguishes exact replays from conflicting duplicates. |
| `true_runs()`, `constant_runs()`, `interval_flags()` | Turns contiguous suspect records into bounded intervals; missing times break runs. |
| `humidity_flags()` | Detects supported long flatlines and impossible near-saturation episodes without clipping RH to 100%. |
| `basic_flags()` | Checks missing/non-finite values, physical bounds, isolated temperature reversals, flatlines and sunlight in darkness. |
| `metadata_flags()` | Checks location/elevation disagreement, unavailable GPS and sustained GPS integrity outages. |
| `read_maintenance()` | Extracts dated station notes as supporting context. |
| `distance_km()`, `select_peers()` | Selects nearby stations within the configured distance and elevation limits. |
| `peer_table()`, `quorum_median()` | Aligns peer readings and requires enough valid peers before a comparison is used. |
| `pressure_step_flags()` | Detects abrupt, persistent pressure-baseline shifts without confusing a change in peer availability with a sensor change. |
| `wind_scale_flags()` | Checks sustained changes in the station-to-peer wind ratio and relevant replacement notes. |
| `rain_timing_flags()` | Combines prolonged zero rain, peer-wet days, a dry/sunny release and maintenance context. |
| `solar_heating_flags()` | Compares sunny/light-wind and dark-period temperature residuals around exposure notes. |
| `contextual_flags()` | Applies peer-based checks and retains low pressure that is consistent with altitude. |
| `masked_frame()` | Applies channel-specific exclusions to an in-memory copy; metadata flags do not blank weather channels. |
| `write_flags()` | Writes the exact CSV schema, sorted deterministically, removing duplicate flag records. |

The important processing order is:

```text
Read metadata + weather + GPS
    -> retain original row order
    -> infer supported GPS clock corrections
    -> correct times in memory
    -> handle replays/conflicting duplicates
    -> basic and metadata checks
    -> expected-schedule gaps
    -> peer comparisons + maintenance context
    -> write flags.csv
```

**Why clock repair comes first:** S06's logger rolls backward by six hours. The repeated clock labels are different valid observations, not duplicate measurements. Sorting and dropping those labels first would lose 36 readings. The final checker retains all 6,048 after the supported correction.

### Report Generator

In [make_report.py](make_report.py), `short_date()` formats display dates, `heating_chart()` builds the embedded chart, `render_report()` combines the measured evidence with the curated narrative and print styles, and `main()` generates the HTML and matching flags.

It calls the checker rather than maintaining a second set of weather rules. It verifies that the expected supplied-pack findings exist; an unrelated pack may fail that check, which is intentional. Do not use the curated report as an automatic recommendation system for arbitrary stations.

### Tests And Log Export

In [test_checker.py](test_checker.py):

| Test class | What it protects |
| --- | --- |
| `HumidityTests` | Real saturation faults versus valid humidity, short spells and interrupted records. |
| `RecordTests` | Clock-first handling, exact replays, conflicting duplicates and unresolved clock errors. |
| `PeerTests` | Pressure changes versus regional weather, lost peers, recovery and wind-scale persistence. |
| `ContextTests` | Compound rain/heating evidence, retention of nighttime temperature and negative controls. |
| `ContractTests` | GPS checksum/status/hemisphere handling and the full CLI on a synthetic pack with different IDs/dates, spaces in its path, source hashes and deterministic output. |
| `ChatExportTests` | Faithful journal replay, preserved real messages/tools, explicit omissions and rejection of unknown operations. |

In [ai_logs/export_chat.py](ai_logs/export_chat.py), `read_journal()` replays the saved journal, `visible_export()` selects the stored user-facing records and adds provenance, and `main()` inspects or exports them. Internal reasoning and buffers are not included; source files and external attachment contents are not bundled.

## 6. Commands For Common Tasks

The following PowerShell examples assume section 2 or 3 has already set `$Python` and the current directory is the submission root.

### Check The Supplied Pack

```powershell
& $Python .\checker.py ".\ridgeline_data_pack (2)"

Import-Csv .\flags.csv | Group-Object action | Select-Object Name, Count
Import-Csv .\flags.csv | Group-Object station_id | Select-Object Name, Count
```

The verified supplied-pack action counts are **43 exclude, 2 correct and 1 keep**. Multiple intervals can describe one continuing fault; 46 rows do not mean 46 unrelated hardware failures.

### Check Another Pack Without Replacing The Submitted Results

Replace the example pack path before running:

```powershell
$Checker = (Resolve-Path .\checker.py).Path
$OtherPack = "C:\path\to\another-pack"
$Output = Join-Path $PWD.Path ".local\other-pack-output"

New-Item -ItemType Directory -Path $Output -Force | Out-Null
Push-Location $Output
try {
    & $Python $Checker $OtherPack
} finally {
    Pop-Location
}
```

The new flags are written inside that output directory. The original pack is still not modified. Unknown station names/dates are supported; sparse peers, undocumented faults and unresolved clock behavior remain limitations, not promises of universal detection.

### Run Tests Or Show CLI Help

```powershell
& $Python -m unittest test_checker -v
& $Python -m unittest test_checker.RecordTests -v
& $Python -m unittest test_checker.ChatExportTests -v

& $Python .\checker.py --help
& $Python .\make_report.py --help
& $Python .\ai_logs\export_chat.py --help
```

The first command runs everything. The next two are optional focused checks. Tests construct temporary inputs, do not need the restricted pack and do not replace the root output files.

### Rebuild And Open The Report

```powershell
& $Python .\make_report.py ".\ridgeline_data_pack (2)"
Start-Process -FilePath ".\report.html"
```

For a PDF, print from the browser with **A4**, **100% scale** and browser **headers/footers disabled**. Check the preview before saving. The current PDF was verified as exactly one A4 page; regenerating the HTML alone does not update it.

Optional headless printing with the Microsoft Edge installation on this computer:

```powershell
$Edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if (-not (Test-Path -LiteralPath $Edge)) {
    throw "Microsoft Edge was not found here; use the browser Print dialog instead."
}

$HtmlUri = ([System.Uri](Resolve-Path .\report.html).Path).AbsoluteUri
$PdfPath = Join-Path $PWD.Path "report.pdf"
$PrintProfile = Join-Path $PWD.Path ".local\print-profile"

$PrintArguments = @(
    "--headless"
    "--disable-gpu"
    "--disable-background-networking"
    "--no-first-run"
    "--no-pdf-header-footer"
    ('--user-data-dir="{0}"' -f $PrintProfile)
    ('--print-to-pdf="{0}"' -f $PdfPath)
    ('"{0}"' -f $HtmlUri)
)

Start-Process -FilePath $Edge -ArgumentList $PrintArguments -Wait -NoNewWindow
```

This uses a separate local print profile, not the normal browsing profile. To check the resulting PDF independently, install the optional reader in the same Python environment:

```powershell
& $Python -m pip install pypdf
& $Python -c "import pypdf; print(pypdf.__version__)"
```

The following Python snippet, run in a Python REPL started with `& $Python`, checks the intended page count and prints the page dimensions in points:

```python
from pypdf import PdfReader

report = PdfReader("report.pdf")
print("Pages:", len(report.pages))
assert len(report.pages) == 1
print("Width:", float(report.pages[0].mediabox.width))
print("Height:", float(report.pages[0].mediabox.height))
```

A4 is approximately 595 by 842 points. Exit the Python REPL with `exit()` before entering more PowerShell commands. The optional development validator described in section 4 is not needed for this check.

### Refresh The Saved AI Chat

Prefer VS Code Chat's native export after the conversation has finished. To refresh the existing saved-record snapshot on this computer:

```powershell
$Journal = Join-Path $env:APPDATA "Code\User\workspaceStorage\fd8491736ce87cf16d6f6b3422bbd493\chatSessions\39730d2e-ba01-49dc-aeee-4566cebfc931.jsonl"

& $Python .\ai_logs\export_chat.py $Journal --output .\ai_logs\copilot-chat.json
```

That path is specific to this VS Code session. On another computer/session, pass the actual saved journal path instead. Omitting `--output` inspects the journal without writing an export.

The snapshot includes actual stored prompts, responses and tool records, not a reconstructed story. It cannot include future responses or guarantee that an active turn has finished saving. Check the first and last messages, keep supporting attachment exports when required, and follow [ai_logs/README.md](ai_logs/README.md). Review potential data excerpts and sharing restrictions before publication; do not silently remove inconvenient exchanges or invent missing ones.

## 7. How To Read The Flags And Findings

### CSV Columns

| Column | Meaning |
| --- | --- |
| `station_id` | Station owning the affected measurements or metadata. |
| `channel` | A measurement column; `all` means weather channels; `metadata` means only the stated metadata/GPS use. |
| `start_utc`, `end_utc` | Inclusive interval-end timestamps in `YYYY-MM-DD HH:MM` format. Read the note for unresolved timing cases. |
| `issue` | Short description of the detected problem or supported unusual behavior. |
| `action` | `exclude`, `correct` or `keep`. |
| `note` | Evidence and, for a correction, the exact operation to apply. |

`exclude` does not mean delete the source file. `correct` is an instruction, not a claim that an edited CSV has been saved. `keep` records a deliberate decision to retain something unusual but defensible. If an exclusion overlaps a keep decision for the same channel/time, the exclusion takes precedence.

Clock-correction bounds describe corrected UTC. S06's note identifies original CSV lines 3411-6049, counting the header as line 1: add 360 minutes only to those rows before sorting or deduplication. Do not shift every row sharing an overlapping clock label.

### Supplied-Pack Decisions

| Station | Finding and treatment |
| --- | --- |
| S01 | Low pressure is consistent with its 2,913 m elevation. Explicitly keep it. |
| S02 | Pressure jumps and remains about 6.6 hPa higher relative to peers from 21 March, 17:20 UTC. Hold that pressure regime, not the other channels. |
| S03 | Exclude four temperature spikes and the flatline from 18 March, 06:00 to 21 March, 14:00 UTC. |
| S04 | Hold suspect bright-period temperatures from the painting day; the measured sunny-period excess grows by 3.4 C while the dark-period shift is -0.3 C. Hold rain from 23 March, 06:00 through the dry/sunny 33.4 mm release ending 2 April, 16:30 UTC. The heating cause and blockage onset remain uncertain. |
| S05 | Hold the 99-105% humidity episode from 7 March, 12:00 to 11 March, 00:00 UTC. GPS and installation coordinates disagree by 20.5 km; location-dependent use needs verification, not automatic rejection of all weather. |
| S06 | Repair the post-reset six-hour clock error. All 6,048 readings survive after the correct handling. |
| S07 | Hold wind speed from the 26 March replacement day; the peer-relative ratio falls from 0.97 to 0.24. Do not assume a unit conversion without the hardware/settings evidence. |
| S08 | Remove 144 identical replay rows on 5 April. Keep 214 missing records as missing, not zero rain. A brief sustained GPS integrity issue is flagged separately as metadata. |

The report recommends **S04 first and S07 second**. Its one-hour S04 plan checks the shield and an aspirated reference first, then the rain gauge. This is a proposed evidence-based priority, not proof of the heating mechanism.

The report recommends daily averages only with at least 90% valid readings and no gap over one hour, using comparable days between stations. Rain totals need complete coverage. Those publication rules are guidance; the checker does not automatically produce or certify a climate summary. Six weeks is not a full-season climate normal.

## 8. How The Assignment Has Been Addressed

| Requirement | Implementation / evidence | Current status |
| --- | --- | --- |
| One-command checker accepting the pack folder | [checker.py](checker.py), exact output schema, output in the caller's working directory. | Implemented and tested. |
| Work on another pack in the same format | Metadata-driven station IDs and rules; synthetic different-ID/date pack tests, path-with-spaces test and source-integrity checks. | Tested with synthetic inputs; not a claim that every unseen fault will be found. |
| Supplied-pack flags | [flags.csv](flags.csv): 46 interval decisions, with evidence and actions. | Generated. |
| Coordinator report, printable on A4 | [report.html](report.html) and [report.pdf](report.pdf), station-level use decisions, visit priority and uncertainty. | Generated; current PDF verified as one page. |
| Personal decision document, at most 1.5 pages | [DECISIONS.md](DECISIONS.md) contains an AI-assisted working draft of sections 1-4. | Applicant's own final writing and unaided section 5 still required. |
| README starting with name, email, video and run command | First four lines exist in [README.md](README.md). | Real name, email and video link remain placeholders. |
| Complete AI-chat exports | Genuine saved-record snapshot and exporter are in the log folder. | Final native export/refresh and attachment coverage check still required. |
| Three-minute voiced recording | Evidence suggestions below and in the README. | Must be recorded by the applicant. |
| Public repository named `firstname-lastname` and real development commits | Source/output files prepared; restricted files excluded by ignore rules. | No Git repository, commits or remote have been created automatically. |
| Submission form before the deadline | Applicant supplies real contact/college details and repository link. | Not submitted. |

The implementation used explicit checks rather than training a model on a small, unlabeled dataset. It preserves uncertainty instead of guessing pressure/wind calibrations, reconstructing missing rain or resolving conflicting site coordinates without outside evidence.

## 9. Final Submission Steps

1. Run the checker and tests, rebuild the report, and reprint the PDF if anything changed.
2. Write the decision document in your own words, within the stated page limit. Complete the solar-time calculation independently, without code or AI, as the brief requires; this guide does not supply it.
3. Record approximately three minutes with your own voice and real data open locally. Show S06's clock rollback/GPS evidence for a strong flag, then S04's daylight-versus-dark evidence for an uncertain call. Explain what would change your decision.
4. Put your real name, email and accessible recording link in the README's first three lines. Keep the fourth line as the one checker command.
5. Export the complete chat after the last response. Review the stated omissions, supporting attachments and any raw-data excerpts against the brief's sharing restrictions.
6. Review and publish only permitted files in the required repository, respecting the invitation's deadline and sharing instructions. Do not invent or backdate development history.
7. Submit the invitation's form with your real name, college, email, phone and repository link. Check that the repository and recording are accessible to the reviewer.

### Optional Git Commands To Run Yourself

These commands are documented, **not executed**. Only initialize if this directory is not already a Git repository. Git must be installed. Use your own genuine identity if Git asks for configuration.

```powershell
git init
git status --short

git check-ignore -- "ridgeline_data_pack (2)/stations.csv" "ridgeline_data_pack (2)/data/S01.csv"
```

After reviewing the personal documents and log-sharing requirements, explicitly stage the intended files instead of blindly staging the whole workspace:

```powershell
git add -- .gitignore checker.py test_checker.py make_report.py requirements.txt README.md RUN_AND_SUBMISSION_GUIDE.md DECISIONS.md flags.csv report.html report.pdf ai_logs/README.md ai_logs/export_chat.py ai_logs/copilot-chat.json

git diff --cached --stat
git diff --cached --name-only
git ls-files -- "ridgeline_data_pack*" "*/data/*.csv" "*/gps/*.nmea" "*/stations.csv" "*/maintenance_log.md"
```

The last command must not list restricted source-pack files. Also inspect the staged chat for embedded excerpts; an ignore rule cannot prevent data inside another file from being shared. Add any additional genuine native chat exports only after the same review. Do not force-add the pack or the assignment PDF.

Once the staged content is correct, make a truthful commit. Create an empty GitHub repository with the required name, replace the example remote below, and push only when publication is permitted:

```powershell
git commit -m "Add reviewed weather checker and assignment deliverables"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/firstname-lastname.git
git push -u origin main
```

If a remote already exists, inspect `git remote -v` first rather than adding another. Use GitHub's normal authentication flow; never put passwords or tokens into these commands or the chat. A commit now cannot recreate the missing earlier commit history.

## 10. Troubleshooting

| Symptom | What to check |
| --- | --- |
| `python` opens the Microsoft Store or is not recognized | Use the verified full executable path in section 2, or the environment executable in section 3. |
| `ModuleNotFoundError` | Install dependencies with the same `$Python` that runs the program. Installing into a different interpreter will not help. |
| The checker or test module cannot be found | Run from the submission root, not the outer workspace folder. Use `Get-Location` to check. |
| Cannot find station metadata or a weather file | The argument must be the pack root; check its layout and quote paths containing spaces. |
| A malformed or missing timestamp stops the command | Inspect that source record. The checker cannot honestly assign a dated flag to an undatable row; do not manufacture a timestamp. |
| A clock problem is excluded instead of corrected | The valid GPS evidence or exact source-order boundary is insufficient. The program intentionally avoids a guessed repair. |
| Report generation rejects another pack | The report is curated for this supplied pack. Use the checker for other packs; review a new report narrative separately. |
| The PDF does not match the HTML | Reprint it; the report command only regenerates the HTML and flags. |
| The PDF spills onto a second page | Confirm A4, 100% scale and disabled browser headers/footers. Recheck pagination after editing content. |
| The log lacks the latest response | Wait until the conversation is finished and saved, then use native export or rerun the fallback. Do not claim a snapshot is complete. |
| The local development validator fails after finishing personal writing | Its draft-marker assertion is no longer appropriate. Use the independent PDF/schema checks and the assignment checklist instead of restoring an unfinished placeholder. |

For detailed thresholds and remaining scientific limitations, see [README.md](README.md). For exact affected times and corrective instructions, use [flags.csv](flags.csv), not the shortened dates in the report.
# DECISIONS

**AI-assisted working draft; not a completed personal submission.**
The choices below are proposed reasoning for review. The brief requires your own writing, so do not submit this draft as independently written. Section 5 remains **AUTHOR TO COMPLETE** without AI.

## 1. The Visit

I'd send the technician to S04, the Community Garden, on a sunny afternoon with light wind. Its temperature problem is still present and could inflate the daily highs and averages people take from the spring summary.

First, spend ten minutes checking the shield vents, paint contamination and nearby reflective surfaces, taking photos before touching anything. For the next 35 minutes, let a calibrated, aspirated thermometer settle at the same height and compare simultaneous readings. Try a clean shield only if that comparison supports a shield problem. Use the last 15 minutes for the rain gauge maker's measured-water test and a drainage check.

S07 is my second choice: its wind-to-peer ratio falls from 0.97 to 0.24 after replacement. I'd request the anemometer model and logger settings now, but not assume that multiplying by 3.6 fixes it. S04 comes first because temperature is central to this summary and the visit can check two channels.

## 2. My Least Certain Call

The S04 temperature exclusion on 15 March, 14:40-23:30 UTC, is the call I'd defend most cautiously; the later bright-period flags use the same reasoning.

The sunny, light-wind excess relative to nearby stations grows by 3.4 C between the pre-painting baseline and the final week. The dark-period change is only -0.3 C, and the maintenance note records painting near the shield. That supports heating associated with the exposure, but does not prove paint caused a sensor fault. Terrain, genuine local warming and an imperfect peer comparison are alternatives.

The deciding evidence would be simultaneous readings from a calibrated, aspirated reference beside the station during bright, light-wind conditions. Until then, I'd hold the bright-period temperatures, keep the nights and avoid a fixed numerical correction.

## 3. Where The AI Was Wrong

The first AI diagnostic used `raw.drop_duplicates("timestamp_utc")` before checking the clock. That would discard 36 valid S06 readings. The file sequence goes backward after the reset, while valid GPS fixes show the logger is six hours slow. Repairing that offset first preserves all 6,048 observations. The final checker has a regression test for this mistake.

A second diagnostic combined absolute peer pressures with `.median(axis=1)`. When S08 dropped out, the mix of elevation-dependent pressures changed and produced a false step. The final rule centres peer baselines and also requires an abrupt local change; a test checks that losing a peer does not invent a fault. These were corrections made during the AI-assisted analysis, not discoveries attributed to the applicant.

## 4. Next Year: 500 Stations

I'd process new records with retained lookback windows, use declared operating schedules, and version the rules and station metadata. Every correction needs its original record IDs and evidence so it can be reversed.

Measurement flags and maintenance tickets should be separate. S04's many daylight intervals should become one ongoing case, ranked by persistence, affected channels and the data being lost, not by flag count. Each ticket needs a short evidence plot. I'd drop routine per-sentence GPS alerts and repeated daily tickets for an unchanged fault, while sampling unflagged data to look for missed problems.

I'd automate checks and deterministic repairs, but not calibration inferred from neighbours, redistribution of blocked-gauge rain, or choosing between conflicting site coordinates. Those need reference measurements or a person on site. An uncertain automated diagnosis should not silently become published climate data.

## 5. By Hand

**AUTHOR TO COMPLETE:** independently calculate the approximate UTC time of highest Sun at S04 on 20 March 2025, on paper, without code or AI. Insert your own working and explain its usefulness here. No worked answer or claim of an unaided calculation is supplied.
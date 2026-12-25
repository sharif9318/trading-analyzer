# Earlier EURUSD history review, 2026-12-25

The user ran `ExportEarlierEURUSD`. One complete batch was present in the
standard MT5 Files directory. No repeat export is needed. The coverage checks
keep the earlier history separate from the frozen study. The subsequent
[chronological evaluation](chronology.md) joins the sources in memory.

## Batch and overlap

The manifest identified XMGlobal-MT5 5, EURUSD, January 2021 through November
2022. All 23 broker months were present. Each H1 bar matched four ordered M15
bars for open, high, low, close and tick volume. November 2022 matched the
frozen archive exactly in each timeframe, including spread points. The
inventory excludes that month to avoid duplicate data.

| Bars | Export | November overlap | Additional history |
|---|---:|---:|---:|
| M15 | 47,768 | 2,108 | 45,660 |
| H1 | 11,942 | 527 | 11,415 |

## Calendar review

Out of 499 weekdays in the request, 498 had a complete reference range and
scan in both timeframes. The broader check requires every M15 opening from
01:00 through 22:00, enough for the latest possible delayed 20-bar window.
It flagged three dates.

- **2021-01-01** had no bars. Forex was closed and reopened on January 4,
  the first observed date, according to [XM’s 2020–21 schedule](https://www.xm.com/assets/newsletters/XM2020/Christmas_holidays_2020/XM/en_XM-holiday-trading-hours-2020.pdf)
  (Forex on page 1, time zone on page 7).
- **2021-12-24 and 2021-12-31** had a scheduled Forex close of **18:50 GMT+2**
  according to [XM’s 2021 schedule](https://www.xm.com/assets/pdf/new/holiday_schedule/2021/EN_XM-holiday-trading-hours-2021.pdf)
  (pages 1 and 6). Each day had 76 M15 and 19 H1 bars. The last opening
  labels were 18:45 and 18:00. Inferring a 19:00 close from those labels
  would overstate the session by ten minutes.

Both timeframes matched each date's expected timestamps exactly. Preserve the
shortened bars as observations for subsequent indicators. Exclude the short
M15 bar from any five-hour outcome window. The schedules establish expected
hours only. We retain all broker time labels, including observations on six
weekend dates outside the study window.

The generic weekday checks still flag the gaps. The date-specific check
reports three resolved dates, zero unresolved dates and `structure_verified`
with exit status zero. An unexpected gap in the study window, a changed
holiday grid or a weekend session in the window still stops validation.

## Candidate inventory

Keep the first strict break of the 01:00–07:45 range from 08:00 through
16:45 and the last completed H1 EMA50 at entry, as in
[the reconstruction](investigation.md#reconstructing-the-opportunity-pool).
Require 500 observed bars on both timeframes by the earliest possible
trigger of a scan day. This starts the inventory on **February 2, 2021**.
End before November 1, 2022. The 455 weekdays yielded seven days without a
break and 448 first breaks. The EMA gate rejected 180.

| Period | EMA candidates | Flags resolved | Without a flag |
|---|---:|---:|---:|
| February 2–December 2021 | 133 | 4 | 129 |
| January–October 2022 | 135 | 10 | 125 |
| Total | 268 | 14 | 254 |

For each first break the audit checks the exact 20 M15 timestamps at the
original entry and again one bar later. All 448 had both windows. It flags
the union of candidates on an exception date, those whose 500 observed H1
or M15 inputs span a missing weekday slot in the broad check, and those
with incomplete outcome windows. This produced 27 flags across all first
breaks. Among the 268 accepted setups, two occurred on exception dates,
13 had affected hourly history and five had affected M15 history. The
groups overlap, yielding 14 distinct flags. An independent day-by-day
calculation matched all 448 first breaks, directions, EMA decisions and
review flags.

All 27 flags, including the 14 among EMA candidates, are resolved. The two
affected days' actual entries had 20 full intervals even with a one-bar
delay. All 268 candidates are usable for candle research. No matching
historical bid/ask replay has been verified for this sample. The initial
private inventory preserves the original review status. New chronological
runs retain both the flags and their resolution in `calendar-review.csv`.

## Reproduce

Run these checks from the study directory. The first command enforces the
strict coverage gate. The second describes the affected inputs without
relaxing that gate or merging files.

```bash
cd trading-lab/EURUSD_recall
.venv/bin/python -B earlier_history.py --mt5
.venv/bin/python -B history_inventory.py --mt5
.venv/bin/python -B -m unittest -v test_history_inventory test_earlier_history test_reconstruct_signals
```

The inventory was run with `--save` once. An ignored
`trading-lab/private/earlier-history-*/` folder holds the exact three source
files under `raw/`, their SHA-256 digests, the coverage flags for every
first break and the aggregate report. Source and backup digests matched.
Use `--manifest` with a specific local manifest instead of `--mt5` to check
that saved copy or select a single batch if there are multiple exports.

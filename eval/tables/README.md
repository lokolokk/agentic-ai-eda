# Clean tables for the eval

## seattle-weather.csv

One row per day of Seattle weather, 2012 to 2015: 1,461 rows, 6 columns.

| | |
|---|---|
| Source | [vega-datasets](https://github.com/vega/vega-datasets), `data/seattle-weather.csv` |
| Data from | NOAA (U.S. government data, public domain) |
| Pinned commit | `8893ca9b1e79c5ae889f0bd3bb3d19c6a7e33ce6` |
| Size | 48,219 bytes |
| Git blob sha1 | `0f38b53bdc1c42c5e5d484f33b9d4d7b229e0e59` |
| sha256 | `0845078a290b48e3149ab8639966824110a251db4e06fc144c06ebb534af23be` |

Kept byte for byte (`.gitattributes` turns off line ending changes). Do not edit it: the planted mistakes go into a copy.

Checked clean by `tests/test_eval_table.py`: no missing values, no repeated rows, one row per date, no edge spaces, 5 weather words, sensible ranges.

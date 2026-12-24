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

## gapminder.csv

One row per country and year: 142 countries, 1952 to 2007 every 5 years. 1,704 rows, 6 columns. No rows removed.

| | |
|---|---|
| Source | [jennybc/gapminder](https://github.com/jennybc/gapminder), `inst/extdata/gapminder.tsv` |
| Pinned commit | `926620f98f5f201a46f8fcf6cbd6b98244aff955` |
| License | CC0; Gapminder's own data CC BY 4.0 |
| Credit | Data from [Gapminder](https://www.gapminder.org), CC BY 4.0 |
| Downloaded file | 81,932 bytes, sha256 `f74275b4a2f4a7c8e3a09a752f9d6e43d1759d78d5cbfdebaaa3e1a6efc68f78` |
| This file | 82,076 bytes, sha256 `a89295c2cc9740b95146bf71adb1c4da350822735557b70abbbc53d7ffb6936f` |

Turned from tabs into commas; every value is the source text.

Checked clean by `tests/test_eval_tables_full.py`: no missing values, no repeated rows, no edge spaces, no two spellings of one word, sensible ranges.

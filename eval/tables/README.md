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

## fuel-ratings.csv

Canada's fuel consumption ratings for model year 2025: one row per car version. 701 rows, 15 columns. No rows removed.

| | |
|---|---|
| Source | [open.canada.ca](https://open.canada.ca/data/en/dataset/98f1a129-f628-4ce4-b24d-6f16bf24dd64), "2025 Fuel Consumption Ratings (2026-07-24)", `my2025-fuel-consumption-ratings.csv` |
| Downloaded | 2026-12-24 |
| License | [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada) |
| Credit | Contains information licensed under the Open Government Licence - Canada (Natural Resources Canada) |
| Downloaded file | 60,700 bytes, sha256 `46088cd4853987ef7a684f0b0af86e93e83dfaa378607a4750958c996248639c` |
| This file | 60,000 bytes, sha256 `e49b5f9aae4cd62c955fe243bbdb2d3819ce3543093a82c49aac3ba6608f20cf` |

Changes, the second approved by the user on 2026-12-24:

1. Saved as UTF-8 (the download is Windows-1252) with LF line endings.
2. One cell lost the space at its end: the `Model` value `AMG GT 53 4MATIC+ ` is now `AMG GT 53 4MATIC+`. No two models or rows became the same.

## county-sales.csv

Montgomery County (Maryland) warehouse and retail sales for September 2020: one row per item. 11,567 rows, 9 columns.

| | |
|---|---|
| Source | [Montgomery County open data](https://data.montgomerycountymd.gov/d/v76h-r7br), "Warehouse and Retail Sales" |
| Query | `https://data.montgomerycountymd.gov/resource/v76h-r7br.csv` with `$where=calendar_year=2020 AND cal_month_num=9`, `$order=item_code,supplier,item_description,item_type,rtl_sales,rtl_transfers,whs_sales`, `$limit=20000` |
| Asked | 2026-12-24: 11,578 rows |
| License | Public domain (Montgomery County, MD) |
| Downloaded file | 1,166,768 bytes, sha256 `c3128da40afec0183b3d6b45e666011a77d10b8298a4d2bee3c82c43d8c336cb` |
| This file | 970,867 bytes, sha256 `cbac7263c05c0427a84486e284cc351674e06b54d1ad63166bb327573d3327a5` |

Rows removed: the 11 with no supplier, by their codes in the download: `107`, `113`, `115`, `117`, `118`, `119`, `123`, `2`, `3`, `4`, `WC` (shop supplies, ice, a coupon, a wine credit).

Change to every row, approved by the user on 2026-12-24: the letter `I` in front of `item_code` (`100009` is now `I100009`), so that `ingest` reads a code as text and not as a number. No two codes or rows became the same.

Negative sales are real (returns and credits).


# Sample data

## online_retail_5k.csv

The first 5,000 rows of the UCI **Online Retail** dataset, unchanged apart from conversion from Excel to CSV. Used for dev runs, the `/verify` real-run check and the public demo.

- **Source:** Chen, D. (2015). Online Retail [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33
- **Licence:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Columns:** `InvoiceNo`, `StockCode`, `Description` (text), `Quantity` (int), `InvoiceDate` (datetime), `UnitPrice` (float, GBP), `CustomerID`, `Country` (category)

Real mess in these rows (useful for testing the inspector and cleaning):

| Issue | Rows |
|---|---|
| Missing `CustomerID` | 1,205 |
| Missing `Description` | 12 |
| Exact duplicate rows | 79 |
| Cancellations (`InvoiceNo` starts with `C`) | 70 |
| Negative `Quantity` | 72 |
| Zero `UnitPrice` | 12 |

Limit: the rows cover only 2010-12-01 to 2010-12-02, so date trends are thin.

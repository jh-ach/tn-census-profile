# Tennessee Census Profile Over Time

Every headline measure is shown as a time series instead of a single value, and there's an interactive county map.

**Live site: https://jh-ach.github.io/tn-census-profile/**

## Open it
Use the live site above, or clone the repo and double-click `index.html`. It works offline, because all the data is in `data.js`.

- **Map:** hover over a county to switch the whole left side (summary cards and every chart) to that county. Click a county, or pick one from the dropdown, to pin it. Use "Back to Tennessee" to return to the statewide view.
- **Charts:** hover over a chart to see the values for each year. "Show table" lists the numbers, and "Display Sources" hides or shows the source lines.

## What's covered
| Topic | Statewide | Counties |
|---|---|---|
| Population | Annual estimates 1970–2025, plus census counts | Same, 1970–2025 |
| Age, foreign-born, language, mobility, veterans | ACS 1-year 2010–2025, Census 2000–2020 | ACS 5-year 2010–2024, Census |
| Income | CPS 1984–2025 (current and 2025 dollars), Census 1959–1999, ACS | ACS 5-year, Census 2000 (1999 income) |
| Poverty | CPS 1980–2025, ACS | ACS 5-year, Census 2000 |
| Education | Census 1940–2000, ACS | ACS 5-year, Census 2000 |
| Employment, commuting, class of worker | ACS 2010/2011–2025 | ACS 5-year |
| Housing units, tenure, value, rent, vacancy, structure type | Census 1970–2020, unit estimates, ACS | ACS 5-year, Census |
| Health insurance, disability | ACS | ACS 5-year |
| Business (establishments, employees, payroll) | CBP 1986–2023 | CBP 1986–2023 |
| Households, size, living alone, married couples | Census 1970–2020, 1980s estimates, ACS | ACS 5-year, Census |
| Race and Hispanic origin | Census 2000–2020, estimates 2000–2009, ACS | ACS 5-year, Census |

Measures that aren't published for counties (CPS income in real dollars, the 1970–2000 historical housing tables, 1940–2000 education) fall back to the Tennessee chart and say so.

## Rebuild or refresh
No Census API key is needed. Everything is downloaded from data.census.gov's table service and from www2.census.gov files.

```powershell
python -I scripts/download_hist.py      # historical files -> raw/hist, raw/cbp
python -I scripts/fetch_tables.py       # ACS 1-year / decennial / CBP, state + US -> raw/acs
python -I scripts/fetch_counties.py     # county data + boundaries -> raw/county
python -I scripts/build_counties.py     # builds data/*.json, data/*.csv and data.js
```

Downloads are cached, so a rerun only fetches files that are missing. To pick up new releases, delete the matching raw files first.

Outputs in `data/`:
- `tn_census_long.csv`: statewide, one row per series and year.
- `tn_counties_long.csv`: every county.

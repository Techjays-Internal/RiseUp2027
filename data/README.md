# Data

`chennai_daily.csv` is built by `python -m agent.dataset` from public Open-Meteo data
(grid cell 13.11 N, 80.25 E, 12 m; Chennai, India), one row per day from 2024-01-24:

- `actual_*`: Open-Meteo Historical Weather API (ERA5 reanalysis blend), used as the observed value.
- `f1_*` .. `f5_*`: Open-Meteo Previous Runs API, the forecast made 1 to 5 days before the day,
  folded from hourly values (max/min temperature, rain sum, max wind, mean humidity).

Weather data by Open-Meteo.com, licensed CC BY 4.0 (https://open-meteo.com/en/license).

`live/` (not committed) holds the forecast saved each day by the daily sync.

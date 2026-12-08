# Burning-cell analysis

The analysis counts positive cell–time pairs at 12-hour intervals. It uses the trainer's static weather mask. A cell with at least one weather feature available at any timestamp contributes to the denominator at every timestamp. A pair is positive when the satellite export records a detection for that cell and timestamp.

The 2021 analysis uses `cell_y - 1` because it reduced the median distance between reported and matched cell centres from about 4 km to under 1 m. The JSON also includes split counts using the original indices in `split_raw_uncorrected`, matching the trainer at the time of the analysis.

From the repository root, with the weather and satellite CSVs in their default locations:

```bash
python3 ai-modelling/notebooks/exploratory/burning_cell_analysis.py > /tmp/burning-cell-counts.json
```

The default season is November–April. In the 2021 training targets, it retained 735 positive pairs at a rate of 0.0245%. Adding `--season-months 12 1 2 3` selects December–March, which retained 243 positive pairs at a rate of 0.0114%.

For the regional ranking, run the same script with `--from-counts /tmp/burning-cell-counts.json --districts PATH`. This requires Shapely 2 and a WGS84 GeoJSON of the nine CFA districts. The statewide estimate covers the observed grid cells whose centres fall within those districts.

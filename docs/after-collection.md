# After collection ends on January 31, 2027

The collector stops by itself at 04:00 on January 31, 2027, after the last January 30 trips. Until then every result is marked preliminary. These steps turn the preliminary results into final ones. Run every command from the repository root, one at a time, with the data drive connected.

## 1. Check that the collector has finished

```bash
make collector-status
```

The last gap should have the reason `collection_finished`. Then remove the LaunchAgent, the only file the project put outside its folder:

```bash
make collector-stop
```

## 2. Recalculate everything

```bash
make refresh
```

This runs `weather` (downloads the daily weather from Environment Canada), `build` (load all collected data, then build and test the dbt models), `exports` (the CSVs for the dashboard and Power BI), `notebook` (reruns the analysis) and `report` (rewrites the README status, key findings, limits and usable hours, and `docs/memo.md`). It takes several minutes, most of it in the notebook.

Because the build now runs after the collection end, `marts.dim_settings.is_preliminary` is false. Check that the word "Preliminary" is gone:

```bash
grep -n "Preliminary\.\|(preliminary)" README.md docs/memo.md
```

It should print nothing. The dashboard banner disappears with the new exports.

Environment Canada publishes a day's weather a day or two later. `make weather` prints the last day with data: it should be January 30, 2027 or later. If it is earlier, wait a day and run `make refresh` again, otherwise the last days count as days without weather.

The snow day comparison is in the README key findings, the memo and the notebook. It is reported as an effect only with at least the minimum number of snow days (3) and a 95% interval that leaves out zero; otherwise every place says there is no clear snow effect yet.

## 3. Re-check the limits

```bash
make limits-report
```

It shows how many routes, stops and segments have enough data at the current limits (routes 200 timepoint arrivals, stops 200 observed departures, segments 50 observed trips, at most 3 segments per route), and at half and double each limit. With about six weeks of data, many more items pass than in December. Questions to answer:

- Do almost all regularly scheduled routes now pass the route limit? If they would also pass at double the limit, a higher limit makes the ranking more stable at little cost.
- Are the 95% intervals for the 10 worst routes in the notebook (section 1) narrow enough that the ranking order means something?
- Does the segment ranking still show a varied list of routes, with the cap of 3 per route?
- How many snow days are there? `snow_day_min_snowfall_cm` (2 cm) and `min_snow_days` (3) are in the same `vars`. With very few snow days, a lower snowfall limit adds days but makes the comparison less about real snowstorms.

To change a limit, edit only the `vars` in `dbt/dbt_project.yml`, then run `make refresh` again. Nothing else holds the limits.

## 4. Check, commit and push

```bash
make lint
```

```bash
make test
```

```bash
make dashboard-test
```

```bash
make check-dashes
```

Then review and commit the refreshed files (`README.md`, `docs/memo.md`, `notebooks/analysis.ipynb`, `exports/latest/`, and `dbt/dbt_project.yml` if a limit changed):

```bash
git status
```

```bash
git add README.md docs/memo.md notebooks/analysis.ipynb exports/latest dbt/dbt_project.yml
```

```bash
git commit -m "docs: final results for December 15, 2026 to January 30, 2027"
```

```bash
git push
```

GitHub Actions runs the checks on the push. Streamlit Community Cloud redeploys the dashboard from `main` by itself, so the live dashboard shows the final data a few minutes later.

# Sample data

A small slice of real data, so the project works without weeks of collection.

- Routes: 1, 10A, 320, 4, 7A
- Realtime data: 2026-12-17 04:29 to 2026-12-18 01:26, Halifax time
- `static/`: the published schedule, reduced to these routes
- `realtime/`: trip updates, vehicle positions, service alerts and collector gaps
- `weather/`: daily weather at Halifax Stanfield airport from Environment Canada, as published

Load it with `make load-sample`. `make sample` rebuilds this folder, including this file.

The sample is too small to support conclusions about service quality.

## Attribution

Contains information licenced under the Open Government Licence—Halifax.

Licence: [Open Government Licence, Halifax](https://data-hrm.hub.arcgis.com/pages/open-data-licence)

The data was filtered and reformatted for this project. This project is independent and is not endorsed by Halifax Regional Municipality or Halifax Transit.

Weather: based on Environment and Climate Change Canada data.
Licence: [Environment and Climate Change Canada data licence](https://climate.weather.gc.ca/prods_servs/attachment1_e.html).
The weather data is redistributed under the Environment and Climate Change Canada data licence, free of charge. Anyone who uses it from this project accepts the same licence terms.

# Truck Weather Routing

Compares three truck routes by the weather the driver will actually meet, and recommends one. Django API, React and MapLibre front end.

## What it does

1. Finds three different truck routes for the trip, using the truck's size and loaded weight.
2. Places a checkpoint every 10, 25 or 50 miles and works out when the truck reaches each one.
3. Reads the forecast for that place at that hour, and applies the risk table and load rules.
4. Ranks the routes and says in one sentence which rule decided it.
5. Draws a weather heatmap along the corridor with a 0 to 48 hour slider. The truck moves with it.

## Run it

Needs Python 3.12+ and Node 22+.

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                 # add a free OpenRouteService key
set -a && . ./.env && set +a
.venv/bin/python backend/manage.py runserver

cd frontend && npm install && npm run dev   # in a second terminal
```

Open http://localhost:5173.

```sh
.venv/bin/python backend/manage.py test planner
cd frontend && npm test && npm run lint && npm run build
```

## How it fits together

| File in `backend/planner` | Job |
|---|---|
| `risk.py` | The risk table and load rules. Pure functions |
| `ranking.py` | Miles per level, average risk, ranking, and the explanation |
| `routing.py`, `providers/` | Three distinct routes from OpenRouteService, with Valhalla as a backup |
| `naming.py` | Names each route by the cities it passes |
| `weather.py` | Hourly forecasts from Open-Meteo, in batches |
| `service.py` | Puts a plan together |

In `frontend/src`, `map/heatField.ts` paints the heatmap and `map/MapView.tsx` owns the map. The risk rules exist only in the API, so the map and the recommendation cannot disagree.

## Decisions

**Reading the risk table**
- The table leaves gaps (34 to 35 mph) and shares edges (0.25 in/hr). Both are read the cautious way: 34.9 mph is Moderate, and exactly 0.25 in/hr is High.
- "Wind" is sustained wind. Gusts are shown but do not set the level, because the brief gives no gust rule.
- The worst of wind, rain and snow sets the level of a checkpoint.

**Ranking**
- A route with any No Travel miles ranks below every route without them. If all three have some, the app says not to travel.
- After that the order is the brief's: Severe miles, High miles, average risk, travel time.
- Average risk is compared to one decimal. Without that, ten Moderate miles "average" less on a longer route, and a four-hour detour could win over a 0.01 difference.
- Each checkpoint stands for the road halfway to its neighbours, so miles per level add up to the route length.

**Weather at the right time**
- Arrival times use the routing service's own time for each stretch of road, not one average speed for the trip.
- Wind is interpolated between hours. Rain and snow are totals for the hour before their timestamp, so 14:20 uses the 15:00 value.
- Departure is local time at the origin, and each arrival is shown in the timezone of that place.
- A gap in the forecast is an error. It is never treated as calm weather.

**Three routes**
- OpenRouteService gives no alternatives above 100 km. The app asks for the direct route, then for routes through points to each side of it, and drops any that are nearly the same road, double back, or take far longer.
- Two routes that share more than 75% of their road count as one. That limit is relaxed only if fewer than three are left.
- If a lookup fails, the app says other routes may exist, and does not claim there are none. Trying again only asks for what is missing.

**Heatmap**
- MapLibre's heatmap layer adds up nearby points, so many calm readings can look worse than one storm. This one averages them, so a colour always means a real value.
- Each pixel's neighbours are found once per trip. A slider step is then a small weighted sum, with no network request.

**Outside services**
- Timeouts, retries with jitter, caching, and limits on each visitor. Nearby points share one forecast, and the grid gets coarser on very long trips to stay inside Open-Meteo's free limit.

## Limits

- Arrival times assume non-stop driving. The app warns when a trip is over the 11-hour driving limit.
- The truck is a standard 53 ft trailer, 13 ft 6 in high, 33,000 lb empty.
- The cache and visitor limits live in memory, so each server instance has its own. With more traffic they belong in Redis.
- Forecasts reach about two weeks ahead, in the US and Canada.

## Data

Routing: [OpenRouteService](https://openrouteservice.org) by HeiGIT and [Valhalla](https://valhalla.github.io/valhalla/). Weather: [Open-Meteo](https://open-meteo.com) (CC BY 4.0). Place search: [Photon](https://photon.komoot.io). City names: [GeoNames](https://www.geonames.org) (CC BY 4.0). Map: [OpenFreeMap](https://openfreemap.org), © OpenStreetMap contributors.

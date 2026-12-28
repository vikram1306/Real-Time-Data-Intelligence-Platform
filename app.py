"""Streamlit viewer for the local and live earthquake pipeline."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3

import pandas as pd
import requests
import streamlit as st

from src import ingest, load

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Earthquake monitor", page_icon="🌎", layout="wide")


def read_events(db):
    return pd.read_sql_query("""
        SELECT e.event_id, place_name, occurred_at, magnitude, depth_km,
               latitude, longitude, temperature_c, wind_speed_kmh, observed_at, timezone_name
        FROM earthquake_events e LEFT JOIN weather_observations w
        ON e.event_id=w.event_id AND w.observed_at=(
            SELECT MAX(observed_at) FROM weather_observations WHERE event_id=e.event_id)
        WHERE e.event_type='earthquake'
        ORDER BY occurred_at DESC
    """, db)


@st.cache_data
def samples():
    with closing(load.init_db(":memory:")) as db:
        for path in sorted((ROOT / "landing_zone/usgs").rglob("*.geojson")):
            load.load_earthquake_file(db, path)
        for path in (ROOT / "landing_zone/open_meteo").rglob("*.json"):
            if load.WEATHER_FILE_RE.search(path.name):
                load.load_weather_file(db, path)
        return read_events(db)


@st.cache_data(ttl=60, max_entries=2, show_spinner="Fetching USGS events and local weather…")
def recent(feed):
    response = requests.get(ingest.USGS_FEEDS[feed], timeout=10)
    response.raise_for_status()
    now = datetime.now(timezone.utc)
    with TemporaryDirectory() as tmp, closing(load.init_db(":memory:")) as db:
        path = Path(tmp) / "events.geojson"
        ingest.save_json(response.json(), path)
        load.load_earthquake_file(db, path)
        events = read_events(db)
        for i, row in enumerate(events.head(3).itertuples()):
            try:
                weather = requests.get(ingest.OPEN_METEO_URL, params={
                    "latitude": row.latitude, "longitude": row.longitude,
                    "current": "temperature_2m,wind_speed_10m", "timezone": "UTC"
                }, timeout=4)
                weather.raise_for_status()
                # The loader reads the event ID from the filename.
                if not row.event_id.isalnum():
                    continue
                path = Path(tmp) / f"weather_{row.event_id}_{now:%Y%m%dT%H%M%SZ}.json"
                ingest.save_json(weather.json(), path)
                load.load_weather_file(db, path)
            except (requests.RequestException, ValueError, sqlite3.Error):
                continue
        return read_events(db), now.strftime("%d %b %Y, %H:%M UTC")


st.html("""<style>
.stMainBlockContainer{max-width:1240px;padding-top:3.6rem}
[data-testid="stMetric"]{border:1px solid #31465b;border-radius:12px;padding:16px;background:#16283b}
[data-testid="stMetricValue"]{font-weight:650}
h1{letter-spacing:-.04em}
</style><div style="color:#65dccc;font-weight:700;letter-spacing:2px;font-size:12px">EARTH SCIENCE / SEISMIC ACTIVITY</div>""")
st.title("Earthquake monitor")
a,b,c = st.columns([2,2,1], vertical_alignment="bottom")
window = a.selectbox("Live feed", ["Past hour", "Past 24 hours"])
feed = "all_hour" if window == "Past hour" else "all_day"
refresh = b.button("Load / refresh live data", type="primary", width="stretch")
if c.button("Use sample", width="stretch"):
    st.session_state.pop("snapshot", None)
if refresh:
    try:
        events, stamp = recent(feed)
        st.session_state.snapshot = (events, f"USGS · {window} · Retrieved {stamp}")
    except (requests.RequestException, ValueError, sqlite3.Error, KeyError, TypeError, OSError):
        st.warning("Could not refresh USGS data. The previous selection is still displayed.")
if "snapshot" in st.session_state:
    events, label = st.session_state.snapshot
else:
    events, label = samples(), "Bundled sample · November 2026"
st.caption(label + "  ·  Live results cached for 60 seconds  ·  Times in UTC")
left, right = st.columns([2,1])
query = left.text_input("Location", placeholder="Search by region or place").strip()
minimum = right.selectbox("Minimum magnitude", ["All", 0, 1, 2, 3, 4, 5, 6])
rows = events[events.place_name.str.contains(query, case=False, regex=False, na=False)]
if minimum != "All":
    rows = rows[rows.magnitude >= minimum]
if rows.empty:
    st.info("No matching earthquakes. Clear the filters or try a longer feed.")
    st.stop()
def number(value, suffix=""):
    return "—" if pd.isna(value) else f"{value:.1f}{suffix}"
for col, (name, val) in zip(st.columns(4), [
    ("Earthquakes", len(rows)), ("Largest magnitude", number(rows.magnitude.max())),
    ("Median depth", number(rows.depth_km.median(), " km")),
    ("Weather reports", rows.temperature_c.count())
]):
    col.metric(name, val)
left, right = st.columns([3,2])
with left:
    st.subheader("Epicentres")
    points = rows.dropna(subset=["latitude","longitude"]).copy()
    if not points.empty:
        points["radius"] = (points.magnitude.fillna(0).clip(lower=0)+1)*13000
        st.map(points, latitude="latitude", longitude="longitude", size="radius", color="#ff9966", height=325)
    else:
        st.info("Coordinates unavailable.")
with right:
    st.subheader("Magnitude distribution")
    bands = pd.cut(rows.magnitude, [-float("inf"),2,4,5,6,float("inf")],
                   labels=["<2","2–3.9","4–4.9","5–5.9","6+"], right=False)
    counts = bands.value_counts(sort=False)
    st.bar_chart(pd.DataFrame({"Magnitude": counts.index.astype(str), "Events": counts.values}),
                 x="Magnitude", y="Events", color="#65dccc", height=325, sort=False)
st.subheader("Event records")
st.caption("USGS · Weather from Open-Meteo for up to three recent live events at refresh time. Blank readings are unavailable.")
st.dataframe(rows, hide_index=True, width="stretch", column_config={
    "temperature_c":"Temp (°C)", "depth_km":"Depth (km)", "wind_speed_kmh":"Wind (km/h)",
    "occurred_at":"Time (UTC)", "place_name":"Location", "observed_at":"Weather time"})
st.download_button("Download filtered CSV", rows.to_csv(index=False), "earthquakes.csv", "text/csv")
st.markdown("[USGS feeds](https://earthquake.usgs.gov/earthquakes/feed/) · [Weather by Open-Meteo](https://open-meteo.com/)")

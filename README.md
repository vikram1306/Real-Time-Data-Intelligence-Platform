# Earthquake and Weather Intelligence

An earthquake can appear in several overlapping USGS feeds. This pipeline keeps the raw responses, matches weather observations to event locations and updates one SQLite record per event ID. It also tracks each ingestion run.

**Open the Streamlit monitor** to explore epicentres, filter by location and magnitude, and export matching rows. Choose a time window and click Load / refresh live data. Live responses are cached for one minute. Weather is requested for up to three recent locations. The app uses in-memory SQLite and starts with the bundled sample so it works without API keys.

The [static report](dashboard/dashboard.html) is also available. Its saved snapshot contains seven unique events. Only one has a weather observation. The other six appear as missing weather, so you can see the limits of the sample.

## Load the sample and serve the dashboard

For a fresh checkout, open PowerShell in this repository with Python 3.12 installed. Run the first three commands once. On later visits, activate the environment again and start the server.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.port 8504
```

Open [http://127.0.0.1:8504](http://127.0.0.1:8504). Press Ctrl+C in the server terminal to stop it.

## Trace the data

1. [Ingest](src/ingest.py) saves USGS and Open-Meteo responses under `landing_zone/`.
2. [Load](src/load.py) writes places, events, weather observations and run details using the [SQLite schema](sql/create_tables.sql). Loading the same feed again updates existing events.
3. The [dashboard queries](dashboard/queries.sql) describe how the charts group observations. The HTML is a saved report. Loading new records does not regenerate it.

## Collect a fresh sample

After stopping the web server, run these commands with internet access. The weather lookup limit keeps the number of API calls small.

```powershell
python src/ingest.py --landing-dir landing_zone --feed all_hour --max-events 2
python src/load.py --landing-dir landing_zone --db project.db
```

Check the loader summary for event and weather counts. The optional [Spark transformation](src/transform_gold.py) needs a separate Spark and Delta environment.

## Streamlit Community Cloud

Choose branch `main`, entry point `app.py` and Python 3.12. No database service or secrets are needed.

---

Based on [Saras-AI-Institute/Real-Time-Data-Intelligence-Platform](https://github.com/Saras-AI-Institute/Real-Time-Data-Intelligence-Platform).

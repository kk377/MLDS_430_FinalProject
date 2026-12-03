"""Chicago Bike-Share & Weather dashboard (Streamlit).

Reads the dbt mart tables in Snowflake (DIVVY_DB.MARTS) and shows:
  - KPI cards (rides, average duration, member share, rain effect)
  - Rides vs. weather: daily rides + temperature over time, rides vs. temperature scatter
  - Hour x weekday heatmap for members vs. casual riders
  - Station map and top stations

Run from the repo root:
    streamlit run app/streamlit_app.py
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "extract"))
from sf import get_connection  # noqa: E402  (shared Snowflake connection helper)

DB = os.getenv("SNOWFLAKE_DATABASE", "DIVVY_DB")
MARTS = f"{DB}.MARTS"

RIDER_TYPES = ["member", "casual"]
BIKE_TYPES = ["classic_bike", "electric_bike", "electric_scooter"]
DAY_ORDER = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
PRECIP_COLORS = {"Dry": "#E8A33D", "Light rain": "#5B9BD5", "Heavy rain": "#1F4E79", "Snow": "#9E9E9E"}
RIDER_COLORS = {"member": "#1F77B4", "casual": "#E8743B"}

st.set_page_config(page_title="Chicago Bike-Share & Weather", page_icon="🚲", layout="wide")


# ---------------------------------------------------------------- data access
def run_query(sql: str, params: dict | None = None) -> pd.DataFrame:
    conn = get_connection(schema="MARTS")
    try:
        cur = conn.cursor()
        cur.execute(sql, params or {})
        df = cur.fetch_pandas_all()
    finally:
        conn.close()
    df.columns = [c.lower() for c in df.columns]
    return df


@st.cache_data(ttl=3600, show_spinner="Loading daily rides from Snowflake...")
def load_daily() -> pd.DataFrame:
    df = run_query(f"""
        select ride_date, rider_type, bike_type, rides, total_duration_min,
               temp_avg_f, precip_in, snow_in, wind_avg_mph, precip_category, temp_band, is_weekend
        from {MARTS}.FCT_DAILY_RIDES
    """)
    df["ride_date"] = pd.to_datetime(df["ride_date"])
    return df


@st.cache_data(ttl=3600, show_spinner="Loading hourly rides...")
def load_hourly() -> pd.DataFrame:
    df = run_query(f"""
        select ride_date, start_hour, day_name, rider_type, bike_type, rides
        from {MARTS}.FCT_HOURLY_RIDES
    """)
    df["ride_date"] = pd.to_datetime(df["ride_date"])
    return df


def in_list(values: list[str], allowed: list[str]) -> str:
    """Build a safe SQL IN list from values that must come from a fixed allow-list."""
    safe = [v for v in values if v in allowed]
    return ", ".join(f"'{v}'" for v in safe) or "''"


@st.cache_data(ttl=3600, show_spinner="Loading stations...")
def load_stations(start, end, riders: tuple, bikes: tuple) -> pd.DataFrame:
    return run_query(f"""
        select station_id, station_name, latitude, longitude,
               max(capacity)        as capacity,
               sum(rides_started)   as rides_started,
               sum(rides_ended)     as rides_ended
        from {MARTS}.FCT_STATION_DAILY
        where ride_date between %(start)s and %(end)s
          and rider_type in ({in_list(list(riders), RIDER_TYPES)})
          and bike_type in ({in_list(list(bikes), BIKE_TYPES)})
          and latitude is not null
        group by 1, 2, 3, 4
    """, {"start": str(start), "end": str(end)})


# ---------------------------------------------------------------- load + filters
try:
    daily_all = load_daily()
    hourly_all = load_hourly()
except Exception as e:  # show a readable message instead of a stack trace
    st.error(f"Could not load data from Snowflake. Check your .env file and run `dbt build` first.\n\n{e}")
    st.stop()

min_date, max_date = daily_all["ride_date"].min().date(), daily_all["ride_date"].max().date()

with st.sidebar:
    st.header("Filters")
    date_range = st.date_input("Date range", value=(min_date, max_date),
                               min_value=min_date, max_value=max_date)
    start, end = (date_range if isinstance(date_range, (list, tuple)) and len(date_range) == 2
                  else (min_date, max_date))
    riders = st.multiselect("Rider type", RIDER_TYPES, default=RIDER_TYPES)
    bikes_present = [b for b in BIKE_TYPES if b in daily_all["bike_type"].unique()]
    bikes = st.multiselect("Bike type", bikes_present, default=bikes_present)
    st.divider()
    st.caption("Data: Divvy trip data, Divvy GBFS stations, NOAA NCEI daily weather "
               "(Chicago O'Hare). Pipeline: Python → Snowflake → dbt → Streamlit.")

if not riders or not bikes:
    st.warning("Select at least one rider type and one bike type.")
    st.stop()


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    mask = (df["ride_date"].dt.date.between(start, end)
            & df["rider_type"].isin(riders) & df["bike_type"].isin(bikes))
    return df[mask]


daily = apply_filters(daily_all)
hourly = apply_filters(hourly_all)

if daily.empty:
    st.warning("No rides match these filters.")
    st.stop()

# one row per day (weather columns are the same for every rider/bike row of a day)
per_day = (daily.groupby("ride_date")
           .agg(rides=("rides", "sum"),
                temp_avg_f=("temp_avg_f", "first"),
                precip_in=("precip_in", "first"),
                precip_category=("precip_category", "first"),
                is_weekend=("is_weekend", "first"))
           .reset_index())

# ---------------------------------------------------------------- header + KPIs
st.title("🚲 How Weather and Time of Day Shape Chicago Bike-Share")
st.caption(f"Divvy rides from {start:%b %d, %Y} to {end:%b %d, %Y}")

total_rides = int(daily["rides"].sum())
avg_duration = daily["total_duration_min"].sum() / max(total_rides, 1)
member_share = daily.loc[daily["rider_type"] == "member", "rides"].sum() / max(total_rides, 1)
per_day["day_type"] = np.where(per_day["precip_category"] == "Dry", "Dry day", "Rain / snow day")


def wet_day_effect(df: pd.DataFrame) -> float:
    """Temperature-adjusted rain/snow effect.

    Fits rides ~ temperature + weekend + wet_day (least squares) and returns the wet-day
    coefficient as a share of average daily rides. Comparing raw averages is misleading
    because rainy days are mostly warm spring/summer days and dry days include cold winter days.
    """
    d = df.dropna(subset=["temp_avg_f"])
    wet = (d["day_type"] != "Dry day").astype(float)
    if len(d) < 10 or wet.nunique() < 2:
        return np.nan
    X = np.column_stack([np.ones(len(d)), d["temp_avg_f"], d["is_weekend"].astype(float), wet])
    coef, *_ = np.linalg.lstsq(X, d["rides"].to_numpy(dtype=float), rcond=None)
    return coef[3] / d["rides"].mean()


rain_effect = wet_day_effect(per_day)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Total rides", f"{total_rides:,}")
k2.metric("Avg ride duration", f"{avg_duration:.1f} min")
k3.metric("Member share", f"{member_share:.0%}")
k4.metric("Rain / snow effect (temp-adjusted)",
          "n/a" if np.isnan(rain_effect) else f"{rain_effect:+.0%}",
          help="Change in daily rides on days with rain or snow, after controlling for temperature "
               "and weekends (linear regression on daily totals).")

tab_weather, tab_time, tab_stations = st.tabs(["🌦️ Weather", "🕒 Time of day", "📍 Stations"])

# ---------------------------------------------------------------- weather tab
with tab_weather:
    st.subheader("Daily rides follow the temperature")
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_bar(x=per_day["ride_date"], y=per_day["rides"], name="Daily rides",
                marker_color="#9ECAE9", secondary_y=False)
    fig.add_trace(go.Scatter(x=per_day["ride_date"], y=per_day["temp_avg_f"], name="Avg temp (°F)",
                             mode="lines", line=dict(color="#D62728", width=2)), secondary_y=True)
    fig.update_yaxes(title_text="Rides", secondary_y=False)
    fig.update_yaxes(title_text="Avg temperature (°F)", secondary_y=True, showgrid=False)
    fig.update_layout(height=380, margin=dict(t=10, b=10), legend=dict(orientation="h", y=1.08),
                      hovermode="x unified")
    st.plotly_chart(fig, width="stretch")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Rides vs. temperature, by precipitation")
        scatter = px.scatter(per_day, x="temp_avg_f", y="rides", color="precip_category",
                             color_discrete_map=PRECIP_COLORS,
                             category_orders={"precip_category": list(PRECIP_COLORS)},
                             hover_data={"ride_date": "|%b %d, %Y", "precip_in": ":.2f"},
                             labels={"temp_avg_f": "Average temperature (°F)", "rides": "Rides per day",
                                     "precip_category": "Weather", "precip_in": "Precip (in)"})
        fit = per_day.dropna(subset=["temp_avg_f"])
        if len(fit) > 2:
            slope, intercept = np.polyfit(fit["temp_avg_f"], fit["rides"], 1)
            xs = np.linspace(fit["temp_avg_f"].min(), fit["temp_avg_f"].max(), 50)
            scatter.add_trace(go.Scatter(x=xs, y=slope * xs + intercept, mode="lines", name="Linear fit",
                                         line=dict(color="black", dash="dash")))
            st.caption(f"Each 10°F warmer ≈ **{slope * 10:+,.0f} rides per day** (linear fit, "
                       f"r = {fit['temp_avg_f'].corr(fit['rides']):.2f}).")
        scatter.update_layout(height=420, margin=dict(t=10))
        st.plotly_chart(scatter, width="stretch")
    with right:
        st.subheader("Dry vs. wet days at the same temperature")
        bands = per_day.dropna(subset=["temp_avg_f"]).assign(
            temp_band=lambda d: pd.cut(d["temp_avg_f"], [-100, 32, 50, 70, 200],
                                       labels=["< 32°F", "32–49°F", "50–69°F", "70°F+"]))
        by_band = (bands.groupby(["temp_band", "day_type"], observed=True)["rides"]
                   .agg(["mean", "count"]).reset_index()
                   .rename(columns={"mean": "avg_rides", "count": "days"}))
        bar = px.bar(by_band, x="temp_band", y="avg_rides", color="day_type", barmode="group",
                     color_discrete_map={"Dry day": "#E8A33D", "Rain / snow day": "#1F4E79"},
                     hover_data={"days": True, "avg_rides": ":,.0f"},
                     labels={"temp_band": "Average temperature", "avg_rides": "Avg rides per day",
                             "day_type": ""})
        bar.update_layout(height=420, margin=dict(t=10), legend=dict(orientation="h", y=1.08))
        st.plotly_chart(bar, width="stretch")
        st.caption("Raw averages make rainy days look busier because most rain falls in warmer months; "
                   "comparing within each temperature band removes that effect.")

# ---------------------------------------------------------------- time tab
with tab_time:
    st.subheader("When do members and casual riders ride?")
    st.caption("Average rides per hour slot. Members peak at commute hours on weekdays; "
               "casual riders peak on weekend afternoons.")
    n_days = hourly.groupby("day_name")["ride_date"].nunique()
    cols = st.columns(len(riders))
    for col, rider in zip(cols, [r for r in RIDER_TYPES if r in riders]):
        h = hourly[hourly["rider_type"] == rider]
        grid = h.groupby(["day_name", "start_hour"])["rides"].sum().unstack(fill_value=0)
        grid = grid.reindex(index=[d for d in DAY_ORDER if d in grid.index], columns=range(24), fill_value=0)
        grid = grid.div(n_days.reindex(grid.index), axis=0)  # sum -> average per day
        heat = px.imshow(grid, aspect="auto", color_continuous_scale="Blues",
                         labels=dict(x="Hour of day", y="", color="Avg rides"))
        heat.update_layout(title=rider.capitalize(), height=360, margin=dict(t=40, b=10))
        col.plotly_chart(heat, width="stretch")

    st.subheader("Ride share by hour: weekdays vs. weekends")
    hourly = hourly.assign(day_kind=np.where(hourly["day_name"].isin(["Sat", "Sun"]), "Weekend", "Weekday"))
    prof = hourly.groupby(["day_kind", "rider_type", "start_hour"])["rides"].sum().reset_index()
    prof["share"] = prof["rides"] / prof.groupby(["day_kind", "rider_type"])["rides"].transform("sum")
    line = px.line(prof, x="start_hour", y="share", color="rider_type", facet_col="day_kind",
                   color_discrete_map=RIDER_COLORS, markers=True,
                   labels={"start_hour": "Hour of day", "share": "Share of rides", "rider_type": "Rider"})
    line.update_yaxes(tickformat=".0%")
    line.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
    line.update_layout(height=360, margin=dict(t=40))
    st.plotly_chart(line, width="stretch")

# ---------------------------------------------------------------- stations tab
with tab_stations:
    stations = load_stations(start, end, tuple(riders), tuple(bikes))
    if stations.empty:
        st.info("No station rides for these filters.")
    else:
        st.subheader("Where rides start")
        st.caption("Bubble size = rides started. Color = net flow (rides ended − rides started): "
                   "red stations lose bikes, blue stations gain bikes.")
        stations["net_flow"] = stations["rides_ended"] - stations["rides_started"]
        lim = max(stations["net_flow"].abs().quantile(0.95), 1)
        fig_map = px.scatter_map(
            stations, lat="latitude", lon="longitude", size="rides_started", color="net_flow",
            color_continuous_scale="RdBu", range_color=(-lim, lim), size_max=22, zoom=10.5,
            center={"lat": 41.88, "lon": -87.65}, map_style="carto-positron",
            hover_name="station_name",
            hover_data={"rides_started": ":,", "rides_ended": ":,", "capacity": True,
                        "latitude": False, "longitude": False, "net_flow": ":,"},
        )
        fig_map.update_layout(coloraxis_colorbar_title="Net flow", height=600, margin=dict(t=0, b=0, l=0, r=0))
        st.plotly_chart(fig_map, width="stretch")

        st.subheader("Top 15 stations by rides started")
        top = (stations.nlargest(15, "rides_started")
               [["station_name", "rides_started", "rides_ended", "net_flow", "capacity"]]
               .rename(columns={"station_name": "Station", "rides_started": "Rides started",
                                "rides_ended": "Rides ended", "net_flow": "Net flow",
                                "capacity": "Docks"}))
        st.dataframe(top, hide_index=True)

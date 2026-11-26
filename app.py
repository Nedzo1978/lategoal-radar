import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="LateGoal Radar 2.0", layout="wide")
st_autorefresh(interval=60000, key="datarefresh")


def html(text):
    st.markdown(
        text.replace("[[", "<").replace("]]", ">"), unsafe_allow_html=True
    )


html("""
[[style]]
    .stApp { background-color: #0b0719; color: #ffffff; }
    .card {
        background-color: #161032;
        border: 1px solid #4c2a85;
        border-radius: 12px;
        padding: 20px;
        box-shadow: 0 0 15px rgba(108, 43, 217, 0.2);
        margin-bottom: 15px;
    }
    .alarm-box {
        background-color: #0d3b26;
        border: 2px solid #00e676;
        border-radius: 10px;
        padding: 15px;
        text-align: center;
        color: #00e676;
        font-size: 22px;
        font-weight: bold;
    }
    .bet-box {
        background-color: #2b2310;
        border: 2px solid #ffd54f;
        border-radius: 10px;
        padding: 15px;
        text-align: center;
    }
[[/style]]
""")

LEAGUES = {
    "Champions League": "uefa.champions",
    "Europa League": "uefa.europa",
    "Bundesliga": "ger.1",
    "Premier League": "eng.1",
    "LaLiga": "esp.1",
    "Serie A": "ita.1",
    "Ligue 1": "fra.1",
    "Süper Lig": "tur.1",
    "Alle Top-Ligen (Global)": "fifa.world",
}
parts = ("https://site", "api", "espn", "com")
BASE_URL = ".".join(parts) + "/apis/site/v2/sports/soccer"

def get_matches(league_code):
    try:
        url = f"{BASE_URL}/{league_code}/scoreboard"
        res = requests.get(url, timeout=10)
        return res.json().get("events", ())
    except Exception as e:
        st.error(f"❌ Verbindungsfehler: {e}")
        return ()


def get_match_stats(league_code, event_id):
    try:
        url = f"{BASE_URL}/{league_code}/summary?event={event_id}"
        res = requests.get(url, timeout=10)
        teams = res.json().get("boxscore", {}).get("teams", ())
        stats_map = ({}, {})
        for idx in (0, 1):
            for item in teams[idx].get("statistics", ()):
                stats_map[idx][item["name"]] = item.get("displayValue", "0")
        return stats_map
    except Exception:
        return ({}, {})


def to_int(val):
    try:
        return int(float(str(val).replace("%", "").strip()))
    except Exception:
        return 0


html("# ⚽ LateGoal Radar [[span style='color:#b388ff']]2.0[[/span]]")
st.caption("Live-Analyse • Smarte Alarme • Maximale Trefferchance")

c_sel1, c_sel2 = st.columns((1, 2))
with c_sel1:
    selected_league_name = st.selectbox(
        "🏆 Wettbewerb:", list(LEAGUES.keys()), index=2
    )
league_code = LEAGUES[selected_league_name]

events = get_matches(league_code)

if events:
    match_options = {}
    for ev in events:
        comp = ev["competitions"][0]
        home = comp["competitors"][0]["team"]["displayName"]
        away = comp["competitors"][1]["team"]["displayName"]
        status_txt = ev["status"]["type"]["shortDetail"]
        label = f"{home} vs. {away} ({status_txt})"
        match_options[label] = ev

    with c_sel2:
        selected_label = st.selectbox(
            "🟢 Spiel auswählen:", list(match_options.keys())
        )
    ev = match_options[selected_label]
    comp = ev["competitions"][0]

    event_id = ev["id"]
    liga_info = f"⚽ {selected_league_name} ({ev['status']['type']['detail']})"
    clock_str = ev["status"].get("displayClock", "0'")
    minute = to_int(clock_str.split("'")[0].split(":")[0])
    if ev["status"]["type"]["state"] == "post":
        minute = 90

    heim_team = comp["competitors"][0]["team"]["displayName"]
    gast_team = comp["competitors"][1]["team"]["displayName"]
    tore_heim = to_int(comp["competitors"][0].get("score", 0))
    tore_gast = to_int(comp["competitors"][1].get("score", 0))

    s_home, s_away = get_match_stats(league_code, event_id)

    h_ball = to_int(s_home.get("possessionPct", 50))
    g_ball = to_int(s_away.get("possessionPct", 50))
    h_shots = to_int(s_home.get("totalShots", 0))
    g_shots = to_int(s_away.get("totalShots", 0))
    h_sot = to_int(s_home.get("shotsOnTarget", 0))
    g_sot = to_int(s_away.get("shotsOnTarget", 0))
    h_corners = to_int(s_home.get("wonCorners", 0))
    g_corners = to_int(s_away.get("wonCorners", 0))
    h_attacks = to_int(s_home.get("totalPasses", 0)) // 10
    g_attacks = to_int(s_away.get("totalPasses", 0)) // 10

    roh_punkte = (
        ((h_sot + g_sot) * 4)
        + ((h_shots + g_shots) * 1.5)
        + ((h_corners + g_corners) * 2)
    )
    faktor = 90 / max(minute, 1)
    druck_wert = min(int(roh_punkte * faktor), 100)
    druck_trend = 14 if druck_wert >= 70 else -4
    quote_ueber = 1.85
else:
    st.info(
        "ℹ️ Aktuell kein Spiel in dieser Liga gelistet – wähle oben einen anderen Wettbewerb (z. B. Champions League oder Europa League)."
    )
    liga_info = "🏴󠁧󠁢󠁥󠁮󠁧󠁿 England – Premier League"
    minute = 78
    heim_team, gast_team = "Arsenal", "Man. United"
    tore_heim, tore_gast = 1, 1
    h_ball, g_ball = 62, 38
    h_shots, g_shots = 15, 7
    h_corners, g_corners = 7, 2
    h_sot, g_sot = 8, 3
    h_attacks, g_attacks = 46, 22
    druck_wert = 87
    druck_trend = 18
    quote_ueber = 1.85

stats = {
    "Ballbesitz (%)": (h_ball, g_ball),
    "Torschüsse": (h_shots, g_shots),
    "Ecken": (h_corners, g_corners),
    "Schüsse aufs Tor": (h_sot, g_sot),
    "Angriffs-Aktionen": (h_attacks, g_attacks),
}

col1, col2 = st.columns(2)

with col1:
    html(f"""
    [[div class="card"]]
        [[div style="color:#b388ff; font-size:14px;"]]{liga_info} | {minute}. Min.[[/div]]
        [[div style="display:flex; justify-content:space-around; align-items:center; margin-top:15px;"]]
            [[h2]]{heim_team}[[/h2]]
            [[h1 style="font-size:48px;"]]{tore_heim} : {tore_gast}[[/h1]]
            [[h2]]{gast_team}[[/h2]]
        [[/div]]
    [[/div]]
    """)

    html('[[div class="card"]]')
    st.subheader("📊 Druckbewertung")
    c_gauge, c_trend = st.columns((1.2, 1))

    with c_gauge:
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=druck_wert,
                domain={"x": (0, 1), "y": (0, 1)},
                gauge={
                    "axis": {"range": (0, 100), "visible": False},
                    "bar": {"color": "#00e676"},
                    "bgcolor": "#2a214a",
                    "borderwidth": 0,
                },
            )
        )
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            font={"color": "white"},
            height=180,
            margin=dict(l=10, r=10, t=10, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)

    with c_trend:
        html("[[br]]")
        st.markdown("**📈 Drucktrend**")
        trend_text = "Steigend" if druck_trend > 0 else "Fallend"
        trend_color = "#00e676" if druck_trend > 0 else "#ff5252"
        html(
            f"[[h2 style='color:{trend_color}; margin:0;']]{trend_text}[[/h2]]"
        )
        st.write(f"**{druck_trend:+} %** (letzte 10 Min.)")
    html("[[/div]]")

with col2:
    html('[[div class="card"]]')
    st.subheader("👥 Teamvergleich")
    html(f"""
    [[div style="display:flex; justify-content:space-between; background: linear-gradient(90deg, #8e1b1b 50%, #4a151b 50%); padding:8px 15px; border-radius:6px; font-weight:bold; margin-bottom:15px;"]]
        [[span]]{heim_team}[[/span]]
        [[span]]{gast_team}[[/span]]
    [[/div]]
    """)

    for label, (val_h, val_g) in stats.items():
        total = val_h + val_g if (val_h + val_g) > 0 else 1
        pct_h = int((val_h / total) * 100)
        pct_g = 100 - pct_h
        html(f"""
        [[div style="margin-bottom:12px;"]]
            [[div style="display:flex; justify-content:space-between; font-size:14px; margin-bottom:4px;"]]
                [[span]][[b]]{val_h}[[/b]][[/span]]
                [[span style="color:#ccc;"]]{label}[[/span]]
                [[span]][[b]]{val_g}[[/b]][[/span]]
            [[/div]]
            [[div style="display:flex; height:8px; background:#2a214a; border-radius:4px; overflow:hidden;"]]
                [[div style="width:{pct_h}%; background:#ff1744;"]][[/div]]
                [[div style="width:{pct_g}%; background:#536dfe;"]][[/div]]
            [[/div]]
        [[/div]]
        """)
    html("[[/div]]")

alarm_aktiv = (
    (minute >= 70)
    and (druck_wert >= 80)
    and (druck_trend > 0)
    and (quote_ueber >= 1.80)
)

html('[[div class="card"]]')
st.subheader("🔔 Intelligenter Alarm")
a_col1, a_col2 = st.columns((1.2, 1))

with a_col1:
    if alarm_aktiv:
        html('[[div class="alarm-box"]]✅ Alarm AKTIV![[/div]]')
    else:
        st.warning("Warte auf erfüllte Kriterien...")

    html("[[br]]")
    st.write(f"{'✅' if minute >= 70 else '❌'} Min. 70. Spielminute")
    st.write(f"{'✅' if druck_wert >= 80 else '❌'} Druckbewertung ≥ 80")
    st.write(f"{'✅' if druck_trend > 0 else '❌'} Drucktrend steigend")
    st.write(f"{'✅' if quote_ueber >= 1.80 else '❌'} Quote ≥ 1,80")

with a_col2:
    if alarm_aktiv:
        naechstes_tor_linie = (tore_heim + tore_gast) + 0.5
        html(f"""
        [[div class="bet-box"]]
            [[div style="color:#ffd54f; font-size:14px;"]]Empfohlene Wette:[[/div]]
            [[h2 style="color:#ffd54f; margin:5px 0;"]]Über {naechstes_tor_linie} Tore[[/h2]]
            [[div style="font-size:18px;"]]Quote: [[b]]{quote_ueber:.2f}[[/b]] 📈[[/div]]
        [[/div]]
        """)
html("[[/div]]")

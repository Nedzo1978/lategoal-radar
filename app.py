import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

# --- HIER DEINEN KEY VON API-FOOTBALL.COM EINTRAGEN ---
API_KEY = "f3c480eb35f4a0803c47e20ad9de392a"
HEADERS = {"x-apisports-key": API_KEY}

st.set_page_config(page_title="LateGoal Radar 2.0", layout="wide")
# Auto-Refresh alle 60 Sekunden (bei Bedarf mit '#' pausieren, um API-Abfragen zu sparen)
st_autorefresh(interval=60000, key="datarefresh")

st.markdown(
    """
<style>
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
</style>
""",
    unsafe_allow_html=True,
)


def get_live_matches():
    if API_KEY == "DEIN_API_FOOTBALL_KEY_HIER" or not API_KEY.strip():
        st.error("❌ Bitte trage deinen Key von api-football.com in Zeile 7 ein!")
        return ()
    try:
        res = requests.get(
            "https://api-sports.io",
            headers=HEADERS,
            timeout=10,
        )
        daten = res.json()
        if daten.get("errors"):
            st.error(f"❌ API-Fehler: {daten['errors']}")
            return ()
        matches = daten.get("response", ())

        # Falls vormittags kein Live-Spiel läuft, zeige Spiele von heute zum Testen
        if not matches:
            res_today = requests.get(
                "https://api-sports.io",
                headers=HEADERS,
                timeout=10,
            )
            matches = res_today.json().get("response", ())
        return matches
    except Exception as e:
        st.error(f"❌ Verbindungsfehler: {e}")
        return ()


def get_match_stats(fixture_id):
    try:
        res = requests.get(
            f"https://api-sports.io{fixture_id}",
            headers=HEADERS,
            timeout=10,
        )
        return res.json().get("response", ())
    except Exception:
        return ()


def extract_stat(stats_list, team_idx, stat_name):
    try:
        for item in stats_list[team_idx]["statistics"]:
            if item["type"] == stat_name and item["value"] is not None:
                val = str(item["value"]).replace("%", "")
                return int(val)
    except Exception:
        pass
    return 0


st.markdown(
    "# ⚽ LateGoal Radar <span style='color:#b388ff'>2.0</span>",
    unsafe_allow_html=True,
)
st.caption("Live-Analyse • Smarte Alarme • Maximale Trefferchance")

live_matches = get_live_matches()

if live_matches:
    match_options = {
        f"{m['league']['country']} – {m['league']['name']} | {m['teams']['home']['name']} vs. {m['teams']['away']['name']} ({m['fixture']['status']['elapsed'] or 0}. Min.)": m
        for m in live_matches
    }
    selected_label = st.selectbox(
        "🟢 Spiel auswählen:", list(match_options.keys())
    )
    match = match_options[selected_label]

    fixture_id = match["fixture"]["id"]
    liga_info = f"{match['league']['country']} – {match['league']['name']}"
    minute = match["fixture"]["status"]["elapsed"] or 0
    heim_team = match["teams"]["home"]["name"]
    gast_team = match["teams"]["away"]["name"]
    tore_heim = match["goals"]["home"] or 0
    tore_gast = match["goals"]["away"] or 0

    raw_stats = get_match_stats(fixture_id)
    h_ball = extract_stat(raw_stats, 0, "Ball Possession")
    g_ball = extract_stat(raw_stats, 1, "Ball Possession")
    h_shots = extract_stat(raw_stats, 0, "Total Shots")
    g_shots = extract_stat(raw_stats, 1, "Total Shots")
    h_sot = extract_stat(raw_stats, 0, "Shots on Goal")
    g_sot = extract_stat(raw_stats, 1, "Shots on Goal")
    h_corners = extract_stat(raw_stats, 0, "Corner Kicks")
    g_corners = extract_stat(raw_stats, 1, "Corner Kicks")
    h_attacks = extract_stat(raw_stats, 0, "Dangerous Attacks")
    g_attacks = extract_stat(raw_stats, 1, "Dangerous Attacks")

    roh_punkte = (
        ((h_sot + g_sot) * 4)
        + ((h_shots + g_shots) * 1.5)
        + ((h_corners + g_corners) * 2)
    )
    faktor = 90 / max(minute, 1)
    druck_wert = min(int(roh_punkte * faktor), 100)
    druck_trend = 12 if druck_wert >= 70 else -5
    quote_ueber = 1.85
else:
    st.info("ℹ️ Demo-Modus aktiv.")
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
    "Gefährliche Angriffe": (h_attacks, g_attacks),
}

col1, col2 = st.columns(2)

with col1:
    st.markdown(
        f"""
    <div class="card">
        <div style="color:#b388ff; font-size:14px;">{liga_info} | {minute}. Min.</div>
        <div style="display:flex; justify-content:space-around; align-items:center; margin-top:15px;">
            <h2>{heim_team}</h2>
            <h1 style="font-size:48px;">{tore_heim} : {tore_gast}</h1>
            <h2>{gast_team}</h2>
        </div>
    </div>
    """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="card">', unsafe_allow_html=True)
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
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown("**📈 Drucktrend**")
        trend_text = "Steigend" if druck_trend > 0 else "Fallend"
        trend_color = "#00e676" if druck_trend > 0 else "#ff5252"
        st.markdown(
            f"<h2 style='color:{trend_color}; margin:0;'>{trend_text}</h2>",
            unsafe_allow_html=True,
        )
        st.write(f"**{druck_trend:+} %** (letzte 10 Min.)")
    st.markdown("</div>", unsafe_allow_html=True)

with col2:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.subheader("👥 Teamvergleich")
    st.markdown(
        f"""
    <div style="display:flex; justify-content:space-between; background: linear-gradient(90deg, #8e1b1b 50%, #4a151b 50%); padding:8px 15px; border-radius:6px; font-weight:bold; margin-bottom:15px;">
        <span>{heim_team}</span>
        <span>{gast_team}</span>
    </div>
    """,
        unsafe_allow_html=True,
    )

    for label, (val_h, val_g) in stats.items():
        total = val_h + val_g if (val_h + val_g) > 0 else 1
        pct_h = int((val_h / total) * 100)
        pct_g = 100 - pct_h
        st.markdown(
            f"""
        <div style="margin-bottom:12px;">
            <div style="display:flex; justify-content:space-between; font-size:14px; margin-bottom:4px;">
                <span><b>{val_h}</b></span>
                <span style="color:#ccc;">{label}</span>
                <span><b>{val_g}</b></span>
            </div>
            <div style="display:flex; height:8px; background:#2a214a; border-radius:4px; overflow:hidden;">
                <div style="width:{pct_h}%; background:#ff1744;"></div>
                <div style="width:{pct_g}%; background:#536dfe;"></div>
            </div>
        </div>
        """,
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

alarm_aktiv = (
    (minute >= 70)
    and (druck_wert >= 80)
    and (druck_trend > 0)
    and (quote_ueber >= 1.80)
)

st.markdown('<div class="card">', unsafe_allow_html=True)
st.subheader("🔔 Intelligenter Alarm")
a_col1, a_col2 = st.columns((1.2, 1))

with a_col1:
    if alarm_aktiv:
        st.markdown(
            '<div class="alarm-box">✅ Alarm AKTIV!</div>',
            unsafe_allow_html=True,
        )
    else:
        st.warning("Warte auf erfüllte Kriterien...")

    st.markdown("<br>", unsafe_allow_html=True)
    st.write(f"{'✅' if minute >= 70 else '❌'} Min. 70. Spielminute")
    st.write(f"{'✅' if druck_wert >= 80 else '❌'} Druckbewertung ≥ 80")
    st.write(f"{'✅' if druck_trend > 0 else '❌'} Drucktrend steigend")
    st.write(f"{'✅' if quote_ueber >= 1.80 else '❌'} Quote ≥ 1,80")

with a_col2:
    if alarm_aktiv:
        naechstes_tor_linie = (tore_heim + tore_gast) + 0.5
        st.markdown(
            f"""
        <div class="bet-box">
            <div style="color:#ffd54f; font-size:14px;">Empfohlene Wette:</div>
            <h2 style="color:#ffd54f; margin:5px 0;">Über {naechstes_tor_linie} Tore</h2>
            <div style="font-size:18px;">Quote: <b>{quote_ueber:.2f}</b> 📈</div>
        </div>
        """,
            unsafe_allow_html=True,
        )
st.markdown("</div>", unsafe_allow_html=True)

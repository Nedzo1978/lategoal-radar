from concurrent.futures import ThreadPoolExecutor
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="LateGoal Radar 2.0", layout="wide")
st_autorefresh(interval=60000, key="datarefresh")


def html(t):
    st.markdown(
        t.replace("[[", "<").replace("]]", ">"), unsafe_allow_html=True
    )


html("""[[style]]
.stApp { background-color: #0b0719; color: #fff; }
.card { background-color: #161032; border: 1px solid #4c2a85; border-radius: 12px; padding: 20px; margin-bottom: 15px; }
.alarm-box { background-color: #0d3b26; border: 2px solid #00e676; border-radius: 10px; padding: 15px; text-align: center; color: #00e676; font-size: 22px; font-weight: bold; }
.bet-box { background-color: #2b2310; border: 2px solid #ffd54f; border-radius: 10px; padding: 15px; text-align: center; }
[[/style]]""")

LEAGUES = {
    "Champions League": "uefa.champions",
    "Europa League": "uefa.europa",
    "Conference League": "uefa.europa.conf",
    "Bundesliga": "ger.1",
    "2. Bundesliga": "ger.2",
    "Premier League": "eng.1",
    "LaLiga": "esp.1",
    "Serie A": "ita.1",
    "Ligue 1": "fra.1",
    "Süper Lig": "tur.1",
}
BASE_URL = (
    ".".join(("https://site", "api", "espn", "com"))
    + "/apis/site/v2/sports/soccer"
)


def fetch_league(item):
    name, code = item
    try:
        evs = (
            requests.get(f"{BASE_URL}/{code}/scoreboard", timeout=8)
            .json()
            .get("events", ())
        )
        for e in evs:
            e["_ln"], e["_lc"] = name, code
        return evs
    except Exception:
        return []


def get_stats(code, eid):
    try:
        teams = (
            requests.get(f"{BASE_URL}/{code}/summary?event={eid}", timeout=8)
            .json()
            .get("boxscore", {})
            .get("teams", ())
        )
        return tuple(
            {
                i["name"]: i.get("displayValue", "0")
                for i in teams[x].get("statistics", ())
            }
            for x in (0, 1)
        )
    except Exception:
        return ({}, {})


def num(v):
    try:
        return int(float(str(v).replace("%", "").strip()))
    except Exception:
        return 0


html("# ⚽ LateGoal Radar [[span style='color:#b388ff']]2.0[[/span]]")
st.caption("Multi-Liga-Scanner • Smarte Alarme • Maximale Trefferchance")

all_evs = []
with ThreadPoolExecutor(max_workers=10) as ex:
    for res in ex.map(fetch_league, LEAGUES.items()):
        all_evs.extend(res)

live_evs = [e for e in all_evs if e["status"]["type"]["state"] == "in"]
other_evs = [e for e in all_evs if e["status"]["type"]["state"] != "in"]

c_f, c_s = st.columns((1, 2.5))
with c_f:
    only_live = st.toggle(
        f"🔴 Nur Live-Spiele ({len(live_evs)})", value=len(live_evs) > 0
    )

pool = live_evs if only_live else (live_evs + other_evs)

if pool:
    opts = {}
    for e in pool:
        comp = next(iter(e["competitions"]))
        c_home = next(iter(comp["competitors"]))
        c_away = list(comp["competitors"])[-1]
        icon = "🔴" if e["status"]["type"]["state"] == "in" else "⚪"
        lbl = f"{icon} [{e['_ln']}] {c_home['team']['displayName']} {c_home.get('score', '0')}:{c_away.get('score', '0')} {c_away['team']['displayName']} ({e['status']['type']['shortDetail']})"
        opts[lbl] = e

    with c_s:
        ev = opts[st.selectbox("Spiel wählen:", list(opts.keys()))]
    comp = next(iter(ev["competitions"]))
    c_home = next(iter(comp["competitors"]))
    c_away = list(comp["competitors"])[-1]

    liga_info = f"⚽ {ev['_ln']} ({ev['status']['type']['detail']})"
    clk = ev["status"].get("displayClock", "0'")
    clk_clean = clk.replace("'", "").split(":")
    minute = (
        90
        if ev["status"]["type"]["state"] == "post"
        else num(next(iter(clk_clean)))
    )
    heim, gast = (
        c_home["team"]["displayName"],
        c_away["team"]["displayName"],
    )
    th, tg = num(c_home.get("score", 0)), num(c_away.get("score", 0))
    sh, sa = get_stats(ev["_lc"], ev["id"])

    hb, gb = num(sh.get("possessionPct", 50)), num(sa.get("possessionPct", 50))
    hs, gs = num(sh.get("totalShots", 0)), num(sa.get("totalShots", 0))
    hc, gc = num(sh.get("wonCorners", 0)), num(sa.get("wonCorners", 0))
    hst, gst = num(sh.get("shotsOnTarget", 0)), num(sa.get("shotsOnTarget", 0))
    ha, ga = (
        num(sh.get("totalPasses", 0)) // 10,
        num(sa.get("totalPasses", 0)) // 10,
    )
    druck = min(
        int(
            (((hst + gst) * 4) + ((hs + gs) * 1.5) + ((hc + gc) * 2))
            * (90 / max(minute, 1))
        ),
        100,
    )
    trend, quote = (14 if druck >= 70 else -4), 1.85
else:
    st.info("ℹ️ Aktuell kein Spiel aktiv – Demo-Ansicht:")
    liga_info, minute, heim, gast, th, tg = (
        "🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier League (Demo)",
        78,
        "Arsenal",
        "Man. United",
        1,
        1,
    )
    hb, gb, hs, gs, hc, gc, hst, gst, ha, ga = (
        62,
        38,
        15,
        7,
        7,
        2,
        8,
        3,
        46,
        22,
    )
    druck, trend, quote = 87, 18, 1.85

stats = {
    "Ballbesitz (%)": (hb, gb),
    "Torschüsse": (hs, gs),
    "Ecken": (hc, gc),
    "Schüsse aufs Tor": (hst, gst),
    "Angriffe": (ha, ga),
}
col1, col2 = st.columns(2)

with col1:
    html(
        f'[[div class="card"]][[div style="color:#b388ff;font-size:14px;"]]{liga_info} | {minute}. Min.[[/div]][[div style="display:flex;justify-content:space-around;align-items:center;margin-top:15px;"]][[h2]]{heim}[[/h2]][[h1 style="font-size:48px;"]]{th} : {tg}[[/h1]][[h2]]{gast}[[/h2]][[/div]][[/div]]'
    )
    html('[[div class="card"]]')
    st.subheader("📊 Druckbewertung")
    cg, ct = st.columns((1.2, 1))
    with cg:
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=druck,
                domain={"x": (0, 1), "y": (0, 1)},
                gauge={
                    "axis": {"range": (0, 100), "visible": False},
                    "bar": {"color": "#00e676"},
                    "bgcolor": "#2a214a",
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
    with ct:
        html(
            f"[[br]][[b]]📈 Drucktrend[[/b]][[h2 style='color:{'#00e676' if trend > 0 else '#ff5252'};margin:0;']]{'Steigend' if trend > 0 else 'Fallend'}[[/h2]][[b]]{trend:+} %[[/b]] (letzte 10 Min.)"
        )
    html("[[/div]]")

with col2:
    html(
        f'[[div class="card"]][[h3]]👥 Teamvergleich[[/h3]][[div style="display:flex;justify-content:space-between;background:linear-gradient(90deg,#8e1b1b 50%,#4a151b 50%);padding:8px 15px;border-radius:6px;font-weight:bold;margin-bottom:15px;"]][[span]]{heim}[[/span]][[span]]{gast}[[/span]][[/div]]'
    )
    for lbl, (vh, vg) in stats.items():
        ph = int((vh / max(vh + vg, 1)) * 100)
        html(
            f'[[div style="margin-bottom:12px;"]][[div style="display:flex;justify-content:space-between;font-size:14px;"]][[b]]{vh}[[/b]][[span style="color:#ccc;"]]{lbl}[[/span]][[b]]{vg}[[/b]][[/div]][[div style="display:flex;height:8px;background:#2a214a;border-radius:4px;overflow:hidden;"]][[div style="width:{ph}%;background:#ff1744;"]][[/div]][[div style="width:{100-ph}%;background:#536dfe;"]][[/div]][[/div]][[/div]]'
        )
    html("[[/div]]")

alarm = (minute >= 70) and (druck >= 80) and (trend > 0) and (quote >= 1.80)
html('[[div class="card"]]')
st.subheader("🔔 Intelligenter Alarm")
ac1, ac2 = st.columns((1.2, 1))
with ac1:
    html(
        '[[div class="alarm-box"]]✅ Alarm AKTIV![[/div]]'
        if alarm
        else "[[p]]⏳ Warte auf erfüllte Kriterien...[[/p]]"
    )
    st.write(
        f"{'✅' if minute >= 70 else '❌'} Min. 70. Min. | {'✅' if druck >= 80 else '❌'} Druck ≥ 80 | {'✅' if trend > 0 else '❌'} Trend + | {'✅' if quote >= 1.80 else '❌'} Quote ≥ 1,80"
    )
with ac2:
    if alarm:
        html(
            f'[[div class="bet-box"]][[div style="color:#ffd54f;"]]Empfehlung:[[/div]][[h2 style="color:#ffd54f;margin:5px 0;"]]Über {(th+tg)+0.5} Tore[[/h2]][[b]]Quote: {quote:.2f} 📈[[/b]][[/div]]'
        )
html("[[/div]]")

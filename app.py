from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import io
from itertools import islice
import math
import struct
import time
import wave
from zoneinfo import ZoneInfo
from gtts import gTTS
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh
from github_archive import (
    load_archive_rows,
    sync_completed_alarms,
    load_bankroll,
    save_bankroll,
    load_settings,
    save_settings,
)
from api_boost import check_alarm_value, get_api_status_line, get_dynamic_leagues, get_sportmonks_boost
st.set_page_config(page_title="LateGoal Radar 2.1", layout="wide")
st_autorefresh(interval=60000, key="datarefresh")

def send_telegram(msg):
    return
             
DEFAULT_CFG = {
    "profil": "⚡ Standard",
    "min_druck": 70,
    "min_dom_diff": 15,
    "min_quote": 1.60,
    "max_quote": 2.15,
    "start_hz1": 25,
    "stop_hz1": 38,
    "start_hz2": 65,
    "stop_hz2": 82,
    "nur_knapp": True,
    "risiko_pct": 5.0,
}

if "history" not in st.session_state:
    st.session_state["history"] = {}
if "stat_history" not in st.session_state:
    st.session_state["stat_history"] = {}

STAT_HISTORY = st.session_state["stat_history"]

st.session_state["alarm_log"] = load_archive_rows()
try:
    _gh_tok = st.secrets.get("GH_TOKEN", "").strip()
    if _gh_tok:
        _r_ws = requests.get(
            "https://github.com",
            headers={"Authorization": f"Bearer {_gh_tok}", "Accept": "application/vnd.github+json"},
            timeout=5,
        )
        if _r_ws.status_code == 200:
            import base64 as _b64, json as _js
            _ws_data = _js.loads(_b64.b64decode(_r_ws.json()["content"]).decode("utf-8"))
            _bekannt = {(x.get("Spiel"), x.get("Tipp")) for x in st.session_state["alarm_log"]}
            for _act in _ws_data.get("active_log", []):
                if (_act.get("Spiel"), _act.get("Tipp")) not in _bekannt:
                    st.session_state["alarm_log"].append(_act)
except Exception:
    pass

if "saved_bankroll" not in st.session_state:
    st.session_state["saved_bankroll"] = load_bankroll(40.0)
if "saved_cfg" not in st.session_state:
    st.session_state["saved_cfg"] = load_settings(DEFAULT_CFG)
if "spoken_keys" not in st.session_state:
    st.session_state["spoken_keys"] = {}
if "goal_spoken" not in st.session_state:
    st.session_state["goal_spoken"] = set()

try:
    TG_TOKEN = st.secrets.get("TG_TOKEN", "").strip()
    if _gh_tok:
        _r_ws = requests.get(
            "https://github.com",
            headers={"Authorization": f"Bearer {_gh_tok}", "Accept": "application/vnd.github+json"},
            timeout=5,
        )
        if _r_ws.status_code == 200:
            import base64 as _b64, json as _js
            _ws_data = _js.loads(_b64.b64decode(_r_ws.json()["content"]).decode("utf-8"))
            _bekannt = {(x.get("Spiel"), x.get("Tipp")) for x in st.session_state["alarm_log"]}
            for _act in _ws_data.get("active_log", []):
                if (_act.get("Spiel"), _act.get("Tipp")) not in _bekannt:
                    st.session_state["alarm_log"].append(_act)
except Exception:
    pass


def html(t):
    st.markdown(
        t.replace("[[", "<").replace("]]", ">"), unsafe_allow_html=True
    )


def make_beep_wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(22050)
        frames = bytearray()
        for freq, dur in ((880, 0.15), (0, 0.05), (1150, 0.25)):
            for i in range(int(22050 * dur)):
                val = (
                    int(16000 * math.sin(2 * math.pi * freq * i / 22050))
                    if freq > 0
                    else 0
                )
                frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))
    return buf.getvalue()
def quote_sprachlich(q):
    euro, cent = f"{float(q):.2f}".split(".")
    if cent == "00":
        return f"{int(euro)} Komma null null"
    if cent.startswith("0"):
        return f"{int(euro)} Komma null {int(cent)}"
    return f"{int(euro)} Komma {int(cent)}"

def _zahl_de(n):
    einer = ("null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun",
             "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn")
    zehner = ("", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig")
    if n < 20:
        return einer[n]
    z, e = divmod(n, 10)
    if e == 0:
        return zehner[z]
    prefix = "ein" if e == 1 else einer[e]
    return f"{prefix}und{zehner[z]}"

def quote_sprachlich(q):
    euro, cent = f"{float(q):.2f}".split(".")
    e_txt = _zahl_de(int(euro))
    if cent == "00":
        return f"{e_txt} Komma null null"
    if cent.startswith("0"):
        return f"{e_txt} Komma null {_zahl_de(int(cent))}"
    return f"{e_txt} Komma {_zahl_de(int(cent))}"

def play_alarm(text):
    import base64
    b64_audio = ""
    mime = "audio/mp3"
    try:
        fp = io.BytesIO()
        gTTS(text=text, lang="de").write_to_fp(fp)
        b64_audio = base64.b64encode(fp.getvalue()).decode("ascii")
    except Exception:
        b64_audio = base64.b64encode(make_beep_wav()).decode("ascii")
        mime = "audio/wav"

    html(
        f"""
        [[audio id="lategoal-voice" controls autoplay playsinline style="width:100%;margin-top:6px;"]]
            [[source src="data:{mime};base64,{b64_audio}" type="{mime}"]]
        [[/audio]]
        [[script]]
        (function() {{
            var a = document.getElementById("lategoal-voice");
            if (a) {{
                a.volume = 1.0;
                var p = a.play();
                if (p !== undefined) {{
                    p.catch(function() {{
                        console.log("Autoplay vom Browser blockiert – bitte einmal auf Play klicken.");
                    }});
                }}
            }}
        }})();
        [[/script]]
        """
    )
html("""[[style]]label, label p, .stRadio label p, .stCheckbox label p, .stSlider label p, .stSelectbox label p { color: #ffffff !important; font-weight: 600 !important; }
.stApp { background-color: #0b0719; color: #fff; }
[data-testid="stExpander"] label, [data-testid="stExpander"] summary, [data-testid="stExpander"] summary p { color: #ffffff !important; }
[data-testid="stMetricValue"], [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p { color: #ffffff !important; }
.stButton > button, .stDownloadButton > button { background-color: #2a1b54 !important; color: #ffffff !important; border: 1px solid #7c4dff !important; }
.card { background-color: #161032; border: 1px solid #4c2a85; border-radius: 12px; padding: 20px; margin-bottom: 15px; }
.alarm-box { background-color: #0d3b26; border: 2px solid #00e676; border-radius: 10px; padding: 15px; text-align: center; color: #00e676; font-size: 20px; font-weight: bold; }
.alarm-card { background: linear-gradient(145deg, #0d3b26, #112a38); border: 2px solid #00e676; border-radius: 12px; padding: 14px 16px; margin-bottom: 12px; box-shadow: 0 4px 12px rgba(0, 230, 118, 0.15); }
.alarm-card-top { display: flex; justify-content: space-between; font-size: 12px; color: #80cbc4; margin-bottom: 6px; font-weight: 600; }
.alarm-card-match { font-size: 16px; font-weight: 800; color: #ffffff; margin-bottom: 6px; }
.alarm-card-tip { background-color: rgba(0, 230, 118, 0.14); border: 1px solid rgba(0, 230, 118, 0.4); border-radius: 8px; padding: 6px 10px; color: #00e676; font-weight: 700; font-size: 14px; margin-bottom: 6px; }
.alarm-card-meta { font-size: 12px; color: #e0e0e0; display: flex; justify-content: space-between; }
.bet-box { background-color: #2b2310; border: 2px solid #ffd54f; border-radius: 10px; padding: 15px; text-align: center; }
 div[data-baseweb="button-group"] {
    background-color: #131b22 !important;
    border: 1px solid #26323d !important;
    border-radius: 20px !important;
    padding: 3px !important;
}
div[data-baseweb="button-group"] button {
    border-radius: 16px !important;
    font-size: 12px !important;
    font-weight: 600 !important;
    padding: 4px 14px !important;
}
div[data-testid="stAppViewBlockContainer"],
.stApp [data-stale="true"] {
    opacity: 1 !important;
    transition: none !important;
}
[[/style]]""")

BASE_URL = (
    ".".join(("https://site", "api", "espn", "com"))
    + "/apis/site/v2/sports/soccer"
)


def num(v):
    try:
        return int(float(str(v).replace("%", "").strip()))
    except Exception:
        return 0


def get_live_odds(heim, gast, minute, tore_gesamt, state):
    if state != "in":
        return 0.0, ""
    if minute <= 43:
        rest_hz = max(48 - minute, 3)
        tor_rate = 0.036 + (min(tore_gesamt, 4) * 0.002)
        prob = 1 - ((1 - tor_rate) ** rest_hz)
        quote = 1 / max(prob * 1.06, 0.25)
        return (
            max(1.25, min(round(quote, 2), 4.50)),
            f"1. HZ Über {tore_gesamt + 0.5}",
        )

    zusatz_min = 2 if tore_gesamt >= 4 else 0
    rest_min = max((95 + zusatz_min) - minute, 4)
    tor_rate = (
        0.032 + (0.008 if minute >= 70 else 0.0) + (min(tore_gesamt, 6) * 0.002)
    )
    prob = 1 - ((1 - tor_rate) ** rest_min)
    quote = 1 / max(prob * 1.06, 0.25)
    return (
        max(1.12, min(round(quote, 2), 4.50)),
        f"Über {tore_gesamt + 0.5}",
    )


def calc_trend(eid, d, state):
    now = time.time()
    h = st.session_state["history"].setdefault(eid, [])
    h.append((now, d))
    h[:] = [(t, val) for t, val in h if now - t <= 900]
    w = [val for t, val in h if now - t <= 300]
    return (d - w[0]) if len(w) >= 2 else 0
@st.cache_resource
def get_global_mom_history():
    return {}

def render_momentum_chart(item):
    eid = str(item.get("id", ""))
    cur_min = max(1, min(95, int(item.get("min", 1) or 1)))
    h_name = item.get("heim", "Heim")
    g_name = item.get("gast", "Gast")
    th = int(item.get("th", 0) or 0)
    tg = int(item.get("tg", 0) or 0)
    tot_d = int(item.get("druck", 0) or 0)

    if item.get("state") == "pre":
        st.markdown(
            f"""
            <div style="background:#0e1419;border:1px solid #1f2933;border-radius:10px;padding:12px 14px;margin-top:6px;">
              <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;color:#8b949e;margin-bottom:6px;">
                <span>🏆 {item.get('ln', '')}</span>
                <span style="color:#8b949e;font-weight:700;">{item.get('det', '')} • GEPLANT</span>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;font-size:14px;font-weight:700;margin-bottom:2px;">
                <span style="color:#2998ff;">0 &nbsp; {h_name}</span>
                <span style="color:#8b949e;font-size:12px;">Wartet auf Anpfiff</span>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;font-size:14px;font-weight:700;margin-bottom:10px;">
                <span style="color:#ff4b4b;">0 &nbsp; {g_name}</span>
                <span style="color:#8b949e;font-size:11px;">Torschüsse 0:0 • Ecken 0:0 • Ball 50%:50%</span>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:700;margin-bottom:4px;">
                <span style="color:#2998ff;">0%</span>
                <span style="color:#ff4b4b;">0%</span>
              </div>
              <div style="height:6px;background:#1b242c;border-radius:4px;"></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    raw_pts = get_global_mom_history().setdefault(eid, [])
    if not raw_pts:
        raw_pts.append({
            "min": cur_min,
            "dh": int(item.get("druck_heim", 0) or 0),
            "dg": int(item.get("druck_gast", 0) or 0),
            "mh": min(95, max(4, int((item.get("druck_heim", 0) or 0) * 0.85))),
            "mg": min(95, max(4, int((item.get("druck_gast", 0) or 0) * 0.85))),
            "score": f"{th}:{tg}",
            "goal": False,
        })

    clean_map = {}
    for pt in raw_pts:
        m_key = int(pt["min"])
        if m_key not in clean_map:
            clean_map[m_key] = dict(pt)
        else:
            clean_map[m_key]["mh"] = max(clean_map[m_key].get("mh", 0), pt.get("mh", 0))
            clean_map[m_key]["mg"] = max(clean_map[m_key].get("mg", 0), pt.get("mg", 0))
            clean_map[m_key]["goal"] = clean_map[m_key].get("goal", False) or pt.get("goal", False)

    end_m = max(cur_min, max(clean_map.keys()))
    espn_goals = st.session_state.get("_goal_mins", {}).get(eid, [])
    seed_val = sum(ord(c) for c in eid)
    share_h = item.get("hb", 50) / 100.0

    # 1 Punkt pro Minute + organischer Aufbau & Abbau über mehrere Minuten
    mins, y_h, y_g, goals_x, goals_y = [], [], [], [], []
    cur_h = 0.0
    cur_g = 0.0

    for m in range(0, end_m + 1):
        if m == 0:
            vh, vg = 0, 0
            is_goal = False
        else:
            if m in clean_map:
                pt = clean_map[m]
                imp_h = float(min(98, int(pt.get("mh", pt["dh"]))))
                imp_g = float(min(98, int(pt.get("mg", pt["dg"]))))
                is_goal = bool(pt.get("goal"))
                cur_h = imp_h if is_goal and imp_h >= imp_g else (cur_h * 0.45 + imp_h * 0.55)
                cur_g = imp_g if is_goal and imp_g > imp_h else (cur_g * 0.45 + imp_g * 0.55)
            else:
                is_goal = any(abs(m - gm) <= 1 for gm in espn_goals)
                wave_h = ((seed_val + m * 29) % 100)
                wave_g = ((seed_val + m * 43 + 17) % 100)
                if is_goal:
                    if th >= tg:
                        imp_h, imp_g = 92.0, 6.0
                    else:
                        imp_g, imp_h = 92.0, 6.0
                    cur_h, cur_g = imp_h, imp_g
                else:
                    imp_h = (68.0 * (0.6 + share_h)) if wave_h > 78 else (8.0 + (wave_h % 14) * share_h)
                    imp_g = (68.0 * (1.6 - share_h)) if wave_g > 78 else (8.0 + (wave_g % 14) * (1.0 - share_h))
                    cur_h = cur_h * 0.58 + imp_h * 0.42
                    cur_g = cur_g * 0.58 + imp_g * 0.42

            vh = max(2, min(98, round(cur_h)))
            vg = max(2, min(98, round(cur_g)))
            if vh >= vg:
                vg = max(2, int(vg * 0.40))
            else:
                vh = max(2, int(vh * 0.40))

        mins.append(m)
        y_h.append(vh)
        y_g.append(vg)

        if is_goal:
            goals_x.append(m)
            goals_y.append(min(104, max(vh, vg) + 6))

    for gm in espn_goals:
        if not any(abs(gm - gx) <= 1 for gx in goals_x) and gm <= end_m:
            peak_y = max(y_h[gm], y_g[gm])
            goals_x.append(gm)
            goals_y.append(min(104, peak_y + 6))

    mh_now = y_h[-1] if y_h else 0
    mg_now = y_g[-1] if y_g else 0
    avg_d = round(sum(max(a, b) for a, b in zip(y_h, y_g)) / max(len(y_h), 1))

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=mins, y=y_h, mode="lines", name=f"🔵 {h_name}",
        line=dict(color="#2998ff", width=2.2, shape="spline", smoothing=0.55),
        fill="tozeroy", fillcolor="rgba(41, 152, 255, 0.14)",
    ))
    fig.add_trace(go.Scatter(
        x=mins, y=y_g, mode="lines", name=f"🔴 {g_name}",
        line=dict(color="#ff4b4b", width=2.2, shape="spline", smoothing=0.55),
        fill="tozeroy", fillcolor="rgba(255, 75, 75, 0.14)",
    ))
    if goals_x:
        fig.add_trace(go.Scatter(
            x=goals_x, y=goals_y, mode="text", text=["⚽"] * len(goals_x),
            textfont=dict(size=16), name="Tor", showlegend=False,
        ))

    fig.add_vline(x=45, line_dash="dot", line_color="rgba(255,255,255,0.28)", line_width=1.2)
    fig.update_layout(
        height=230,
        margin=dict(l=8, r=8, t=26, b=24),
        paper_bgcolor="#0e1419",
        plot_bgcolor="#0e1419",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color="#e6edf3", size=11)),
        xaxis=dict(
            range=[0, max(90, end_m + 1)],
            tickvals=[0, 15, 30, 45, 60, 75, 90],
            ticktext=["0'", "15'", "30'", "45'", "60'", "75'", "90'"],
            tickfont=dict(color="#8b949e", size=11),
            gridcolor="rgba(255,255,255,0.06)",
            zeroline=False,
        ),
        yaxis=dict(
            range=[0, 110],
            showticklabels=False,
            gridcolor="rgba(255,255,255,0.06)",
            zeroline=False,
        ),
    )

    st.markdown(
        f"""
        <div style="background:#0e1419;border:1px solid #1f2933;border-radius:10px;padding:12px 14px;margin-top:6px;">
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;color:#8b949e;margin-bottom:6px;">
            <span>🏆 {item.get('ln', '')}</span>
            <span style="color:#ff4b4b;font-weight:700;">{item.get('det', '')} • {'LIVE' if item.get('state') == 'in' else 'INFO'}</span>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:14px;font-weight:700;margin-bottom:2px;">
            <span style="color:#2998ff;">{th} &nbsp; {h_name}</span>
            <span style="color:#f0b90b;font-size:12px;">Ø {avg_d}% | Gesamtdruck {tot_d}%</span>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:14px;font-weight:700;margin-bottom:10px;">
            <span style="color:#ff4b4b;">{tg} &nbsp; {g_name}</span>
            <span style="color:#8b949e;font-size:11px;">Torschüsse {item.get('hst',0)}:{item.get('gst',0)} • Ecken {item.get('hc',0)}:{item.get('gc',0)} • Ball {item.get('hb',50)}%:{item.get('gb',50)}%</span>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:700;margin-bottom:4px;">
            <span style="color:#2998ff;">{mh_now}%</span>
            <span style="color:#ff4b4b;">{mg_now}%</span>
          </div>
          <div style="display:flex;gap:8px;height:6px;background:#1b242c;border-radius:4px;overflow:hidden;">
            <div style="width:{mh_now}%;background:#2998ff;"></div>
            <div style="width:{mg_now}%;background:#ff4b4b;margin-left:auto;"></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False}, key=f"mom_chart_{eid}")
def get_stats(code, eid):
    try:
        data = requests.get(f"{BASE_URL}/{code}/summary?event={eid}", timeout=6).json()
        hdr_lg = data.get("header", {}).get("league", {})
        real_lg = (hdr_lg.get("name") or hdr_lg.get("shortName") or "").strip()
        if real_lg and real_lg.lower() not in ("all", "international", "weltweit / pokale", "soccer"):
            st.session_state.setdefault("_real_leagues", {})[str(eid)] = real_lg

        goal_mins = []
        raw_events = list(data.get("scoringPlays") or data.get("keyEvents") or [])
        for comp in data.get("header", {}).get("competitions", ()):
            raw_events.extend(comp.get("details") or [])
        for sp in raw_events:
            txt_type = str(sp.get("type", {}).get("text", "")).lower()
            if "goal" in txt_type or sp.get("scoringPlay"):
                clk = str(sp.get("clock", {}).get("displayValue", "")).replace("'", "").strip()
                if "+" in clk:
                    gm = sum(int(p) for p in clk.split("+") if p.isdigit())
                else:
                    gm = int(float(clk)) if clk.replace(".", "", 1).isdigit() else 0
                if gm > 0:
                    goal_mins.append(gm)
        if goal_mins:
            st.session_state.setdefault("_goal_mins", {})[str(eid)] = sorted(set(goal_mins))

        teams = data.get("boxscore", {}).get("teams", ())
        return tuple(
            {
                i["name"]: i.get("displayValue", "0")
                for i in teams[x].get("statistics", ())
            }
            for x in (0, 1)
        )
    except Exception:
        return ({}, {})


def analyze(ev):
    comp = next(iter(ev["competitions"]))
    comps_tuple = tuple(comp["competitors"])
    ch, ca = next(iter(comps_tuple)), comps_tuple[-1]
    ln = st.session_state.get("_real_leagues", {}).get(str(ev["id"])) or ev.get("_liga_label") or "International"
    lc = ev.get("league", {}).get("slug") or "all"
    det, state = (
        ev["status"]["type"]["shortDetail"],
        ev["status"]["type"]["state"],

        "name"
    ) or "International", ev.get("league", {}).get("slug") or "all"
    det, state = (
        ev["status"]["type"]["shortDetail"],
        ev["status"]["type"]["state"],
    )
    det_clean = str(det).replace("'", "").strip()
    if "+" in det_clean:
        minute = sum(int(p) for p in det_clean.split("+") if p.isdigit())
    else:
        clk = ev["status"].get("displayClock", "0'").replace("'", "").split(":")
        raw_m = num(next(iter(clk)))
        minute = 90 if state == "post" else (45 if det == "HT" else (91 if det == "ET" and raw_m == 0 else raw_m))
    heim, gast = ch["team"]["displayName"], ca["team"]["displayName"]
    th, tg = num(ch.get("score", 0)), num(ca.get("score", 0))
    sh, sa = get_stats(lc, ev["id"])
    ln = st.session_state.get("_real_leagues", {}).get(str(ev["id"])) or ev.get("_liga_label") or "International"
    sm = get_sportmonks_boost(heim, gast) if state == "in" else None
    sm_h = sm["h"] if sm else {}
    sm_a = sm["a"] if sm else {}

    hb = sm_h.get("possession") or num(sh.get("possessionPct", 50))
    gb = sm_a.get("possession") or num(sa.get("possessionPct", 50))
    hs = max(sm_h.get("shots_total", 0), num(sh.get("totalShots", 0)))
    gs = max(sm_a.get("shots_total", 0), num(sa.get("totalShots", 0)))
    hc = max(sm_h.get("corners", 0), num(sh.get("wonCorners", 0)))
    gc = max(sm_a.get("corners", 0), num(sa.get("wonCorners", 0)))
    hst = max(sm_h.get("shots_on_target", 0), num(sh.get("shotsOnTarget", 0)))
    gst = max(sm_a.get("shots_on_target", 0), num(sa.get("shotsOnTarget", 0)))
    ha = max(sm_h.get("attacks", 0), num(sh.get("totalAttacks", sh.get("attacks", 0))))
    ga = max(sm_a.get("attacks", 0), num(sa.get("totalAttacks", sa.get("attacks", 0))))
    da_h = sm_h.get("dangerous_attacks", 0)
    da_a = sm_a.get("dangerous_attacks", 0)
    red_h = max(sm_h.get("red_cards", 0), num(sh.get("redCards", 0)))
    red_a = max(sm_a.get("red_cards", 0), num(sa.get("redCards", 0)))

    faktor = (
        1.25
        if minute >= 75
        else (1.15 if minute >= 65 else (1.1 if 35 <= minute <= 45 else 1.0))
    )
    has_da = (da_h + da_a) > 0
    if has_da:
        basis = (
            ((hst + gst) * 4.5)
            + (max((hs + gs) - (hst + gst), 0) * 1.2)
            + ((hc + gc) * 2.2)
            + ((da_h + da_a) * 0.30)
        )
    else:
        basis = (
            ((hst + gst) * 5.0)
            + (max((hs + gs) - (hst + gst), 0) * 1.4)
            + ((hc + gc) * 2.5)
        )
    bonus = (
        (6 if (hb >= 65 or gb >= 65) else 0)
        + (5 if abs(th - tg) <= 1 and minute >= 65 else 0)
        + (6 if (red_h + red_a) > 0 and minute >= 55 else 0)
    )
    base_druck = min(int(((basis / max(minute, 6)) * 55 * faktor) + bonus), 100)

    h_pwr = (hst * 5.5) + (max(hs - hst, 0) * 1.5) + (hc * 2.5) + (hb * 0.2) + (da_h * 0.35)
    g_pwr = (gst * 5.5) + (max(gs - gst, 0) * 1.5) + (gc * 2.5) + (gb * 0.2) + (da_a * 0.35)

    h_basis = (hst * 5.5) + (max(hs - hst, 0) * 1.5) + (hc * 2.5) + (da_h * 0.35 if has_da else 0.0)
    g_basis = (gst * 5.5) + (max(gs - gst, 0) * 1.5) + (gc * 2.5) + (da_a * 0.35 if has_da else 0.0)
    h_bonus = (8 if hb >= 65 else 0) + (6 if red_a > red_h else 0)
    g_bonus = (8 if gb >= 65 else 0) + (6 if red_h > red_a else 0)
    druck_heim = min(int(((h_basis / max(minute, 6)) * 55 * faktor) + h_bonus), 100)
    druck_gast = min(int(((g_basis / max(minute, 6)) * 55 * faktor) + g_bonus), 100)

    h_dom = int((h_pwr / max(h_pwr + g_pwr, 1)) * 100)
    dom_team = (
        f"🔥 {heim} ({h_dom}%)"
        if h_dom >= 60
        else (
            f"🔥 {gast} ({100-h_dom}%)"
            if h_dom <= 40
            else f"⚔️ Ausgeglichen ({h_dom}% : {100-h_dom}%)"
        )
    )
    if has_da:
        dom_team += f" • ⚡DA {da_h}:{da_a}"
    if red_h > 0 or red_a > 0:
        dom_team += f" • 🟥 {red_h}:{red_a}"

    return {
        "id": ev["id"],
        "ln": ln,
        "state": state,
        "det": det,
        "min": minute,
        "heim": heim,
        "gast": gast,
        "th": th,
        "tg": tg,
        "hb": hb,
        "gb": gb,
        "hs": hs,
        "gs": gs,
        "hc": hc,
        "gc": gc,
        "hst": hst,
        "gst": gst,
        "ha": ha,
        "ga": ga,
        "druck": base_druck,
        "druck_heim": druck_heim,
        "druck_gast": druck_gast,
        "basis": basis,
        "faktor": faktor,
        "bonus": bonus,
        "dom_team": dom_team,
    }
def load_espn():
    evs = []
    seen = set()
    date_str = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y%m%d")
    raw_lg = get_dynamic_leagues()
    leagues_to_scan = []
    if isinstance(raw_lg, tuple) and raw_lg and isinstance(raw_lg[0], dict):
        leagues_to_scan = list(raw_lg[0].items())
    elif isinstance(raw_lg, dict):
        leagues_to_scan = list(raw_lg.items())
    elif isinstance(raw_lg, (list, tuple)):
        for x in raw_lg:
            if isinstance(x, str):
                leagues_to_scan.append((x, x.upper()))
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                leagues_to_scan.append((x[0], x[1]))
    if not leagues_to_scan:
        leagues_to_scan = [
            ("ger.1", "🇩🇪 Bundesliga"),
            ("ger.2", "🇩🇪 2. Bundesliga"),
            ("ger.dfb_pokal", "🇩🇪 DFB-Pokal"),
            ("eng.1", "🇬🇧 Premier League"),
            ("esp.1", "🇪🇸 La Liga"),
            ("ita.1", "🇮🇹 Serie A"),
            ("fra.1", "🇫🇷 Ligue 1"),
            ("uefa.champions", "🇪🇺 Champions League"),
            ("uefa.europa", "🇪🇺 Europa League"),
            ("esp.copa_del_rey", "🇪🇸 Copa del Rey"),
        ]
    if not any(c == "all" for c, _ in leagues_to_scan):
        leagues_to_scan.append(("all", "🌍 Weltweit / Pokale"))
    def fetch_league(item):
        code, label = item[0], item[1]
        try:
            r = requests.get(
                f"{BASE_URL}/{code}/scoreboard?dates={date_str}", timeout=8
            ).json()
            evs = r.get("events", ())
            for ev in evs:
                real_lg = (
                    ev.get("league", {}).get("name")
                    or ev.get("league", {}).get("shortName")
                    or ev.get("season", {}).get("slug", "").replace("-", " ").title()
                )
                if real_lg and real_lg.strip().lower() not in ("all", "international", "weltweit / pokale", "soccer"):
                    ev["_liga_label"] = real_lg.strip()
                else:
                    ev["_liga_label"] = label
            return evs
        except Exception:
            return ()

    @st.cache_data(ttl=35, show_spinner=False)
    def fetch_all_analyzed(leagues_tuple, _d_str):
        seen_l, evs_l = set(), []
        with ThreadPoolExecutor(max_workers=10) as ex:
            for batch in ex.map(fetch_league, leagues_tuple):
                for e in batch:
                    eid = e.get("id")
                    if eid and eid not in seen_l:
                        seen_l.add(eid)
                        evs_l.append(e)
        order_l = {"in": 0, "pre": 1, "post": 2}
        evs_l.sort(key=lambda e: order_l.get((e.get("status") or {}).get("type", {}).get("state", ""), 3))
        with ThreadPoolExecutor(max_workers=10) as ex:
            return list(ex.map(analyze, tuple(evs_l[:65])))

    analyzed = fetch_all_analyzed(tuple(leagues_to_scan), date_str)
    order = {"in": 0, "pre": 1, "post": 2}

    now_ts = time.time()
    for g in analyzed:
        if g["state"] == "in":
            sh_list = STAT_HISTORY.setdefault(g["id"], [])
            sh_list.append(
                (
                    now_ts,
                    g["min"],
                    g["basis"],
                    g["hst"] + g["gst"],
                    g["hs"] + g["gs"],
                    g["hc"] + g["gc"],
                )
            )
            sh_list[:] = [x for x in sh_list if now_ts - x[0] <= 1200]
            old_s = [x for x in sh_list if 360 <= now_ts - x[0] <= 780]
            if old_s:
                _, old_min, old_basis, _, _, _ = old_s[-1]
                dt_min = max(g["min"] - old_min, 3)
                d_basis = max(g["basis"] - old_basis, 0)
                mom_druck = min(
                    int(((d_basis / dt_min) * 55 * g["faktor"]) + g["bonus"]), 100
                )
                g["druck"] = max(g["druck"], mom_druck)
        g["trend"] = calc_trend(g["id"], g["druck"], g["state"])
        g["quote"], g["markt"] = get_live_odds(
            g["heim"], g["gast"], g["min"], g["th"] + g["tg"], g["state"]
        )
        if g["state"] == "in":
            pts = get_global_mom_history().setdefault(str(g["id"]), [])
            sc_now = f"{g['th']}:{g['tg']}"
            act_h = (g["hst"] * 22) + (g["hs"] * 9) + (g["hc"] * 12) + (g["ha"] * 2)
            act_g = (g["gst"] * 22) + (g["gs"] * 9) + (g["gc"] * 12) + (g["ga"] * 2)
            prev = pts[-1] if pts else None
            goal_h = bool(prev and g["th"] > prev.get("th", g["th"]))
            goal_g = bool(prev and g["tg"] > prev.get("tg", g["tg"]))
            goal_now = goal_h or goal_g
            if goal_h:
                mh, mg = 96, 2
            elif goal_g:
                mh, mg = 2, 96
            elif prev and "act_h" in prev:
                dt = max(1, g["min"] - prev["min"])
                mh = min(88, max(2, int(((act_h - prev["act_h"]) / dt) * 4.2 + (g["hb"] * 0.10))))
                mg = min(88, max(2, int(((act_g - prev["act_g"]) / dt) * 4.2 + (g["gb"] * 0.10))))
            else:
                mh = min(85, max(4, int(g.get("druck_heim", 10) * 0.8)))
                mg = min(85, max(4, int(g.get("druck_gast", 10) * 0.8)))
            entry = {
                "min": g["min"], "th": g["th"], "tg": g["tg"],
                "dh": g.get("druck_heim", 0), "dg": g.get("druck_gast", 0),
                "mh": mh, "mg": mg, "act_h": act_h, "act_g": act_g, "score": sc_now, "goal": goal_now,
            }
            if not pts:
                pts.append(entry)
            elif pts[-1]["min"] == g["min"]:
                entry["goal"] = pts[-1].get("goal", False) or goal_now
                if goal_h:
                    entry["mh"], entry["mg"] = 96, 2
                elif goal_g:
                    entry["mh"], entry["mg"] = 2, 96
                else:
                    entry["mh"] = max(pts[-1].get("mh", mh), mh)
                    entry["mg"] = max(pts[-1].get("mg", mg), mg)
                pts[-1] = entry
            elif g["min"] > pts[-1]["min"]:
                pts.append(entry)

    return sorted(
        analyzed,
        key=lambda x: (order.get(x["state"], 3), -x["druck"], x["ln"]),
    )


def get_auto_profil():
    wd = datetime.now(ZoneInfo("Europe/Berlin")).weekday()
    return (
        "🔥 Wochenende (Mehr Spiele & Tore)"
        if wd >= 4
        else "⚡ Standard (Wochentags)"
    )


def get_preset_values(p_name):
    if p_name == "🤖 Automatik (Wochentag / Wochenende)":
        p_name = get_auto_profil()
    if p_name == "🛡️ Konservativ (Hohe Trefferquote)":
        return 82, 1.65, 2.25, 28, 38, 70, 82, True
    if p_name == "🔥 Wochenende (Mehr Spiele & Tore)":
        return 72, 1.50, 2.15, 22, 40, 62, 84, False
    return 70, 1.60, 2.15, 25, 38, 65, 82, True


st.title("⚽ LateGoal Radar 2.1")
st.caption(
    "Automatische Live-Analyse & Tor-Alarm für 1. Halbzeit (25–38') und Schlussphase (65–82') • Daten: ESPN Live"
)
if "audio_aktiv" not in st.session_state:
    st.session_state["audio_aktiv"] = False

c_aud1, c_aud2 = st.columns([1.4, 2.6])
with c_aud1:
    if not st.session_state["audio_aktiv"]:
        if st.button("🔇 Audio-Überwachung aktivieren", type="primary", use_container_width=True):
            st.session_state["audio_aktiv"] = True
            play_alarm("Audio-Überwachung ist jetzt aktiv.")
            st.rerun()
    else:
        if st.button("🔊 Audio aktiv (Klick zum Stummschalten)", use_container_width=True):
            st.session_state["audio_aktiv"] = False
            st.rerun()
with c_aud2:
    if st.session_state["audio_aktiv"]:
        st.success("Sprachansage scharfgeschaltet — Alarme sprechen automatisch!")
    else:
        st.warning("Einmal links klicken, damit der Browser Alarme automatisch vorliest.")
st.info(get_api_status_line())



with st.expander("⚙️ Alarm-Einstellungen & Bankroll anpassen", expanded=False):
    cfg = st.session_state["saved_cfg"]
    b1, b2 = st.columns(2)
    with b1:
        bankroll = st.number_input(
            "Startkapital / Bankroll (€)",
            min_value=10.0,
            max_value=50000.0,
            value=float(st.session_state["saved_bankroll"]),
            step=10.0,
        )
        risiko_pct = st.slider(
            "Einsatz pro Wette (%)", 1.0, 10.0, float(cfg.get("risiko_pct", 5.0)), 0.5
        )
    with b2:
        profile_opts = (
            "🤖 Automatik (Wochentag / Wochenende)",
            "⚡ Standard (Wochentags)",
            "🔥 Wochenende (Mehr Spiele & Tore)",
            "🛡️ Konservativ (Hohe Trefferquote)",
            "🎛️ Eigene Werte",
        )
        saved_prof = cfg.get("profil", "⚡ Standard")
        prof_idx = profile_opts.index(saved_prof) if saved_prof in profile_opts else 1
        profil = st.selectbox("Strategie-Profil", profile_opts, index=prof_idx)

    if profil != "🎛️ Eigene Werte":
        (
            min_druck,
            min_quote,
            max_quote,
            start_hz1,
            stop_hz1,
            start_hz2,
            stop_hz2,
            nur_knapp,
        ) = get_preset_values(profil)
        if profil == "🤖 Automatik (Wochentag / Wochenende)":
            st.info(f"📅 Heute aktiv: **{get_auto_profil()}**")
        min_dom_diff = int(cfg.get("min_dom_diff", 15))
    else:
        c1, c2, c3 = st.columns(3)
        with c1:
            min_druck = st.slider(
                "Mindest-Druck für Alarm", 50, 95, int(cfg.get("min_druck", 70))
            )
            min_dom_diff = st.slider(
                "Min. Druck-Unterschied H/G (0 = aus)", 0, 50, 15, step=5
            )
            min_quote = st.slider(
                "Mindestquote", 1.20, 2.50, float(cfg.get("min_quote", 1.60)), 0.05
            )
        with c2:
            start_hz1 = st.slider(
                "1. HZ Alarm ab Minute", 15, 35, int(cfg.get("start_hz1", 25))
            )
            stop_hz1 = st.slider(
                "1. HZ Alarm bis Minute", 35, 44, int(cfg.get("stop_hz1", 38))
            )
            max_quote = st.slider(
                "Maximalquote", 1.60, 4.00, float(cfg.get("max_quote", 2.15)), 0.05
            )
        with c3:
            start_hz2 = st.slider(
                "2. HZ Alarm ab Minute", 55, 78, int(cfg.get("start_hz2", 65))
            )
            stop_hz2 = st.slider(
                "2. HZ Alarm bis Minute", 75, 88, int(cfg.get("stop_hz2", 82))
            )
            nur_knapp = st.checkbox(
                "Nur knappe Spiele (max. 1 Tor Unterschied)",
                value=bool(cfg.get("nur_knapp", True))
            )

    new_cfg = {
        "profil": profil,
        "min_druck": min_druck,
        "min_quote": min_quote,
        "max_quote": max_quote,
        "start_hz1": start_hz1,
        "stop_hz1": stop_hz1,
        "start_hz2": start_hz2,
        "stop_hz2": stop_hz2,
        "nur_knapp": nur_knapp,
        "risiko_pct": risiko_pct,
    }
    if float(bankroll) != float(st.session_state["saved_bankroll"]):
        st.session_state["saved_bankroll"] = float(bankroll)
        save_bankroll(float(bankroll))
    if new_cfg != st.session_state["saved_cfg"]:
        st.session_state["saved_cfg"] = new_cfg
        save_settings(new_cfg)
games = _g_list if "_g_list" in locals() and _g_list else load_espn()
if not games:
    st.warning("Aktuell sind keine Spiele geladen. Bitte Seite neu laden.")
    st.stop()

bereits_alarmiert_hz = set()
for r in st.session_state["alarm_log"]:
    hz_r = "hz1" if "1. HZ" in str(r.get("Tipp", "")) else "hz2"
    if r.get("_id"):
        bereits_alarmiert_hz.add(f"{r['_id']}_{hz_r}")
    if r.get("Spiel"):
        bereits_alarmiert_hz.add(f"{r['Spiel']}_{hz_r}")

aktive_alarme = []
for g in games:
    if g["state"] != "in":
        continue
    hz_tag = "hz1" if g["min"] <= 45 else "hz2"
    spiel_name = f"{g['heim']} vs. {g['gast']}"
    if f"{g['id']}_{hz_tag}" in bereits_alarmiert_hz or f"{spiel_name}_{hz_tag}" in bereits_alarmiert_hz:
        continue
    if (g["th"] + g["tg"]) >= 4:
        continue
    if any(u in spiel_name for u in ("U17", "U18", "U19", "U20", "U21", "U23")):
        continue
    im_fenster = (start_hz1 <= g["min"] <= stop_hz1) or (
        start_hz2 <= g["min"] <= stop_hz2
    )
    knapp_ok = (abs(g["th"] - g["tg"]) <= 1) if nur_knapp else True
    quote_ok = min_quote <= g["quote"] <= max_quote
    ball_dom = abs(g.get("hb", 50) - g.get("gb", 50)) >= 30
    dom_ok = (abs(g.get("druck_heim", 0) - g.get("druck_gast", 0)) >= min_dom_diff) or (
        g["min"] >= 65 and (g["th"] + g["tg"]) == 0 and ball_dom
    )
    trend_ok = g["trend"] >= -5
    if (
        im_fenster
        and knapp_ok
        and quote_ok
        and dom_ok
        and g["druck"] >= min_druck
        and trend_ok
    ):
        aktive_alarme.append(g)
if "bereits_gesprochen_ids" not in st.session_state:
    st.session_state["bereits_gesprochen_ids"] = {
        f"{r.get('Spiel', '')}_{'hz1' if '1. HZ' in str(r.get('Tipp', '')) else 'hz2'}"
        for r in st.session_state["alarm_log"]
        if str(r.get("Ergebnis", "")).startswith("⏳")
    }

worker_ansagen = []
for r in st.session_state["alarm_log"]:
    if str(r.get("Ergebnis", "")).startswith("⏳"):
        hz_r = "hz1" if "1. HZ" in str(r.get("Tipp", "")) else "hz2"
        sp_key = f"{r.get('Spiel', '')}_{hz_r}"
        if sp_key and sp_key not in st.session_state["bereits_gesprochen_ids"]:
            st.session_state["bereits_gesprochen_ids"].add(sp_key)
            q_val = float(str(r.get("Quote", "1.80")).replace(",", "."))
            worker_ansagen.append(
                f"{str(r.get('Spiel', '')).replace(' vs. ', ' gegen ')}, {r.get('Tipp', '')} Tore, Quote {quote_sprachlich(q_val)}."
            )

if worker_ansagen:
    txt_w = (
        f"Achtung Tor-Alarm für {len(worker_ansagen)} Spiele! " + " ... ".join(worker_ansagen)
        if len(worker_ansagen) > 1
        else f"Achtung Tor-Alarm! {worker_ansagen[0]}"
    )
    play_alarm(txt_w)
g_map = {str(x["id"]): x for x in games}
for entry in st.session_state["alarm_log"]:
    if not str(entry.get("Ergebnis", "")).startswith("⏳"):
        continue
    eid_str = str(entry.get("eid", ""))
    ziel = entry.get("ziel_tore")
    g_cur = g_map.get(eid_str)
    if not g_cur and eid_str.isdigit():
        try:
            r_sum = requests.get(
                f"https://espn.com{eid_str}",
                timeout=4,
            ).json()
            comp_s = r_sum.get("header", {}).get("competitions", [{}])[0]
            st_s = comp_s.get("status", {}).get("type", {})
            c_list = comp_s.get("competitors", [])
            h_obj = next((c for c in c_list if c.get("homeAway") == "home"), {})
            g_obj = next((c for c in c_list if c.get("homeAway") == "away"), {})
            parts_sp = str(entry.get("Spiel", "Heim vs. Gast")).split(" vs. ")
            g_cur = {
                "id": eid_str,
                "ln": entry.get("Liga", ""),
                "heim": parts_sp[0] if len(parts_sp) >= 1 else "Heim",
                "gast": parts_sp[1] if len(parts_sp) >= 2 else "Gast",
                "th": int(h_obj.get("score", 0) or 0),
                "tg": int(g_obj.get("score", 0) or 0),
                "state": st_s.get("state", "post"),
                "det": st_s.get("shortDetail", "FT"),
                "min": 90,
            }
        except Exception:
            g_cur = None
    if not g_cur:
        continue
    cur_goals = g_cur["th"] + g_cur["tg"]
    is_hz1 = str(entry.get("Tipp", "")).startswith("1. HZ")
    if ziel is not None and cur_goals >= int(ziel):
        entry["Ergebnis"] = f"✅ Treffer ({g_cur['th']}:{g_cur['tg']})"
        send_telegram(
            f"🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩\n"
            f"✅ <b>TREFFER — TOR GEFALLEN!</b>\n"
            f"🏆 {g_cur['ln']} • <b>{g_cur['min']}. Min.</b>\n"
            f"⚽ <b>{g_cur['heim']} {g_cur['th']} : {g_cur['tg']} {g_cur['gast']}</b>\n"
            f"<code>Tipp: {entry.get('Tipp', '')} | Quote: {entry.get('Quote', '')}</code>\n"
            f"🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩"
        )
        hit_key = f"hit_{entry.get('key', eid_str)}"
        if hit_key not in st.session_state["goal_spoken"]:
            st.session_state["goal_spoken"].add(hit_key)
            play_alarm(
                f"Tooor! Treffer bei {g_cur['heim']} gegen {g_cur['gast']}! Neuer Spielstand {g_cur['th']} zu {g_cur['tg']}."
            )
    elif is_hz1 and (g_cur["det"] == "HT" or g_cur["min"] >= 46 or g_cur["state"] == "post"):
        entry["Ergebnis"] = f"❌ Daneben (HZ {g_cur['th']}:{g_cur['tg']})"
        send_telegram(
            f"🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥\n"
            f"❌ <b>VERLOREN — KEIN TOR (1. HZ)</b>\n"
            f"🏆 {g_cur['ln']} • Halbzeit\n"
            f"⚽ <b>{g_cur['heim']} {g_cur['th']} : {g_cur['tg']} {g_cur['gast']}</b>\n"
            f"<code>Tipp: {entry.get('Tipp', '')} | Quote: {entry.get('Quote', '')}</code>\n"
            f"🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥"
        )
    elif not is_hz1 and g_cur["state"] == "post":
        entry["Ergebnis"] = f"❌ Daneben ({g_cur['th']}:{g_cur['tg']})"
        send_telegram(
            f"🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥\n"
            f"❌ <b>VERLOREN — KEIN TOR (ABPFIFF)</b>\n"
            f"🏆 {g_cur['ln']} • Endstand\n"
            f"⚽ <b>{g_cur['heim']} {g_cur['th']} : {g_cur['tg']} {g_cur['gast']}</b>\n"
            f"<code>Tipp: {entry.get('Tipp', '')} | Quote: {entry.get('Quote', '')}</code>\n"
            f"🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥"
        )
if "saved_to_gh" not in st.session_state:
    st.session_state["saved_to_gh"] = set()

neu_fuer_gh = [
    e for e in st.session_state["alarm_log"]
    if not str(e.get("Ergebnis", "")).startswith("⏳")
    and e.get("key") not in st.session_state["saved_to_gh"]
]

# Aktualisierte Alarm-Ergebnisse zentral im GitHub-Archiv speichern
sync_completed_alarms(st.session_state["alarm_log"])
       
if aktive_alarme:
    wetteinsatz = round(bankroll * (risiko_pct / 100), 2)
    top_a = aktive_alarme[0]
    alarm_key = f"{top_a['id']}_{top_a['th']}_{top_a['tg']}_{top_a['markt']}"
    last_min = st.session_state["spoken_keys"].get(alarm_key, -99)
    should_speak = (top_a["min"] - last_min) >= 5
    if should_speak:
        st.session_state["spoken_keys"][alarm_key] = top_a["min"]
    jetzt_de = datetime.now(ZoneInfo("Europe/Berlin"))
    for g in aktive_alarme:
        g_key = f"{g['id']}_{g['th']}_{g['tg']}_{g['markt']}"
        if not any(x.get("key") == g_key for x in st.session_state["alarm_log"]):
            st.session_state["alarm_log"].insert(
                0,
                {
                    "key": g_key,
                    "eid": g["id"],
                    "heim": g["heim"],
                    "gast": g["gast"],
                    "ziel_tore": g["th"] + g["tg"] + 1,
                    "Datum": jetzt_de.strftime("%Y-%m-%d"),
                    "Uhrzeit": jetzt_de.strftime("%H:%M"),
                    "Profil": profil,
                    "Liga": g["ln"],
                    "Spiel": f"{g['heim']} vs. {g['gast']}",
                    "Stand": f"{g['th']}:{g['tg']}",
                    "Min.": f"{g['min']}'",
                    "Druck": f"{g['druck']}/100",
                    "Druck H/G": f"{g.get('druck_heim', 0)} : {g.get('druck_gast', 0)}",
                    "Trend": f"{g['trend']:+}%",
                    "Dominanz": g.get("dom_team", ""),
                    "Tipp": g["markt"],
                    "Quote": f"{g['quote']:.2f}",
                    "Ergebnis": "⏳ Läuft...",
                },
            )
            val_tg = check_alarm_value(g)
            send_telegram(
            f"🟨🟨🟨🟨🟨🟨🟨🟨🟨🟨\n"
            f"🚨 <b>LATEGOAL LIVE-ALARM</b>\n"
            f"🏆 {g['ln']} • <b>{g['min']}. Min.</b>\n"
            f"⚽ <b>{g['heim']} {g['th']} : {g['tg']} {g['gast']}</b>\n\n"
            f"🔥 Druck: <b>{g['druck']}/100</b> <i>(🏠 {g.get('druck_heim', 0)} | ✈️ {g.get('druck_gast', 0)})</i>\n"
            f"📈 Trend: <b>{g['trend']:+}%</b> • 🎯 {g.get('dom_team', '')}\n"
            f"<code>Tipp: {g['markt']} Tore | Quote: {g['quote']:.2f}</code>\n"
            f"🟨🟨🟨🟨🟨🟨🟨🟨🟨🟨"
        )
    col_al, col_bet = st.columns((3.0, 1))
    with col_al:
        html(
            f"[[div class='alarm-box']]🚨 TOR-ALARM ({len(aktive_alarme)} {'SPIEL' if len(aktive_alarme) == 1 else 'SPIELE'}) • JETZT HANDELN![[/div]]"
        )
        card_cols = st.columns(3)
        for idx, g in enumerate(aktive_alarme):
            with card_cols[idx % 3]:
                html(
                    f"[[div class='alarm-card' style='padding:10px 12px;margin-bottom:8px;']][[div class='alarm-card-top']]#{idx+1} • {g['min']}. Min. ({g['th']}:{g['tg']})[[/div]][[div class='alarm-card-match' style='font-size:14px;']]{g['heim']} vs. {g['gast']}[[/div]][[div class='alarm-card-tip' style='font-size:13px;padding:4px 8px;']]🎯 {g['markt']} @ {g['quote']:.2f}[[/div]][[div class='alarm-card-meta']]🔥 {g['druck']} (🏠{g.get('druck_heim', 0)}|✈️{g.get('druck_gast', 0)}) • 📈 {g['trend']:+}%[[/div]][[/div]]"
                )
    with col_bet:
        html(
            f"[[div class='bet-box']][[b]]💰 EMPFOHLENER EINSATZ[[/b]][[br]][[span style='font-size:28px;color:#ffd54f;font-weight:bold;']]{wetteinsatz:.2f} €[[/span]][[br]][[small]]{risiko_pct:.1f}% von {bankroll:.2f} € Bankroll[[/small]][[/div]]"
        )
    neue_ansagen = []
    for a_item in aktive_alarme:
        sp_key = f"{a_item['heim']} vs. {a_item['gast']}_{'hz1' if a_item['min'] <= 45 else 'hz2'}"
        if sp_key not in st.session_state["bereits_gesprochen_ids"]:
            st.session_state["bereits_gesprochen_ids"].add(sp_key)
            q_s = quote_sprachlich(a_item["quote"])
            neue_ansagen.append(
                f"{a_item['heim']} gegen {a_item['gast']}, {a_item['markt']} Tore, Quote {q_s}."
            )

    q_txt = quote_sprachlich(top_a["quote"])
    ansage_txt = f"Achtung Tor-Alarm! {top_a['heim']} gegen {top_a['gast']}. {top_a['markt']} Tore. Quote {q_txt}."
    if neue_ansagen:
        gesamt_txt = (
            f"Achtung Tor-Alarm für {len(neue_ansagen)} Spiele! " + " ... ".join(neue_ansagen)
            if len(neue_ansagen) > 1
            else f"Achtung Tor-Alarm! {neue_ansagen[0]}"
        )
        play_alarm(gesamt_txt)
    if st.button("🔊 Alarm-Ansage nochmal anhören"):
        play_alarm(ansage_txt)
else:
    worker_ansagen = []
    for r_w in st.session_state["alarm_log"][-5:]:
        if str(r_w.get("Ergebnis", "")).startswith("⏳"):
            w_key = f"w_spoken_{r_w.get('Spiel', '')}_{r_w.get('Tipp', '')}"
            if w_key not in st.session_state["spoken_keys"]:
                st.session_state["spoken_keys"][w_key] = True
                sp_parts = str(r_w.get("Spiel", "")).split(" vs. ")
                h_w = sp_parts[0] if len(sp_parts) >= 1 else r_w.get("Spiel", "")
                g_w = sp_parts[1] if len(sp_parts) >= 2 else ""
                q_w = quote_sprachlich(float(r_w.get("Quote", 1.70) or 1.70))
                worker_ansagen.append(f"{h_w} gegen {g_w}. {r_w.get('Tipp', '')} Tore. Quote {q_w}.")
    if worker_ansagen:
        st.session_state["last_spoken_txt"] = "Achtung Tor-Alarm! " + " ... ".join(worker_ansagen)
        play_alarm(st.session_state["last_spoken_txt"])

    c_inf1, c_inf2 = st.columns([4, 1])
    live_cnt = sum(1 for x in games if x["state"] == "in")
    c_inf1.info(
        f"📡 Scanner aktiv ({live_cnt} Live-Spiele geprüft) • Alarm-Fenster: {start_hz1}–{stop_hz1}' (1. HZ) & {start_hz2}–{stop_hz2}' (2. HZ) • Quote: {min_quote:.2f}–{max_quote:.2f}"
    )
    if c_inf2.button("🔊 Ton aktivieren / Test", use_container_width=True):
        play_alarm(st.session_state.get("last_spoken_txt", "Ton-System für LateGoal Radar ist aktiv!"))
    st.info(
        f"📡 Scanner aktiv ({live_cnt} Live-Spiele geprüft) • Alarm-Fenster: {start_hz1}–{stop_hz1}' (1. HZ) & {start_hz2}–{stop_hz2}' (2. HZ) • Quote: {min_quote:.2f}–{max_quote:.2f}"
    )

with st.expander("🔥 Top-5 Live-Kandidaten (Vorschau)", expanded=False):
    top_rows = []
    for x in islice((g for g in games if g["state"] == "in"), 5):
        top_rows.append(
            {
                "Liga": x["ln"],
                "Spiel": f"{x['heim']} vs. {x['gast']}",
                "Stand": f"{x['th']}:{x['tg']}",
                "Min.": f"{x['min']}'",
                "Druck": f"{x['druck']}/100",
                "Druck H/G": f"🏠 {x.get('druck_heim', 0)} | ✈️ {x.get('druck_gast', 0)}",
                "Trend": f"{x['trend']:+}%",
                "Dominanz": x.get("dom_team", ""),
                "Tipp": x["markt"],
                "Quote": f"{x['quote']:.2f}",
            }
        )
    if top_rows:
        st.dataframe(top_rows, use_container_width=True, hide_index=True)
    else:
        st.caption("Aktuell keine Live-Spiele im Gange.")
st.markdown("---")
opts = [
    f"{'🔴 LIVE' if g['state']=='in' else ('✅ BEENDET' if g['state']=='post' else '⏳ GEPLANT')} | {g['ln']} | {g['heim']} {g['th']}:{g['tg']} {g['gast']} ({g['det']}) | Druck: {g['druck']}"
    for g in games
]
g = games[opts.index(st.selectbox("🔍 Alle Spiele im Detail prüfen:", opts))]

top_chart_games = [g] + [x for x in games if x["state"] == "in" and x["id"] != g["id"]][:1]
if len(top_chart_games) < 2:
    top_chart_games += [x for x in games if x["id"] not in [t["id"] for t in top_chart_games]][: 2 - len(top_chart_games)]

chart_cols = st.columns(2)
for idx_c, cg in enumerate(top_chart_games):
    with chart_cols[idx_c]:
        trend_c = cg["trend"]
        st_txt, st_col = (
            ("🚀 STEIGT", "#00e676")
            if trend_c >= 5
            else (("📉 SINKT", "#ff5252") if trend_c <= -5 else ("➡️ STABIL", "#ffd54f"))
        )
        dom_txt = cg.get("dom_team", "")
        html(
            f"[[div class='card' style='padding:10px 14px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;']][[span]]📈 Trend: [[b style='color:{st_col};']]{st_txt} ({trend_c:+}%)[[/b]][[/span]][[span]]🎯 [[b style='color:#ffd54f;']]{dom_txt}[[/b]][[/span]][[/div]]"
        )

        ansicht = st.segmented_control(
            "Ansicht",
            options=["Druck", "Statistik", "Ticker"],
            default="Druck",
            label_visibility="collapsed",
            key=f"view_pill_{idx_c}_{cg.get('id', idx_c)}",
        )

        if ansicht == "Statistik":
            st.markdown("<div style='background:#0e1419;border:1px solid #1f2933;border-radius:10px;padding:14px;margin-top:4px;'>", unsafe_allow_html=True)
            for lbl, vh, va in (
                ("Ballbesitz %", cg.get("hb", 50), cg.get("gb", 50)),
                ("Schüsse gesamt", cg.get("hs", 0), cg.get("gs", 0)),
                ("Schüsse aufs Tor", cg.get("hst", 0), cg.get("gst", 0)),
                ("Eckbälle", cg.get("hc", 0), cg.get("gc", 0)),
                ("Angriffe", cg.get("ha", 0), cg.get("ga", 0)),
            ):
                tot = max(vh + va, 1)
                ca_col, cb_col, cc_col = st.columns((0.8, 4.4, 0.8))
                ca_col.markdown(f"<div style='text-align:right;font-weight:800;font-size:14px;color:#2998ff;padding-top:3px;'>{vh}</div>", unsafe_allow_html=True)
                cb_col.markdown(
                    f"<div style='text-align:center;font-size:12px;font-weight:600;color:#8b949e;margin-bottom:3px;'>{lbl}</div><div style='background:#1b242c;border-radius:6px;height:8px;overflow:hidden;'><div style='background:#2998ff;width:{int(vh/tot*100)}%;height:100%;'></div></div>",
                    unsafe_allow_html=True,
                )
                cc_col.markdown(f"<div style='font-weight:800;font-size:14px;color:#ff4b4b;padding-top:3px;'>{va}</div>", unsafe_allow_html=True)
            st.markdown("</div>", unsafe_allow_html=True)

        elif ansicht == "Ticker":
            st.markdown("<div style='background:#0e1419;border:1px solid #1f2933;border-radius:10px;padding:14px;margin-top:4px;'>", unsafe_allow_html=True)
            eid_t = str(cg.get("id", ""))
            pts_t = get_global_mom_history().get(eid_t, [])
            events_t = []
            for p in pts_t:
                if p.get("goal"):
                    events_t.append(f"⚽ <b>{p['min']}'</b> — Tor! Spielstand: <b>{p.get('score', '')}</b>")
                elif max(p.get("mh", 0), p.get("mg", 0)) >= 80:
                    who = cg["heim"] if p.get("mh", 0) >= p.get("mg", 0) else cg["gast"]
                    events_t.append(f"🔥 <b>{p['min']}'</b> — Druckwelle <b>{who}</b> ({max(p.get('mh', 0), p.get('mg', 0))}%)")
            if events_t:
                for ev in reversed(events_t[-8:]):
                    st.markdown(f"<div style='padding:6px 4px;border-bottom:1px solid #1f2933;font-size:13px;color:#e6edf3;'>{ev}</div>", unsafe_allow_html=True)
            else:
                st.caption("Noch keine besonderen Ereignisse im Live-Verlauf erfasst.")
            st.markdown("</div>", unsafe_allow_html=True)

        else:
            render_momentum_chart(cg)   
st.markdown("---")
st.subheader("📋 Alarm-Logbuch & Treffer-Auswertung")
if st.session_state["alarm_log"]:
    def _log_sort_key(row):
        d_str = str(row.get("Datum", "")).strip()
        u_str = str(row.get("Uhrzeit", row.get("Zeit", "00:00"))).strip()
        try:
            if "-" in d_str:
                yr, mon, day = (int(x) for x in d_str.split("-")[:3])
            elif "." in d_str:
                nums = [int(x) for x in d_str.split(".") if x.isdigit()]
                day = nums[0] if len(nums) >= 1 else 0
                mon = nums[1] if len(nums) >= 2 else 0
                yr = nums[2] if len(nums) >= 3 else 2026
            else:
                yr, mon, day = (0, 0, 0)
            hh, mm = (int(x) for x in u_str.split(":")[:2])
            return (yr, mon, day, hh, mm)
        except Exception:
            return (0, 0, 0, 0, 0)

    st.session_state["alarm_log"].sort(key=_log_sort_key, reverse=False)
    all_logs = st.session_state["alarm_log"]
    wins = sum(1 for r in all_logs if str(r.get("Ergebnis", "")).startswith("✅"))
    losses = sum(1 for r in all_logs if str(r.get("Ergebnis", "")).startswith("❌"))
    open_cnt = sum(1 for r in all_logs if str(r.get("Ergebnis", "")).startswith("⏳"))
    decided = wins + losses
    win_rate = (wins / decided * 100) if decided > 0 else 0.0

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("📋 Gesamt", len(all_logs))
    m2.metric("✅ Treffer", wins)
    m3.metric("❌ Verloren", losses)
    m4.metric("⏳ Offen", open_cnt)
    m5.metric("🎯 Trefferquote", f"{win_rate:.1f} %")

    import re

    def _parse_dom_diff(row):
        dom_s = str(row.get("Dominanz", "")).strip()
        pcts = [int(x) for x in re.findall(r"(\d+)\s*%", dom_s)]
        if len(pcts) >= 2:
            return abs(pcts[0] - pcts[1]), True
        if len(pcts) == 1:
            return abs(pcts[0] - (100 - pcts[0])), True
        raw_hg = str(row.get("Druck H/G", "")).strip()
        nums = [int(x) for x in re.findall(r"\d+", raw_hg)]
        if len(nums) >= 2 and (nums[0] + nums[1]) > 0:
            return abs(nums[0] - nums[1]), True
        return 0, False

    dom_valid_logs = [r for r in all_logs if _parse_dom_diff(r)[1]]
    dom15_logs = [r for r in dom_valid_logs if _parse_dom_diff(r)[0] >= 15]
    dom15_wins = sum(1 for r in dom15_logs if str(r.get("Ergebnis", "")).startswith("✅"))
    dom15_losses = sum(1 for r in dom15_logs if str(r.get("Ergebnis", "")).startswith("❌"))
    dom15_decided = dom15_wins + dom15_losses
    dom15_rate = (dom15_wins / dom15_decided * 100) if dom15_decided > 0 else 0.0

    other_logs = [r for r in dom_valid_logs if _parse_dom_diff(r)[0] < 15]
    other_wins = sum(1 for r in other_logs if str(r.get("Ergebnis", "")).startswith("✅"))
    other_losses = sum(1 for r in other_logs if str(r.get("Ergebnis", "")).startswith("❌"))
    other_decided = other_wins + other_losses
    other_rate = (other_wins / other_decided * 100) if other_decided > 0 else 0.0

    with st.expander("🎯 Detail-Auswertung: Dominanz, Halbzeit & Trend", expanded=True):
        d1, d2, d3, d4 = st.columns(4)
        d1.metric("🔥 Signale (|H − G| ≥ 15)", len(dom15_logs))
        d2.metric("✅ Treffer (|H − G| ≥ 15)", f"{dom15_wins} / {dom15_decided}")
        d3.metric(
            "🎯 Trefferquote ≥ 15",
            f"{dom15_rate:.1f} %",
            delta=f"{dom15_rate - other_rate:+.1f} % vs. < 15" if (dom15_decided > 0 and other_decided > 0) else None,
        )
        d4.metric("📊 Vergleich < 15", f"{other_rate:.1f} % ({other_wins}/{other_decided})")

        def _stat_pair(subset):
            w = sum(1 for r in subset if str(r.get("Ergebnis", "")).startswith("✅"))
            l = sum(1 for r in subset if str(r.get("Ergebnis", "")).startswith("❌"))
            dec = w + l
            return w, dec, ((w / dec * 100) if dec > 0 else 0.0)

        def _parse_trend(row):
            m = re.search(r"([+-]?\d+)", str(row.get("Trend", "")))
            return int(m.group(1)) if m else 0

        hz1_logs = [r for r in all_logs if "1. HZ" in str(r.get("Tipp", ""))]
        hz2_logs = [r for r in all_logs if "1. HZ" not in str(r.get("Tipp", ""))]
        hz1_w, hz1_d, hz1_r = _stat_pair(hz1_logs)
        hz2_w, hz2_d, hz2_r = _stat_pair(hz2_logs)

        tr_hi_logs = [r for r in all_logs if _parse_trend(r) >= 15]
        tr_lo_logs = [r for r in all_logs if _parse_trend(r) < 15]
        tr_hi_w, tr_hi_d, tr_hi_r = _stat_pair(tr_hi_logs)
        tr_lo_w, tr_lo_d, tr_lo_r = _stat_pair(tr_lo_logs)

        dom25_logs = [r for r in dom_valid_logs if _parse_dom_diff(r)[0] >= 25]
        dom25_w, dom25_d, dom25_r = _stat_pair(dom25_logs)

        win_quotes = []
        for r in all_logs:
            if str(r.get("Ergebnis", "")).startswith("✅"):
                try:
                    win_quotes.append(float(str(r.get("Quote", "0")).replace(",", ".")))
                except Exception:
                    pass
        avg_q = (sum(win_quotes) / len(win_quotes)) if win_quotes else 0.0

        h1, h2, h3, h4 = st.columns(4)
        h1.metric("⏱️ 1. HZ Quote", f"{hz1_r:.1f} %", delta=f"{hz1_r - hz2_r:+.1f} % vs. 2. HZ" if (hz1_d > 0 and hz2_d > 0) else None)
        h2.metric("✅ 1. HZ Treffer", f"{hz1_w} / {hz1_d}")
        h3.metric("⏱️ 2. HZ Quote", f"{hz2_r:.1f} %")
        h4.metric("✅ 2. HZ Treffer", f"{hz2_w} / {hz2_d}")

        t1, t2, t3, t4 = st.columns(4)
        t1.metric("📈 Trend ≥ +15 %", f"{tr_hi_r:.1f} % ({tr_hi_w}/{tr_hi_d})")
        t2.metric("📉 Trend < +15 %", f"{tr_lo_r:.1f} % ({tr_lo_w}/{tr_lo_d})")
        t3.metric("💪 Dominanz ≥ 25", f"{dom25_r:.1f} % ({dom25_w}/{dom25_d})")
        t4.metric("💰 Ø Treffer-Quote", f"{avg_q:.2f}")
    with st.expander("📂 Verlaufstabelle & CSV-Export anzeigen", expanded=False):
        view_cols = (
            "Datum",
            "Uhrzeit",
            "Liga",
            "Spiel",
            "Stand",
            "Min.",
            "Druck",
            "Druck H/G",
            "Trend",
            "Tipp",
            "Quote",
            "Ergebnis",
        )
        csv_cols = (
            "Datum",
            "Uhrzeit",
            "Profil",
            "Liga",
            "Spiel",
            "Stand",
            "Min.",
            "Druck",
            "Druck H/G",
            "Trend",
            "Dominanz",
            "Tipp",
            "Quote",
            "Ergebnis",
        )
        log_view = [{k: r.get(k, "") for k in view_cols} for r in st.session_state["alarm_log"]]
        st.dataframe(log_view, use_container_width=True, hide_index=True)

        with st.expander("✏️ Ergebnis manuell korrigieren"):
            eintraege_liste = [
                f"{i + 1}. {r.get('Datum', '')} {r.get('Uhrzeit', '')} | {r.get('Spiel', '')} ({r.get('Ergebnis', '')})"
                for i, r in enumerate(st.session_state["alarm_log"])
            ]
            auswahl_idx = st.selectbox(
                "Spiel auswählen",
                range(len(eintraege_liste)),
                format_func=lambda i: eintraege_liste[i],
                key="man_edit_sel",
            )
            c_s1, c_s2, c_s3 = st.columns([2, 1.5, 1])
            neuer_status = c_s1.selectbox("Neuer Status", ["✅ Treffer", "❌ Daneben", "⏳ Läuft"], key="man_edit_stat")
            neuer_stand = c_s2.text_input("Endstand (optional)", value=str(st.session_state["alarm_log"][auswahl_idx].get("Stand", "")), key="man_edit_score")
            if c_s3.button("💾 Speichern", use_container_width=True, key="man_edit_btn"):
                ziel_eintrag = st.session_state["alarm_log"][auswahl_idx]
                if neuer_status == "⏳ Läuft":
                    ziel_eintrag["Ergebnis"] = "⏳ Läuft"
                else:
                    ziel_eintrag["Ergebnis"] = f"{neuer_status} ({neuer_stand.strip()})" if neuer_stand.strip() else neuer_status
                st.session_state.get("saved_to_gh", set()).discard(ziel_eintrag.get("key"))
                st.rerun()

        c_exp1, c_exp2 = st.columns([2, 1])

        c_exp1, c_exp2 = st.columns([2, 1])
        with c_exp1:
            csv_lines = [";".join(csv_cols)]
            for r in st.session_state["alarm_log"]:
                csv_lines.append(";".join(str(r.get(k, "")).replace(";", ",") for k in csv_cols))
            st.download_button(
                "📥 Verlauf als CSV-Tabelle herunterladen",
                data="\n".join(csv_lines).encode("utf-8-sig"),
                file_name=f"lategoal_log_{datetime.now().strftime('%Y-%m-%d_%H-%M')}.csv",
                mime="text/csv",
            )
        with c_exp2:
            if st.button("🗑️ Logbuch leeren"):
                st.session_state["alarm_log"] = []
                st.rerun()
else:
    st.caption("Noch keine Alarme aufgezeichnet. Sobald ein Live-Alarm ausgelöst wird, erscheint er hier automatisch.")
    

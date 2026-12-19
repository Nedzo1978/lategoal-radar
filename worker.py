import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import os
import time
from zoneinfo import ZoneInfo
import requests

GH_TOKEN = os.environ.get("GH_TOKEN", "").strip()
TG_TOKEN = os.environ.get("TG_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()

GITHUB_USER = "Nedzo1978"
GITHUB_REPO = "lategoal-radar"

REPO_BASE = ".".join(("https://api", "github", "com")) + f"/repos/{GITHUB_USER}/{GITHUB_REPO}/contents"
STATE_URL = f"{REPO_BASE}/worker_state.json"
SETTINGS_URL = f"{REPO_BASE}/settings.json"
ARCHIVE_URL = f"{REPO_BASE}/alarme_archiv.csv"

BASE_URL = ".".join(("https://site", "api", "espn", "com")) + "/apis/site/v2/sports/soccer"
CSV_COLS = (
    "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
    "Min.", "Druck", "Druck H/G", "Trend", "Dominanz", "Tipp", "Quote", "Ergebnis"
)

DEFAULT_CFG = {
    "profil": "🎛️ Eigene Werte",
    "min_druck": 82,
    "min_dom_diff": 0,
    "max_dom_diff": 100,
    "max_trend": 100,
    "min_quote": 1.80,
    "max_quote": 2.25,
    "start_hz1": 25,
    "stop_hz1": 40,
    "start_hz2": 70,
    "stop_hz2": 85,
    "nur_knapp": True,
    "risiko_pct": 5.0,
}

EXTRA_LEAGUES = (
    "ger.1", "ger.2", "ger.3", "ger.dfb_pokal", "aut.1", "sui.1",
    "esp.copa_del_rey", "ita.coppa_italia", "eng.5", "por.1", "eng.1",
    "eng.fa", "sco.tennents", "sco.1", "ita.1",
    "esp.1", "fra.1", "tur.1", "tur.2", "ned.1", "ned.2",
    "bel.1", "cze.1", "rou.1", "ksa.1", "isr.1", "ukr.1",
    "chn.1", "bra.1", "usa.1", "uzb.1", "all",
    "fra.coupe_de_france", "uefa.champions", "uefa.europa", "uefa.europa.conf",
)

BLOCKED_LEAGUE_KEYWORDS = (
    "laliga 2", "segunda", "serie b", "chilean", "primera división",
    "argentine", "liga profesional", "u17", "u18", "u19", "u20", "u21", "u23", "women",
    "championship", "a-league", "ligue 2", "greek super league",
    "brazil", "brasileir", "colomb", "peruvian", "ecuador", "uruguay",
    "paraguay", "boliv", "venezuel", "conmebol", "libertadores", "sudamericana",
    "mexic", "liga mx", "j.league", "j1 league", "indian super league"
)



def gh_headers():
    return {"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json"}


def gh_get_json(url, fallback):
    if not GH_TOKEN:
        return fallback, None
    try:
        r = requests.get(url, headers=gh_headers(), timeout=8)
        if r.status_code == 200:
            data = r.json()
            raw = base64.b64decode(data["content"]).decode("utf-8")
            return json.loads(raw), data.get("sha")
    except Exception:
        pass
    return fallback, None


def gh_put_json(url, obj, sha, msg):
    if not GH_TOKEN:
        return
    payload = {
        "message": msg,
        "content": base64.b64encode(json.dumps(obj, ensure_ascii=False).encode("utf-8")).decode("ascii"),
    }
    if sha:
        payload["sha"] = sha
    try:
        requests.put(url, headers=gh_headers(), json=payload, timeout=10)
    except Exception:
        pass


def send_telegram(msg):
    if TG_TOKEN and TG_CHAT_ID:
        try:
            tg_url = ".".join(("https://api", "telegram", "org")) + f"/bot{TG_TOKEN}/sendMessage"
            requests.post(
                tg_url,
                json={"chat_id": TG_CHAT_ID, "text": msg, "parse_mode": "HTML"},
                timeout=5,
            )
        except Exception:
            pass


def num(v):
    try:
        return int(float(str(v).replace("%", "").strip()))
    except Exception:
        return 0


def get_live_odds(minute, tore_gesamt, state):
    if state != "in":
        return 0.0, ""
    if minute <= 43:
        rest_hz = max(48 - minute, 3)
        tor_rate = 0.036 + (min(tore_gesamt, 4) * 0.002)
        prob = 1 - ((1 - tor_rate) ** rest_hz)
        quote = 1 / max(prob * 1.06, 0.25)
        return max(1.25, min(round(quote, 2), 4.50)), f"1. HZ Über {tore_gesamt + 0.5}"
    zusatz_min = 2 if tore_gesamt >= 4 else 0
    rest_min = max((95 + zusatz_min) - minute, 4)
    tor_rate = 0.032 + (0.008 if minute >= 70 else 0.0) + (min(tore_gesamt, 6) * 0.002)
    prob = 1 - ((1 - tor_rate) ** rest_min)
    quote = 1 / max(prob * 1.06, 0.25)
    return max(1.12, min(round(quote, 2), 4.50)), f"Über {tore_gesamt + 0.5}"


def _clean_league_name(ev, fallback="International"):
    lg = ev.get("league") or {}
    raw_name = (lg.get("name") or lg.get("shortName") or "").strip()
    generic = {"", "all", "international", "weltweit / pokale", "soccer"}
    if raw_name.lower() not in generic:
        return raw_name
    slug = (lg.get("slug") or ev.get("season", {}).get("slug") or "").strip()
    if slug and slug.lower() not in generic:
        return slug.replace(".", " ").replace("_", " ").replace("-", " ").title()
    return fallback


def fetch_board_raw(code, date_str=None):
    try:
        url = f"{BASE_URL}/{code}/scoreboard" + (f"?dates={date_str}" if date_str else "")
        data = requests.get(url, timeout=6).json()
        board_lg = next(iter(data.get("leagues", ())), {})
        board_name = (board_lg.get("name") or board_lg.get("shortName") or "").strip()
        evs = data.get("events", ())
        for ev in evs:
            ev["_liga_label"] = _clean_league_name(ev, fallback=board_name or code)
        return evs, data.get("leagues", ())
    except Exception:
        return (), ()


def analyze_ev(ev):
    comp = next(iter(ev["competitions"]))
    cs = tuple(comp["competitors"])
    ch, ca = cs[0], cs[-1]
    ln = ev.get("_liga_label") or "International"
    lc = ev.get("league", {}).get("slug") or "all"
    det, state = ev["status"]["type"]["shortDetail"], ev["status"]["type"]["state"]
    det_clean = str(det).replace("'", "").strip()
    if "+" in det_clean:
        minute = sum(int(p) for p in det_clean.split("+") if p.isdigit())
    else:
        clk = ev["status"].get("displayClock", "0'").replace("'", "").split(":")
        minute = 90 if state == "post" else (45 if det == "HT" else num(next(iter(clk))))
    heim, gast = ch["team"]["displayName"], ca["team"]["displayName"]
    th, tg = num(ch.get("score", 0)), num(ca.get("score", 0))
    sh, sa = {}, {}
    if state == "in":
        try:
            sum_data = requests.get(f"{BASE_URL}/{lc}/summary?event={ev['id']}", timeout=6).json()
            hdr_lg = sum_data.get("header", {}).get("league", {})
            real_ln = (hdr_lg.get("name") or hdr_lg.get("shortName") or "").strip()
            if real_ln and real_ln.lower() not in ("all", "international", "weltweit / pokale", "soccer"):
                ln = real_ln
            teams = sum_data.get("boxscore", {}).get("teams", ())
            sh = {i["name"]: i.get("displayValue", "0") for i in teams[0].get("statistics", ())}
            sa = {i["name"]: i.get("displayValue", "0") for i in teams[1].get("statistics", ())}
        except Exception:
            pass
    hb, gb = num(sh.get("possessionPct", 50)), num(sa.get("possessionPct", 50))
    hs, gs = num(sh.get("totalShots", 0)), num(sa.get("totalShots", 0))
    hc, gc = num(sh.get("wonCorners", 0)), num(sa.get("wonCorners", 0))
    hst, gst = num(sh.get("shotsOnTarget", 0)), num(sa.get("shotsOnTarget", 0))
    sot_ges = hst + gst
    daneben = max((hs + gs) - sot_ges, 0)
    basis = (sot_ges * 5.5) + (daneben * 1.5) + ((hc + gc) * 2.5)
    tempo = basis / max(minute, 6)
    diff = abs(th - tg)
    faktor = 1.15 if diff == 0 else (1.10 if diff == 1 else (0.75 if diff >= 3 else 1.0))
    bonus = 8 if max(hb, gb) >= 65 else 0
    druck = min(int((tempo * 55 * faktor) + bonus), 100)
    h_pwr = (hst * 5.5) + (max(hs - hst, 0) * 1.5) + (hc * 2.5) + (hb * 0.2)
    g_pwr = (gst * 5.5) + (max(gs - gst, 0) * 1.5) + (gc * 2.5) + (gb * 0.2)
    druck_heim = min(int(((h_pwr / max(minute, 6)) * 55 * faktor) + (8 if hb >= 65 else 0)), 100)
    druck_gast = min(int(((g_pwr / max(minute, 6)) * 55 * faktor) + (8 if gb >= 65 else 0)), 100)
    h_dom = int((h_pwr / max(h_pwr + g_pwr, 1)) * 100)
    dom_team = (
        f"🔥 {heim} ({h_dom}%)"
        if h_dom >= 60
        else (f"🔥 {gast} ({100 - h_dom}%)" if h_dom <= 40 else f"⚔️ Ausgeglichen ({h_dom}% : {100 - h_dom}%)")
    )
    dom_diff = abs(h_dom - (100 - h_dom))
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
        "druck": druck,
        "druck_heim": druck_heim,
        "druck_gast": druck_gast,
        "basis": basis,
        "faktor": faktor,
        "bonus": bonus,
        "dom_team": dom_team,
        "dom_diff": dom_diff,
    }


def append_archive(rows):
    if not rows or not GH_TOKEN:
        return
    r = requests.get(ARCHIVE_URL, headers=gh_headers(), timeout=8)
    if r.status_code == 200:
        data = r.json()
        raw = base64.b64decode(data["content"]).decode("utf-8-sig")
        sha = data.get("sha")
    else:
        raw, sha = ",".join(CSV_COLS) + "\n", None
    lines = [raw if raw.endswith("\n") else raw + "\n"]
    for item in rows:
        vals = [str(item.get(c, "")).replace(",", " ").replace(";", " ") for c in CSV_COLS]
        lines.append(",".join(vals) + "\n")
    payload = {
        "message": f"24/7 Worker: +{len(rows)} Alarme",
        "content": base64.b64encode("".join(lines).encode("utf-8")).decode("ascii"),
    }
    if sha:
        payload["sha"] = sha
    requests.put(ARCHIVE_URL, headers=gh_headers(), json=payload, timeout=10)
def run_once(cfg, state_obj):
    tz_de = ZoneInfo("Europe/Berlin")
    now_de = datetime.now(tz_de)
    dates_check = (now_de.strftime("%Y%m%d"), (now_de - timedelta(days=1)).strftime("%Y%m%d"))

    seen, all_evs, active_slugs = set(), [], set(EXTRA_LEAGUES)
    for d_s in dates_check:
        evs_all, lgs_all = fetch_board_raw("all", d_s)
        for lg in lgs_all:
            sl = (lg.get("slug") or "").strip()
            ln_chk = (lg.get("name") or sl).lower()
            if sl and not any(x in ln_chk for x in BLOCKED_LEAGUE_KEYWORDS):
                active_slugs.add(sl)
        for ev in evs_all:
            nm = f"{ev.get('name', '')} {ev.get('_liga_label', '')}".lower()
            if not any(x in nm for x in BLOCKED_LEAGUE_KEYWORDS) and ev["id"] not in seen:
                seen.add(ev["id"])
                all_evs.append(ev)

    tasks = [(sl, d_s) for sl in active_slugs if sl != "all" for d_s in dates_check]
    with ThreadPoolExecutor(max_workers=12) as ex:
        for board, _ in ex.map(lambda p: fetch_board_raw(p[0], p[1]), tasks):
            for ev in board:
                nm = f"{ev.get('name', '')} {ev.get('_liga_label', '')}".lower()
                if any(x in nm for x in BLOCKED_LEAGUE_KEYWORDS):
                    continue
                if ev["id"] not in seen:
                    seen.add(ev["id"])
                    all_evs.append(ev)
    live_raw = [e for e in all_evs if e["status"]["type"]["state"] == "in"]
    with ThreadPoolExecutor(max_workers=10) as ex:
        analyzed = list(ex.map(analyze_ev, live_raw))

    now_ts = time.time()
    hist = state_obj.setdefault("hist", {})
    for k in list(hist.keys()):
        hist[k] = [x for x in hist[k] if now_ts - x["t"] <= 1200]
        if not hist[k]:
            del hist[k]

    by_id = {g["id"]: g for g in analyzed}
    active_log = state_obj.setdefault("active_log", [])
    completed = []
    still_open = []
    for row in active_log:
        gm = by_id.get(row["_eid"])
        if not gm:
            try:
                r_ev = requests.get(f"{BASE_URL}/all/summary?event={row['_eid']}", timeout=5).json()
                comp_ev = next(iter(r_ev.get("header", {}).get("competitions", ())), {})
                st_ev = comp_ev.get("status", {}).get("type", {})
                cs_ev = tuple(comp_ev.get("competitors", ()))
                if cs_ev:
                    gm = {
                        "heim": cs_ev[0].get("team", {}).get("displayName", ""),
                        "gast": cs_ev[-1].get("team", {}).get("displayName", ""),
                        "th": num(cs_ev[0].get("score", 0)),
                        "tg": num(cs_ev[-1].get("score", 0)),
                        "state": st_ev.get("state", ""),
                        "det": st_ev.get("shortDetail", ""),
                        "min": 90 if st_ev.get("state") == "post" else 0,
                    }
            except Exception:
                pass
        if gm:
            akt_tore = gm["th"] + gm["tg"]
            is_hz1 = "1. HZ" in row.get("Tipp", "")
            hz1_vorbei = is_hz1 and (gm["min"] > 55 or gm["det"] in ("HT", "Halftime") or gm["state"] == "post")
            if akt_tore > row.get("_tore", 0) and not hz1_vorbei:
                row["Ergebnis"] = f"✅ Treffer ({gm['th']}:{gm['tg']})"
                send_telegram(
                    f"🟩🟩🟩 <b>TOOOOR! TREFFER!</b> 🟩🟩🟩\n"
                    f"⚽ <b>{gm['heim']} {gm['th']}:{gm['tg']} {gm['gast']}</b> ({gm['det']})\n"
                    f"✅ Tipp <b>{row['Tipp']}</b> hat getroffen!"
                )
                completed.append(row)
                continue
            if gm["state"] == "post" or hz1_vorbei:
                row["Ergebnis"] = f"❌ Daneben ({gm['th']}:{gm['tg']})"
                send_telegram(
                    f"🟥🟥🟥 <b>KEIN TOR – VERLOREN</b> 🟥🟥🟥\n"
                    f"⚽ <b>{gm['heim']} {gm['th']}:{gm['tg']} {gm['gast']}</b> ({gm['det']})\n"
                    f"❌ Tipp <b>{row['Tipp']}</b> leider nicht gefallen."
                )
                completed.append(row)
                continue
        still_open.append(row)
    state_obj["active_log"] = still_open
    if completed:
        append_archive(completed)

    min_druck_eff = int(cfg.get("min_druck", 73))
    start_hz1 = int(cfg.get("start_hz1", 25))
    stop_hz1 = int(cfg.get("stop_hz1", 40))
    start_hz2 = int(cfg.get("start_hz2", 70))
    stop_hz2 = int(cfg.get("stop_hz2", 85))
    nur_knapp = bool(cfg.get("nur_knapp", True))

    for g in analyzed:
        det_low = str(g.get("det", "")).lower()
        if any(x in det_low for x in ("half", "ht", "pause")):
            continue
        if any(x in g["ln"].lower() for x in BLOCKED_LEAGUE_KEYWORDS):
            continue

        hz_key = f"{g['id']}_{'1H' if g['min'] <= 45 and '2h' not in det_low else '2H'}"
        mh = hist.setdefault(hz_key, [])
        mh.append({"t": now_ts, "b": g["basis"]})
        cur_w = [x for x in mh if now_ts - x["t"] <= 600]
        prev_w = [x for x in mh if 600 < now_ts - x["t"] <= 1200]
        trend, trend_valid, mom_druck = 0, False, g["druck"]
        if len(cur_w) >= 2 and (cur_w[-1]["t"] - cur_w[0]["t"]) >= 120:
            dt_min = max((cur_w[-1]["t"] - cur_w[0]["t"]) / 60.0, 2.0)
            mom_druck = min(int(((max(cur_w[-1]["b"] - cur_w[0]["b"], 0.0) / dt_min) * 55 * g["faktor"]) + g["bonus"]), 100)
            g["druck"] = max(g["druck"], min(int(round(0.40 * mom_druck + 0.60 * g["druck"])), 100))
        if len(prev_w) >= 2 and (prev_w[-1]["t"] - prev_w[0]["t"]) >= 120:
            prev_dt = max((prev_w[-1]["t"] - prev_w[0]["t"]) / 60.0, 2.0)
            prev_druck = min(int(((max(prev_w[-1]["b"] - prev_w[0]["b"], 0.0) / prev_dt) * 55 * g["faktor"]) + g["bonus"]), 100)
            trend, trend_valid = mom_druck - prev_druck, True
            
        if any(k in str(g.get("ln", "")).lower() for k in BLOCKED_LEAGUE_KEYWORDS):
            continue
            
        tore_ges = g["th"] + g["tg"]
        diff_ok = (abs(g["th"] - g["tg"]) <= 1) if nur_knapp else True
        is_1h = g["min"] <= 45 and "2h" not in det_low
        if g["min"] <= 45:
            stand_ok = (tore_ges == 0)
            zeit_ok = start_hz1 <= g["min"] <= stop_hz1
        else:
            stand_ok = (tore_ges <= 1) and diff_ok
            zeit_ok = start_hz2 <= g["min"] <= stop_hz2

        quote, markt = get_live_odds(g["min"], tore_ges, g["state"])
        dom_ok = abs(g.get("druck_heim", 0) - g.get("druck_gast", 0)) >= int(cfg.get("min_dom_diff", 0))
        red_ok = ("🟥" not in str(g.get("dom_team", ""))) and (g.get("red_h", 0) + g.get("red_a", 0) == 0)
        trend_ok = -5 <= trend <= 14

        if (
            stand_ok
            and zeit_ok
            and dom_ok
            and red_ok
            and trend_ok
            and g["druck"] >= min_druck_eff
            and float(cfg.get("min_quote", 1.70)) <= quote <= float(cfg.get("max_quote", 2.25))
        ):
            hz_tag = "HT1" if "1. HZ" in markt else "FT"
            log_key = f"{g['id']}_{hz_tag}"
            if not any(x.get("_key") == log_key for x in state_obj["active_log"]) and log_key not in state_obj.setdefault("sent_keys", []):
                state_obj["sent_keys"].append(log_key)
                state_obj["sent_keys"] = state_obj["sent_keys"][-200:]
                de_now = datetime.now(ZoneInfo("Europe/Berlin"))
                state_obj["active_log"].append(
                    {
                        "_key": log_key,
                        "_eid": g["id"],
                        "_tore": tore_ges,
                        "Datum": de_now.strftime("%Y-%m-%d"),
                        "Uhrzeit": de_now.strftime("%H:%M"),
                        "Profil": "🎯 Profi-Filter",
                        "Liga": g["ln"],
                        "Spiel": f"{g['heim']} vs. {g['gast']}",
                        "Stand": f"{g['th']}:{g['tg']}",
                        "Min.": f"{g['min']}'",
                        "Druck": f"{g['druck']}/100",
                        "Druck H/G": f"{g.get('druck_heim', 0)} : {g.get('druck_gast', 0)}",
                        "Trend": f"{trend:+}%",
                        "Dominanz": g["dom_team"],
                        "Tipp": markt,
                        "Quote": f"{quote:.2f}",
                        "Ergebnis": "⏳ Läuft...",
                    }
                )
                send_telegram(
                    f"🟨🟨🟨 <b>NEUER LIVE-ALARM (24/7)</b> 🟨🟨🟨\n"
                    f"🏆 {g['ln']} • {g['min']}. Min.\n"
                    f"⚽ <b>{g['heim']} {g['th']}:{g['tg']} {g['gast']}</b>\n"
                    f"🔥 Druck: <b>{g['druck']}/100</b> (🏠 {g.get('druck_heim', 0)} | ✈️ {g.get('druck_gast', 0)}) | 📈 Trend: <b>{trend:+}%</b>\n"
                    f"🎯 Tipp: <b>{markt} Tore</b> | Quote: <b>{quote:.2f}</b>"
                )


if __name__ == "__main__":
    cfg, _ = gh_get_json(SETTINGS_URL, DEFAULT_CFG)
    state_obj, state_sha = gh_get_json(STATE_URL, {"hist": {}, "active_log": [], "sent_keys": []})
    run_once(cfg, state_obj)
    gh_put_json(STATE_URL, state_obj, state_sha, "24/7 Worker State Update")

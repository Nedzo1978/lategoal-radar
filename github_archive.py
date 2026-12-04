import base64
from datetime import datetime
import json
import csv
import io
from zoneinfo import ZoneInfo
import requests
import streamlit as st

API_URL = (
    "https://"
    + ".".join(("api", "github", "com"))
    + "/repos/Nedzo1978/lategoal-radar/contents/alarme_archiv.csv"
)
BANKROLL_URL = (
    "https://"
    + ".".join(("api", "github", "com"))
    + "/repos/Nedzo1978/lategoal-radar/contents/bankroll.json"
)
SETTINGS_URL = (
    "https://"
    + ".".join(("api", "github", "com"))
    + "/repos/Nedzo1978/lategoal-radar/contents/settings.json"
)
CSV_COLS = (
    "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
    "Min.", "Druck", "Druck H/G", "Trend", "Dominanz",
    "Tipp", "Quote", "Ergebnis", "eid", "ziel_tore"
)


def _gh_headers():
    try:
        tok = st.secrets.get("GITHUB_TOKEN", "").strip()
    except Exception:
        tok = ""
    if not tok:
        return None
    return {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
    }


def load_bankroll(default=40.0):
    headers = _gh_headers()
    if not headers:
        return default
    try:
        r = requests.get(BANKROLL_URL, headers=headers, timeout=6)
        if r.status_code == 200 and r.text.strip():
            raw = base64.b64decode(r.json()["content"]).decode("utf-8")
            return float(json.loads(raw).get("bankroll", default))
    except Exception:
        pass
    return default


def save_bankroll(val):
    headers = _gh_headers()
    if not headers:
        return
    try:
        r = requests.get(BANKROLL_URL, headers=headers, timeout=6)
        sha = r.json().get("sha") if r.status_code == 200 else None
        payload = {
            "message": f"Update Bankroll: {val:.2f} EUR",
            "content": base64.b64encode(
                json.dumps({"bankroll": float(val)}).encode("utf-8")
            ).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha
        requests.put(BANKROLL_URL, headers=headers, json=payload, timeout=6)
    except Exception:
        pass


def load_settings(defaults):
    headers = _gh_headers()
    if not headers:
        return dict(defaults)
    try:
        r = requests.get(SETTINGS_URL, headers=headers, timeout=6)
        if r.status_code == 200 and r.text.strip():
            raw = base64.b64decode(r.json()["content"]).decode("utf-8")
            saved = json.loads(raw)
            merged = dict(defaults)
            merged.update(saved)
            return merged
    except Exception:
        pass
    return dict(defaults)


def save_settings(cfg):
    headers = _gh_headers()
    if not headers:
        return
    try:
        r = requests.get(SETTINGS_URL, headers=headers, timeout=6)
        sha = r.json().get("sha") if r.status_code == 200 else None
        payload = {
            "message": "Update Radar-Settings",
            "content": base64.b64encode(
                json.dumps(cfg, ensure_ascii=False).encode("utf-8")
            ).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha
        requests.put(SETTINGS_URL, headers=headers, json=payload, timeout=6)
    except Exception:
        pass


def _read_github_csv(headers):
    try:
        r = requests.get(API_URL, headers=headers, timeout=8)
        if r.status_code == 200 and r.text.strip():
            data = r.json()
            raw = base64.b64decode(data["content"]).decode("utf-8-sig")
            return raw, data.get("sha")
        if r.status_code == 404:
            return ",".join(CSV_COLS) + "\n", None
        st.warning(f"GitHub-Lesen ({r.status_code}): {r.text[:160]}")
    except Exception as e:
        st.warning(f"GitHub-Verbindung: {e}")
    return None, None


def load_archive_rows():
    headers = _gh_headers()
    if not headers:
        st.warning("⚠️ Kein GITHUB_TOKEN in Streamlit Secrets gefunden – Archiv kann nicht geladen werden.")
        return []
    raw, _ = _read_github_csv(headers)
    if not raw:
        return []
    lines = [ln.strip() for ln in raw.lstrip("\ufeff").splitlines() if ln.strip()]
    if len(lines) <= 1:
        return []
    sep = "," if "," in lines[0] else ";"
    hdr = [h.strip() for h in lines[0].split(sep)]
    rows = []
    for ln in reversed(lines[1:]):
        vals = [v.strip() for v in ln.split(sep)]
        if len(vals) < len(hdr):
            vals += [""] * (len(hdr) - len(vals))
        item = dict(zip(hdr, vals[:len(hdr)]))
        item["_key"] = f"arch_{item.get('Datum','')}_{item.get('Uhrzeit','')}_{item.get('Spiel','')}_{item.get('Tipp','')}"
        item["_locked"] = ("Treffer" in item.get("Ergebnis", "") or "Daneben" in item.get("Ergebnis", ""))
        item["_archived"] = True
        rows.append(item)
    return rows


def sync_completed_alarms(alarm_log):
    headers = _gh_headers()
    if not headers or not alarm_log:
        return

    raw, sha = _read_github_csv(headers)
    if raw is None:
        return

    today_str = datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d")
    clean_raw = raw.lstrip("\ufeff").replace(";", ",")
    existing_lines = [ln.strip() for ln in clean_raw.splitlines() if ln.strip()]
    header_line = ",".join(CSV_COLS)

    # Bestehende Zeilen anhand ihrer tatsächlichen CSV-Kopfzeile einlesen
    records_by_id = {}

    if existing_lines:
        old_header = [h.strip() for h in existing_lines[0].split(",")]

        for ln in existing_lines[1:]:
            vals = [v.strip() for v in ln.split(",")]

            if len(vals) < len(old_header):
                vals += [""] * (len(old_header) - len(vals))

            old_dict = dict(zip(old_header, vals))

            row_dict = {
                c: old_dict.get(c, "")
                for c in CSV_COLS
            }

            uid = (
                f"{row_dict['Datum']}|{row_dict['Uhrzeit']}|"
                f"{row_dict['Spiel']}|{row_dict['Tipp']}"
            )

            records_by_id[uid] = row_dict

    changed = False

    for r in alarm_log:
        r.setdefault("Datum", today_str)
        clean_row = {
            c: str(r.get(c, "")).replace(",", " ").replace(";", " ").strip()
            for c in CSV_COLS
        }

        uid = (
            f"{clean_row['Datum']}|{clean_row['Uhrzeit']}|"
            f"{clean_row['Spiel']}|{clean_row['Tipp']}"
        )

        if uid not in records_by_id or records_by_id[uid] != clean_row:
            records_by_id[uid] = clean_row
            changed = True

    if not changed and sha is not None:
        return

    all_lines = [header_line] + [
        ",".join(rec[c] for c in CSV_COLS)
        for rec in records_by_id.values()
    ]

    updated_text = "\n".join(all_lines) + "\n"

    payload = {
        "message": f"Auto-Archiv Sync ({len(records_by_id)} Eintraege)",
        "content": base64.b64encode(updated_text.encode("utf-8")).decode("ascii"),
    }

    if sha:
        payload["sha"] = sha

    try:
        resp = requests.put(API_URL, headers=headers, json=payload, timeout=10)

        if resp.status_code in (200, 201):
            for r in alarm_log:
                r["_archived"] = True
        else:
            st.warning(f"GitHub-Speichern ({resp.status_code}): {resp.text[:160]}")

    except Exception as e:
        st.warning(f"GitHub-Speicherfehler: {e}")

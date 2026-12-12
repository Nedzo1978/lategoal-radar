import base64
import json
import os
import requests
import streamlit as st

GITHUB_USER = "Nedzo1978"
GITHUB_REPO = "lategoal-radar"
REPO_BASE = ".".join(("https://api", "github", "com")) + f"/repos/{GITHUB_USER}/{GITHUB_REPO}/contents"

ARCHIVE_FILE = "alarme_archiv.csv"
SETTINGS_FILE = "settings.json"
BANKROLL_FILE = "bankroll.json"

OLD_COLS_13 = (
    "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
    "Min.", "Druck", "Trend", "Dominanz", "Tipp", "Quote", "Ergebnis"
)

CSV_COLS = (
    "Datum", "Uhrzeit", "Profil", "Liga", "Spiel", "Stand",
    "Min.", "Druck", "Druck H/G", "Trend", "Dominanz", "Tipp", "Quote", "Ergebnis"
)

def _get_token():
    for key in ("GH_TOKEN", "GITHUB_TOKEN"):
        try:
            tok = st.secrets.get(key, "")
            if tok:
                return str(tok).strip()
        except Exception:
            pass
        env_tok = os.environ.get(key, "").strip()
        if env_tok:
            return env_tok
    return ""

def _gh_headers():
    tok = _get_token()
    if not tok:
        return None
    return {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}

def _gh_get(filename):
    hdr = _gh_headers()
    if not hdr:
        return None, None
    try:
        r = requests.get(f"{REPO_BASE}/{filename}", headers=hdr, timeout=8)
        if r.status_code == 200:
            data = r.json()
            raw = base64.b64decode(data["content"]).decode("utf-8-sig")
            return raw, data.get("sha")
    except Exception:
        pass
    return None, None

def _gh_put(filename, text_content, sha, message):
    hdr = _gh_headers()
    if not hdr:
        return False
    payload = {
        "message": message,
        "content": base64.b64encode(text_content.encode("utf-8")).decode("ascii"),
    }
    if sha:
        payload["sha"] = sha
    try:
        r = requests.put(f"{REPO_BASE}/{filename}", headers=hdr, json=payload, timeout=10)
        return r.status_code in (200, 201)
    except Exception:
        return False

def _parse_csv_lines(raw):
    import re

    rows = []
    if not raw:
        return rows
    for i, line in enumerate(raw.splitlines()):
        line = line.strip("\r\n")
        if not line.strip():
            continue
        if "\t" in line and line.count("\t") >= 10:
            sep = "\t"
        elif ";" in line and line.count(";") >= 10:
            sep = ";"
        else:
            sep = ","
        parts = [p.strip() for p in line.split(sep)]
        if i == 0 and parts[0] == "Datum":
            continue
        if len(parts) < 11:
            continue

        row = {
            "Datum": parts[0] if len(parts) > 0 else "",
            "Uhrzeit": parts[1] if len(parts) > 1 else "",
            "Profil": parts[2] if len(parts) > 2 else "",
            "Liga": parts[3] if len(parts) > 3 else "",
            "Spiel": parts[4] if len(parts) > 4 else "",
            "Stand": parts[5] if len(parts) > 5 else "",
            "Min.": parts[6] if len(parts) > 6 else "",
            "Druck": parts[7] if len(parts) > 7 else "",
            "Druck H/G": "",
            "Trend": "",
            "Dominanz": "",
            "Tipp": "",
            "Quote": "",
            "Ergebnis": "",
        }

        for p in parts[8:]:
            if p.startswith(("✅", "❌", "⏳")):
                row["Ergebnis"] = p
            elif "Über" in p or "1. HZ" in p:
                row["Tipp"] = p
            elif p.startswith(("🔥", "⚔️")) or "%" in p and ("(" in p or ":" in p):
                row["Dominanz"] = p
            elif re.fullmatch(r"[+-]?\d+\s*%", p):
                row["Trend"] = p
            elif re.fullmatch(r"\d+\s*:\s*\d+", p):
                row["Druck H/G"] = p
            elif re.fullmatch(r"\d+\.\d{2}", p):
                row["Quote"] = p

        row["key"] = f"arch_{i}_{row['Datum']}_{row['Uhrzeit']}_{row['Spiel']}"
        rows.append(row)
    return rows

def load_archive_rows():
    raw, _ = _gh_get(ARCHIVE_FILE)
    if not raw:
        try:
            r = requests.get(
                f"https://githubusercontent.com{GITHUB_USER}/{GITHUB_REPO}/main/{ARCHIVE_FILE}",
                timeout=8,
            )
            if r.status_code == 200:
                raw = r.content.decode("utf-8-sig")
        except Exception:
            pass
    rows = _parse_csv_lines(raw)
    dedup = {}
    for r in rows:
        sig = (r.get("Datum", ""), r.get("Spiel", ""), r.get("Tipp", ""))
        old = dedup.get(sig)
        if not old:
            dedup[sig] = r
        else:
            old_done = str(old.get("Ergebnis", "")).startswith(("✅", "❌"))
            new_done = str(r.get("Ergebnis", "")).startswith(("✅", "❌"))
            if new_done and not old_done:
                dedup[sig] = r
    clean_rows = list(dedup.values())
    clean_rows.sort(key=lambda r: (r.get("Datum", ""), r.get("Uhrzeit", "")), reverse=False)
    return clean_rows

def sync_completed_alarms(alarm_log):
    if not alarm_log:
        return False
    raw, sha = _gh_get(ARCHIVE_FILE)
    existing = _parse_csv_lines(raw)
        existing_sigs = {
        (
            str(r.get("Datum", "")).strip(),
            str(r.get("Spiel", "")).strip(),
            str(r.get("Tipp", "")).replace(" Tore", "").strip(),
        )
        for r in existing
    }
    to_add = []
    for item in alarm_log:
        erg = str(item.get("Ergebnis", ""))
        if not (erg.startswith("✅") or erg.startswith("❌")):
            continue
        sig = (
            str(item.get("Datum", "")).strip(),
            str(item.get("Spiel", "")).strip(),
            str(item.get("Tipp", "")).replace(" Tore", "").strip(),
        )

        if sig not in existing_sigs:
            existing_sigs.add(sig)
            to_add.append(item)
    if not to_add:
        return False
    if raw:
        lines = [raw if raw.endswith("\n") else raw + "\n"]
    else:
        lines = [",".join(CSV_COLS) + "\n"]
    for item in to_add:
        vals = [str(item.get(c, "")).replace(",", " ").replace(";", " ") for c in CSV_COLS]
        lines.append(",".join(vals) + "\n")
    return _gh_put(ARCHIVE_FILE, "".join(lines), sha, f"App-Archiv: +{len(to_add)} Alarme")

def load_bankroll(default_val=100.0):
    raw, _ = _gh_get(BANKROLL_FILE)
    if not raw:
        return float(default_val)
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return float(data.get("bankroll", default_val))
        return float(data)
    except Exception:
        return float(default_val)

def save_bankroll(val):
    _, sha = _gh_get(BANKROLL_FILE)
    payload = json.dumps({"bankroll": round(float(val), 2)}, ensure_ascii=False, indent=2)
    return _gh_put(BANKROLL_FILE, payload, sha, "Bankroll Update")

def load_settings(defaults):
    raw, _ = _gh_get(SETTINGS_FILE)
    if not raw:
        return dict(defaults)
    try:
        loaded = json.loads(raw)
        merged = dict(defaults)
        merged.update(loaded)
        return merged
    except Exception:
        return dict(defaults)

def save_settings(cfg):
    _, sha = _gh_get(SETTINGS_FILE)
    return _gh_put(SETTINGS_FILE, json.dumps(cfg, ensure_ascii=False, indent=2), sha, "Settings Update")

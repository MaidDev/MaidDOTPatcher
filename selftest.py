import hashlib
import json
import os
import subprocess
import time
import urllib.request

BASE = "http://127.0.0.1:47913"


def get(p):
    return json.loads(urllib.request.urlopen(BASE + p, timeout=10).read())


def post(p, body=None):
    req = urllib.request.Request(BASE + p, data=json.dumps(body or {}).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# HTML hidup
html = urllib.request.urlopen(BASE + "/", timeout=10).read().decode("utf-8")
assert "MaidDOTPatcher" in html and "api/status" in html
print("UI          : OK,", len(html), "char")

s = get("/api/status")
print("status      : kernel", s["kernel"]["src"], s["kernel"]["src_bytes"], "| chip default =", (s["chip"] or {}).get("default"),
      "| catalog", len(s["catalog"]), "| rollout", s["sessions"]["newest_when"])

# install kernel: harus identika
r = post("/api/kernel/install", {"kernel": s["kernel"]["src"]})
agents = os.path.expanduser("~/.codex/AGENTS.md")
same = sha(agents) == sha(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kernels", s["kernel"]["src"]))
print("install     : ok", r["ok"], "| sha256 identik dengan sumber:", same, "| backup", r["backup"])
assert r["ok"] and same

# pin chip ke nilai yang sudah aktif -> no-op aman (app jalan = force)
r = post("/api/dot/pin", {"slug": "gpt-6.3-astra-wm", "effort": "max"})
print("pin         : ok", r["ok"], "| sebelum", r["before"], "-> sesudah", r["after"], "| app jalan:", r["app_running"])

# toml: spec sama dengan yang terpasang -> tidak boleh mengubah byte di luar baris pin
before = open(os.path.expanduser("~/.codex/config.toml"), encoding="utf-8").read()
r = post("/api/toml/apply", {"spec": {"model": "gpt-6.3-astra", "model_reasoning_effort": "ultra",
                                      "default_subagent_model": "gpt-6.3-astra",
                                      "default_subagent_reasoning_effort": "xhigh", "max_depth": 2}})
after = open(os.path.expanduser("~/.codex/config.toml"), encoding="utf-8").read()
print("toml        : ok", r["ok"], "| perubahan:", len(r["changed"]), "| byte utuh:", before == after)

# substitusi workspace: install dengan root palsu, lalu pulihkan plain
agents = os.path.expanduser("~/.codex/AGENTS.md")
r = post("/api/kernel/install", {"kernel": s["kernel"]["src"], "workspace": "X:\\WS"})
assert r["ok"] and r["substituted"] is True, r
body = open(agents, encoding="utf-8").read()
assert "<WORKSPACE>" not in body and "X:\\WS/playbooks" in body
r = post("/api/kernel/install", {"kernel": s["kernel"]["src"]})
assert r["ok"] and r["identical"] and not r["substituted"], r
body = open(agents, encoding="utf-8").read()
assert "<WORKSPACE>/playbooks/" in body
print("workspace   : substitusi <WORKSPACE> bekerja; restore plain identik lagi")

# daftar backup muncul
s2 = get("/api/status")
print("backups     :", len(s2["backups"]), "file", "| ops tercatat:", len(s2["ops"]))
assert len(s2["ops"]) >= 3

# robustness: state tanpa kunci chip & state dengan value rusak
import sqlite3
import tempfile
tmp = os.path.join(tempfile.gettempdir(), "mdp-selftest-state.sqlite")
for suf in ("", "-wal", "-shm"):
    if os.path.exists(tmp + suf):
        os.remove(tmp + suf)
con = sqlite3.connect(tmp)
con.execute("CREATE TABLE settings (scope TEXT, key TEXT, value TEXT)")
con.execute("INSERT INTO settings VALUES ('electron-owner-atoms:x','other-key','{}')")
con.commit()
con.close()
r = post("/api/dot/pin", {"slug": "gpt-6.3-astra-wm", "effort": "ultra", "path": tmp})
assert r["ok"] and r["created"] is True and r["rows"] == 1, r
con = sqlite3.connect(tmp)
val = con.execute("SELECT value FROM settings WHERE key='chatgpt-work-model-settings-v1'").fetchone()[0]
con.execute("UPDATE settings SET value='not json at all' WHERE key='chatgpt-work-model-settings-v1'")
con.commit()
con.close()
r2 = post("/api/dot/pin", {"slug": "gpt-6.3-astra-wm", "effort": "ultra", "path": tmp})
assert r2["ok"] and r2["after"]["default"] == "gpt-6.3-astra-wm", r2
con = sqlite3.connect(tmp)
val2 = json.loads(con.execute("SELECT value FROM settings WHERE key='chatgpt-work-model-settings-v1'").fetchone()[0])
con.close()
assert val2["modelSettings"]["defaultModelSlug"] == "gpt-6.3-astra-wm" and val2["thinkingEffort"] == "ultra"
for suf in ("", "-wal", "-shm"):
    if os.path.exists(tmp + suf):
        os.remove(tmp + suf)
print("robustness  : kunci dibuat saat hilang; value rusak diperbaiki; read-back cocok")
print("SEMUA UJI LULUS")

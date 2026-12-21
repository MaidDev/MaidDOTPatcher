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

# daftar backup muncul
s2 = get("/api/status")
print("backups     :", len(s2["backups"]), "file", "| ops tercatat:", len(s2["ops"]))
assert len(s2["ops"]) >= 3
print("SEMUA UJI LULUS")

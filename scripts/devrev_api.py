"""Small DevRev API helper shared by build_dashboard.py and export_json.py (stdlib only)."""
import json, os, sys, urllib.error, urllib.request

API = "https://api.devrev.ai/internal/"
PAT = None


def init(env_file, pat_env):
    """Read the PAT from the environment or from an env file (NAME=value lines)."""
    global PAT
    PAT = os.environ.get(pat_env)
    if not PAT and os.path.exists(env_file):
        for line in open(env_file):
            if line.strip().startswith(pat_env + "="):
                PAT = line.split("=", 1)[1].strip().strip("\"'")
    if not PAT:
        sys.exit(f"{pat_env} not found in the environment or {env_file}")


def call(endpoint, body):
    req = urllib.request.Request(API + endpoint, json.dumps(body).encode(),
                                 {"Authorization": PAT, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req).read().decode(), strict=False)
    except urllib.error.HTTPError as e:
        return {"error": f"{e.code} {e.read().decode()[:500]}"}


def must(r, what):
    if "error" in r:
        sys.exit(f"{what}: {r['error']}")
    return r


def list_all(endpoint, key, body=None):
    out, cursor = [], None
    while True:
        r = must(call(endpoint, {"limit": 100, **(body or {}), **({"cursor": cursor} if cursor else {})}), endpoint)
        out += r.get(key, [])
        cursor = r.get("next_cursor")
        if not cursor:
            return out


def add_cli_args(ap):
    ap.add_argument("--env-file", default="./.env")
    ap.add_argument("--pat-env", default="DEVREV_PAT")

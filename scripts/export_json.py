#!/usr/bin/env python3
"""Pull the dashboard and widget definitions from DevRev into json/ (read-only on the org).

  python scripts/export_json.py

Writes one file per dashboard (layout, tabs, global filters, list of its widgets) and one file per
widget (data source, query, visualization, drill-through), as returned by dashboards.get.
The created_by / modified_by user blocks are left out.

Options: --env-file PATH (default ./.env)  --pat-env NAME (default DEVREV_PAT)
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devrev_api as api

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SKIP = ("created_by", "modified_by")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def write(name, obj):
    path = os.path.join(ROOT, "json", name)
    json.dump(obj, open(path, "w"), indent=2)
    print("wrote", os.path.relpath(path, ROOT).replace(os.sep, "/"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    api.add_cli_args(ap)
    a = ap.parse_args()
    api.init(a.env_file, a.pat_env)
    os.makedirs(os.path.join(ROOT, "json"), exist_ok=True)
    ids = json.load(open(os.path.join(ROOT, "seed", "dashboard-ids.json")))
    for title, dash_id in ids.items():
        d = api.must(api.call("dashboards.get", {"id": dash_id}), f"dashboards.get {title}")["dashboard"]
        widgets = d.pop("widgets", [])
        d = {k: v for k, v in d.items() if k not in SKIP}
        d["widgets"] = [{"reference_id": w["reference_id"], "id": w["widget"]["id"], "title": w["widget"]["title"],
                         "file": f"widget-{slug(w['widget']['title'])}.json"} for w in widgets]
        write(f"dashboard-{slug(title)}.json", d)
        for w in widgets:
            write(f"widget-{slug(w['widget']['title'])}.json", {k: v for k, v in w["widget"].items() if k not in SKIP})


if __name__ == "__main__":
    main()

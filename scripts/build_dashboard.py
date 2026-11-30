#!/usr/bin/env python3
"""Build the "Support Health" dashboard and its drill-through target through the DevRev internal API.

  Support Health                     (for CS leadership)
    global filters: Created date (default: last 30 days; switch to 7d / 90d), Severity, Owner
    Widget 1  Ticket volume                 line: tickets created per day (Day/Week/Month/Year toggle)
    Widget 2  Owner workload distribution   bar: ticket count per owner
    both drill through to ->
  Support Health - Ticket details
    Tickets                                 table: one row per ticket, the ID opens the ticket

  python scripts/build_dashboard.py            dry run
  python scripts/build_dashboard.py --apply    create what is missing, make sure existing charts have
                                               their drill-through, set layout and global filters
  python scripts/build_dashboard.py --apply --update
                                               also rewrite existing charts from this file
                                               (overwrites edits made in the UI)

Options: --env-file PATH (default ./.env)  --pat-env NAME (default DEVREV_PAT)

Payload shapes were found by probing the API and reading back charts built in the UI (us-1, 2026-11-30):
  - drill-through: axis entry  drill_throughs: [{dashboard: <dashboard id>, label}]
  - global filters: dashboards.update  pinned_filters: [{reference_name}]  (the filter chips)
                    and  filters: [{reference_id: <tab>, expression}]      (their default values)
  - time axis: a data-source dimension with meerkat_schema.timestamp_rollup, referenced as
               <column>___timestampRollup__<day|week|month|year>
"""
import argparse, copy, json, os, sys, urllib.parse, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devrev_api as api

TAB = "dashboard-tab-1"
MAIN, DETAILS = "Support Health", "Support Health - Ticket details"
DEFAULT_DAYS = 30
DRILL_LABEL = "View tickets"
IDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "seed", "dashboard-ids.json")

# The UI charts tickets from a hidden "unified" data view named `ticket`. It is not returned by
# oasis.data-views.list; this id was read from a chart built in the UI (us-1). In another region,
# build one ticket chart in the UI and copy data_sources[0].data_view from widgets.get.
# Charts on the listed dim_ticket view save fine but show "You don't have permission to access this data".
TICKET_VIEW = "don:data:dvrv-us-1:oasis_data_view/200a2e8e-6c73-4907-a886-53f8491b3398"

COUNT = "ticket.id___function__count"
COUNT_MEASURE = {
    "devrev_schema": {"field_type": "double", "name": "id", "description": "Globally unique DevRev Object Name (DON)",
                      "is_filterable": True, "is_immutable": True, "is_required": True, "is_system": True,
                      "origin": "atom", "ui": {"display_name": "ID", "is_hidden": False, "order": 27,
                                               "placeholder": "Add ID"}},
    "meerkat_schema": {"function": {"type": "count"}, "sql_expression": "id", "type": "number"},
    "reference_name": "id___function__count", "type": "native"}
CREATED_BY_DAY = {
    "devrev_schema": {"field_type": "timestamp", "name": "created_date",
                      "description": "Timestamp when the object was created", "is_filterable": False,
                      "is_immutable": True, "is_required": True, "is_system": True, "origin": "atom",
                      "ui": {"display_name": "Created date", "is_hidden": False, "is_sortable": True, "order": 19,
                             "placeholder": "Add Created date", "unit": "dd MMM yyyy"}},
    "meerkat_schema": {"sql_expression": "created_date", "timestamp_rollup": "day", "type": "time"},
    "reference_name": "created_date___timestampRollup__day", "type": "native"}

PINNED = ["ticket.created_date", "ticket.severity_uenum", "ticket.owned_by_ids"]
DATE_FILTER = [{"reference_id": TAB, "expression": {"operator": "and", "operands": [
    {"type": "condition", "condition": {"key": "ticket.created_date", "operator": "contains", "json_value": None,
                                        "value_type": "relative_date_value",
                                        "relative_date_value": {"type": "prev_n_days", "value": DEFAULT_DAYS}}}]}}]

# position = [x, y, width, height] on a 12-column grid
DETAIL_CHARTS = [
    {"title": "Tickets", "type": "table", "position": [0, 0, 12, 10],
     "description": "One row per ticket. Click the ID to open the ticket.",
     "columns": [["id", "Ticket"], ["title", "Title"], ["severity_uenum", "Severity"], ["owned_by_ids", "Owner"],
                 ["created_date", "Created"], ["target_close_date", "Target close date"]]},
]
MAIN_CHARTS = [
    {"title": "Ticket volume", "type": "line", "position": [0, 0, 7, 6], "drill": True,
     "description": "Tickets created per day in the selected date range (7d, 30d, 90d). Click a point for the tickets."},
    {"title": "Owner workload distribution", "type": "bar", "position": [7, 0, 5, 6], "drill": True,
     "description": "Ticket count per assigned owner. Click a bar for the tickets."},
]


# ---------- chart payloads ----------

def source(dimensions=(), measures=True):
    src = {"data_view": TICKET_VIEW, "is_system": True, "reference_name": "ticket", "type": "data_view"}
    if dimensions:
        src["dimensions"] = [copy.deepcopy(d) for d in dimensions]
    if measures:
        src["measures"] = [copy.deepcopy(COUNT_MEASURE)]
    return [src]


def count_config():
    return [{"aggregation": "count", "column_name": "ticket.id", "reference_name": COUNT, "type": "aggregation"}]


def sub_widget(c):
    """(data_sources, query, visualization) for one chart."""
    if c["type"] == "line":  # tickets created per day
        day = "ticket.created_date___timestampRollup__day"
        query = {"dimensions": [day], "measures": [COUNT], "measure_configs": count_config(),
                 "dimension_configs": [{"column_name": "ticket.created_date", "reference_name": day,
                                        "time_granularity": "day", "type": "time_granularity"}],
                 "order_by": [{"direction": "ascending", "reference_name": day}]}
        vis = {"x": [{"label": "Created date", "reference_name": day}], "y": [{"label": "Tickets", "reference_name": COUNT}]}
        return source([CREATED_BY_DAY]), query, vis
    if c["type"] == "bar":  # ticket count per owner
        owner = "ticket.owned_by_ids"
        query = {"dimensions": [owner], "measures": [COUNT], "measure_configs": count_config(),
                 "dimension_configs": [{"column_name": owner, "reference_name": owner}]}
        vis = {"x": [{"label": "Owner", "reference_name": owner}], "y": [{"label": "Tickets", "reference_name": COUNT}]}
        return source(), query, vis
    # table: one row per ticket. Same shape as a table built in the UI: columns only, no measure.
    cols = [f"ticket.{name}" for name, _ in c["columns"]]
    query = {"dimensions": cols, "dimension_configs": [{"column_name": n, "reference_name": n} for n in cols]}
    vis = {"columns": [{"is_movable": True, "is_resizable": True, "label": label, "reference_name": f"ticket.{name}"}
                       for name, label in c["columns"]]}
    return source(measures=False), query, vis


def add_drill(sub, details_id):
    """Point every axis of a chart at the details dashboard. Returns True if something changed."""
    vis = sub["visualization"][sub["visualization"]["type"]]
    want = {"dashboard": details_id, "label": DRILL_LABEL}
    changed = False
    for axis in (vis.get("x") or []) + (vis.get("y") or []):
        have = axis.get("drill_throughs") or []
        if not have or have[0].get("dashboard") != details_id:
            axis["drill_throughs"], changed = [want], True
    return changed


def payload(c, dash_id, details_id, rid=None):
    data_sources, query, vis = sub_widget(c)
    sub = {"query": query, "reference_id": rid or "widget-" + str(uuid.uuid4()), "title": c["title"],
           "visualization": {"type": c["type"], c["type"]: vis}}
    if c.get("drill"):
        add_drill(sub, details_id)
    return {"title": c["title"], "description": c["description"], "parent_id": dash_id, "data_sources": data_sources,
            "layout": [{"position": {"height": 6, "width": 6, "x": 0, "y": 0}, "reference_id": "subwidget1"}],
            "sub_widgets": [sub]}


# ---------- dashboards ----------

def known_ids():
    return json.load(open(IDS_FILE)) if os.path.exists(IDS_FILE) else {}


def find_dashboard(title):
    """By remembered id, else by title. A drill-through target is hidden from dashboards.list, and is
    deleted together with the last chart that links to it, so a remembered id can be gone."""
    known = known_ids().get(title)
    d = known and api.call("dashboards.get", {"id": known}).get("dashboard")
    if d:
        return d
    hits = [x for x in api.list_all("dashboards.list", "dashboards") if (x.get("title") or "").strip() == title]
    if len(hits) > 1:
        sys.exit(f"{len(hits)} dashboards titled '{title}': delete the extras or fix {IDS_FILE}")
    return api.must(api.call("dashboards.get", {"id": hits[0]["id"]}), "dashboards.get")["dashboard"] if hits else None


def ensure_dashboard(title, apply):
    d = find_dashboard(title)
    if d:
        print(f"exists   dashboard '{title}'  {d['id']}")
        return d
    print(f"create   dashboard '{title}'")
    if not apply:
        return {"id": "<new>", "widgets": [], "layout": [{"reference_id": TAB, "layout": []}]}
    d = api.must(api.call("dashboards.create", {"title": title, "tabs": [{"reference_id": TAB, "title": "Overview"}],
                                                "layout": [{"reference_id": TAB, "layout": []}]}),
                 "dashboards.create")["dashboard"]
    os.makedirs(os.path.dirname(IDS_FILE), exist_ok=True)
    json.dump({**known_ids(), title: d["id"]}, open(IDS_FILE, "w"), indent=1)
    print(f"created  {d['id']}")
    return d


def by_title(dash):
    return {(w["widget"].get("title") or "").strip().lower(): w for w in dash.get("widgets") or []}


def build(title, charts, details_id, filters, apply, update):
    dash = ensure_dashboard(title, apply)
    existing = by_title(dash)
    for c in charts:
        have = existing.get(c["title"].lower())
        if not have:
            r = api.call("widgets.create", payload(c, dash["id"], details_id)) if apply else {}
            print(f"{'FAILED ' if 'error' in r else 'create '}  {c['title']}  [{c['type']}]  {r.get('error', '')[:300]}")
            continue
        old = have["widget"]
        if update:
            p = payload(c, dash["id"], details_id, old["sub_widgets"][0]["reference_id"])
            body = {"id": old["id"], "title": c["title"], "description": c["description"],
                    "data_sources": p["data_sources"], "sub_widgets": p["sub_widgets"]}
            verb = "rewrite"
        elif c.get("drill") and add_drill(old["sub_widgets"][0], details_id):  # e.g. dropped by an edit in the UI
            body, verb = {"id": old["id"], "sub_widgets": old["sub_widgets"]}, "add drill-through"
        else:
            print(f"exists   {c['title']}")
            continue
        r = api.call("widgets.update", body) if apply else {}
        print(f"{'FAILED ' if 'error' in r else verb}  {c['title']}  {r.get('error', '')[:300]}")
    print(f"set      layout and filters on '{title}': chips {PINNED}" + (f", default last {DEFAULT_DAYS} days" if filters else ""))
    if not apply:
        return dash
    dash = api.must(api.call("dashboards.get", {"id": dash["id"]}), "dashboards.get")["dashboard"]
    refs = {t: w["reference_id"] for t, w in by_title(dash).items()}
    pos = {refs[c["title"].lower()]: c["position"] for c in charts if c["title"].lower() in refs}
    layout = dash["layout"]
    for item in layout[0].get("layout") or []:  # charts not listed in this file keep their position
        if item["reference_id"] in pos:
            x, y, w, h = pos[item["reference_id"]]
            item["position"] = {"x": x, "y": y, "width": w, "height": h}
    api.must(api.call("dashboards.update", {"id": dash["id"], "layout": layout, "filters": filters,
                                            "pinned_filters": [{"reference_name": n} for n in PINNED]}),
             "dashboards.update")
    return dash


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--update", action="store_true")
    api.add_cli_args(ap)
    a = ap.parse_args()
    api.init(a.env_file, a.pat_env)
    api.must(api.call("oasis.data-views.get", {"id": TICKET_VIEW}), "ticket data view")
    # The details dashboard comes first: the charts on the main one link to its id.
    details = build(DETAILS, DETAIL_CHARTS, None, [], a.apply, a.update)
    main_dash = build(MAIN, MAIN_CHARTS, details["id"], DATE_FILTER, a.apply, a.update)
    if not a.apply:
        print("\nDry run. Re-run with --apply.")
        return
    slug = api.must(api.call("dev-orgs.self", {}), "dev-orgs.self")["dev_org"]["dev_slug"]
    # The app only accepts the full dashboard id here; API-created dashboards are not added to the left nav.
    print(f"\nhttps://app.devrev.ai/{slug}/dashboard?dashboardId={urllib.parse.quote(main_dash['id'], safe='')}")


if __name__ == "__main__":
    main()

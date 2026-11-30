# Building dashboards with DevRev: Support Health

A "Support Health" dashboard for a CS leadership team to monitor ticket performance, built on DevRev
through the API: 100 seeded tickets, two widgets with drill-through to the individual tickets, and
global filters for date range, severity and owner.

## Dashboard

![Support Health dashboard](screenshots/dashboard.png)

| Requirement | How it is met |
|---|---|
| Ticket volume, N = 100 | [`scripts/seed_tickets.py`](scripts/seed_tickets.py) creates the tickets with `works.create` |
| Global filters: date range, severity, owner | Filter chips pinned on the dashboard; Created date defaults to the last 30 days |
| Widget 1: ticket volume with trend line | Line chart of tickets created per day, with a Day / Week / Month / Year toggle |
| Widget 2: owner workload distribution | Bar chart of ticket count per assigned owner |
| Drill-through to individual tickets | Both widgets link to a ticket table on a second dashboard, "Support Health - Ticket details"; the ticket ID in that table opens the ticket |
| Dashboard with Widget 1 and Widget 2 | "Support Health" |

## Widget 1: Ticket volume

![Ticket volume](screenshots/widget-1.png)

Total tickets created per day as a line chart. The time range (7, 30 or 90 days) is set with the
**Created date** filter chip at the top of the dashboard; the toggle on the widget switches the
grouping between day, week, month and year.

All 100 tickets were created on the same day (tickets cannot be backdated through the API), so the
trend line is a single point of 100.

Definition: [`json/widget-ticket-volume.json`](json/widget-ticket-volume.json)

## Widget 2: Owner workload distribution

![Owner workload distribution](screenshots/widget-2.png)

Ticket count per assigned owner as a bar chart. All seeded tickets are assigned to one user, as the
exercise asks, so there is one bar of 100.

Definition: [`json/widget-owner-workload-distribution.json`](json/widget-owner-workload-distribution.json)

## Drill-through

Widget 1 and Widget 2 each carry a drill-through ("View tickets") to the dashboard
"Support Health - Ticket details". Clicking a point or a bar opens it, filtered to the tickets behind
that point or bar. It holds one table with a row per ticket: ID, title, severity, owner, created
date and target close date.

To open an individual ticket, click its **ID** in the first column (for example `TKT-18`). The
other cells are not links to the ticket: clicking them starts a further drill-through on the table
itself, which does not load.

Definitions: [`json/dashboard-support-health-ticket-details.json`](json/dashboard-support-health-ticket-details.json),
[`json/widget-tickets.json`](json/widget-tickets.json)

## Seeded tickets

| Tickets | Severity | Target close date |
|---|---|---|
| 30 | High | within 7 days |
| 40 | Medium | within 30 days |
| 30 | Low | within 90 days |

Target close dates are calculated from the time the script runs and spread evenly over each window.
Every ticket is assigned to the user who owns the access token and applies to the part
"Default Product 1". The created ticket IDs are in [`seed/ticket-ids.json`](seed/ticket-ids.json).

## JSON definitions

Pulled from the org with [`scripts/export_json.py`](scripts/export_json.py), as returned by the API.

| File | Content |
|---|---|
| [`json/dashboard-support-health.json`](json/dashboard-support-health.json) | Dashboard: layout, global filters (`pinned_filters`, `filters`), its widgets |
| [`json/widget-ticket-volume.json`](json/widget-ticket-volume.json) | Widget 1 |
| [`json/widget-owner-workload-distribution.json`](json/widget-owner-workload-distribution.json) | Widget 2 |
| [`json/dashboard-support-health-ticket-details.json`](json/dashboard-support-health-ticket-details.json) | Drill-through dashboard |
| [`json/widget-tickets.json`](json/widget-tickets.json) | Ticket table on the drill-through dashboard |
| [`json/widget-ticket-severity.json`](json/widget-ticket-severity.json) | Extra table built in the UI (ticket titles grouped by severity), below the two widgets |

## Run it

Python 3 with the standard library only. Copy `.env.example` to `.env` and add a DevRev personal
access token. Every script that writes is a dry run until you add `--apply`.

```bash
python scripts/seed_tickets.py              # shows the 100 tickets it would create
python scripts/seed_tickets.py --apply      # creates them; skips titles that already exist

python scripts/build_dashboard.py           # shows what it would create or change
python scripts/build_dashboard.py --apply   # dashboards, widgets, drill-through, layout, filters

python scripts/export_json.py               # refreshes json/ from the org (read-only)
```

`build_dashboard.py --apply` prints the link to the dashboard. A dashboard created through the API
is not added to the left navigation, so open it with that link.

## Notes

- `works.create` is the public API; dashboards and widgets use DevRev's `/internal` endpoints.
- The ticket data view id in `build_dashboard.py` is the one for the `us-1` region. For another
  region, build one ticket chart in the UI and copy `data_sources[0].data_view` from its definition.
- The drill-through dashboard does not show in dashboard lists, and DevRev deletes it when the last
  widget linking to it is deleted. `build_dashboard.py --apply` recreates it.

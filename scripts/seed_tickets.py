#!/usr/bin/env python3
"""Seed 100 tickets for the Support Health dashboard through the DevRev works.create API.

  30 tickets  severity high    target close date within  7 days
  40 tickets  severity medium  target close date within 30 days
  30 tickets  severity low     target close date within 90 days

Target close dates are calculated from the moment the script runs and spread evenly over
each window. Every ticket is owned by the PAT's user and applies to "Default Product 1".

  python scripts/seed_tickets.py            dry run: prints what it would create
  python scripts/seed_tickets.py --apply    creates the tickets, writes seed/ticket-ids.json

Safe to re-run: a ticket whose title already exists is skipped. Stdlib only.
Options: --env-file PATH (default ./.env)  --pat-env NAME (default DEVREV_PAT)  --product "Default Product 1"
"""
import argparse, datetime, json, os, sys, time, urllib.error, urllib.request

API = "https://api.devrev.ai/"
PREFIX = "[Support Health]"
# (count, severity, window in days)
DISTRIBUTION = [(30, "high", 7), (40, "medium", 30), (30, "low", 90)]
TOPICS = ["Login fails after password reset", "Invoice shows wrong amount", "Export to CSV times out",
          "Webhook deliveries delayed", "Dashboard widget not loading", "SSO redirect loop",
          "Mobile app crashes on launch", "Email notifications missing", "API returns 500 on search",
          "Cannot add new team member"]
PAT = None


def load_pat(env_file, name):
    if os.environ.get(name):
        return os.environ[name]
    try:
        for line in open(os.path.expanduser(env_file)):
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip().strip("\"'")
    except FileNotFoundError:
        pass
    sys.exit(f"{name} not found in the environment or {env_file}")


def call(endpoint, body, retries=4):
    req = urllib.request.Request(API + endpoint, json.dumps(body).encode(),
                                 {"Authorization": PAT, "Content-Type": "application/json"})
    for attempt in range(retries):
        try:
            return json.loads(urllib.request.urlopen(req).read().decode(), strict=False)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:  # rate limited: wait and retry
                time.sleep(int(e.headers.get("Retry-After") or 2 * (attempt + 1)))
                continue
            sys.exit(f"{endpoint}: {e.code} {e.read().decode()[:500]}")


def list_all(endpoint, key, body):
    out, cursor = [], None
    while True:
        r = call(endpoint, {**body, "limit": 100, **({"cursor": cursor} if cursor else {})})
        out += r.get(key, [])
        cursor = r.get("next_cursor")
        if not cursor:
            return out


def plan(now):
    """The 100 tickets: title, severity and a target close date inside the group's window."""
    tickets, n = [], 0
    for count, severity, window in DISTRIBUTION:
        for i in range(count):
            n += 1
            days = 1 + (i * window) // count  # spread evenly over 1..window days from now
            due = (now + datetime.timedelta(days=days)).replace(microsecond=0)
            tickets.append({
                "title": f"{PREFIX} {TOPICS[(n - 1) % len(TOPICS)]} #{n:03d}",
                "body": f"Seeded for the Support Health dashboard. Severity {severity}, "
                        f"target close within {window} days of {now:%Y-%m-%d}.",
                "severity": severity,
                "target_close_date": due.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
    return tickets


def main():
    global PAT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--env-file", default="./.env")
    ap.add_argument("--pat-env", default="DEVREV_PAT")
    ap.add_argument("--product", default="Default Product 1")
    ap.add_argument("--out", default="seed/ticket-ids.json")
    a = ap.parse_args()
    PAT = load_pat(a.env_file, a.pat_env)

    me = call("dev-users.self", {})["dev_user"]
    products = [p for p in list_all("parts.list", "parts", {"type": ["product"]}) if p["name"] == a.product]
    if len(products) != 1:
        sys.exit(f"expected one product named '{a.product}', found {len(products)}")
    product = products[0]
    print(f"owner    {me['display_name']} ({me['display_id']})\nproduct  {product['name']} ({product['display_id']})")

    existing = {w["title"]: w for w in list_all("works.list", "works", {"type": ["ticket"]})}
    tickets = plan(datetime.datetime.now(datetime.timezone.utc))
    created, skipped, ids = 0, 0, []
    for t in tickets:
        have = existing.get(t["title"])
        if have:
            skipped += 1
            ids.append({"id": have["id"], "display_id": have["display_id"], "title": t["title"]})
            continue
        if not a.apply:
            print(f"create   {t['severity']:<7} due {t['target_close_date'][:10]}  {t['title']}")
            continue
        w = call("works.create", {"type": "ticket", "title": t["title"], "body": t["body"],
                                  "severity": t["severity"], "target_close_date": t["target_close_date"],
                                  "applies_to_part": product["id"], "owned_by": [me["id"]]})["work"]
        created += 1
        ids.append({"id": w["id"], "display_id": w["display_id"], "title": t["title"],
                    "severity": t["severity"], "target_close_date": t["target_close_date"]})
        print(f"created  {w['display_id']:<8} {t['severity']:<7} due {t['target_close_date'][:10]}  {t['title']}")

    if not a.apply:
        print(f"\nDry run: {len(tickets) - skipped} to create, {skipped} already exist. Re-run with --apply.")
        return
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump({"owner": me["id"], "product": product["id"], "tickets": ids}, open(a.out, "w"), indent=1)
    print(f"\n{created} created, {skipped} already existed. IDs in {a.out}")


if __name__ == "__main__":
    main()

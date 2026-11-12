"""Generate a realistic multi-sheet financial model in two versions, for manual and browser testing.

    pip install faker            # development only; not a dependency of the package
    python scripts/make_realistic_models.py [--seed N] [--out testing/realistic]

Writes ``acme_model_v1.xlsx`` (the approved version) and ``acme_model_v2.xlsx`` (what a team-mate changed),
plus ``EXPECTED_CHANGES.md`` listing exactly what was changed, so a reviewer can tick the tool's answer
against the truth. The data is random but seeded: the same seed always gives the same files.

Both versions look like something finance teams actually keep: title blocks above the header, bold/filled
header rows, totals made of formulas, year/quarter headers, several sheets of different shapes.
"""

from __future__ import annotations

import argparse
import random
from copy import deepcopy
from pathlib import Path

try:
    from faker import Faker
except ImportError:  # pragma: no cover
    raise SystemExit("This script needs Faker (development only):  pip install faker")

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L

HEAD_FONT = Font(bold=True)
HEAD_FILL = PatternFill("solid", fgColor="FFDDEBF7")
MONEY = '#,##0;[Red](#,##0)'
QUARTERS = ["Q1 FY25", "Q2 FY25", "Q3 FY25", "Q4 FY25"]


# ----------------------------------------------------------------------------------------- the data

def build_data(seed: int) -> dict:
    fake = Faker("en_US")
    Faker.seed(seed)
    rnd = random.Random(seed)
    regions = ["EMEA", "APAC", "North America", "LATAM"]
    segments = ["Enterprise", "Mid-market", "SMB"]
    customers = [{
        "name": fake.unique.company(), "region": rnd.choice(regions), "segment": rnd.choice(segments),
        "q": [rnd.randrange(20, 400) * 1000 for _ in QUARTERS],
    } for _ in range(32)]
    departments = ["Engineering", "Sales", "Marketing", "Operations", "Finance", "People"]
    costs = [{
        "dept": d, "centre": f"CC-{100 + i * 10}", "owner": fake.name(),
        "m": [rnd.randrange(30, 220) * 1000 for _ in QUARTERS],
    } for i, d in enumerate(departments)]
    staff = [{
        "id": f"E{1000 + i}", "name": fake.name(), "dept": rnd.choice(departments), "title": fake.job()[:38],
        "salary": rnd.randrange(55, 210) * 1000, "start": fake.date_between("-8y", "-1m"),
    } for i in range(26)]
    assumptions = [
        ["Revenue growth", 0.05, "Base case, agreed with the board"],
        ["Cost inflation", 0.03, "CPI + 1pt"],
        ["Tax rate", 0.21, "Federal statutory"],
        ["FX EUR/USD", 1.08, "Budget rate"],
        ["Headcount growth", 0.04, "Net hires per plan"],
    ]
    return {"customers": customers, "costs": costs, "staff": staff, "assumptions": assumptions}


# ----------------------------------------------------------------------------------------- the sheets

def _header(ws, row: int, labels: list) -> None:
    for c, text in enumerate(labels, 1):
        cell = ws.cell(row, c, text)
        cell.font, cell.fill = HEAD_FONT, HEAD_FILL


def revenue_sheet(wb, data, *, owners: dict | None, title_rows: int, header_style: str, sheet="Revenue"):
    ws = wb.create_sheet(sheet)
    ws.cell(1, 1, "Acme Group - revenue by customer")
    ws.cell(2, 1, "USD, FY25 plan")
    for extra in range(title_rows - 2):
        ws.cell(3 + extra, 1, "Reviewed by FP&A")
    top = title_rows + 2                                           # header row; one blank line above it
    labels = ["Customer", "Region", "Segment"] + (["Owner"] if owners else []) + QUARTERS + ["Total FY25"]
    if header_style == "tidied":
        labels = [x.lower() if x == "Total FY25" else x for x in labels]
    _header(ws, top, labels)
    first_q = 4 + (1 if owners else 0)
    for i, cust in enumerate(data["customers"]):
        r = top + 1 + i
        ws.cell(r, 1, cust["name"]); ws.cell(r, 2, cust["region"]); ws.cell(r, 3, cust["segment"])
        if owners:
            ws.cell(r, 4, owners.get(cust["name"], "Unassigned"))
        for k, v in enumerate(cust["q"]):
            ws.cell(r, first_q + k, v).number_format = MONEY
        ws.cell(r, first_q + 4, f"=SUM({L(first_q)}{r}:{L(first_q + 3)}{r})").number_format = MONEY
    last = top + len(data["customers"])
    tot = last + 1
    ws.cell(tot, 1, "Total").font = HEAD_FONT
    for c in range(first_q, first_q + 5):
        ws.cell(tot, c, f"=SUM({L(c)}{top + 1}:{L(c)}{last})").number_format = MONEY
    ws.freeze_panes = ws.cell(top + 1, 2)
    return ws, top, tot, first_q + 4


def costs_sheet(wb, data, *, header_style: str):
    ws = wb.create_sheet("Costs")
    ws.cell(1, 1, "Operating costs by department")
    labels = ["Department", "Cost Centre", "Owner"] + QUARTERS + ["Total FY25"]
    if header_style == "tidied":
        labels[1] = "cost centre"
    _header(ws, 3, labels)
    for i, row in enumerate(data["costs"]):
        r = 4 + i
        ws.cell(r, 1, row["dept"]); ws.cell(r, 2, row["centre"]); ws.cell(r, 3, row["owner"])
        for k, v in enumerate(row["m"]):
            ws.cell(r, 4 + k, v).number_format = MONEY
        ws.cell(r, 8, f"=SUM(D{r}:G{r})").number_format = MONEY
    tot = 4 + len(data["costs"])
    ws.cell(tot, 1, "Total").font = HEAD_FONT
    for c in range(4, 9):
        ws.cell(tot, c, f"=SUM({L(c)}4:{L(c)}{tot - 1})").number_format = MONEY
    return ws


def staff_sheet(wb, data, name="Headcount"):
    ws = wb.create_sheet(name)
    _header(ws, 1, ["Employee ID", "Name", "Department", "Job Title", "Salary", "Start date"])
    for i, p in enumerate(data["staff"]):
        r = 2 + i
        ws.cell(r, 1, p["id"]); ws.cell(r, 2, p["name"]); ws.cell(r, 3, p["dept"]); ws.cell(r, 4, p["title"])
        ws.cell(r, 5, p["salary"]).number_format = MONEY
        ws.cell(r, 6, p["start"]).number_format = "yyyy-mm-dd"
    return ws


def assumptions_sheet(wb, data):
    ws = wb.create_sheet("Assumptions")
    _header(ws, 1, ["Driver", "Value", "Notes"])
    for i, (driver, value, note) in enumerate(data["assumptions"]):
        ws.cell(2 + i, 1, driver); ws.cell(2 + i, 2, value); ws.cell(2 + i, 3, note)
    return ws


def summary_sheet(wb, rev_name, rev_top, rev_tot, rev_total_col, title_rows):
    ws = wb.create_sheet("Summary", 0)
    ws.cell(1, 1, "Acme Group - FY25 plan summary")
    for extra in range(title_rows - 1):
        ws.cell(2 + extra, 1, "Draft for board pack" if extra == 0 else "Reviewed by FP&A")
    top = title_rows + 2
    _header(ws, top, ["KPI", "FY25", "Comment"])
    total_ref = f"'{rev_name}'!{L(rev_total_col)}{rev_tot}"
    ws.cell(top + 1, 1, "Total revenue"); ws.cell(top + 1, 2, f"={total_ref}").number_format = MONEY
    ws.cell(top + 1, 3, "Sum of customer totals")
    ws.cell(top + 2, 1, "Total costs"); ws.cell(top + 2, 2, "=Costs!H10").number_format = MONEY
    ws.cell(top + 2, 3, "Sum of departments")
    ws.cell(top + 3, 1, "Operating profit"); ws.cell(top + 3, 2, f"=B{top + 1}-B{top + 2}").number_format = MONEY
    ws.cell(top + 3, 3, "Revenue less costs")
    return ws


def render(path: Path, data: dict, *, v2: bool, owners: dict | None = None) -> None:
    wb = Workbook()
    del wb[wb.active.title]
    rev_title_rows = 3 if v2 else 2
    ws, top, tot, total_col = revenue_sheet(
        wb, data, owners=owners, title_rows=rev_title_rows, header_style="tidied" if v2 else "orig")
    costs_sheet(wb, data, header_style="tidied" if v2 else "orig")
    staff_sheet(wb, data, name="Staff" if v2 else "Headcount")
    assumptions_sheet(wb, data)
    summary_sheet(wb, "Revenue", top, tot, total_col, title_rows=3 if v2 else 1)
    if v2:
        sc = wb.create_sheet("Scenarios")
        _header(sc, 1, ["Scenario", "Revenue growth", "Cost inflation"])
        for i, (n, g, c) in enumerate([("Base", 0.05, 0.03), ("Upside", 0.09, 0.03), ("Downside", 0.01, 0.05)]):
            sc.cell(2 + i, 1, n); sc.cell(2 + i, 2, g); sc.cell(2 + i, 3, c)
    wb.save(path)


# ----------------------------------------------------------------------------------------- the edits

def make_v2_data(v1: dict, seed: int) -> tuple[dict, dict, list[str]]:
    fake = Faker("en_US")
    Faker.seed(seed + 1)
    rnd = random.Random(seed + 1)
    v2 = deepcopy(v1)
    log: list[str] = []

    edited = rnd.sample(range(len(v2["customers"])), 3)
    for i in edited:
        c = v2["customers"][i]
        old = c["q"][1]
        c["q"][1] = old + rnd.choice([-1, 1]) * rnd.randrange(10, 60) * 1000
        log.append(f"Revenue: **{c['name']}** Q2 FY25 changed {old:,} -> {c['q'][1]:,}")
    gone = v2["customers"].pop(rnd.randrange(5, 25))
    log.append(f"Revenue: customer **{gone['name']}** removed (a whole row deleted)")
    for _ in range(2):
        new = {"name": fake.unique.company(), "region": rnd.choice(["EMEA", "APAC"]), "segment": "SMB",
               "q": [rnd.randrange(20, 90) * 1000 for _ in QUARTERS]}
        v2["customers"].append(new)
        log.append(f"Revenue: new customer **{new['name']}** added at the bottom")
    owners = {c["name"]: fake.name() for c in v2["customers"]}

    v2["costs"][2]["m"][0] += 25000
    log.append(f"Costs: {v2['costs'][2]['dept']} Q1 FY25 raised by 25,000")

    leaver = v2["staff"].pop(4)
    log.append(f"Staff sheet: **{leaver['name']}** ({leaver['id']}) left (row deleted)")
    for i in (1, 7):
        before = v2["staff"][i]["salary"]
        v2["staff"][i]["salary"] = before + 5000
        log.append(f"Staff sheet: **{v2['staff'][i]['name']}** salary {before:,} -> {before + 5000:,}")
    hire = {"id": "E2001", "name": fake.name(), "dept": "Engineering", "title": "Staff Engineer",
            "salary": 168000, "start": fake.date_between("-30d", "today")}
    v2["staff"].append(hire)
    log.append(f"Staff sheet: new hire **{hire['name']}** (E2001) added")

    v2["assumptions"][0][1] = 0.06
    v2["assumptions"].append(["Bad debt", 0.01, "New: 1% provision"])
    log.append("Assumptions: Revenue growth 5% -> 6%; new row 'Bad debt' added")
    return v2, owners, log


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="testing/realistic")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    v1 = build_data(args.seed)
    v2, owners, log = make_v2_data(v1, args.seed)
    render(out / "acme_model_v1.xlsx", v1, v2=False)
    render(out / "acme_model_v2.xlsx", v2, v2=True, owners=owners)

    structural = [
        "Revenue: a new **Owner** column inserted after Segment (every column to its right shifts)",
        "Revenue: one more title line above the table (the header moves down one row)",
        "Revenue: header `Total FY25` retyped as `total fy25` (case only)",
        "Costs: header `Cost Centre` retyped as `cost centre` (case only)",
        "Summary: two extra title lines above the table (the header moves down two rows)",
        "Sheet **Headcount** renamed **Staff**",
        "Sheet **Scenarios** added",
    ]
    md = ["# Expected changes: acme_model_v1.xlsx -> acme_model_v2.xlsx", "",
          f"Generated with seed {args.seed} by `scripts/make_realistic_models.py`. Random but repeatable.", "",
          "## Layout changes (the header mapper's job)", ""] + [f"- {s}" for s in structural] + \
         ["", "## Data changes", ""] + [f"- {s}" for s in log] + ["",
          "Note: formulas were written by openpyxl, so the files carry no saved values. The tool says so in "
          "its warnings; totals are compared as formulas.", ""]
    (out / "EXPECTED_CHANGES.md").write_text("\n".join(md), encoding="utf-8")
    print(f"Wrote {out / 'acme_model_v1.xlsx'}\nWrote {out / 'acme_model_v2.xlsx'}\nWrote {out / 'EXPECTED_CHANGES.md'}")


if __name__ == "__main__":
    main()

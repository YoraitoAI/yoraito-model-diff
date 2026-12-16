"""Fail if an installed dependency's licence is not permissive.

Run inside the environment you want to audit (CI runs it after `uv sync --locked`):

    python scripts/check_licenses.py

Rules
* DENY   : strong copyleft or non-open licences (GPL, AGPL, SSPL, BUSL, commercial, proprietary).
           Always a failure.
* REVIEW : weak copyleft or unknown (MPL, EPL, CDDL, LGPL, unknown). A failure unless the
           package is listed in ALLOW_REVIEWED below *with a reason*.
* anything else (MIT, BSD, Apache, PSF, ISC, MIT-CMU, ...) passes.

A dual licence such as "Apache-2.0 OR BSD-3-Clause" passes when it contains no flagged term.
"""

from __future__ import annotations

import re
import sys
from importlib.metadata import distributions

# Regexes matched against the upper-cased licence string. A *left* boundary only: "GPLV3" must
# still match GPL, while "SIMPLIFIED" must not match MPL.
DENY = (
    r"(?<![A-Z])AGPL", r"AFFERO", r"(?<![A-Z])GPL", r"(?<!LESSER )GENERAL PUBLIC LICENSE",
    r"(?<![A-Z])SSPL", r"SERVER SIDE PUBLIC", r"(?<![A-Z])BUSL", r"BUSINESS SOURCE",
    r"COMMERCIAL", r"PROPRIETARY",
)
REVIEW = (
    r"(?<![A-Z])LGPL", r"LESSER GENERAL PUBLIC", r"(?<![A-Z])MPL", r"MOZILLA PUBLIC",
    r"(?<![A-Z])EPL", r"ECLIPSE PUBLIC", r"(?<![A-Z])CDDL", r"UNKNOWN",
)

# package (normalised name) -> why it is acceptable
ALLOW_REVIEWED = {
    "certifi": "MPL-2.0 is file-level copyleft; used unmodified as a dependency of httpx/openai/anthropic, "
               "not vendored or modified, so it places no obligation on this AGPL-3.0 project.",
}


# Yoraito's own packages, AGPL-3.0 like this project: the same owner licenses them together, so they are not third-party
# copyleft. They are reported, not audited.
FIRST_PARTY = {"yoraito-model-diff", "yoraito-core"}


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def licence_of(dist) -> str:
    meta = dist.metadata
    parts = []
    expr = (meta.get("License-Expression") or "").strip()
    if expr:
        parts.append(expr)
    parts += [c.split("::")[-1].strip() for c in (meta.get_all("Classifier") or []) if c.startswith("License ::")]
    text = (meta.get("License") or "").strip()
    if text and len(text) < 120:  # long values are the full licence text, not a name
        parts.append(text.splitlines()[0])
    return "; ".join(dict.fromkeys(parts)) or "UNKNOWN"


def classify(licence: str) -> str:
    upper = licence.upper()
    # REVIEW first, so "LGPL"/"Lesser GPL" are reviewable rather than denied as GPL
    if any(re.search(pattern, upper) for pattern in REVIEW):
        return "review"
    if any(re.search(pattern, upper) for pattern in DENY):
        return "deny"
    return "ok"


def main() -> int:
    rows = sorted(((d.metadata["Name"], d.version, licence_of(d)) for d in distributions()),
                  key=lambda r: r[0].lower())
    problems = []
    for name, version, licence in rows:
        verdict = classify(licence)
        key = normalise(name)
        if key in FIRST_PARTY:  # the project and Yoraito's own libraries are AGPL-3.0; third-party dependencies are audited
            continue
        if verdict == "deny":
            problems.append(f"DENIED   {name} {version}: {licence}")
        elif verdict == "review" and key not in ALLOW_REVIEWED:
            problems.append(f"REVIEW   {name} {version}: {licence}  (add to ALLOW_REVIEWED with a reason, or replace it)")
    print(f"Checked {len(rows)} installed packages.")
    for name, version, licence in rows:
        if normalise(name) in FIRST_PARTY - {"yoraito-model-diff"}:
            print(f"  first party: {name} {version} ({licence})")
    for name, version, licence in rows:
        if classify(licence) == "review" and normalise(name) in ALLOW_REVIEWED:
            print(f"  allowed after review: {name} {version} ({licence}) - {ALLOW_REVIEWED[normalise(name)]}")
    if problems:
        print("\nLicence problems:")
        for line in problems:
            print("  " + line)
        return 1
    print("OK: no copyleft or unknown licences outside the reviewed allow-list.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

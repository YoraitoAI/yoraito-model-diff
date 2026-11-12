"""The CI licence gate must not wave through copyleft licences."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_licenses.py"
spec = importlib.util.spec_from_file_location("check_licenses", SCRIPT)
check_licenses = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_licenses)


@pytest.mark.parametrize("licence", [
    "MIT License", "MIT-0", "Apache-2.0 OR BSD-3-Clause", "Simplified BSD License", "BSD-2-Clause",
    "MIT-CMU", "Python Software Foundation License", "PSF-2.0", "ISC", "Apache Software License",
])
def test_permissive_licences_pass(licence):
    assert check_licenses.classify(licence) == "ok"


@pytest.mark.parametrize("licence", [
    "Mozilla Public License 2.0 (MPL 2.0)", "MPL-2.0", "GNU Lesser General Public License v3 (LGPLv3)",
    "LGPL-2.1-or-later", "GNU Lesser General Public License v2 or later (LGPLv2+)", "UNKNOWN",
])
def test_weak_copyleft_and_unknown_need_review(licence):
    assert check_licenses.classify(licence) == "review"


@pytest.mark.parametrize("licence", [
    "GPL-3.0-only", "GNU General Public License v3 (GPLv3)", "GPLv2+", "GNU Affero General Public License v3",
    "AGPL-3.0", "SSPL-1.0", "BUSL-1.1", "Commercial",
])
def test_strong_copyleft_is_denied(licence):
    assert check_licenses.classify(licence) == "deny"


def test_every_allow_list_entry_has_a_reason():
    assert all(reason.strip() for reason in check_licenses.ALLOW_REVIEWED.values())

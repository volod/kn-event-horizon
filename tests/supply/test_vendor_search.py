"""The vendor list follows the terms, and the page works without a network."""

import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from kn import cli
from kn.sources.catalogue import reviewed_catalogue
from kn.supply.vendor_search.messages import page_messages
from kn.supply.vendor_search.page import render_page
from kn.supply.vendor_search.vendors import Vendor, load_vendors


def test_terms_that_permit_the_home_page_only_refuse_a_search_address() -> None:
    vendors = {vendor.id: vendor for vendor in load_vendors().vendors}
    assert vendors["st"].links == "home_only"
    row = vendors["nxp"].model_dump() | {"links": "home_only"}
    with pytest.raises(ValidationError, match="home page only"):
        Vendor.model_validate(row)


def test_listed_vendors_name_known_sources_and_have_a_stated_rule() -> None:
    known = {row["source_id"] for row in reviewed_catalogue(validate_profiles=False)}
    for vendor in load_vendors().vendors:
        assert set(vendor.source_ids) <= known
        for locale in ("en", "uk"):
            assert page_messages(locale)[f"rule_{vendor.id.replace('-', '_')}"]


def test_the_command_writes_one_page_that_loads_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO", logger="kn.operator")
    for _ in range(2):
        assert cli.main(["--json", "source", "search-page", "--data-dir", str(tmp_path)]) == 0
    result = json.loads(caplog.records[-1].message)
    page = Path(result["search_page"]).read_text(encoding="ascii")
    assert page == render_page()
    assert "default-src 'none'" in page
    assert " src=" not in page and "<link" not in page and "/*KN_" not in page
    assert page.count("</script>") == 1
    asked = set(re.findall(r'(?:data-t="|\b(?:t|fill)\(")(\w*[a-z])"', page))
    assert "title" in asked and asked <= page_messages("uk").keys()

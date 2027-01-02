"""Write the vendor search page as one file without network content."""

import json
from importlib.resources import files
from pathlib import Path

from kn.supply.vendor_search.messages import page_messages
from kn.supply.vendor_search.vendors import load_vendors

LOCALES = ("en", "uk")
PAGE_PATH = Path("vendor-search") / "index.html"
_MARKER = "/*KN_DATA*/null"


def render_page() -> str:
    """Insert the vendor list and both message sets into the page."""
    data = {
        "vendors": [vendor.model_dump(mode="json") for vendor in load_vendors().vendors],
        "messages": {locale: page_messages(locale) for locale in LOCALES},
    }
    # ASCII JSON without "<" cannot close the script element.
    payload = json.dumps(data, ensure_ascii=True, sort_keys=True).replace("<", "\\u003c")
    resources = files("kn.supply.vendor_search") / "resources"
    template = (resources / "page.html").read_text(encoding="ascii")
    script = (resources / "page.js").read_text(encoding="ascii")
    return template.replace("/*KN_SCRIPT*/", script).replace(_MARKER, payload)


def search_page_operation(data_dir: Path) -> dict[str, object]:
    """Write the page under the data directory. No vendor is contacted."""
    target = data_dir / PAGE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.write_text(render_page(), encoding="ascii")
    temporary.replace(target)
    return {
        "status": "written",
        "search_page": str(target.resolve()),
        "address": target.resolve().as_uri(),
        "vendors": len(load_vendors().vendors),
    }

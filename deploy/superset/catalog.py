"""Compile the interface catalogs of Superset: upstream translations plus the overlay of KN.

Upstream marks a guess that nobody checked as fuzzy, and many are wrong: "Edit user" became
"Edit query". A fuzzy or broken entry is left out, and the overlay uk.po fills what KN needs. Each
language gets messages.mo for the server and messages.json (Jed 1.x) for the browser.

Usage: python catalog.py TRANSLATIONS_DIR OVERLAY
"""

import json
import re
import sys
from pathlib import Path
from typing import Any

from babel.messages.catalog import Catalog, Message
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po

LANGUAGE = "uk"
DOMAIN = "superset"
PLACEHOLDER = re.compile(r"%\(\w+\)[a-z]|%[sd]|\{\{?\w+\}?\}")


def texts(value: Any) -> tuple[str, ...]:
    return tuple(value) if isinstance(value, (list, tuple)) else (value,)


def load(path: Path) -> Catalog:
    with path.open("rb") as source:
        return read_po(source, locale=LANGUAGE)


def complete(message: Message) -> bool:
    """Every plural form has text, and each form keeps the placeholders of the original."""
    wanted = {tuple(sorted(PLACEHOLDER.findall(text))) for text in texts(message.id)}
    forms = texts(message.string)
    return all(form and tuple(sorted(PLACEHOLDER.findall(form))) in wanted for form in forms)


def merge(upstream: Catalog, overlay: Catalog, browser_code: str = "") -> Catalog:
    """Checked upstream entries, replaced or completed by the overlay. A stale overlay entry fails.

    The bundled catalog misses some texts of the browser code, so the code counts as a use too.
    """
    merged = Catalog(locale=LANGUAGE, domain=DOMAIN, fuzzy=False)
    for message in upstream:
        if message.id and not message.fuzzy and complete(message):
            merged.add(message.id, message.string, context=message.context)
    for message in overlay:
        if not message.id:
            continue
        known = upstream.get(message.id, message.context) is not None
        if not known and json.dumps(texts(message.id)[0]) not in browser_code:
            raise ValueError(f"the overlay has a text that Superset does not use: {message.id!r}")
        if message.fuzzy or not complete(message):
            raise ValueError(f"the overlay entry is incomplete: {message.id!r}")
        merged.delete(message.id, message.context)
        merged.add(message.id, message.string, context=message.context)
    return merged


def jed(catalog: Catalog) -> dict[str, Any]:
    entries: dict[str, Any] = {
        "": {"domain": DOMAIN, "lang": LANGUAGE, "plural_forms": catalog.plural_forms}
    }
    for message in catalog:
        if message.id:
            key = texts(message.id)[0]
            entries[f"{message.context}\x04{key}" if message.context else key] = list(
                texts(message.string)
            )
    return {"domain": DOMAIN, "locale_data": {DOMAIN: entries}}


def main(translations: Path, overlay: Path) -> None:
    target = translations / LANGUAGE / "LC_MESSAGES"
    upstream = load(target / "messages.po")
    assets = translations.parent / "static" / "assets"
    browser_code = "".join(path.read_text("utf-8") for path in sorted(assets.glob("*.js")))
    merged = merge(upstream, load(overlay), browser_code)
    with (target / "messages.mo").open("wb") as output:
        write_mo(output, merged)
    (target / "messages.json").write_text(
        json.dumps(jed(merged), ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )
    sys.stdout.write(f"{LANGUAGE}: {len(merged)} of {len(upstream)} texts translated\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

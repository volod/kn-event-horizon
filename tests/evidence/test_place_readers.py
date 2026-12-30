"""Every reader of the order of claims uses the rule that also counts withdrawn claims."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RULE = "kn.evidence.supersession"
COLUMNS = {"supersedes", "precedes"}
# A new reader joins this list only when it asks `places` or `withdrawals` for the withdrawn claims.
READERS = {
    "src/kn/evidence/withdrawn.py": "the places themselves",
    "src/kn/evidence/supersession.py": "the rule over claims and places",
    "src/kn/evidence/selection.py": "takes the withdrawn claims beside the known ones",
    "src/kn/evidence/projection.py": "takes the withdrawn claims beside the known ones",
    "src/kn/review/facts.py": "loads the withdrawn claims beside the stored ones",
    "src/kn/evidence/asof.py": "reads `places`",
    "src/kn/interchange/export/claim_read.py": "reads `places`",
    "src/kn/identity/tracking/renewal.py": "copies the place of the withdrawn claim",
    "src/kn/evidence/read.py": "loads neighbors; the refresh adds the withdrawn ones",
    "src/kn/engine/withdrawal_receipts.py": "copies both into the receipt",
}
# They state or validate the columns of one claim and order nothing.
WRITERS = {
    "src/kn/evidence/model.py",
    "src/kn/evidence/lineage.py",
    "src/kn/identity/tracking/chain.py",
    "src/kn/keys/kinds/evidence.py",
}


def _reads_order(source: str) -> bool:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module == RULE:
            return True
        if isinstance(node, ast.Attribute) and node.attr in COLUMNS:
            return True
        if isinstance(node, ast.Constant) and node.value in COLUMNS:
            return True
    return False


def test_only_known_modules_read_the_order_of_claims() -> None:
    using = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src/kn").rglob("*.py")
        if _reads_order(path.read_text(encoding="utf-8"))
    }
    assert using == READERS.keys() | WRITERS


@pytest.mark.parametrize(
    "planted",
    [
        "newer = claims.alias()\nquery = sa.exists().where(newer.c.supersedes == claims.c.claim_key)",
        "last = [row for row in rows if row['precedes'] is None]",
        "from kn.evidence.supersession import retired\ngone = retired(claims)",
    ],
    ids=["column", "row", "rule"],
)
def test_a_planted_reader_is_found(planted: str) -> None:
    assert _reads_order(planted)

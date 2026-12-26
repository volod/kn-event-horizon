"""The registered evidence contract, apart from its writer, because every row derives its key here."""

from functools import cache

from kn.contracts.loader import load_contract
from kn.contracts.model import Contract
from kn.contracts.schemas import RESOURCES

CONTRACT = RESOURCES / "evidence" / "claims" / "1.0.0.json"


@cache
def evidence_contract() -> Contract:
    return load_contract(CONTRACT)

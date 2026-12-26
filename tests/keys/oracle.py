"""A second derivation of content keys, written from the identifier specification alone.

It shares no code with kn-ontology, so a vector that both derive is right for the specified reason.
Its input is already canonical: exact strings, padded UTC instants and no null.
"""

import hashlib
import json
from datetime import date

DOMAIN = b"kn-key/v1\x00"
EPOCH = date(1970, 1, 1)


def key(code: int, label: str, fields: object, *, instant: str | None = None) -> str:
    """The key of canonical `fields`; `instant` selects layout T and supplies its day."""
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    identity = hashlib.sha256(canonical.encode("ascii")).digest()
    hashed = hashlib.sha256(DOMAIN + code.to_bytes(2) + identity).digest()
    head = f"{code:012b}"
    if instant is not None:
        head += f"{(date.fromisoformat(instant[:10]) - EPOCH).days:016b}"
    # 128 bits less the 4 version and 2 variant bits, which split the payload after bits 48 and 60.
    payload = head + "".join(f"{byte:08b}" for byte in hashed)[: 122 - len(head)]
    bits = payload[:48] + "1000" + payload[48:60] + "10" + payload[60:]
    return f"{label}-{int(bits, 2):032x}"

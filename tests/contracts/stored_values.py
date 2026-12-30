"""Values and the one answer that every layer gives: typed rows, generated models and database.

The answers are written by hand and never read from a contract, so a contract that changes by
mistake fails here.
"""

ACCEPTED_DATES = (
    "2026",
    "2026-02",
    "2026-04-30",
    "2026-12-31",
    "2024-02-29",
    "2000-02-29",
    "0001-01-01",
    "0004-02-29",
    "9999-12-31",
)
REFUSED_DATES = (
    "2026-13",
    "2026-00",
    "2026-02-29",
    "2026-02-30",
    "1900-02-29",
    "2026-04-31",
    "2026-01-00",
    "2026-01-32",
    "0000",
    "0000-01",
    "0000-02-29",
    "2026-1",
    "2026-01-01\n",
    "2026\n",
    "\u0662\u0660\u0662\u0666",
    "",
)

ASSERTIONS = ("declared", "observed", "derived", "reported")
# The assertion types that a cited declaration may have, by table.
ADMITTED = {
    "trade_declarations": {"declared"},
    "organization_control": {"declared"},
    "compliance_declarations": {"declared", "observed"},
    "lifecycle_declarations": {"declared", "reported"},
}

# Text and the stored UTC instant.
ACCEPTED_TIMES = {
    "2026-01-01T00:00:00Z": "2026-01-01T00:00:00+00:00",
    "2026-01-01T00:00:00.1Z": "2026-01-01T00:00:00.100000+00:00",
    "2026-01-01T00:00:00.123456Z": "2026-01-01T00:00:00.123456+00:00",
    "2026-01-01T01:59:00.999999+01:59": "2026-01-01T00:00:00.999999+00:00",
    "2024-02-29T00:00:00-00:30": "2024-02-29T00:30:00+00:00",
    "2026-01-01t00:00:00z": "2026-01-01T00:00:00+00:00",
}
# A seventh digit is refused even when it is zero, so no reader has to decide what it may drop.
FINER_TIMES = (
    "2026-01-01T00:00:00.1234567Z",
    "2026-01-01T00:00:00.1234560Z",
    "2026-01-01T00:00:00.9999999+01:00",
    "2026-01-01T00:00:00.123456789Z",
)
REFUSED_TIMES = (
    *FINER_TIMES,
    "2026-01-01T00:00:00,123Z",
    "2026-01-01 00:00:00Z",
    "2026-01-01T00:00:00",
    "2026-01-01T00:00:00+01:60",
    "20260101T000000Z",
    "1767225600",
)

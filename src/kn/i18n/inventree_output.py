"""Operator text for `kn inventree` and for the import of an instance by `kn source run`."""

from collections.abc import Iterator

from kn.i18n import Translator
from kn.i18n.display import with_display_digest


def inventree_result(translator: Translator, result: dict[str, object]) -> str:
    """The versions and the status, or the class of a diff, with the changes that explain it."""
    if result.get("status") == "planned":
        return translator.text("cli.inventree_plan", **result)
    if result.get("status") == "applied":
        return _applied(translator, result)
    if "promotion" in result:
        return _upgrade(translator, result)
    if "counts" in result:
        return _profile(translator, result)
    if "from_version" in result:
        summary = translator.text("cli.inventree_diff", **result)
    elif "run_id" in result:
        summary = translator.text("cli.inventree_captured", **_shown(result))
    else:
        profile = result["profile"] or translator.text("cli.inventree_no_profile")
        directions = result["schema_allows"]
        assert isinstance(directions, list)
        allows = ", ".join(directions) or translator.text("cli.inventree_allows_nothing")
        summary = translator.text(
            "cli.inventree_probe", **{**_shown(result), "profile": profile, "allows": allows}
        )
    changes = result["changes"]
    assert isinstance(changes, list)
    lines = (
        translator.text(
            "cli.inventree_change",
            classification=change["classification"],
            item=change["key"],
            change=change["change"],
        )
        for change in changes
    )
    return "\n".join((summary, *lines))


def _applied(translator: Translator, result: dict[str, object]) -> str:
    """The counts of an apply, then what it left alone: changed since the plan, or refused."""
    changed, left, gone = result["changed"], result["left"], result["gone"]
    assert isinstance(changed, list) and isinstance(left, list) and isinstance(gone, list)
    kept = (translator.text("cli.inventree_kept", **item) for item in changed)
    unwritten = (translator.text("cli.inventree_left", **item) for item in left)
    deleted = (translator.text("cli.inventree_gone", **item) for item in gone)
    refused, waiting = result["refused"], result["waiting"]
    assert isinstance(refused, list) and isinstance(waiting, list)
    unnamed = translator.text("cli.inventree_no_profile")
    answered = (
        translator.text(
            "cli.inventree_refused", item=_object(item), fields=", ".join(item["fields"]) or unnamed
        )
        for item in refused
    )
    referring = (translator.text("cli.inventree_waiting", item=_object(item)) for item in waiting)
    applied = translator.text("cli.inventree_applied", **result)
    return "\n".join((applied, *kept, *unwritten, *deleted, *answered, *referring))


def _object(item: dict[str, str]) -> str:
    """The resource, KN ID and series of an object. A template has no KN ID."""
    return " ".join(filter(None, (item["resource"], item["kn_id"], item["series"])))


def _shown(result: dict[str, object]) -> dict[str, object]:
    """The result with its schema digest abbreviated for comparison by eye; JSON keeps it whole."""
    return with_display_digest(result, "digest")


def import_lines(translator: Translator, result: dict[str, object]) -> Iterator[str]:
    """What an instance import did and what needs attention. Other sources have no such lines."""
    if "hint" in result:
        yield translator.text("cli.source_import_hint", hint=result["hint"])
    found = result.get("exchange")
    if not isinstance(found, dict):
        return
    yield translator.text(
        "cli.source_import",
        claims=result["claim_count"],
        bound=found["bound"],
        echoes=found["echoes"],
        loaded=_counts(found["loaded"]),
    )
    if items := ", ".join(found["counterpart_missing"]):
        yield translator.text("cli.source_import_missing", items=items)
    if items := ", ".join(found["duplicates"]):
        yield translator.text("cli.source_import_duplicates", items=items)
    if items := _counts(found["skipped"]):
        yield translator.text("cli.source_import_skipped", items=items)
    if items := _counts(found["unread_fields"]):
        yield translator.text("cli.source_import_unread", items=items)
    yield translator.text("cli.source_import_report", path=result["report"])


def _counts(values: dict[str, int]) -> str:
    return ", ".join(f"{name} {count}" for name, count in values.items())


def _upgrade(translator: Translator, result: dict[str, object]) -> str:
    """The candidate's status, then each schema change and the profile work it needs."""
    suite = result["suite"]
    assert isinstance(suite, dict)
    passed = (
        translator.text("cli.inventree_suite_passed")
        if suite["passed"]
        else translator.text("cli.inventree_suite_failed")
    )
    lines = [
        translator.text("cli.inventree_upgrade", **{**_shown(result), "suite": passed}),
    ]
    changes = result["changes"]
    assert isinstance(changes, list)
    for change in changes:
        fields = ", ".join(change["profile_fields"]) or translator.text("cli.inventree_no_profile")
        lines.append(
            translator.text(
                "cli.inventree_upgrade_change",
                classification=change["classification"],
                item=change["key"],
                change=change["change"],
                fields=fields,
            )
        )
        if change["classification"] != "compatible":
            lines.append(
                translator.text(
                    "cli.inventree_upgrade_profile",
                    fields=fields,
                    action=change["action"],
                )
            )
    return "\n".join(lines)


def _profile(translator: Translator, result: dict[str, object]) -> str:
    """The counts of a valid profile, then what an export to InvenTree loses and why."""
    counts, fields, undeclared = result["counts"], result["fields"], result["undeclared"]
    assert isinstance(counts, dict) and isinstance(fields, list) and isinstance(undeclared, list)
    lines = [translator.text("cli.inventree_mapping", total=len(fields), **{**result, **counts})]
    if undeclared:
        lines.append(translator.text("cli.inventree_undeclared", items=", ".join(undeclared)))
    if read := [item["field_id"] for item in fields if item["carriers"] and not item["written"]]:
        lines.append(translator.text("cli.inventree_read_only", items=", ".join(read)))
    reasons: dict[str, list[str]] = {}
    for item in fields:
        if item["lost_values"]:
            values = ", ".join(item["lost_values"])
            lines.append(
                translator.text("cli.inventree_partial", item=item["field_id"], values=values)
            )
        if item["reason"] is not None and item["carriers"]:
            lines.append(
                translator.text(
                    "cli.inventree_part_loss", item=item["field_id"], reason=item["reason"]
                )
            )
        elif item["reason"] is not None:
            reasons.setdefault(item["reason"], []).append(item["field_id"])
    lines.extend(
        translator.text("cli.inventree_loss", items=", ".join(names), reason=reason)
        for reason, names in reasons.items()
    )
    return "\n".join(lines)

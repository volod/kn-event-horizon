"""Operator text for `kn inventree`: one summary line, then one line for each change or loss."""

from kn.i18n import Translator


def inventree_result(translator: Translator, result: dict[str, object]) -> str:
    """The versions and the status, or the class of a diff, with the changes that explain it."""
    if "counts" in result:
        return _profile(translator, result)
    if "from_version" in result:
        summary = translator.text("cli.inventree_diff", **result)
    elif "run_id" in result:
        summary = translator.text("cli.inventree_captured", **result)
    else:
        profile = result["profile"] or translator.text("cli.inventree_no_profile")
        directions = result["schema_allows"]
        assert isinstance(directions, list)
        allows = ", ".join(directions) or translator.text("cli.inventree_allows_nothing")
        summary = translator.text(
            "cli.inventree_probe", **{**result, "profile": profile, "allows": allows}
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
        if item["reason"] is not None:
            reasons.setdefault(item["reason"], []).append(item["field_id"])
    lines.extend(
        translator.text("cli.inventree_loss", items=", ".join(names), reason=reason)
        for reason, names in reasons.items()
    )
    return "\n".join(lines)

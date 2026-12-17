"""Operator text for `kn inventree`: one summary line, then one line for each schema change."""

from kn.i18n import Translator


def inventree_result(translator: Translator, result: dict[str, object]) -> str:
    """The versions and the status, or the class of a diff, with the changes that explain it."""
    if "from_version" in result:
        summary = translator.text("cli.inventree_diff", **result)
    elif "run_id" in result:
        summary = translator.text("cli.inventree_captured", **result)
    else:
        profile = result["profile"] or translator.text("cli.inventree_no_profile")
        summary = translator.text("cli.inventree_probe", **{**result, "profile": profile})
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

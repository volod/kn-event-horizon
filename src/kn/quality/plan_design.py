"""Find the capabilities whose design needs a review before their next task.

Many open tasks from discovered work for one capability in one delivery group show that its rules are
not settled. The count asks for a review of the design. It never limits the number of tasks.
"""

from collections import Counter

from kn.quality.plan_model import Task

DESIGN_REVIEW_TASKS = 4
"""Open tasks from discovered work, for one capability in one group, that ask for a review."""

type Area = tuple[str, str]
"""A capability and the delivery group with its open tasks."""


def design_reviews(tasks: list[Task]) -> dict[Area, int]:
    """Return each area to review with the number of its open tasks from discovered work."""
    counts = Counter(
        (task.serves, task.group) for task in tasks if task.is_discovered and task.serves
    )
    return {area: count for area, count in sorted(counts.items()) if count >= DESIGN_REVIEW_TASKS}


def design_review_line(reviews: dict[Area, int]) -> str:
    """Name the areas to review, with the rule that says how."""
    named = ", ".join(
        f"`{capability}` in `{group}` ({count})" for (capability, group), count in reviews.items()
    )
    return (
        f"design review before the next task: {named}; "
        "see Find the root cause in docs/guide/planning-workflow.md"
    )

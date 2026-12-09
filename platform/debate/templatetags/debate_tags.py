from accounts.services import can_write
from django import template
from features.services import is_enabled

from .. import services
from ..models import Reformulation

register = template.Library()


def _reformulation_rows(reformulations, user):
    return [
        {
            "obj": r,
            "can_decide": bool(
                user.is_authenticated
                and services.decider_of(r.target) is not None
                and services.decider_of(r.target).pk == user.pk
                and r.state == Reformulation.PENDING
            ),
        }
        for r in reformulations
    ]


@register.inclusion_tag("debate/section.html", takes_context=True)
def debate_section(context, amendment):
    """Public debate of an amendment: arguments, their revisions and reformulations."""
    user = context["request"].user
    enabled = is_enabled("debate")
    writer = enabled and can_write(user)
    arguments = []
    contestable = []
    rationale_rows = []
    if enabled:
        for argument in amendment.arguments.select_related(
            "author", "contests", "contests_rationale"
        ):
            revisions = []
            for revision in argument.revisions.order_by("number"):
                revisions.append(
                    {
                        "obj": revision,
                        "can_reformulate": writer and services.can_reformulate(user, revision),
                        "reformulations": _reformulation_rows(
                            revision.reformulations.select_related("contester"), user
                        ),
                    }
                )
                if writer and services.can_contest(user, revision):
                    contestable.append(
                        (
                            f"arg:{revision.pk}",
                            f"{argument.author.public_handle}: {revision.body[:60]}",
                        )
                    )
            arguments.append({"obj": argument, "revisions": revisions})
        for revision in amendment.revisions.order_by("number"):
            rationale_rows.append(
                {
                    "obj": revision,
                    "can_reformulate": writer and services.can_reformulate(user, revision),
                    "reformulations": _reformulation_rows(
                        revision.reformulations.select_related("contester"), user
                    ),
                }
            )
            if writer and services.can_contest(user, revision):
                contestable.append(
                    (f"rat:{revision.pk}", f"#{revision.number}: {revision.rationale[:60]}")
                )
    return {
        "enabled": enabled,
        "writer": writer,
        "amendment": amendment,
        "arguments": arguments,
        "rationales": rationale_rows,
        "contestable": contestable,
        "debatable": amendment.state in services.DEBATABLE,
        "csrf_token": context.get("csrf_token"),
    }

from accounts.models import Transcript
from accounts.services import can_write
from django import template
from features.services import is_enabled
from moderation.services import masked_notice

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
    # The member may write as themselves or as an AI account they answer for.
    ai_accounts = list(user.ai_accounts.all()) if writer else []
    actors = [user, *ai_accounts] if writer else []
    transcripts = (
        list(Transcript.objects.filter(ai_account__in=ai_accounts).select_related("ai_account"))
        if ai_accounts
        else []
    )
    arguments = []
    contestable = []
    rationale_rows = []
    if enabled:
        for argument in amendment.arguments.select_related(
            "author", "contests", "contests_rationale"
        ):
            revisions = []
            for revision in argument.revisions.select_related("transcript").order_by("number"):
                revisions.append(
                    {
                        "obj": revision,
                        "can_reformulate": any(
                            services.can_reformulate(a, revision) for a in actors
                        ),
                        "reformulations": _reformulation_rows(
                            revision.reformulations.select_related("contester", "transcript"), user
                        ),
                    }
                )
                if any(services.can_contest(a, revision) for a in actors):
                    contestable.append(
                        (
                            f"arg:{revision.pk}",
                            f"{argument.author.public_handle}: "
                            f"{masked_notice(argument) or revision.body[:60]}",
                        )
                    )
            arguments.append({"obj": argument, "revisions": revisions})
        for revision in amendment.revisions.select_related("transcript").order_by("number"):
            rationale_rows.append(
                {
                    "obj": revision,
                    "can_reformulate": any(services.can_reformulate(a, revision) for a in actors),
                    "reformulations": _reformulation_rows(
                        revision.reformulations.select_related("contester", "transcript"), user
                    ),
                }
            )
            if any(services.can_contest(a, revision) for a in actors):
                contestable.append(
                    (
                        f"rat:{revision.pk}",
                        f"#{revision.number}: "
                        f"{masked_notice(amendment) or revision.rationale[:60]}",
                    )
                )
    return {
        "enabled": enabled,
        "writer": writer,
        "ai_accounts": ai_accounts,
        "transcripts": transcripts,
        "amendment": amendment,
        "arguments": arguments,
        "rationales": rationale_rows,
        "contestable": contestable,
        "debatable": amendment.state in services.DEBATABLE,
        "csrf_token": context.get("csrf_token"),
    }

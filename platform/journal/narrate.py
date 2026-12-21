"""A plain reading of each journal entry, in the interface language.

`SENTENCES` holds one translated sentence per recorded event. Some events read differently
depending on one payload field (a vote for or against, the reason a review was cancelled):
their sentences are keyed `event:value`, with `VARIANT_FIELDS` naming the field, and the
plain `event` key stays as the reading of an unexpected value. Placeholders take the payload
fields plus `actor`, the handle to display for the entry's author.

Entries are never rewritten, so the stored actor handle of an anonymized account is mapped
to its current handle by the caller (`handles`). Payloads hold no contribution text; the one
free text they carry, a masking reason, is public and keeps its original language."""

from core.original import in_original_language
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import JournalEntry

SENTENCES: dict[str, str] = {
    "account.anonymized": gettext_lazy(
        "An account was anonymized: its contributions now appear under %(handle)s."
    ),
    "account.stance_changed": gettext_lazy("%(actor)s changed their declared position."),
    "accounts.transcript_added": gettext_lazy(
        "%(actor)s added a conversation transcript for an AI account."
    ),
    "amendment.proposed": gettext_lazy("%(actor)s proposed amendment %(amendment)s."),
    "amendment.proposed:founding": gettext_lazy(
        "%(actor)s proposed the founding text of the declaration (%(articles)s articles) "
        "as amendment %(amendment)s."
    ),
    "amendment.proposed:modify": gettext_lazy(
        "%(actor)s proposed amendment %(amendment)s, a change to an article."
    ),
    "amendment.proposed:create": gettext_lazy(
        "%(actor)s proposed amendment %(amendment)s, a new article."
    ),
    "amendment.proposed:delete": gettext_lazy(
        "%(actor)s proposed amendment %(amendment)s, the removal of an article."
    ),
    "amendment.proposed:move": gettext_lazy(
        "%(actor)s proposed amendment %(amendment)s, a move of an article."
    ),
    "amendment.revised": gettext_lazy(
        "%(actor)s revised amendment %(amendment)s (revision %(revision)s)."
    ),
    "amendment.updated": gettext_lazy(
        "%(actor)s updated amendment %(amendment)s to the current text of the article "
        "(revision %(revision)s)."
    ),
    "amendment.withdrawn": gettext_lazy("%(actor)s withdrew amendment %(amendment)s."),
    "amendment.supported": gettext_lazy("%(actor)s supported amendment %(amendment)s."),
    "committee.review_opened": gettext_lazy(
        "%(actor)s opened the committee review of amendment %(amendment)s."
    ),
    "committee.voted": gettext_lazy("%(actor)s voted on amendment %(amendment)s."),
    "committee.voted:true": gettext_lazy("%(actor)s voted to adopt amendment %(amendment)s."),
    "committee.voted:false": gettext_lazy(
        "%(actor)s voted against adopting amendment %(amendment)s."
    ),
    "committee.review_cancelled": gettext_lazy(
        "The committee review of amendment %(amendment)s was closed without a decision."
    ),
    "committee.review_cancelled:withdrawn": gettext_lazy(
        "The committee review of amendment %(amendment)s was closed without a decision: "
        "its author withdrew it."
    ),
    "committee.review_cancelled:masked": gettext_lazy(
        "The committee review of amendment %(amendment)s was closed without a decision: "
        "the committee masked the amendment."
    ),
    "committee.review_cancelled:outdated": gettext_lazy(
        "The committee review of amendment %(amendment)s was closed without a decision: "
        "another amendment changed the article first, so this one must be updated."
    ),
    "committee.review_cancelled:stale": gettext_lazy(
        "The committee review of amendment %(amendment)s was closed without a decision: "
        "the article had changed since the amendment was written, so it must be updated."
    ),
    "committee.adopted": gettext_lazy(
        "The committee adopted amendment %(amendment)s (%(approvals)s for, %(rejections)s "
        "against); %(actor)s published the motivated response."
    ),
    "committee.rejected": gettext_lazy(
        "The committee rejected amendment %(amendment)s (%(approvals)s for, %(rejections)s "
        "against); %(actor)s published the motivated response."
    ),
    "committee.arbitration_voted": gettext_lazy(
        "%(actor)s voted on the arbitration of reformulation %(reformulation)s."
    ),
    "committee.arbitration_voted:true": gettext_lazy(
        "%(actor)s voted to uphold reformulation %(reformulation)s as a fair restatement."
    ),
    "committee.arbitration_voted:false": gettext_lazy(
        "%(actor)s voted against upholding reformulation %(reformulation)s."
    ),
    "committee.arbitrated": gettext_lazy(
        "The committee arbitrated reformulation %(reformulation)s (%(approvals)s of "
        "%(votes)s votes in favour)."
    ),
    "committee.arbitrated:upheld": gettext_lazy(
        "The committee upheld reformulation %(reformulation)s as a fair restatement "
        "(%(approvals)s of %(votes)s votes in favour)."
    ),
    "committee.arbitrated:overruled": gettext_lazy(
        "The committee overruled reformulation %(reformulation)s: it is not a fair "
        "restatement (%(approvals)s of %(votes)s votes in favour)."
    ),
    "debate.reformulated": gettext_lazy(
        "%(actor)s restated the other side's text (reformulation %(reformulation)s), "
        "the step required before contesting it."
    ),
    "debate.reformulation_decided": gettext_lazy(
        "%(actor)s answered reformulation %(reformulation)s."
    ),
    "debate.reformulation_decided:true": gettext_lazy(
        "%(actor)s accepted reformulation %(reformulation)s as a fair restatement."
    ),
    "debate.reformulation_decided:false": gettext_lazy(
        "%(actor)s refused reformulation %(reformulation)s as not a fair restatement."
    ),
    "debate.argued": gettext_lazy("%(actor)s argued on amendment %(amendment)s."),
    "debate.argued:pro": gettext_lazy("%(actor)s argued for amendment %(amendment)s."),
    "debate.argued:con": gettext_lazy("%(actor)s argued against amendment %(amendment)s."),
    "debate.argument_revised": gettext_lazy(
        "%(actor)s revised their argument %(argument)s (revision %(revision)s)."
    ),
    "debate.escalated": gettext_lazy(
        "Reformulation %(reformulation)s went to the committee for arbitration."
    ),
    "debate.escalated:timeout": gettext_lazy(
        "Reformulation %(reformulation)s went to the committee for arbitration: it waited "
        "too long for an answer."
    ),
    "debate.escalated:refusals": gettext_lazy(
        "Reformulation %(reformulation)s went to the committee for arbitration after "
        "repeated refusals."
    ),
    "declaration.translation_imported": gettext_lazy(
        "An unofficial translation (%(language)s) of article %(article)s, version %(version)s, "
        "was imported."
    ),
    "moderation.masked": gettext_lazy(
        "The committee masked a contribution (%(approvals)s of %(votes)s votes in favour). "
        "Reason: %(reason)s"
    ),
    "moderation.masked:amendments.amendment": gettext_lazy(
        "The committee masked amendment %(id)s (%(approvals)s of %(votes)s votes in "
        "favour). Reason: %(reason)s"
    ),
    "moderation.masked:debate.argument": gettext_lazy(
        "The committee masked argument %(id)s (%(approvals)s of %(votes)s votes in "
        "favour). Reason: %(reason)s"
    ),
    "moderation.masked:debate.reformulation": gettext_lazy(
        "The committee masked reformulation %(id)s (%(approvals)s of %(votes)s votes in "
        "favour). Reason: %(reason)s"
    ),
    "moderation.masked:accounts.transcript": gettext_lazy(
        "The committee masked transcript %(id)s (%(approvals)s of %(votes)s votes in "
        "favour). Reason: %(reason)s"
    ),
}

# Event -> the payload field whose value selects the sentence.
VARIANT_FIELDS: dict[str, str] = {
    "amendment.proposed": "kind",
    "committee.voted": "approve",
    "committee.review_cancelled": "reason",
    "committee.arbitration_voted": "uphold",
    "committee.arbitrated": "decision",
    "debate.reformulation_decided": "accepted",
    "debate.argued": "side",
    "debate.escalated": "reason",
    "moderation.masked": "content_type",
}


class _Fields(dict):
    """Payload values for a sentence; a field missing from an old entry reads as "?"."""

    def __missing__(self, key):
        return "?"


def _variant_value(value) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


def sentence_key(entry: JournalEntry) -> str | None:
    """The key of `entry`'s sentence in SENTENCES, or None for an unknown event."""
    field = VARIANT_FIELDS.get(entry.event)
    if field is not None and field in entry.payload:
        variant = f"{entry.event}:{_variant_value(entry.payload[field])}"
        if variant in SENTENCES:
            return variant
    return entry.event if entry.event in SENTENCES else None


def sentence(entry: JournalEntry, handles: dict[str, str]) -> str:
    """The plain reading of `entry`. `handles` maps a stored actor handle to the handle to
    display (an anonymized account's current handle); others are shown as stored."""
    key = sentence_key(entry)
    if key is None:
        return entry.event
    fields = _Fields(entry.payload)
    if entry.event == "moderation.masked" and "reason" in fields:
        # The masking reason is the committee's own free text (the other "reason" fields
        # are codes, read through the variant sentences).
        fields["reason"] = in_original_language(str(fields["reason"]))
    stored = entry.actor_handle
    fields["actor"] = handles.get(stored, stored) if stored else _("Someone")
    return str(SENTENCES[key]) % fields

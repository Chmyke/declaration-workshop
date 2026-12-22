"""Position map of an amendment: who took part, where each person declared themselves on the
sceptical <-> precautionary axis, and which recognised reformulations (accepted by the author
or upheld by the committee, and not masked) bridge two positions.

Pure reading: nothing here writes, and no deliberation rule depends on it."""

from dataclasses import dataclass

from accounts.rules import KIND_AI, STANCES
from amendments.models import Amendment
from django.db.models import Q
from moderation.services import displayed_handle, handle_map, is_masked

from .models import Reformulation
from .services import UNLOCKING, target_author

AUTHOR = "author"
SUPPORTER = "supporter"
CONTRIBUTOR = "contributor"
STANCE_VALUES = [value for value, _label in STANCES]


@dataclass(frozen=True)
class Placed:
    handle: str
    role: str  # AUTHOR | SUPPORTER | CONTRIBUTOR


@dataclass(frozen=True)
class PositionMap:
    columns: dict[int, list[Placed]]  # keys -2..2, always all five
    undeclared: list[Placed]  # humans without a declared stance
    ai: list[Placed]  # AI accounts, never on the axis
    bridges: list[tuple[int, int]]  # (contester, author) stances; recognised, both declared
    max_names: int = 4  # names shown per column before a counter replaces the rest

    @property
    def participant_count(self) -> int:
        on_axis = sum(len(column) for column in self.columns.values())
        return on_axis + len(self.undeclared) + len(self.ai)


def _stance(user) -> int | None:
    """The stance shown on the axis: AI accounts never have one."""
    return None if user.kind == KIND_AI else user.stance


def _reformulations(amendment: Amendment):
    return Reformulation.objects.filter(
        Q(target_argument_revision__argument__amendment=amendment)
        | Q(target_rationale_revision__amendment=amendment)
    )


def _participants(amendment: Amendment):
    """(user, role) pairs, strongest role first: author, supporters, then the debate."""
    yield amendment.author, AUTHOR
    for support in amendment.supports.select_related("user").order_by("created_at", "id"):
        yield support.user, SUPPORTER
    for argument in amendment.arguments.select_related("author"):
        yield argument.author, CONTRIBUTOR
    for reformulation in _reformulations(amendment).select_related("contester"):
        yield reformulation.contester, CONTRIBUTOR


def _bridges(amendment: Amendment) -> list[tuple[int, int]]:
    recognised = (
        _reformulations(amendment)
        .filter(state__in=UNLOCKING)
        .select_related(
            "contester",
            "target_argument_revision__argument__author",
            "target_rationale_revision__amendment__author",
        )
    )
    bridges = []
    for reformulation in recognised:
        if is_masked(reformulation):
            continue
        ends = (_stance(reformulation.contester), _stance(target_author(reformulation.target)))
        if None not in ends:
            bridges.append(ends)
    return bridges


def build_map(amendment: Amendment, max_names: int = 4) -> PositionMap:
    """Everyone who took part in `amendment`, once each, under their current public handle."""
    people = {}
    for user, role in _participants(amendment):
        people.setdefault(user.pk, (user, role))
    mapping = handle_map()
    columns = {value: [] for value in STANCE_VALUES}
    undeclared, ai = [], []
    for user, role in people.values():
        placed = Placed(displayed_handle(user.public_handle, mapping), role)
        stance = _stance(user)
        if user.kind == KIND_AI:
            ai.append(placed)
        elif stance is None:
            undeclared.append(placed)
        else:
            columns[stance].append(placed)
    return PositionMap(columns, undeclared, ai, _bridges(amendment), max_names)

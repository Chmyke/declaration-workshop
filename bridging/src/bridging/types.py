"""Rating types shared by the fit, scoring and simulation modules."""

from dataclasses import dataclass

HELPFUL = 1.0
SOMEWHAT = 0.5
NOT_HELPFUL = 0.0

_ALLOWED_VALUES = (HELPFUL, SOMEWHAT, NOT_HELPFUL)


@dataclass(frozen=True)
class Rating:
    """One participant's signal on one idea."""

    rater_id: str
    item_id: str
    value: float

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or self.value not in _ALLOWED_VALUES:
            raise ValueError(f"rating value must be one of {_ALLOWED_VALUES}, got {self.value!r}")

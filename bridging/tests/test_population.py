import pytest
from bridging.scoring import score
from bridging.simulation.population import (
    Idea,
    Participant,
    honest_ratings,
    make_population,
    standard_ideas,
)
from bridging.types import HELPFUL, NOT_HELPFUL, SOMEWHAT

BRIDGING_IDS = {"bridge-1", "bridge-2", "bridge-3"}


def test_population_size_ids_and_bounds():
    people = make_population(201, spread=0.8, seed=3)
    assert len(people) == 201
    assert [p.id for p in people[:3]] == ["p000", "p001", "p002"]
    assert all(-1.0 <= p.opinion <= 1.0 for p in people)


def test_population_splits_camps_equally_first_camps_take_remainder():
    people = make_population(7, camps=(-1.0, 0.0, 1.0), spread=0.0)
    assert [p.opinion for p in people] == [-1.0, 0.0, 1.0, -1.0, 0.0, 1.0, -1.0]


def test_population_is_deterministic_per_seed():
    assert make_population(50, seed=4) == make_population(50, seed=4)
    assert make_population(50, seed=4) != make_population(50, seed=5)


def test_standard_ideas_layout():
    ideas = {i.id: i for i in standard_ideas()}
    assert len(ideas) == 12
    for k in (1, 2, 3):
        assert ideas[f"bridge-{k}"] == Idea(f"bridge-{k}", 0.0, 0.8)
        assert ideas[f"left-{k}"] == Idea(f"left-{k}", -1.0, 0.5)
        assert ideas[f"right-{k}"] == Idea(f"right-{k}", 1.0, 0.5)
        assert ideas[f"weak-{k}"] == Idea(f"weak-{k}", 0.0, 0.15)


def test_honest_ratings_counts_values_and_determinism():
    people = make_population(30, seed=1)
    ideas = standard_ideas()
    ratings = honest_ratings(people, ideas, 5, seed=2)
    assert len(ratings) == 30 * 5
    assert {r.value for r in ratings} <= {HELPFUL, SOMEWHAT, NOT_HELPFUL}
    for p in people:
        mine = [r.item_id for r in ratings if r.rater_id == p.id]
        assert len(set(mine)) == 5
    assert ratings == honest_ratings(people, ideas, 5, seed=2)


def test_ratings_per_participant_is_capped_at_idea_count():
    ideas = standard_ideas()
    ratings = honest_ratings([Participant("p000", 0.0)], ideas, 99, seed=0)
    assert len(ratings) == len(ideas)


def test_helpful_rate_follows_opinion_and_polarity():
    ideas = [Idea("right", 1.0, 0.5)]
    fans = [Participant(f"f{k}", 1.0) for k in range(400)]
    foes = [Participant(f"e{k}", -1.0) for k in range(400)]
    rate = lambda ps: sum(r.value == HELPFUL for r in honest_ratings(ps, ideas, 1, 0)) / 400  # noqa: E731
    assert rate(fans) > 0.9
    assert rate(foes) < 0.1


def test_zero_probability_idea_splits_into_somewhat_and_not_helpful():
    ideas = [Idea("dead", 0.0, 0.0)]
    people = [Participant(f"p{k}", 0.0) for k in range(2000)]
    values = [r.value for r in honest_ratings(people, ideas, 1, seed=0)]
    assert HELPFUL not in values
    assert abs(values.count(SOMEWHAT) / len(values) - 0.3) < 0.04


@pytest.mark.parametrize("seed", range(20))
def test_algorithm_finds_exactly_the_bridging_ideas(seed):
    people = make_population(200, seed=seed)
    ratings = honest_ratings(people, standard_ideas(), 10, seed=seed)
    scores = score(ratings, seed=seed)
    found = {i for i, s in scores.items() if s.status == "bridging"}
    assert found == BRIDGING_IDS

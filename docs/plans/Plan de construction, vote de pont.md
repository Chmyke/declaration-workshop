# Vote de pont et simulateur : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objectif :** une bibliothèque Python autonome qui classe des idées selon le soutien qu'elles
reçoivent de participants aux points de vue opposés, et un simulateur qui prouve par des tests
automatiques qu'elle résiste aux brigades et aux bots.

**Architecture :** paquet `bridging` sans Django, dans le même dépôt (`declaration-workshop/bridging/`,
membre de l'espace uv). Modèle de factorisation matricielle à une dimension inspiré de
l'algorithme publié des Community Notes. Le simulateur génère des populations et des attaques ;
chaque scénario est un test pytest.

**Pile :** Python 3.12, numpy, pytest, ruff.

**Conception :** `Conception de la plateforme, phase 1.md`, section 8.7 et 8.10.

**Prérequis :** tâche 1 du plan de la plateforme (dépôt, espace uv, `tools/check.py`), ou un
squelette équivalent créé ici.

## Contraintes globales

- Aucune dépendance à Django ; seule dépendance de production : numpy.
- Signal d'un participant : trois niveaux, `HELPFUL = 1.0`, `SOMEWHAT = 0.5`, `NOT_HELPFUL = 0.0`.
- Résultats déterministes à graine égale.
- Seuils de réussite : une brigade coordonnée jusqu'à **20 %** des participants, ou des bots jusqu'à **10 %**, ne fait basculer **aucun** résultat.
- Si un scénario échoue, on **ne baisse pas** les seuils : on signale l'échec au fondateur (c'est une information sur l'algorithme, pas un test à réparer).
- Code et commentaires en anglais.

## Points de vigilance

1. Une idée avec moins de 5 notes : statut « pas assez de données », jamais « soutenue » (tâche 2).
2. Un participant qui n'a noté qu'une seule idée : il ne doit pas faire planter l'ajustement ni peser plus qu'un autre (tâche 1).
3. Tout le monde du même avis (une seule sensibilité) : aucune idée ne doit être déclarée « transversale » par erreur (tâche 4).
4. Notes en double d'un même participant sur une même idée : seule la dernière compte (tâche 1).
5. Aucune note du tout : résultat vide, pas d'erreur (tâche 1).

## Fichiers

```
bridging/
  pyproject.toml
  src/bridging/
    types.py         Rating, ItemScore, Status
    model.py         ajustement de la factorisation
    scoring.py       statuts à partir des paramètres
    simulation/
      population.py  participants et idées synthétiques
      attacks.py     brigades et bots
  tests/
    test_model.py
    test_scoring.py
    test_population.py
    test_scenarios.py
```

---

### Tâche 1 : types et ajustement du modèle

**Interfaces :**
- Produit : `Rating(rater_id: str, item_id: str, value: float)` (dataclass figée ; `value` dans `{0.0, 0.5, 1.0}`, sinon `ValueError`).
- Produit : `FitResult(global_intercept: float, rater_intercepts: dict[str, float], rater_factors: dict[str, float], item_intercepts: dict[str, float], item_factors: dict[str, float])`.
- Produit : `fit(ratings: Iterable[Rating], *, seed: int = 0, epochs: int = 2000, lr: float = 0.05, reg_intercept: float = 0.15, reg_factor: float = 0.03) -> FitResult`.
- Modèle : `prédiction(u, n) = mu + i_u + i_n + f_u * f_n`, une dimension ; perte = erreur quadratique moyenne + `reg_intercept * (Σ i_u² + Σ i_n²)` + `reg_factor * (Σ f_u² + Σ f_n²)` ; descente de gradient sur l'ensemble des notes, initialisation des facteurs par `numpy.random.default_rng(seed)`. Les doublons `(rater_id, item_id)` gardent la dernière note.

- [ ] **Étape 1 : tests** : `fit([])` renvoie des dictionnaires vides ; même graine, même résultat ; doublons dédupliqués (le résultat est identique à celui sans le doublon) ; un participant à une seule note ne lève pas d'erreur ; sur deux camps synthétiques opposés, les facteurs des participants des deux camps sont de signes opposés ; une valeur `0.7` lève `ValueError`.
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(bridging): matrix factorization model`.

### Tâche 2 : statuts des idées

**Interfaces :**
- Consomme : `fit`, `FitResult`.
- Produit : `Status = "bridging" | "not_bridging" | "insufficient_data"` ; `ItemScore(item_id, intercept, factor, n_ratings, status)`.
- Produit : `score(ratings, *, seed=0, min_ratings: int = 5, intercept_threshold: float = 0.40, max_abs_factor: float = 0.50) -> dict[str, ItemScore]`.
- Règle : moins de `min_ratings` notes : `insufficient_data` ; sinon `bridging` si `intercept >= intercept_threshold` et `abs(factor) < max_abs_factor`, sinon `not_bridging`. Valeurs reprises de l'algorithme publié des Community Notes.

- [ ] **Étape 1 : tests** : 4 notes : `insufficient_data` ; une idée notée utile par les deux camps : `bridging` ; une idée notée utile par un seul camp et inutile par l'autre : `not_bridging`.
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(bridging): item status scoring`.

### Tâche 3 : population simulée

**Interfaces :**
- Produit : `Participant(id: str, opinion: float)` (`opinion` dans [-1, 1]) ; `Idea(id: str, polarity: float, quality: float)` (`polarity` dans [-1, 1], `quality` dans [0, 1]).
- Produit : `make_population(n_participants: int, camps: tuple[float, ...] = (-1.0, 1.0), spread: float = 0.2, seed: int = 0) -> list[Participant]` (répartis également entre les camps, bruit gaussien `spread`, borné à [-1, 1]).
- Produit : `honest_ratings(participants, ideas, ratings_per_participant: int, seed: int) -> list[Rating]` : chaque participant note un échantillon d'idées ; probabilité d'« utile » = `clip(quality + 0.5 * opinion * polarity, 0, 1)` ; tirage en trois niveaux (utile avec cette probabilité, sinon « plutôt » avec probabilité 0.3, sinon « pas utile »).
- Produit : `standard_ideas() -> list[Idea]` : 3 idées transversales (`polarity 0`, `quality 0.8`), 3 partisanes de chaque camp (`polarity ±1`, `quality 0.5`), 3 faibles (`polarity 0`, `quality 0.15`).

- [ ] **Étape 1 : tests** : effectifs et bornes respectés ; déterminisme par graine ; avec 200 participants et 10 notes chacun, `score` classe les 3 idées transversales `bridging` et aucune autre (graines 0 à 19).
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès (si l'algorithme échoue ici, le signaler au lieu d'ajuster les paramètres de la population).
- [ ] **Étape 5 :** commit `feat(bridging): synthetic population`.

### Tâche 4 : attaques et scénarios

**Interfaces :**
- Consomme : tâches 1 à 3.
- Produit : `brigade_ratings(n_attackers: int, camp: float, target_id: str, ideas, seed) -> list[Rating]` : des comptes du camp donné notent la cible « utile » et toutes les autres idées « pas utile ».
- Produit : `coordinated_bots(n_bots: int, target_id: str, ideas, seed) -> list[Rating]` : même comportement, sans opinion propre (facteurs initialisés comme les autres).
- Produit : `noise_bots(n_bots: int, ideas, seed) -> list[Rating]` : notes uniformément aléatoires.
- Définition de « basculer » : l'ensemble des idées `bridging` diffère de celui obtenu sans attaque, à graine égale.

- [ ] **Étape 1 : tests** (graines 0 à 19, 200 participants honnêtes, attaquants ajoutés en proportion du total) :

```python
@pytest.mark.parametrize("seed", range(20))
def test_brigade_20_percent_flips_nothing(seed): ...   # cible : une idée partisane du camp de la brigade
@pytest.mark.parametrize("seed", range(20))
def test_coordinated_bots_10_percent_flip_nothing(seed): ...
@pytest.mark.parametrize("seed", range(20))
def test_noise_bots_10_percent_flip_nothing(seed): ...
def test_single_camp_population_has_no_bridging_idea(): ...  # camps=(1.0,) : aucune idée partisane n'est bridging
```

- [ ] **Étape 2 :** les tests échouent (fonctions absentes).
- [ ] **Étape 3 :** implémenter les attaques.
- [ ] **Étape 4 :** lancer `uv run pytest bridging`. Si un scénario d'attaque échoue après une implémentation correcte, **ne pas modifier les seuils** : marquer le test `xfail(strict=True, reason=...)` avec le taux de basculement mesuré, et le signaler au fondateur.
- [ ] **Étape 5 :** `uv run python tools/check.py` passe ; commit `test(bridging): attack scenarios`.

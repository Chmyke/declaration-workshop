# Plateforme, phase 1 : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objectif :** construire l'atelier public de rédaction (texte versionné, amendements, arguments
avec reformulation, décisions motivées du comité, journal chaîné, archive Git publique), lisible
par tous et écrit par des membres invités.

**Architecture :** monolithe Django à rendu serveur, interactions en htmx. Une application
Django par responsabilité ; la logique métier vit dans `services.py` de chaque application, les
vues restent minces. Chaque événement passe par le journal chaîné par empreintes, que l'archive
Git publie.

**Pile :** Python 3.12, Django 5.2 LTS, PostgreSQL 16, htmx 2, uv, pytest + pytest-django,
ruff, `markdown` + `nh3` (rendu Markdown assaini), GitHub Actions.

**Conception :** `Conception de la plateforme, phase 1.md` (à lire avec ce plan).

**Plan voisin, indépendant :** `Plan de construction, vote de pont.md` (bibliothèque hors site).

## Contraintes globales

- Code, noms et commentaires en anglais ; documentation en français.
- Licence du code : AGPL-3.0 (fichier `LICENSE` à la racine). Contributions et texte : CC BY-SA 4.0, acceptée explicitement à l'activation du compte.
- Texte officiel de la déclaration : anglais. Interface : français et anglais (`LANGUAGES = [("fr", ...), ("en", ...)]`), langue par défaut `en`.
- Lecture publique sans compte ; écriture réservée aux membres invités.
- Aucun courriel ni nom réel dans l'archive Git : uniquement `User.public_handle`.
- Versions d'articles, réponses motivées, entrées de journal : immuables par le code (ni `save()` sur un objet existant, ni `delete()`, ni `update()`/`delete()` de queryset).
- Reformulation : escalade au comité après **7 jours** sans réponse ou **3 refus**.
- Décision du comité : **majorité des votants, quorum 3**, l'auteur de l'amendement ne vote pas.
- Seuls les modules de la phase 1 sont construits ; aucun code pour la consultation ouverte.
- Texte visible : jamais de tiret long.
- Une seule commande de vérification : `uv run python tools/check.py`.

## Points de vigilance (non couverts par la conception, testés dans les tâches)

1. Deux amendements adoptés sur la même version d'article presque en même temps : le second doit échouer proprement et passer « à actualiser », jamais écraser le premier (tâche 8).
2. Un visiteur ou un compte IA qui envoie une requête d'écriture interdite (soutien, vote) : refus 403, rien n'est écrit (tâches 6 et 8).
3. Du HTML ou du script dans un texte Markdown (article, argument) : affiché assaini, jamais exécuté (tâche 5).
4. Un export Git relancé ou interrompu : aucun commit en double, état final identique (tâche 9).
5. Délai de 7 jours à la limite exacte, et fuseaux horaires : l'escalade se déclenche à 7 jours pile en UTC, pas avant (tâche 7).

## Structure des fichiers

```
declaration-workshop/
  LICENSE                      AGPL-3.0
  CONTRIBUTING.md              français et anglais, licences des contributions
  pyproject.toml               uv workspace : platform + bridging
  tools/check.py               commande unique de vérification
  .github/workflows/check.yml  CI : PostgreSQL + tools/check.py
  docker-compose.yml           PostgreSQL local
  platform/
    manage.py
    workshop/settings.py, urls.py
    templates/base.html        gabarit fonctionnel sans style (le style viendra d'une planche)
    accounts/                  utilisateurs, invitations, comptes IA
    features/                  interrupteurs de modules
    journal/                   journal chaîné
    declaration/               articles, versions, lecture publique
    amendments/                amendements, révisions, soutiens
    debate/                    arguments, reformulations
    committee/                 examens, votes, réponses motivées, arbitrages
    archive/                   export et contrôle Git
    moderation/                masquage motivé, anonymisation
    core/                      modèle immuable partagé
  bridging/                    voir le plan voisin
```

Chaque application contient `models.py`, `services.py`, `views.py`, `urls.py`, `templates/<app>/`, `tests/`.

---

### Tâche 1 : socle du dépôt

**Fichiers :** tout ce qui est au premier niveau ci-dessus, `platform/manage.py`, `platform/workshop/*`, `platform/templates/base.html`, `platform/tests/test_smoke.py`.

**Interfaces :**
- Produit : projet Django `workshop` ; `DATABASE_URL` lu par `dj-database-url` ; `tools/check.py` lance `ruff check`, `ruff format --check`, puis `pytest` sur `platform` et `bridging` ; code de sortie non nul au premier échec.

- [ ] **Étape 1 : test de fumée**

```python
def test_home_is_public(client):
    response = client.get("/")
    assert response.status_code == 200

def test_languages():
    from django.conf import settings
    assert [code for code, _ in settings.LANGUAGES] == ["en", "fr"]
    assert settings.LANGUAGE_CODE == "en"
```

- [ ] **Étape 2 :** `uv run pytest platform/tests/test_smoke.py` échoue (projet absent).
- [ ] **Étape 3 :** créer le projet, les réglages (i18n avec `LocaleMiddleware`, `TIME_ZONE = "UTC"`, `USE_TZ = True`), une vue d'accueil provisoire, `base.html` (sélecteur de langue, lien vers les licences), `LICENSE`, `CONTRIBUTING.md`, `docker-compose.yml`, `tools/check.py`, le workflow CI avec un service PostgreSQL 16.
- [ ] **Étape 4 :** `uv run python tools/check.py` passe.
- [ ] **Étape 5 :** commit `chore: bootstrap workshop repository`.

### Tâche 2 : comptes, invitations, comptes IA

**Fichiers :** `platform/accounts/{models,services,views,urls,admin}.py`, templates, `platform/accounts/tests/test_accounts.py`.

**Interfaces :**
- Produit : `User(AbstractUser)` avec `public_handle: SlugField(unique)`, `display_name: str`, `kind: "human" | "ai"`, `is_committee: bool`, `licence_accepted_at: datetime | None` ; pour `kind="ai"` : `ai_system: str`, `ai_version: str`, `responsible: FK(User, human)`.
- Produit : `Invitation(email, token, invited_by, expires_at, accepted_at)`.
- Produit : `create_invitation(inviter: User, email: str) -> Invitation` (lève `PermissionDenied` si `inviter.is_committee` est faux) ; `accept_invitation(token: str, public_handle: str, display_name: str, password: str, accept_licence: bool) -> User` (lève `ValidationError` si licence refusée ou invitation expirée) ; `create_ai_account(creator: User, ai_system: str, ai_version: str, responsible: User, public_handle: str) -> User` (comité seulement).
- Produit : `can_write(user) -> bool` (authentifié et licence acceptée) ; `can_vote_or_support(user) -> bool` (`can_write` et `kind == "human"`).

- [ ] **Étape 1 : tests**

```python
def test_only_committee_can_invite(member, committee_member): ...
    # member -> PermissionDenied ; committee_member -> Invitation
def test_accept_requires_licence(invitation):
    with pytest.raises(ValidationError):
        accept_invitation(invitation.token, "ada", "Ada", "pw-123456!", accept_licence=False)
def test_expired_invitation_rejected(expired_invitation): ...
def test_ai_account_needs_human_responsible(committee_member, ai_user): ...
    # responsible de type "ai" -> ValidationError
def test_ai_cannot_vote_or_support(ai_user):
    assert can_write(ai_user) and not can_vote_or_support(ai_user)
def test_public_handle_is_unique(member): ...
```

- [ ] **Étape 2 :** les tests échouent.
- [ ] **Étape 3 :** implémenter modèles, services, vues d'acceptation d'invitation et de connexion (Django auth), administration.
- [ ] **Étape 4 :** les tests passent ; `tools/check.py` passe.
- [ ] **Étape 5 :** commit `feat(accounts): invitations, roles and AI accounts`.

### Tâche 3 : interrupteurs de modules

**Fichiers :** `platform/features/{models,services,templatetags/features.py,admin}.py`, `platform/features/tests/test_features.py`.

**Interfaces :**
- Produit : `ModuleSwitch(name: str unique, enabled: bool)` ; `is_enabled(name: str) -> bool` (module absent de la table = désactivé) ; décorateur de vue `require_module(name)` qui renvoie 404 si désactivé ; balise de gabarit `{% if_module "name" %}...{% endif_module %}`.
- Produit : migration de données qui crée et active `declaration`, `amendments`, `debate`, `committee`, `archive`.

- [ ] **Étape 1 : tests** : module inconnu désactivé ; vue décorée 404 si désactivé, 200 sinon ; la balise n'affiche rien si désactivé ; les cinq modules de la phase 1 sont actifs après migration.
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(features): module switches`.

### Tâche 4 : journal chaîné par empreintes

**Fichiers :** `platform/journal/{models,services}.py`, `platform/core/immutable.py`, `platform/journal/tests/test_journal.py`.

**Interfaces :**
- Produit : `ImmutableModel` (classe abstraite dans `core/immutable.py`) : `save()` refuse un objet déjà enregistré, `delete()` refuse, son gestionnaire refuse `update()` et `delete()` ; lève `ImmutableError`.
- Produit : `JournalEntry(ImmutableModel)` : `seq: int unique`, `created_at`, `event: str`, `actor_handle: str`, `payload: JSON`, `prev_hash: str`, `hash: str`.
- Produit : `record(event: str, actor: User | None, payload: dict) -> JournalEntry` ; `verify_chain() -> list[int]` (numéros des entrées invalides, vide si intact).
- Empreinte : `sha256` du JSON canonique (`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=False`) de `{seq, created_at ISO UTC, event, actor_handle, payload, prev_hash}`. Première entrée : `prev_hash = "0" * 64`. `record` verrouille la dernière entrée (`select_for_update`) pour garantir une suite sans trou.
- `payload` ne contient jamais de courriel.

- [ ] **Étape 1 : tests**

```python
def test_chain_links(): e1 = record("x", None, {}); e2 = record("y", None, {}); assert e2.prev_hash == e1.hash
def test_entry_is_immutable(): e = record("x", None, {}); e.event = "z"; with pytest.raises(ImmutableError): e.save()
def test_queryset_delete_refused(): with pytest.raises(ImmutableError): JournalEntry.objects.all().delete()
def test_tampering_detected():
    record("a", None, {"n": 1}); record("b", None, {"n": 2})
    JournalEntry.objects.filter(seq=1)._raw_update(payload={"n": 9})  # contournement SQL simulé
    assert verify_chain() == [1, 2]
```

(`_raw_update` : petite aide de test qui exécute un `UPDATE` SQL direct, pour simuler un accès à la base.)

- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(journal): hash-chained append-only journal`.

### Tâche 5 : texte de la déclaration et lecture publique

**Fichiers :** `platform/declaration/{models,services,views,urls,rendering}.py`, templates, `platform/declaration/tests/`.

**Interfaces :**
- Produit : `Article(key: SlugField unique, created_at)` ; `ArticleVersion(ImmutableModel)` : `article`, `number: int` (1, 2, 3... par article), `position: int`, `title: str`, `body: str` (Markdown, anglais), `is_deleted: bool`, `created_at`. Le lien vers l'amendement d'origine est porté par `Adoption` (tâche 8), pour éviter une dépendance circulaire. Contrainte unique `(article, number)`.
- Produit : `current_version(article) -> ArticleVersion` ; `current_text() -> list[ArticleVersion]` (versions courantes non supprimées, triées par `position`) ; `render_markdown(text: str) -> str` (assaini par `nh3`, liste blanche : paragraphes, emphase, listes, liens `http(s)` seulement).
- Produit : vues publiques `/` (texte courant), `/articles/<key>/` (article + historique), `/articles/<key>/diff/<a>/<b>/` (différence entre deux versions, `difflib`).
- La création de versions est faite par le comité (tâche 8) ; ici, une fabrique de test suffit.

- [ ] **Étape 1 : tests** : le texte courant suit les positions et masque les articles supprimés ; l'historique liste toutes les versions dans l'ordre ; `render_markdown("<script>alert(1)</script>**ok**")` ne contient pas `<script>` et contient `<strong>ok</strong>` ; un lien `javascript:` est retiré ; un visiteur anonyme obtient 200 sur les trois vues ; une version existante ne peut être modifiée (`ImmutableError`).
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(declaration): versioned articles and public reading`.

### Tâche 6 : amendements et soutiens

**Fichiers :** `platform/amendments/{models,services,views,urls}.py`, templates, `platform/amendments/tests/`.

**Interfaces :**
- Consomme : `can_write`, `can_vote_or_support` (tâche 2) ; `record` (tâche 4) ; `ArticleVersion`, `current_version` (tâche 5).
- Produit : `Amendment` : `kind: "founding" | "modify" | "create" | "delete" | "move"`, `target_version: FK(ArticleVersion, null)` (nul pour `create` et `founding`), `author`, `state: "open" | "under_review" | "adopted" | "rejected" | "withdrawn" | "needs_update"`, `created_at`.
- Produit : `AmendmentRevision(ImmutableModel)` : `amendment`, `number`, `proposed_title`, `proposed_body`, `proposed_position: int | None`, `rationale`, `created_at` ; plus `FoundingItem(amendment, key, position, title, body)` pour l'amendement fondateur (plusieurs articles d'un coup).
- Produit : `propose(author, kind, target_version, title, body, position, rationale) -> Amendment` ; `revise(amendment, author, **fields) -> AmendmentRevision` (crée toujours une nouvelle révision immuable, toutes visibles dans l'historique ; refusé si l'état n'est ni `open` ni `needs_update`) ; `withdraw(amendment, author)` ; `update_to_current(amendment, author, **fields)` (état `needs_update` vers `open`, `target_version` = version courante) ; `support(amendment, user) -> Support` (lève `PermissionDenied` si `not can_vote_or_support(user)` ou si l'auteur se soutient lui-même).
- `founding` : réservé au comité.
- Chaque service écrit une entrée de journal (`amendment.proposed`, `amendment.revised`, `amendment.withdrawn`, `amendment.updated`, `amendment.supported`).

- [ ] **Étape 1 : tests** : un membre propose un amendement `modify` sur la version courante ; un `modify` sur une version qui n'est plus courante est refusé (`ValidationError`) ; seul le comité propose `founding` ; deux révisions successives sont toutes deux visibles dans l'historique ; un amendement retiré ne peut plus être révisé ; un compte IA peut proposer mais `support` lève `PermissionDenied` ; une requête POST de soutien par un visiteur reçoit 403 et rien n'est écrit ; chaque action crée une entrée de journal.
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter services, formulaires et vues htmx. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(amendments): proposals, revisions and support`.

### Tâche 7 : arguments et reformulation obligatoire

**Fichiers :** `platform/debate/{models,services,views,urls}.py`, templates, `platform/debate/tests/`.

**Interfaces :**
- Consomme : `Amendment`, `AmendmentRevision` (tâche 6) ; `record` (tâche 4).
- Produit : `Argument` : `amendment`, `side: "pro" | "con"`, `author`, `contests: FK(ArgumentRevision, null)` ou `contests_rationale: FK(AmendmentRevision, null)` (au plus un des deux) ; `ArgumentRevision(ImmutableModel)` : `argument`, `number`, `body`, `created_at`.
- Produit : `Reformulation` : `contester`, `target_argument_revision` ou `target_rationale_revision`, `body`, `state: "pending" | "accepted" | "refused" | "escalated" | "upheld" | "overruled"`, `created_at`, `decided_at`.
- Produit : `reformulate(contester, target, body) -> Reformulation` ; `decide_reformulation(reformulation, decider, accept: bool)` (le décideur est l'auteur de la cible, ou son `responsible` si l'auteur est une IA ; sinon `PermissionDenied`) ; `can_contest(contester, target) -> bool` (vrai si une reformulation du même contester sur cette révision précise est `accepted` ou `upheld`) ; `post_argument(author, amendment, side, body, contests=None) -> Argument` (lève `PermissionDenied` si `contests` est donné et `not can_contest`) ; `needs_escalation(contester, target, now: datetime) -> bool` (vrai si une reformulation `pending` a au moins `timedelta(days=7)`, ou si ce contester a 3 reformulations `refused` sur cette cible) ; `escalate_due(now) -> list[Reformulation]` (passe les cas dus en `escalated`, lancé par la commande `manage.py escalate_reformulations`, planifiée chaque heure au déploiement).
- Chaque service écrit au journal (`debate.argued`, `debate.reformulated`, `debate.reformulation_decided`, `debate.escalated`).
- Constantes dans `debate/rules.py` : `REFORMULATION_TIMEOUT = timedelta(days=7)`, `MAX_REFUSALS = 3`.

- [ ] **Étape 1 : tests**

```python
def test_contest_requires_accepted_reformulation(...): # PermissionDenied sans, succès après acceptation
def test_each_contester_reformulates_for_themselves(...):
def test_uncontesting_con_argument_needs_no_reformulation(...):
def test_rationale_can_be_contested_after_reformulation(...):
def test_ai_argument_reformulation_decided_by_responsible(...): # l'IA elle-même -> PermissionDenied
def test_timeout_boundary(...):
    # créée à t0 ; needs_escalation(t0 + 7j - 1s) is False ; needs_escalation(t0 + 7j) is True
def test_three_refusals_escalate(...):
def test_acceptance_is_bound_to_revision(...): # nouvelle révision de l'argument -> can_contest redevient False
```

- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter (horloge passée en paramètre, aucune lecture directe de `now()` dans les règles). **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(debate): arguments with mandatory reformulation`.

### Tâche 8 : comité, décisions motivées, adoption

**Fichiers :** `platform/committee/{models,services,views,urls}.py`, templates, `platform/committee/tests/`.

**Interfaces :**
- Consomme : tâches 2, 4, 5, 6, 7 ; `export_after_adoption` (tâche 9) appelé via `transaction.on_commit`.
- Produit : `Review(amendment, opened_by, opened_at, closed_at)` ; `CommitteeVote(review, member, approve: bool)` (unique par membre) ; `MotivatedResponse(ImmutableModel)` : `review`, `decision: "adopted" | "rejected"`, `motivation`, `signatories: M2M(User)`, `created_at` ; `Adoption(ImmutableModel)` : `amendment`, `version: FK(ArticleVersion)`, `response: FK(MotivatedResponse)` (une ligne par version créée) ; `adoption_for(version) -> Adoption | None`, utilisé par l'historique d'article pour lier chaque version à son amendement et à sa réponse motivée ; `Arbitration(ImmutableModel)` : `reformulation`, `decision: "upheld" | "overruled"`, `motivation`, `signatories`.
- Produit : `open_review(amendment, member) -> Review` ; `cast_vote(review, member, approve)` (refusé si `member` est l'auteur de l'amendement ou n'est pas du comité) ; `close_review(review, member, motivation) -> MotivatedResponse` (lève `QuorumNotReached` si moins de 3 votes ; adopté si `approve` strictement majoritaire, sinon rejeté ; signataires = votants) ; `arbitrate(reformulation, members_votes, motivation) -> Arbitration` (mêmes règles de quorum et de majorité).
- Adoption, dans une seule transaction avec verrou sur l'article (`select_for_update`) : refuser si `target_version` n'est plus courante (l'amendement passe `needs_update`, `close_review` lève `StaleAmendment`) ; sinon créer la nouvelle `ArticleVersion` (ou les articles de l'amendement fondateur), passer les autres amendements ouverts sur l'ancienne version en `needs_update`, écrire `committee.adopted` au journal.

- [ ] **Étape 1 : tests** : quorum (2 votes : `QuorumNotReached`) ; égalité 2 contre 2 : rejet ; l'auteur ne peut pas voter ; un membre non-comité ne peut pas voter (POST 403) ; adoption crée la version suivante et la lie à l'amendement et à la réponse ; les autres amendements ouverts sur l'ancienne version passent `needs_update` ; **deux adoptions sur la même version** : la seconde lève `StaleAmendment` et la version courante est celle de la première ; l'amendement fondateur crée tous ses articles ; arbitrage `upheld` rend `can_contest` vrai ; la réponse motivée est publique pour un visiteur ; l'historique public de l'article lie chaque version adoptée à son amendement et à sa réponse motivée (modifier le gabarit d'historique de la tâche 5).
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(committee): reviews, quorum votes and adoption`.

### Tâche 9 : archive Git publique et contrôle de concordance

**Fichiers :** `platform/archive/{services,management/commands/export_archive.py,management/commands/check_archive.py}`, `platform/archive/tests/`.

**Interfaces :**
- Consomme : `current_text` (tâche 5), `JournalEntry` et `verify_chain` (tâche 4), `MotivatedResponse` (tâche 8).
- Produit : `export(repo_path: Path) -> str | None` : écrit `articles/<position 2 chiffres>-<key>.md` (titre en en-tête, corps), `journal/hashes.txt` (une ligne `seq hash` par entrée), `LICENSE` (CC BY-SA 4.0) ; commit seulement si quelque chose a changé ; message : `Adopt amendment #<id>: <titre>` suivi de la motivation et des `public_handle` des signataires ; renvoie l'identifiant du commit ou `None`. Auteur Git fixe : `Declaration Workshop <archive@invalid>`.
- Produit : `export_after_adoption(amendment_id: int)` (appelle `export` puis `git push` si `ARCHIVE_REMOTE` est réglé) ; `verify_archive(repo_path) -> list[str]` (écarts entre la base et l'archive : article manquant ou différent, empreinte de journal absente ou différente, plus le résultat de `verify_chain`).
- Utilise la commande `git` via `subprocess` (aucune dépendance supplémentaire).

- [ ] **Étape 1 : tests** (dépôt Git temporaire dans `tmp_path`) : l'export produit les fichiers attendus ; un second export sans changement renvoie `None` et ne crée pas de commit ; un export interrompu après écriture des fichiers puis relancé aboutit au même état et à un seul commit ; le message contient les `public_handle` et aucun `@` ; `verify_archive` est vide après export, et signale l'écart si un fichier d'article est modifié à la main ou si une entrée de journal est altérée en base.
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** succès.
- [ ] **Étape 5 :** commit `feat(archive): public git export and consistency check`.

### Tâche 10 : comptes IA, transcriptions et parcours complet

**Fichiers :** `platform/accounts/models.py` (modèle `Transcript`), `platform/debate/services.py` et `platform/amendments/services.py` (contrôle), templates, `platform/tests/test_end_to_end.py`.

**Interfaces :**
- Produit : `Transcript(ImmutableModel)` : `ai_account`, `uploaded_by` (le `responsible`), `content: str`, `created_at` ; toute contribution d'un compte IA exige `transcript: FK(Transcript)` ; les gabarits affichent le badge « IA », `ai_system`, `ai_version`, la date et le lien vers la transcription.
- Consomme : tout ce qui précède.

- [ ] **Étape 1 : tests** : une contribution IA sans transcription est refusée ; le badge et le lien apparaissent sur la page publique ; **parcours complet** : le comité invite trois membres, adopte l'amendement fondateur, un membre propose un amendement, un autre reformule puis conteste, l'auteur accepte la reformulation, le comité vote à trois et adopte, l'archive est exportée, `verify_archive` est vide, `verify_chain` est vide, la page publique montre la nouvelle version.
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** `uv run python tools/check.py` passe.
- [ ] **Étape 5 :** commit `feat: AI transcripts and end-to-end workflow`.

### Tâche 11 : masquage motivé et anonymisation

**Fichiers :** `platform/moderation/{models,services,views}.py`, templates, `platform/moderation/tests/`.

**Interfaces :**
- Produit : `Masking(ImmutableModel)` : `content_type`, `object_id`, `reason` (publique), `decided_by: M2M(User)`, `created_at` ; `mask(obj, members, reason) -> Masking` (comité, mêmes règles de quorum et de majorité que `close_review`) ; `is_masked(obj) -> bool` ; les gabarits remplacent un contenu masqué par « Contenu masqué : <motif> ».
- Produit : `anonymize(user, requested_by)` : remplace `display_name` par « Anonymous contributor », `public_handle` par `anon-<8 caractères aléatoires>` ; le courriel est effacé ; les contenus restent. Le journal enregistre `account.anonymized` sans l'ancien nom.
- L'export suivant de l'archive omet un contenu masqué et y écrit la mention ; l'historique Git déjà publié n'est pas réécrit.

- [ ] **Étape 1 : tests** : un contenu masqué n'apparaît plus sur la page publique mais sa mention et son motif oui ; il disparaît de l'export suivant ; après anonymisation, l'ancien nom n'apparaît plus nulle part sur le site ni dans le journal postérieur ; `verify_chain` reste vide.
- [ ] **Étape 2 :** échec. **Étape 3 :** implémenter. **Étape 4 :** `tools/check.py` passe.
- [ ] **Étape 5 :** commit `feat(moderation): reasoned masking and anonymization`.

---

## Hors plan, à faire avant l'ouverture au noyau

- **Planche visuelle** de l'interface (rituel interface), puis application du style aux gabarits fonctionnels.
- Déploiement (choix du fondateur) : PostgreSQL, HTTPS, sauvegardes, planification horaire de `escalate_reformulations`, `ARCHIVE_REMOTE` vers le dépôt public `declaration-text`.
- Relecture juridique : RGPD, licence CC BY-SA des contributions.

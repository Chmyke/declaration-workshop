# Plan de construction, habillage

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**But :** donner à la plateforme l'allure « clair institutionnel » avec un mode sombre
automatique, douze langues, la carte des positions déclarées, et le « pourquoi » de chaque
changement à l'endroit où il apparaît.

**Architecture :** gabarits Django rendus côté serveur, habillés par trois fichiers statiques
(`tokens.css`, `site.css`, `site.js`) sans étape de construction ; htmx pour les actions qui
mettent à jour une partie de page. Les explications (« pourquoi », « ce qui a changé »,
« depuis ta dernière visite ») sont calculées par de petits modules purs à partir des modèles
et du journal existants.

**Pile :** Django 5.2, htmx 2 (déjà fourni), pytest + pytest-django, ruff ; outil
d'internationalisation en Python pur dans `tools/i18n.py`.

**Conception :** `docs/Conception de l'habillage.md`. Maquette de référence :
`../Planches/Plateforme 2/pistes/B-clair-institutionnel.html` et `../Planches/Plateforme 2/tokens.css`
(hors dépôt, dans le dossier du projet). Direction : `../Direction artistique.md`.

## Global Constraints

- Code, commentaires, noms : anglais. Documentation : français, sans tiret long (ni « — » ni « – » entre espaces).
- Couleurs, durées et courbes uniquement dans `platform/static/css/tokens.css`.
- Thème clair = valeurs du thème `institution` de la maquette ; thème sombre sous
  `@media (prefers-color-scheme: dark)`, ardoise et non noir, même teinte bleue éclaircie.
- Accent `#1f3a5f`, survol `#2a4b78` (clair). Contraste du texte ≥ 4,5 dans les deux thèmes.
- Cinq états sur tout élément interactif : repos, survol, pressé, focus visible, désactivé.
- Jamais `transition: all` ; n'animer que `transform`, `opacity` (et `filter`) ; sous
  `prefers-reduced-motion: reduce`, seulement des fondus d'opacité.
- Aucune ressource extérieure au chargement d'une page (pas de CDN, pas de police distante).
- Polices : `--font-ui: system-ui, "Segoe UI", Roboto, "Noto Sans", sans-serif` ;
  `--font-prose: Charter, "Bitstream Charter", Georgia, "Sitka Text", "Noto Serif", serif` ;
  `--font-mono: ui-monospace, "Cascadia Mono", Consolas, monospace`.
- Mise en page en propriétés CSS logiques (`margin-inline-start`, `inset-inline-end`…), jamais
  `left`/`right` pour le sens de lecture.
- Douze langues, dans cet ordre : `en, fr, es, ar, zh-hans, ru, pt, de, hi, ja, sw, eo`.
  Anglais par défaut. Arabe en `rtl`.
- Aucune règle de délibération ne change. Les 250 tests existants restent verts.
- Vérification unique : `uv run python tools/check.py`.
- Messages de commit en anglais, terminés par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Un compte anonymisé ne doit plus montrer de position sur la carte, ni son ancien nom dans un
   « pourquoi » (test en tâche 6).
2. Un article supprimé ou une version issue de l'amendement fondateur doit avoir un
   « pourquoi » lisible, pas une page d'erreur (test en tâche 8).
3. Une première visite (pas d'heure précédente) n'affiche aucune marque « nouveau » ; une
   deuxième requête dans la même session garde les marques (test en tâche 9).
4. Une page en arabe porte `dir="rtl"` et la carte garde « sceptique » au début de ligne
   (test en tâche 7).
5. Une traduction non officielle d'une ancienne version est signalée « dépassée » quand
   l'article a changé depuis (test en tâche 10).

---

### Task 1: Fondations visuelles et gabarit de base

**Files:**
- Create: `platform/static/css/tokens.css`, `platform/static/css/site.css`, `platform/static/js/site.js`
- Modify: `platform/templates/base.html`
- Test: `platform/core/tests/test_theme.py`

**Interfaces:**
- Produces: classes CSS de base utilisées par toutes les tâches suivantes : `.page`, `.page--detail`
  (colonne principale + colonne de statut `.aside`), `.card`, `.btn`, `.btn--primary`,
  `.badge`, `.badge--ok`, `.badge--contested`, `.badge--ai`, `.meta`, `.prose`, `.hash`
  (mono), `.diff-ins`, `.diff-del`. `site.js` expose `window.rom = { arrive(el), roll(el, to), flash(el) }`.
- Produces: blocs de gabarit `{% block title %}`, `{% block content %}`, `{% block aside %}`.

- [ ] **Step 1: Tests**

```python
def test_tokens_have_dark_theme():
    css = (STATIC / "css/tokens.css").read_text(encoding="utf-8")
    assert "@media (prefers-color-scheme: dark)" in css
    assert "--accent: #1f3a5f" in css

@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_contrast_at_least_4_5(theme):
    tokens = parse_tokens(STATIC / "css/tokens.css", theme)  # helper in the test module
    for fg, bg in [("--txt", "--bg"), ("--dim", "--bg"), ("--txt", "--card"),
                   ("--accent", "--bg"), ("--accent-ink", "--accent")]:
        assert contrast(tokens[fg], tokens[bg]) >= 4.5, (theme, fg, bg)

def test_base_page_links_static_and_names_project(client):
    page = client.get("/").content.decode()
    assert "css/tokens.css" in page and "css/site.css" in page and "js/site.js" in page
    assert "Rights of Minds" in page and "Before We Know" in page
    assert 'dir="ltr"' in page
    assert "https://" not in page.split("<body")[0].replace("https://www.gnu.org", "")  # no remote asset in <head>
```

- [ ] **Step 2: Lancer, constater l'échec** : `uv run pytest platform/core/tests/test_theme.py -v`
- [ ] **Step 3: Implémenter.** `tokens.css` : thème clair repris du thème `institution` de la
  maquette (mêmes noms de variables), thème sombre conçu ici (contraste vérifié par le test),
  durées `--dur-micro: 120ms`, `--dur-arrive: 420ms`, courbe `--ease-out`. `base.html` : en-tête
  de la maquette B (nom, devise, navigation Declaration · Amendments · Journal · Committee ;
  « What changed » s'ajoute en tâche 9, sélecteur de langue, connexion), `<html lang dir>` (`dir` vient de
  `get_language_info(LANGUAGE_CODE).bidi`), pied de page des licences. Titre du site :
  « Rights of Minds » (non traduit).
- [ ] **Step 4: Tests verts**, puis `uv run python tools/check.py`
- [ ] **Step 5: Commit** `feat(ui): theme tokens with automatic dark mode and base layout`

### Task 2: Détecteur d'interface dans la vérification unique

**Files:**
- Create: `tools/check-interface.ps1` (copie de `C:/Users/micka/Desktop/Méthode/modeles/interface/check-interface.ps1`)
- Modify: `tools/check.py`, `.github/workflows/*.yml` si PowerShell n'y est pas déjà disponible
- Test: `tools/tests/test_check.py` (créer si absent)

- [ ] **Step 1: Test**

```python
def test_check_runs_interface_detector():
    joined = [" ".join(c) for c in check.steps()]
    assert any("check-interface.ps1" in c and "-TokensName tokens.css" in c and "-Mode strict" in c
               for c in joined)
```

- [ ] **Step 2: Échec constaté.**
- [ ] **Step 3:** ajouter l'étape : `pwsh` si trouvé (`shutil.which`), sinon `powershell`,
  avec `-NoProfile -ExecutionPolicy Bypass -File tools/check-interface.ps1 -Root platform/static
  -TokensName tokens.css -Mode strict`, plus `-Root platform` pour les gabarits si le détecteur
  lit le HTML (lire son en-tête). Sans aucun PowerShell, l'étape échoue avec un message clair
  (un contrôle absent n'est pas un succès).
- [ ] **Step 4:** `uv run python tools/check.py` vert, y compris le détecteur sur la tâche 1.
- [ ] **Step 5: Commit** `chore(check): run the interface detector`

### Task 3: Douze langues et outil de traduction sans gettext

**Files:**
- Create: `platform/workshop/languages.py`, `tools/i18n.py`, `platform/locale/<code>/LC_MESSAGES/django.po` et `.mo` (12 langues, `en` comprise)
- Modify: `platform/workshop/settings.py`, `tools/check.py`
- Test: `tools/tests/test_i18n.py`, `platform/core/tests/test_languages.py`

**Interfaces:**
- Produces: `workshop.languages.LANGUAGES: list[Language]` avec
  `@dataclass(frozen=True) class Language: code: str; native_name: str; rtl: bool; reviewed: bool`.
  `settings.LANGUAGES = [(l.code, l.native_name) for l in LANGUAGES]`.
- Produces: `tools/i18n.py` : `extract(root: Path) -> set[str]` (msgids de `{% trans "…" %}`,
  `{% blocktrans … %}…{% endblocktrans %}` et `_(…)`, `gettext(…)`, `gettext_lazy(…)` en Python),
  `read_po(path) -> dict[str, str]`, `write_mo(catalog: dict[str, str], path)`,
  `missing(root, locale_dir) -> dict[str, set[str]]`. Ligne de commande :
  `python tools/i18n.py extract|compile|check`.
- Produces: gabarit `{% if not current_language_reviewed %}` bannière « Machine translation, to be reviewed » (contexte fourni par un processeur de contexte `workshop.context.language`).

- [ ] **Step 1: Tests**

```python
def test_twelve_languages_in_order():
    assert [l.code for l in LANGUAGES] == ["en","fr","es","ar","zh-hans","ru","pt","de","hi","ja","sw","eo"]
    assert [l.code for l in LANGUAGES if l.rtl] == ["ar"]

def test_no_missing_translation():
    assert i18n.missing(PLATFORM, LOCALE) == {code: set() for code in CODES if code != "en"}

def test_mo_files_match_po(tmp_path):
    for code in CODES:
        po = LOCALE / code / "LC_MESSAGES/django.po"
        i18n.write_mo(i18n.read_po(po), tmp_path / "x.mo")
        assert (tmp_path / "x.mo").read_bytes() == po.with_suffix(".mo").read_bytes()

def test_arabic_page_is_rtl(client):
    page = client.get("/", HTTP_ACCEPT_LANGUAGE="ar").content.decode()
    assert 'dir="rtl"' in page and 'lang="ar"' in page

def test_unreviewed_language_shows_banner(client):
    assert "Machine translation" not in client.get("/", HTTP_ACCEPT_LANGUAGE="en").content.decode()
    # translated banner text in Spanish, reviewed=False
    assert 'class="banner banner--machine"' in client.get("/", HTTP_ACCEPT_LANGUAGE="es").content.decode()
```

- [ ] **Step 2: Échec constaté.**
- [ ] **Step 3:** `write_mo` produit le format GNU `.mo` standard (en-tête, tables triées) ;
  `.mo` commités. Traductions de toutes les chaînes existantes rédigées par l'IA dans les onze
  langues ; `reviewed=True` pour `en` seulement (le français relu par Mickaël pourra passer à
  `True` plus tard). `check.py` ajoute `python tools/i18n.py check` (échoue si chaîne manquante
  ou `.mo` périmé). Le sélecteur de langue affiche `native_name`.
- [ ] **Step 4:** tests verts, `tools/check.py` vert.
- [ ] **Step 5: Commit** `feat(i18n): twelve languages with a gettext-free toolchain`

> À chaque tâche suivante, toute chaîne d'interface ajoutée est traduite dans les douze
> langues dans la même tâche ; `tools/i18n.py check` le garantit.

### Task 4: Pages de lecture (texte, article, différences, journal)

**Files:**
- Modify: `platform/declaration/templates/declaration/{text,article,diff}.html`,
  `platform/moderation/templates/moderation/journal.html`, `platform/static/css/site.css`
- Test: `platform/declaration/tests/test_pages_ui.py`

- [ ] **Step 1: Tests** : la page du texte liste les articles en `.card` avec leur numéro de
  version ; la page d'article a `.page--detail`, un bloc `.aside` (statut, version, lien
  journal) et l'historique en liste ; la page de différences marque `<ins class="diff-ins">`
  et `<del class="diff-del">` mot à mot (et non plus un diff unifié brut) ; le journal affiche
  chaque entrée avec `.hash` (8 premiers caractères) et le lien de vérification de la chaîne.
- [ ] **Step 2: Échec constaté.**
- [ ] **Step 3:** `declaration.services.word_diff(a: str, b: str) -> list[tuple[str, str]]`
  (`"eq" | "ins" | "del"`, segments de mots, `difflib.SequenceMatcher` sur des jetons mot +
  espace) remplace l'affichage de `diff_versions` dans le gabarit (garder `diff_versions` pour
  l'archive).
- [ ] **Step 4:** tests et `check.py` verts.
- [ ] **Step 5: Commit** `feat(ui): reading pages in the institutional style`

### Task 5: Amendements et débat

**Files:**
- Modify: `platform/amendments/templates/amendments/{list,detail,propose,revise}.html`,
  `platform/debate/templates/debate/{section,reformulations}.html`,
  `platform/accounts/templates/accounts/{ai_badge,acting_as_fields}.html`,
  `platform/amendments/views.py` (soutien en htmx), `platform/static/css/site.css`
- Test: `platform/amendments/tests/test_detail_ui.py`

**Interfaces:**
- Produces: fragment `amendments/_support.html` (bouton + compteur `data-count`), renvoyé par
  la vue de soutien quand `request.htmx` (en-tête `HX-Request`), sinon redirection inchangée.

- [ ] **Step 1: Tests**

```python
def test_contested_rationale_shows_revision_number_not_pk(client, debate_with_two_amendments):
    page = client.get(f"/amendments/{second.pk}/").content.decode()
    assert "rationale revision 1" in page            # number of the revision
    assert f"rationale revision {rev.pk}" not in page  # never its database id

def test_support_via_htmx_returns_fragment(client, member, amendment):
    response = client.post(f"/amendments/{amendment.pk}/support/", HTTP_HX_REQUEST="true")
    assert response.status_code == 200 and 'data-count="1"' in response.content.decode()

def test_detail_has_diff_status_aside_and_ai_badge(client, amendment_with_ai_argument): ...
```

- [ ] **Step 2–4:** échec, implémentation (gabarits selon la maquette B : texte actuel et
  proposé côte à côte avec différences, motivation, reformulations en `.card` avec badge
  « accepted », arguments pour et contre, voix de l'IA en `.badge--ai` avec responsable et lien
  de transcription, colonne de statut, actions), tests et `check.py` verts. Corriger le défaut :
  afficher `contests_rationale.number` et `contests.number` au lieu des identifiants.
- [ ] **Step 5: Commit** `feat(ui): amendment and debate pages; fix revision numbers`

### Task 6: Position déclarée

**Files:**
- Modify: `platform/accounts/models.py` (+ migration), `platform/accounts/services.py`,
  `platform/accounts/forms.py`, `platform/accounts/views.py`, `platform/accounts/urls.py`,
  `platform/moderation/services.py` (anonymisation)
- Create: `platform/accounts/templates/accounts/profile.html`
- Test: `platform/accounts/tests/test_stance.py`

**Interfaces:**
- Produces: `User.stance = models.SmallIntegerField(null=True, blank=True, choices=STANCES)`
  avec `STANCES = [(-2, _("Sceptical")), (-1, _("Rather sceptical")), (0, _("In between")),
  (1, _("Rather precautionary")), (2, _("Precautionary"))]` dans `accounts/rules.py`.
- Produces: `accounts.services.set_stance(user: User, stance: int | None) -> User` : refuse un
  compte d'IA (`ValidationError`), refuse une valeur hors de `STANCES`, journalise
  `account.stance_changed` avec `{"user": pk, "old": old, "new": new}` seulement si la valeur
  change.
- Produces: page `/account/` (nom `profile`), formulaire de position avec choix « not declared ».
  Champ facultatif ajouté à `AcceptInvitationForm`.

- [ ] **Step 1: Tests** : valeurs acceptées et refusées ; IA refusée ; journal écrit une seule
  fois par changement réel ; retrait (`None`) journalisé ; `anonymize()` remet `stance` à
  `None` (Review Focus 1) ; la page de profil exige la connexion.
- [ ] **Step 2–4:** échec, implémentation, verts.
- [ ] **Step 5: Commit** `feat(accounts): optional public declared stance`

### Task 7: Carte des positions

**Files:**
- Create: `platform/debate/positions.py`, `platform/debate/templates/debate/position_map.html`
- Modify: `platform/amendments/views.py` (contexte), `amendments/detail.html`, `site.css`
- Test: `platform/debate/tests/test_positions.py`

**Interfaces:**
- Consumes: `User.stance` (tâche 6).
- Produces:

```python
@dataclass(frozen=True)
class Placed:
    handle: str; display_name: str; role: str  # "author" | "supporter" | "contributor"
@dataclass(frozen=True)
class PositionMap:
    columns: dict[int, list[Placed]]   # keys -2..2, always all five
    undeclared: list[Placed]           # humans without stance
    ai: list[Placed]                   # AI accounts, never on the axis
    bridges: list[tuple[int, int]]     # (contester stance, author stance) of accepted reformulations, both declared
def build_map(amendment: Amendment, max_names: int = 4) -> PositionMap
```

  Participants : auteur, soutiens, auteurs d'arguments et de reformulations ; une personne
  n'apparaît qu'une fois (rôle le plus fort : author > supporter > contributor). Noms affichés
  via `moderation.services.displayed_handle`. Le gabarit rend un SVG côté serveur ;
  au-delà de `max_names` par cran, « +N » et la liste complète sous la carte.

- [ ] **Step 1: Tests** : regroupement par cran, unicité, IA à part, non déclarés à part, arc
  seulement pour une reformulation acceptée entre deux positions déclarées, « +N » au-delà de
  quatre, compte anonymisé absent de l'axe ; page en arabe : premier libellé de l'axe =
  traduction de « Sceptical » dans l'ordre du document, l'inversion visuelle étant laissée à
  `dir="rtl"` (Review Focus 4).
- [ ] **Step 2–4:** échec, implémentation, verts.
- [ ] **Step 5: Commit** `feat(debate): position map on the amendment page`

### Task 8: Le pourquoi de chaque changement

**Files:**
- Create: `platform/declaration/why.py`, `platform/amendments/why.py`,
  `platform/journal/narrate.py`, gabarits `declaration/_why.html`, `amendments/_state_why.html`
- Modify: `declaration/article.html`, `amendments/detail.html`, `amendments/list.html`
- Test: `platform/declaration/tests/test_why.py`, `platform/journal/tests/test_narrate.py`

**Interfaces:**

```python
# declaration/why.py
@dataclass(frozen=True)
class Vote: handle: str; approve: bool
@dataclass(frozen=True)
class VersionWhy:
    amendment_id: int | None; author: str | None; rationale: str
    decision: str | None; motivation: str | None
    votes: list[Vote]; recused: list[str]; review_id: int | None
    journal_seqs: list[int]
def explain_version(version: ArticleVersion) -> VersionWhy

# amendments/why.py
def explain_state(amendment: Amendment) -> str | None  # translated plain sentence for
    # rejected, withdrawn, needs_update, masked; None for open/under_review/adopted

# journal/narrate.py
SENTENCES: dict[str, str]   # event name -> translatable sentence with {placeholders}
def sentence(entry: JournalEntry, handles: dict[str, str]) -> str
```

- [ ] **Step 1: Tests** : une version adoptée montre auteur, motivation de l'amendement,
  décision, motivation du comité, votes nominatifs, récusés ; la version 1 issue de
  l'amendement fondateur a un pourquoi ; un article supprimé aussi (Review Focus 2) ; chaque
  état non ouvert d'un amendement a sa phrase (le masqué reprend `masked_notice`) ; **chaque
  événement produit par le parcours complet de `tests/test_end_to_end.py` plus un masquage, un
  retrait, une escalade et une anonymisation a une phrase propre dans `SENTENCES`** (aucun
  repli générique) ; un nom anonymisé n'apparaît pas (Review Focus 1).
- [ ] **Step 2–4:** échec, implémentation, verts. Les textes libres gardent leur langue ; si la
  langue de l'interface n'est pas l'anglais, une mention « in the original language » les
  accompagne.
- [ ] **Step 5: Commit** `feat(transparency): every change shows its why`

### Task 9: « Ce qui a changé » et « depuis ta dernière visite »

**Files:**
- Create: `platform/journal/views.py` (ou dans `moderation/views.py` si le journal y vit déjà :
  suivre l'existant), `journal/templates/journal/changes.html`, `platform/accounts/middleware.py`
- Modify: `User` (+ `last_seen_at = DateTimeField(null=True, blank=True)`, migration),
  `settings.MIDDLEWARE` (après l'authentification), `declaration/text.html`, `site.js`
- Test: `platform/journal/tests/test_changes.py`, `platform/accounts/tests/test_last_visit.py`

**Interfaces:**
- Produces: URL `/changes/` (nom `changes`), du plus récent au plus ancien, paginée, chaque
  ligne = `narrate.sentence` + lien vers l'objet + lien vers l'entrée du journal.
- Produces: `LastVisitMiddleware` : si la session n'a pas `previous_visit`, y mettre
  `user.last_seen_at` (ou `None`) en ISO, puis `last_seen_at = now`. Processeur de contexte
  `previous_visit` (datetime ou `None`). Accueil connecté : bloc « Since your last visit »
  (entrées postérieures) ; éléments plus récents marqués `data-new` et `.is-new`.

- [ ] **Step 1: Tests** : ordre et pagination de `/changes/` ; première visite : aucun
  `data-new` ; deuxième requête de la même session : la référence ne bouge pas ; nouvelle
  session : la référence devient la visite précédente (Review Focus 3) ; anonyme : pas de bloc.
- [ ] **Step 2–4:** échec, implémentation, verts.
- [ ] **Step 5: Commit** `feat(transparency): what changed, and since your last visit`

### Task 10: Traductions non officielles du texte

**Files:**
- Create: modèle `declaration.ArticleTranslation` (+ migration), commande
  `platform/declaration/management/commands/import_translations.py`,
  gabarit partiel `declaration/_translation_notice.html`
- Modify: `declaration/views.py`, `declaration/{text,article}.html`
- Test: `platform/declaration/tests/test_translations.py`

**Interfaces:**
- Produces: `ArticleTranslation(ImmutableModel)` : `version FK ArticleVersion`, `language
  CharField(choices=settings.LANGUAGES)`, `title`, `body`, `reviewed BooleanField(default=False)`,
  `created_at` ; unicité `(version, language, reviewed)`.
- Produces: `import_translations <dir>` lit `<dir>/<code>/<article-key>.v<number>.md` (titre en
  première ligne `# …`), crée les traductions manquantes, journalise
  `declaration.translation_imported` ; idempotente.
- Produces: affichage dans la langue de l'interface si une traduction existe : bannière
  « Unofficial translation » + lien vers l'anglais qui fait foi ; « outdated » si la traduction
  porte sur une version antérieure (Review Focus 5) ; sinon le texte anglais.

- [ ] **Step 1–5:** tests (import idempotent, bannière, lien, dépassée, anglais par défaut),
  implémentation, verts, commit `feat(declaration): unofficial translations of the text`

### Task 11: Comité, comptes et modération

**Files:**
- Modify: `committee/templates/committee/*.html`, `accounts/templates/accounts/{accept,login,transcript_detail,transcript_new}.html`, `moderation/templates/moderation/anonymize.html`, `site.css`
- Test: `platform/committee/tests/test_pages_ui.py`

- [ ] **Step 1–5:** tests de structure (`.page`, formulaires avec étiquettes associées, boutons
  `.btn`, colonne de statut sur la revue avec votes et récusés), habillage selon la maquette,
  verts, commit `feat(ui): committee, account and moderation pages`

### Task 12: Animations et vérification à l'image

**Files:**
- Modify: `platform/static/js/site.js`, `platform/static/css/site.css`, gabarits concernés (attributs `data-arrive`)
- Create: `tools/demo_seed.py` (données de démonstration, reprises du script de démo de la session)
- Modify: `../Direction artistique.md` (hors dépôt) après rendu

- [ ] **Step 1:** animations, chacune liée à un événement réel : arrivée d'une contribution
  (`data-arrive`, fondu et léger glissement en `transform`), reformulation acceptée (`rom.flash`),
  soutien ajouté (`rom.roll` sur le compteur après la réponse htmx), version remplacée (les
  `.diff-ins` apparaissent en cascade), nouveautés depuis la dernière visite (`.is-new` à la
  première peinture). Mouvement réduit : fondus seulement.
- [ ] **Step 2:** `tools/check.py` vert (détecteur compris).
- [ ] **Step 3:** base de démonstration (`tools/demo_seed.py`), serveur local, captures avec
  `node C:/Users/micka/Desktop/Méthode/modeles/interface/capture.mjs <url> <dossier>/normal
  --frames 50 --every 160` en clair, en sombre (émulation `prefers-color-scheme`) et
  `--reduced` ; jugement par un relecteur neuf selon le skill `interface` (deux tours au plus).
- [ ] **Step 4:** mettre à jour `Direction artistique.md` d'après le rendu.
- [ ] **Step 5: Commit** `feat(ui): meaningful animations; demo seed`

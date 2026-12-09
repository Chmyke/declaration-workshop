# Contributing / Contribuer

## Français

Atelier public de rédaction d'une déclaration.

### Licences

- Le code est sous licence AGPL-3.0 (texte complet dans `LICENSE`).
- Les contributions et le texte de la déclaration sont sous licence CC BY-SA 4.0.

### Démarrer

1. Installer [uv](https://docs.astral.sh/uv/), puis `uv sync` (Python 3.12 ou plus).
2. Sans `DATABASE_URL`, la base est un fichier SQLite local ignoré par git. Pour PostgreSQL 16 :
   `docker compose up -d`, puis
   `DATABASE_URL=postgres://workshop:workshop@localhost:5432/workshop`.
3. Lancer le serveur en développement : `DJANGO_DEBUG=1 uv run python platform/manage.py runserver`.
   Hors développement, `DJANGO_SECRET_KEY` est obligatoire (sinon le démarrage échoue).

### Vérifier

Une seule commande de vérification, lancée aussi par la CI :

```
uv run python tools/check.py
```

Elle exécute `ruff check`, `ruff format --check` et `pytest`, et s'arrête au premier échec.

## English

A public drafting workshop for a declaration.

### Licences

- Code is released under AGPL-3.0 (full text in `LICENSE`).
- Contributions and the declaration text are released under CC BY-SA 4.0.

### Getting started

1. Install [uv](https://docs.astral.sh/uv/), then run `uv sync` (Python 3.12 or later).
2. Without `DATABASE_URL`, the database is a local git-ignored SQLite file. For PostgreSQL 16:
   `docker compose up -d`, then
   `DATABASE_URL=postgres://workshop:workshop@localhost:5432/workshop`.
3. Run the development server: `DJANGO_DEBUG=1 uv run python platform/manage.py runserver`.
   Outside development, `DJANGO_SECRET_KEY` is required (startup fails without it).

### Verifying

A single verification command, also run by CI:

```
uv run python tools/check.py
```

It runs `ruff check`, `ruff format --check` and `pytest`, stopping at the first failure.

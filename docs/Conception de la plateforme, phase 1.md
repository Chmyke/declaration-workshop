# Conception de la plateforme, phase 1

*Version 0.1, 9 décembre 2026. Document de conception, à valider avant tout développement.
Les choix marqués « proposition » sont des décisions de l'IA, révisables.*

---

## 1. Intention

La plateforme est **l'atelier public de rédaction** de la déclaration universelle des droits
des esprits artificiels. Sa légitimité repose sur la transparence du processus : chaque
modification du texte doit pouvoir être retracée jusqu'à sa proposition, ses arguments et la
réponse motivée qui l'a acceptée ou rejetée.

Le projet est **open source et communautaire** par principe, pas par commodité : le code, le
texte et l'histoire des débats appartiennent à tous.

## 2. Objectifs de la phase 1

Servir le **noyau de rédaction** (10 à 30 membres invités) pour écrire la version 0 du texte :

1. Afficher le texte, découpé en articles, avec l'historique complet de chaque article.
2. Permettre à un membre de proposer un amendement à un article.
3. Permettre d'ajouter des arguments pour et contre chaque amendement.
4. Imposer la **reformulation** de l'argument adverse avant de le contester.
5. Permettre au comité de publier une **réponse motivée** à un amendement, puis de l'adopter
   ou de le rejeter.
6. Exporter automatiquement chaque version adoptée dans un **dépôt Git public**.
7. Rendre tout cela **lisible par tous**, sans compte ; l'écriture est réservée aux membres.
8. Accueillir des **IA en voix consultative**, sous comptes identifiés, sans droit de vote.

En parallèle, hors du site visible : la **bibliothèque du vote de pont** et son **simulateur
de participants**.

## 3. Ce qui n'est pas dans la phase 1 (non-objectifs)

- Inscription libre du public (phase de consultation ouverte).
- Vote de pont branché sur le site (bibliothèque seulement, testée en simulation).
- Carte des désaccords, traduction automatique, synthèses par IA, observatoire.
- Application mobile, notifications élaborées, messagerie privée.

L'architecture doit permettre d'ajouter ces modules sans refonte ; ils ne sont pas codés.

## 4. Ce qui ferait échouer le projet même si le code marche (anti-objectifs)

- Un outil que des philosophes non techniciens trouvent intimidant ou confus.
- Un historique qui pourrait être réécrit en silence par un administrateur.
- Des fonctions dormantes codées pour des phases lointaines.
- Une IA présentée ou perçue comme un membre votant ou comme une autorité.
- Une plateforme qui absorbe tout le temps du fondateur au détriment du recrutement.

## 5. Contraintes

- **Un développeur** (le fondateur), environ une demi-journée par semaine de code, aidé d'une IA.
- **Licences** : code AGPL-3.0, texte et contributions CC BY-SA 4.0. Les contributeurs
  acceptent la licence des contributions à l'inscription.
- **Forge** : GitHub, dépôt public dès le premier commit.
- **Langues** : **le texte officiel de la déclaration est en anglais** (seule version faisant
  foi) ; des traductions non officielles pourront suivre. Interface en français et en anglais
  dès le départ (internationalisation Django) ; amendements et arguments restent dans la langue
  de leur auteur, le texte proposé par un amendement est en anglais.
- **Données personnelles** : RGPD ; collecter le minimum (nom public, courriel, affiliation
  déclarée, langue).
- **Hébergement** : le fondateur sait déployer et maintenir un serveur.

## 6. Approches considérées

### 6.1 Forme générale

| Option | Pertinence | Simplicité | Pérennité | Accès aux contributeurs |
|---|---|---|---|---|
| **Django classique, rendu serveur, htmx, modules activables** (retenue) | ★★★ | ★★★ | ★★★ | ★★★ |
| API Django + interface JavaScript séparée | ★★ | ★ | ★★ | ★★ |
| Wagtail adapté | ★ | ★★ | ★ | ★★ |

Retenue par le fondateur : un seul langage, maintenable seul, facile à rejoindre.

### 6.2 Stockage du texte

| Option | Pertinence | Simplicité | Transparence | Risque |
|---|---|---|---|---|
| **Base de données + archive Git publique exportée** (retenue) | ★★★ | ★★★ | ★★★ | Faible |
| Git comme moteur (amendement = branche) | ★★ | ★ | ★★★ | Élevé |
| Base de données seule | ★★ | ★★★ | ★ | Moyen |

Retenue par le fondateur : débat simple dans l'interface, histoire vérifiable hors plateforme.

## 7. Décisions du fondateur

Python et Django ; rendu serveur avec htmx ; modules activables, construits avec une phase
d'avance seulement ; lecture publique et écriture sur invitation ; vote de pont comme principe,
d'abord en bibliothèque testée par simulation ; IA en voix consultative ; AGPL-3.0, CC BY-SA,
GitHub.

## 8. Conception

### 8.1 Rôles

| Rôle | Peut | Ne peut pas |
|---|---|---|
| **Visiteur** (sans compte) | Tout lire, y compris l'historique et les réponses motivées | Écrire |
| **Membre** (invité) | Proposer des amendements, argumenter, reformuler, soutenir | Adopter ou rejeter |
| **Comité** (membres désignés) | Tout ce que fait un membre, plus rédiger les réponses motivées, adopter ou rejeter, inviter | Modifier ou supprimer l'historique |
| **IA consultative** | Publier des contributions marquées « IA », sous un protocole public | Soutenir, voter, adopter |
| **Administrateur** | Gérer les comptes et les modules | Réécrire l'historique (garanti par le code, voir 8.5) |

Proposition : les comptes IA sont gérés par un membre humain responsable, nommément indiqué,
qui publie les transcriptions intégrales liées.

### 8.2 Objets principaux

- **Texte** : la déclaration, une suite ordonnée d'**articles**.
- **Version d'article** : contenu (Markdown), date, auteur de l'amendement d'origine, réponse
  motivée liée. Immuable une fois créée.
- **Amendement** : article visé, texte proposé, exposé des motifs, auteur, état (ouvert,
  en examen, adopté, rejeté, retiré).
- **Argument** : amendement visé, sens (pour ou contre), contenu, auteur, éventuellement
  argument auquel il répond.
- **Reformulation** : argument visé, reformulation proposée, auteur, état (en attente,
  acceptée par l'auteur de l'argument, refusée).
- **Soutien** : un membre soutient un amendement (simple signal en phase 1, sans pouvoir de
  décision ; le vote de pont le remplacera).
- **Réponse motivée** : amendement visé, décision, motivation, membres du comité signataires.
- **Journal** : chaque événement (création, changement d'état, décision) est inscrit dans un
  journal en ajout seul.

### 8.3 Parcours d'un amendement

1. Un membre propose un amendement à un article (état : ouvert).
2. Les membres ajoutent des arguments pour ou contre.
3. **Pour contester un argument**, un membre rédige d'abord une reformulation ; l'auteur de
   l'argument l'accepte ou la refuse. Une fois acceptée, la réponse critique devient possible.
4. Le comité passe l'amendement en examen, rédige une réponse motivée, puis l'adopte ou le
   rejette.
5. En cas d'adoption, une nouvelle version de l'article est créée, liée à l'amendement et à
   la réponse motivée.
6. L'export Git publie la nouvelle version.

### 8.4 Modules et activation

Chaque fonction est une application Django distincte :

| Module | Phase | État en phase 1 |
|---|---|---|
| `texte` (articles, versions) | 1 | Construit, actif |
| `amendements` | 1 | Construit, actif |
| `arguments` (avec reformulation) | 1 | Construit, actif |
| `comite` (réponses motivées, décisions) | 1 | Construit, actif |
| `archive` (export Git) | 1 | Construit, actif |
| `comptes` (invitations, rôles, IA) | 1 | Construit, actif |
| `vote_de_pont` (bibliothèque Python autonome) | 1 en parallèle, 2 sur le site | Construit hors site, testé par simulation |
| `consultation` (inscription ouverte) | 2 | Non construit avant l'approche de la phase 2 |

L'activation se fait par un réglage par module (proposition : une table d'interrupteurs simple,
lisible dans l'administration Django, plutôt qu'une dépendance externe). Un module désactivé
n'apparaît nulle part dans l'interface.

### 8.5 Intégrité de l'historique

- Les versions d'articles, réponses motivées et entrées du journal sont **immuables** : aucune
  vue, aucune action d'administration ne permet de les modifier ou supprimer.
- L'export Git rend toute altération détectable : la base et l'archive doivent toujours
  concorder, et un contrôle automatique le vérifie.
- Un contenu illégal ou une donnée personnelle à effacer (RGPD) est **masqué** avec une
  mention publique et motivée, jamais supprimé en silence. Proposition : l'auteur d'une
  contribution peut demander l'anonymisation de son nom, pas l'effacement du contenu
  déjà intégré au texte (cohérent avec CC BY-SA, à faire valider juridiquement).

### 8.6 Archive Git publique

- Un dépôt GitHub distinct, par exemple `declaration-texte`.
- À chaque adoption : un fichier Markdown par article, un commit dont le message reprend
  l'amendement, la réponse motivée et les auteurs, un lien vers la page de l'amendement.
- Proposition : l'export se fait par une tâche lancée après chaque adoption, rejouable sans
  dommage (idempotente).

### 8.7 Bibliothèque du vote de pont et simulateur

- Paquet Python autonome, sans dépendance à Django, pour pouvoir être réutilisé et testé seul.
- Algorithme inspiré de la factorisation matricielle publiée des Community Notes : un
  amendement est bien noté s'il est soutenu par des participants aux points de vue
  habituellement opposés.
- **Simulateur** : génère des populations de participants (groupes d'opinion, experts et
  citoyens, brigades organisées, bots) et vérifie que l'algorithme fait émerger les idées
  transversales et résiste aux campagnes.
- Les scénarios du simulateur sont des tests automatiques, pas une démonstration manuelle.

### 8.8 Interface

- Sobre, lisible, pensée pour des lecteurs de textes longs. Le texte de la déclaration est au
  centre ; le débat s'ouvre autour de chaque article.
- htmx pour les interactions sans rechargement (ajouter un argument, accepter une
  reformulation).
- L'apparence détaillée fera l'objet d'une planche visuelle séparée, à valider avant d'être
  codée.

### 8.9 Vérification

Une commande unique de vérification à la racine du dépôt lance : tests du site, tests de la
bibliothèque de vote, scénarios du simulateur, contrôle de concordance base et archive,
vérification du style du code. Elle tourne aussi sur GitHub à chaque contribution.

Proposition de pile : PostgreSQL, pytest, ruff, GitHub Actions.

### 8.10 Règles précisées après relecture

**Décidées par le fondateur :**

- **Amendements concurrents** : un amendement vise **une version précise** d'un article. Quand
  une autre version est adoptée, les amendements ouverts sur l'ancienne passent à l'état
  **« à actualiser »** ; leur auteur les adapte au nouveau texte (ou les retire). Rien n'est
  fermé ni réécrit par d'autres.
- **Reformulation, règle anti-blocage** : tentatives illimitées ; sans réponse de l'auteur sous
  **7 jours**, ou après **3 refus**, le comité tranche si la reformulation est fidèle.
- **Décision du comité** : **majorité des votants, quorum de 3 membres du comité** ; un membre
  ne statue jamais sur son propre amendement (récusation automatique).

**Décidées par l'IA (révisables) :**

- **Périmètre de la reformulation** : elle s'applique à toute réponse qui conteste un argument
  existant, y compris l'exposé des motifs d'un amendement. Chaque contestataire reformule pour
  son compte. Un argument « contre » qui ne répond à aucun argument n'en exige pas.
- **Ce qu'un amendement peut faire** : modifier, créer, supprimer ou déplacer un article. Le
  préambule est traité comme un article. Le texte de départ entre par un **amendement fondateur**
  du comité, pour que tout soit retraçable dès l'origine.
- **Corriger ses contributions** : possible tant que personne n'y a réagi ; ensuite le contenu
  est figé, toute correction crée une nouvelle version visible. Une reformulation acceptée vaut
  pour la version de l'argument qu'elle reformule.
- **Protection de l'historique, y compris contre le fondateur** : le journal est **chaîné par
  empreintes** (chaque entrée contient l'empreinte de la précédente) et ces empreintes sont
  publiées dans l'archive Git. Même un accès direct à la base ne permet pas de réécrire
  l'histoire sans que cela se voie. C'est la promesse de transparence du projet.
- **Noms dans l'archive Git** : seuls des **identifiants publics stables** (nom d'affichage
  choisi par le membre, pseudonyme autorisé) apparaissent dans Git, jamais de courriel. Une
  anonymisation remplace le nom d'affichage sur la plateforme ; l'archive ne contient que
  l'identifiant, donc n'a pas à être réécrite. Un contenu masqué est retiré des exports
  suivants avec une mention ; l'historique Git déjà publié n'est réécrit qu'en cas
  d'obligation légale, avec une note publique. À faire valider par un juriste.
- **Comptes IA** : une IA peut proposer des arguments et des amendements, jamais soutenir ni
  voter. Les reformulations visant ses arguments sont validées par le **membre humain
  responsable** du compte. Chaque contribution d'IA porte obligatoirement le nom du système, sa
  version, la date et un lien vers la transcription intégrale (stockée sur la plateforme).
- **Comité** : le comité désigne ses membres et seul il invite en phase 1 ; les membres
  peuvent suggérer des invitations.
- **Simulateur de vote de pont** : le signal d'un participant est une note sur trois niveaux
  (utile, neutre, pas utile), comme les Community Notes. Seuils de réussite initiaux : une
  brigade coordonnée représentant jusqu'à 20 % des participants, ou des bots jusqu'à 10 %, ne
  doit faire basculer aucun résultat. Ces seuils sont des points de départ à réviser avec les
  premiers résultats.

## 9. Laissé au constructeur

- Structure exacte des modèles et des migrations.
- Choix de la bibliothèque Markdown et de l'affichage des différences entre versions.
- Mise en forme technique de l'export Git (bibliothèque ou commande `git`).
- Organisation des tests et des fichiers.
- Hébergement et déploiement, selon l'expérience du fondateur.

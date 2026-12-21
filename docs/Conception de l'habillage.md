# Conception de l'habillage

> Conception à valider avant construction. Référence visuelle : `Direction artistique.md` (à la
> racine du dossier du projet, hors dépôt) et la maquette choisie,
> `Planches/Plateforme 2/pistes/B-clair-institutionnel.html` avec ses jetons `tokens.css`.

## Intention

La plateforme fonctionne mais s'affiche en HTML brut. Il faut lui donner l'allure choisie par
Mickaël, « neutre, corporate, élégant, consensuel, moins clivant », et surtout tenir sa règle :
**aucun changement sans son pourquoi**. « Le pire qui puisse se passer, c'est qu'il y a un
changement et que les gens ne comprennent pas pourquoi. » La transparence visée est de
communication : tout ce qui s'est passé doit être lisible, clairement et élégamment.

## Objectifs

1. **Habiller toutes les pages** (21 gabarits) selon la piste B : blanc et gris très clairs,
   texte ardoise, accent bleu marine `#1f3a5f`, colonne de statut à droite sur les pages de
   détail, filets de 1 px, petits rayons, prose à empattements, interface sans empattements.
2. **Mode sombre automatique.** Le thème suit le réglage de l'appareil
   (`prefers-color-scheme`) : clair ou sombre (déclinaison sombre de B, ardoise et non noir). Les
   deux thèmes vivent dans un seul fichier de jetons.
3. **La carte des positions** (geste signature) sur la page d'un amendement : un axe
   « sceptique ↔ précaution », chaque contributeur placé selon la **position qu'il a
   déclarée**, les contributions en cartes sous l'axe, la reformulation acceptée en arc qui
   relie les deux côtés.
4. **Le pourquoi de chaque changement, là où on voit le changement.**
   - Sur un article : chaque version porte un bloc « Pourquoi ce changement » : l'amendement,
     son auteur, sa motivation, les différences mises en évidence, la décision du comité et sa
     motivation, qui a voté quoi, qui s'est récusé et pourquoi, le lien vers le débat et vers
     les entrées du journal.
   - Un amendement marqué « à actualiser », rejeté, retiré ou masqué dit pourquoi, au même
     endroit, en phrase claire.
   - Une page **« Ce qui a changé »** : la vie du texte en langage clair, du plus récent au plus
     ancien, chaque entrée avec son pourquoi (une lecture humaine du journal, qui reste
     accessible tel quel).
   - Pour un membre connecté : **« Depuis ta dernière visite »**, en tête de la page d'accueil,
     et une marque « nouveau » sur ce qui a bougé.
5. **Des animations qui racontent**, jamais de décor : une contribution qui arrive, une
   reformulation acceptée, un soutien ajouté (le compteur roule), une version qui remplace la
   précédente (les différences apparaissent), les nouveautés depuis la dernière visite. Le
   mouvement réduit ne garde que des fondus.
6. **Le plus de langues possible.** Demande de Mickaël : le projet a « vraiment un but
   universel », donc il doit être traduit « dans un maximum de langues », « en espéranto s'il le
   faut ». Voir la section « Langues ».

## Langues

- **Premier ensemble, douze langues** : anglais (langue officielle du texte), français,
  espagnol, arabe, chinois simplifié, russe (les six langues de l'ONU, plus le français déjà
  là), portugais, allemand, hindi, japonais, swahili et **espéranto**. La liste vit dans un seul
  réglage : ajouter une langue ne demande que son fichier de traduction.
- **L'interface** est traduite dans toutes ces langues. Les traductions sont produites par l'IA,
  marquées « traduction automatique, à relire » tant qu'un locuteur ne les a pas validées, et
  corrigeables par la communauté sur GitHub (fichiers `.po`).
- **Le texte de la déclaration** est publié en traductions **non officielles** dans les mêmes
  langues, produites par l'IA hors de la plateforme (aucune clé d'API ni service extérieur dans
  le serveur) puis importées par une commande, à chaque adoption, signalées comme telles, avec un lien vers la
  version anglaise qui seule fait foi. Une traduction relue par un locuteur le dit.
- **Les contributions** (arguments, motivations) s'affichent dans leur langue d'origine, marquées
  comme telles. Leur traduction à la demande viendra plus tard : elle demanderait un service
  extérieur au moment de l'affichage, ce que la conception exclut.
- **Écritures de droite à gauche** (arabe, et plus tard hébreu, persan, ourdou) : toute la mise
  en page utilise les propriétés CSS logiques (début et fin plutôt que gauche et droite), la
  page porte `dir="rtl"` quand il le faut, et la carte des positions garde son sens
  (« sceptique » au début de la ligne).
- **Polices** : les polices libres auto-hébergées couvrent l'alphabet latin et le cyrillique ;
  pour l'arabe, le chinois, le japonais et le devanagari, repli sur les polices du système,
  qui les couvrent toutes sur les appareils courants.
- Sans préférence du navigateur, l'anglais reste la langue par défaut ; le sélecteur de langue
  existant liste les douze langues dans leur propre nom (« Español », « العربية », « Esperanto »).

## Non-objectifs

- Aucune règle de délibération ne change (amendements, reformulation, comité, vote de pont).
- Pas d'interrupteur manuel clair ou sombre pour l'instant : le réglage de l'appareil décide.
- L'objet « cas », le quiz et les notifications : chantiers séparés.
- La position calculée par le vote de pont : plus tard, en complément de la position déclarée.

## Anti-objectifs

- Une page où un changement apparaît sans son explication à portée de clic.
- Une animation qui ne correspond à aucun événement réel, ou qui gêne la lecture.
- Un rendu qui évoque un jeu, une salle de contrôle ou un mouvement militant.
- Une dépendance à un service extérieur (police, script) pour afficher une page.

## Contraintes

- Pile existante : Django 5.2, gabarits rendus côté serveur, htmx déjà fourni. Pas d'étape de
  construction JavaScript.
- Jetons dans un seul fichier CSS ; aucune couleur, durée ni courbe ailleurs. Cinq états sur
  tout élément interactif (repos, survol, pressé, focus visible, désactivé). Contraste du texte
  de 4,5 au moins dans les deux thèmes. Mouvement réduit respecté.
- Les 250 tests existants restent verts ; la commande unique `uv run python tools/check.py`
  reste la vérification.

## Approches considérées

| Approche | Pertinence | Simplicité | Pérennité | Risque |
|---|---|---|---|---|
| **A. Jetons et CSS propres, un petit script sans dépendance, htmx pour les mises à jour partielles** | Haute : colle à la maquette, aucune construction à maintenir | Haute | Haute : du CSS lisible par tout contributeur | Faible |
| B. Un cadriciel CSS (Bootstrap, Tailwind) | Moyenne : rendu générique, Tailwind impose une étape de construction | Moyenne | Moyenne | Moyen : le look « générique » que l'on cherche justement à éviter |
| C. Une application JavaScript séparée | Faible : contredit le rendu serveur choisi | Faible | Faible | Élevé |

**Proposition : A.**

## Conception (A)

**Fichiers statiques.** `static/css/tokens.css` (deux thèmes, repris de la maquette B et de sa
déclinaison sombre), `static/css/site.css` (composants), `static/js/site.js` (animations
d'événements, compteur qui roule, marque « nouveau »). Polices : voir les choix tranchés.

**Position déclarée.** Un champ optionnel sur le compte : cinq crans (sceptique, plutôt
sceptique, entre les deux, plutôt précaution, précaution), modifiable à tout moment depuis le
profil, chaque changement journalisé. Décision de Mickaël : la position est **publique mais facultative** ; on peut la déclarer, la changer ou la retirer à tout moment, et un compte anonymisé perd la sienne. Sans position déclarée, la personne apparaît à part,
sous l'axe, « position non déclarée ». Un compte d'IA n'a pas de position : il apparaît à part,
marqué voix consultative. L'axe est un SVG rendu côté serveur.

**Dernière visite.** Un horodatage sur le compte, mis à jour à chaque visite ; « depuis ta
dernière visite » se calcule à partir du journal.

**Pourquoi d'un changement.** Les données existent déjà (motivation obligatoire, réponse
motivée, votes, récusations, arbitrages, masquages, journal) : il s'agit de les réunir et de
les afficher au bon endroit, sans nouvelle règle.

**Défauts relevés à corriger au passage.** Un argument affiche « revision 3 » au lieu du
numéro de révision de la motivation qu'il conteste ; une partie de l'interface reste en
anglais quand le français est choisi.

## Vérification

- Tests : chaque langue listée a son fichier de traduction complet ; une page en arabe porte
  `dir="rtl"` ; la traduction non officielle d'un article renvoie à la version anglaise.
- Tests : position déclarée (valeurs, journal, IA exclue), dernière visite, page « Ce qui a
  changé », bloc « pourquoi » présent sur chaque version adoptée, rejetée, retirée, masquée ou
  à actualiser, traductions complètes (aucune chaîne non traduite).
- Le détecteur d'interface de Méthode copié dans `tools/` et branché sur `tools/check.py`.
- Capture animée en clair, en sombre et en mouvement réduit, jugée par un relecteur neuf avant
  livraison.

## Choix de conception tranchés (à relire)

Pris seul, pour avancer ; chacun se change sans refonte.

1. **Les phrases du « pourquoi »** viennent de gabarits traduits, un par type d'événement du
   journal, complétés par les données vivantes (amendement, votes, récusations, réponse
   motivée). Les textes libres des contributeurs s'affichent tels quels, marqués « langue
   d'origine » quand elle diffère de celle de l'interface.
2. **Traductions** : fichiers `.po` dans le dépôt, compilés par un petit script Python sans
   dépendance (pas besoin d'installer gettext), et un test qui échoue si une chaîne de
   l'interface n'est pas traduite. Le sélecteur de langue existe déjà ; sans préférence du
   navigateur, l'anglais (langue officielle) reste la langue par défaut.
3. **« Depuis ta dernière visite »** : l'heure de la visite précédente est mise de côté au
   début de chaque session et reste valable toute la session ; une première visite n'affiche
   rien de « nouveau ».
4. **Animations** : au chargement d'une page et après une action de la personne elle-même
   (htmx), sans rafraîchissement en direct ni connexion permanente.
5. **Masquage** : son motif est déjà public (archive `moderation/masked.md`) ; le bloc
   « pourquoi » d'un amendement masqué affiche ce même motif.
6. **Carte des positions** : contributeurs groupés par cran ; au-delà de quelques personnes
   par cran, un compteur remplace les noms, la liste complète reste sous la carte.
7. **Thème sombre** : valeurs conçues par le constructeur à partir de B, contraste vérifié à
   4,5 par un test. **Polices** : piles de polices du système pour commencer (interface :
   `system-ui` ; prose : Charter, Georgia, Sitka, serif), ce qui couvre toutes les écritures
   sans téléchargement ; des polices libres auto-hébergées pourront remplacer ces piles plus
   tard, après accord (leur téléchargement est une action à valider).
8. **Détecteur d'interface** : `Méthode/modeles/interface/check-interface.ps1`, copié dans
   `tools/` et lancé par `tools/check.py` avec PowerShell (présent sous Windows et sur les
   machines de la CI GitHub).

## Laissé au constructeur

Découpage en composants de gabarits, noms de classes, choix exact des polices libres (à
montrer sur capture), durées et courbes précises dans l'esprit « mouvement 6 ».

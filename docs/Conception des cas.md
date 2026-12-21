# Conception des cas

> Projet de conception, à valider avant toute construction. Aucune ligne de code n'est écrite.

## Intention

« Les cas avant les principes » (voir `Participation et engagement.md`, section 3). Un cas est
une situation concrète sur laquelle chacun rend un verdict argumenté. Les principes de la
déclaration s'induisent des verdicts et des justifications qui convainquent des personnes aux
points de vue opposés. Le cas est aussi la porte d'entrée du public : c'est la matière du futur
quiz et des cartes à partager.

## Objectifs

- Publier des cas bilingues (français et anglais), chacun avec trois ou quatre réponses
  possibles.
- Permettre aux membres de rendre un verdict **justifié**, signé, immuable et journalisé.
- Faire ressortir, par le vote de pont, les **justifications** qui convainquent des deux côtés :
  ce sont elles qui nourrissent les amendements.
- Relier un cas aux articles et amendements qu'il a inspirés, pour que chacun voie sa trace.

## Non-objectifs (pour cette étape)

- Le quiz public sans compte, le profil moral et les cartes à partager : étape suivante.
- Les notifications de trace : chantier séparé.
- La proposition de cas par les membres : le comité publie les cas pendant la saison zéro.

## Anti-objectifs

- Un verdict sans compte ne compte jamais dans un résultat officiel.
- Pas de « bonne réponse » affichée : un cas n'est pas un examen.
- Pas de classement des membres par nombre de verdicts.

## Approches considérées

| Approche | Pertinence | Simplicité | Pérennité | Risque |
|---|---|---|---|---|
| **A. Une application `cases` dédiée**, branchée sur le journal, les comptes et le vote de pont existants | Haute : modèle clair, réutilise tout le socle | Moyenne : quatre modèles, quelques vues | Haute | Faible |
| B. Détourner les amendements (un cas comme amendement d'un genre spécial) | Faible : un cas n'a pas d'état d'adoption ; les règles d'amendement s'appliqueraient à tort | Haute au début | Faible : dette dès le quiz | Moyen |
| C. Un formulaire externe pendant la saison zéro | Moyenne : rien à construire | Très haute | Nulle : verdicts hors du journal, pas de vote de pont, données chez un tiers | Moyen (RGPD) |

**Proposition : A.** C reste un repli acceptable si la saison zéro devait démarrer avant que
l'application soit prête, à condition de recopier ensuite les cas dans la plateforme.

## Conception proposée (A)

**Modèles**, dans une nouvelle application `cases`, derrière un interrupteur de module `cases` :

- `Case` : clé, titre, situation et question en anglais et en français, étiquettes, statut
  (brouillon, ouvert, clos), dates. Publié et clos par le comité, chaque changement journalisé.
- `CaseOption` : trois ou quatre réponses par cas, chacune bilingue. Immuables une fois le cas
  ouvert, pour que tous les verdicts portent sur le même texte.
- `Verdict` (immuable) : un membre, un cas, une option, une justification obligatoire (environ
  quarante mots au minimum). Un seul verdict par membre et par cas ; changer d'avis crée une
  révision, comme pour les arguments, l'historique restant visible.
- `JustificationRating` (immuable) : un membre note la justification d'un autre, « convaincante
  ou non », quelle que soit l'option qu'il a lui-même choisie.

**Vote de pont.** Les notes des justifications alimentent la bibliothèque `bridging` telle
qu'elle existe : chaque justification est un élément, chaque membre un évaluateur. Les
justifications au-dessus du seuil, avec la garde de diversité, sont affichées comme
« raisons qui rassemblent ». Les répartitions brutes par option restent visibles, mais
secondaires.

**Règles reprises du socle.**

- Règle de la partie : une IA et son responsable humain ne notent pas les justifications l'un
  de l'autre.
- Les comptes d'IA peuvent rendre un verdict, avec transcription obligatoire ; leurs verdicts
  sont affichés à part et ne comptent pas dans le vote de pont (voix consultative).
- Le masquage du comité s'applique aux justifications.
- L'anonymisation remplace le nom affiché, sans réécrire le journal.

**Trace.** Un amendement peut citer un ou plusieurs cas et justifications ; la page d'un cas
montre les articles et amendements qu'il a inspirés, et la page d'une justification montre où
elle a été citée.

**Archive.** À la clôture d'un cas, son texte, la répartition des verdicts et les raisons qui
rassemblent sont exportés dans l'archive Git, sous CC BY-SA.

## Laissé au constructeur

Noms exacts des champs, mise en page (soumise au rituel interface avant toute page visible),
longueur minimale précise des justifications, pagination.

## Questions ouvertes

1. Faut-il masquer la répartition des verdicts tant qu'un membre n'a pas rendu le sien, pour
   éviter l'effet de suivisme ? Proposition : oui.
2. Un membre peut-il noter des justifications avant d'avoir rendu son propre verdict ?
   Proposition : non, même raison.

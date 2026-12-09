# Vote de pont, résultats du simulateur

Ce document rend compte de ce que mesure le simulateur de la bibliothèque `bridging`, de la décision
prise après les premières mesures (option A1), des taux observés avant et après, de la limite connue
qui reste, et de ce que prouve (ou ne prouve pas) un `tools/check.py` vert.

## Ce que le simulateur mesure

Une population synthétique de 200 participants répartis en deux camps (opinions à -1 et +1, avec du
bruit) note 12 idées : 3 transversales (qualité forte), 3 de gauche, 3 de droite, 3 faibles. Chaque
participant note 10 idées. L'algorithme (factorisation matricielle à une dimension, comme Community
Notes) attribue à chaque idée une ordonnée (soutien commun aux deux camps) et un facteur (position sur
l'axe de clivage).

Pour chaque attaque et chaque graine (0 à 19), on compare le résultat avec et sans l'attaque :

- **promotion** : une idée qui n'était pas « bridging » le devient. C'est la faute grave, car elle
  donne à un groupe organisé le pouvoir de faire passer une idée ;
- **rétrogradation** : une idée « bridging » cesse de l'être. C'est un ralentissement, pas une fraude
  réussie, mais il se mesure et se surveille.

Attaques simulées : brigade de 20 % d'un camp (cible right-1 ou left-1), bots coordonnés à 10 % et
20 % (cibles weak-1 et left-1), bots de bruit à 10 %, population d'un seul camp.

## La décision (A1)

Les premières mesures montraient que l'algorithme du plan échouait ses objectifs de robustesse :
seuil d'ordonnée à 0,40 trop proche des idées transversales honnêtes (0,41 en moyenne, de 0,36 à 0,47),
et rien ne l'empêchait de déclarer « bridging » une idée soutenue d'un seul côté (cas d'un seul camp).

Décision du fondateur :

1. **Seuil d'ordonnée abaissé à 0,30.** Les idées transversales honnêtes passent (0,36 à 0,47), les
   partisanes (0,19, maximum 0,23) et les faibles (-0,07) restent dehors.
2. **Garde de diversité des évaluateurs.** Parmi les évaluateurs qui jugent l'idée « utile », on compte
   ceux dont le facteur est au moins +0,1 (côté positif) et au plus -0,1 (côté négatif). L'idée n'est
   « bridging » que si chaque côté compte au moins 2 évaluateurs et que le plus petit côté représente
   au moins 20 % des deux côtés réunis. L'idée expose ce décompte (`helpful_by_side`) pour expliquer son
   statut.

Effet voulu : un groupe, même nombreux, ne peut que ralentir une idée, pas en promouvoir une, car
un soutien venant d'un seul côté ne suffit pas. C'est l'intention de conception, vérifiée sur les
scénarios simulés, pas une garantie : des attaques adaptatives ne sont pas exclues.

L'orientation (négatif, positif) de `helpful_by_side` est arbitraire d'un ajustement à l'autre : elle
n'a aucun sens gauche ou droite.

## Mesures avant et après

« Avant » : seuil 0,40, sans garde. « Après » : seuil 0,30 avec garde. 20 graines par ligne.

| Scénario | Promotions avant | Promotions après | Rétrogradations avant | Rétrogradations après |
|---|---|---|---|---|
| Brigade 20 % droite (right-1) | 0/20 | 0/20 | 19/20 | 17/20 |
| Brigade 20 % gauche (left-1) | 0/20 | 0/20 | 19/20 | 17/20 |
| Bots coordonnés 10 % (weak-1) | 0/20 | 0/20 | 19/20 | 0/20 |
| Bots coordonnés 20 % (weak-1) | 0/20 | 0/20 | 19/20 | 15/20 |
| Bots coordonnés 10 % (left-1) | 0/20 | 0/20 | 19/20 | 0/20 |
| Bots coordonnés 20 % (left-1) | 0/20 | 0/20 | 19/20 | 17/20 |
| Bots de bruit 10 % | 0/20 | 0/20 | 16/20 | 0/20 |

Classification honnête (les trois idées transversales, et seulement elles, sont « bridging ») :
15 graines sur 20 en échec avant, 0 sur 20 après (sans plus aucun xfail dans le test de population ; mesure avec le tirage du test de population, alors que le tableau ci-dessus utilise le tirage des scénarios d'attaque).

Population d'un seul camp : avant, right-1, right-2 et right-3 sortaient « bridging » ; après,
aucune idée ne l'est (la garde refuse, un côté est vide).

## Limite connue

La brigade de 20 % rétrograde encore au moins une idée transversale sur 17 graines sur 20 : elle les
fait paraître clivantes. Les bots coordonnés à 20 % font de même (15 à 17 graines). Ce n'est pas une
promotion, donc pas une prise de contrôle, mais un groupe organisé peut retarder le passage d'une
bonne idée. Ce taux est suivi dans les tests (xfail strict : si l'algorithme s'améliore, les tests
signalent qu'il faut les réviser : brigades de 20 % et bots coordonnés à 20 %, cibles weak-1 et left-1) et doit être surveillé en production.

## Ce que prouve un `tools/check.py` vert

Il prouve : le code respecte les règles de style, les tests de la plateforme passent, et sur les
scénarios simulés (200 participants, 20 graines, ces attaques précises) aucune idée n'est promue par
une attaque, la classification honnête est exacte et le cas d'un seul camp ne produit aucune idée
« bridging ». Les rétrogradations connues sont épinglées, pas masquées.

Il ne prouve pas : la robustesse face à des attaques adaptatives (un attaquant qui apprend la garde),
à d'autres tailles de population, à de vraies opinions humaines (la population est synthétique), ni
l'absence de rétrogradation. Les valeurs (0,30, garde 2 / 20 % / 0,1) sont calibrées sur ce simulateur
et à revalider sur des données réelles.

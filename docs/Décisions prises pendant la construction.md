# Décisions prises pendant la construction

Construction de la phase 1 (plateforme et vote de pont), menée par sous-agents à partir des deux plans
validés. Ce document recense chaque arbitrage pris sans toi, avec ce qu'il coûte s'il est faux, puis
les points qui attendent ta décision avant l'ouverture. Tout est réversible par un nouveau commit.

## Ta décision

- **Vote de pont, option A1** : seuil recalibré à 0,30 et garde de diversité (une idée n'est
  transversale que si des soutiens viennent des deux bords). Résultats et limite connue :
  `docs/Vote de pont, résultats du simulateur.md`.

## Arbitrages techniques, plateforme

| Arbitrage | Raison | Coût si faux |
|---|---|---|
| SQLite en local, PostgreSQL 16 en CI | Ni PostgreSQL ni Docker sur la machine | Les verrous ne sont vraiment éprouvés qu'en CI |
| `.gitattributes` en fin de ligne LF | Évite le bruit CRLF sous Windows | Nul |
| Tests de fumée sur les liens de licence, htmx et le choix de langue | Rend vérifiables des exigences visibles | Quelques lignes |
| `User.email` conservé (récupération de compte), jamais lu par l'export | L'anonymisation l'efface | Fuite, mais un test la détecterait |
| Charge utile du journal normalisée (aller-retour JSON, flottants refusés) | Sinon la chaîne casse sur PostgreSQL | Quelques lignes |
| Un auteur peut retirer son amendement même en examen | Il garde la main jusqu'à la décision | Un contrôle d'état |
| Auto-reformulation interdite, pas d'escalade inutile, motif d'escalade journalisé | Sinon la règle de reformulation se contourne | Quelques contrôles |
| Un amendement de création reçoit la clé `slugify(titre)`, suffixée si prise | Le plan ne donnait pas de clé | Un nom d'article |
| À l'adoption, les amendements concurrents passent « à actualiser » et leur examen est annulé | Ta règle « À actualiser » | Une transition |
| L'arbitrage du comité suit le même vote que l'examen, parties récusées | Cohérence et équité | Un service |
| Verrouiller avant de lire, signataires figés, responsable humain d'une IA récusé | Promesses d'intégrité | Quelques lignes |
| Fermer l'examen d'un amendement retiré l'annule puis le signale | La revue ne reste pas bloquée | Un message |
| Export d'archive : message de commit tiré de l'adoption, sinon « Sync archive » | Le plan n'avait pas l'amendement | Un texte de commit |
| Export Git durci (environnement nettoyé, délai, clés validées, URL masquée dans les journaux) | Sécurité | Faible |
| Transcription obligatoire sur tout contenu d'IA, publié par son responsable humain « au nom de » l'IA | Voix consultative traçable | Un modèle |
| Une IA et son responsable forment un même camp (ni reformuler, ni soutenir, ni voter l'un pour l'autre) | Sinon le garde-fou se contourne | Une règle |
| Parcours complet testé avec invitations et export par le vrai signal | « De bout en bout » au sens strict | Nul |
| Masquage : vote du comité (quorum 3, majorité, camp de l'auteur récusé) | Le plan ne donnait pas de majorité calculable | Une signature |
| Masquables : amendement, argument, reformulation, transcription ; jamais un article adopté | Le texte ne change que par amendement | Nul |
| Le masquage apparaît dans l'archive sous `moderation/masked.md` | L'archive n'exporte pas les contributions | Un fichier |
| Anonymisation : empreinte de l'ancien pseudonyme, affichage remplacé partout, journal jamais réécrit | Garder la chaîne vérifiable | L'historique Git déjà publié garde l'ancien pseudonyme |
| Un amendement masqué est rejeté et sort de l'examen | Le comité l'a jugé irrecevable | Une transition |
| Chacun peut anonymiser son compte depuis le site | Droit RGPD en libre-service | Une page |
| Verrou du journal sur une ligne de tête unique ; une transaction par escalade ; migrations contrôlées par `tools/check.py` | Défauts trouvés en relecture finale (PostgreSQL) | Faible |
| Votants d'un arbitrage vérifiés au moment du vote seulement | Sinon un arbitrage pouvait devenir impossible à clore | Une règle |

## Arbitrages techniques, vote de pont

| Arbitrage | Raison | Coût si faux |
|---|---|---|
| `bridging/` est un paquet de l'espace uv, dépendance numpy seule | Prévu par le plan | Deux lignes |
| Ajustement entièrement vectorisé | 20 graines par scénario doivent rester rapides | Nul |
| Attaquants comptés en part de la population finale (50 en brigade à 20 %, 22 bots à 10 %) | Lecture de « en proportion du total » | Les taux mesurés |
| Échecs mesurés marqués « échec attendu strict », jamais de réglage en douce | Règle du plan | Nul |
| **Perte du modèle corrigée** vers la formulation publiée de Community Notes | La formule écrite dans le plan écrasait les facteurs à taille réelle (vérifié par calcul et mesure) | Une fonction |
| Pas de descente préconditionné par la part de notes de chaque paramètre | Converge dans le nombre d'itérations prévu, même minimum | Détail réversible |
| « Ne pèse pas plus » mesuré par l'influence sur les idées | Un notant isolé s'ajuste librement à sa note | Un test |

## À décider avant l'ouverture (relecture finale)

1. **Fraîcheur de l'archive** : les empreintes du journal ne sont publiées qu'à chaque adoption ;
   entre deux adoptions, l'historique n'est pas protégé « même contre le fondateur ».
2. **Vérifiabilité publique** : personne hors de la base ne peut recalculer la chaîne ; cela touche
   l'anonymisation, car l'ancien pseudonyme est dans l'empreinte.
3. **Masquage** : l'interface du comité reste à faire, avec un vote enregistré par membre.
4. **Journal incomplet** : création de compte, invitation, lien IA-responsable et entrée au comité
   ne sont pas journalisés.
5. **Vote de pont** : une brigade de 20 % peut encore retirer le statut d'une idée transversale
   (17 tirages sur 20), sans jamais en promouvoir une à tort.
6. Hors plan, déjà prévus : hébergement (PostgreSQL, HTTPS, sauvegardes),
   dépôt public, relecture juridique (RGPD, CC BY-SA).

## Arbitrages de l'habillage (décembre 2026)

Pris seul pendant la construction, pour avancer. Chacun se défait sans refonte.

| Choix | Raison | Comment l'annuler |
|---|---|---|
| L'arc de la carte relie aussi une reformulation maintenue par le comité, pas seulement acceptée par l'auteur | les deux sont une reformulation reconnue comme fidèle | filtrer sur `ACCEPTED` dans `debate/positions.py` |
| L'arc garde la teinte « reconnu » | il marque un état, identique quel que soit le côté | changer le jeton de `.position-map__bridge` |
| Une visite se termine après 30 minutes sans activité | sinon « depuis votre dernière visite » ne bouge plus pour qui garde sa session | `VISIT_GAP` dans `accounts/middleware.py` |
| L'anonymisation efface la date de dernière visite et journalise le retrait de la position | minimisation des données, journal fidèle | `moderation/services.py`, `anonymize` |
| Les arrivées au chargement partent après la première peinture | sinon elles sont finies avant d'être vues | `site.js`, `afterFirstPaint` |
| Les arrivées « Nouveau » ne jouent qu'à la première page d'une visite ; le badge reste | pas de mécanique d'attention répétée | `ARRIVALS_KEY` dans `accounts/middleware.py` |
| Boutons de décision (approuver ou rejeter, maintenir ou infirmer, accepter ou refuser) identiques, aucun côté de débat présélectionné | neutralité : ne pas pousser un vote | gabarits du comité et du débat, gardé par `test_decision_buttons.py` |
| Arguments « pour » et « contre » au même traitement visuel | « les camps se valent » | `site.css`, gardé par `test_theme.py` |
| Page globale `/amendments/` et lien « Comité » réservé aux membres | navigation sans lien mort | `amendments/urls.py`, `base.html` |

Restes connus, sans urgence à l'échelle d'un atelier : requêtes du journal par version sur la
page d'article (balayage JSON non indexé) et fenêtre de clignotement possible avant l'arrivée.
Les traductions de l'interface en 11 langues sont faites par IA et portent le bandeau « à
relire ».

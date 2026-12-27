# Rapport final — recette complète sur le poste, session 31

## 1. Synthèse

1. Cadence a mené un projet réel, de la spécification à la clôture : 19 sessions, deux livraisons (`v0.1.0`, `v0.2.0`), une itération complète à partir de dix retours.
2. La seconde moitié du projet s'est faite sans aucune intervention obligatoire hors de Cadence. La première en a demandé : jalon impossible à lever à l'écran, limites à relever dans Réglages alors que l'escalade disait l'avoir fait.
3. Ces blocages sont corrigés et fusionnés (#45, #46, #47), puis l'itération a été jouée avec la version corrigée.
4. Aucune perte de données constatée : arrêt du worker, pause d'une journée et redémarrage du PC se sont terminés sans doublon ni recette refaite.
5. Le code livré est bon : 1 014 essais réussis, rejoués hors de Cadence ; parcours principaux vérifiés dans un navigateur.
6. Les agents recettent sérieusement : une recette a refusé une session pour un défaut réel, corrigé ensuite.
7. 52 défauts de Cadence relevés en tout (RP-1 à RP-52). Les plus graves encore ouverts : réponse perdue si Temporal redémarre (RL-16), assistant qui répond à une question précédente (RP-33), raison d'une recette refusée jamais affichée (RP-47).
8. Le point faible commun est l'explication : l'écran ne dit pas toujours pourquoi une session attend.
9. Trois situations n'ont pas été éprouvées sur le poste : récapitulatif quotidien, session laissée bloquée puis reprise, modèle rétabli.
10. **Verdict : REFUSÉE pour la version de départ (`c651d9c`), VALIDÉE AVEC RÉSERVES pour la version à jour (`aa0d2d9`).**

## 2. Projet, versions et dépense

| Élément | Valeur |
| --- | --- |
| Projet d'essai | « Atelier partagé – réservations », `henribesnard/atelier-partage-reservations` |
| Durée | du 24 au 27 décembre 2026, dont une journée de pause voulue (forfait Claude épuisé) |
| Cadence | `c651d9c` pour la livraison 1 ; `aa0d2d9` (base en révision 0015) à partir du 26 décembre |
| Livraison 1 | `v0.1.0`, commit `986ef48`, 11 sessions, validée avec réserves |
| Livraison 2 | `v0.2.0`, commit `7afb7f4`, 8 sessions de plus, validée |
| Consommation | 49,65 $ indicatifs (forfait Claude) et 67 075 020 jetons (forfait Vibe) ; 0 € facturé à l'usage selon Cadence |
| Conduite de la recette | GitHub Copilot jusqu'au 25 décembre, puis Mistral Vibe pour les missions A et B ; vérifications et tri par l'agent de pilotage |

## 3. Déroulé

| Session | PR | Passes | Issue |
| --- | --- | --- | --- |
| 01 à 05 | 2 à 6 | 2 chacune | fusionnées le 24 décembre |
| 06 à 08 | 7 à 9 | 3 chacune | fusionnées le 24 décembre ; bloquées une fois par des essais de sessions précédentes (RP-20) |
| 09, 10 | 10, 11 | 2 chacune | fusionnées le 24 décembre |
| 11 | 12 | 2 | fusionnée le 25 décembre, après relèvement des limites |
| 12, 14 | 15, 14 | 2 chacune | menées en parallèle, fusionnées le 26 décembre |
| 13, 17 | 18, 19 | 2 chacune | fusionnées le 26 décembre |
| 15 | 16 | 3 | bloquée par un essai de la 07, débloquée par le porteur, fusionnée avec réserves |
| 16 | 17 | 4 | une recette refusée, corrigée, puis fusionnée avec réserves |
| 18 | 20 | 2 | recette terminée pendant la pause, fusionnée à la reprise |
| 19 | 21 | 2 | fusionnée avec réserves le 27 décembre |

Modèles, durées et consommations par passe : rapport d'étape (01 à 05), rapport de la mission B (12 à 19) et `livraisons/` du projet d'essai.

## 4. Escalades

Vingt décisions sont consignées dans `decisions/` du projet d'essai.

| Sujet | Nombre | Utilité |
| --- | --- | --- |
| Quota ou forfait (80 % et 100 %) | 8 | utile ; avant #47, « relever la limite » ne relevait rien (RP-23) |
| Fichiers hors périmètre | 4 | utile, mais une même question a été posée deux fois ; évitable si le plan repérait mieux les essais concernés (RP-20) |
| Validation du plan, version, livraison | 6 | nécessaire |
| Contradiction de la spécification | 1 | très utile, trouvée avant tout code |
| Modèle indisponible pour la recette | 1 | utile |

Courriels du 26 décembre : trois questions sur trois annoncées dans la même minute. Mailpit se vide au redémarrage : c'est normal, il n'a pas de stockage permanent.

## 5. Situations

| N° | Situation | Résultat | Preuve |
| --- | --- | --- | --- |
| E1 | Deux sessions en parallèle | ✅ | 12 et 14 ensemble ; la 16, qui partageait leurs fichiers, a attendu |
| E2 | Escalade bloquante | ✅ | session 15 : question et courriel à 11 h 48 |
| E3 | Récapitulatif quotidien | non éprouvé | aucun reçu pendant l'essai |
| E4 | Réponse avec commentaire | ✅ | session 15 : seule l'assertion désignée a changé, aucun essai supprimé (`0e4e7cd`) |
| E5 | Laisser bloquée, puis reprendre | non éprouvé | aucune question sans urgence |
| E6 | Pause et reprise | ✅ | deux fois ; 18 fusionnée à la reprise sans nouvelle recette, 19 partie ensuite |
| E7 | Arrêt du worker pendant une passe | ✅ | session 03, sans doublon |
| E8 | Accès arrêté à son seuil | ✅ partiel | arrêt et retour constatés ; pas de passe observée sur un autre accès pendant l'arrêt |
| E9 | Modèle exclu, puis rétabli | partiel | exclusion respectée et expliquée ; rétablissement non éprouvé |
| E10 | Fichier hors périmètre | ✅ | « Autoriser ces fichiers » a suffi pour la session 15 |
| E11 | Jalon humain | ❌ puis corrigé | impossible à lever à l'écran (RP-19) ; corrigé par #45, non rejoué sur le poste |
| E12 | Changement de spécification | ✅ | huit sessions ajoutées pour dix retours, aucune inutile |
| E13 | Déconnexion | ✅ | annonce deux minutes avant, retour au même écran |

## 6. Écrans

| Écran | Verdict |
| --- | --- |
| Connexion et second facteur | bons |
| Vue d'ensemble | utile ; attentes et vérification finale mal expliquées (RP-44, RP-52) |
| Plan, approbation | bons sur le fond ; graphe peu lisible (RP-39), mauvais écran indiqué (RP-49) |
| Sessions, fiche | complètes ; raison d'un refus absente (RP-47) |
| Livraison | claire ; unités internes dans le rapport (RP-37) |
| Escalades | bonnes depuis #45 et #47 ; résumé du plan à reprendre (RP-50) |
| Agents et modèles | mesures absentes (RP-26) ; ajout de modèles en cours (S-32) |
| Coûts | trompeurs avec un abonnement : « 0,00 € » (RP-8, RP-17, RP-36) |
| Journal | complet ; types internes affichés (RP-41) |
| Réglages | bons ; notifications ambiguës (RP-31) |
| Recherche, menus, page introuvable | bons ; accents (RP-42) |
| Assistant | questions fréquentes fiables ; questions libres à corriger (RP-33) |

Détail, textes exacts et largeurs : [mission A](31-recette-poste-mission-A.md).

## 7. Défauts

**De Cadence.** Liste unique, avec preuves, causes et attendus : `sessions/correction-recette-poste.md` sur `main`. Corrigés : lots 1 et 2, pilotage de longue durée. Ouverts : [lot 3](https://github.com/henribesnard/cadence/blob/main/sessions/correction-recette-poste-lot3.md), [lot 4](https://github.com/henribesnard/cadence/blob/main/sessions/correction-recette-poste-lot4.md), S-32 (RP-25) et S-34 (RP-32).

**Du projet d'essai.** Les dix retours de la livraison 1 sont traités dans la livraison 2. Reste une exception sans conséquence : un fichier d'un seul octet, désigné comme base, est pris pour un fichier vide et remplacé.

## 8. Interventions hors de Cadence

| Intervention | Raison | Suite |
| --- | --- | --- |
| Correction du plan v1 à la main | aucun parallélisme possible, renvoi au planificateur impossible | RP-4 corrigé, RP-5 au lot 3 |
| Jalon H01 levé par la console du navigateur | aucun bouton | RP-19 corrigé |
| Limites relevées dans Réglages | la réponse à l'escalade n'agissait pas | RP-23 corrigé ; vérifié le 26 décembre (50 → 65 $ depuis l'escalade) |
| Port 55432 réservé par Windows après un redémarrage | propre au poste (WSL) | remède documenté au lot 3 |
| Relance des services après chaque redémarrage du PC | installation de développement | commande unique au lot 3, puis S-27 |

## 9. Améliorations, par valeur

1. **Dire pourquoi, partout** (moyen) : une seule source de raisons d'attente, reprise par la fiche, la Vue d'ensemble, le Journal et l'assistant. RP-44, RP-47, RP-48, RP-52.
2. **Assistant fiable** (moyen) : chaque réponse porte sur la dernière question et ses chiffres viennent des données. RP-33 à RP-35.
3. **Coûts d'abonnement lisibles** (moyen) : consommation et part du forfait, jamais « 0,00 € » comme un coût réel. RP-8, RP-17, RP-26, RP-36.
4. **Plans qui évitent les blocages** (moyen) : repérer tous les essais existants qu'un changement contredit. RP-20 s'est encore produit sur la session 15.
5. **Choix ouvert des fournisseurs et des modèles** (élevé) : S-32, puis S-34.
6. Finir d'abord une session déjà commencée (faible) : RP-51.
7. Lecture sur téléphone (faible) : RP-27, RP-39, RP-40.

## 10. Qualité des agents

- **Bien vu par les recettes** : refus de la session 16 pour un essai qui aurait bloqué la 18 ; réserves utiles et précises.
- **Manqué par les recettes de la livraison 1** : caractère NUL, Unicode invalide, noms invisibles, base étrangère complétée. Certains ont été relevés par la vérification finale, les autres par la recette du poste.
- Aucun agent n'avait de navigateur dans son conteneur : les écrans du projet n'ont été vérifiés que sur leur code source. La vérification en navigateur de la livraison 2 (réservation de 2 h 30, créneaux « Passé », coupure à la confirmation) a été faite hors de Cadence.

## 11. Non vérifié

- E3, E5, le rétablissement d'un modèle (E9) et un jalon levé avec la version corrigée (E11).
- Envoi de courriels vers une vraie boîte (S-27).
- Retours 6, 9 et une partie du 2, 3 et 8 : essais automatiques et recettes seulement, pas d'essai manuel.
- Clôture du projet : constatée par la décision consignée (`b6cb796`) et confirmée par le porteur ; écran non vu.
- Changement de modèle quand le quota réel de Claude, et non la limite fixée dans Cadence, est atteint.

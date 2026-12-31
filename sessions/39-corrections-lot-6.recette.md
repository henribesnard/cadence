# Recette de la session 39 — Corrections en attente (lot 6)

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/39-corrections-lot-6.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/39-corrections-lot-6.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer chaque défaut du tableau sur `main`, puis sur la PR : corrigé, ou report justifié. | oui |
| 2 | RG-02 : même modèle sous deux noms, par clé d'API et par abonnement, accès anciens compris ; un choix légitime reste possible. | oui |
| 3 | Images : un petit projet Python avec `uv` et un petit projet npm installés et testés dans une vraie passe de chaque moteur disponible ; isolement inchangé. | oui |
| 4 | `confirmer-cle` : réponse vide, trop courte, fausse, puis juste ; la clé n'est jamais affichée. | oui |
| 5 | Transfert d'un poste, puis mise à jour d'un serveur en service : réglages existants intacts, lignes de courriel présentes une seule fois. | oui |
| 6 | Poste existant : mise à jour puis démarrage, sans perte ni action manuelle non documentée. | oui |
| 7 | Aucune migration de base ajoutée ; aucun secret ni détail d'un serveur réel. | oui |
| 8 | Écrans touchés : clavier, 390 px, thèmes clair et sombre. | oui |
| 9 | Suites et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.

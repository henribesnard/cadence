# Recette — relance d'une passe de planification

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses `rapports/correction-relance-planification.recette.md` sur la branche et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Sur `main`, une passe de planification sans compte rendu finit par « conteneur de la passe introuvable » après un `KeyError`. Sur la PR, elle est relancée une fois, puis aboutit si le second compte rendu est valide, ou échoue avec son vrai motif. | oui |
| 2 | Même vérification pour chaque type de passe et pour les adaptateurs Vibe et Claude Code. Une seule relance, jamais deux. | oui |
| 3 | Avec Temporal réel et de vrais conteneurs, si l'environnement le permet : `PasseWorkflow` de planification dont le premier essai ne rend rien. Sinon, dire ce qui a été simulé. | oui |
| 4 | Erreur, annulation ou arrêt du worker pendant la relance, avant et après la suppression du conteneur : pas de double lancement ; conteneur et réseau de la passe nettoyés. | oui |
| 5 | Forme de `ConversationErrorEvent` comparée à la version d'OpenHands épinglée dans l'image. Une erreur qui contient un jeton factice ressort masquée, à l'écran comme dans l'historique de Temporal. | oui |
| 6 | Signaler toute autre table ou condition par type de passe qui oublie la planification ou la recette finale. | non |
| 7 | Suites et CI vertes ; aucun test affaibli. | oui |

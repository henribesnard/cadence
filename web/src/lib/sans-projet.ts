/** Textes des écrans d'un compte sans projet (I8). Code pur et testé. */

/** Ce que chaque écran montrera une fois un projet créé. */
const EXPLICATIONS: Record<string, string> = {
  "/": "La vue d'ensemble montrera les décisions qui vous attendent, l'avancement des sessions, les passes en cours et le budget consommé.",
  "/plan":
    "Le plan montrera les sessions proposées par l'agent planificateur à partir de votre spécification, avec leurs dépendances.",
  "/sessions":
    "Les sessions du plan apparaîtront ici avec leur état, le modèle choisi pour chaque passe et leur coût.",
  "/escalades":
    "Les décisions que les agents vous demandent (questions, accès, jalons, budget) arriveront ici.",
  "/livraison":
    "Une fois toutes les sessions terminées, vous choisirez ici le nom de la version, suivrez le guide de test et enverrez vos retours.",
  "/couts": "Les coûts du projet, par jour et par modèle, apparaîtront ici.",
  "/journal":
    "Le journal consignera chaque événement du projet : passes, choix de modèle, recettes, décisions.",
  "/reglages":
    "Budgets, seuils d'alerte, parallélisme, accès aux modèles et arrêt d'urgence se règlent pour chaque projet, une fois celui-ci créé. Vos notifications, elles, valent pour tous vos projets : réglez-les dès maintenant ci-dessous.",
};

export function explicationSansProjet(chemin: string): string {
  const racine = chemin === "/" ? "/" : `/${chemin.split("/")[1] ?? ""}`;
  return EXPLICATIONS[racine] ?? EXPLICATIONS["/"] ?? "";
}

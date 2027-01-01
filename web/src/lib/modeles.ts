/**
 * Textes de la veille des modèles (session 32). Code pur et testé : les constats viennent du
 * serveur, l'écran les dit en français clair. Un prix absent est « inconnu », jamais 0.
 */
import type { ChoixAssistant } from "@/donnees/dialogue";
import type {
  AccesDeSource,
  AccesModeles,
  Agent,
  AnnonceModele,
  EtatListeModeles,
  ModelePropose,
  ModelesDeLAcces,
  PrixModele,
  SourceModeles,
  TypeAcces,
  VeilleModeles,
} from "@/donnees/types";

import { formaterDollars, formaterEuros, formaterEurosFins, formaterJourComplet } from "./format";

const FOURNISSEURS: Record<string, string> = {
  mistral: "Mistral",
  openrouter: "OpenRouter",
  openai: "OpenAI",
  deepseek: "DeepSeek",
  moonshot: "Kimi (Moonshot AI)",
  anthropic: "Anthropic",
};

export function nomFournisseur(fournisseur: string): string {
  return FOURNISSEURS[fournisseur] ?? fournisseur.replace(/^service-/, "");
}

export function nomSource(fournisseur: string, type: TypeAcces): string {
  const nom = nomFournisseur(fournisseur);
  return type === "ABONNEMENT" ? `${nom} (abonnement)` : nom;
}

export const TITRES_ANNONCE: Record<AnnonceModele["nature"], string> = {
  NOUVEAU: "Nouveau",
  OBSOLETE: "Bientôt retiré",
  RETIRE: "Retiré",
  PLUS_ANNONCE: "Plus annoncé",
  PRIX: "Prix modifié",
};

/** « 0,40 $ en entrée, 2,00 $ en sortie, par million de jetons ». */
export function formaterPrix(prix: PrixModele | null, unite = ", par million de jetons"): string {
  if (prix === null) return "inconnu";
  if (prix.entree === 0 && prix.sortie === 0) return "gratuit chez ce fournisseur";
  return `${formaterDollars(prix.entree)} en entrée, ${formaterDollars(prix.sortie)} en sortie${unite}`;
}

export function phraseAnnonce(a: AnnonceModele): string {
  const source = nomSource(a.fournisseur, a.type);
  const suite = a.remplacant ? ` Remplaçant indiqué : ${a.remplacant}.` : "";
  switch (a.nature) {
    case "NOUVEAU": {
      const constat = a.revenu ? `De nouveau proposé par ${source}.` : `Proposé par ${source}.`;
      return a.type === "ABONNEMENT" ? constat : `${constat} Prix : ${formaterPrix(a.prix)}.`;
    }
    case "OBSOLETE":
      return a.retrait_le
        ? `${source} le retire le ${formaterJourComplet(a.retrait_le)}.${suite}`
        : `${source} l'annonce obsolète, sans date de retrait.${suite}`;
    case "RETIRE":
      return `${source} ne le propose plus. Cadence ne le choisit plus.${suite}`;
    case "PLUS_ANNONCE":
      return `L'outil officiel de ${source} ne l'annonce plus. Testez-le dans vos accès pour savoir s'il répond encore.`;
    case "PRIX":
      return `Avant : ${formaterPrix(a.prix_avant, "")}. Maintenant : ${formaterPrix(a.prix)}.`;
  }
}

/** Accès où une annonce peut ajouter son modèle : ceux de sa source, qui ne le servent pas. */
export function accesPossibles(veille: VeilleModeles, a: AnnonceModele): AccesDeSource[] {
  return veille.sources
    .filter((s) => s.fournisseur === a.fournisseur && s.type === a.type)
    .flatMap((s) => s.acces)
    .filter((acces) => !acces.modeles.includes(a.modele));
}

export const LIBELLES_LISTE: Record<EtatListeModeles, string> = {
  JAMAIS_LUE: "Pas encore vérifié",
  LUE: "À jour",
  INCOMPLETE: "Liste incomplète",
  SANS_CLE: "Clé manquante",
  COFFRE_ILLISIBLE: "Clé illisible par Cadence",
  CLE_REFUSEE: "Clé refusée",
  INJOIGNABLE: "Injoignable",
  ILLISIBLE: "Réponse illisible",
  NON_PRISE_EN_CHARGE: "Liste non disponible",
};

/** Vrai si la dernière vérification de cette source n'a pas abouti. */
export function listeEnEchec(etat: EtatListeModeles): boolean {
  return etat !== "LUE" && etat !== "JAMAIS_LUE" && etat !== "NON_PRISE_EN_CHARGE";
}

/** Vérification la plus récente, toutes sources confondues. */
export function derniereVerification(sources: SourceModeles[]): string | null {
  const dates = sources.flatMap((s) => (s.verifiee_le ? [s.verifiee_le] : []));
  return dates.sort((a, b) => Date.parse(b) - Date.parse(a))[0] ?? null;
}

/** Ce que coûterait l'évaluation d'un modèle ajouté, dit avant de l'ajouter. */
export function phraseEvaluation(
  modele: ModelePropose | undefined,
  { sessions_reference }: Pick<ModelesDeLAcces, "sessions_reference">,
  type: TypeAcces,
): string {
  const sur = `L'évaluer sur les ${sessions_reference} sessions de référence`;
  if (type === "ABONNEMENT") return `${sur} serait pris sur votre forfait.`;
  const cout = modele?.cout_evaluation_eur ?? null;
  return cout === null
    ? `${sur} : coût inconnu, faute de tarif.`
    : `${sur} coûterait environ ${formaterEuros(cout)} (estimation).`;
}

/** Modèles à montrer pour une recherche : tous les mots doivent y être. */
export function chercherModeles(modeles: ModelePropose[], recherche: string): ModelePropose[] {
  const mots = recherche.toLocaleLowerCase("fr-FR").split(/\s+/).filter(Boolean);
  return modeles.filter((m) => {
    const texte = `${[m.modele, ...m.autres_noms].join(" ")} ${m.nom ?? ""}`.toLocaleLowerCase(
      "fr-FR",
    );
    return mots.every((mot) => texte.includes(mot));
  });
}

/**
 * Pourquoi un modèle proposé ne peut pas être ajouté ; `null` : il peut l'être. Pour l'assistant
 * seulement, une exclusion n'empêche rien : le modèle reste exclu des agents.
 */
export function empechement(
  m: ModelePropose,
  type: TypeAcces,
  assistantSeul = false,
): string | null {
  if (m.exclu && !assistantSeul)
    return "Exclu par vous : autorisez-le de nouveau dans « Modèles » pour l'ajouter.";
  if (m.exclu_sous && !assistantSeul) return `Autre nom de ${m.exclu_sous}, que vous avez exclu.`;
  const repond = m.essai?.resultat === "VALIDE";
  if (type === "ABONNEMENT") {
    return m.annonce || repond ? null : "Non annoncé : testez-le d'abord.";
  }
  if (m.retire) return "Retiré par son fournisseur.";
  return m.annonce ? null : "Absent de la liste du fournisseur.";
}

// --- Un modèle, une ligne (session 35) --------------------------------------------------------

/**
 * Regroupe ce qui porte le même nom principal, dans l'ordre reçu, ce nom en tête. L'équivalence
 * vient du serveur, qui la lit dans la liste du fournisseur ; rien n'est déduit ici d'un nom.
 */
export function parModele<T extends { modele: string; nom_principal: string }>(
  lignes: readonly T[],
  source: (ligne: T) => string = () => "",
): (readonly [T, ...T[]])[] {
  const groupes = new Map<string, [T, ...T[]]>();
  for (const ligne of lignes) {
    const cle = `${source(ligne)}|${ligne.nom_principal}`;
    const groupe = groupes.get(cle);
    if (!groupe) groupes.set(cle, [ligne]);
    else if (ligne.modele === ligne.nom_principal) groupe.unshift(ligne);
    else groupe.push(ligne);
  }
  return [...groupes.values()];
}

/** Une clé d'API et un abonnement ne se mélangent jamais : ni leurs noms, ni leurs coûts. */
export function agentsParModele(agents: readonly Agent[]): (readonly [Agent, ...Agent[]])[] {
  return parModele(agents, (a) => `${a.fournisseur}|${a.type_acces}|${a.adaptateur}`);
}

/** Modèles d'un accès, un par ligne : « a (aussi b), c ». */
export function resumerModeles(acces: AccesModeles, agents: readonly Agent[]): string {
  const principal = (modele: string) =>
    agents.find(
      (a) => a.modele === modele && a.type_acces === acces.type && a.acces.includes(acces.nom),
    )?.nom_principal ?? modele;
  return parModele(acces.modeles.map((modele) => ({ modele, nom_principal: principal(modele) })))
    .map(([m, ...autres]) =>
      autres.length > 0
        ? `${m.modele} (aussi ${autres.map((a) => a.modele).join(", ")})`
        : m.modele,
    )
    .join(", ");
}

/** Exclusion d'un modèle sous tous ses noms : un seul nom permis suffit pour qu'il soit choisi. */
export function etatExclusion([premier, ...autres]: readonly [Agent, ...Agent[]]): {
  exclu: boolean;
  avertissement: string | null;
} {
  const noms = [premier, ...autres];
  const permis = noms.filter((a) => !a.exclu).map((a) => a.modele);
  const exclus = noms.filter((a) => a.exclu).map((a) => a.modele);
  return {
    exclu: permis.length === 0,
    avertissement:
      permis.length > 0 && exclus.length > 0
        ? `Exclu sous le nom ${exclus.join(", ")} seulement : Cadence peut encore le choisir sous ${permis.join(", ")}.`
        : null,
  };
}

// --- Modèle de l'assistant (session 35) ---------------------------------------------------------

/** « niveau 2 sur 3 » ; jamais mesuré : « niveau inconnu », et non le niveau de départ. */
export function phraseNiveau(c: ChoixAssistant): string {
  const { niveau_developpement: dev, niveau_recette: recette } = c;
  if (dev === null || recette === null) return "niveau inconnu";
  return dev === recette
    ? `niveau ${dev} sur 3`
    : `niveau ${dev} sur 3 en développement, ${recette} en recette`;
}

/** Ce qu'une question peut coûter au plus, d'après la grille tarifaire. */
export function phraseCout(c: ChoixAssistant): string {
  if (c.cout_max_eur === null) return "prix inconnu";
  return `au plus ${formaterEurosFins(Number(c.cout_max_eur))} par question`;
}

/** Ce qu'il faut savoir d'un modèle avant de le choisir pour l'assistant, en une ligne. */
export function detailsChoix(c: ChoixAssistant, avecAcces = true): string {
  const details = [
    phraseNiveau(c),
    phraseCout(c),
    ...(avecAcces ? [`accès « ${c.acces} »`] : []),
    ...(c.exclu ? ["exclu des agents"] : []),
  ].join(" · ");
  return details.charAt(0).toLocaleUpperCase("fr-FR") + details.slice(1);
}

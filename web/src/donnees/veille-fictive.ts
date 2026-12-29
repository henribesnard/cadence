/** Veille des modèles pour les maquettes (session 32) : une annonce de chaque nature. */
import type {
  AccesModeles,
  Agent,
  AnnonceModele,
  ModelePropose,
  ModelesDeLAcces,
  VeilleModeles,
} from "./types";
import { autresNoms, nomPrincipal } from "./equivalences-fictives";
import { nomFournisseur } from "@/lib/modeles";

const VERIFIEE_LE = "2026-12-07T04:20:00Z";

const base = {
  nom: null,
  type: "CLE_API",
  constatee_le: VERIFIEE_LE,
  retrait_le: null,
  remplacant: null,
  revenu: false,
  prix: null,
  prix_avant: null,
  projets: [],
  ajoutable: false,
} satisfies Partial<AnnonceModele>;

export const ANNONCES_FICTIVES: AnnonceModele[] = [
  {
    ...base,
    id: "an-obsolete",
    nature: "OBSOLETE",
    modele: "qwen3-coder",
    fournisseur: "openrouter",
    retrait_le: "2027-01-31",
    remplacant: "qwen3-coder-next",
    projets: ["Atelier Facturation"],
  },
  {
    ...base,
    id: "an-nouveau",
    nature: "NOUVEAU",
    modele: "qwen3-coder-next",
    fournisseur: "openrouter",
    prix: { entree: 0.12, sortie: 0.75 },
    ajoutable: true,
  },
  {
    ...base,
    id: "an-nouveau-mistral",
    nature: "NOUVEAU",
    modele: "devstral-next",
    fournisseur: "mistral",
    ajoutable: true,
  },
  {
    ...base,
    id: "an-abonnement",
    nature: "NOUVEAU",
    modele: "claude-opus",
    fournisseur: "anthropic",
    type: "ABONNEMENT",
    ajoutable: true,
  },
  {
    ...base,
    id: "an-prix",
    nature: "PRIX",
    modele: "deepseek-v3",
    fournisseur: "openrouter",
    prix_avant: { entree: 0.2, sortie: 0.8 },
    prix: { entree: 0.25, sortie: 1 },
  },
  {
    ...base,
    id: "an-retire",
    nature: "RETIRE",
    modele: "ancien-modele",
    fournisseur: "openrouter",
  },
];

/** Sources déduites des accès déclarés ; Vibe n'a pas répondu à la dernière vérification. */
export function veilleFictive(
  acces: AccesModeles[],
  annonces: AnnonceModele[],
  projet: { id: string; nom: string } | undefined,
): VeilleModeles {
  if (!projet) return { etat: "AUCUN", sources: [], annonces: [] };
  const cles = [...new Set(acces.map((a) => `${a.fournisseur}|${a.type}`))].sort();
  return {
    etat: "TERMINE",
    sources: cles.map((cle) => {
      const siens = acces.filter((a) => `${a.fournisseur}|${a.type}` === cle);
      const premier = siens[0] as AccesModeles;
      const muet = premier.type === "ABONNEMENT" && premier.fournisseur === "mistral";
      return {
        fournisseur: premier.fournisseur,
        type: premier.type,
        etat: muet ? "INJOIGNABLE" : "LUE",
        message: muet
          ? "L'outil officiel n'a pas répondu. Rien n'est changé ; nouvel essai demain."
          : null,
        verifiee_le: VERIFIEE_LE,
        lue_le: muet ? "2026-12-06T04:20:00Z" : VERIFIEE_LE,
        acces: siens.map((a) => ({
          projet_id: projet.id,
          projet: projet.nom,
          acces_id: a.id,
          acces: a.nom,
          modeles: a.modeles,
        })),
      };
    }),
    annonces,
  };
}

export function modelesFictifs(acces: AccesModeles, agents: Agent[]): ModelesDeLAcces {
  const siens = agents.filter((a) => a.type_acces === acces.type);
  const exclus = new Set(siens.filter((a) => a.exclu).map((a) => a.modele));
  const enAttente = new Set(
    agents.filter((a) => a.en_attente.includes(acces.nom)).map((a) => a.modele),
  );
  const annonces = ANNONCES_FICTIVES.filter(
    (a) => a.fournisseur === acces.fournisseur && a.type === acces.type,
  );
  const proposer = (modele: string, declare: boolean): ModelePropose => {
    const nouveau = annonces.find((a) => a.modele === modele && a.nature === "NOUVEAU");
    const menace = annonces.find((a) => a.modele === modele && a.nature === "OBSOLETE");
    const cle = acces.type === "CLE_API";
    return {
      modele,
      autres_noms: autresNoms(modele),
      nom_principal: nomPrincipal(modele, acces.modeles),
      nom: null,
      contexte_max: 256_000,
      prix: cle ? (nouveau?.prix ?? null) : null,
      obsolete: menace !== undefined,
      retrait_le: menace?.retrait_le ?? null,
      remplacant: menace?.remplacant ?? null,
      retire: false,
      annonce: true,
      declare,
      exclu: exclus.has(modele),
      exclu_sous: declare ? null : (autresNoms(modele).find((n) => exclus.has(n)) ?? null),
      servi: cle && declare ? !enAttente.has(modele) : null,
      tarif_connu: cle ? modele !== "devstral-next" : null,
      essai: null,
      cout_evaluation_eur: cle && modele !== "devstral-next" ? 3.5 : null,
    };
  };
  const autres = annonces.filter((a) => a.nature === "NOUVEAU").map((a) => a.modele);
  if (nomFournisseur(acces.fournisseur) === "OpenRouter") autres.push("gpt");
  return {
    etat: "LUE",
    message: null,
    lue_le: VERIFIEE_LE,
    sessions_reference: 7,
    passerelle: acces.type === "CLE_API" && acces.service?.etat === "SERVEUR",
    modeles: [
      ...[...acces.modeles].sort().map((m) => proposer(m, true)),
      ...autres
        .filter((m) => !acces.modeles.includes(m))
        .sort()
        .map((m) => proposer(m, false)),
    ],
  };
}

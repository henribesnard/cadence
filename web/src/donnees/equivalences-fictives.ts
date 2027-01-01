/**
 * Noms équivalents des maquettes (session 35). Liste d'essai : elle n'affirme rien des vrais
 * fournisseurs. Sur l'API réelle, seules leurs listes publiées déclarent qu'un modèle a deux noms.
 */
import { maintenant } from "./horloge";
import type { AccesModeles, Agent, EtatAcces, ArretAcces } from "./types";

const EQUIVALENTS = [
  ["mistral-large-4", "mistral-large-4-0"],
  ["mistral-5-flash", "mistral-5-0-flash"],
  ["mistral-5-nano", "mistral-5-0-nano"],
  ["exemple-rapide", "exemple-rapide-1"],
];

export function autresNoms(modele: string): string[] {
  return (EQUIVALENTS.find((noms) => noms.includes(modele)) ?? []).filter((n) => n !== modele);
}

/** Le nom déjà servi d'abord, puis le plus court : même règle que le serveur. */
export function nomPrincipal(modele: string, servis: readonly string[]): string {
  const noms = [modele, ...autresNoms(modele)];
  const connus = noms.filter((n) => servis.includes(n));
  return (
    (connus.length > 0 ? connus : noms).sort(
      (a, b) => a.length - b.length || a.localeCompare(b),
    )[0] ?? modele
  );
}

/** État d'un accès, d'après ce que la maquette en sait : jamais « en service » sans preuve. */
export function etatFictif(a: AccesModeles, arrets: ArretAcces[]): EtatAcces {
  const hors = (message: string): EtatAcces => ({ etat: "PAS_EN_SERVICE", message, reprise: null });
  if (!a.cle_enregistree) return hors("Aucune clé enregistrée.");
  if (a.verification === "INVALIDE") return hors("La clé a été refusée par le fournisseur.");
  if (a.service?.etat === "ERREUR") return hors("La passerelle des clés d'API ne répond pas.");
  if (a.service?.etat === "EN_COURS")
    return { etat: "MISE_EN_SERVICE", message: null, reprise: null };
  const arret = arrets.find((x) => x.modele === null);
  if (arret) return { etat: "LIMITE_ATTEINTE", message: null, reprise: arret.reprise };
  if (a.verification === "VALIDE") return { etat: "EN_SERVICE", message: null, reprise: null };
  return {
    etat: "A_VERIFIER",
    message: "Jamais testé, et aucune passe réussie.",
    reprise: null,
  };
}

interface ModeleDuPoste {
  modele: string;
  acces: string;
  niveau?: number;
  exclu?: boolean;
}

function agent({ modele, acces, niveau, exclu = false }: ModeleDuPoste): Agent {
  const adaptateur =
    acces === "claude-code" ? "claude_code" : acces === "vibe" ? "vibe" : "moteur_neutre";
  const abonnement = adaptateur !== "moteur_neutre";
  return {
    id: `ag-${acces}-${modele}`,
    libelle: { claude_code: "Claude Code", vibe: "Vibe", moteur_neutre: "Moteur neutre" }[
      adaptateur
    ],
    adaptateur,
    type_acces: abonnement ? "ABONNEMENT" : "CLE_API",
    fournisseur: acces === "claude-code" ? "anthropic" : "mistral",
    modele,
    autres_noms: autresNoms(modele),
    nom_principal: modele,
    exclu,
    impose: false,
    taux_validation: niveau ? 0.8 : null,
    depense_par_session: niveau ? { eur: 1.2, consommations: [], non_mesurees: 0 } : null,
    nb_passes: niveau ? 6 : 0,
    quota: abonnement ? "Abonnement" : "Clé d'API",
    budget_restant_eur: null,
    niveau_developpement: niveau ?? 1,
    niveau_recette: niveau ?? 1,
    mesure: niveau !== undefined,
    acces: [acces],
    en_attente: [],
    a_l_essai: niveau === undefined,
    retire_le: null,
    retrait_le: null,
  };
}

/** Le même modèle ajouté sous deux noms, un nom exclu, le même nom sur une clé et un abonnement. */
const POSTE: ModeleDuPoste[] = [
  { modele: "mistral-small-2603", acces: "mistral", exclu: true },
  { modele: "mistral-large-4", acces: "mistral", niveau: 2 },
  { modele: "mistral-large-4-0", acces: "mistral" },
  { modele: "mistral-5-flash", acces: "mistral" },
  { modele: "mistral-5-0-flash", acces: "mistral", exclu: true },
  { modele: "mistral-5-nano", acces: "mistral" },
  { modele: "mistral-5-0-nano", acces: "mistral" },
  { modele: "mistral-large-4-0", acces: "vibe", niveau: 2 },
  { modele: "claude-opus-5-5", acces: "claude-code", niveau: 3 },
  { modele: "claude-sonnet-5-5", acces: "claude-code", niveau: 3 },
];

export function agentsDuPoste(): Agent[] {
  return avecNomsPrincipaux(POSTE.map(agent));
}

/** `nom_principal` se lit parmi les noms servis par la même source : jamais entre deux accès. */
export function avecNomsPrincipaux(agents: Agent[]): Agent[] {
  return agents.map((a) => ({
    ...a,
    nom_principal: nomPrincipal(
      a.modele,
      agents
        .filter((b) => b.fournisseur === a.fournisseur && b.type_acces === a.type_acces)
        .map((b) => b.modele),
    ),
  }));
}

export function accesDuPoste(): AccesModeles[] {
  const teste = new Date(maintenant().getTime() - 3 * 3_600_000).toISOString();
  const acces = (
    nom: string,
    fournisseur: string,
    fournisseur_nom: string,
    autres: Partial<AccesModeles>,
  ): AccesModeles => ({
    id: `ac-${nom}`,
    nom,
    fournisseur,
    fournisseur_nom,
    type: "ABONNEMENT",
    service: null,
    etat: null,
    modeles: POSTE.filter((m) => m.acces === nom).map((m) => m.modele),
    plafond_mensuel_eur: null,
    arret_pct: 100,
    limites: [],
    cle_enregistree: true,
    verification: "VALIDE",
    verification_detail: null,
    verifie_le: teste,
    jeton_serveur: false,
    revoquee: false,
    autres_projets: [],
    ...autres,
  });
  return [
    acces("mistral", "mistral", "Mistral", {
      type: "CLE_API",
      service: { etat: "PRET" },
      plafond_mensuel_eur: 100,
    }),
    acces("claude-code", "anthropic", "Anthropic", {}),
    acces("vibe", "mistral", "Mistral", { verification: null, verifie_le: null }),
  ];
}

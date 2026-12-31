/**
 * Conversion des réponses de l'API (schéma OpenAPI de la session 09) vers les types affichés
 * par les écrans (`types.ts`, validés avec les maquettes au jalon H05). Code pur et testé :
 * aucune décision n'y est prise, seulement des correspondances et des textes en français.
 */
import type { components } from "@/api/schema";

import type {
  DepenseTotale,
  Indicateurs,
  AccesModeles,
  AnnonceModele,
  ModelesDeLAcces,
  PrixModele,
  SourceModeles,
  TypeAcces,
  VeilleModeles,
  ConsommationAcces,
  CoutJournalier,
  FenetreLimite,
  LimiteAcces,
  Agent,
  CanalNotification,
  AttenteProjet,
  CategorieEscalade,
  Defaut,
  Escalade,
  EtatSession,
  Evenement,
  Jalon,
  Livraison,
  LivraisonProjet,
  Notifications,
  LimiteEscalade,
  NotificationEscalade,
  ReponseEnAttente,
  NotificationsProjet,
  Passe,
  ChangementSessionPlan,
  Consommation,
  DifferentielPlan,
  NatureChangementPlan,
  PlanCourant,
  Projet,
  QuestionCritique,
  ReglagesBudget,
  Session,
  SessionPlanResume,
  SpecificationDeclaree,
  SaisieProjet,
  TypeEvenement,
  TypePasse,
  ValeurVerdict,
} from "./types";
import { ETATS_SESSION } from "./types";
import {
  formaterConsommationCourte,
  formaterDateCourte,
  formaterJourComplet,
  formaterQuantite,
  formaterTaux,
  LIBELLES_TYPE_PASSE,
  ordonnerConsommations,
} from "@/lib/format";
import { ETATS } from "@/lib/etats";
import { nomFournisseur } from "@/lib/modeles";

type S = components["schemas"];

/** Montant décimal de l'API (chaîne) en nombre, `null` conservé. */
export function versNombre(valeur: string | null | undefined): number | null {
  if (valeur === null || valeur === undefined || valeur === "") return null;
  const n = Number(valeur);
  return Number.isFinite(n) ? n : null;
}

export function versProjet(detail: S["ProjetDetail"], reglages: S["ReglagesLus"] | null): Projet {
  return {
    id: detail.id,
    nom: detail.nom,
    depot: detail.depot,
    etat: detail.etat,
    archive_le: detail.archive_le ?? null,
    archive_par: detail.archive_par ?? null,
    marche: detail.arret_urgence ? "ARRETE" : detail.pause ? "EN_PAUSE" : "EN_COURS",
    // Sans plafond, l'API rend `null` : ne surtout pas le lire comme un plafond de 0 €.
    budget_total_eur: versNombre(reglages?.budget_total_eur),
    budget_mensuel_eur: versNombre(reglages?.budget_mensuel_eur),
    cout_engage_eur: versNombre(detail.cout_total_eur) ?? 0,
    // L'API ne publie pas encore la consommation du mois (suite proposée).
    cout_mois_eur: null,
    seuils_alerte_pct: (reglages?.seuils_alerte ?? [])
      .map((s) => Math.round(versNombre(s) ?? 0))
      .filter((s) => s > 0),
    parallelisme_max: reglages?.parallelisme_max ?? 1,
    recettes_max: reglages?.recettes_max ?? 3,
    heure_recapitulatif: versHeure(reglages?.heure_recapitulatif),
    niveau_inferieur: detail.niveau_inferieur
      ? { le: detail.niveau_inferieur.le, par: detail.niveau_inferieur.par ?? null }
      : null,
    protection: detail.protection
      ? {
          etat: detail.protection.etat,
          message: detail.protection.message,
          action: detail.protection.action ?? null,
          points: detail.protection.points,
          verifiee_le: detail.protection.verifiee_le,
        }
      : null,
    specification: detail.specification ? versSpecification(detail.specification) : null,
    plan_execute: detail.plan_execute,
    cloture_etat: detail.cloture_etat ?? null,
    cloture_question: detail.cloture_question,
    cloture_refusee: detail.cloture_refusee,
    cloture_message: detail.cloture_message ?? null,
    attente: versAttente(detail.attente),
    passes_en_cours: detail.passes_en_cours.map((x) => versPasse(x, "")),
  };
}

function versAttente(lue: S["AttenteProjet"] | null | undefined): AttenteProjet | null {
  if (!lue) return null;
  return {
    ...lue,
    sessions: (lue.sessions ?? []).map((s) => ({
      ...s,
      type_passe: s.type_passe as TypePasse | null,
    })),
    reprise: lue.reprise ?? null,
    escalade_id: lue.escalade_id ?? null,
  };
}

export function versSpecification(lue: S["SpecificationLue"]): SpecificationDeclaree {
  return {
    version: lue.version,
    commit_sha: lue.commit_sha,
    chemin: lue.chemin,
    cree_le: lue.cree_le,
  };
}

/** Nouveau projet vers le corps de `POST /projets` (montants en décimal, `null` sans plafond). */
export function depuisSaisieProjet(saisie: SaisieProjet): S["ProjetCreation"] {
  return {
    nom: saisie.nom,
    depot: saisie.depot,
    budget_total_eur: versMontant(saisie.budget_total_eur),
    budget_mensuel_eur: versMontant(saisie.budget_mensuel_eur),
    plafond_passe_eur: versMontant(saisie.plafond_passe_eur),
    parallelisme_max: saisie.parallelisme_max,
    recettes_max: saisie.recettes_max,
    langue: saisie.langue,
    acces: saisie.acces.map((a) => ({
      cle_id: a.cle_id,
      plafond_mensuel_eur: versMontant(a.plafond_mensuel_eur),
    })),
  };
}

export function versProjetResume(projet: S["ProjetLu"]): Projet {
  const resume = versProjet(
    {
      ...projet,
      cout_total_eur: "0",
      escalades_ouvertes: 0,
      sessions_par_etat: {},
      passes_en_cours: [],
    },
    null,
  );
  // La liste ne publie pas la spécification : inconnue (et non « aucune »).
  delete resume.specification;
  delete resume.niveau_inferieur;
  delete resume.protection;
  return resume;
}

/**
 * Libellés des adaptateurs d'agent (noms techniques du backend : `cadence.adaptateurs.*.NOM`,
 * `catalogue.construction`). Un adaptateur inconnu garde son nom technique.
 */
export const LIBELLES_ADAPTATEUR: Record<string, string> = {
  claude_code: "Claude Code",
  vibe: "Mistral Vibe",
  moteur_neutre: "Moteur neutre (OpenHands)",
  simule: "Agent simulé",
  // Ancien nom générique des CLI d'abonnement (maquettes, journaux antérieurs).
  cli_abonnement: "CLI sur abonnement",
};

export function libelleAdaptateur(adaptateur: string | null | undefined): string {
  if (!adaptateur) return "";
  return LIBELLES_ADAPTATEUR[adaptateur] ?? adaptateur;
}

export function versDepense(lue: S["DepenseLue"]): DepenseTotale {
  return {
    eur: versNombre(lue.montant_eur) ?? 0,
    consommations: ordonnerConsommations(
      lue.consommations.map((c) => ({ unite: c.unite, valeur: versNombre(c.quantite) })),
    ),
    non_mesurees: lue.non_mesurees,
  };
}

export function versAgent(agent: S["AgentLu"]): Agent {
  const abonnement = agent.type_acces === "abonnement";
  return {
    id: agent.id,
    libelle: libelleAdaptateur(agent.adaptateur),
    adaptateur: agent.adaptateur,
    type_acces: abonnement ? "ABONNEMENT" : "CLE_API",
    fournisseur: agent.fournisseur,
    modele: agent.modele,
    autres_noms: agent.autres_noms,
    nom_principal: agent.nom_principal,
    exclu: agent.exclu,
    impose: false,
    taux_validation: versNombre(agent.taux_validation),
    depense_par_session: agent.depense_par_session ? versDepense(agent.depense_par_session) : null,
    nb_passes: agent.passes,
    quota: abonnement ? "Abonnement" : "Clé d'API",
    budget_restant_eur: null,
    niveau_developpement: agent.niveau_developpement,
    niveau_recette: agent.niveau_recette,
    mesure: agent.mesure,
    acces: agent.acces,
    en_attente: agent.en_attente,
    a_l_essai: agent.a_l_essai,
    retire_le: agent.retire_le ?? null,
    retrait_le: agent.retrait_le ?? null,
  };
}

// --- Veille des modèles (session 32) ----------------------------------------------------------

function versTypeAcces(type: string): TypeAcces {
  return type === "abonnement" ? "ABONNEMENT" : "CLE_API";
}

/** Prix en dollars par million de jetons ; `null` : inconnu, jamais 0. */
function versPrix(prix: S["PrixLu"] | null): PrixModele | null {
  return prix === null ? null : { entree: Number(prix.entree), sortie: Number(prix.sortie) };
}

function versAnnonce({ type_acces, ...a }: S["AnnonceModeleLue"]): AnnonceModele {
  return {
    ...a,
    type: versTypeAcces(type_acces),
    prix: versPrix(a.prix),
    prix_avant: versPrix(a.prix_avant),
  };
}

function versSource({ type_acces, ...s }: S["SourceModelesLue"]): SourceModeles {
  return { ...s, type: versTypeAcces(type_acces) };
}

export function versVeille(v: S["VeilleLue"]): VeilleModeles {
  return {
    etat: v.etat,
    sources: v.sources.map(versSource),
    annonces: v.annonces.map(versAnnonce),
  };
}

export function versModelesDeLAcces(m: S["ModelesDeLAcces"]): ModelesDeLAcces {
  return {
    ...m,
    modeles: m.modeles.map((p) => ({
      ...p,
      prix: versPrix(p.prix),
      cout_evaluation_eur: versNombre(p.cout_evaluation_eur),
    })),
  };
}

/** Choix de modèle publié par la fiche de session (`choix_modele`, événement `modele.choisi`). */
export function versChoixModele(
  choix: S["ChoixModeleLu"] | null | undefined,
): Session["modele_choisi"] {
  if (!choix) return null;
  if (!choix.modele) {
    // Dernier choix = aucun candidat (R8) : il remplace tout modèle choisi auparavant.
    return {
      agent_id: "",
      raison: choix.justification,
      modele: null,
      adaptateur: null,
      acces: null,
      aucun_candidat: true,
    };
  }
  return {
    agent_id: "",
    raison: choix.justification,
    modele: choix.modele,
    adaptateur: choix.adaptateur ?? null,
    acces: choix.acces ?? null,
  };
}

function versGravite(valeur: unknown): Defaut["gravite"] {
  const dite = typeof valeur === "string" ? valeur.toUpperCase() : "";
  return dite === "MINEUR" || dite === "MAJEUR" ? dite : "BLOQUANT";
}

function texte(valeur: unknown): string {
  return typeof valeur === "string" ? valeur : "";
}

/** Défaut de recette tel qu'enregistré par le pilotage (champs libres) vers le défaut affiché. */
export function versDefaut(brut: unknown, rang: number): Defaut {
  const d = (typeof brut === "object" && brut !== null ? brut : {}) as Record<string, unknown>;
  // Avant le lot 3, seul le nombre de critères manqués était gardé : « bloquant 1 ».
  const ancien = /^bloquant (\d+)$/.exec(texte(d.critere));
  return {
    titre:
      texte(d.titre) ||
      (ancien ? `Critère bloquant non atteint (${ancien[1]})` : texte(d.critere)) ||
      texte(d.etapes) ||
      `Défaut ${rang + 1}`,
    gravite: versGravite(d.gravite),
    etapes: texte(d.etapes),
    attendu: texte(d.attendu),
    obtenu: texte(d.obtenu),
  };
}

/** Passe lue par l'API, champs repris tels quels : l'agent, l'adaptateur et l'accès ne sont
 * jamais déduits du nom du modèle (R9 ; plusieurs entrées du catalogue peuvent le partager). */
export function versPasse(passe: S["PasseLue"], sessionNumero: string): Passe {
  return {
    id: passe.id,
    session_numero: sessionNumero,
    numero: passe.numero,
    type: passe.type as TypePasse,
    agent_id: passe.agent_id ?? "",
    modele: passe.modele ?? null,
    adaptateur: passe.adaptateur ?? null,
    acces: passe.acces ?? null,
    consommation: versNombre(passe.consommation),
    unite_consommation: passe.unite_consommation ?? null,
    abonnement: passe.abonnement,
    etat: passe.etat as Passe["etat"],
    debut: passe.debut ?? "",
    fin: passe.fin ?? null,
    cout_eur: versNombre(passe.cout_eur),
    jetons_entree: null,
    jetons_sortie: null,
    verdict: passe.verdict
      ? {
          valeur: passe.verdict.valeur as ValeurVerdict,
          defauts: passe.verdict.defauts.map(versDefaut),
        }
      : null,
    motif_echec: passe.motif_echec ?? null,
    attente: passe.attente ?? null,
    motifs_rejet: passe.motifs_rejet ?? [],
  };
}

/**
 * Total consommé par des passes d'abonnement, par unité (deux unités ne s'additionnent pas). Une
 * passe d'abonnement close sans mesure ajoute une entrée « non mesurée » (`valeur: null`) : le
 * total affiché ne passe pas pour complet (D-P5-2).
 */
export function totalConsommations(
  passes: Pick<S["PasseLue"], "consommation" | "unite_consommation" | "abonnement" | "fin">[],
): Consommation[] {
  const totaux = new Map<string | null, number>();
  const sansMesure = passes.some(
    (p) => p.abonnement && p.fin && versNombre(p.consommation) === null,
  );
  for (const p of passes) {
    const valeur = versNombre(p.consommation);
    if (valeur === null) continue;
    const unite = p.unite_consommation ?? null;
    totaux.set(unite, (totaux.get(unite) ?? 0) + valeur);
  }
  const mesurees = ordonnerConsommations([...totaux].map(([unite, valeur]) => ({ unite, valeur })));
  return sansMesure ? [...mesurees, { unite: null, valeur: null }] : mesurees;
}

/**
 * Derniers modèles qui ont développé (ou corrigé) et recetté une session, d'après ses passes. Le
 * coût d'une session couvre les deux : n'en montrer qu'un l'attribuerait au mauvais modèle (I13).
 */
export function modelesParRole(passes: Pick<Passe, "type" | "modele" | "debut">[]): {
  developpement: string | null;
  recette: string | null;
} {
  const dernier = (types: TypePasse[]) =>
    passes
      .filter((p) => types.includes(p.type) && p.modele)
      .sort((a, b) => b.debut.localeCompare(a.debut))[0]?.modele ?? null;
  return {
    developpement: dernier(["DEVELOPPEMENT", "CORRECTION"]),
    recette: dernier(["RECETTE"]),
  };
}

export function versJalon(jalon: S["JalonLu"]): Jalon {
  return { id: jalon.id, code: jalon.code, libelle: jalon.libelle, etat: jalon.etat };
}

export function versSession(
  lue: S["SessionLue"],
  detail: S["SessionDetail"] | undefined,
  projetId: string,
): Session {
  const passes = detail?.passes ?? [];
  const cout = passes.reduce((total, p) => total + (versNombre(p.cout_eur) ?? 0), 0);
  return {
    id: lue.id,
    projet_id: projetId,
    numero: lue.numero,
    nom: lue.nom,
    // Le modèle de données ne porte pas de phase (spec § 3.3) : une seule liste.
    phase: "",
    etat: lue.etat,
    priorite: lue.priorite,
    complexite: Math.min(3, Math.max(1, lue.complexite)) as Session["complexite"],
    environnement: detail?.environnement ?? "",
    branche: lue.branche ?? null,
    pr_numero: lue.pr_numero ?? null,
    dependances: [...(detail?.dependances ?? [])].sort(),
    jalons: (detail?.jalons ?? []).map((j) => j.code),
    fichiers_declares: detail?.fichiers_declares ?? [],
    nb_recettes_refusees: lue.nb_recettes_refusees,
    modele_choisi: versChoixModele(detail?.choix_modele),
    modele_impose: lue.modele_impose ?? null,
    chemin_critique: false,
    cout_eur: cout,
    consommations: totalConsommations(passes),
    maj_le: "",
    laissee_bloquee: detail?.laissee_bloquee ?? false,
    attente: lue.attente ? { ...lue.attente, sessions: lue.attente.sessions ?? [] } : null,
    documents: detail?.documents ?? [],
    commit_fusion: detail?.commit_fusion ?? null,
  };
}

const CATEGORIES: Record<S["EscaladeLue"]["categorie"], CategorieEscalade> = {
  DECISION_PRODUIT: "DECISION_PRODUIT",
  SECRET_OU_ACCES: "SECRET_ACCES",
  JALON_HUMAIN: "JALON_HUMAIN",
  VALIDATION_PLAN: "VALIDATION_PLAN",
  PLAFOND_PASSES: "PLAFOND_PASSES",
  BUDGET: "BUDGET",
  SECURITE: "SECURITE",
  CHOIX_TECHNIQUE: "CHOIX_TECHNIQUE",
  LIVRAISON: "LIVRAISON",
  TECHNIQUE: "TECHNIQUE",
};

/**
 * Option d'escalade de l'API vers l'option affichée. Le pilotage enregistre une option comme
 * un texte (« libellé et conséquences », `spec` § 2.6) ; un objet (`code`/`cle`, `titre`/
 * `libelle`, `consequences`) est aussi accepté. Les options sont lettrées A à D dans l'ordre,
 * comme le fait le domaine (`options_lettrees`) : c'est cette lettre que la réponse transmet.
 */
export function versOption(brute: unknown, rang: number): Escalade["options"][number] {
  const code = String.fromCharCode(65 + rang);
  if (typeof brute === "string") return { code, titre: brute.trim(), consequences: "" };
  const o = (typeof brute === "object" && brute !== null ? brute : {}) as Record<string, unknown>;
  return {
    code: (texte(o.code) || texte(o.cle) || code).toUpperCase(),
    titre: texte(o.titre) || texte(o.libelle),
    consequences: texte(o.consequences) || texte(o.consequence),
  };
}

/**
 * Lettre de l'option recommandée par l'agent, d'après sa recommandation en texte libre :
 * « B », « Option B : … », « B. … » ou le libellé exact d'une option. `""` si elle ne désigne
 * aucune option (la recommandation reste alors affichée telle quelle).
 */
export function codeRecommande(
  options: Escalade["options"],
  recommandation: string | null | undefined,
): string {
  const texteReco = (recommandation ?? "").trim();
  if (!texteReco) return "";
  const lettre = /^(?:option\s+)?([a-d])(?=$|[\s.:)\u2014,-])/i.exec(texteReco)?.[1]?.toUpperCase();
  if (lettre && options.some((o) => o.code === lettre)) return lettre;
  const normaliser = (v: string) => v.trim().toLocaleLowerCase("fr-FR");
  return options.find((o) => normaliser(o.titre) === normaliser(texteReco))?.code ?? "";
}

function versCanal(canal: S["CanalProjet"]["canal"]): CanalNotification {
  return canal === "ISSUE_GITHUB" ? "ISSUE" : canal;
}

function versNotificationEscalade(
  lue: S["NotificationEscaladeLue"] | null | undefined,
): NotificationEscalade | null {
  if (!lue) return null;
  return {
    ...lue,
    canaux: lue.canaux.map(versCanal),
    envois: lue.envois.map((e) => ({ ...e, canal: versCanal(e.canal) })),
  };
}

export function versNotificationsProjet(lues: S["NotificationsProjet"]): NotificationsProjet {
  return {
    canaux: lues.canaux.map((c) => ({ ...c, canal: versCanal(c.canal) })),
    categories_sans_canal: lues.categories_sans_canal,
    heure_recapitulatif: versHeure(lues.heure_recapitulatif),
  };
}

function versLimiteARelever(lue: S["LimiteLue"] | null | undefined): LimiteEscalade | null {
  if (!lue) return null;
  return {
    ...lue,
    actuelle: Number(lue.actuelle),
    consomme: Number(lue.consomme),
    minimum: Number(lue.minimum),
    maximum: Number(lue.maximum),
    proposee: versNombre(lue.proposee),
  };
}

export function versEscalade(
  escalade: S["EscaladeLue"],
  numeroDeSession: (sessionId: string) => string | null,
): Escalade {
  // Tout le contexte (RP-18) ; la question, déjà titre de l'écran, n'y est pas répétée.
  const contexte = (escalade.contexte ?? "")
    .replace(`Motif : ${escalade.question}`, "")
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
  const options = escalade.options.map(versOption);
  // Un plan se décide sans option déjà cochée (RP-4), y compris pour une question posée par
  // une version précédente, qui recommandait d'approuver.
  const conseil = escalade.categorie === "VALIDATION_PLAN" ? null : escalade.recommandation;
  const recommandation = codeRecommande(options, conseil);
  const detail = (conseil ?? "").trim();
  return {
    id: escalade.id,
    projet_id: escalade.projet_id,
    session_numero: escalade.session_id ? numeroDeSession(escalade.session_id) : null,
    categorie: CATEGORIES[escalade.categorie],
    titre: escalade.question,
    contexte,
    question: escalade.question,
    options,
    recommandation,
    // La recommandation en texte libre n'est répétée que si elle dit plus que la lettre.
    recommandation_detail: detail && detail.toUpperCase() !== recommandation ? detail : "",
    bloque: escalade.bloque ?? "",
    echeance: escalade.echeance ?? null,
    etat: escalade.etat,
    cree_le: escalade.cree_le,
    reponse: escalade.reponse ?? null,
    repondu_le: escalade.repondu_le ?? null,
    repondu_par: escalade.repondu_par ?? null,
    decision_fichier: escalade.decision_fichier ?? null,
    notification: versNotificationEscalade(escalade.notification),
    limite: versLimiteARelever(escalade.limite),
    reponse_en_attente: versReponseEnAttente(escalade.reponse_en_attente, options),
  };
}

function versReponseEnAttente(
  lue: S["ReponseEnAttente"] | null | undefined,
  options: Escalade["options"],
): ReponseEnAttente | null {
  if (!lue) return null;
  const choisie = options.find((o) => o.code === lue.choix?.trim().toUpperCase());
  const option = choisie ? `${choisie.code} : ${choisie.titre}` : (lue.choix ?? "");
  return {
    texte: [option, lue.commentaire ?? ""].filter(Boolean).join(" — "),
    le: lue.le ?? null,
    ecartee: lue.ecartee ?? null,
  };
}

const TYPES_EVENEMENT: Record<string, TypeEvenement> = {
  "session.transition": "TRANSITION",
  "session.fusionnee": "FUSION",
  "passe.lancee": "PASSE_DEMARREE",
  "passe.terminee": "PASSE_TERMINEE",
  passe_terminee: "PASSE_TERMINEE",
  verdict: "VERDICT",
  "escalade.creee": "ESCALADE_OUVERTE",
  "escalade.reponse": "ESCALADE_REPONDUE",
  "humain.escalade.reponse": "ESCALADE_REPONDUE",
  escalade_repondue: "ESCALADE_REPONDUE",
  "jalon.attendu": "JALON_ATTENDU",
  "jalon.leve": "JALON_LEVE",
  "humain.jalon.leve": "JALON_LEVE",
  "budget.seuil_franchi": "BUDGET_SEUIL",
  "budget.seuil_retabli": "BUDGET_SEUIL",
  "acces.arrete": "ACCES_ARRETE",
  "acces.quota_epuise": "ACCES_ARRETE",
  "acces.repris": "ACCES_REPRIS",
  "passe.controles": "CI",
  "decision.consignee": "ESCALADE_REPONDUE",
  "escalade.annulee": "ESCALADE_ANNULEE",
};

function libelleEtat(valeur: unknown): string {
  if (typeof valeur !== "string" || !(valeur in ETATS)) return "";
  const etat = ETATS[valeur as EtatSession];
  // Libellé complet, sauf « Bloquée — vous êtes attendu », trop long dans une phrase.
  return valeur === "BLOQUEE" ? etat.libelleCourt : etat.libelle;
}

function libelleTypePasse(valeur: unknown): string {
  return typeof valeur === "string" && valeur in LIBELLES_TYPE_PASSE
    ? LIBELLES_TYPE_PASSE[valeur as TypePasse].toLowerCase()
    : "";
}

/** Phrase française d'un événement du journal (jamais le nom technique brut quand il est connu). */
export function resumerEvenement(
  type: string,
  donnees: Record<string, unknown>,
  session: string | null,
): string {
  const resume = resumer(type, donnees, session);
  // Qui a demandé (l'acteur de la ligne) et qui a préparé (session 33).
  return donnees.prepare_par === "assistant" ? `${resume} Préparé par l'assistant.` : resume;
}

function resumer(type: string, donnees: Record<string, unknown>, session: string | null): string {
  const dans = session ? ` (session ${session})` : "";
  const sur = session ? `Session ${session} : ` : "";
  // Une action humaine (`humain.x`) se raconte comme l'événement `x` du pilotage.
  switch (type.replace(/^humain\./, "")) {
    case "session.transition": {
      const de = libelleEtat(donnees.de);
      const vers = libelleEtat(donnees.vers);
      if (donnees.de === "BLOQUEE" && donnees.vers === "BLOQUEE") {
        return `${sur}laissée bloquée à la demande du porteur.`;
      }
      return de && vers ? `${sur}${de} → ${vers}.` : `${sur}changement d'état.`;
    }
    case "session.fusionnee":
      return `${sur}PR fusionnée.`;
    case "fusion.retenue":
      return `${sur}la fusion se fera à la reprise du projet.`;
    case "session.dependantes_relachees":
      return `${sur}les sessions qui en dépendent peuvent démarrer.`;
    case "session.reprise_demandee":
      return `${sur}reprise demandée.`;
    case "session.reprise_ignoree":
      return `${sur}demande de reprise sans effet, la session n'attendait pas de reprise.`;
    case "projet.niveau_inferieur_accepte":
      return "Modèles de niveau inférieur acceptés pour tout le projet.";
    case "niveau_inferieur.revoque":
      return "Accord sur les modèles de niveau inférieur révoqué : les niveaux exigés s'appliquent de nouveau.";
    case "session.abandon_demande":
      return `${sur}abandon demandé.`;
    case "passe.lancee": {
      const genre = libelleTypePasse(donnees.type_passe);
      const modele = typeof donnees.modele === "string" ? ` avec ${donnees.modele}` : "";
      return `Passe ${genre ? `de ${genre} ` : ""}lancée${modele}${dans}.`;
    }
    case "modele.choisi": {
      const genre = libelleTypePasse(donnees.type_passe);
      const etape = typeof donnees.etape === "string" ? ` (étape ${donnees.etape})` : "";
      const modele = typeof donnees.modele === "string" ? donnees.modele : "?";
      const precisions = [
        typeof donnees.adaptateur === "string" ? libelleAdaptateur(donnees.adaptateur) : "",
        typeof donnees.acces === "string" ? `accès « ${donnees.acces} »` : "",
      ].filter(Boolean);
      return `Modèle ${modele} choisi${genre ? ` pour la passe de ${genre}${etape}` : ""}${
        precisions.length > 0 ? `, avec ${precisions.join(", ")}` : ""
      }${dans}.`;
    }
    case "modele.aucun_candidat":
      return `Aucun modèle disponible pour la passe : votre décision est attendue${dans}.`;
    case "passe.terminee":
    case "passe_terminee": {
      const echec = donnees.etat === "ECHEC";
      const motifs = textes(donnees.motifs_rejet);
      if (motifs.length > 0 && !echec) {
        return `Passe terminée mais rejetée par les vérifications${dans} : ${phrase(motifs)}`;
      }
      const motif = texte(donnees.motif_echec);
      return echec && motif
        ? `Passe en échec${dans} : ${phrase([motif])}`
        : `Passe ${echec ? "en échec" : "terminée"}${dans}.`;
    }
    case "verdict": {
      const refusee = donnees.valeur === "REFUSEE";
      return `${refusee ? "Recette refusée" : "Recette validée"}${dans}.`;
    }
    case "passe.en_attente":
      return `Passe en attente${dans} : ${phrase([texte(donnees.raison) || "elle partira seule"])}`;
    case "passe.attente_finie":
      return `Fin de l'attente : la passe démarre${dans}.`;
    case "passe.controles":
      return `Contrôles après passe enregistrés${dans}.`;
    case "passe.resultat_ignore":
      return `Résultat d'une passe déjà traité, ignoré${dans}.`;
    case "escalade.creee":
      return `Nouvelle escalade : votre décision est attendue${dans}.`;
    case "escalade.reponse":
    case "escalade_repondue":
      return `Réponse enregistrée à une escalade${dans}.`;
    case "decision.consignee": {
      const decision =
        typeof donnees.decision === "string" ? ` : ${donnees.decision.replace(/[.\s]+$/, "")}` : "";
      return `Décision consignée${dans}${decision}.`;
    }
    case "escalade.reponse_en_attente":
      return `Réponse enregistrée${dans} : elle s'appliquera au retour de l'exécuteur.`;
    case "escalade.reponse_ecartee":
      return `Réponse non appliquée${dans} : ${texte(donnees.motif)}`;
    case "escalade.annulee":
      return `Escalade annulée${dans}.`;
    case "jalon.attendu":
      return `Jalon ${texte(donnees.jalon)} à lever par vous : ${phrase([texte(donnees.libelle)])}`;
    case "jalon.leve":
      return `Jalon ${typeof donnees.jalon === "string" ? `${donnees.jalon} ` : ""}levé.`;
    case "budget.seuil_franchi":
      return "Seuil de budget franchi.";
    case "budget.seuil_retabli":
      return "Budget revenu sous le seuil.";
    case "budget.lancements_refuses":
      return "Lancements suspendus : budget atteint.";
    case "budget.estimation_par_defaut":
      return `Coût de passe estimé par défaut, faute d'historique${dans}.`;
    case "projet.cree":
    case "projet_cree":
      return "Projet créé.";
    case "projet.demarre":
      return "Pilotage du projet démarré.";
    case "projet.termine":
      return "Plan exécuté : toutes les sessions sont terminées.";
    case "projet.cloture":
      return "Livraison validée : le projet est clôturé.";
    case "livraison.preparee":
      return "Préparation de la livraison demandée.";
    case "livraison.essai":
      return `Guide de test, point ${texte(donnees.point)} : ${libelleEssai(donnees.resultat)}.`;
    case "livraison.retour_ajoute":
      return `${donnees.nature === "AMELIORATION" ? "Amélioration notée" : "Défaut noté"} : ${phrase([texte(donnees.titre)])}`;
    case "livraison.retour_modifie":
      return `Retour modifié : ${phrase([texte(donnees.titre)])}`;
    case "livraison.retour_supprime":
      return `Retour supprimé : ${phrase([texte(donnees.titre)])}`;
    case "cloture.ouverte":
      return "Plan exécuté : la vérification finale du produit commence.";
    case "cloture.recette_relancee":
      return "Vérification finale relancée.";
    case "cloture.en_attente_acces":
      return texteOuNul(donnees.message) ?? "La vérification finale attend un accès.";
    case "cloture.acces_disponible":
      return "Accès de nouveau disponible : la vérification finale continue.";
    case "cloture.rapport_etabli":
      return "Rapport de livraison et guide de test prêts.";
    case "cloture.en_attente":
      return "La livraison attend votre décision.";
    case "cloture.iteration":
      return "Retours reçus : une itération se prépare.";
    case "cloture.iteree":
      return "Plan d'itération approuvé : une nouvelle livraison suivra.";
    case "cloture.remplacee":
      return "Livraison reprise depuis le code actuel.";
    case "retours.envoyes":
      return "Vos retours sont écrits dans le dépôt du projet.";
    case "tag.pose":
      return `Tag ${texte(donnees.tag)} posé sur le code livré.`;
    case "tag.refuse":
      return `Tag non posé : ${phrase([texte(donnees.motif)])}`;
    case "projet.en_attente": {
      const raison = texteOuNul(
        (donnees.sessions as { raison?: unknown }[] | undefined)?.[0]?.raison,
      );
      return ["Rien n'avance pour l'instant.", raison].filter(Boolean).join(" ");
    }
    case "projet.attente_finie":
      return "Le travail reprend : ce qui était attendu est arrivé.";
    case "projet.archive":
      return Number(donnees.passes_arretees) > 0
        ? "Projet archivé : les passes en cours sont arrêtées."
        : "Projet archivé : aucune passe n'était en cours.";
    case "projet.archivage":
      return "Archivage du projet demandé.";
    case "projet.restauration":
      return "Projet restauré : il reprend là où il s'était arrêté.";
    case "projet.demarrage":
      return "Démarrage du projet accepté.";
    case "limite.relevee":
      return `Limite relevée${type.startsWith("humain.") ? "" : " depuis l'escalade"}${donnees.acces ? ` (${texte(donnees.acces)})` : ""} : ${formaterQuantite(versNombre(texteOuNul(donnees.avant)) ?? 0, texte(donnees.unite))} → ${formaterQuantite(versNombre(texteOuNul(donnees.apres)) ?? 0, texte(donnees.unite))}.`;
    case "agent.modifie":
      return `Modèle ${texte(donnees.modele)} ${donnees.exclu === true ? "exclu" : "réintégré"}.`;
    case "assistant.modele":
      return `Modèle de l'assistant : ${texteOuNul(donnees.apres) ?? "choix automatique"}.`;
    case "assistant.plafond":
      return `Plafond de l'assistant : ${formaterQuantite(versNombre(texteOuNul(donnees.avant)) ?? 0, "EUR")} → ${formaterQuantite(versNombre(texteOuNul(donnees.apres)) ?? 0, "EUR")} par mois.`;
    case "limite.non_relevee":
      return `Limite non relevée : ${phrase([texte(donnees.motif)])}`;
    case "projet.pause":
      return "Projet mis en pause.";
    case "projet.reprise":
      return "Projet repris.";
    case "projet.arret_urgence":
      return "Arrêt d'urgence déclenché.";
    case "plan.approuve":
      return "Plan approuvé.";
    case "plan.a_revoir":
      return `Plan renvoyé au planificateur : ${phrase([texte(donnees.motif)])}`;
    case "depot.protege":
      return "Protection de `main` vérifiée sur GitHub : elle est en place.";
    case "depot.protection_incomplete":
      return `Protection de \`main\` à revoir : ${phrase([texte(donnees.message)])}`;
    case "protection.demandee":
      return "Nouvelle vérification de la protection de `main` demandée.";
    case "planification.lancee":
      return "Planification lancée.";
    case "planification.demarree":
      return `Planification démarrée : plan${versionPlan(donnees)} en préparation${
        typeof donnees.specification_version === "number"
          ? `, d'après la spécification version ${String(donnees.specification_version)}`
          : ""
      }.`;
    case "planification.critique": {
      const bloquantes = Array.isArray(donnees.questions_bloquantes)
        ? donnees.questions_bloquantes.length
        : 0;
      return `Critique de la spécification rendue : ${compte(donnees.manques, "manque", "manques")}, ${compte(donnees.contradictions, "contradiction", "contradictions", true)}, ${compte(donnees.hypotheses, "hypothèse", "hypothèses", true)}${
        bloquantes > 0
          ? `, ${compte(bloquantes, "question bloquante", "questions bloquantes", true)}`
          : ""
      }.`;
    }
    case "planification.critique_invalide":
      return "Critique de la spécification illisible : elle ne respecte pas le format attendu.";
    case "planification.en_attente_acces":
      return `Planification en attente. ${texte(donnees.message)}`;
    case "planification.acces_disponible":
      return "Accès de nouveau disponible : la planification continue.";
    case "planification.suspendue":
      return "Planification suspendue : des questions bloquantes attendent votre réponse.";
    case "planification.reprise":
      return "Planification reprise avec vos réponses.";
    case "planification.plan_demande":
      return "Critique terminée : le planificateur écrit le plan.";
    case "planification.relancee":
      return "Planification relancée : la spécification a changé.";
    case "planification.abandonnee":
      return "Planification abandonnée.";
    case "plan.controle":
      return donnees.valide === false
        ? `Plan refusé au contrôle : ${compte(
            Array.isArray(donnees.erreurs) ? donnees.erreurs.length : 0,
            "erreur",
            "erreurs",
            true,
          )} à corriger.`
        : `Plan${versionPlan(donnees)} contrôlé : format, dépendances et critères valides${
            typeof donnees.sessions === "number"
              ? ` (${compte(donnees.sessions, "session", "sessions", true)})`
              : ""
          }.`;
    case "plan.propose":
      return `Plan${versionPlan(donnees)} proposé${
        typeof donnees.sessions === "number"
          ? ` (${compte(donnees.sessions, "session", "sessions", true)})`
          : ""
      } : à approuver dans la PR [PLAN]${
        typeof donnees.pr_numero === "number" ? ` n° ${String(donnees.pr_numero)}` : ""
      }.`;
    case "plan.importe":
      return `Plan importé : ${compte(donnees.sessions_creees, "session créée", "sessions créées", true)}${
        typeof donnees.sessions_modifiees === "number" && donnees.sessions_modifiees > 0
          ? `, ${compte(donnees.sessions_modifiees, "session modifiée", "sessions modifiées", true)}`
          : ""
      }.`;
    case "plan.rejete":
      return "Plan rejeté : le plan en vigueur reste appliqué.";
    case "plan.approbation_en_attente":
      return "Approbation du plan enregistrée : elle s'appliquera au retour de l'exécuteur.";
    case "plan.approbation_refusee":
      return `Approbation refusée : ${texte(textes(donnees.erreurs)[0]) || "le plan ne passe plus les contrôles."}`;
    case "plan.sessions_en_attente":
      return `Sessions mises en attente pendant la replanification${listeSessions(donnees.sessions)}.`;
    case "plan.modification_transmise":
      return "Changements du plan transmis au pilotage.";
    case "modele.lancement_differe":
      return `Lancement de la passe différé : budget ou quota épuisé${dans}.`;
    case "reglages.modifies":
      return "Réglages du projet modifiés.";
    case "acces.cree":
      return `Accès ${nomAcces(donnees)}déclaré, clé enregistrée.`;
    case "acces.modifie":
      return resumerAccesModifie(donnees);
    case "acces.essai_demande":
      return `Test de l'abonnement ${nomAcces(donnees)}demandé${modeleVise(donnees)}.`;
    case "acces.teste":
      return `Abonnement ${nomAcces(donnees)}testé par sa CLI officielle${modeleVise(donnees)} : ${resultatTest(donnees.resultat)}${
        typeof donnees.quantite === "string"
          ? ` (${formaterConsommationCourte(versNombre(donnees.quantite), texteOuNul(donnees.unite))})`
          : ""
      }.`;
    case "acces.arrete":
      return `Accès ${nomAcces(donnees)}arrêté${modeleVise(donnees)} : ${resumerArret(donnees)}${repriseAnnoncee(donnees)}.`;
    case "acces.repris":
      return `Accès ${nomAcces(donnees)}repris${modeleVise(donnees)} : les lancements continuent.`;
    case "acces.quota_epuise":
      return `Quota de l'accès ${nomAcces(donnees)}épuisé d'après le fournisseur${familleVisee(donnees)}${repriseAnnoncee(donnees)}.`;
    case "acces.cle_enregistree":
      return `Clé de l'accès ${nomAcces(donnees)}remplacée.`;
    case "acces.cle_testee":
      return `Clé de l'accès ${nomAcces(donnees)}testée : ${resultatTest(donnees.resultat)}.`;
    case "acces.tarifs_confirmes":
      return `Tarifs de l'accès ${nomAcces(donnees)}confirmés.`;
    case "acces.cle_revoquee":
      return `Clé de l'accès ${nomAcces(donnees)}révoquée.`;
    case "acces.jeton_serveur":
      return `Accès ${nomAcces(donnees)}revenu au jeton installé sur le serveur.`;
    case "acces.reutilise":
      return `Accès ${nomAcces(donnees)}ajouté avec une clé déjà enregistrée.`;
    case "acces.retire":
      return `Accès ${nomAcces(donnees)}retiré du projet.`;
    case "acces.limites_de_la_cle":
      return `Limites de l'accès ${nomAcces(donnees)}changées depuis un autre projet qui partage sa clé.`;
    case "modele.nouveau":
    case "modele.obsolete":
    case "modele.retire":
    case "modele.plus_annonce":
    case "modele.prix":
      return resumerModele(type, donnees);
    case "session.modele_impose":
      return typeof donnees.modele === "string"
        ? `Modèle ${donnees.modele} imposé${dans}.`
        : `Sélection automatique du modèle rétablie${dans}.`;
    case "specification.declaree":
      return "Nouvelle version de la spécification déclarée.";
    case "fusion.refusee":
      return `${sur}${MOTIFS_FUSION_REFUSEE[texte(donnees.motif)] ?? "GitHub a refusé la fusion de la PR."}`;
    case "recette.invalidee":
      return `${sur}recette à refaire : ${phrase([texte(donnees.motif) || "le code a changé depuis"])}`;
    case "suites.proposees":
      return `${sur}validée avec des réserves, notées pour la suite.`;
    case "transition.interdite":
      return `${sur}étape inattendue, votre décision est demandée : ${phrase([texte(donnees.erreur)])}`;
    case "session.perimetre_elargi": {
      const fichiers = textes(donnees.fichiers);
      return `${sur}périmètre élargi avec votre accord${fichiers.length > 0 ? ` : ${fichiers.map((f) => `\`${f}\``).join(", ")}` : ""}.`;
    }
    case "plan.pr_ouverte":
      return `PR du plan ouverte${typeof donnees.pr_numero === "number" ? ` : n° ${String(donnees.pr_numero)}` : ""}.`;
    case "projet.plan_modifie":
      return `Nouveau plan appliqué : ${compte(textes(donnees.ajoutees).length, "session ajoutée", "sessions ajoutées", true)}, ${compte(textes(donnees.abandonnees).length, "abandonnée", "abandonnées", true)}, ${compte(textes(donnees.reprises).length, "reprise", "reprises", true)}.`;
    case "projet.sessions_en_attente":
      return `Sessions en attente de votre décision sur le nouveau plan${listeSessions(donnees.sessions)}.`;
    case "specification.detectee":
      return `Spécification modifiée sur GitHub${typeof donnees.version === "number" ? ` : version ${String(donnees.version)}` : ""}${donnees.planification === true ? ", une planification suit" : ""}.`;
    case "notification.envoyee":
      return `Message envoyé ${parCanal(donnees.canal)}${sujetNotifie(donnees.sujet)}.`;
    case "notification.echouee":
      return `Message non remis ${parCanal(donnees.canal)}${sujetNotifie(donnees.sujet)} : l'envoi a échoué.`;
    case "notification.non_envoyee":
      return `Message non envoyé ${parCanal(donnees.canal)}${sujetNotifie(donnees.sujet)} : ${phrase([texte(donnees.motif) || "canal non réglé"])}`;
    default:
      return `Événement « ${type} »${dans}.`;
  }
}

const MOTIFS_FUSION_REFUSEE: Record<string, string> = {
  tete_modifiee: "la PR a changé après sa recette, elle est revérifiée avant la fusion.",
  non_fusionnable: "GitHub ne peut pas fusionner la PR (conflit ou contrôle exigé manquant).",
  pr_absente: "GitHub ne trouve plus la PR.",
  projet_arrete: "la fusion se fera à la reprise du projet.",
};

const CANAUX: Record<string, string> = {
  courriel: "par courriel",
  mobile: "sur votre téléphone",
  webhook: "par webhook",
  issue_github: "par une issue GitHub",
};

function parCanal(valeur: unknown): string {
  const canal = texte(valeur).toLowerCase();
  return CANAUX[canal] ?? (canal ? `par ${canal}` : "");
}

function sujetNotifie(valeur: unknown): string {
  return typeof valeur === "string" && valeur ? ` (« ${valeur} »)` : "";
}

function libelleEssai(valeur: unknown): string {
  if (valeur === "CONFORME") return "conforme";
  return valeur === "DEFAUT" ? "défaut constaté" : "non testé";
}

/** Motifs réunis en une phrase, avec un seul point final. */
function phrase(motifs: string[]): string {
  return `${motifs.join(" ; ").replace(/[.\s]+$/, "")}.`;
}

function versionPlan(donnees: Record<string, unknown>): string {
  return typeof donnees.plan_version === "number" ? ` version ${String(donnees.plan_version)}` : "";
}

/** « aucun manque », « 1 manque », « 2 manques » ; `feminin` donne « aucune ». */
function compte(valeur: unknown, singulier: string, pluriel: string, feminin = false): string {
  const n = typeof valeur === "number" ? valeur : 0;
  if (n === 0) return `${feminin ? "aucune" : "aucun"} ${singulier}`;
  return `${String(n)} ${n > 1 ? pluriel : singulier}`;
}

function listeSessions(valeur: unknown): string {
  return Array.isArray(valeur) && valeur.length > 0 ? ` : ${valeur.map(String).join(", ")}` : "";
}

/** Modèles exclus des agents dès leur ajout (session 35). */
function pourAssistant(modeles: string[]): string {
  if (modeles.length === 0) return "";
  return ` ; pour l'assistant seulement : ${modeles.join(", ")}`;
}

function resumerAccesModifie(donnees: Record<string, unknown>): string {
  const noms = (cle: string) =>
    Array.isArray(donnees[cle]) ? (donnees[cle] as unknown[]).map(String) : [];
  const ajoutes = noms("modeles_ajoutes");
  const retires = noms("modeles_retires");
  if (ajoutes.length + retires.length === 0) {
    return `Limites de l'accès ${nomAcces(donnees)}modifiées.`;
  }
  const changements = [
    ...(ajoutes.length > 0 ? [`${ajoutes.join(", ")} ajouté${ajoutes.length > 1 ? "s" : ""}`] : []),
    ...(retires.length > 0 ? [`${retires.join(", ")} retiré${retires.length > 1 ? "s" : ""}`] : []),
  ];
  return `Modèles de l'accès ${nomAcces(donnees)}modifiés : ${changements.join(" ; ")}${pourAssistant(noms("modeles_assistant_seulement"))}.`;
}

/** Changement constaté chez un fournisseur (veille, session 32). */
function resumerModele(type: string, donnees: Record<string, unknown>): string {
  const modele = texteOuNul(donnees.modele) ?? "";
  const source = nomFournisseur(texteOuNul(donnees.fournisseur) ?? "");
  const retrait = texteOuNul(donnees.retrait_le);
  switch (type) {
    case "modele.nouveau":
      return `Modèle ${modele} proposé par ${source}.`;
    case "modele.obsolete":
      return retrait
        ? `Modèle ${modele} : retrait annoncé par ${source} le ${formaterJourComplet(retrait)}.`
        : `Modèle ${modele} annoncé obsolète par ${source}, sans date de retrait.`;
    case "modele.retire":
      return `Modèle ${modele} retiré par ${source} : Cadence ne le choisit plus.`;
    case "modele.plus_annonce":
      return `Modèle ${modele} : l'outil officiel de ${source} ne l'annonce plus.`;
    default:
      return `Prix du modèle ${modele} modifié par ${source}.`;
  }
}

function nomAcces(donnees: Record<string, unknown>): string {
  return typeof donnees.acces === "string" ? `« ${donnees.acces} » ` : "";
}

function modeleVise(donnees: Record<string, unknown>): string {
  return typeof donnees.modele === "string" ? ` pour le modèle ${donnees.modele}` : "";
}

/** Famille de modèles visée par le message du fournisseur, sinon tout l'abonnement. */
function familleVisee(donnees: Record<string, unknown>): string {
  return typeof donnees.famille === "string" ? ` pour les modèles « ${donnees.famille} »` : "";
}

function repriseAnnoncee(donnees: Record<string, unknown>): string {
  return typeof donnees.reprise === "string"
    ? ` ; reprise prévue le ${formaterDateCourte(donnees.reprise)}`
    : "";
}

/** « 85 % consommés, arrêt réglé à 80 % » ; sans chiffre si la CLI a signalé l'épuisement. */
function resumerArret(donnees: Record<string, unknown>): string {
  const consomme = versNombre(texteOuNul(donnees.consomme));
  const arret = versNombre(texteOuNul(donnees.arret));
  const unite = texteOuNul(donnees.unite);
  if (consomme === null || arret === null || unite === null || unite === "quota_epuise") {
    return "quota épuisé d'après le fournisseur";
  }
  return `${formaterQuantite(consomme, unite)} consommés, arrêt réglé à ${formaterTaux(arret)}`;
}

const RESULTATS_TEST: Record<string, string> = {
  VALIDE: "valide",
  QUOTA_EPUISE: "valide, mais quota épuisé",
  INVALIDE: "refusée par le fournisseur",
  NON_TESTABLE: "sans test possible",
  INJOIGNABLE: "fournisseur injoignable",
};

function resultatTest(valeur: unknown): string {
  return typeof valeur === "string" ? (RESULTATS_TEST[valeur] ?? valeur) : "résultat inconnu";
}

export function versEvenement(
  evenement: S["EvenementLu"],
  numeroDeSession: (sessionId: string) => string | null,
): Evenement {
  const session = evenement.session_id ? numeroDeSession(evenement.session_id) : null;
  const donnees = evenement.donnees;
  return {
    id: evenement.id,
    horodatage: evenement.cree_le,
    type:
      TYPES_EVENEMENT[evenement.type] ??
      TYPES_EVENEMENT[evenement.type.replace(/^humain\./, "")] ??
      "PILOTAGE",
    acteur: evenement.acteur,
    session_numero: session,
    resume: resumerEvenement(evenement.type, donnees, session),
    cout_eur:
      evenement.type === "passe.terminee" && typeof donnees.cout_eur === "string"
        ? versNombre(donnees.cout_eur)
        : null,
    consommation:
      evenement.type === "passe.terminee" && typeof donnees.consommation === "string"
        ? { valeur: versNombre(donnees.consommation), unite: texteOuNul(donnees.unite) }
        : null,
    curseur: evenement.curseur,
  };
}

// --- Plan et critique (session 22) -----------------------------------------------------

function textes(valeur: unknown): string[] {
  return Array.isArray(valeur) ? valeur.filter((v): v is string => typeof v === "string") : [];
}

function texteOuNul(valeur: unknown): string | null {
  return typeof valeur === "string" ? valeur : null;
}

function versQuestion(brute: unknown): QuestionCritique {
  const q = (brute ?? {}) as Record<string, unknown>;
  return {
    code: typeof q.code === "string" ? q.code : "?",
    texte: typeof q.texte === "string" ? q.texte : "",
    bloquante: q.bloquante === true,
    options: textes(q.options),
    recommandation: texteOuNul(q.recommandation),
    hypothese: texteOuNul(q.hypothese),
    reponse: texteOuNul(q.reponse),
  };
}

function versSessionResume(brute: unknown): SessionPlanResume {
  const s = (brute ?? {}) as Record<string, unknown>;
  return {
    numero: typeof s.numero === "string" ? s.numero : "?",
    titre: typeof s.titre === "string" ? s.titre : "",
    phase: typeof s.phase === "string" ? s.phase : "",
    depend_de: textes(s.depend_de),
    jalons: textes(s.jalons),
    environnement: typeof s.environnement === "string" ? s.environnement : "",
    complexite: typeof s.complexite === "number" ? s.complexite : 1,
    nb_criteres: typeof s.nb_criteres === "number" ? s.nb_criteres : 0,
  };
}

function versPartage(brut: unknown): PlanCourant["partages"][number] {
  const p = (brut ?? {}) as Record<string, unknown>;
  return {
    fichier: typeof p.fichier === "string" ? p.fichier : "?",
    sessions: textes(p.sessions),
  };
}

const NATURES: readonly NatureChangementPlan[] = ["AJOUTEE", "MODIFIEE", "ABANDONNEE"];

function versChangement(brut: unknown): ChangementSessionPlan | null {
  const c = (brut ?? {}) as Record<string, unknown>;
  const nature = NATURES.find((n) => n === c.nature);
  if (!nature || typeof c.numero !== "string") return null;
  return {
    numero: c.numero,
    titre: typeof c.titre === "string" ? c.titre : "",
    nature,
    etat: ETATS_SESSION.find((e) => e === c.etat) ?? null,
    details: textes(c.details),
    mise_en_attente: c.mise_en_attente === true,
  };
}

/** Différentiel écrit par Cadence (`dataclasses.asdict` du domaine) ; tolère un document partiel. */
export function versDifferentiel(brut: Record<string, unknown> | null | undefined) {
  if (!brut) return null;
  const changements = Array.isArray(brut.changements)
    ? brut.changements.map(versChangement).filter((c) => c !== null)
    : [];
  return {
    changements,
    inchangees: textes(brut.inchangees),
    fusionnees: textes(brut.fusionnees),
    erreurs: textes(brut.erreurs),
  } satisfies DifferentielPlan;
}

/** Plan lu par l'API : critique et résumé sont des documents JSON écrits par Cadence. */
export function versPlan(plan: S["PlanDetail"]): PlanCourant {
  const critique = plan.critique;
  const resume = (plan.resume ?? {}) as Record<string, unknown>;
  return {
    version: plan.version,
    etat: plan.etat as PlanCourant["etat"],
    pr_numero: plan.pr_numero,
    branche: plan.branche,
    specification_version: plan.specification_version ?? null,
    approuve_par: plan.approuve_par,
    approuve_le: plan.approuve_le,
    critique: critique
      ? {
          manques: textes(critique.manques),
          contradictions: textes(critique.contradictions),
          hypotheses: textes(critique.hypotheses),
          questions: Array.isArray(critique.questions) ? critique.questions.map(versQuestion) : [],
        }
      : null,
    sessions: Array.isArray(resume.sessions) ? resume.sessions.map(versSessionResume) : [],
    jalons: textes(resume.jalons),
    premieres: textes(resume.premieres),
    etapes: Array.isArray(resume.etapes) ? resume.etapes.map(textes) : [],
    partages: Array.isArray(resume.partages) ? resume.partages.map(versPartage) : [],
    erreurs: plan.erreurs ?? [],
    differentiel: versDifferentiel(plan.differentiel),
    passes: (plan.passes ?? []).map((p) => versPasse(p, "")),
    attente: plan.attente ?? null,
    approbation_en_attente: plan.approbation_en_attente
      ? { le: plan.approbation_en_attente.le, refus: plan.approbation_en_attente.refus ?? [] }
      : null,
    a_demarrer: plan.a_demarrer,
  };
}

// --- Réglages (session 13) ------------------------------------------------------------------

/** « 08:00:00 » (API) en « 08:00 » (champ `type=time`). */
export function versHeure(valeur: string | null | undefined): string {
  return valeur ? valeur.slice(0, 5) : "";
}

/** Montant saisi vers l'API : deux décimales, `null` pour « sans plafond ». */
export function versMontant(valeur: number | null): string | null {
  return valeur === null ? null : valeur.toFixed(2);
}

export function versBudget(r: S["ReglagesEnregistres"] | S["ReglagesLus"]): ReglagesBudget {
  return {
    budget_total_eur: versNombre(r.budget_total_eur),
    budget_mensuel_eur: versNombre(r.budget_mensuel_eur),
    plafond_passe_eur: versNombre(r.plafond_passe_eur),
    seuils_alerte_pct: r.seuils_alerte
      .map((v) => versNombre(v) ?? 0)
      .filter((v) => v > 0)
      .sort((a, b) => a - b),
    parallelisme_max: r.parallelisme_max,
    recettes_max: r.recettes_max,
    heure_recapitulatif: versHeure(r.heure_recapitulatif),
    registres_paquets: r.registres_paquets ?? null,
  };
}

export function depuisBudget(b: ReglagesBudget): S["Reglages"] {
  return {
    budget_total_eur: versMontant(b.budget_total_eur),
    budget_mensuel_eur: versMontant(b.budget_mensuel_eur),
    plafond_passe_eur: versMontant(b.plafond_passe_eur),
    seuils_alerte: [...b.seuils_alerte_pct].sort((x, y) => x - y).map((v) => String(v)),
    parallelisme_max: b.parallelisme_max,
    recettes_max: b.recettes_max,
    heure_recapitulatif: b.heure_recapitulatif,
    registres_paquets: b.registres_paquets,
  };
}

export function versAcces(a: S["AccesLu"]): AccesModeles {
  return {
    id: a.id,
    nom: a.nom,
    fournisseur: a.fournisseur,
    type: a.type_acces === "abonnement" ? "ABONNEMENT" : "CLE_API",
    modeles: a.modeles,
    plafond_mensuel_eur: versNombre(a.plafond_mensuel_eur),
    arret_pct: versNombre(a.arret_pct) ?? 100,
    limites: a.quotas.map(versLimite),
    cle_enregistree: a.cle_enregistree,
    verification: a.verification ?? null,
    verification_detail: a.verification_detail ?? null,
    verifie_le: a.verifie_le ?? null,
    fournisseur_nom: a.fournisseur_nom || a.fournisseur,
    service: a.service ?? null,
    etat: a.etat ?? null,
    jeton_serveur: a.jeton_serveur,
    revoquee: a.revoquee,
    autres_projets: a.autres_projets,
  };
}

const FENETRES: readonly FenetreLimite[] = ["HEURE", "SEMAINE", "MOIS"];

/** Limite telle que rangée : les champs non réglés manquent (valeurs du domaine). */
export function versLimite(brute: unknown): LimiteAcces {
  const q = (brute ?? {}) as Record<string, unknown>;
  const nombre = (v: unknown) =>
    typeof v === "string" || typeof v === "number" ? Number(v) : null;
  const etalon = (q.etalon ?? {}) as Record<string, unknown>;
  return {
    mode: q.mode === "FORFAIT" ? "FORFAIT" : "QUANTITE",
    unite: texteOuNul(q.unite) ?? "",
    limite: nombre(q.limite),
    fenetre: FENETRES.find((f) => f === q.fenetre) ?? "MOIS",
    nb: nombre(q.nb) ?? 1,
    arret: nombre(q.arret) ?? 100,
    ancre: texteOuNul(q.ancre)?.slice(0, 16) ?? null,
    modele: texteOuNul(q.modele),
    etalon:
      typeof etalon.instant === "string"
        ? { taux: nombre(etalon.taux) ?? 0, instant: etalon.instant }
        : null,
  };
}

export function depuisLimite(l: LimiteAcces): S["QuotaSaisi"] {
  return {
    mode: l.mode,
    unite: l.unite,
    limite: versMontant(l.limite),
    fenetre: l.fenetre,
    nb: l.nb,
    arret: String(l.arret),
    ancre: l.ancre,
    modele: l.modele,
    etalon: l.etalon ? { taux: String(l.etalon.taux), instant: l.etalon.instant } : null,
  };
}

export function versConsommationAcces(c: S["ConsommationAcces"]): ConsommationAcces {
  return {
    acces_id: c.acces_id,
    nom: c.nom,
    fournisseur: c.fournisseur,
    type: c.type_acces === "abonnement" ? "ABONNEMENT" : "CLE_API",
    jauges: c.jauges.map((j) => ({
      ...j,
      consomme: versNombre(j.consomme),
      limite: Number(j.limite),
      arret: Number(j.arret),
      seuil: Number(j.seuil),
      quantite: versNombre(j.quantite),
      quantite_projet: versNombre(j.quantite_projet),
      allocation: versNombre(j.allocation),
    })),
    publies: c.publies.map((p) => ({ ...p, taux: Number(p.taux) })),
    arrets: c.arrets,
    note_forfait: c.note_forfait,
    par_modele: c.par_modele.map((m) => ({
      ...m,
      montant_eur: Number(m.montant_eur),
      quantite: versNombre(m.quantite),
    })),
  };
}

export function versCoutJournalier(c: S["DepensesDuJour"]): CoutJournalier {
  return {
    jour: c.jour,
    par_fournisseur: Object.fromEntries(
      Object.entries(c.par_fournisseur).map(([f, m]) => [f, Number(m)]),
    ),
  };
}

const CANAUX_API: Record<CanalNotification, S["AbonnementLu"]["canal"]> = {
  COURRIEL: "COURRIEL",
  MOBILE: "MOBILE",
  WEBHOOK: "WEBHOOK",
  ISSUE: "ISSUE_GITHUB",
};

const CANAUX_ECRAN: Record<S["AbonnementLu"]["canal"], CanalNotification> = {
  COURRIEL: "COURRIEL",
  MOBILE: "MOBILE",
  WEBHOOK: "WEBHOOK",
  ISSUE_GITHUB: "ISSUE",
};

const CATEGORIES_API: Record<CategorieEscalade, S["AbonnementLu"]["categorie"]> = {
  DECISION_PRODUIT: "DECISION_PRODUIT",
  SECRET_ACCES: "SECRET_OU_ACCES",
  JALON_HUMAIN: "JALON_HUMAIN",
  VALIDATION_PLAN: "VALIDATION_PLAN",
  PLAFOND_PASSES: "PLAFOND_PASSES",
  BUDGET: "BUDGET",
  SECURITE: "SECURITE",
  CHOIX_TECHNIQUE: "CHOIX_TECHNIQUE",
  TECHNIQUE: "TECHNIQUE",
  LIVRAISON: "LIVRAISON",
};

/** Notifications de l'API vers l'écran, une ligne par catégorie (RP-12). */
export function versNotifications(n: S["NotificationsLues"]): Notifications {
  return {
    courriel: n.courriel ?? null,
    abonnements: n.abonnements.map((a) => ({
      categorie: CATEGORIES[a.categorie],
      canal: CANAUX_ECRAN[a.canal],
    })),
    categories: n.categories.map((c) => ({
      categorie: CATEGORIES[c.categorie],
      libelle: c.libelle,
      immediat: c.immediat,
    })),
    courriel_par_defaut: n.courriel_par_defaut,
  };
}

export function depuisNotifications(
  n: Pick<Notifications, "courriel" | "abonnements">,
): S["NotificationsSaisie"] {
  return {
    courriel: n.courriel && n.courriel.trim() !== "" ? n.courriel.trim() : null,
    abonnements: n.abonnements.map((a) => ({
      categorie: CATEGORIES_API[a.categorie],
      canal: CANAUX_API[a.canal],
    })),
  };
}

export function versIndicateurs(lus: S["IndicateursLus"]): Indicateurs {
  return {
    sessions_fusionnees: lus.sessions_fusionnees,
    depense: versDepense(lus.depense),
    depense_par_session_fusionnee: lus.depense_par_session_fusionnee
      ? versDepense(lus.depense_par_session_fusionnee)
      : null,
    repartition: lus.repartition.map((p) => ({
      famille: p.famille,
      depense: versDepense(p.depense),
    })),
    passes_par_session: versNombre(lus.passes_par_session),
    par_modele: lus.par_modele.map((t) => ({
      modele: t.modele,
      premieres_recettes: t.premieres_recettes,
      validees: t.validees,
      taux: versNombre(t.taux) ?? 0,
    })),
  };
}

// --- Livraison (session 29) -----------------------------------------------------------------

function versLivraison(lue: S["LivraisonLue"]): Livraison {
  const { rapport } = lue;
  return {
    ...lue,
    rapport: rapport
      ? {
          ...rapport,
          recette: {
            ...rapport.recette,
            verdict: rapport.recette.verdict as ValeurVerdict | null,
          },
        }
      : null,
  };
}

export function versLivraisonProjet(lue: S["ClotureLue"]): LivraisonProjet {
  return {
    ouvrable: lue.ouvrable,
    motif: lue.motif,
    courante: lue.courante ? versLivraison(lue.courante) : null,
    precedentes: lue.precedentes,
    passes: lue.passes.map((p) => versPasse(p, "")),
  };
}

/**
 * Livraison fictive des maquettes (session 29) : un petit carnet de notes en ligne de commande,
 * à chaque étape du parcours du porteur. Les actions de l'écran la font avancer comme le ferait
 * Cadence, sans agent ni dépôt.
 */
import { ErreurApi } from "./erreurs";
import { ilYA, maintenant } from "./horloge";
import type {
  ChoixLivraison,
  Livraison,
  LivraisonProjet,
  Passe,
  PointGuide,
  RapportLivraison,
  ResultatEssai,
  Retour,
  SaisieRetour,
} from "./types";
import { formaterEuros } from "@/lib/format";
import { refusNomVersion } from "@/lib/livraison";

export const SCENARIOS_LIVRAISON = [
  "termine",
  "version",
  "refusee",
  "correction",
  "echec",
  "modele-essai",
  "essais",
  "iteration",
  "cloture",
] as const;
export type ScenarioLivraison = (typeof SCENARIOS_LIVRAISON)[number];

export function estScenarioLivraison(valeur: unknown): valeur is ScenarioLivraison {
  return SCENARIOS_LIVRAISON.some((s) => s === valeur);
}

const COMMIT = "9f3c1ab27d5e40618c2f7b9a4e6d0835c1f2a7be";

const GUIDE: PointGuide[] = [
  {
    code: "T1",
    fonctionnalite: "Ajouter une note",
    preparation: "Ouvrez un terminal dans le dossier du projet.",
    actions: ["Ajoutez une première note.", "Ajoutez une seconde note avec un accent."],
    commandes: ['uv run carnet ajouter "Acheter du pain"', 'uv run carnet ajouter "Écrire à Zoé"'],
    attendu: "Chaque commande affiche « Note ajoutée » suivi de son numéro : 1, puis 2.",
    sessions: ["01"],
    des_criteres: false,
  },
  {
    code: "T2",
    fonctionnalite: "Lister les notes",
    preparation: null,
    actions: ["Affichez la liste avec `carnet lister`."],
    commandes: ["uv run carnet lister"],
    attendu: "Les deux notes apparaissent dans l'ordre d'ajout, avec leur date.",
    sessions: ["02"],
    des_criteres: false,
  },
  {
    code: "T3",
    fonctionnalite: "Rechercher dans les notes",
    preparation: null,
    actions: ["Cherchez un mot en minuscules."],
    commandes: ["uv run carnet chercher pain"],
    attendu: "Seule la note « Acheter du pain » est affichée.",
    sessions: ["03"],
    des_criteres: false,
  },
  {
    code: "T4",
    fonctionnalite: "Exporter le carnet",
    preparation: null,
    actions: ["Exportez les notes dans un fichier, puis ouvrez-le."],
    commandes: ["uv run carnet exporter notes.md"],
    attendu: "Le fichier notes.md contient les deux notes ; la liste des notes n'a pas changé.",
    sessions: ["04"],
    des_criteres: false,
  },
  {
    code: "T5",
    fonctionnalite: "Afficher la version",
    preparation: null,
    actions: [],
    commandes: [],
    attendu: "La commande de version affiche la version du paquet installé.",
    sessions: ["05"],
    des_criteres: true,
  },
];

const RAPPORT: RapportLivraison = {
  livrees: 5,
  abandonnees: 0,
  depense: "7,42 € + 3,10 $ indicatifs (abonnement)",
  specification: "spec/ (version 1)",
  recette: {
    verdict: "VALIDEE_AVEC_RESERVES",
    modele: "mistral-large",
    independante: true,
    motif_absence: null,
  },
  sessions: [
    ["01", "Ajouter une note", 2, 1.31, "Une note ajoutée est relue à l'identique."],
    ["02", "Lister les notes", 4, 0.94, "Les notes sont affichées dans l'ordre d'ajout."],
    ["03", "Rechercher dans les notes", 6, 1.72, "La recherche ignore la casse."],
    ["04", "Exporter le carnet", 9, 2.6, "L'export contient toutes les notes."],
    ["05", "Afficher la version", 11, 0.85, "La version affichée est celle du paquet."],
  ].map(([numero, nom, pr, cout, critere]) => ({
    numero: String(numero),
    nom: String(nom),
    etat: "FUSIONNEE",
    pr: Number(pr),
    passes: numero === "04" ? 4 : 2,
    recettes_refusees: numero === "04" ? 1 : 0,
    depense: formaterEuros(Number(cout)),
    criteres: [String(critere)],
  })),
  couts: [
    { fournisseur: "mistral", depense: "7,42 €" },
    { fournisseur: "anthropic", depense: "3,10 $ indicatifs (abonnement)" },
  ],
  reserves: ["Session 03 : la recherche ne traite qu'un mot à la fois."],
  non_verifies: ["Le comportement sous Windows n'a pas été vérifié."],
  version_declaree: { version: "0.2.0", fichier: "pyproject.toml" },
};

const RESERVE: Retour = {
  id: "re-reserve",
  nature: "DEFAUT",
  origine: "RECETTE_FINALE",
  titre: "Un texte qui commence par un tiret est refusé",
  description: "Étapes : uv run carnet ajouter -x\nObtenu : « option inconnue »\nGravité : mineur",
  attendu: "La note « -x » est ajoutée, ou le message explique comment l'écrire.",
  point: null,
  envoye_le: null,
};

/** Refus de la vérification finale : ce que le porteur lit avant de choisir. */
const DEFAUTS_BLOQUANTS: Retour[] = [
  {
    id: "re-perte",
    nature: "DEFAUT",
    origine: "RECETTE_FINALE",
    titre: "Exporter vers le fichier du carnet efface toutes les notes",
    description:
      "Étapes : uv run carnet exporter carnet.json\nObtenu : « Export terminé », toutes les notes ont disparu\nGravité : bloquant",
    attendu: "La commande refuse et les notes restent intactes.",
    point: null,
    envoye_le: null,
  },
  {
    id: "re-critere",
    nature: "DEFAUT",
    origine: "RECETTE_FINALE",
    titre: "20 ajouts lancés ensemble ne laissent que 7 notes",
    description:
      "Étapes : contrôle du critère par la vérification finale\nObtenu : 20 ajouts lancés ensemble ne laissent que 7 notes\nGravité : bloquant",
    attendu: "Le critère C2 est atteint.",
    point: null,
    envoye_le: null,
  },
];

const RETOURS: Retour[] = [
  {
    id: "re-export",
    nature: "DEFAUT",
    origine: "PORTEUR",
    titre: "L'export sur le fichier du carnet efface toutes les notes",
    description:
      "J'ai exporté vers le fichier du carnet lui-même : la commande annonce une réussite, mais toutes les notes ont disparu.",
    attendu: "L'export refuse d'écraser le carnet et les notes restent intactes.",
    point: "T4",
    envoye_le: null,
  },
  {
    id: "re-tri",
    nature: "AMELIORATION",
    origine: "PORTEUR",
    titre: "Trier la liste par date",
    description: "",
    attendu: "Une option de « lister » affiche les notes les plus récentes d'abord.",
    point: null,
    envoye_le: null,
  },
];

const PASSE: Passe = {
  id: "pa-finale",
  session_numero: "",
  numero: 1,
  type: "RECETTE_FINALE",
  agent_id: "ag-mistral-large",
  modele: "mistral-large",
  adaptateur: "moteur_neutre",
  acces: "mistral",
  etat: "TERMINEE",
  debut: ilYA(60 * 4),
  fin: ilYA(60 * 3 + 20),
  cout_eur: 0.61,
  jetons_entree: null,
  jetons_sortie: null,
  verdict: { valeur: "VALIDEE_AVEC_RESERVES", defauts: [] },
  motif_echec: null,
};

function livraison(scenario: ScenarioLivraison): Livraison | null {
  if (scenario === "termine") return null;
  const interrompue = scenario === "echec" || scenario === "modele-essai";
  const refusee = scenario === "refusee" || scenario === "correction";
  const taguee = scenario === "essais" || scenario === "iteration" || scenario === "cloture";
  return {
    numero: 1,
    etat: (
      {
        version: "TAG_A_CHOISIR",
        refusee: "TAG_A_CHOISIR",
        correction: "EN_ITERATION",
        echec: "RECETTE_FINALE",
        "modele-essai": "RECETTE_FINALE",
        essais: "EN_ESSAI",
        iteration: "EN_ITERATION",
        cloture: "CLOTUREE",
      } as const
    )[scenario],
    commit_sha: COMMIT,
    tag: taguee ? "v1.0.0" : null,
    tag_propose: "v1.0.0",
    tag_pose_le: taguee ? ilYA(60 * 2) : null,
    tag_pose_par: taguee ? "humain:porteur" : null,
    cree_le: ilYA(60 * 4),
    terminee_le: scenario === "cloture" ? ilYA(20) : null,
    message:
      scenario === "modele-essai"
        ? "Aucun modèle éprouvé n'est disponible. Le seul restant, qwen3-coder-next, vient d'être ajouté et n'a encore validé aucune session."
        : interrompue
          ? "Le quota de l'abonnement est épuisé."
          : null,
    escalade_id: ["version", "refusee", "echec", "modele-essai", "essais"].includes(scenario)
      ? "es-livraison"
      : null,
    essai_propose: scenario === "modele-essai" ? "qwen3-coder-next" : null,
    valide_par: scenario === "cloture" ? "humain:porteur" : null,
    rapport: interrompue
      ? null
      : refusee
        ? { ...RAPPORT, recette: { ...RAPPORT.recette, verdict: "REFUSEE" } }
        : RAPPORT,
    guide: interrompue ? [] : GUIDE,
    essais: !taguee
      ? {}
      : scenario === "cloture"
        ? Object.fromEntries(GUIDE.map((p) => [p.code, "CONFORME" as const]))
        : { T1: "CONFORME", T2: "CONFORME", T4: "DEFAUT" },
    retours: interrompue
      ? []
      : refusee
        ? DEFAUTS_BLOQUANTS.map((r) => ({
            ...r,
            envoye_le: scenario === "correction" ? ilYA(12) : null,
          }))
        : scenario === "version" || scenario === "cloture"
          ? [RESERVE]
          : [RESERVE, ...RETOURS].map((r) => ({
              ...r,
              envoye_le: scenario === "iteration" ? ilYA(12) : null,
            })),
  };
}

/** État modifiable de la livraison des maquettes. */
export interface EtatLivraisonFictif {
  lire: () => LivraisonProjet;
  preparer: () => void;
  noter: (point: string, resultat: ResultatEssai) => void;
  enregistrer: (id: string | null, saisie: SaisieRetour) => void;
  supprimer: (id: string) => void;
  decider: (choix: ChoixLivraison, tag?: string) => void;
}

export function creerLivraisonFictive(scenario: string): EtatLivraisonFictif {
  const concerne = estScenarioLivraison(scenario);
  const initiale = concerne ? livraison(scenario) : null;
  const etat: LivraisonProjet = {
    ouvrable: scenario === "termine",
    motif: concerne
      ? scenario === "termine"
        ? null
        : "Une livraison est déjà en préparation."
      : scenario === "vide"
        ? "Le projet n'a pas encore de plan exécuté."
        : "Des sessions du plan ne sont pas terminées.",
    courante: initiale ? structuredClone(initiale) : null,
    precedentes: [],
    passes: initiale ? [PASSE] : [],
  };
  let suivant = 1;
  const courante = (): Livraison => {
    if (!etat.courante) throw new ErreurApi("Aucune livraison n'est ouverte.", 409, true);
    return etat.courante;
  };
  return {
    lire: () => etat,
    preparer: () => {
      const base = livraison("version");
      if (!base) return;
      etat.ouvrable = false;
      etat.motif = "Une livraison est déjà en préparation.";
      etat.courante = {
        ...base,
        etat: "RECETTE_FINALE",
        rapport: null,
        guide: [],
        retours: [],
        tag_propose: null,
        escalade_id: null,
      };
      etat.passes = [{ ...PASSE, etat: "EN_COURS", fin: null, cout_eur: null, verdict: null }];
    },
    noter: (point, resultat) => {
      courante().essais[point] = resultat;
    },
    enregistrer: (id, saisie) => {
      const { retours } = courante();
      const existant = retours.find((r) => r.id === id);
      if (existant) Object.assign(existant, saisie);
      else {
        retours.push({
          ...saisie,
          id: `re-${String(suivant++)}`,
          origine: "PORTEUR",
          envoye_le: null,
        });
      }
    },
    supprimer: (id) => {
      const c = courante();
      c.retours = c.retours.filter((r) => r.id !== id);
    },
    decider: (choix, tag) => {
      const c = courante();
      const le = maintenant().toISOString();
      if (choix === "TAG") {
        const nom = tag ?? c.tag_propose ?? "";
        const refus = refusNomVersion(nom);
        if (refus !== null) throw new ErreurApi(refus, 409, true);
        Object.assign(c, {
          etat: "EN_ESSAI",
          tag: nom,
          tag_pose_le: le,
          tag_pose_par: "humain:porteur",
          escalade_id: "es-livraison-2",
        });
      } else if (choix === "VALIDER") {
        Object.assign(c, {
          etat: "CLOTUREE",
          terminee_le: le,
          valide_par: "humain:porteur",
          escalade_id: null,
        });
      } else if (choix === "RETOURS") {
        for (const r of c.retours) r.envoye_le ??= le;
        Object.assign(c, { etat: "EN_ITERATION", escalade_id: null });
      } else {
        Object.assign(c, { etat: "RECETTE_FINALE", escalade_id: null });
      }
    },
  };
}

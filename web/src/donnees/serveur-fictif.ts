/**
 * Serveur fictif des maquettes. `?serveur=` choisit la situation : `calme` (d'office), `a-jour`,
 * `en-cours`, `arret`, `coupee`, `echec`, `poste`. Code accepté : tous, sauf 000000.
 */
import type { ActionServeur, EtatServeur, NomAction } from "@/lib/gestion-serveur";

import { ErreurApi } from "./erreurs";
import type { Compte, SourceServeur } from "./gestion-serveur";
import { ilYA } from "./horloge";

const GO = 1024 ** 3;
const MO = 1024 ** 2;

const demandee = (): string =>
  typeof window === "undefined"
    ? "calme"
    : (new URLSearchParams(window.location.search).get("serveur") ?? "calme");

const HISTORIQUE: ActionServeur[] = [
  {
    id: "h1",
    action: "sauvegarder",
    demandeur: "automatique",
    debut: ilYA(7 * 60 + 12),
    fin: ilYA(7 * 60 + 9),
    resultat: "reussie",
    message: "Copie chiffrée, envoyée hors du serveur et relue.",
    etape: null,
    detail: null,
  },
  {
    id: "h2",
    action: "mettre-a-jour",
    demandeur: "porteur",
    debut: ilYA(3 * 1440 + 30),
    fin: ilYA(3 * 1440 + 19),
    resultat: "echouee",
    message:
      "Échec : un service ne démarre pas. Cadence tourne de nouveau dans sa version d'avant (4be1d20c77aa). Rien n'est perdu.",
    etape: null,
    detail: null,
  },
  {
    id: "h3",
    action: "essayer-restauration",
    demandeur: "automatique",
    debut: ilYA(4 * 1440 + 8),
    fin: ilYA(4 * 1440),
    resultat: "reussie",
    message: "La dernière copie se restaure, avec les mêmes données.",
    etape: null,
    detail: null,
  },
];

const EN_COURS: ActionServeur = {
  id: "a1",
  action: "mettre-a-jour",
  demandeur: "porteur",
  debut: ilYA(4),
  etape: "Construction du service (1 sur 2)",
  detail: "étape 7 sur 14",
  fin: null,
  resultat: "en-cours",
  message: null,
};

const NOMS = [
  "api",
  "worker",
  "web",
  "caddy",
  "postgres",
  "temporal",
  "temporal-ui",
  "passerelle-llm",
  "passerelle-tls",
  "prometheus",
  "alertmanager",
  "node-exporter",
  "docker-des-passes",
  "pare-feu",
];

function etatDeDepart(): EtatServeur {
  const genre = demandee();
  const base: EtatServeur = {
    gere: genre !== "poste",
    horloge: ilYA(0),
    releve_le: ilYA(0.5),
    version: "9c41e7d2ab30",
    version_du: ilYA(6 * 1440),
    disponible: genre === "a-jour" ? "9c41e7d2ab30" : "e07b5f1c6d48",
    disponible_le: ilYA(24),
    precedente: "4be1d20c77aa",
    precedente_le: ilYA(6 * 1440 + 40),
    services: NOMS.map((nom) => ({ nom, en_marche: genre !== "echec" || nom !== "temporal-ui" })),
    disque_total: 320 * GO,
    disque_libre: (genre === "echec" ? 9 : 214) * GO,
    memoire_totale: 24 * GO,
    memoire_disponible: 15.3 * GO,
    sauvegarde: {
      reglee: true,
      cle_gardee: genre !== "echec",
      reussie_le: ilYA(7 * 60 + 9),
      echec: genre === "echec",
      restauration_reussie_le: ilYA(4 * 1440),
      restauration_echec: false,
    },
    redemarrage_attendu: genre === "echec",
    operation_coupee: genre === "coupee" ? "mise-a-jour" : null,
    action: null,
    historique: HISTORIQUE,
  };
  if (genre === "en-cours") return { ...base, action: EN_COURS };
  if (genre === "arret")
    return {
      ...base,
      action: {
        ...EN_COURS,
        etape: "Arrêt court : les passes en cours continuent, la nouvelle version les reprendra",
        detail: null,
      },
    };
  const finie = (resultat: ActionServeur["resultat"], message: string): ActionServeur => ({
    ...EN_COURS,
    etape: null,
    detail: null,
    debut: ilYA(21),
    fin: ilYA(9),
    resultat,
    message,
  });
  if (genre === "coupee")
    return {
      ...base,
      action: finie(
        "interrompue",
        "Coupée à l'étape « Construction du service (1 sur 2) ». Elle peut être reprise ou annulée.",
      ),
    };
  if (genre === "echec") return { ...base, action: finie("echouee", HISTORIQUE[1]?.message ?? "") };
  if (genre === "a-jour")
    return { ...base, action: finie("reussie", "Version 9c41e7d2ab30 installée.") };
  return base;
}

let etat = etatDeDepart();
let lectures = 0;

const COMPTES: Compte[] = [
  {
    id: "c1",
    login: "porteur",
    role: "ADMIN",
    actif: true,
    categories: [],
    second_facteur_configure: true,
    derniere_connexion: ilYA(12),
  },
  {
    id: "c2",
    login: "relectrice",
    role: "RELECTEUR",
    actif: true,
    categories: ["SECURITE"],
    second_facteur_configure: true,
    derniere_connexion: ilYA(2 * 1440),
  },
  {
    id: "c3",
    login: "ancien-collegue",
    role: "RELECTEUR",
    actif: false,
    categories: [],
    second_facteur_configure: false,
    derniere_connexion: null,
  },
];
let comptes = COMPTES;

const MESSAGES: Record<NomAction, string> = {
  "mettre-a-jour": "Version e07b5f1c6d48 installée.",
  revenir: "Version 4be1d20c77aa et ses données remises.",
  reprendre: "L'opération coupée est terminée. Version e07b5f1c6d48.",
  annuler: "Cadence tourne dans sa version d'avant, 9c41e7d2ab30. Rien n'est perdu.",
  sauvegarder: "Copie chiffrée, envoyée hors du serveur et relue.",
  "essayer-restauration": "La dernière copie se restaure, avec les mêmes données.",
  "essayer-courriel":
    "Message accepté par votre relais. Vérifiez qu'il est arrivé, au besoin dans les indésirables.",
};

const attendre = () => new Promise((resoudre) => setTimeout(resoudre, 50));

async function verifier(code: string | null | undefined): Promise<void> {
  await attendre();
  if (!code || code === "000000")
    throw new ErreurApi("Code incorrect ou expiré. Il vous reste 4 essais.", 403, true);
}

export const serveurFictif: SourceServeur = {
  etat: async () => {
    await attendre();
    if (demandee() === "arret" && ++lectures > 1)
      throw new ErreurApi("Le serveur de Cadence ne répond pas.");
    const action = etat.action;
    // Une action demandée ici se termine à la lecture suivante.
    if (action?.resultat === "en-cours" && action.id === "demandee" && ++lectures > 1) {
      const finie: ActionServeur = {
        ...action,
        resultat: "reussie",
        etape: null,
        detail: null,
        fin: ilYA(0),
        message: MESSAGES[action.action as NomAction],
      };
      etat = {
        ...etat,
        action: finie,
        operation_coupee: null,
        historique: [finie, ...etat.historique],
      };
    }
    return etat;
  },
  mesures: async () => {
    await attendre();
    const usage = (service: string, moyenne: number, maximum: number, processeur: number) => ({
      service,
      memoire_moyenne: moyenne * MO,
      memoire_maximum: maximum * MO,
      processeur,
    });
    return {
      jours: 7,
      services: [
        usage("passerelle-llm", 890, 1420, 0.06),
        usage("worker", 410, 760, 0.11),
        usage("postgres", 320, 540, 0.04),
        usage("temporal", 260, 390, 0.05),
        usage("api", 190, 260, 0.03),
        usage("prometheus", 120, 180, 0.01),
        usage("caddy", 32, 48, 0),
      ],
      passe_maximum: 2.6 * GO,
      avis: "Une passe de plus tiendrait.",
      alertes: [
        {
          nom: "ServeurDisquePresquePlein",
          resume: "Le disque du serveur est presque plein",
          description: "Il reste moins de 15 % de place.",
          critique: false,
          active: demandee() === "echec",
          derniere_fois: ilYA(3 * 1440),
        },
      ],
    };
  },
  agir: async (action, code) => {
    await attendre();
    if (["mettre-a-jour", "revenir", "reprendre", "annuler"].includes(action)) await verifier(code);
    lectures = 0;
    etat = {
      ...etat,
      action: {
        ...EN_COURS,
        id: "demandee",
        action,
        debut: ilYA(0),
        etape: "Préparation",
        detail: null,
      },
    };
  },
  journaux: async (service) => {
    await attendre();
    return [
      `2026-12-07T09:28:11Z ${service} démarré`,
      "2026-12-07T09:28:12Z connexion à postgresql://cadence:***@postgres/cadence",
      '2026-12-07T09:29:40Z "GET /projets HTTP/1.1" 200',
      '2026-12-07T09:29:58Z "GET /auth/rappel?code=*** HTTP/1.1" 303',
    ].join("\n");
  },
  comptes: async () => {
    await attendre();
    return comptes;
  },
  ajouterCompte: async ({ login, role, code, categories }) => {
    await verifier(code);
    if (comptes.some((c) => c.login === login))
      throw new ErreurApi("Ce compte est déjà autorisé.", 409, true);
    comptes = [
      ...comptes,
      {
        id: `c${String(comptes.length + 1)}`,
        login,
        role,
        actif: true,
        categories: categories,
        second_facteur_configure: false,
        derniere_connexion: null,
      },
    ];
  },
  modifierCompte: async (id, corps) => {
    await attendre();
    if (corps.role === "ADMIN" || corps.actif) await verifier(corps.code);
    comptes = comptes.map((c) =>
      c.id === id ? { ...c, role: corps.role ?? c.role, actif: corps.actif ?? c.actif } : c,
    );
  },
};

/** Conversation des maquettes (session 33) : mêmes types que l'API, textes des exemples du porteur. */
import { etatDialogue, type EtatDialogue } from "./dialogue-fictif";
import {
  AIDE_QUESTION,
  QUESTIONS_FREQUENTES,
  type ActionPreparee,
  type ChoixAssistant,
  type Conversation,
  type Echange,
  type FragmentReponse,
  type QuestionPosee,
  type ReponseCadence,
} from "./dialogue";
import { maintenant } from "./horloge";
import type { Agent, Escalade, Projet, Session } from "./types";
import { formaterEuros } from "@/lib/format";

export interface DonneesDialogue {
  agents: Agent[];
  passerelleArretee?: boolean;
  projet: Projet | undefined;
  sessions: Session[];
  escalades: Escalade[];
}

const DOUBLER = "Double la limite de claude-abonnement";
const ACTION: NonNullable<ReponseCadence["suggestion"]>["action"] = {
  type: "RELEVER_LIMITE",
  limite: "QUOTA/claude-abonnement/usd_cli",
  montant: "50",
};
const REPRISE = "31 décembre à 9 h";
const LIBRE = "Quelles sessions pourraient avancer en parallèle ?";
const COUTS = { libelle: "Coûts", ecran: "COUTS", cle: null } as const;
const SESSION_11 = { libelle: "Session 11", ecran: "SESSION", cle: "11" } as const;

function reponse(valeurs: Partial<ReponseCadence>): ReponseCadence {
  return {
    provenance: "CALCUL",
    titre: null,
    texte: null,
    lignes: [],
    reprise: null,
    suite: null,
    avertissement: null,
    suggestion: null,
    bouton: null,
    sources: [],
    lu_le: maintenant().toISOString(),
    ...valeurs,
  };
}

const ligne = (titre: string, detail: string | null, alerte: string | null = null) => ({
  titre,
  detail,
  alerte,
  code: alerte !== null,
});

/** Les accès sont-ils arrêtés dans le jeu de données affiché derrière le panneau ? */
function accesArretes(): boolean {
  const etat = etatDialogue();
  return etat !== null && !["question", "refus", "action-faite"].includes(etat);
}

function calculee(
  frequente: NonNullable<QuestionPosee["frequente"]>,
  { projet, sessions, escalades }: DonneesDialogue,
): ReponseCadence {
  const suggestion = { libelle: DOUBLER, action: ACTION };
  const ouvertes = escalades.filter((e) => e.etat === "OUVERTE");
  switch (frequente) {
    case "AVANCEMENT": {
      const faites = sessions.filter((s) => s.etat === "FUSIONNEE").length;
      const utiles = sessions.filter((s) => s.etat !== "ABANDONNEE").length;
      return reponse({
        titre: `${String(faites)} sessions fusionnées sur ${String(utiles)}.`,
        lignes: sessions
          .filter((s) => !["FUSIONNEE", "ABANDONNEE", "PLANIFIEE"].includes(s.etat))
          .slice(0, 6)
          .map((s) => ligne(`Session ${s.numero}, ${s.nom}`, null)),
        sources: [{ libelle: "Plan", ecran: "PLAN", cle: null }],
      });
    }
    case "ARRET":
      return accesArretes()
        ? reponse({
            titre: "La session 11 attend un accès aux modèles.",
            texte: "Ces accès ont atteint leur limite :",
            lignes: [
              ligne(
                "claude-abonnement",
                "26,04 $ utilisés sur 25 $ cette semaine",
                "Limite atteinte",
              ),
              ligne(
                "mistral-vibe",
                "33,5 M de jetons utilisés sur 30 M de jetons ce mois-ci",
                "Limite atteinte",
              ),
            ],
            reprise: REPRISE,
            suggestion,
            sources: [COUTS, SESSION_11],
          })
        : reponse({ titre: "Rien n'est arrêté : Cadence travaille.", sources: [SESSION_11] });
    case "DEPENSES":
      return reponse({
        titre: `${formaterEuros(projet?.cout_mois_eur ?? 0)} ce mois-ci.`,
        texte: `Depuis le début du projet : ${formaterEuros(projet?.cout_engage_eur ?? 0)}.`,
        suite: "Vos abonnements sont comptés à part : ils ne sont pas facturés en plus.",
        sources: [COUTS],
      });
    case "A_FAIRE":
      return ouvertes.length > 0
        ? reponse({
            titre: `${String(ouvertes.length)} ${ouvertes.length > 1 ? "questions attendent" : "question attend"} votre réponse.`,
            lignes: ouvertes.slice(0, 5).map((e) => ligne(e.titre, null)),
            bouton: { libelle: "Ouvrir les escalades", ecran: "ESCALADES", cle: null },
          })
        : reponse({
            titre: "Aucune question n'attend votre réponse.",
            ...(accesArretes()
              ? {
                  texte:
                    "Le projet reprendra seul. Pour aller plus vite, relevez la limite d'un accès.",
                  reprise: REPRISE,
                  suggestion,
                }
              : {}),
            sources: [{ libelle: "Escalades", ecran: "ESCALADES", cle: null }],
          });
  }
}

const AIDE = reponse({
  provenance: "IA",
  texte: [
    "Il manque une clé pour tester le paiement en ligne. Voici ce que change chaque choix :",
    "- A. Fournir une clé de test : la session 09 reprend dès que la clé est enregistrée dans Réglages. Choisir A ne suffit pas, il faut aussi y saisir la clé.",
    "- B. Reporter la session 09 : les sessions 12 et 17 passent avant. La livraison prend environ deux jours de retard.",
    "- C. Retirer le paiement en ligne : la session 09 est abandonnée. Vos clients verront leurs factures sans pouvoir payer.",
    "L'agent recommande A.",
  ].join("\n"),
  suite: "La décision vous revient : répondez dans l'écran, je ne le fais pas à votre place.",
  avertissement: "N'écrivez jamais une clé dans cette conversation.",
  sources: [
    { libelle: "Cette question", ecran: "ESCALADE", cle: "es-paiement" },
    { libelle: "Session 09", ecran: "SESSION", cle: "09" },
  ],
});

const REFUS = reponse({
  provenance: "REGLE",
  titre: "Je ne peux pas approuver un plan.",
  texte: "Cette décision vous est réservée, et rien n'a été fait.",
  bouton: { libelle: "Lire et décider", ecran: "APPROBATION", cle: null },
});

const INCONNUE = reponse({
  provenance: "IA",
  texte: "Données fictives : seules les questions d'exemple ont une réponse.",
});

function relever(faite: boolean): ActionPreparee {
  return {
    id: "action-limite",
    type: "RELEVER_LIMITE",
    etat: faite ? "FAITE" : "PROPOSEE",
    carte: {
      titre: "Relever la limite",
      cible: "claude-abonnement",
      avant: { valeur: "25 $", precision: "par semaine" },
      apres: { valeur: "50 $", precision: "par semaine" },
      effets: [
        "La session 11 pourra repartir : Cadence vérifie la reprise après votre confirmation.",
        "Nouvel arrêt à 50 $ : il restera 23,96 $ jusqu'au 31 décembre.",
        "Votre forfait chez votre fournisseur ne change pas.",
      ],
    },
    resultat: faite ? "Limite à 50 $ par semaine." : null,
    suivi: faite ? { etat: "REPRISE", message: "La session 11 a repris à 10 h 30." } : null,
  };
}

let echanges: Echange[] | null = null;
let plafond = 2;
let modeleChoisi: string | null = null;
const ACCES_ASSISTANT = "mistral";
/** Coût maximal d'une question ; un modèle absent d'ici a un coût inconnu. */
const COUTS_MAX: Record<string, string> = {
  "devstral-medium": "0.014800",
  "mistral-large": "0.017100",
  "mistral-small-2603": "0.004100",
  "mistral-5-nano": "0.006200",
  "mistral-5-flash": "0.012600",
  "mistral-large-4": "0.021400",
};

/** Une ligne par modèle de la clé d'API : le nom principal répond pour tous ses noms. */
function choixAssistant(agents: Agent[], arretee = false): ChoixAssistant[] {
  const siens = agents.filter(
    (a) => a.type_acces === "CLE_API" && a.acces.includes(ACCES_ASSISTANT),
  );
  return siens
    .filter((a) => a.modele === a.nom_principal)
    .map((a) => {
      const noms = siens.filter((b) => b.nom_principal === a.nom_principal);
      const attend = a.en_attente.includes(ACCES_ASSISTANT);
      return {
        modele: a.modele,
        autres_noms: a.autres_noms,
        acces: ACCES_ASSISTANT,
        niveau_developpement: a.mesure ? a.niveau_developpement : null,
        niveau_recette: a.mesure ? a.niveau_recette : null,
        cout_max_eur: COUTS_MAX[a.modele] ?? null,
        exclu: noms.every((b) => b.exclu),
        raison: arretee ? "La passerelle ne répond pas" : attend ? "Pas encore en service" : null,
        selectionnable: true,
      };
    })
    .sort(
      (a, b) =>
        Number(a.raison !== null) - Number(b.raison !== null) ||
        Number(a.cout_max_eur ?? Infinity) - Number(b.cout_max_eur ?? Infinity),
    );
}

function ajouter(
  texte: string,
  contenu: { reponse?: ReponseCadence; action?: ActionPreparee; etat?: Echange["etat"] },
): Echange {
  const echange: Echange = {
    id: `echange-${String((echanges?.length ?? 0) + 1)}`,
    question: texte,
    etat: contenu.etat ?? "TERMINE",
    reponse: contenu.reponse ?? null,
    action: contenu.action ?? null,
    cree_le: maintenant().toISOString(),
  };
  echanges = [...(echanges ?? []), echange];
  return echange;
}

function repondre(question: QuestionPosee, donnees: DonneesDialogue): Echange {
  const { texte } = question;
  const frequente =
    question.frequente ?? QUESTIONS_FREQUENTES.find((q) => q.texte === texte)?.frequente;
  if (frequente) return ajouter(texte, { reponse: calculee(frequente, donnees) });
  if (question.action || /limite/i.test(texte)) return ajouter(texte, { action: relever(false) });
  if (texte === AIDE_QUESTION) return ajouter(texte, { reponse: AIDE });
  if (/approuve|accepte|fusionne/i.test(texte)) return ajouter(texte, { reponse: REFUS });
  return ajouter(texte, { reponse: INCONNUE });
}

function commencer(etat: EtatDialogue | null, donnees: DonneesDialogue): void {
  echanges = [];
  switch (etat) {
    case "arret":
    case "sans-acces":
      repondre({ texte: "Pourquoi c'est arrêté ?" }, donnees);
      break;
    case "action":
      repondre({ texte: "Double la limite de Claude" }, donnees);
      break;
    case "action-faite":
      ajouter("Double la limite de Claude", { action: relever(true) });
      break;
    case "question":
      repondre({ texte: AIDE_QUESTION }, donnees);
      break;
    case "refus":
      repondre({ texte: "Approuve le plan" }, donnees);
      break;
    case "attente":
      ajouter(LIBRE, { etat: "EN_COURS" });
      break;
    case "erreur":
      ajouter(LIBRE, { etat: "ERREUR" });
      break;
    default:
  }
}

const PASSERELLE_ARRETEE: Conversation["texte_libre"] = {
  disponible: false,
  titre: "Questions libres indisponibles",
  motif:
    "La passerelle des clés d'API ne répond pas : aucun modèle ne peut répondre pour l'instant. Les questions fréquentes restent disponibles.",
};

function texteLibre(choix: ChoixAssistant[]): Conversation["texte_libre"] {
  const permis = choix.filter((c) => !c.exclu && c.raison === null).map((c) => c.modele);
  switch (etatDialogue()) {
    case "plafond":
      return {
        disponible: false,
        titre: "Plafond de l'assistant atteint",
        motif:
          "2 € dépensés sur 2 € ce mois-ci. Vous pourrez de nouveau écrire vos questions le 1er janvier, ou plus tôt en relevant ce plafond dans Réglages.",
      };
    case "sans-acces":
      return {
        disponible: false,
        titre: "Questions libres indisponibles",
        motif:
          "La clé d'API utilisée par l'assistant a atteint sa limite. Retour prévu le 1er janvier.",
      };
    default:
      if (modeleChoisi === null && permis.length === 0)
        return {
          disponible: false,
          titre: "Questions libres indisponibles",
          motif: `Vous avez exclu ${choix.map((c) => `« ${c.modele} »`).join(", ")}, et aucun autre modèle ne peut répondre. Pour l'utiliser seulement ici, choisissez-le dans Réglages, section Assistant.`,
        };
      return {
        disponible: true,
        titre: null,
        motif: null,
        acces: "mistral",
        modele: modeleChoisi ?? permis[0] ?? null,
        remplacant: modeleChoisi === null ? (permis[1] ?? null) : null,
      };
  }
}

export const conversationFictive = {
  lire(donnees: DonneesDialogue): Conversation {
    if (echanges === null) commencer(etatDialogue(), donnees);
    const choix = choixAssistant(donnees.agents, donnees.passerelleArretee);
    const enPanne = ["plafond", "sans-acces"].includes(etatDialogue() ?? "");
    return {
      echanges: echanges ?? [],
      texte_libre: donnees.passerelleArretee ? PASSERELLE_ARRETEE : texteLibre(choix),
      modele_choisi: modeleChoisi,
      modeles_possibles: choix.map((c) => c.modele),
      choix,
      automatique: enPanne
        ? null
        : (choix.find((c) => !c.exclu && c.raison === null)?.modele ?? null),
      plafond_eur: String(plafond),
      depense_eur: etatDialogue() === "plafond" ? "2.00" : "0.12",
      conservation_jours: 30,
    };
  },
  poser(
    question: QuestionPosee,
    donnees: DonneesDialogue,
    surFragment: (f: FragmentReponse) => void,
  ): Echange {
    const echange = repondre(question, donnees);
    const texte = echange.reponse?.provenance === "IA" ? echange.reponse.texte : null;
    if (texte) surFragment({ type: "TEXTE", texte, echange: null });
    return echange;
  },
  /** Rend l'action telle qu'elle est après le geste. */
  agir(actionId: string, etat: "FAITE" | "ANNULEE"): ActionPreparee | undefined {
    const visee = echanges?.find((e) => e.action?.id === actionId);
    if (!visee) return undefined;
    visee.action = etat === "FAITE" ? relever(true) : { ...relever(false), etat };
    return visee.action;
  },
  effacer(): void {
    echanges = [];
  },
  choisir(modele: string | null): void {
    modeleChoisi = modele;
  },
  regler(plafondEur: number): void {
    plafond = plafondEur;
  },
  /** Repart de l'état demandé par l'URL (tests). */
  oublier(): void {
    echanges = null;
    plafond = 2;
    modeleChoisi = null;
  },
};

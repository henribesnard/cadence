import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Inbox } from "lucide-react";
import { describe, expect, it, vi } from "vitest";

import { api } from "@/donnees/api";
import { JalonsDuPlan } from "@/composants/metier/jalons";
import { creerJeu } from "@/donnees/fictives";
import { ErreurApi } from "@/donnees/erreurs";
import { ETATS_SESSION, type Jalon } from "@/donnees/types";
import { ETATS } from "@/lib/etats";
import { rendre } from "@/test/rendu";

import { BadgeEtat } from "./badge-etat";
import {
  AvisReponseEnAttente,
  CarteEscalade,
  ContexteEscalade,
  FormulaireReponse,
} from "./escalades";
import { EtatErreur, EtatVide } from "./etats-ecran";
import { BarreAvancement, JaugeBudget } from "./jauges";
import { CartePasse } from "./passes";
import { BandeauProtection, ProtectionDepot } from "./protection";
import { TableauFiltrable } from "./tableau-filtrable";
import { Depense } from "./valeurs";

const jeu = creerJeu("nominal");
const escalade = jeu.escalades.find((e) => e.id === "es-paiement")!;
const LEVE = {
  etat: "LEVE" as const,
  moteur_joignable: true,
  pause: false,
  arret_urgence: false,
};

describe("BadgeEtat", () => {
  it.each([...ETATS_SESSION])("%s : libellé, icône et couleur", async (etat) => {
    await rendre(
      <div data-testid="racine-test">
        <BadgeEtat etat={etat} />
      </div>,
    );
    const badge = screen.getByText(ETATS[etat].libelle).closest("[data-etat]")!;
    expect(badge).toHaveAttribute("data-etat", etat);
    expect(badge.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(badge.className).toContain(`bg-${ETATS[etat].jeton}-fond`);
  });
  it("garde le libellé complet pour les lecteurs d'écran en version courte", async () => {
    await rendre(
      <div data-testid="racine-test">
        <BadgeEtat etat="BLOQUEE" court />
      </div>,
    );
    expect(screen.getByText("Bloquée — vous êtes attendu")).toHaveClass("sr-only");
  });
});

describe("FormulaireReponse", () => {
  // La navigation aux flèches entre options est vérifiée dans un vrai navigateur (e2e).
  it("présélectionne la recommandation, change d'option et envoie", async () => {
    const utilisateur = userEvent.setup();
    const onRepondre = vi.fn();
    await rendre(
      <div data-testid="racine-test">
        <FormulaireReponse escalade={escalade} enCours={false} onRepondre={onRepondre} />
      </div>,
    );
    const groupe = screen.getByRole("radiogroup", { name: escalade.question });
    const options = within(groupe).getAllByRole("radio");
    expect(options).toHaveLength(3);
    expect(options[0]).toBeChecked();
    expect(screen.getByText("Recommandée")).toBeInTheDocument();

    await utilisateur.click(options[1]!);
    expect(options[1]).toBeChecked();

    await utilisateur.type(
      screen.getByLabelText(/Précision ou autre réponse/),
      "  Après la session 12.  ",
    );
    await utilisateur.click(screen.getByRole("button", { name: "Envoyer la réponse" }));
    expect(onRepondre).toHaveBeenCalledWith({ option: "B", commentaire: "Après la session 12." });
  });
});

describe("FormulaireReponse : relever une limite (RP-23)", () => {
  const budget = jeu.escalades.find((e) => e.id === "es-budget")!;

  it("préremplit, montre avant et après, et n'envoie qu'après confirmation", async () => {
    const utilisateur = userEvent.setup();
    const onRepondre = vi.fn();
    await rendre(
      <div data-testid="racine-test">
        <FormulaireReponse escalade={budget} enCours={false} onRepondre={onRepondre} />
      </div>,
    );
    expect(screen.getByText(/Un commentaire ne change aucune limite/)).toBeVisible();
    await utilisateur.click(screen.getAllByRole("radio")[0]!);
    const champ = screen.getByLabelText("Nouvelle limite");
    expect(champ).toHaveValue("380");
    expect(screen.getByText(/^380,00\s€, × 1,52 par rapport à 250,00\s€$/)).toBeVisible();

    await utilisateur.clear(champ);
    await utilisateur.click(screen.getByRole("button", { name: "Relever la limite…" }));
    expect(screen.getByText("Indiquez la nouvelle valeur.")).toBeVisible();
    await utilisateur.type(champ, "100");
    expect(champ).toHaveAttribute("aria-invalid", "true");
    await utilisateur.clear(champ);
    await utilisateur.type(champ, "400,50");
    await utilisateur.click(screen.getByRole("button", { name: "Relever la limite…" }));
    expect(screen.getByText(/Relever la limite de/)).toHaveTextContent(/250,00.*400,50/);
    expect(onRepondre).not.toHaveBeenCalled();

    await utilisateur.click(screen.getByRole("button", { name: "Confirmer et reprendre" }));
    expect(onRepondre).toHaveBeenCalledWith({
      option: "A",
      commentaire: "",
      limite: { nouvelle: 400.5, vue: 250 },
    });
  });

  it("dit pourquoi et n'envoie rien quand la limite n'existe plus", async () => {
    const utilisateur = userEvent.setup();
    const onRepondre = vi.fn();
    await rendre(
      <div data-testid="racine-test">
        <FormulaireReponse
          escalade={{ ...budget, limite: null }}
          enCours={false}
          onRepondre={onRepondre}
        />
      </div>,
    );
    await utilisateur.click(screen.getAllByRole("radio")[0]!);
    expect(screen.getByText(/n'existe plus dans Réglages/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Envoyer la réponse" })).toBeDisabled();
  });
});

describe("FormulaireReponse : réponse libre", () => {
  it("permet de ne retenir aucune option et exige alors un texte", async () => {
    const utilisateur = userEvent.setup();
    const onRepondre = vi.fn();
    await rendre(
      <div data-testid="racine-test">
        <FormulaireReponse escalade={escalade} enCours={false} onRepondre={onRepondre} />
      </div>,
    );
    await utilisateur.click(screen.getByRole("button", { name: /Ne retenir aucune option/ }));
    expect(screen.getByText("aucune")).toBeInTheDocument();
    await utilisateur.click(screen.getByRole("button", { name: "Envoyer la réponse" }));
    expect(onRepondre).not.toHaveBeenCalled();
    const champ = screen.getByLabelText(/Précision ou autre réponse/);
    expect(champ).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Choisissez une option ou écrivez votre réponse.")).toBeVisible();

    await utilisateur.type(champ, "Ni l'un ni l'autre : on attend le juriste.");
    await utilisateur.click(screen.getByRole("button", { name: "Envoyer la réponse" }));
    expect(onRepondre).toHaveBeenCalledWith({
      option: null,
      commentaire: "Ni l'un ni l'autre : on attend le juriste.",
    });
  });

  it("question sans option : un seul champ de réponse, recommandation en texte", async () => {
    const utilisateur = userEvent.setup();
    const onRepondre = vi.fn();
    const ouverte = {
      ...escalade,
      options: [],
      recommandation: "",
      recommandation_detail: "Attendre le retour du juriste.",
    };
    await rendre(
      <div data-testid="racine-test">
        <FormulaireReponse escalade={ouverte} enCours={false} onRepondre={onRepondre} />
      </div>,
    );
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
    expect(screen.getByText("Attendre le retour du juriste.")).toBeInTheDocument();
    await utilisateur.type(screen.getByLabelText("Votre réponse"), "D'accord.");
    await utilisateur.click(screen.getByRole("button", { name: "Envoyer la réponse" }));
    expect(onRepondre).toHaveBeenCalledWith({ option: null, commentaire: "D'accord." });
  });
});

describe("FormulaireReponse : commentaire joint à une validation (réserve R1 de S-29)", () => {
  it("prévient que la livraison ne sera pas clôturée tout de suite", async () => {
    const utilisateur = userEvent.setup();
    const livraison = {
      ...escalade,
      categorie: "LIVRAISON" as const,
      options: [
        { code: "A", titre: "Valider la livraison", consequences: "" },
        { code: "B", titre: "Envoyer mes retours", consequences: "" },
      ],
      recommandation: "A",
    };
    await rendre(
      <div data-testid="racine-test">
        <FormulaireReponse escalade={livraison} enCours={false} onRepondre={vi.fn()} />
      </div>,
    );
    const avertissement = /ne sera pas clôturée tout de suite/;
    expect(screen.queryByText(avertissement)).not.toBeInTheDocument();
    await utilisateur.type(screen.getByLabelText(/Précision ou autre réponse/), "Très bien");
    expect(screen.getByText(avertissement)).toBeVisible();
    await utilisateur.click(screen.getAllByRole("radio")[1]!);
    expect(screen.queryByText(avertissement)).not.toBeInTheDocument();
  });
});

describe("FormulaireReponse : renvoi du plan avec un motif obligatoire (RP-4)", () => {
  it("ne coche rien d'avance et n'envoie pas le renvoi sans motif", async () => {
    const utilisateur = userEvent.setup();
    const onRepondre = vi.fn();
    await rendre(
      <div data-testid="racine-test">
        <FormulaireReponse
          escalade={creerJeu("revision").escalades[0]!}
          enCours={false}
          onRepondre={onRepondre}
        />
      </div>,
    );
    const options = screen.getAllByRole("radio");
    for (const option of options) expect(option).not.toBeChecked();
    await utilisateur.click(options[2]!);
    await utilisateur.click(screen.getByRole("button", { name: "Envoyer la réponse" }));
    expect(onRepondre).not.toHaveBeenCalled();
    expect(screen.getByText(/Écrivez le motif/)).toBeVisible();
    const motif = screen.getByLabelText("Motif (obligatoire)");
    expect(motif).toBeInvalid();
    await utilisateur.type(motif, "Regroupe les sessions 02 et 03.");
    await utilisateur.click(screen.getByRole("button", { name: "Envoyer la réponse" }));
    expect(onRepondre).toHaveBeenCalledWith({
      option: "C",
      commentaire: "Regroupe les sessions 02 et 03.",
    });
  });
});

describe("ProtectionDepot (RP-3)", () => {
  const [enPlace] = jeu.projets;
  const [aRevoir] = creerJeu("revision").projets;

  it("dit au porteur qu'il ne peut plus pousser sur main", async () => {
    await rendre(
      <div data-testid="racine-test">
        <ProtectionDepot projet={enPlace!} />
        <BandeauProtection projet={enPlace!} />
      </div>,
    );
    expect(screen.getByText(/Vous ne pouvez plus pousser directement/)).toBeVisible();
    // Rien à faire : pas de bandeau sur l'accueil.
    expect(screen.queryByRole("link", { name: "Voir quoi faire" })).not.toBeInTheDocument();
  });

  it("explique l'échec, l'action à faire, et permet de vérifier de nouveau", async () => {
    const utilisateur = userEvent.setup();
    const verifier = vi.spyOn(api, "verifierProtection").mockResolvedValue({ demarree: true });
    await rendre(
      <div data-testid="racine-test">
        <BandeauProtection projet={aRevoir!} />
        <ProtectionDepot projet={aRevoir!} />
      </div>,
    );
    expect(screen.getByRole("link", { name: "Voir quoi faire" })).toHaveAttribute(
      "href",
      "/reglages#protection",
    );
    expect(screen.getByText(/est désactivée/)).toBeVisible();
    expect(screen.getByText(/réactivez ou supprimez les règles/)).toBeVisible();
    await utilisateur.click(screen.getByRole("button", { name: "Vérifier de nouveau" }));
    expect(verifier).toHaveBeenCalledOnce();
    expect(await screen.findByText(/Vérification lancée/)).toBeVisible();
    verifier.mockRestore();
  });
});

describe("JalonsDuPlan (RP-19)", () => {
  it("lève un jalon après confirmation seulement, et dit ce qui démarre", async () => {
    const utilisateur = userEvent.setup();
    const { jalons, sessions } = creerJeu("jalon");
    const lever = vi.spyOn(api, "leverJalon").mockResolvedValue({
      ...jalons[0]!,
      etat: "LEVE",
      moteur_joignable: true,
      pause: false,
      arret_urgence: false,
    });
    await rendre(
      <div data-testid="racine-test">
        <JalonsDuPlan jalons={jalons} sessions={sessions} />
      </div>,
    );
    const carte = screen.getByRole("article", { name: jalons[0]!.libelle });
    expect(carte).toHaveTextContent("Attend votre action");
    expect(carte).toHaveTextContent("09 Paiement en ligne");

    await utilisateur.click(screen.getByRole("button", { name: "Lever le jalon H01" }));
    const dialogue = screen.getByRole("alertdialog", { name: "Lever le jalon H01 ?" });
    expect(dialogue).toHaveTextContent("Compte de test du prestataire de paiement");
    expect(dialogue).toHaveTextContent("La session 09 pourra démarrer.");
    await utilisateur.click(screen.getByRole("button", { name: "Pas encore" }));
    expect(lever).not.toHaveBeenCalled();

    await utilisateur.click(screen.getByRole("button", { name: "Lever le jalon H01" }));
    await utilisateur.click(screen.getByRole("button", { name: "C'est fait, lever le jalon" }));
    expect(lever).toHaveBeenCalledExactlyOnceWith("ja-h01");
    expect(
      await screen.findByText(/Jalon H01 levé\. La session 09 pourra démarrer\./),
    ).toBeVisible();
    lever.mockRestore();
  });

  it.each([
    [
      "moteur arrêté : le jalon est levé, et le message le dit",
      (jalon: Jalon) => Promise.resolve({ ...jalon, ...LEVE, moteur_joignable: false }),
      /Jalon H01 levé\. Le moteur de Cadence ne répond pas.*cinq minutes.*La session 09 pourra démarrer\. Vous n'avez rien à refaire\./,
    ],
    [
      "projet en pause : rien ne démarre avant sa reprise (RL-8)",
      (jalon: Jalon) => Promise.resolve({ ...jalon, ...LEVE, pause: true }),
      /^Jalon H01 levé\. Le projet est en pause : la session 09 pourra démarrer quand vous l'aurez repris\.$/,
    ],
    [
      "arrêt d'urgence : rien ne démarre avant qu'il soit levé (RL-8)",
      (jalon: Jalon) => Promise.resolve({ ...jalon, ...LEVE, pause: true, arret_urgence: true }),
      /^Jalon H01 levé\. Le projet est en arrêt d'urgence : la session 09 pourra démarrer quand vous aurez levé l'arrêt\.$/,
    ],
    [
      "réponse perdue : rien n'est affirmé",
      () => Promise.reject(new ErreurApi("Le serveur de Cadence n'a pas pu répondre.")),
      /Levée du jalon H01 non confirmée : .*recommencer sans risque/,
    ],
  ])("%s", async (_cas, reponse, message) => {
    const utilisateur = userEvent.setup();
    const { jalons, sessions } = creerJeu("jalon");
    const lever = vi.spyOn(api, "leverJalon").mockImplementation(() => reponse(jalons[0]!));
    await rendre(
      <div data-testid="racine-test">
        <JalonsDuPlan jalons={jalons} sessions={sessions} />
      </div>,
    );
    await utilisateur.click(screen.getByRole("button", { name: "Lever le jalon H01" }));
    await utilisateur.click(screen.getByRole("button", { name: "C'est fait, lever le jalon" }));
    expect(await screen.findByText(message)).toBeVisible();
    expect(screen.queryByText(/non levé/)).toBeNull();
    lever.mockRestore();
  });
});

describe("CarteEscalade", () => {
  it("dit qu'une notification n'est pas partie", async () => {
    const notification = {
      etat: "NON_CONFIGUREE" as const,
      immediate: true,
      prevue_le: null,
      canaux: [],
      envois: [],
    };
    await rendre(
      <div data-testid="racine-test">
        <CarteEscalade escalade={{ ...escalade, notification }} />
      </div>,
    );
    expect(screen.getByText(/aucun canal n'est configuré/)).toBeVisible();
  });

  it("montre tout le contexte à la réponse, un résumé propre sur la carte (RP-18)", async () => {
    const contexte = ["Bloquée.", "Fichiers :", "- `a.py`", "- `b.py`", "- `c.py`", "Et après ?"];
    await rendre(
      <div data-testid="racine-test">
        <CarteEscalade escalade={{ ...escalade, contexte }} />
        <section aria-label="Complet">
          <ContexteEscalade lignes={contexte} />
        </section>
      </div>,
    );
    const carte = screen.getByRole("article", { name: escalade.titre });
    expect(within(carte).getByText(/et 1 autre/)).toBeVisible();
    expect(within(carte).getByText(/Contexte complet sur l'écran de réponse/)).toBeVisible();
    const complet = screen.getByRole("region", { name: "Complet" });
    expect(within(complet).getAllByRole("listitem")).toHaveLength(3);
    expect(within(complet).getByText("Et après ?")).toBeVisible();
  });

  it("donne le contexte en trois lignes et un lien de réponse explicite", async () => {
    await rendre(
      <div data-testid="racine-test">
        <CarteEscalade escalade={escalade} />
      </div>,
    );
    const carte = screen.getByRole("article", { name: escalade.titre });
    expect(within(carte).getAllByRole("listitem")).toHaveLength(3);
    expect(
      within(carte).getByRole("link", { name: /^Répondre\s*: Il manque la clé/ }),
    ).toHaveAttribute("href", "/escalades/es-paiement");
  });
});

describe("JaugeBudget", () => {
  it("annonce le niveau atteint", async () => {
    await rendre(
      <div data-testid="racine-test">
        <JaugeBudget libelle="Ce mois-ci" consomme={281.4} plafond={250} />
      </div>,
    );
    const jauge = screen.getByRole("meter", { name: "Ce mois-ci" });
    expect(jauge.getAttribute("aria-valuetext")).toMatch(/Budget atteint\s: lancements suspendus/);
  });

  it("sans plafond : consommation seule, jamais « budget atteint »", async () => {
    await rendre(
      <div data-testid="racine-test">
        <JaugeBudget libelle="Total du projet" consomme={0.7} plafond={null} />
      </div>,
    );
    expect(screen.queryByRole("meter")).toBeNull();
    expect(screen.queryByText(/Budget atteint/)).toBeNull();
    expect(screen.getByText(/aucun plafond/)).toBeInTheDocument();
    expect(
      screen.getByText("Aucun plafond fixé : ce budget ne suspend aucun lancement."),
    ).toBeInTheDocument();
  });

  it("plafond de 0 € fixé : reste un plafond (budget atteint dès la première dépense)", async () => {
    await rendre(
      <div data-testid="racine-test">
        <JaugeBudget libelle="Total du projet" consomme={0.7} plafond={0} />
      </div>,
    );
    expect(screen.getByRole("meter").getAttribute("aria-valuetext")).toMatch(/Budget atteint/);
  });
});

describe("BarreAvancement", () => {
  it("décrit la répartition par état", async () => {
    await rendre(
      <div data-testid="racine-test">
        <BarreAvancement sessions={jeu.sessions} />
      </div>,
    );
    expect(screen.getByRole("img").getAttribute("aria-label")).toMatch(
      /^Avancement : 6 sessions fusionnées sur 19\./,
    );
  });
});

describe("CartePasse", () => {
  it("dit pourquoi une passe ouverte n'est pas encore partie", async () => {
    const passe = { ...jeu.passes[0]!, etat: "EN_COURS" as const, fin: null, verdict: null };
    const attente = "Celle-ci partira seule.";
    await rendre(
      <div data-testid="racine-test">
        <CartePasse passe={{ ...passe, attente }} agent={undefined} />
      </div>,
    );
    expect(screen.getByText("En attente")).toBeInTheDocument();
    expect(screen.getByText(attente)).toBeInTheDocument();
    expect(screen.queryByText("En cours")).not.toBeInTheDocument();
  });

  it("affiche agent, durée, coût et verdict", async () => {
    const passe = jeu.passes.find((p) => p.session_numero === "08" && p.type === "RECETTE")!;
    await rendre(
      <div data-testid="racine-test">
        <CartePasse passe={passe} agent={jeu.agents.find((a) => a.id === passe.agent_id)} />
      </div>,
    );
    expect(screen.getByText("Claude Code (abonnement)")).toBeInTheDocument();
    expect(screen.getByText("41 min")).toBeInTheDocument();
    expect(screen.getByText(/^1,90\s€$/)).toBeInTheDocument();
    expect(screen.getByText("Recette refusée : 2 défauts bloquants")).toBeInTheDocument();
  });

  it("dit « non mesurée » pour un abonnement sans mesure, « À mesurer » en cours (D-P5-2)", async () => {
    const passe = {
      ...jeu.passes.find((p) => p.session_numero === "08" && p.type === "RECETTE")!,
      cout_eur: 0,
      consommation: null,
      abonnement: true,
    };
    await rendre(
      <div data-testid="racine-test">
        <CartePasse passe={passe} agent={undefined} />
        <CartePasse passe={{ ...passe, id: "x", fin: null, etat: "EN_COURS" }} agent={undefined} />
      </div>,
    );
    expect(screen.getByText("non mesurée")).toBeInTheDocument();
    expect(screen.getByText("À mesurer")).toBeInTheDocument();
    expect(screen.queryByText(/0,00/)).toBeNull();
  });

  it("dit pourquoi une passe terminée a été rejetée (D-P4-3)", async () => {
    const passe = {
      ...jeu.passes.find((p) => p.session_numero === "08" && p.type === "DEVELOPPEMENT")!,
      motifs_rejet: ["RG-08 : 3 test(s) avant, 2 après"],
    };
    await rendre(
      <div data-testid="racine-test">
        <CartePasse passe={passe} agent={undefined} />
      </div>,
    );
    expect(screen.getByText("Rejetée")).toBeInTheDocument();
    expect(screen.queryByText("PR prête")).not.toBeInTheDocument();
    expect(screen.getByText("RG-08 : 3 test(s) avant, 2 après")).toBeInTheDocument();
  });
});

describe("Depense", () => {
  const abonnement = [{ valeur: 0.4553, unite: "usd_cli" }];

  it("affiche la consommation d'un abonnement au lieu de 0,00 € (I11, V4)", async () => {
    await rendre(
      <div data-testid="racine-test">
        <Depense eur={0} consommations={abonnement} />
      </div>,
    );
    expect(screen.getByTestId("racine-test")).toHaveTextContent(
      /^0,46\s\$ indicatifs \(abonnement\)$/,
    );
  });

  it("écrit toujours deux décimales, « non mesurée » plutôt que 0 (I14, D-P5-2)", async () => {
    await rendre(
      <div data-testid="racine-test">
        <Depense
          eur={0}
          consommations={[
            { valeur: 0.5, unite: "usd_cli" },
            { valeur: null, unite: null },
          ]}
        />
      </div>,
    );
    expect(screen.getByTestId("racine-test")).toHaveTextContent(
      /^0,50\s\$ indicatifs \+ non mesurée/,
    );
  });

  it("garde les euros à part, et seuls sans abonnement", async () => {
    await rendre(
      <div data-testid="racine-test">
        <Depense eur={1.5} consommations={abonnement} />
        <p>
          <Depense eur={0} consommations={[]} />
        </p>
      </div>,
    );
    expect(screen.getByText(/^1,50\s€ \+/)).toBeInTheDocument();
    expect(screen.getByText(/^0,00\s€$/)).toBeInTheDocument();
  });
});

describe("TableauFiltrable", () => {
  const lignes = [
    { id: "a", nom: "Bravo", groupe: "x", n: 2 },
    { id: "b", nom: "Alpha", groupe: "y", n: 3 },
    { id: "c", nom: "Charlie", groupe: "x", n: 1 },
  ];
  const props = {
    libelle: "Essai",
    lignes,
    cle: (l: (typeof lignes)[number]) => l.id,
    texteRecherche: (l: (typeof lignes)[number]) => l.nom,
    colonnes: [
      {
        id: "nom",
        titre: "Nom",
        rendu: (l: (typeof lignes)[number]) => l.nom,
        tri: (l: (typeof lignes)[number]) => l.nom,
      },
    ],
    carte: (l: (typeof lignes)[number]) => l.nom,
  };

  it("recherche, trie et ouvre une ligne au clavier", async () => {
    const utilisateur = userEvent.setup();
    const onOuvrir = vi.fn();
    await rendre(
      <div data-testid="racine-test">
        <TableauFiltrable {...props} onOuvrir={onOuvrir} />
      </div>,
    );
    const tableau = screen.getByRole("table");
    const noms = () =>
      within(tableau)
        .getAllByRole("row")
        .slice(1)
        .map((r) => r.textContent);
    expect(noms()).toEqual(["Bravo", "Alpha", "Charlie"]);

    await utilisateur.click(within(tableau).getByRole("button", { name: /Nom/ }));
    expect(noms()).toEqual(["Alpha", "Bravo", "Charlie"]);
    expect(within(tableau).getByRole("columnheader")).toHaveAttribute("aria-sort", "ascending");

    await utilisateur.type(screen.getByRole("searchbox"), "char");
    expect(noms()).toEqual(["Charlie"]);
    expect(screen.getByText("1 sur 3")).toBeInTheDocument();

    within(tableau).getAllByRole("row")[1]!.focus();
    await utilisateur.keyboard("{Enter}");
    expect(onOuvrir).toHaveBeenCalledWith(lignes[2]);
  });

  it("dit quoi faire quand rien ne correspond", async () => {
    const utilisateur = userEvent.setup();
    await rendre(
      <div data-testid="racine-test">
        <TableauFiltrable {...props} />
      </div>,
    );
    await utilisateur.type(screen.getByRole("searchbox"), "zzz");
    expect(screen.getByText("Aucun résultat")).toBeInTheDocument();
    await utilisateur.click(screen.getByRole("button", { name: "Effacer" }));
    expect(screen.getByText("3 sur 3")).toBeInTheDocument();
  });
});

describe("États d'écran", () => {
  it("l'erreur propose de réessayer", async () => {
    const utilisateur = userEvent.setup();
    const reessayer = vi.fn();
    await rendre(
      <div data-testid="racine-test">
        <EtatErreur description="Le serveur ne répond pas." onReessayer={reessayer} />
        <EtatVide icone={Inbox} titre="Vide" description="Rien ici." />
      </div>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Le serveur ne répond pas.");
    await utilisateur.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(reessayer).toHaveBeenCalledOnce();
  });
});

describe("Réponse gardée pendant l'arrêt de l'exécuteur (RL-16)", () => {
  it("dit qu'elle est enregistrée et ce qui la fera appliquer", async () => {
    await rendre(
      <div data-testid="racine-test">
        <AvisReponseEnAttente
          reponse={{ texte: "A : Une seule", le: "2026-12-27T10:00:00Z", ecartee: null }}
        />
      </div>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Réponse enregistrée");
    expect(screen.getByRole("status")).toHaveTextContent("une seule fois");
    expect(screen.getByRole("status")).toHaveTextContent("A : Une seule");
  });

  it("dit pourquoi elle n'a pas pu s'appliquer", async () => {
    await rendre(
      <div data-testid="racine-test">
        <AvisReponseEnAttente
          reponse={{ texte: "Z", le: null, ecartee: "L'option « Z » n'existe pas." }}
        />
      </div>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("L'option « Z » n'existe pas.");
    expect(screen.getByRole("alert")).toHaveTextContent("Répondez de nouveau");
  });
});

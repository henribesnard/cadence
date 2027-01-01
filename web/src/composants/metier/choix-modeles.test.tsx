/** Choix des modèles (session 35) : état des accès, usage à l'ajout, tarifs. */
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api, reinitialiserDonnees } from "@/donnees/api";
import { creerJeu } from "@/donnees/fictives";
import { FOURNISSEURS_FICTIFS } from "@/donnees/fournisseurs-fictifs";
import type { AccesModeles, EtatAcces } from "@/donnees/types";
import { lignesTaux, ligneTarif, type LigneTarif } from "@/lib/fournisseurs";
import { rendre } from "@/test/rendu";

import { ListeAcces } from "./acces";
import { DialogueModeles } from "./modeles";
import { ChampsTarifs } from "./tarifs";

afterEach(() => {
  vi.restoreAllMocks();
  reinitialiserDonnees();
});

const [CLE, , ABONNEMENT] = creerJeu("nominal").reglages.acces as [
  AccesModeles,
  AccesModeles,
  AccesModeles,
];
const racine = (enfant: React.ReactNode) => <div data-testid="racine-test">{enfant}</div>;

describe("état des accès", () => {
  const etats: [EtatAcces["etat"], string][] = [
    ["EN_SERVICE", "En service"],
    ["MISE_EN_SERVICE", "Mise en service…"],
    ["LIMITE_ATTEINTE", "Limite atteinte"],
    ["A_VERIFIER", "À vérifier"],
    ["PAS_EN_SERVICE", "Pas en service"],
  ];
  it.each(etats)("%s se lit pareil pour une clé et un abonnement", async (etat, libelle) => {
    const lu = { etat, message: null, reprise: null };
    await rendre(
      racine(
        <ListeAcces
          acces={[
            { ...CLE, etat: lu },
            { ...ABONNEMENT, etat: lu },
          ]}
        />,
      ),
    );
    const lignes = screen.getAllByRole("listitem");
    expect(lignes).toHaveLength(2);
    for (const ligne of lignes) expect(ligne).toHaveTextContent(libelle);
  });
});

describe("jeton d'un abonnement jamais testé", () => {
  const ligne = async (
    etat: EtatAcces["etat"],
    cle_enregistree: boolean,
    jeton_serveur = false,
    revoquee = false,
  ) => {
    const acces = {
      ...ABONNEMENT,
      cle_enregistree,
      jeton_serveur,
      revoquee,
      verification: null,
      verifie_le: null,
      etat: { etat, message: null, reprise: null },
    };
    await rendre(racine(<ListeAcces acces={[acces]} />));
    return screen.getByRole("listitem");
  };

  it("une passe réussie suffit : « En service », sans « Clé manquante »", async () => {
    const lue = await ligne("EN_SERVICE", false);
    expect(lue).toHaveTextContent("En service");
    expect(lue).not.toHaveTextContent(/Clé manquante|jeton/i);
  });

  it.each([
    [true, "Jeton enregistré, non testé"],
    [false, "Aucun jeton enregistré"],
  ])("à vérifier, jeton au coffre : %s", async (enregistre, texte) => {
    const lue = await ligne("A_VERIFIER", enregistre);
    expect(lue).toHaveTextContent(texte);
    expect(lue).not.toHaveTextContent(/Enregistrée|Clé manquante/);
  });

  it.each(["A_VERIFIER", "EN_SERVICE"] as const)(
    "jeton du serveur, sans rien au coffre (session 38) : %s",
    async (etat) => {
      const lue = await ligne(etat, false, true);
      expect(lue).toHaveTextContent("Jeton installé sur le serveur");
      expect(lue).not.toHaveTextContent(/Aucun jeton|Clé manquante/);
    },
  );

  it("révoqué : le jeton du serveur n'est plus annoncé", async () => {
    const lue = await ligne("PAS_EN_SERVICE", false, true, true);
    expect(lue).toHaveTextContent("Pas en service");
    expect(lue).not.toHaveTextContent(/Jeton installé|Clé manquante/);
  });
});

describe("ajout d'un modèle", () => {
  const ouvrir = async (acces: AccesModeles) => {
    await rendre(
      racine(
        <DialogueModeles acces={acces} projetId="p" onFermer={vi.fn()} onEnregistre={vi.fn()} />,
      ),
    );
    return screen.findByRole("dialog");
  };

  it("dit qu'il servira aux agents, et l'exclut seulement si c'est demandé", async () => {
    const changer = vi.spyOn(api, "changerModeles");
    const dialogue = await ouvrir(CLE);
    const seul = await within(dialogue).findByRole("checkbox", {
      name: "Pour l'assistant seulement",
    });
    expect(seul).not.toBeChecked();
    expect(seul).toHaveAccessibleDescription(/sert aussi aux agents/);
    await userEvent.click(seul);
    expect(seul).toHaveAccessibleDescription(/Aucun agent ne l'utilisera/);
    await userEvent.click(
      within(dialogue).getByRole("button", { name: /^Ajouter ?devstral-next$/ }),
    );
    await userEvent.click(
      within(dialogue).getByRole("button", { name: "Enregistrer les modèles" }),
    );
    expect(changer).toHaveBeenCalledWith("p", CLE.id, {
      ajoutes: ["devstral-next"],
      retires: [],
      assistantSeulement: true,
    });
  });

  it("ne le propose pas pour un abonnement, qui ne sert qu'aux agents", async () => {
    const dialogue = await ouvrir(ABONNEMENT);
    await within(dialogue).findByRole("list", { name: "Modèles servis" });
    expect(within(dialogue).queryByRole("checkbox")).toBeNull();
  });
});

describe("tarifs", () => {
  const [mistral] = FOURNISSEURS_FICTIFS;
  function Essai({ depart }: { depart: LigneTarif[] }) {
    const [lignes, setLignes] = useState(depart);
    const [taux, setTaux] = useState(() =>
      lignesTaux([{ devise: "USD", valeur: "1.250000", le: "2026-12-04" }]),
    );
    return (
      <ChampsTarifs
        fournisseur={mistral!}
        lignes={lignes}
        taux={taux}
        tente={false}
        principal={() => "a"}
        onLignes={setLignes}
        onTaux={setTaux}
      />
    );
  }

  it("montre les euros pendant la saisie et prévient quand deux noms divergent", async () => {
    const enEuros = { ...ligneTarif("a-0", null, "EUR"), entree: "1", sortie: "2" };
    await rendre(racine(<Essai depart={[ligneTarif("a", null, "USD"), enEuros]} />));
    expect(screen.queryByText(/sont le même modèle/)).toBeNull();
    const prix = within(screen.getByRole("group", { name: "Prix de a" }));
    await userEvent.type(prix.getByLabelText("Texte lu"), "1");
    expect(prix.getByLabelText("Texte lu")).toHaveAccessibleDescription(/≈ 0,80\s€/);
    await userEvent.type(prix.getByLabelText("Texte écrit"), "2");
    // Dans la dernière des deux lignes, pas en bas du formulaire.
    const [, seconde] = within(screen.getByRole("list", { name: "Tarifs" })).getAllByRole(
      "listitem",
    );
    expect(within(seconde!).getByText(/a et a-0 sont le même modèle/)).toBeInTheDocument();
    // La devise qui n'est pas celle du fournisseur se remarque, sans rien bloquer.
    expect(screen.getByText(/Mistral publie ses prix en USD/)).toHaveTextContent("en EUR");
  });

  it("le prix en attente d'un taux le dit", async () => {
    await rendre(
      racine(<Essai depart={[{ ...ligneTarif("a", null, "CNY"), entree: "1", sortie: "2" }]} />),
    );
    expect(screen.getByLabelText("Texte lu")).toHaveAccessibleDescription(/taux manquant/);
  });
});

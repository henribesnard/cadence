import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "@/donnees/api";
import { creerJeu } from "@/donnees/fictives";
import type { AttenteSession, Passe, Session, Verdict } from "@/donnees/types";
import { sessionsRetenues } from "@/lib/attente";
import { rendre } from "@/test/rendu";

import { ContenuFicheSession } from "./fiche-session";

const jeu = creerJeu("nominal");
const session = jeu.sessions.find((s) => s.numero === "12")!;
const recette = jeu.passes.find((p) => p.session_numero === "08" && p.verdict)!;

async function ouvrir(changements: Partial<Session>, passes: Passe[] = []): Promise<void> {
  vi.spyOn(api, "lireSession").mockResolvedValue({
    session: { ...session, ...changements },
    passes,
    escalades: [],
  });
  await rendre(
    <div data-testid="racine-test">
      <ContenuFicheSession numero="12" />
    </div>,
  );
  await screen.findByRole("heading", { level: 1 });
}

function avec(verdict: Verdict): Passe[] {
  return [{ ...recette, session_numero: "12", verdict }];
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ce que la session attend", () => {
  it("nomme les sessions qui occupent les fichiers, avec leur lien (RP-44)", async () => {
    const attente: AttenteSession = {
      cause: "FICHIERS",
      raison: "Attend la fin des sessions 07 et 10, qui modifient les mêmes fichiers.",
      sessions: ["07", "10"],
    };
    await ouvrir({ attente });
    expect(screen.getByRole("link", { name: "07" })).toHaveAttribute("href", "/sessions/07");
    expect(screen.getByRole("link", { name: "10" })).toHaveAttribute("href", "/sessions/10");
    // Aucune passe : la même raison, jamais « dès qu'un créneau d'agent se libérera ».
    expect(screen.getByText(attente.raison)).toBeInTheDocument();
    expect(screen.queryByText(/créneau/)).toBeNull();
  });

  it("dit que la fusion attend la reprise du projet (RP-48)", async () => {
    const raison = "La fusion se fera à la reprise du projet.";
    await ouvrir(
      { etat: "A_FUSIONNER", attente: { cause: "PAUSE", raison, sessions: [] } },
      avec({ valeur: "VALIDEE", defauts: [] }),
    );
    expect(screen.getByText(raison)).toBeInTheDocument();
  });

  it("ne dit rien quand la session va partir", async () => {
    await ouvrir({ attente: null });
    expect(screen.getByText("La première passe démarrera dans quelques instants.")).toBeVisible();
  });

  it("Vue d'ensemble : ce que les autres cartes ne disent pas déjà", () => {
    const de = (numero: string, cause: AttenteSession["cause"], sessions: string[] = []) => ({
      ...session,
      numero,
      etat: "PRETE" as const,
      attente: { cause, raison: "…", sessions },
    });
    const toutes = [
      de("01", "FICHIERS", ["02"]),
      de("03", "DEPENDANCES", ["01"]),
      de("04", "REPONSE"),
      de("05", "REPONSE", ["02"]),
      de("06", "LIMITE"),
      de("07", "PAUSE"),
      { ...de("08", "PAUSE"), etat: "A_FUSIONNER" as const },
      { ...session, numero: "09", attente: null },
    ];
    const numeros = (carte: boolean) => sessionsRetenues(toutes, carte).map((s) => s.numero);
    expect(numeros(false)).toEqual(["01", "05", "06", "08"]);
    expect(numeros(true)).toEqual(["01", "05", "08"]);
  });
});

describe("dernière recette (RP-47)", () => {
  it("affiche chaque défaut du refus, avec sa gravité et son détail", async () => {
    await ouvrir({ attente: null }, avec(recette.verdict!));
    const section = screen.getByRole("region", { name: "Défauts de la dernière recette (3)" });
    expect(within(section).getAllByText("Bloquant")).toHaveLength(2);
    expect(within(section).getByText("Majeur")).toBeVisible();
    expect(within(section).getByText("Les deux factures portent FAC-2026-0042.")).toBeVisible();
    expect(within(section).queryByText(/n'a pas gardé/)).toBeNull();
  });

  it("nomme les réserves d'une recette validée", async () => {
    const defaut = { ...recette.verdict!.defauts[0]!, gravite: "MINEUR" as const };
    await ouvrir({}, avec({ valeur: "VALIDEE_AVEC_RESERVES", defauts: [defaut] }));
    expect(
      screen.getByRole("region", { name: "Réserves de la dernière recette (1)" }),
    ).toHaveTextContent(defaut.titre);
  });

  it("renvoie à la pull request quand une ancienne recette n'a pas de détail", async () => {
    await ouvrir({ pr_numero: 42 }, avec({ valeur: "REFUSEE", defauts: [] }));
    const section = screen.getByRole("region", { name: "Défauts de la dernière recette" });
    expect(
      within(section).getByRole("link", { name: /Le lire dans la pull request/ }),
    ).toHaveProperty("href", expect.stringMatching(/\/pull\/42$/));
  });
});

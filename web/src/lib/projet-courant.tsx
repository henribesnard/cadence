import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { MODE_API } from "@/donnees/mode";

const CLE = "cadence-projet";
/** Branchée sur l'API, l'interface choisit le premier projet listé tant qu'aucun n'est retenu. */
const PAR_DEFAUT = MODE_API ? "" : "pr-facturation";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function valide(id: string | null): id is string {
  return id !== null && (!MODE_API || UUID.test(id));
}

interface ContexteProjet {
  projetId: string;
  choisirProjet: (id: string) => void;
}

const Contexte = createContext<ContexteProjet>({
  projetId: PAR_DEFAUT,
  choisirProjet: () => undefined,
});

function lire(): string {
  try {
    const lu = window.localStorage.getItem(CLE);
    return valide(lu) ? lu : PAR_DEFAUT;
  } catch {
    return PAR_DEFAUT;
  }
}

export function FournisseurProjet({ children }: { children: ReactNode }) {
  const [projetId, setProjetId] = useState(lire);
  const choisirProjet = useCallback((id: string) => {
    setProjetId(id);
    try {
      window.localStorage.setItem(CLE, id);
    } catch {
      // Préférence non conservée : sans conséquence.
    }
  }, []);
  const valeur = useMemo(() => ({ projetId, choisirProjet }), [projetId, choisirProjet]);
  return <Contexte value={valeur}>{children}</Contexte>;
}

export function useProjetCourant(): ContexteProjet {
  return useContext(Contexte);
}

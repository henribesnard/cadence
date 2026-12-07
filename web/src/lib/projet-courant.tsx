import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

const CLE = "cadence-projet";
const PAR_DEFAUT = "pr-facturation";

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
    return window.localStorage.getItem(CLE) ?? PAR_DEFAUT;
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

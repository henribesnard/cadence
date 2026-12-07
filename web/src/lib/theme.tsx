import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

/** Préférence de thème : système par défaut (docs/DESIGN.md, Pile). */
export type ChoixTheme = "systeme" | "clair" | "sombre";

const CLE = "cadence-theme";

interface ContexteTheme {
  choix: ChoixTheme;
  sombre: boolean;
  choisir: (choix: ChoixTheme) => void;
}

const Contexte = createContext<ContexteTheme>({
  choix: "systeme",
  sombre: false,
  choisir: () => undefined,
});

function lireChoix(): ChoixTheme {
  try {
    const valeur = window.localStorage.getItem(CLE);
    return valeur === "clair" || valeur === "sombre" ? valeur : "systeme";
  } catch {
    return "systeme";
  }
}

function systemeSombre(): boolean {
  // Un hôte (aperçu intégré) peut imposer le thème par data-theme sur la racine.
  const impose = document.documentElement.dataset.theme;
  if (impose === "dark" || impose === "light") return impose === "dark";
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches
  );
}

export function FournisseurTheme({ children }: { children: ReactNode }) {
  const [choix, setChoix] = useState<ChoixTheme>(lireChoix);
  const [prefereSombre, setPrefereSombre] = useState(systemeSombre);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const requete = window.matchMedia("(prefers-color-scheme: dark)");
    const suivre = () => {
      setPrefereSombre(requete.matches);
    };
    requete.addEventListener("change", suivre);
    return () => {
      requete.removeEventListener("change", suivre);
    };
  }, []);

  const sombre = choix === "sombre" || (choix === "systeme" && prefereSombre);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", sombre);
  }, [sombre]);

  const choisir = useCallback((valeur: ChoixTheme) => {
    setChoix(valeur);
    try {
      if (valeur === "systeme") window.localStorage.removeItem(CLE);
      else window.localStorage.setItem(CLE, valeur);
    } catch {
      // Préférence non conservée : sans conséquence.
    }
  }, []);

  const valeur = useMemo(() => ({ choix, sombre, choisir }), [choix, sombre, choisir]);
  return <Contexte value={valeur}>{children}</Contexte>;
}

export function useTheme(): ContexteTheme {
  return useContext(Contexte);
}

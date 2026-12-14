/**
 * Opérations de données des écrans, communes aux maquettes (données fictives) et à l'API réelle.
 * Une implémentation peut ignorer un paramètre dont elle n'a pas besoin.
 */
import type {
  Agent,
  CoutJournalier,
  Escalade,
  EtatEscalade,
  Evenement,
  Jalon,
  Passe,
  Projet,
  Reglages,
  Session,
} from "./types";

export interface FicheSessionLue {
  session: Session;
  passes: Passe[];
  escalades: Escalade[];
}

export interface SourceDonnees {
  listerProjets: () => Promise<Projet[]>;
  lireProjet: (id: string) => Promise<Projet>;
  listerSessions: (projetId: string) => Promise<Session[]>;
  lireSession: (projetId: string, numero: string) => Promise<FicheSessionLue>;
  listerPasses: (projetId: string) => Promise<Passe[]>;
  listerJalons: (projetId: string) => Promise<Jalon[]>;
  listerEscalades: (projetId: string, etat?: EtatEscalade) => Promise<Escalade[]>;
  lireEscalade: (id: string) => Promise<Escalade>;
  repondreEscalade: (
    id: string,
    reponse: { option: string | null; commentaire: string },
  ) => Promise<Escalade>;
  changerMarche: (projetId: string, pause: boolean) => Promise<Projet>;
  listerAgents: () => Promise<Agent[]>;
  listerEvenements: (projetId: string) => Promise<Evenement[]>;
  listerCouts: (projetId: string) => Promise<CoutJournalier[]>;
  lireReglages: () => Promise<Reglages>;
}

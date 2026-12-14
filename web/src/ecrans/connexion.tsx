import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import {
  ArrowLeft,
  CircleExclamationPoint,
  KeyRound,
  LoaderCircle,
  LogIn,
  ShieldCheck,
  Smartphone,
} from "lucide-react";
import { useEffect, useId, useState, type ReactNode, type SubmitEvent } from "react";

import { Logo } from "@/coquille/barre-laterale";
import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import type { EtatConnexion } from "@/api/client";
import {
  etatConnexion,
  inscrireSecondFacteur,
  urlConnexionGitHub,
  validerSecondFacteur,
} from "@/donnees/connexion";
import { ErreurApi } from "@/donnees/erreurs";

const MESSAGES_ERREUR: Record<string, string> = {
  github: "GitHub n'a pas confirmé votre identité. Réessayez la connexion.",
  "non-autorise":
    "Ce compte GitHub n'est pas autorisé sur cette instance de Cadence. Demandez à un administrateur de l'ajouter.",
};

/** Mise en page commune : carte centrée, logo, titre, pied discret (aussi pour les erreurs). */
export function CadreConnexion({
  titre,
  description,
  children,
  pied = "Accès réservé aux comptes autorisés. Chaque connexion est consignée.",
}: {
  titre: string;
  description: ReactNode;
  children: ReactNode;
  pied?: string | null;
}) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center bg-background px-4 py-10">
      <main id="contenu" className="w-full max-w-[400px]">
        <div className="mb-6 flex justify-center">
          <Logo />
        </div>
        <div className="rounded-2xl border bg-card p-6 shadow-2 sm:p-8">
          <h1 className="text-xl font-semibold tracking-tight text-balance">{titre}</h1>
          <div className="mt-1.5 text-sm text-muted-foreground">{description}</div>
          <div className="mt-6">{children}</div>
        </div>
        {pied ? <p className="mt-6 text-center text-xs text-muted-foreground">{pied}</p> : null}
      </main>
    </div>
  );
}

function Alerte({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="mb-4 flex items-start gap-2 rounded-lg border border-etat-critique/40 bg-etat-critique-fond px-3 py-2.5 text-sm text-etat-critique-texte"
    >
      <CircleExclamationPoint aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span>{children}</span>
    </p>
  );
}

/** Première étape : connexion par GitHub. */
export function EcranConnexion() {
  const { erreur } = useSearch({ from: "/connexion" });
  const [depart, setDepart] = useState(false);
  const message = erreur ? (MESSAGES_ERREUR[erreur] ?? MESSAGES_ERREUR.github) : null;
  return (
    <CadreConnexion
      titre="Connexion à Cadence"
      description="Identifiez-vous avec votre compte GitHub, puis confirmez avec le code de votre application d'authentification."
    >
      {message ? <Alerte>{message}</Alerte> : null}
      <Button asChild size="lg" className="w-full">
        <a
          href={urlConnexionGitHub()}
          onClick={() => {
            setDepart(true);
          }}
          aria-busy={depart}
        >
          {depart ? (
            <LoaderCircle aria-hidden="true" className="animate-spin" />
          ) : (
            <LogIn aria-hidden="true" />
          )}
          Se connecter avec GitHub
        </a>
      </Button>
      <ol className="mt-6 space-y-2.5 border-t pt-5 text-sm text-muted-foreground">
        <li className="flex items-start gap-2.5">
          <span className="chiffres flex size-5 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold text-foreground">
            1
          </span>
          GitHub confirme votre identité.
        </li>
        <li className="flex items-start gap-2.5">
          <span className="chiffres flex size-5 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold text-foreground">
            2
          </span>
          Vous saisissez le code à 6 chiffres de votre application d'authentification.
        </li>
      </ol>
    </CadreConnexion>
  );
}

function SecretAEnregistrer({ secret, uri }: { secret: string; uri: string }) {
  const groupes = secret.match(/.{1,4}/g) ?? [secret];
  return (
    <div className="mb-5 rounded-lg border bg-muted/40 p-4">
      <p className="flex items-center gap-1.5 text-sm font-medium">
        <Smartphone aria-hidden="true" className="size-4 text-primary" />
        Enregistrez ce secret dans votre application
      </p>
      <p className="mt-1 text-xs text-muted-foreground">
        Ajoutez un compte dans votre application d'authentification (saisie manuelle), puis
        saisissez le code qu'elle affiche.
      </p>
      <p
        className="mt-3 rounded-md border bg-card px-3 py-2 text-center font-mono text-sm tracking-wider break-all"
        aria-label={`Secret : ${secret.split("").join(" ")}`}
      >
        {groupes.join(" ")}
      </p>
      <a href={uri} className="mt-2 inline-block text-xs font-medium text-primary hover:underline">
        Ouvrir dans l'application d'authentification de cet appareil
      </a>
    </div>
  );
}

/** Seconde étape : code TOTP (et, à la première connexion, création du secret). */
export function EcranSecondFacteur() {
  const { suite } = useSearch({ from: "/connexion/second-facteur" });
  const navigate = useNavigate();
  const [etat, setEtat] = useState<EtatConnexion | null>(null);
  const [inscription, setInscription] = useState<{ secret: string; uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [enCours, setEnCours] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const idCode = useId();
  const idAide = useId();

  useEffect(() => {
    let actif = true;
    etatConnexion({ frais: true })
      .then((lu) => {
        if (!actif) return;
        if (lu.etape === "connecte") void navigate({ to: suite ?? "/", replace: true });
        else setEtat(lu);
      })
      .catch(() => {
        if (actif) setEtat({ etape: "anonyme" });
      });
    return () => {
      actif = false;
    };
  }, [navigate, suite]);

  if (etat === null) {
    return (
      <CadreConnexion titre="Vérification en cours" description="Un instant…">
        <div className="flex justify-center py-4" role="status">
          <LoaderCircle aria-hidden="true" className="size-6 animate-spin text-muted-foreground" />
          <span className="sr-only">Vérification de la connexion</span>
        </div>
      </CadreConnexion>
    );
  }

  if (etat.etape !== "second_facteur") {
    return (
      <CadreConnexion
        titre="Connexion expirée"
        description="L'étape GitHub n'est plus valide (elle dure quelques minutes). Recommencez la connexion."
      >
        <Button asChild className="w-full">
          <a href={urlConnexionGitHub()}>
            <LogIn aria-hidden="true" />
            Se connecter avec GitHub
          </a>
        </Button>
      </CadreConnexion>
    );
  }

  const premiere = etat.second_facteur_configure === false;

  const envoyer = (e: SubmitEvent) => {
    e.preventDefault();
    setEnCours(true);
    setMessage(null);
    validerSecondFacteur(code.replace(/\s/g, ""))
      .then(() => navigate({ to: suite ?? "/", replace: true }))
      .catch((erreur: unknown) => {
        setMessage(
          erreur instanceof ErreurApi ? erreur.message : "Le serveur de Cadence ne répond pas.",
        );
        setCode("");
      })
      .finally(() => {
        setEnCours(false);
      });
  };

  const creerSecret = () => {
    setEnCours(true);
    setMessage(null);
    inscrireSecondFacteur()
      .then(setInscription)
      .catch((erreur: unknown) => {
        setMessage(
          erreur instanceof ErreurApi ? erreur.message : "Le serveur de Cadence ne répond pas.",
        );
      })
      .finally(() => {
        setEnCours(false);
      });
  };

  return (
    <CadreConnexion
      titre={premiere ? "Activer le second facteur" : "Code de vérification"}
      description={
        <>
          Connecté à GitHub en tant que <strong className="text-foreground">{etat.login}</strong>.{" "}
          {premiere
            ? "Première connexion : associez une application d'authentification à votre compte."
            : "Saisissez le code affiché par votre application d'authentification."}
        </>
      }
    >
      {message ? <Alerte>{message}</Alerte> : null}
      {premiere && !inscription ? (
        <Button className="w-full" onClick={creerSecret} disabled={enCours}>
          {enCours ? (
            <LoaderCircle aria-hidden="true" className="animate-spin" />
          ) : (
            <KeyRound aria-hidden="true" />
          )}
          Créer mon secret
        </Button>
      ) : (
        <>
          {inscription ? <SecretAEnregistrer {...inscription} /> : null}
          <form onSubmit={envoyer} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor={idCode}>Code à 6 chiffres</Label>
              <Input
                id={idCode}
                name="code"
                value={code}
                onChange={(e) => {
                  setCode(e.target.value);
                }}
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9 ]{6,8}"
                maxLength={8}
                required
                autoFocus
                aria-describedby={idAide}
                className="chiffres h-11 text-center text-lg tracking-[0.3em]"
              />
              <p id={idAide} className="text-xs text-muted-foreground">
                Le code change toutes les 30 secondes. Cinq codes faux bloquent la connexion pendant
                quinze minutes.
              </p>
            </div>
            <Button type="submit" className="w-full" disabled={enCours || code.trim() === ""}>
              {enCours ? (
                <LoaderCircle aria-hidden="true" className="animate-spin" />
              ) : (
                <ShieldCheck aria-hidden="true" />
              )}
              Valider
            </Button>
          </form>
        </>
      )}
      <Button asChild variant="ghost" size="sm" className="mt-3 w-full text-muted-foreground">
        <Link to="/connexion">
          <ArrowLeft aria-hidden="true" />
          Recommencer la connexion
        </Link>
      </Button>
    </CadreConnexion>
  );
}

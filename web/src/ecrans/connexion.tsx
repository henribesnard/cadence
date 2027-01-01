import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import {
  ArrowLeft,
  Check,
  CircleExclamationPoint,
  Copy,
  KeyRound,
  LoaderCircle,
  LogIn,
  RotateCcw,
  ShieldCheck,
  Smartphone,
  Timer,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useCallback, useEffect, useId, useState, type ReactNode, type SubmitEvent } from "react";

import { Logo } from "@/coquille/barre-laterale";
import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import type { EtatConnexion } from "@/api/client";
import {
  etapeExpiree,
  etatConnexion,
  inscrireSecondFacteur,
  RefusCode,
  urlConnexionGitHub,
  validerSecondFacteur,
} from "@/donnees/connexion";
import { ErreurApi } from "@/donnees/erreurs";
import { horsInterface } from "@/donnees/suivi-technique";
import {
  formaterCompteARebours,
  groupesSecret,
  lectureSecret,
  messageErreurConnexion,
  secondesRestantes,
  SEUIL_URGENCE_S,
} from "@/lib/second-facteur";
import { cn } from "@/lib/utils";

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

export function Alerte({ children }: { children: ReactNode }) {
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
  const { erreur, suite } = useSearch({ from: "/connexion" });
  const [depart, setDepart] = useState(false);
  const message = messageErreurConnexion(erreur);
  return (
    <CadreConnexion
      titre="Connexion à Cadence"
      description="Identifiez-vous avec votre compte GitHub, puis confirmez avec le code de votre application d'authentification."
    >
      {message ? <Alerte>{message}</Alerte> : null}
      <Button asChild size="lg" className="w-full">
        <a
          href={urlConnexionGitHub(suite)}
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

/** Bouton de copie du secret, avec confirmation annoncée (I5 : pas de recopie à la main). */
function CopierSecret({ secret }: { secret: string }) {
  const [copie, setCopie] = useState<"non" | "oui" | "echec">("non");
  useEffect(() => {
    if (copie === "non") return;
    const minuterie = window.setTimeout(() => {
      setCopie("non");
    }, 2500);
    return () => {
      window.clearTimeout(minuterie);
    };
  }, [copie]);
  return (
    <>
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={() => {
          navigator.clipboard.writeText(secret).then(
            () => {
              setCopie("oui");
            },
            () => {
              setCopie("echec");
            },
          );
        }}
      >
        {copie === "oui" ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
        {copie === "oui" ? "Secret copié" : "Copier le secret"}
      </Button>
      <span role="status" className="sr-only">
        {copie === "oui"
          ? "Secret copié dans le presse-papiers."
          : copie === "echec"
            ? "Copie impossible : sélectionnez le secret à la main."
            : ""}
      </span>
    </>
  );
}

/**
 * Secret à enregistrer : QR code (I1), et pour la saisie manuelle un texte sans confusion
 * possible entre la lettre O et le chiffre zéro (I5) : police sans empattement, chiffres
 * distingués, rappel de l'alphabet du secret, bouton de copie.
 */
export function SecretAEnregistrer({ secret, uri }: { secret: string; uri: string }) {
  const groupes = groupesSecret(secret);
  return (
    <div className="mb-5 rounded-lg border bg-muted/40 p-4">
      <p className="flex items-center gap-1.5 text-sm font-medium">
        <Smartphone aria-hidden="true" className="size-4 text-primary" />
        Ajoutez Cadence à votre application d'authentification
      </p>
      <p className="mt-1 text-xs text-muted-foreground">
        Scannez ce QR code avec l'application (Google Authenticator, Microsoft Authenticator,
        1Password, FreeOTP…), puis saisissez le code à 6 chiffres qu'elle affiche.
      </p>
      <div className="mt-3 flex justify-center">
        {/* Fond blanc dans les deux thèmes : les lecteurs de QR code attendent du sombre sur clair. */}
        <div className="rounded-lg bg-white p-2 shadow-1">
          <QRCodeSVG
            value={uri}
            size={176}
            level="M"
            marginSize={2}
            role="img"
            aria-label="QR code du secret du second facteur, à scanner avec votre application d'authentification"
          />
        </div>
      </div>
      <details className="group mt-4 rounded-md border bg-card">
        <summary className="cursor-pointer rounded-md px-3 py-2 text-sm font-medium select-none hover:bg-accent/60">
          Impossible de scanner ? Saisir le secret à la main
        </summary>
        <div className="space-y-3 border-t px-3 pt-3 pb-3">
          <p
            className="flex flex-wrap justify-center gap-x-3 gap-y-1 font-sans [font-feature-settings:'zero','ss01'] text-lg font-semibold tracking-[0.12em]"
            role="group"
            aria-label={`Secret : ${lectureSecret(secret)}`}
            data-secret={secret}
          >
            {groupes.map((groupe, rang) => (
              // L'ordre des groupes est fixe : le rang suffit comme clé.
              <span key={rang} aria-hidden="true">
                {groupe.map((c, i) => (
                  <span
                    key={i}
                    className={cn(
                      c.chiffre && "text-primary underline decoration-2 underline-offset-4",
                    )}
                  >
                    {c.valeur}
                  </span>
                ))}
              </span>
            ))}
          </p>
          <p className="text-xs text-muted-foreground">
            Le secret ne contient que des lettres A à Z et des chiffres 2 à 7 (soulignés) :{" "}
            <strong className="text-foreground">jamais de zéro ni de un</strong>. Un rond est
            toujours la lettre O, un trait la lettre I. Choisissez le type « basé sur le temps ».
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <CopierSecret secret={secret} />
            {/* Libellé long : il passe à la ligne au téléphone au lieu de sortir du cadre (R2). */}
            <Button
              asChild
              variant="ghost"
              size="sm"
              className="h-auto min-h-8 max-w-full shrink whitespace-normal"
            >
              <a href={uri}>Ouvrir dans l'application de cet appareil</a>
            </Button>
          </div>
        </div>
      </details>
    </div>
  );
}

/** Temps restant de l'étape du second facteur, rafraîchi chaque seconde (I3). */
function useSecondesRestantes(expireLe: string | null | undefined): number | null {
  const [maintenant, setMaintenant] = useState(() => Date.now());
  useEffect(() => {
    if (!expireLe) return;
    const minuterie = window.setInterval(() => {
      setMaintenant(Date.now());
    }, 1000);
    return () => {
      window.clearInterval(minuterie);
    };
  }, [expireLe]);
  return secondesRestantes(expireLe, maintenant);
}

function CompteARebours({ secondes }: { secondes: number }) {
  const urgent = secondes <= SEUIL_URGENCE_S;
  return (
    <p
      className={cn(
        "mb-4 flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs",
        urgent
          ? "bg-etat-alerte-fond font-medium text-etat-alerte-texte"
          : "bg-muted text-muted-foreground",
      )}
    >
      <Timer aria-hidden="true" className="size-3.5 shrink-0" />
      <span>
        Étape valable encore{" "}
        <span role="timer" aria-live="off" className="chiffres font-semibold">
          {formaterCompteARebours(secondes)}
        </span>
        {urgent ? " : saisissez votre code maintenant." : "."}
      </span>
    </p>
  );
}

/** Aide après un code refusé (I4) : causes fréquentes, essais restants. */
function AideCodeRefuse({ premiere }: { premiere: boolean }) {
  return (
    <div className="-mt-2 mb-4 rounded-lg border bg-muted/40 px-3 py-2.5 text-xs text-muted-foreground">
      <p className="font-medium text-foreground">Vérifiez :</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-4">
        <li>que le compte « Cadence » de l'application est de type « basé sur le temps » ;</li>
        <li>
          que l'heure du téléphone est réglée automatiquement (un écart d'une minute suffit) ;
        </li>
        {premiere ? (
          <li>
            que le secret saisi à la main est exact : il ne contient ni zéro ni un. Dans le doute,
            supprimez le compte de l'application et scannez le QR code.
          </li>
        ) : (
          <li>que vous utilisez le compte « Cadence » associé à ce login GitHub.</li>
        )}
      </ul>
    </div>
  );
}

/** Étape GitHub expirée ou révoquée : plus de secret à l'écran, retour à GitHub (I3, I6). */
function EtapeExpiree({ revoquee, suite }: { revoquee: boolean; suite: string | undefined }) {
  return (
    <CadreConnexion
      titre="Connexion expirée"
      description={
        revoquee
          ? "Votre étape de connexion n'est plus valide (expirée ou révoquée par le serveur). Le secret qui était affiché ne peut plus être activé : recommencez la connexion pour en obtenir un nouveau."
          : "L'étape GitHub n'est plus valide : elle dure cinq minutes. Recommencez la connexion."
      }
    >
      <Button asChild className="w-full">
        <a href={urlConnexionGitHub(suite)}>
          <RotateCcw aria-hidden="true" />
          Recommencer avec GitHub
        </a>
      </Button>
    </CadreConnexion>
  );
}

/** Seconde étape : code TOTP (et, à la première connexion, création du secret). */
export function EcranSecondFacteur() {
  const { suite } = useSearch({ from: "/connexion/second-facteur" });
  const navigate = useNavigate();
  const ouvrirSuite = useCallback(() => {
    if (suite !== undefined && horsInterface(suite)) window.location.replace(suite);
    else void navigate({ to: suite ?? "/", replace: true });
  }, [navigate, suite]);
  const [etat, setEtat] = useState<EtatConnexion | null>(null);
  const [inscription, setInscription] = useState<{ secret: string; uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [enCours, setEnCours] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [codeRefuse, setCodeRefuse] = useState(false);
  const [revoquee, setRevoquee] = useState(false);
  const idCode = useId();
  const idAide = useId();
  const secondes = useSecondesRestantes(etat?.etape === "second_facteur" ? etat.expire_le : null);

  useEffect(() => {
    let actif = true;
    etatConnexion({ frais: true })
      .then((lu) => {
        if (!actif) return;
        if (lu.etape === "connecte") ouvrirSuite();
        else setEtat(lu);
      })
      .catch(() => {
        if (actif) setEtat({ etape: "anonyme" });
      });
    return () => {
      actif = false;
    };
  }, [ouvrirSuite]);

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

  // Étape absente, expirée (compte à rebours à zéro) ou révoquée : le secret affiché est
  // obsolète et n'est plus montré.
  if (etat.etape !== "second_facteur" || secondes === 0 || revoquee) {
    return <EtapeExpiree revoquee={revoquee} suite={suite} />;
  }

  const premiere = etat.second_facteur_configure === false;

  /** 401 sans nombre d'essais : l'étape n'existe plus côté serveur (I6). */
  const traiterErreur = (erreur: unknown) => {
    if (etapeExpiree(erreur)) {
      setInscription(null);
      setRevoquee(true);
      return;
    }
    setCodeRefuse(erreur instanceof RefusCode);
    setMessage(
      erreur instanceof ErreurApi ? erreur.message : "Le serveur de Cadence ne répond pas.",
    );
  };

  const envoyer = (e: SubmitEvent) => {
    e.preventDefault();
    setEnCours(true);
    setMessage(null);
    validerSecondFacteur(code.replace(/\s/g, ""))
      .then(ouvrirSuite)
      .catch((erreur: unknown) => {
        traiterErreur(erreur);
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
      .catch(traiterErreur)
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
      {secondes !== null ? <CompteARebours secondes={secondes} /> : null}
      {message ? <Alerte>{message}</Alerte> : null}
      {message && codeRefuse ? <AideCodeRefuse premiere={premiere} /> : null}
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

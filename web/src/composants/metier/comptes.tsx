/** Comptes autorisés à se connecter (session 41) : sans pouvoir se retirer soi-même. */
import { UserPlus } from "lucide-react";
import { useId, useState } from "react";

import { ConfirmerParCode, type Confirmation } from "@/composants/metier/confirmer-code";
import { Section } from "@/composants/metier/ecran";
import { EtatErreur } from "@/composants/metier/etats-ecran";
import { DateRelative } from "@/composants/metier/valeurs";
import { Badge } from "@/composants/ui/badge";
import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/composants/ui/select";
import { Skeleton } from "@/composants/ui/skeleton";
import { useChangerCompte, useComptes, type Compte } from "@/donnees/gestion-serveur";

type Role = "ADMIN" | "RELECTEUR";
const ROLES: Record<Role, string> = { ADMIN: "Administrateur", RELECTEUR: "Relecteur" };
/** Forme d'un compte GitHub. */
const COMPTE_GITHUB = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/;

function LigneCompte({
  compte,
  moi,
  demander,
}: {
  compte: Compte;
  moi: boolean;
  demander: (c: Confirmation) => void;
}) {
  const changer = useChangerCompte();
  const admin = compte.role === "ADMIN";
  const modifier = (modification: { role?: Role; actif?: boolean }) => (code: string | null) =>
    changer.mutateAsync({
      id: compte.id,
      modification: { ...modification, reinitialiser_second_facteur: false, code },
    });
  return (
    <li className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
          <span className="break-all">{compte.login}</span>
          {moi ? <span className="font-normal text-muted-foreground">(vous)</span> : null}
          <Badge variant="outline">{admin ? ROLES.ADMIN : ROLES.RELECTEUR}</Badge>
          {compte.actif ? null : <Badge variant="secondary">Désactivé</Badge>}
        </p>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {compte.derniere_connexion ? (
            <>
              Dernière connexion <DateRelative iso={compte.derniere_connexion} />
            </>
          ) : (
            "Jamais connecté"
          )}
        </p>
      </div>
      {moi ? null : (
        <div className="flex flex-wrap gap-2">
          {compte.actif ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={`${admin ? "Passer relecteur" : "Passer administrateur"} : ${compte.login}`}
              onClick={() => {
                demander(
                  admin
                    ? {
                        titre: `Passer ${compte.login} relecteur ?`,
                        effet: (
                          <p>
                            Ce compte pourra encore se connecter et répondre à certaines questions.
                            Il ne verra plus cet écran et ne changera plus aucun réglage.
                          </p>
                        ),
                        bouton: "Passer relecteur",
                        avecCode: false,
                        confirmer: modifier({ role: "RELECTEUR" }),
                      }
                    : {
                        titre: `Passer ${compte.login} administrateur ?`,
                        effet: (
                          <p>
                            Ce compte pourra tout faire dans Cadence, comme vous : régler les
                            projets, gérer ce serveur et les comptes, y compris le vôtre.
                          </p>
                        ),
                        bouton: "Passer administrateur",
                        avecCode: true,
                        confirmer: modifier({ role: "ADMIN" }),
                      },
                );
              }}
            >
              {admin ? "Passer relecteur" : "Passer administrateur"}
            </Button>
          ) : null}
          <Button
            type="button"
            variant="outline"
            size="sm"
            aria-label={`${compte.actif ? "Désactiver" : "Réactiver"} : ${compte.login}`}
            onClick={() => {
              demander(
                compte.actif
                  ? {
                      titre: `Désactiver ${compte.login} ?`,
                      effet: (
                        <p>
                          Ce compte est déconnecté et ne peut plus entrer. Ce qu'il a fait reste
                          dans le journal, et vous pourrez le réactiver.
                        </p>
                      ),
                      bouton: "Désactiver",
                      avecCode: false,
                      confirmer: modifier({ actif: false }),
                    }
                  : {
                      titre: `Réactiver ${compte.login} ?`,
                      effet: (
                        <p>
                          Ce compte pourra de nouveau se connecter, comme{" "}
                          {admin ? "administrateur" : "relecteur"}.
                        </p>
                      ),
                      bouton: "Réactiver",
                      avecCode: true,
                      confirmer: modifier({ actif: true }),
                    },
              );
            }}
          >
            {compte.actif ? "Désactiver" : "Réactiver"}
          </Button>
        </div>
      )}
    </li>
  );
}

function AjouterCompte({ demander }: { demander: (c: Confirmation) => void }) {
  const id = useId();
  const [login, setLogin] = useState("");
  const [role, setRole] = useState<Role>("RELECTEUR");
  const [erreur, setErreur] = useState<string | null>(null);
  const changer = useChangerCompte();
  return (
    <form
      className="mt-4 flex flex-col gap-3 border-t pt-4 sm:flex-row sm:items-end"
      onSubmit={(e) => {
        e.preventDefault();
        const propre = login.trim();
        if (!COMPTE_GITHUB.test(propre)) {
          setErreur("Indiquez un compte GitHub : lettres, chiffres et tirets.");
          return;
        }
        setErreur(null);
        demander({
          titre: `Autoriser ${propre} ?`,
          effet: (
            <p>
              {role === "ADMIN"
                ? "Ce compte GitHub pourra tout faire dans Cadence, comme vous."
                : "Ce compte GitHub pourra se connecter et voir vos projets, sans changer de réglage."}{" "}
              Il choisira son propre code à 6 chiffres à sa première connexion.
            </p>
          ),
          bouton: "Autoriser",
          avecCode: true,
          confirmer: async (code) => {
            await changer.mutateAsync({ ajout: { login: propre, role, categories: [], code } });
            setLogin("");
          },
        });
      }}
    >
      <div className="min-w-0 flex-1 space-y-1.5">
        <Label htmlFor={`${id}-login`}>Compte GitHub à autoriser</Label>
        <Input
          id={`${id}-login`}
          value={login}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => {
            setLogin(e.target.value);
          }}
          aria-invalid={erreur ? true : undefined}
          aria-describedby={erreur ? `${id}-erreur` : undefined}
        />
        {erreur ? (
          <p id={`${id}-erreur`} role="alert" className="text-xs text-etat-critique-texte">
            {erreur}
          </p>
        ) : null}
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-role`}>Rôle</Label>
        <Select
          value={role}
          onValueChange={(v) => {
            setRole(v as Role);
          }}
        >
          <SelectTrigger id={`${id}-role`} className="w-full bg-background sm:w-44">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="RELECTEUR">{ROLES.RELECTEUR}</SelectItem>
            <SelectItem value="ADMIN">{ROLES.ADMIN}</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <Button type="submit" variant="outline">
        <UserPlus aria-hidden="true" />
        Ajouter
      </Button>
    </form>
  );
}

export function Comptes({ moi }: { moi: string }) {
  const { data: comptes, isError, refetch } = useComptes();
  const [demande, setDemande] = useState<Confirmation | null>(null);
  return (
    <Section titre="Comptes">
      {isError ? (
        <EtatErreur
          description="Les comptes n'ont pas pu être lus."
          onReessayer={() => void refetch()}
        />
      ) : comptes ? (
        <ul className="divide-y" aria-label="Comptes autorisés">
          {comptes.map((c) => (
            <LigneCompte
              key={c.id}
              compte={c}
              moi={c.login.toLowerCase() === moi.toLowerCase()}
              demander={setDemande}
            />
          ))}
        </ul>
      ) : (
        <Skeleton className="h-16 w-full" />
      )}
      <AjouterCompte demander={setDemande} />
      <ConfirmerParCode
        demande={demande}
        onFermer={() => {
          setDemande(null);
        }}
      />
    </Section>
  );
}

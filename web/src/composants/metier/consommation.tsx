/**
 * Consommation d'un accès (session 30, DP-10) : jauges, arrêt et reprise, suivi par modèle.
 * Chaque chiffre dit d'où il vient ; ce qui n'est pas mesuré est écrit, jamais affiché à 0.
 */
import { CircleCheck, CircleHelp, Clock, KeyRound, OctagonX, Ticket } from "lucide-react";

import { DateRelative } from "@/composants/metier/valeurs";
import type { ArretAcces, ConsommationAcces, JaugeAcces, SourceMesure } from "@/donnees/types";
import {
  avertirNonMesurees,
  expliquerSource,
  jaugePrincipale,
  libelleFenetre,
  LIBELLES_SOURCE,
  partConsommee,
  partDuProjet,
  titreJauge,
} from "@/lib/acces";
import {
  formaterConsommationCourte,
  formaterDateCourte,
  formaterEuros,
  formaterQuantite,
  formaterTaux,
  pluriel,
} from "@/lib/format";
import { cn } from "@/lib/utils";

/** « Publié », « Estimé », « Mesuré » ou « Non mesuré » : du texte, pas seulement une couleur. */
function Source({ source }: { source: SourceMesure }) {
  return (
    <span
      className={cn(
        "rounded-md border px-1.5 py-px text-[11px] font-medium whitespace-nowrap",
        source === "PUBLIE" || source === "MESURE"
          ? "bg-muted text-foreground"
          : "border-dashed text-muted-foreground",
      )}
    >
      {LIBELLES_SOURCE[source]}
    </span>
  );
}

/** Un pourcentage publié date de la dernière passe : le dire évite de le croire en direct. */
function LuLe({ iso }: { iso: string }) {
  return (
    <>
      {" "}
      Lu <DateRelative iso={iso} />, le {formaterDateCourte(iso)}.
    </>
  );
}

/** Une limite d'un accès : consommé, seuil d'arrêt, limite et réinitialisation. */
export function JaugeLimite({
  jauge,
  acces,
  note = null,
  detail = true,
}: {
  jauge: JaugeAcces;
  acces: string;
  note?: string | null;
  /** Faux : sans la phrase sur l'origine du chiffre (Vue d'ensemble). */
  detail?: boolean;
}) {
  const part = partConsommee(jauge);
  const titre = titreJauge(jauge);
  const forfait = jauge.unite === "%";
  const consomme = jauge.consomme === null ? null : formaterQuantite(jauge.consomme, jauge.unite);
  const seuil = forfait
    ? `Arrêt à ${formaterTaux(jauge.arret)}`
    : `Arrêt à ${formaterTaux(jauge.arret)} (${formaterQuantite(jauge.seuil, jauge.unite)})`;
  const etat = jauge.atteinte ? "Seuil d'arrêt atteint" : seuil;
  const avertissement = avertirNonMesurees(jauge);
  const Icone = jauge.atteinte ? OctagonX : jauge.consomme === null ? CircleHelp : CircleCheck;
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <p className="min-w-0 text-sm break-words">{titre}</p>
        <p className="chiffres flex items-center gap-2 text-sm">
          {consomme === null ? null : (
            <span>
              <span className="font-semibold">{consomme}</span>
              <span className="text-muted-foreground">
                {forfait ? " du forfait" : ` sur ${formaterQuantite(jauge.limite, jauge.unite)}`}
              </span>
            </span>
          )}
          <Source source={jauge.source} />
        </p>
      </div>
      {part === null ? null : (
        <div
          role="meter"
          aria-label={`${acces}, ${titre}`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(part)}
          aria-valuetext={`${consomme ?? ""}, ${LIBELLES_SOURCE[jauge.source].toLowerCase()}. ${etat}.`}
          className="relative h-2 rounded-full bg-muted"
        >
          <div
            className={cn(
              "h-full rounded-full transition-[width] duration-200",
              jauge.atteinte ? "bg-etat-critique" : "bg-primary",
            )}
            style={{ width: `${part}%` }}
          />
          {jauge.arret < 100 ? (
            <span
              aria-hidden="true"
              className="absolute -top-1 h-4 w-0.5 rounded-full bg-foreground/60"
              style={{ left: `${jauge.arret}%` }}
            />
          ) : null}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 text-xs">
        <p
          className={cn(
            "flex items-center gap-1.5",
            jauge.atteinte ? "font-medium text-etat-critique-texte" : "text-muted-foreground",
          )}
        >
          <Icone aria-hidden="true" className="size-3.5 shrink-0" />
          {jauge.atteinte ? `${etat} (${formaterTaux(jauge.arret)})` : etat}
        </p>
        {jauge.reinitialisation && !jauge.atteinte ? (
          <p className="chiffres text-muted-foreground">
            Remise à zéro le {formaterDateCourte(jauge.reinitialisation)}
          </p>
        ) : null}
      </div>
      {jauge.partagee ? (
        <p className="chiffres text-xs text-muted-foreground">{partDuProjet(jauge)}</p>
      ) : null}
      {detail || jauge.source === "NON_MESURE" || jauge.unite_rapportee !== null ? (
        <p className="text-xs text-muted-foreground">
          {expliquerSource(jauge, note)}
          {jauge.releve_le === null ? null : <LuLe iso={jauge.releve_le} />}
          {avertissement ? ` ${avertissement}` : null}
        </p>
      ) : jauge.releve_le !== null ? (
        <p className="text-xs text-muted-foreground">
          Pourcentage publié par le fournisseur.
          <LuLe iso={jauge.releve_le} />
        </p>
      ) : avertissement ? (
        <p className="text-xs text-muted-foreground">{avertissement}</p>
      ) : null}
    </div>
  );
}

/** Arrêt d'un accès ou d'un de ses modèles, avec l'heure de la reprise automatique. */
function Arret({ arret }: { arret: ArretAcces }) {
  return (
    <p className="flex items-start gap-2 rounded-lg bg-etat-critique-fond px-3 py-2 text-sm text-etat-critique-texte">
      <Clock aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span className="min-w-0 break-words">
        <span className="font-medium">
          {arret.modele === null ? "Accès arrêté" : `Modèle ${arret.modele} arrêté`}
        </span>
        {arret.reprise === null ? (
          " : relevez une limite dans Réglages pour reprendre."
        ) : (
          <>
            {" "}
            : reprise automatique le {formaterDateCourte(arret.reprise)} (
            <DateRelative iso={arret.reprise} />)
          </>
        )}
      </span>
    </p>
  );
}

function EnTeteAcces({ acces }: { acces: ConsommationAcces }) {
  const abonnement = acces.type === "ABONNEMENT";
  const Icone = abonnement ? Ticket : KeyRound;
  const arrete = acces.arrets.some((a) => a.modele === null);
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
      <Icone aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
      <h3 className="min-w-0 font-mono text-sm font-medium break-words">{acces.nom}</h3>
      <span className="text-xs whitespace-nowrap text-muted-foreground">
        {abonnement ? "Abonnement" : "Clé d'API"}
      </span>
      <span
        className={cn(
          "ml-auto text-xs font-medium whitespace-nowrap",
          arrete ? "text-etat-critique-texte" : "text-etat-succes-texte",
        )}
      >
        {arrete ? "Arrêté" : "Disponible"}
      </span>
    </div>
  );
}

/** Accès sans limite réglée : ce qui est connu, sans jauge inventée. */
function SansLimite({ acces }: { acces: ConsommationAcces }) {
  const mesures = acces.par_modele.filter((m) => m.quantite !== null || m.montant_eur > 0);
  return (
    <div className="space-y-1 text-sm">
      {acces.publies.map((p) => (
        <div key={`${p.fenetre}-${p.nb}-${p.famille ?? ""}`}>
          <p className="flex flex-wrap items-center justify-between gap-2">
            <span>
              {libelleFenetre(p.fenetre, p.nb, false)}
              {p.famille ? ` · ${p.famille}` : ""}
            </span>
            <span className="chiffres flex items-center gap-2">
              <span className="font-semibold">{formaterTaux(p.taux)}</span>
              <Source source="PUBLIE" />
            </span>
          </p>
          <p className="text-xs text-muted-foreground">
            <LuLe iso={p.releve_le} />
          </p>
        </div>
      ))}
      {acces.publies.length === 0 && mesures.length === 0 ? (
        <p className="text-muted-foreground">
          {acces.par_modele.length > 0
            ? "Consommation non mesurée ce mois-ci."
            : "Pas encore utilisé ce mois-ci."}
        </p>
      ) : null}
      <p className="text-xs text-muted-foreground">
        Aucune limite réglée : cet accès s'arrête seulement si son fournisseur annonce l'épuisement.
      </p>
    </div>
  );
}

/** Vue d'ensemble : une jauge par accès, la plus proche de son seuil d'arrêt. */
export function ResumeAcces({ acces }: { acces: ConsommationAcces }) {
  const principale = jaugePrincipale(acces.jauges);
  const autres = acces.jauges.length - 1;
  return (
    <li className="space-y-2.5 py-4 first:pt-0 last:pb-0">
      <EnTeteAcces acces={acces} />
      {acces.arrets.map((a) => (
        <Arret key={a.modele ?? ""} arret={a} />
      ))}
      {principale === null ? (
        <SansLimite acces={acces} />
      ) : (
        <>
          <JaugeLimite
            jauge={principale}
            acces={acces.nom}
            note={acces.note_forfait}
            detail={false}
          />
          {autres > 0 ? (
            <p className="text-xs text-muted-foreground">
              {pluriel(autres, "autre limite", "autres limites")} dans Coûts
            </p>
          ) : null}
        </>
      )}
    </li>
  );
}

/** Coûts : toutes les limites d'un accès et ce que chaque modèle y consomme ce mois-ci. */
export function CarteConsommation({ acces }: { acces: ConsommationAcces }) {
  return (
    <li className="space-y-4 rounded-xl border bg-card p-4 shadow-1 sm:p-5">
      <EnTeteAcces acces={acces} />
      {acces.arrets.map((a) => (
        <Arret key={a.modele ?? ""} arret={a} />
      ))}
      {acces.jauges.length === 0 ? (
        <SansLimite acces={acces} />
      ) : (
        <div className="space-y-5">
          {acces.jauges.map((j) => (
            <JaugeLimite key={j.cle} jauge={j} acces={acces.nom} note={acces.note_forfait} />
          ))}
        </div>
      )}
      {acces.par_modele.length > 0 ? (
        <div className="border-t pt-3">
          <h4 className="text-xs font-medium text-muted-foreground">Par modèle, ce mois-ci</h4>
          <ul className="mt-1.5 space-y-1.5 text-sm">
            {acces.par_modele.map((m) => (
              <li
                key={`${m.modele ?? ""}-${m.unite ?? ""}`}
                className="flex flex-wrap items-baseline justify-between gap-x-3"
              >
                <span className="min-w-0 font-mono text-xs break-all">
                  {m.modele ?? "modèle inconnu"}
                </span>
                <span className="chiffres text-right">
                  <span className="font-medium">
                    {acces.type === "CLE_API"
                      ? formaterEuros(m.montant_eur)
                      : formaterConsommationCourte(m.quantite, m.unite)}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {" "}
                    · {pluriel(m.appels, "appel")}
                    {m.non_mesures > 0 && m.quantite !== null
                      ? `, dont ${m.non_mesures} non mesuré${m.non_mesures > 1 ? "s" : ""}`
                      : ""}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </li>
  );
}

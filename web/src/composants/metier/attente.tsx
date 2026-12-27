/** Rien ne peut avancer (RP-24) : ce qui attend, pourquoi, jusqu'à quand et l'action possible. */
import { Link } from "@tanstack/react-router";
import { ArrowUpRight, Hourglass, Play } from "lucide-react";
import { Fragment } from "react";

import { TexteAgent } from "@/composants/metier/texte-agent";
import { Button } from "@/composants/ui/button";
import { maintenant } from "@/donnees/horloge";
import type { AttenteProjet, AttenteSession, Session } from "@/donnees/types";
import { titreAttente } from "@/lib/attente";
import { formaterDateCourte, formaterDuree, LIBELLES_TYPE_PASSE } from "@/lib/format";

function Action({ attente }: { attente: AttenteProjet }) {
  if (attente.action === "RELEVER_LIMITE") {
    const contenu = (
      <>
        <ArrowUpRight aria-hidden="true" />
        Relever la limite
      </>
    );
    return (
      <Button asChild>
        {attente.escalade_id ? (
          <Link to="/escalades/$escaladeId" params={{ escaladeId: attente.escalade_id }}>
            {contenu}
          </Link>
        ) : (
          <Link to="/reglages" hash="acces">
            {contenu}
          </Link>
        )}
      </Button>
    );
  }
  const session = attente.sessions[0];
  if (attente.action !== "REPRENDRE_SESSION" || !session) return null;
  return (
    <Button asChild>
      <Link to="/sessions/$numero" params={{ numero: session.numero }}>
        <Play aria-hidden="true" />
        Voir la session {session.numero}
      </Link>
    </Button>
  );
}

/** La raison d'attente d'une session ; les sessions qu'elle nomme sont des liens. */
export function RaisonAttente({ attente }: { attente: AttenteSession }) {
  if (attente.sessions.length === 0) return <TexteAgent>{attente.raison}</TexteAgent>;
  // Les numéros du plan sont faits de lettres et de chiffres : rien à échapper.
  const morceaux = attente.raison.split(new RegExp(`\\b(${attente.sessions.join("|")})\\b`));
  return morceaux.map((m, i) =>
    attente.sessions.includes(m) ? (
      <Link
        key={i}
        to="/sessions/$numero"
        params={{ numero: m }}
        className="chiffres font-semibold underline underline-offset-4"
      >
        {m}
      </Link>
    ) : (
      <Fragment key={i}>{m}</Fragment>
    ),
  );
}

/** Sessions prêtes, bloquées ou validées qu'autre chose retient : Vue d'ensemble (RP-44). */
export function SessionsQuiAttendent({ sessions }: { sessions: Session[] }) {
  const visibles = sessions.slice(0, 5);
  return (
    <div className="mt-4 border-t pt-4">
      <h3 className="flex items-center gap-1.5 text-sm font-medium">
        <Hourglass aria-hidden="true" className="size-4 text-muted-foreground" />
        En attente
      </h3>
      <ul className="mt-2 space-y-2 text-sm">
        {visibles.map((s) => (
          <li key={s.numero} className="break-words">
            <Link
              to="/sessions/$numero"
              params={{ numero: s.numero }}
              className="font-medium underline-offset-4 hover:underline"
            >
              <span className="chiffres text-muted-foreground">{s.numero}</span> {s.nom}
            </Link>
            <span className="block text-muted-foreground">
              {s.attente ? <RaisonAttente attente={s.attente} /> : null}
            </span>
          </li>
        ))}
      </ul>
      {sessions.length > visibles.length ? (
        <Button asChild variant="link" size="sm" className="mt-1 px-0">
          <Link to="/sessions">Voir toutes les sessions</Link>
        </Button>
      ) : null}
    </div>
  );
}

export function CarteAttente({ attente }: { attente: AttenteProjet }) {
  return (
    <section
      aria-labelledby="titre-attente"
      className="space-y-3 rounded-xl border border-etat-alerte/50 bg-etat-alerte-fond p-4 sm:p-5"
    >
      <h2
        id="titre-attente"
        className="flex items-center gap-2 text-base font-semibold text-etat-alerte-texte"
      >
        <Hourglass aria-hidden="true" className="size-5 shrink-0" />
        {titreAttente(attente)}
      </h2>
      {attente.sessions.length > 0 ? (
        <ul className="space-y-2 text-sm">
          {attente.sessions.map((s) => (
            <li key={s.numero} className="break-words">
              <Link
                to="/sessions/$numero"
                params={{ numero: s.numero }}
                className="font-semibold underline-offset-4 hover:underline"
              >
                Session {s.numero}, {s.nom}
              </Link>
              {s.type_passe ? ` · ${LIBELLES_TYPE_PASSE[s.type_passe]} en attente` : null}
              <span className="block">
                <TexteAgent>{s.raison}</TexteAgent>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm break-words">
          <TexteAgent>{attente.raison}</TexteAgent>
        </p>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="min-w-0 text-sm">
          {attente.reprise ? (
            <>
              <span className="font-medium">Reprise prévue : </span>
              <span className="chiffres">{formaterDateCourte(attente.reprise)}</span>, sans rien
              faire.
            </>
          ) : attente.action === "RELEVER_LIMITE" ? (
            "Aucune heure de reprise connue."
          ) : null}
          {attente.depuis ? (
            <span className="block text-xs text-muted-foreground">
              En attente depuis{" "}
              {formaterDuree(maintenant().getTime() - new Date(attente.depuis).getTime())}
            </span>
          ) : null}
        </p>
        <Action attente={attente} />
      </div>
    </section>
  );
}

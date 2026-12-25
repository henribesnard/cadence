import { Bot, Command, Inbox, PanelRight } from "lucide-react";
import { useState, type ReactNode } from "react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { EnTeteEcran } from "@/composants/metier/ecran";
import { CarteEscalade, FormulaireReponse } from "@/composants/metier/escalades";
import {
  EtatErreur,
  EtatVide,
  SqueletteCartes,
  SqueletteTableau,
} from "@/composants/metier/etats-ecran";
import { GraphePlan } from "@/composants/metier/graphe-plan";
import { BarreAvancement, JaugeBudget } from "@/composants/metier/jauges";
import { PanneauLateral } from "@/composants/metier/panneau-lateral";
import { CartePasse, FrisePasses } from "@/composants/metier/passes";
import { TableauFiltrable } from "@/composants/metier/tableau-filtrable";
import { Touche } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { Switch } from "@/composants/ui/switch";
import { useRaccourcis } from "@/coquille/raccourcis";
import { ETATS_DIALOGUE } from "@/donnees/dialogue-fictif";
import { AGENTS, creerJeu } from "@/donnees/fictives";
import { ETATS_SESSION } from "@/donnees/types";
import { ETATS } from "@/lib/etats";

const jeu = creerJeu("nominal");

function Bloc({
  titre,
  description,
  children,
}: {
  titre: string;
  description?: string;
  children: ReactNode;
}) {
  const id = `cat-${titre
    .toLowerCase()
    .normalize("NFD")
    .replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <section aria-labelledby={id} className="scroll-mt-20 space-y-3">
      <div>
        <h2 id={id} className="text-base font-semibold">
          {titre}
        </h2>
        {description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
      </div>
      <div className="rounded-xl border bg-card p-4 shadow-1 sm:p-5">{children}</div>
    </section>
  );
}

function Nuancier({ jeton, libelle }: { jeton: string; libelle: string }) {
  return (
    <li className="flex items-center gap-2.5">
      <span
        aria-hidden="true"
        className="size-9 shrink-0 rounded-lg border shadow-1"
        style={{ background: `var(--${jeton})` }}
      />
      <span className="min-w-0">
        <span className="block text-sm font-medium">{libelle}</span>
        <span className="block truncate font-mono text-xs text-muted-foreground">--{jeton}</span>
      </span>
    </li>
  );
}

const JETONS_BASE = [
  ["background", "Fond"],
  ["card", "Carte"],
  ["muted", "Atténué"],
  ["foreground", "Texte"],
  ["muted-foreground", "Texte secondaire"],
  ["border", "Bordure"],
  ["primary", "Action principale"],
  ["ring", "Focus"],
  ["destructive", "Destructif"],
] as const;

export function EcranCatalogue() {
  const { ouvrirPalette } = useRaccourcis();
  const [panneau, setPanneau] = useState(false);
  const escalade = jeu.escalades.find((e) => e.etat === "OUVERTE");
  const passes = jeu.passes.filter((p) => p.session_numero === "08");
  const passeEnCours = jeu.passes.find((p) => p.etat === "EN_COURS");

  return (
    <div className="space-y-8">
      <EnTeteEcran
        titre="Catalogue des composants"
        description="Système de design de Cadence : jetons, états et composants, en thème clair et sombre. Référence pour toutes les sessions d'interface (docs/DESIGN.md)."
      />

      <Bloc
        titre="Les neuf états de session"
        description="Une couleur, une icône et un libellé fixes, identiques dans tout l'interface."
      >
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {ETATS_SESSION.map((e) => (
            <li key={e} className="flex items-center justify-between gap-3 rounded-lg border p-3">
              <BadgeEtat etat={e} />
              <span className="text-right font-mono text-xs text-muted-foreground">
                {ETATS[e].jeton}
                <br />
                {ETATS[e].nomIcone}
              </span>
            </li>
          ))}
        </ul>
      </Bloc>

      {import.meta.env.VITE_API_URL ? null : (
        <Bloc
          titre="Maquette : dialogue avec Cadence"
          description="Session 33, étape A. Données fictives, rien n'est branché."
        >
          <ul className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
            {Object.entries(ETATS_DIALOGUE).map(([etat, { libelle, chemin }]) => (
              <li key={etat}>
                <a
                  href={`${chemin}?dialogue=${etat}`}
                  className="inline-block py-1 font-medium text-primary underline-offset-4 hover:underline"
                >
                  {libelle}
                </a>
              </li>
            ))}
          </ul>
        </Bloc>
      )}

      <Bloc titre="Couleurs" description="Jetons en variables CSS, redéfinis par le thème sombre.">
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {JETONS_BASE.map(([j, l]) => (
            <Nuancier key={j} jeton={j} libelle={l} />
          ))}
        </ul>
        <ul className="mt-5 grid grid-cols-1 gap-3 border-t pt-5 sm:grid-cols-2 lg:grid-cols-4">
          {["neutre", "info", "info-cyan", "actif", "recette", "alerte", "critique", "succes"].map(
            (e) => (
              <Nuancier key={e} jeton={`etat-${e}`} libelle={`État ${e}`} />
            ),
          )}
        </ul>
      </Bloc>

      <Bloc titre="Typographie, rayons, ombres et mouvement">
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="space-y-2">
            <p className="text-2xl font-semibold tracking-tight">Titre d'écran · 24 px</p>
            <p className="text-base font-semibold">Titre de section · 16 px</p>
            <p className="text-sm">Texte courant · 14 px, Inter</p>
            <p className="text-xs text-muted-foreground">Texte secondaire · 12 px</p>
            <p className="chiffres text-sm">Chiffres tabulaires : 1 234,50 € · 1 h 12</p>
            <p className="font-mono text-sm">Code et identifiants : session/08-numerotation</p>
          </div>
          <div className="space-y-4">
            <div className="flex flex-wrap gap-3">
              {["sm", "md", "lg", "xl"].map((r) => (
                <div
                  key={r}
                  className="flex size-16 items-center justify-center border-2 border-primary/60 bg-primary/10 text-xs"
                  style={{ borderRadius: `var(--radius-${r})` }}
                >
                  {r}
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-4">
              {[1, 2, 3].map((o) => (
                <div
                  key={o}
                  className="flex size-16 items-center justify-center rounded-lg bg-card text-xs"
                  style={{ boxShadow: `var(--ombre-${o})` }}
                >
                  ombre {o}
                </div>
              ))}
            </div>
            <p className="text-sm text-muted-foreground">
              Transitions : 150 ms (rapide) et 200 ms (normale). Pulsation lente de l'état « En
              développement ». Animations réduites si le système le demande.
            </p>
          </div>
        </div>
      </Bloc>

      <Bloc titre="Boutons et champs">
        <div className="flex flex-wrap items-center gap-2">
          <Button>Action principale</Button>
          <Button variant="secondary">Secondaire</Button>
          <Button variant="outline">Contour</Button>
          <Button variant="ghost">Discret</Button>
          <Button variant="destructive">Destructif</Button>
          <Button disabled>Désactivé</Button>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="cat-champ">Champ</Label>
            <Input id="cat-champ" placeholder="Texte d'exemple" />
          </div>
          <div className="flex items-center gap-2 self-end pb-2">
            <Switch id="cat-switch" defaultChecked />
            <Label htmlFor="cat-switch">Interrupteur</Label>
          </div>
        </div>
      </Bloc>

      <Bloc titre="Carte et frise de passes">
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="space-y-3">
            {passeEnCours ? (
              <CartePasse
                passe={passeEnCours}
                agent={AGENTS.find((a) => a.id === passeEnCours.agent_id)}
              />
            ) : null}
          </div>
          <FrisePasses passes={passes} agents={AGENTS} />
        </div>
      </Bloc>

      {escalade ? (
        <Bloc
          titre="Carte d'escalade et options"
          description="Options en cartes avec conséquences, recommandation mise en avant ; flèches pour changer d'option."
        >
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <CarteEscalade escalade={escalade} />
            <FormulaireReponse escalade={escalade} enCours={false} onRepondre={() => undefined} />
          </div>
        </Bloc>
      ) : null}

      <Bloc titre="Jauges">
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <JaugeBudget libelle="Dans le budget" consomme={92.4} plafond={250} />
          <JaugeBudget libelle="Seuil d'alerte" consomme={205.3} plafond={250} />
          <JaugeBudget libelle="Budget dépassé" consomme={281.4} plafond={250} />
        </div>
        <div className="mt-6 border-t pt-5">
          <BarreAvancement sessions={jeu.sessions} />
        </div>
      </Bloc>

      <Bloc
        titre="Graphe du plan"
        description="Placement automatique (dagre), chemin critique surligné, jalons humains en losanges."
      >
        <GraphePlan
          sessions={jeu.sessions}
          jalons={jeu.jalons}
          filtre={null}
          selection={null}
          onOuvrir={() => undefined}
          className="h-[420px]"
        />
      </Bloc>

      <Bloc titre="Tableau filtrable">
        <TableauFiltrable
          libelle="Exemple de tableau"
          lignes={AGENTS}
          cle={(a) => a.id}
          texteRecherche={(a) => `${a.libelle} ${a.fournisseur}`}
          colonnes={[
            { id: "nom", titre: "Agent", rendu: (a) => a.libelle, tri: (a) => a.libelle },
            {
              id: "fournisseur",
              titre: "Fournisseur",
              rendu: (a) => a.fournisseur,
              tri: (a) => a.fournisseur,
            },
            {
              id: "passes",
              titre: "Passes",
              rendu: (a) => <span className="chiffres">{a.nb_passes}</span>,
              tri: (a) => a.nb_passes ?? 0,
            },
          ]}
          filtres={[
            {
              id: "fournisseur",
              titre: "Fournisseur",
              options: [...new Set(AGENTS.map((a) => a.fournisseur))].map((f) => ({
                valeur: f,
                libelle: f,
              })),
              valeurDe: (a) => a.fournisseur,
            },
          ]}
          carte={(a) => (
            <p className="text-sm">
              {a.libelle} · {a.fournisseur}
            </p>
          )}
        />
      </Bloc>

      <Bloc titre="Palette de commandes et panneau latéral">
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="outline"
            onClick={() => {
              ouvrirPalette(true);
            }}
          >
            <Command aria-hidden="true" />
            Ouvrir la palette <Touche>Ctrl K</Touche>
          </Button>
          <Button
            variant="outline"
            onClick={() => {
              setPanneau(true);
            }}
          >
            <PanelRight aria-hidden="true" />
            Ouvrir un panneau latéral
          </Button>
        </div>
        <PanneauLateral
          ouvert={panneau}
          onFermer={() => {
            setPanneau(false);
          }}
          titre="Panneau latéral"
          description="Détail sans quitter l'écran ; Échap pour fermer."
        >
          <p className="text-sm text-muted-foreground">Contenu du panneau.</p>
        </PanneauLateral>
      </Bloc>

      <Bloc titre="États vides, chargement et erreurs">
        <div data-demonstration="" className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <EtatVide
            icone={Inbox}
            titre="Aucune escalade en attente"
            description="Tout est à jour. Les nouvelles questions des agents apparaîtront ici."
            action={<Button variant="outline">Voir l'historique</Button>}
          />
          <EtatVide
            icone={Bot}
            titre="Aucun agent disponible"
            description="Déclarez une clé d'API ou un abonnement dans les réglages."
          />
          <SqueletteCartes nombre={2} />
          <SqueletteTableau lignes={3} />
          <EtatErreur
            className="lg:col-span-2"
            description="Le serveur de Cadence ne répond pas. Vérifiez votre connexion."
            onReessayer={() => undefined}
          />
        </div>
      </Bloc>
    </div>
  );
}

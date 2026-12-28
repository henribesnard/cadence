import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Flag, Route } from "lucide-react";
import { memo, useMemo, useRef } from "react";

import type { Jalon, Session } from "@/donnees/types";
import { ETATS, ETATS_TERMINES } from "@/lib/etats";
import {
  cadrageInitial,
  cheminCritique,
  placerGraphe,
  TAILLE_JALON,
  TAILLE_NOEUD,
} from "@/lib/plan";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

import { BadgeEtat } from "./badge-etat";

interface DonneesSession extends Record<string, unknown> {
  session: Session;
  critique: boolean;
  attenue: boolean;
  selectionnee: boolean;
  onOuvrir: (numero: string) => void;
}

interface DonneesJalon extends Record<string, unknown> {
  jalon: Jalon;
}

type NoeudSession = Node<DonneesSession, "session">;
type NoeudJalon = Node<DonneesJalon, "jalon">;

const NoeudSessionVue = memo(function NoeudSessionVue({ data }: NodeProps<NoeudSession>) {
  const { session, critique, attenue, selectionnee, onOuvrir } = data;
  const d = ETATS[session.etat];
  return (
    <>
      <Handle
        type="target"
        position={Position.Left}
        className="!size-1.5 !border-0 !bg-border"
        isConnectable={false}
      />
      <button
        type="button"
        onClick={() => {
          onOuvrir(session.numero);
        }}
        style={{ width: TAILLE_NOEUD.largeur, height: TAILLE_NOEUD.hauteur }}
        className={cn(
          "flex flex-col justify-between rounded-lg border border-l-4 bg-card px-3 py-1.5 text-left shadow-1 transition-[box-shadow,opacity] duration-150",
          "hover:shadow-2 focus-visible:ring-[3px] focus-visible:ring-ring/60 focus-visible:outline-none",
          d.classeBordure,
          critique && "ring-2 ring-primary/70",
          selectionnee && "ring-[3px] ring-ring",
          attenue && "opacity-35",
        )}
      >
        <span className="flex w-full items-baseline gap-2" title={session.nom}>
          <span className="chiffres text-xs font-semibold text-muted-foreground">
            <span className="sr-only">Session </span>
            {session.numero}
          </span>
          <span
            className={cn(
              "line-clamp-3 min-w-0 text-[13px] leading-tight font-semibold break-words",
              d.barre && "line-through",
            )}
          >
            {session.nom}
          </span>
        </span>
        <span className="flex items-center justify-between gap-2">
          <BadgeEtat etat={session.etat} court taille="sm" />
          {critique ? (
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-primary">
              <Route aria-hidden="true" className="size-3" />
              Critique
            </span>
          ) : (
            <span className="sr-only">.</span>
          )}
        </span>
      </button>
      <Handle
        type="source"
        position={Position.Right}
        className="!size-1.5 !border-0 !bg-border"
        isConnectable={false}
      />
    </>
  );
});

const NoeudJalonVue = memo(function NoeudJalonVue({ data }: NodeProps<NoeudJalon>) {
  const leve = data.jalon.etat === "LEVE";
  return (
    <div
      role="img"
      aria-label={`Jalon humain ${data.jalon.code} : ${data.jalon.libelle}. ${leve ? "Levé" : "À lever par le porteur"}.`}
      title={`${data.jalon.code} — ${data.jalon.libelle}`}
      style={{ width: TAILLE_JALON.largeur, height: TAILLE_JALON.hauteur }}
      className="relative flex items-center justify-center"
    >
      <span
        aria-hidden="true"
        className={cn(
          "absolute inset-2 rotate-45 rounded-md border-2 shadow-1",
          leve
            ? "border-etat-succes bg-etat-succes-fond"
            : "border-etat-alerte bg-etat-alerte-fond",
        )}
      />
      <span
        className={cn(
          "relative flex flex-col items-center text-[10px] font-bold",
          leve ? "text-etat-succes-texte" : "text-etat-alerte-texte",
        )}
      >
        <Flag aria-hidden="true" className="size-3" />
        {data.jalon.code}
      </span>
      <Handle
        type="source"
        position={Position.Right}
        className="!size-1 !border-0 !bg-transparent"
        isConnectable={false}
      />
    </div>
  );
});

const TYPES_NOEUDS = { session: NoeudSessionVue, jalon: NoeudJalonVue };

export interface PropsGraphe {
  sessions: Session[];
  jalons: Jalon[];
  /** Numéros mis en avant par le filtre ; les autres sont atténués. `null` = aucun filtre. */
  filtre: ReadonlySet<string> | null;
  selection: string | null;
  onOuvrir: (numero: string) => void;
  className?: string;
}

/**
 * Graphe du plan : couleurs d'état, chemin critique surligné, jalons humains en losanges. La
 * minicarte et le zoom ont leur bande sous le graphe : ils ne couvrent aucune session (RL-34).
 */
export function GraphePlan(props: PropsGraphe) {
  return (
    <ReactFlowProvider>
      <Graphe {...props} />
    </ReactFlowProvider>
  );
}

function Graphe({ sessions, jalons, filtre, selection, onOuvrir, className }: PropsGraphe) {
  const { sombre } = useTheme();
  const cadre = useRef<HTMLDivElement>(null);
  const critique = useMemo(() => cheminCritique(sessions), [sessions]);

  const { noeuds, liens } = useMemo(() => {
    const codesJalons = jalons
      .map((j) => j.code)
      .filter((c) => sessions.some((s) => s.jalons.includes(c)));
    const positions = placerGraphe(sessions, codesJalons);
    const surChemin = new Set(critique);
    const aretesCritiques = new Set(critique.slice(1).map((n, i) => `${critique[i] ?? ""}->${n}`));

    const noeuds: (NoeudSession | NoeudJalon)[] = [
      ...sessions.map((s): NoeudSession => ({
        id: s.numero,
        type: "session",
        position: positions.get(s.numero) ?? { x: 0, y: 0 },
        data: {
          session: s,
          critique: surChemin.has(s.numero),
          attenue: filtre !== null && !filtre.has(s.numero),
          selectionnee: selection === s.numero,
          onOuvrir,
        },
        draggable: false,
        selectable: false,
        focusable: false,
        // Nœud ni déplaçable ni sélectionnable : React Flow lui retire les événements de
        // pointeur ; le bouton qu'il contient doit pourtant rester cliquable à la souris.
        style: { pointerEvents: "all" },
      })),
      ...jalons
        .filter((j) => codesJalons.includes(j.code))
        .map((j): NoeudJalon => ({
          id: `jalon:${j.code}`,
          type: "jalon",
          position: positions.get(`jalon:${j.code}`) ?? { x: 0, y: 0 },
          data: { jalon: j },
          draggable: false,
          selectable: false,
          focusable: false,
        })),
    ];

    const numeros = new Set(sessions.map((s) => s.numero));
    const liens: Edge[] = [];
    for (const s of sessions) {
      for (const dep of s.dependances) {
        if (!numeros.has(dep)) continue;
        const estCritique = aretesCritiques.has(`${dep}->${s.numero}`);
        liens.push({
          id: `${dep}->${s.numero}`,
          source: dep,
          target: s.numero,
          type: "smoothstep",
          focusable: false,
          animated: false,
          style: {
            stroke: estCritique ? "var(--primary)" : "var(--input)",
            strokeWidth: estCritique ? 2.25 : 1.25,
          },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            width: 14,
            height: 14,
            color: estCritique ? "var(--primary)" : "var(--input)",
          },
        });
      }
      for (const j of s.jalons) {
        if (!codesJalons.includes(j)) continue;
        liens.push({
          id: `jalon:${j}->${s.numero}`,
          source: `jalon:${j}`,
          target: s.numero,
          type: "smoothstep",
          focusable: false,
          style: { stroke: "var(--etat-alerte)", strokeWidth: 1.25, strokeDasharray: "4 3" },
        });
      }
    }
    return { noeuds, liens };
  }, [sessions, jalons, critique, filtre, selection, onOuvrir]);

  return (
    <div
      className={cn(
        "flex h-full min-h-[420px] w-full flex-col overflow-hidden rounded-xl border bg-card",
        className,
      )}
    >
      <div ref={cadre} className="min-h-0 flex-1">
        <ReactFlow
          nodes={noeuds}
          edges={liens}
          nodeTypes={TYPES_NOEUDS}
          forceColorMode={sombre ? "dark" : "light"}
          onInit={(graphe) => {
            const boite = cadre.current?.getBoundingClientRect();
            if (!boite) return;
            const places = noeuds.map((n) => ({
              ...n.position,
              ...(n.type === "jalon" ? TAILLE_JALON : TAILLE_NOEUD),
              aSuivre: n.type === "session" && !ETATS_TERMINES.has(n.data.session.etat),
            }));
            void graphe.setViewport(
              cadrageInitial(places, { largeur: boite.width, hauteur: boite.height }),
            );
          }}
          minZoom={0.2}
          maxZoom={1.6}
          nodesDraggable={false}
          nodesConnectable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          elementsSelectable={false}
          aria-label="Graphe des sessions du plan"
        >
          <Background variant={BackgroundVariant.Dots} gap={18} size={1} color="var(--border)" />
        </ReactFlow>
      </div>
      <div className="flex items-center gap-3 border-t px-3 py-2">
        <MiniMap
          pannable
          zoomable
          ariaLabel="Vue d'ensemble du graphe"
          style={{ width: 160, height: 64 }}
          className="!static !m-0 !hidden !rounded-md !border !bg-card md:!block"
          maskColor="color-mix(in oklch, var(--background) 70%, transparent)"
          nodeColor={(n) =>
            n.type === "jalon"
              ? "var(--etat-alerte)"
              : `var(--${ETATS[(n.data as DonneesSession).session.etat].jeton})`
          }
          nodeBorderRadius={4}
        />
        <Controls
          showInteractive={false}
          orientation="horizontal"
          className="!static !m-0"
          aria-label="Zoom du graphe"
        />
      </div>
    </div>
  );
}

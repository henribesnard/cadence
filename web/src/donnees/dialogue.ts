/** Dialogue avec Cadence (session 33) : types de l'API, repris tels quels par l'écran. */
import type { Schemas } from "@/api/client";

export type Conversation = Schemas["ConversationLue"];
export type ChoixAssistant = Schemas["ChoixAssistant"];
export type Echange = Schemas["EchangeLu"];
export type ReponseCadence = Schemas["ReponseAssistant"];
export type ActionPreparee = Schemas["ActionLue"];
export type LienEcran = Schemas["LienEcran"];
export type QuestionPosee = Schemas["QuestionPosee"];
export type FragmentReponse = Schemas["FragmentReponse"];

export const AIDE_QUESTION = "Que dois-je répondre à cette question ?";

/** Le code y répond seul, sans IA et sans coût (`domaine/assistant.py`). */
export const QUESTIONS_FREQUENTES = [
  { texte: "Où en est le projet ?", frequente: "AVANCEMENT" },
  { texte: "Pourquoi c'est arrêté ?", frequente: "ARRET" },
  { texte: "Combien ai-je dépensé ?", frequente: "DEPENSES" },
  { texte: "Que dois-je faire ?", frequente: "A_FAIRE" },
] as const satisfies QuestionPosee[];

/** Lit un flux `application/x-ndjson` : une ligne, un fragment. Rend l'échange final. */
export async function lireFlux(
  flux: ReadableStream<Uint8Array>,
  surFragment: (fragment: FragmentReponse) => void,
): Promise<Echange | null> {
  const lecteur = flux.pipeThrough(new TextDecoderStream() as TransformStream<Uint8Array, string>);
  let reste = "";
  let echange: Echange | null = null;
  const traiter = (ligne: string) => {
    if (ligne.trim() === "") return;
    const fragment = JSON.parse(ligne) as FragmentReponse;
    if (fragment.echange) echange = fragment.echange;
    else surFragment(fragment);
  };
  const curseur = lecteur.getReader();
  for (;;) {
    const { done, value } = await curseur.read();
    if (done) break;
    const lignes = (reste + value).split("\n");
    reste = lignes.pop() ?? "";
    lignes.forEach(traiter);
  }
  traiter(reste);
  return echange;
}

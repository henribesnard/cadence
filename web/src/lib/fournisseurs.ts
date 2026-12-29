/**
 * Règles de saisie d'une clé d'API et de ses tarifs (session 34). Code pur et testé.
 *
 * Les prix restent des textes exacts jusqu'au serveur : il fait seul la conversion en euros. Ce que
 * l'écran affiche en euros est un aperçu.
 */
import type { FournisseurCle, ModeleDeLaCle, TarifLu, TarifSaisi, TauxLu } from "@/donnees/types";

import { formaterEurosFins } from "./format";

/** Prix d'un modèle en cours de saisie, tels que tapés. */
export interface LigneTarif {
  modele: string;
  entree: string;
  sortie: string;
  devise: string;
  /** Tarif des longs appels publié par le fournisseur : repris tel quel. */
  long: { seuil: number; entree: string; sortie: string } | null;
}

/** Taux de change d'une devise, tel que tapé : unités de la devise pour 1 euro. */
export interface LigneTaux {
  valeur: string;
  le: string;
}

export const DEVISES = ["EUR", "USD", "CNY", "GBP"] as const;

const SIX_DECIMALES = /^\d{1,6}(?:\.\d{1,6})?$/;

/** « 1 234,50 » → « 1234.50 » ; `null` si ce n'est pas un nombre positif à six décimales au plus. */
export function lireDecimal(texte: string): string | null {
  const propre = texte.trim().replace(/\s/g, "").replace(",", ".");
  return SIX_DECIMALES.test(propre) ? propre : null;
}

/** « 0.210000 » → « 0,21 ». */
export function ecrireDecimal(valeur: string | number): string {
  const [entier = "0", decimales = ""] = String(valeur).split(".");
  const utiles = decimales.replace(/0+$/, "");
  return utiles === "" ? entier : `${entier},${utiles}`;
}

/**
 * Devise proposée quand le fournisseur n'a pas de prix connu pour ce modèle : celle de sa page de
 * tarifs. Inconnue : le dollar, la plus courante, et l'écran demande de vérifier.
 */
export function deviseProposee(fournisseur: FournisseurCle): string {
  return fournisseur.devise ?? "USD";
}

export function ligneTarif(modele: string, tarif: TarifLu | null, devise: string): LigneTarif {
  return {
    modele,
    entree: tarif ? ecrireDecimal(tarif.entree) : "",
    sortie: tarif ? ecrireDecimal(tarif.sortie) : "",
    devise: tarif?.devise ?? devise,
    long:
      tarif?.seuil_long != null && tarif.entree_long != null && tarif.sortie_long != null
        ? {
            seuil: tarif.seuil_long,
            entree: tarif.entree_long,
            sortie: tarif.sortie_long,
          }
        : null,
  };
}

/** Taux proposés par la BCE, prêts à être corrigés ; vides pour une devise sans taux. */
export function lignesTaux(taux: readonly TauxLu[]): Record<string, LigneTaux> {
  const lignes: Record<string, LigneTaux> = {};
  for (const devise of DEVISES) {
    if (devise === "EUR") continue;
    const lu = taux.find((t) => t.devise === devise);
    lignes[devise] = { valeur: lu ? ecrireDecimal(lu.valeur) : "", le: lu?.le ?? "" };
  }
  return lignes;
}

export function sansPrix(ligne: LigneTarif): boolean {
  return ligne.entree.trim() === "" && ligne.sortie.trim() === "";
}

/** Premier problème d'une ligne, ou `null` ; une ligne vide est permise : le modèle attendra. */
export function erreurTarif(ligne: LigneTarif): string | null {
  if (sansPrix(ligne)) return null;
  if (lireDecimal(ligne.entree) === null || lireDecimal(ligne.sortie) === null) {
    return "Indiquez les deux prix, par million de jetons (ex. 0,21).";
  }
  return null;
}

/** Devises des lignes remplies qui demandent un taux. */
export function devisesAConvertir(lignes: readonly LigneTarif[]): string[] {
  return [
    ...new Set(lignes.filter((l) => !sansPrix(l) && l.devise !== "EUR").map((l) => l.devise)),
  ];
}

export function erreurTaux(taux: LigneTaux | undefined): string | null {
  const valeur = taux ? lireDecimal(taux.valeur) : null;
  if (valeur === null || Number(valeur) < 0.01) return "Indiquez le taux (ex. 1,12).";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(taux?.le ?? "")) return "Indiquez la date de ce taux.";
  return null;
}

/** Les prix et taux saisis sont-ils envoyables ? */
export function tarifsValides(lignes: LigneTarif[], taux: Record<string, LigneTaux>): boolean {
  return (
    lignes.every((l) => erreurTarif(l) === null) &&
    devisesAConvertir(lignes).every((d) => erreurTaux(taux[d]) === null)
  );
}

/** Aperçu en euros d'un prix saisi ; `null` si le prix ou le taux manque. */
export function apercuEuros(
  prix: string,
  devise: string,
  taux: Record<string, LigneTaux>,
): string | null {
  const valeur = lireDecimal(prix);
  if (valeur === null) return null;
  const change = devise === "EUR" ? "1" : lireDecimal(taux[devise]?.valeur ?? "");
  if (change === null || Number(change) <= 0) return null;
  // Quatre décimales au besoin, comme les prix publiés en dollars.
  return formaterEurosFins(Number(valeur) / Number(change));
}

/** Prix saisi, en euros ; `null` si le prix ou le taux manque. */
function enEuros(l: LigneTarif, taux: Record<string, LigneTaux>): [number, number] | null {
  const entree = lireDecimal(l.entree);
  const sortie = lireDecimal(l.sortie);
  const change = l.devise === "EUR" ? "1" : lireDecimal(taux[l.devise]?.valeur ?? "");
  if (entree === null || sortie === null || change === null || Number(change) <= 0) return null;
  return [Number(entree) / Number(change), Number(sortie) / Number(change)];
}

/** Les noms d'un même modèle dont les prix diffèrent une fois en euros ; [] : tout concorde. */
export function prixDifferents(
  lignes: readonly LigneTarif[],
  principal: (modele: string) => string,
  taux: Record<string, LigneTaux>,
): string[][] {
  const groupes = new Map<string, { modele: string; prix: string }[]>();
  for (const l of lignes) {
    const prix = enEuros(l, taux)?.map((p) => p.toFixed(6));
    if (!prix) continue;
    const nom = principal(l.modele);
    groupes.set(nom, [...(groupes.get(nom) ?? []), { modele: l.modele, prix: prix.join("|") }]);
  }
  return [...groupes.values()]
    .filter((g) => new Set(g.map((l) => l.prix)).size > 1)
    .map((g) => g.map((l) => l.modele));
}

/** Tarifs à envoyer : les lignes sans prix sont laissées de côté. */
export function tarifsSaisis(
  lignes: readonly LigneTarif[],
  taux: Record<string, LigneTaux>,
): TarifSaisi[] {
  return lignes
    .filter((l) => !sansPrix(l))
    .map((l) => {
      const change = l.devise === "EUR" ? undefined : taux[l.devise];
      return {
        modele: l.modele,
        entree: lireDecimal(l.entree) ?? "",
        sortie: lireDecimal(l.sortie) ?? "",
        devise: l.devise,
        taux: change ? (lireDecimal(change.valeur) ?? "") : "1",
        taux_le: change ? change.le : null,
        seuil_long: l.long?.seuil ?? null,
        entree_long: l.long?.entree ?? null,
        sortie_long: l.long?.sortie ?? null,
      };
    });
}

/** Adresse d'un service : prévient tôt ; le serveur vérifie aussi où elle mène vraiment. */
export function erreurAdresse(adresse: string): string | null {
  let lue: URL;
  try {
    lue = new URL(adresse.trim());
  } catch {
    return "Indiquez l'adresse complète de l'API (ex. https://api.exemple.fr/v1).";
  }
  if (lue.protocol !== "https:") return "L'adresse doit commencer par https://.";
  if (lue.username !== "" || lue.search !== "" || lue.hash !== "") {
    return "L'adresse ne contient ni identifiant, ni « ? », ni « # ».";
  }
  return null;
}

/** Modèles à montrer : ceux de la recherche, les plus sûrs d'abord. */
export function modelesAffiches(
  modeles: readonly ModeleDeLaCle[],
  recherche: string,
  tous: boolean,
  assistantSeul = false,
): ModeleDeLaCle[] {
  const mots = recherche.trim().toLocaleLowerCase("fr").split(/\s+/).filter(Boolean);
  return modeles
    .filter((m) => {
      if (mots.length === 0)
        return tous || (m.proposable && (m.refus === null || (assistantSeul && m.exclu)));
      const texte = `${[m.modele, ...m.autres_noms].join(" ")} ${m.nom ?? ""}`.toLocaleLowerCase(
        "fr",
      );
      return mots.every((mot) => texte.includes(mot));
    })
    .sort(
      (a, b) => Number(b.proposable) - Number(a.proposable) || a.modele.localeCompare(b.modele),
    );
}

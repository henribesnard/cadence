/** Propose au navigateur d'enregistrer un fichier produit par l'interface ou l'API. */
export function telecharger(nom: string, contenu: Blob): void {
  const url = URL.createObjectURL(contenu);
  const lien = document.createElement("a");
  lien.href = url;
  lien.download = nom;
  document.body.append(lien);
  lien.click();
  lien.remove();
  URL.revokeObjectURL(url);
}

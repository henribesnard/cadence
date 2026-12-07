import { Link } from "@tanstack/react-router";
import { Compass } from "lucide-react";

import { EtatVide } from "@/composants/metier/etats-ecran";
import { Button } from "@/composants/ui/button";

export function EcranNonTrouve() {
  return (
    <EtatVide
      icone={Compass}
      titre="Cette page n'existe pas"
      description="Le lien est peut-être ancien. Revenez à la vue d'ensemble ou utilisez la palette de commandes (Ctrl K)."
      action={
        <Button asChild>
          <Link to="/">Vue d'ensemble</Link>
        </Button>
      }
      className="mt-10"
    />
  );
}

import { Link } from "@tanstack/react-router";
import { Construction, LayoutDashboard, Network } from "lucide-react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { EtatVide } from "@/composants/metier/etats-ecran";
import { Button } from "@/composants/ui/button";

/**
 * Écran pas encore branché sur l'API : il dit honnêtement ce qui manque et où aller, au lieu
 * d'afficher les données fictives des maquettes comme si elles étaient réelles.
 */
export function EcranNonBranche({ titre }: { titre: string }) {
  return (
    <div className="space-y-6">
      <EnTeteEcran titre={titre} />
      <EtatVide
        icone={Construction}
        titre="Cet écran arrive bientôt"
        description="Il sera disponible dans une prochaine version de Cadence. En attendant, la vue d'ensemble et le plan sont à jour en direct."
        action={
          <div className="flex flex-wrap justify-center gap-2">
            <Button asChild>
              <Link to="/">
                <LayoutDashboard aria-hidden="true" />
                Vue d'ensemble
              </Link>
            </Button>
            <Button asChild variant="outline">
              <Link to="/plan">
                <Network aria-hidden="true" />
                Plan
              </Link>
            </Button>
          </div>
        }
        className="bg-card"
      />
    </div>
  );
}

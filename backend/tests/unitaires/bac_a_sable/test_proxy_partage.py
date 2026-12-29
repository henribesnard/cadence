"""Proxy de sortie d'un serveur : runner et Docker sous deux comptes (session 36, ADR 0032)."""

import os
import stat
import uuid
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError

from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.proxy import regles
from cadence.bac_a_sable.proxy_sortie import ProxySortie


def proxy(etat: Path, **reglages: Any) -> ProxySortie:
    client = cast(Any, object())  # aucun de ces essais ne parle à Docker
    return ProxySortie(client, ConfigurationBacASable(dossier_etat=etat, **reglages))


def droits(chemin: Path) -> int:
    return stat.S_IMODE(chemin.stat().st_mode)


def configuration_de_passe(identifiant: uuid.UUID) -> regles.ConfigurationPasse:
    return regles.ConfigurationPasse(
        passe_id=identifiant, empreinte_jeton="0" * 64, domaines=("autorise.test",)
    )


def test_un_seul_compte_dossiers_fermes_comme_avant(tmp_path: Path) -> None:
    sortie = proxy(tmp_path / "etat")
    passe = uuid.uuid4()
    sortie.enregistrer(configuration_de_passe(passe))
    for dossier in (sortie.dossier_confdir, sortie.dossier_passes, sortie.dossier_journal):
        assert droits(dossier) == 0o700
    assert droits(sortie.dossier_passes / f"{passe}.json") == 0o600


def test_groupe_partage_le_proxy_n_ecrit_que_ses_dossiers(tmp_path: Path) -> None:
    sortie = proxy(tmp_path / "etat", groupe_partage=os.getgid() or 1)
    passe = uuid.uuid4()
    sortie.enregistrer(configuration_de_passe(passe))
    assert droits(sortie.dossier_confdir) == droits(sortie.dossier_journal) == 0o2770
    assert droits(sortie.dossier_passes) == droits(sortie.dossier_addon) == 0o2750
    fiche = sortie.dossier_passes / f"{passe}.json"
    assert droits(fiche) == 0o640
    assert fiche.stat().st_gid == (os.getgid() or 1)


def test_la_version_change_avec_ce_que_le_proxy_execute(tmp_path: Path) -> None:
    autorites = tmp_path / "autorites.pem"
    autorites.write_text("première")
    sortie = proxy(tmp_path / "etat", ca_amont=autorites)
    assert sortie.version() == proxy(tmp_path / "etat", ca_amont=autorites).version()
    versions = {
        sortie.version(),
        proxy(tmp_path / "etat").version(),
        proxy(tmp_path / "etat", ca_amont=autorites, hotes_internes="p.interne=10.0.0.2").version(),
    }
    autorites.write_text("seconde")
    assert len(versions | {sortie.version()}) == 4


def test_hotes_internes_lus_ou_refuses() -> None:
    lue = ConfigurationBacASable(hotes_internes="a.interne=10.0.0.2,b.interne=10.0.0.3")
    assert lue.adresses_internes == {"a.interne": "10.0.0.2", "b.interne": "10.0.0.3"}
    assert ConfigurationBacASable().adresses_internes == {}
    for refuse in ("a.interne", "a.interne=", "a.interne=10.0.0.2;b", "A B=10.0.0.2"):
        with pytest.raises(ValidationError):
            ConfigurationBacASable(hotes_internes=refuse)

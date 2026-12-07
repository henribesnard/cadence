"""Identifiants déterministes des écritures faites depuis un workflow."""

import uuid

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from cadence.persistance.identifiants import uuid7_depuis


def nouvel_id(sequence: int) -> uuid.UUID:
    """UUID v7 déterministe : horloge et aléa de Temporal, compteur propre au workflow.

    À n'appeler que depuis un workflow. Un rejeu de l'historique redonne le même
    identifiant : les écritures en base qui l'utilisent sont idempotentes. Le compteur
    (`rand_a`) garde l'ordre des identifiants d'un même workflow dans une milliseconde.
    """
    ms = int(workflow.now().timestamp() * 1000)
    return uuid7_depuis(ms, sequence, workflow.random().getrandbits(62))

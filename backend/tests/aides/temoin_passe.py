"""Workflow témoin des essais de traces (session 25) : lance `demarrer_passe`."""

from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from cadence.adaptateurs.interface import OrdreDePasse, PoigneePasse


@workflow.defn(name="TemoinPasse")
class TemoinPasse:
    @workflow.run
    async def run(self, ordre: OrdreDePasse) -> PoigneePasse:
        poignee: PoigneePasse = await workflow.execute_activity(
            "demarrer_passe",
            args=["temoin", ordre],
            result_type=PoigneePasse,
            start_to_close_timeout=timedelta(minutes=1),
        )
        return poignee

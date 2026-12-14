"""Resi: manual and CSV only for now.

There is no sync here. This class exists so Resi appears on the Integrations page
with an honest explanation instead of a missing row, and so an automatic sync has
an obvious home if one is added later (see ``streaming_sources.ResiSource``).
"""

from streaming_sources import ResiSource

from .base import Connector


class ResiConnector(Connector):
    key = "resi"
    label = "Resi"
    description = "Weekly stream numbers. Entered by hand or imported from a CSV."
    docs_anchor = "resi"
    interval_minutes = 0

    def configured(self) -> bool:
        return True

    def connected(self) -> bool:
        return False

    def manual_only(self) -> str:
        return ResiSource().explain()

    def sync(self, ctx):
        raise NotImplementedError("Resi numbers are not synced automatically.")

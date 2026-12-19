"""Lambda entry point: app.handler. Imports only the standard library at load time."""
import logging

from virasat_sam import operations, planner
from virasat_sam.adapter import Adapter

logging.getLogger("virasat.sam").setLevel(logging.INFO)
_adapter = Adapter(operations.load)


def handler(event, context):
    # Sprint 12 job planner. Metadata only; it never touches media or core.
    if isinstance(event, dict) and event.get("rawPath") == planner.ROUTE:
        return planner.handle(event, context)
    return _adapter(event, context)

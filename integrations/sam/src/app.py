"""Lambda entry point: app.handler. Imports only the standard library at load time."""
import logging

from virasat_sam import operations
from virasat_sam.adapter import Adapter

logging.getLogger("virasat.sam").setLevel(logging.INFO)
_adapter = Adapter(operations.load)


def handler(event, context):
    return _adapter(event, context)

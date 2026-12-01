"""Selection epochs for a single UI owner. Background completion cannot select a view."""
from dataclasses import dataclass

from .imaging import mock
from .worker import Enhancer, raw


@dataclass(frozen=True)
class Selection:
    epoch: int
    scope: tuple
    projection: str


class Demand:
    def __init__(self, backend=mock):
        self.worker = Enhancer((), backend)
        self.selection = None
        self.epoch = 0
        self.last_request = None

    def select(self, frame, projection):
        if self.selection and (frame.scope, projection) == (self.selection.scope, self.selection.projection):
            return self.selection
        self.epoch += 1
        self.selection = Selection(self.epoch, frame.scope, projection)
        self.worker.reset(frame.scope)
        self.last_request = None
        return self.selection

    def disconnect(self):
        self.worker.reset((), enabled=False)
        self.selection = None
        self.last_request = None

    def request(self, token, frame):
        if token != self.selection or frame.scope != token.scope:
            raise ValueError("obsolete selection")
        if self.last_request and self.last_request[0] == frame.seq:
            return self.last_request[1]
        ticket = self.worker.submit(frame)
        if ticket.result is None or ticket.result["status"] != "out_of_order":
            self.last_request = frame.seq, ticket
        return ticket

    def display(self, token, frame):
        if token != self.selection or frame.scope != token.scope:
            return raw(frame, "obsolete_selection")
        return self.worker.view(frame)

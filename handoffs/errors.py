class PendingHandoff(Exception):
    """An order must wait for a prepared right-piece handoff to settle."""

    def __init__(self, handoff_id):
        super().__init__('order waits for the prepared right-piece handoff')
        self.handoff_id = handoff_id

    def payload(self):
        return {'status': 'pending', 'handoff_id': self.handoff_id}

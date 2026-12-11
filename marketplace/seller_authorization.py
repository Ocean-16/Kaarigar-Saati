"""OAuth state scaffold; trusted backend must bind to authenticated sessions.
No seller tokens are acquired or stored by this module.
"""
import secrets
import time
from threading import Lock
from urllib.parse import urlencode

class SellerAuthorization:
    def __init__(self, application_id):
        if not application_id:
            raise ValueError('Registered application ID required')
        self.application_id = application_id
        self._pending = {}
        self._lock = Lock()

    def begin(self, session_id):
        if not session_id:
            raise ValueError('Authenticated session required')
        state = secrets.token_urlsafe(32)
        with self._lock:
            now = time.monotonic()
            self._pending = {k:v for k,v in self._pending.items() if v[1] > now}
            self._pending[state] = (session_id, now + 300)
        return 'https://sellercentral.amazon.in/apps/authorize/consent?' + urlencode({'application_id': self.application_id, 'state': state})

    def consume_state(self, session_id, state):
        with self._lock:
            entry = self._pending.get(state)
            if not entry or entry[0] != session_id or entry[1] <= time.monotonic():
                raise PermissionError('Invalid or expired authorization state')
            del self._pending[state]
        return {'state_verified': True, 'seller_linked': False, 'status': 'token_exchange_not_implemented'}

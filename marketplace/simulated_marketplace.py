"""SQLite marketplace simulation. Never contacts Amazon or publishes a product.
Trusted backend must authenticate the seller and collect explicit consent before
calling record_approval; this class is not an authentication boundary.
"""
import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from uuid import uuid4
from marketplace.listing_validator import validate_listing


def snapshot(action, payload):
    return hashlib.sha256(json.dumps([action, payload], sort_keys=True, allow_nan=False).encode()).hexdigest()


class SimulatedMarketplace:
    def __init__(self, database_path):
        self.db = str(database_path)
        if self.db == ':memory:':
            raise ValueError('Use a persistent database path or temporary file')
        with self._transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS listings (seller TEXT, sku TEXT, id TEXT UNIQUE, payload TEXT, status TEXT, reason TEXT, PRIMARY KEY(seller, sku))')
            db.execute('CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, seller TEXT, digest TEXT, expires REAL)')

    @contextmanager
    def _transaction(self):
        db = sqlite3.connect(self.db, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def record_approval(self, seller, action, payload, *, confirmed=False):
        if not isinstance(seller, str) or not seller.strip() or confirmed is not True:
            raise PermissionError('Trusted backend must supply authenticated seller and explicit consent')
        if action not in ('submit', 'update'):
            raise ValueError('Unsupported action')
        token = str(uuid4())
        with self._transaction() as db:
            db.execute('INSERT INTO approvals VALUES (?,?,?,?)', (token, seller, snapshot(action, payload), time.time()+300))
        return token

    def _consume(self, db, seller, action, payload, token):
        row = db.execute('SELECT * FROM approvals WHERE id=? AND seller=?', (token, seller)).fetchone()
        if not row or row['expires'] <= time.time() or row['digest'] != snapshot(action, payload):
            raise PermissionError('Missing, expired or mismatched approval')
        db.execute('DELETE FROM approvals WHERE id=?', (token,))

    def _get(self, db, seller, sku):
        row = db.execute('SELECT * FROM listings WHERE seller=? AND sku=?', (seller, sku)).fetchone()
        if not row:
            raise KeyError('Listing not found')
        return row

    def _result(self, row):
        return {'success': True, 'simulated': True, 'listing_id': row['id'], 'sku': row['sku'], 'status': row['status'], 'rejection_reason': row['reason'], 'product': json.loads(row['payload']), 'product_url': None, 'verified_product_url': False}

    def submit_listing(self, seller, listing, approval_id):
        validation = validate_listing(listing)
        if not validation['valid']:
            return {'success': False, 'simulated': True, 'status': 'validation_failed', 'errors': validation['errors']}
        with self._transaction() as db:
            self._consume(db, seller, 'submit', listing, approval_id)
            if db.execute('SELECT 1 FROM listings WHERE seller=? AND sku=?', (seller, listing['sku'])).fetchone():
                return {'success': False, 'simulated': True, 'status': 'duplicate_sku'}
            db.execute('INSERT INTO listings VALUES (?,?,?,?,?,?)', (seller, listing['sku'], str(uuid4()), json.dumps(listing, allow_nan=False), 'submitted', None))
            return self._result(self._get(db, seller, listing['sku']))

    def get_listing(self, seller, sku):
        with self._transaction() as db:
            return self._result(self._get(db, seller, sku))

    def simulate_review(self, seller, sku, *, accepted, reason=None):
        """Test harness only: simulates an external marketplace review event."""
        if type(accepted) is not bool or (not accepted and not reason):
            raise ValueError('Review must specify acceptance or rejection reason')
        with self._transaction() as db:
            row = self._get(db, seller, sku)
            if row['status'] != 'submitted':
                raise ValueError('Only submitted listings can be reviewed')
            db.execute('UPDATE listings SET status=?, reason=? WHERE seller=? AND sku=?', ('published' if accepted else 'rejected', None if accepted else reason, seller, sku))
            return self._result(self._get(db, seller, sku))

    def update_listing(self, seller, sku, changes, approval_id):
        if not isinstance(changes, dict) or not changes or set(changes)-{'price','quantity'}:
            raise ValueError('Only price and quantity can be updated')
        payload = {'sku': sku, 'changes': changes}
        with self._transaction() as db:
            row = self._get(db, seller, sku)
            if row['status'] != 'published':
                raise ValueError('Only simulated published listings can be updated')
            listing = json.loads(row['payload']); listing.update(changes)
            validation = validate_listing(listing)
            if not validation['valid']:
                return {'success': False, 'simulated': True, 'errors': validation['errors']}
            self._consume(db, seller, 'update', payload, approval_id)
            db.execute('UPDATE listings SET payload=? WHERE seller=? AND sku=?', (json.dumps(listing, allow_nan=False), seller, sku))
            return self._result(self._get(db, seller, sku))

    def get_statistics(self, seller):
        with self._transaction() as db:
            rows = db.execute('SELECT * FROM listings WHERE seller=?', (seller,)).fetchall()
            return {'simulated': True, 'total_listings': len(rows), 'published': sum(r['status']=='published' for r in rows), 'submitted': sum(r['status']=='submitted' for r in rows), 'rejected': sum(r['status']=='rejected' for r in rows), 'published_inventory': sum(json.loads(r['payload'])['quantity'] for r in rows if r['status']=='published'), 'sales': None, 'revenue': None, 'views': None}

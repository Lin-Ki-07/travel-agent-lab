"""Synthetic-only transactional revision store. No business imports or external calls."""
from contextlib import contextmanager
import hashlib
import json
import sqlite3
import re

class Conflict(Exception):
    pass

class InvalidUpdate(ValueError):
    pass

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def revision(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def validate(value):
    if not isinstance(value, dict) or set(value) != {'time','description'}:
        raise InvalidUpdate('Only synthetic time and description accepted')
    if not isinstance(value['time'],str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',value['time']):
        raise InvalidUpdate('Invalid time')
    if not isinstance(value['description'],str) or not 1 <= len(value['description']) <= 1000:
        raise InvalidUpdate('Invalid description')

class Store:
    def __init__(self,path):
        self.path=path
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS plans (id TEXT PRIMARY KEY, payload TEXT NOT NULL, revision TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS receipts (request_id TEXT PRIMARY KEY, digest TEXT NOT NULL, response TEXT NOT NULL)')
            value={'time':'09:00','description':'合成活动，不含真实旅行资料。'}
            db.execute('INSERT OR IGNORE INTO plans VALUES (?,?,?)',('sample',canonical(value),revision(value)))
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()
    def read(self):
        with self.connect() as db:
            row=db.execute('SELECT payload,revision FROM plans WHERE id=?',('sample',)).fetchone()
            if row is None: raise KeyError('Plan missing')
            return {'protocol_version':1,'plan_id':'sample','revision':row[1],'fields':json.loads(row[0])}
    def update(self,base,request_id,fields):
        validate(fields)
        if not isinstance(base,str) or not re.fullmatch('[0-9a-f]{64}',base): raise InvalidUpdate('Invalid revision')
        if not isinstance(request_id,str) or not re.fullmatch('[A-Za-z0-9_-]{16,80}',request_id): raise InvalidUpdate('Invalid request ID')
        digest=revision({'base':base,'fields':fields})
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            receipt=db.execute('SELECT digest,response FROM receipts WHERE request_id=?',(request_id,)).fetchone()
            if receipt:
                if receipt[0]!=digest: raise InvalidUpdate('Request ID reused with different content')
                return json.loads(receipt[1])
            row=db.execute('SELECT payload,revision FROM plans WHERE id=?',('sample',)).fetchone()
            if row is None: raise KeyError('Plan missing')
            if row[1]!=base: raise Conflict('Both copies changed; retain local copy')
            new_revision=revision(fields)
            response={'protocol_version':1,'plan_id':'sample','revision':new_revision,'fields':fields,'request_id':request_id}
            db.execute('UPDATE plans SET payload=?,revision=? WHERE id=?',(canonical(fields),new_revision,'sample'))
            db.execute('INSERT INTO receipts VALUES (?,?,?)',(request_id,digest,canonical(response)))
            return response

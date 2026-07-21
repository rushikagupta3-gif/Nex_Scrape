"""
Shared test fixtures.

Tests must never touch the real MongoDB database — `FakeCollection` is a
minimal in-memory stand-in that supports just the pymongo calls auth.py and
db.py make (find_one / insert_one / update_one / count_documents). It's
swapped in via monkeypatching so the production `login_app` DB is never
written to during a test run.
"""
import copy
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest


class _FakeCursor:
    """Just enough of a pymongo Cursor for `.sort()` chaining + iteration."""

    def __init__(self, docs):
        self._docs = docs

    def sort(self, key, direction=1):
        self._docs = sorted(self._docs, key=lambda d: d.get(key), reverse=(direction < 0))
        return self

    def __iter__(self):
        return iter(self._docs)


class _FakeDeleteResult:
    def __init__(self, deleted_count):
        self.deleted_count = deleted_count


class FakeCollection:
    """In-memory stand-in for a pymongo Collection — list of dicts + the
    handful of query operators the project actually uses
    ($set / $setOnInsert / upsert / projection / sort / delete_one)."""

    def __init__(self):
        self._docs = []

    def _matches(self, doc, query):
        return all(doc.get(k) == v for k, v in query.items())

    def find_one(self, query, projection=None):
        for doc in self._docs:
            if self._matches(doc, query):
                return self._project(copy.deepcopy(doc), projection)
        return None

    def find(self, query=None, projection=None):
        query = query or {}
        matches = [self._project(copy.deepcopy(d), projection)
                   for d in self._docs if self._matches(d, query)]
        return _FakeCursor(matches)

    @staticmethod
    def _project(doc, projection):
        if not projection:
            return doc
        for k, keep in projection.items():
            if not keep and k in doc:
                doc.pop(k, None)
        return doc

    def insert_one(self, doc):
        self._docs.append(copy.deepcopy(doc))
        return doc

    def update_one(self, query, update, upsert=False):
        for doc in self._docs:
            if self._matches(doc, query):
                for k, v in update.get("$set", {}).items():
                    doc[k] = v
                return
        if upsert:
            new_doc = dict(query)
            new_doc.update(update.get("$setOnInsert", {}))
            new_doc.update(update.get("$set", {}))
            self._docs.append(new_doc)
        return None

    def delete_one(self, query):
        for i, doc in enumerate(self._docs):
            if self._matches(doc, query):
                self._docs.pop(i)
                return _FakeDeleteResult(1)
        return _FakeDeleteResult(0)

    def count_documents(self, query):
        return sum(1 for doc in self._docs if self._matches(doc, query))


@pytest.fixture
def fake_users(monkeypatch):
    """Patch auth.users_collection with a fresh empty FakeCollection."""
    import auth
    coll = FakeCollection()
    monkeypatch.setattr(auth, "users_collection", coll)
    return coll


@pytest.fixture
def fake_recipes(monkeypatch):
    """Patch scraper's recipe storage with a fresh empty FakeCollection —
    save_recipe/list_recipes/delete_recipe import `db.recipes_collection`
    lazily inside each call, so we patch it at the source module."""
    import db
    coll = FakeCollection()
    monkeypatch.setattr(db, "recipes_collection", coll)
    return coll

import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def conn():
    c = sqlite3.connect(':memory:')
    from collector import db
    db.init_schema(c)
    yield c
    c.close()
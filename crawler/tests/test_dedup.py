import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from dedup import is_duplicate

def test_duplicate_returns_true_for_same_url():
    existing_urls = {'https://www.smzdm.com/p/123', 'https://www.smzdm.com/p/456'}
    assert is_duplicate('https://www.smzdm.com/p/123', existing_urls) is True

def test_duplicate_returns_false_for_new_url():
    existing_urls = {'https://www.smzdm.com/p/123'}
    assert is_duplicate('https://www.smzdm.com/p/999', existing_urls) is False

def test_duplicate_returns_false_for_empty_set():
    assert is_duplicate('https://www.smzdm.com/p/1', set()) is False

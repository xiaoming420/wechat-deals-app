import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from unittest.mock import MagicMock, patch
from db import CloudDB

def test_get_existing_urls_returns_set():
    db = CloudDB()
    mock_result = {
        'data': [
            {'source_url': 'https://www.smzdm.com/p/1'},
            {'source_url': 'https://www.smzdm.com/p/2'},
        ]
    }
    with patch.object(db, '_call_cloud_function', return_value=mock_result):
        result = db.get_existing_urls('smzdm')
    assert result == {'https://www.smzdm.com/p/1', 'https://www.smzdm.com/p/2'}

def test_insert_deal_calls_cloud_function():
    db = CloudDB()
    mock_result = {'id': 'abc123'}
    deal = {'title': '测试优惠', 'source_url': 'https://www.smzdm.com/p/1', 'source': 'smzdm'}
    with patch.object(db, '_call_cloud_function', return_value=mock_result) as mock_call:
        result = db.insert_deal(deal)
    mock_call.assert_called_once_with('insertDeal', {'deal': deal})
    assert result == 'abc123'

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from smzdm import SmzdmCrawler, parse_deal

RAW_DEAL = {
    'article_id': '100012345',
    'article_title': '招商银行掌上生活加油8折优惠，每月2次',
    'article_price': '8折',
    'article_channel': '银行卡',
    'article_img': 'https://res.smzdm.com/img/test.jpg',
    'article_url': 'https://www.smzdm.com/p/100012345',
    'article_pubtime': '2026-03-29 10:00:00',
}

def test_parse_deal_returns_correct_structure():
    result = parse_deal(RAW_DEAL)
    assert result['title'] == '招商银行掌上生活加油8折优惠，每月2次'
    assert result['discount_label'] == '8折'
    assert result['source'] == 'smzdm'
    assert result['source_url'] == 'https://www.smzdm.com/p/100012345'
    assert result['status'] == 'approved'
    assert result['is_promoted'] is False
    assert 'created_at' in result

def test_parse_deal_maps_category():
    deal = {**RAW_DEAL, 'article_channel': '银行卡'}
    result = parse_deal(deal)
    assert result['category1'] == '银行卡'

def test_parse_deal_handles_missing_price():
    deal = {**RAW_DEAL, 'article_price': ''}
    result = parse_deal(deal)
    assert result['discount_label'] == ''

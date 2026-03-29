import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from xiaohongshu import parse_post, load_config

# parse_post 测试数据
RAW_POST = {
    'title': '招商银行信用卡加油8折优惠，每月2次机会',
    'image_url': 'https://sns-img-qc.xhscdn.com/test.jpg',
    'post_url': 'https://www.xiaohongshu.com/explore/abc123',
    'body': '招行信用卡在中石化加油享8折，每月限2次',
}

def test_parse_post_returns_correct_structure():
    result = parse_post(RAW_POST)
    assert result['title'] == '招商银行信用卡加油8折优惠，每月2次机会'
    assert result['source'] == 'xiaohongshu'
    assert result['source_url'] == 'https://www.xiaohongshu.com/explore/abc123'
    assert result['status'] == 'approved'
    assert result['created_by'] == 'system'
    assert result['is_promoted'] is False
    assert result['images'] == [RAW_POST['image_url']]

def test_parse_post_maps_category_bank():
    result = parse_post({**RAW_POST, 'title': '招商银行信用卡优惠'})
    assert result['category1'] == '银行卡'

def test_parse_post_maps_category_fuel():
    result = parse_post({**RAW_POST, 'title': '中石化加油优惠活动'})
    assert result['category1'] == '加油'

def test_parse_post_maps_category_food():
    result = parse_post({**RAW_POST, 'title': '麦当劳买一送一活动'})
    assert result['category1'] == '餐饮'

def test_parse_post_defaults_category():
    result = parse_post({**RAW_POST, 'title': '京东购物满减'})
    assert result['category1'] == '优惠商品'


def test_load_config_returns_account_list(tmp_path):
    config_file = tmp_path / 'config.yaml'
    config_file.write_text(
        'xiaohongshu:\n'
        '  accounts:\n'
        '    - https://www.xiaohongshu.com/user/profile/aaa\n'
        '  max_posts_per_account: 10\n'
    )
    config = load_config(str(config_file))
    assert config['xiaohongshu']['accounts'] == ['https://www.xiaohongshu.com/user/profile/aaa']
    assert config['xiaohongshu']['max_posts_per_account'] == 10

def test_parse_post_maps_category_travel():
    result = parse_post({**RAW_POST, 'title': '滴滴出行优惠券领取'})
    assert result['category1'] == '出行'

def test_parse_post_missing_image_url_returns_empty_list():
    post = {**RAW_POST}
    del post['image_url']
    result = parse_post(post)
    assert result['images'] == []

def test_parse_post_truncates_long_title_correctly():
    long_title = '这是一个非常非常非常非常非常非常非常非常非常非常非常非常非常非常长的标题超过五十个字符肯定会被截断'
    result = parse_post({**RAW_POST, 'title': long_title})
    assert result['title'] == long_title[:50]

from unittest.mock import patch, MagicMock

def test_fetch_accounts_returns_empty_when_no_accounts():
    """config 中 accounts 为空时，返回空列表，不报错。"""
    from xiaohongshu import XiaohongshuCrawler
    crawler = XiaohongshuCrawler(accounts=[], cookies_path='nonexistent.json')
    results = crawler.fetch_deals()
    assert results == []

def test_fetch_accounts_skips_on_page_error():
    """单个账号页面加载失败时，跳过该账号，不影响其他账号。"""
    from xiaohongshu import XiaohongshuCrawler
    crawler = XiaohongshuCrawler(
        accounts=['https://www.xiaohongshu.com/user/profile/bad'],
        cookies_path='nonexistent.json',
        max_posts=5,
    )
    # Mock at page.goto level so the browser launches but the account page fails
    with patch('xiaohongshu.sync_playwright') as mock_pw:
        mock_browser = MagicMock()
        mock_context = MagicMock()
        mock_page = MagicMock()
        mock_pw.return_value.__enter__.return_value.chromium.launch.return_value = mock_browser
        mock_browser.new_context.return_value = mock_context
        mock_context.new_page.return_value = mock_page
        mock_page.goto.side_effect = Exception('timeout')
        results = crawler.fetch_deals()
    assert results == []

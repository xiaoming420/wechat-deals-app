import time
import logging
from datetime import datetime
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

CATEGORY_MAP = {
    '银行卡': '银行卡', '信用卡': '银行卡',
    '优惠券': '优惠商品', '超市': '优惠商品', '电商': '优惠商品',
    '加油': '加油', '油卡': '加油',
    '餐饮': '餐饮', '美食': '餐饮',
}

SMZDM_API = 'https://www.smzdm.com/json_more?filter=by_good&timeshift=0&page={page}'


def parse_deal(raw: dict) -> dict:
    """将什么值得买原始数据转换为 deals 集合格式。"""
    channel = raw.get('article_channel', '')
    category1 = CATEGORY_MAP.get(channel, '优惠商品')
    return {
        'title': raw.get('article_title', '').strip(),
        'description': '',
        'category1': category1,
        'category2': '',
        'discount_label': raw.get('article_price', '').strip(),
        'images': [raw['article_img']] if raw.get('article_img') else [],
        'expire_at': '',
        'source': 'smzdm',
        'source_url': raw.get('article_url', ''),
        'author_nickname': '优惠君',
        'author_avatar': 'cloud://cloud1-6gevfgkbd6d143ea.636c-cloud1-6gevfgkbd6d143ea-1421129188/avatars/ou4JO5a64Fz5EeKnVKjvD12NrqAE.jpeg',
        'status': 'approved',
        'created_by': 'system',
        'created_at': datetime.utcnow().isoformat(),
        'view_count': 0,
        'save_count': 0,
        'is_promoted': False,
        'promoted_rank': 0,
    }


class SmzdmCrawler:
    """什么值得买好价频道抓取器。"""

    API_URL = 'https://www.smzdm.com/json_more?filter=by_good&timeshift=0&page={page}'

    def fetch_deals(self, max_pages: int = 3) -> list:
        results = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
                )
                page = context.new_page()
                for page_num in range(1, max_pages + 1):
                    try:
                        response = page.goto(self.API_URL.format(page=page_num), timeout=30000)
                        data = response.json()
                        articles = data.get('data', {}).get('articleList', [])
                        for raw in articles:
                            results.append(parse_deal(raw))
                        time.sleep(2)
                    except Exception as e:
                        logger.warning(f'第{page_num}页抓取失败: {e}')
                        continue
                browser.close()
        except Exception as e:
            logger.error(f'SmzdmCrawler 启动失败: {e}')
        return results

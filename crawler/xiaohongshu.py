import os
import yaml
import logging
import time
import random
import json
from datetime import datetime
from playwright.sync_api import sync_playwright
from playwright_stealth import stealth, Stealth

logger = logging.getLogger(__name__)

TITLE_MAX_LEN = 50
DESC_MAX_LEN = 500

# 轮换 User-Agent，避免固定特征
USER_AGENTS = [
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
]

CATEGORY_MAP = [
    (['银行', '信用卡', '储蓄卡', '招行', '工行', '建行', '农行', '交行', '浦发', '民生', '光大', '中信'], '银行卡'),
    (['加油', '石化', '石油', '油卡', '加气'],                                                           '加油'),
    (['餐饮', '美食', '麦当劳', '肯德基', '星巴克', '奶茶', '外卖', '饿了么', '美团'],                   '餐饮'),
    (['出行', '滴滴', '高铁', '机票', '打车', '共享单车'],                                               '出行'),
]


def parse_post(raw: dict) -> dict:
    """将小红书帖子原始数据转换为 deals 集合格式。"""
    title = raw.get('title', '').strip()[:TITLE_MAX_LEN]
    category1 = _map_category(title)
    return {
        'title': title,
        'description': raw.get('body', '').strip()[:DESC_MAX_LEN],
        'category1': category1,
        'category2': '',
        'discount_label': '',
        'images': [raw['image_url']] if raw.get('image_url') else [],
        'expire_at': '',
        'source': 'xiaohongshu',
        'source_url': raw.get('post_url', ''),
        'status': 'approved',
        'created_by': 'system',
        'created_at': datetime.utcnow().isoformat(),
        'view_count': 0,
        'save_count': 0,
        'is_promoted': False,
        'promoted_rank': 0,
    }


def _map_category(title: str) -> str:
    """根据标题关键词匹配一级分类，默认返回「优惠商品」。"""
    for keywords, category in CATEGORY_MAP:
        if any(kw in title for kw in keywords):
            return category
    return '优惠商品'


def load_config(path: str = None) -> dict:
    """读取 config.yaml，返回配置字典。"""
    if path is None:
        path = os.path.join(os.path.dirname(__file__), 'config.yaml')
    with open(path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


class XiaohongshuCrawler:
    """小红书指定账号主页帖子抓取器。"""

    def __init__(self, accounts: list, cookies_path: str = None, max_posts: int = 20):
        self.accounts = accounts
        self.cookies_path = cookies_path or os.path.join(os.path.dirname(__file__), 'cookies.json')
        self.max_posts = max_posts

    def fetch_deals(self) -> list:
        """遍历所有账号主页，返回解析后的 deal 列表。"""
        if not self.accounts:
            return []
        results = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=[
                        '--disable-blink-features=AutomationControlled',
                        '--no-sandbox',
                        '--disable-dev-shm-usage',
                        '--disable-extensions',
                        '--no-first-run',
                        '--no-default-browser-check',
                    ],
                )
                context = browser.new_context(
                    user_agent=random.choice(USER_AGENTS),
                    viewport={'width': random.choice([1440, 1536, 1920]), 'height': random.choice([900, 960, 1080])},
                    locale='zh-CN',
                    timezone_id='Asia/Shanghai',
                    extra_http_headers={
                        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
                        'sec-ch-ua': '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
                        'sec-ch-ua-mobile': '?0',
                        'sec-ch-ua-platform': '"macOS"',
                    },
                )
                # 使用 playwright-stealth 注入所有反检测补丁
                stealth(context)
                self._load_cookies(context)
                for account_url in self.accounts:
                    try:
                        posts = self._fetch_account(context, account_url)
                        results.extend(posts)
                        # 账号间随机等待 5-10 秒，模拟人工操作间隔
                        time.sleep(random.uniform(5, 10))
                    except Exception as e:
                        logger.warning(f'账号 {account_url} 抓取失败，跳过: {e}')
                        continue
                browser.close()
        except Exception as e:
            logger.error(f'XiaohongshuCrawler 启动失败: {e}')
        return results

    def _load_cookies(self, context):
        """加载 cookies.json 到浏览器 context，若文件不存在则跳过。"""
        if not os.path.exists(self.cookies_path):
            logger.warning(f'cookies.json 不存在: {self.cookies_path}，将以未登录状态访问')
            return
        with open(self.cookies_path, 'r', encoding='utf-8') as f:
            cookies = json.load(f)
        context.add_cookies(cookies)

    def _fetch_account(self, context, account_url: str) -> list:
        """抓取单个账号主页，返回帖子列表。"""
        page = context.new_page()
        try:
            page.goto(account_url, timeout=30000, wait_until='domcontentloaded')
            # 检测是否被重定向到登录页
            if 'login' in page.url or 'signin' in page.url:
                logger.warning(f'Cookie 失效，访问 {account_url} 跳转到登录页')
                return []
            # 随机等待页面渲染完成（1-2 秒）
            time.sleep(random.uniform(1, 2))
            # 分段滚动，模拟人工阅读节奏
            for _ in range(4):
                scroll_distance = random.randint(600, 1000)
                page.evaluate(f'window.scrollBy(0, {scroll_distance})')
                time.sleep(random.uniform(0.8, 1.5))
            # 提取帖子数据，兼容 /explore/ 链接和从图片 CDN 路径提取 noteId
            max_posts = self.max_posts
            posts = page.evaluate(f'''() => {{
                const items = document.querySelectorAll('section.note-item, [class*="note-item"], [class*="feeds-item"]');
                const results = [];
                for (let i = 0; i < Math.min(items.length, {max_posts}); i++) {{
                    const item = items[i];
                    const titleEl = item.querySelector('[class*="title"], a span, footer span');
                    const imgEl = item.querySelector('img');
                    const linkEl = item.querySelector('a[href*="/explore/"]');
                    // 优先用链接，fallback 从图片 CDN 提取 noteId
                    let postUrl = '';
                    if (linkEl) {{
                        postUrl = 'https://www.xiaohongshu.com' + linkEl.getAttribute('href');
                    }} else if (imgEl && imgEl.src) {{
                        const m = imgEl.src.match(/\\/(1040[a-z0-9]+)!/);
                        if (m) postUrl = 'https://www.xiaohongshu.com/explore/' + m[1];
                    }}
                    if (!postUrl) continue;
                    results.push({{
                        title: titleEl ? titleEl.innerText.trim() : '',
                        image_url: imgEl ? imgEl.src : '',
                        post_url: postUrl,
                        body: '',
                    }});
                }}
                return results;
            }}''')
            return [parse_post(p) for p in posts if p.get('title') and p.get('post_url')]
        finally:
            page.close()

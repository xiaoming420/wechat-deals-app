# 小红书抓取 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 从配置文件中读取指定小红书账号主页 URL，用 Playwright + Cookie 登录态抓取帖子，解析后入库为优惠数据。

**Architecture:** 新增 `crawler/config.yaml`（账号列表配置）、`crawler/xiaohongshu.py`（爬虫主体），沿用现有 `CloudDB`、`is_duplicate`、`main.py` 调度器模式。每 2 小时运行一次，独立于什么值得买任务。

**Tech Stack:** Python 3.9+, Playwright (已安装), PyYAML, APScheduler (已安装), pytest

---

## 文件结构

| 文件 | 操作 | 说明 |
|------|------|------|
| `crawler/config.yaml` | 新增 | 账号 URL 列表，运营直接编辑 |
| `crawler/cookies.json` | 新增（手动，不提交） | 小红书登录 Cookie |
| `crawler/xiaohongshu.py` | 新增 | 爬虫：加载 Cookie、访问主页、parse_deal |
| `crawler/tests/test_xiaohongshu.py` | 新增 | 单元测试（不启动浏览器） |
| `crawler/main.py` | 修改 | 新增 run_xiaohongshu 函数和调度任务 |
| `crawler/requirements.txt` | 修改 | 新增 PyYAML |

---

### Task 1: config.yaml + parse_deal + 单元测试

**Files:**
- Create: `crawler/config.yaml`
- Create: `crawler/xiaohongshu.py`（仅 parse_deal 和配置读取部分）
- Create: `crawler/tests/test_xiaohongshu.py`

- [ ] **Step 1: 写失败测试**

新建 `crawler/tests/test_xiaohongshu.py`：

```python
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
    assert isinstance(result['images'], list)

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

def test_parse_post_truncates_long_title():
    long_title = '这是一个非常非常非常非常非常非常非常非常非常非常非常非常非常非常长的标题超过五十个字符肯定会被截断'
    result = parse_post({**RAW_POST, 'title': long_title})
    assert len(result['title']) <= 50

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
```

- [ ] **Step 2: 运行测试，确认失败**

```bash
cd /path/to/wechat-deals-app
python3 -m pytest crawler/tests/test_xiaohongshu.py -v
```

Expected: `ImportError: No module named 'xiaohongshu'`

- [ ] **Step 3: 安装 PyYAML**

```bash
pip3 install pyyaml
```

更新 `crawler/requirements.txt`，在末尾添加一行：

```
pyyaml==6.0.1
```

- [ ] **Step 4: 创建 `crawler/config.yaml`**

```yaml
xiaohongshu:
  accounts: []          # 在此填写账号主页 URL，例如：
                        # - https://www.xiaohongshu.com/user/profile/xxxxxxxxxxxxxxxxxxxxxxxx
  max_posts_per_account: 20
```

- [ ] **Step 5: 创建 `crawler/xiaohongshu.py`（仅 parse_post 和 load_config）**

```python
import os
import yaml
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

CATEGORY_MAP = [
    (['银行', '信用卡', '储蓄卡', '招行', '工行', '建行', '农行', '交行', '浦发', '民生', '光大', '中信'], '银行卡'),
    (['加油', '石化', '石油', '油卡', '加气'],                                                           '加油'),
    (['餐饮', '美食', '麦当劳', '肯德基', '星巴克', '奶茶', '外卖', '饿了么', '美团'],                   '餐饮'),
    (['出行', '滴滴', '高铁', '机票', '打车', '共享单车'],                                               '出行'),
]


def parse_post(raw: dict) -> dict:
    """将小红书帖子原始数据转换为 deals 集合格式。"""
    title = raw.get('title', '').strip()[:50]
    category1 = _map_category(title)
    return {
        'title': title,
        'description': raw.get('body', '').strip()[:100],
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
```

- [ ] **Step 6: 运行测试，确认通过**

```bash
python3 -m pytest crawler/tests/test_xiaohongshu.py -v
```

Expected: `7 passed`

- [ ] **Step 7: 提交**

```bash
git add crawler/config.yaml crawler/xiaohongshu.py crawler/tests/test_xiaohongshu.py crawler/requirements.txt
git commit -m "feat: add xiaohongshu parse_post, config loader, and tests"
```

---

### Task 2: XiaohongshuCrawler 爬虫主体

**Files:**
- Modify: `crawler/xiaohongshu.py`（新增 XiaohongshuCrawler 类）
- Modify: `crawler/tests/test_xiaohongshu.py`（新增爬虫错误处理测试）

- [ ] **Step 1: 写失败测试（爬虫错误处理）**

在 `crawler/tests/test_xiaohongshu.py` 末尾追加：

```python
from unittest.mock import patch, MagicMock

def test_fetch_accounts_returns_empty_when_no_accounts():
    """config 中 accounts 为空时，返回空列表，不报错。"""
    from xiaohongshu import XiaohongshuCrawler
    crawler = XiaohongshuCrawler(accounts=[], cookies_path='nonexistent.json')
    # 不启动 Playwright，直接用空账号列表短路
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
    with patch('xiaohongshu.sync_playwright') as mock_pw:
        mock_pw.return_value.__enter__.return_value.chromium.launch.side_effect = Exception('browser error')
        results = crawler.fetch_deals()
    assert results == []
```

- [ ] **Step 2: 运行测试，确认失败**

```bash
python3 -m pytest crawler/tests/test_xiaohongshu.py::test_fetch_accounts_returns_empty_when_no_accounts -v
```

Expected: `ImportError` 或 `AttributeError: XiaohongshuCrawler`

- [ ] **Step 3: 在 `crawler/xiaohongshu.py` 末尾追加 XiaohongshuCrawler 类**

```python
import time
import json
from playwright.sync_api import sync_playwright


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
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
                )
                self._load_cookies(context)
                for account_url in self.accounts:
                    try:
                        posts = self._fetch_account(context, account_url)
                        results.extend(posts)
                        time.sleep(3)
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
            # 滚动加载更多帖子
            for _ in range(3):
                page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
                time.sleep(1.5)
            # 提取帖子数据
            posts = page.evaluate('''() => {
                const items = document.querySelectorAll('section.note-item, [class*="note-item"], [class*="feeds-item"]');
                const results = [];
                for (let i = 0; i < Math.min(items.length, ''' + str(self.max_posts) + '''); i++) {
                    const item = items[i];
                    const titleEl = item.querySelector('[class*="title"], a span, footer span');
                    const imgEl = item.querySelector('img');
                    const linkEl = item.querySelector('a[href*="/explore/"]');
                    if (!linkEl) continue;
                    results.push({
                        title: titleEl ? titleEl.innerText.trim() : '',
                        image_url: imgEl ? imgEl.src : '',
                        post_url: 'https://www.xiaohongshu.com' + linkEl.getAttribute('href'),
                        body: '',
                    });
                }
                return results;
            }''')
            return [parse_post(p) for p in posts if p.get('title') and p.get('post_url')]
        finally:
            page.close()
```

- [ ] **Step 4: 运行全部测试，确认通过**

```bash
python3 -m pytest crawler/tests/test_xiaohongshu.py -v
```

Expected: `9 passed`

- [ ] **Step 5: 提交**

```bash
git add crawler/xiaohongshu.py crawler/tests/test_xiaohongshu.py
git commit -m "feat: add XiaohongshuCrawler with cookie login and account scraping"
```

---

### Task 3: 集成到调度器 main.py

**Files:**
- Modify: `crawler/main.py`（新增 run_xiaohongshu 函数和调度任务）

- [ ] **Step 1: 读取现有 `crawler/main.py` 确认结构**

现有内容：
```python
import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from smzdm import SmzdmCrawler
from db import CloudDB
from dedup import is_duplicate

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

crawler = SmzdmCrawler()
db = CloudDB()

def run_smzdm():
    ...

if __name__ == '__main__':
    run_smzdm()
    scheduler = BlockingScheduler(timezone='Asia/Shanghai')
    scheduler.add_job(run_smzdm, 'interval', hours=1, id='smzdm')
    logger.info('调度器启动，每小时抓取一次什么值得买')
    scheduler.start()
```

- [ ] **Step 2: 修改 `crawler/main.py`，完整替换为以下内容**

```python
import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from smzdm import SmzdmCrawler
from xiaohongshu import XiaohongshuCrawler, load_config
from db import CloudDB
from dedup import is_duplicate

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
)
logger = logging.getLogger(__name__)

db = CloudDB()
smzdm_crawler = SmzdmCrawler()

# 从 config.yaml 读取小红书账号列表
_config = load_config()
_xhs_accounts = _config.get('xiaohongshu', {}).get('accounts', [])
_xhs_max_posts = _config.get('xiaohongshu', {}).get('max_posts_per_account', 20)
xhs_crawler = XiaohongshuCrawler(accounts=_xhs_accounts, max_posts=_xhs_max_posts)


def run_smzdm():
    """抓取什么值得买好价，去重后写入云数据库。"""
    logger.info('开始抓取什么值得买...')
    try:
        deals = smzdm_crawler.fetch_deals(max_pages=3)
        existing_urls = db.get_existing_urls('smzdm')
        new_count = 0
        for deal in deals:
            if not is_duplicate(deal['source_url'], existing_urls):
                db.insert_deal(deal)
                existing_urls.add(deal['source_url'])
                new_count += 1
        logger.info(f'什么值得买抓取完成，新增 {new_count} 条')
    except Exception as e:
        logger.error(f'什么值得买抓取任务异常: {e}')


def run_xiaohongshu():
    """抓取小红书指定账号帖子，去重后写入云数据库。"""
    if not _xhs_accounts:
        logger.info('小红书账号列表为空，跳过抓取')
        return
    logger.info(f'开始抓取小红书，共 {len(_xhs_accounts)} 个账号...')
    try:
        deals = xhs_crawler.fetch_deals()
        existing_urls = db.get_existing_urls('xiaohongshu')
        new_count = 0
        for deal in deals:
            if not is_duplicate(deal['source_url'], existing_urls):
                db.insert_deal(deal)
                existing_urls.add(deal['source_url'])
                new_count += 1
        logger.info(f'小红书抓取完成，新增 {new_count} 条')
    except Exception as e:
        logger.error(f'小红书抓取任务异常: {e}')


if __name__ == '__main__':
    run_smzdm()
    run_xiaohongshu()
    scheduler = BlockingScheduler(timezone='Asia/Shanghai')
    scheduler.add_job(run_smzdm, 'interval', hours=1, id='smzdm')
    scheduler.add_job(run_xiaohongshu, 'interval', hours=2, id='xiaohongshu')
    logger.info('调度器启动：什么值得买每小时，小红书每2小时')
    scheduler.start()
```

- [ ] **Step 3: 运行全量测试，确认所有测试通过**

```bash
python3 -m pytest crawler/tests/ -v
```

Expected: `17 passed`（原 8 个 + 新增 9 个）

- [ ] **Step 4: 提交**

```bash
git add crawler/main.py
git commit -m "feat: integrate xiaohongshu crawler into scheduler"
```

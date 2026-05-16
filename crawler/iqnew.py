"""爱Q生活网（iqnew.com）优惠活动爬虫。

抓取 https://www.iqnew.com/post/new_100/ 页面的优惠活动信息，
进入每篇详情页抓取正文内容、图片，解析后写入云数据库。

数据源特点：
- 高频更新（日均 ~10 条）
- 标题信息密度高，含金额/平台/活动名
- 详情页含完整活动说明、参与路径、活动截图
- 主要为现金红包、银行优惠、免费实物等

用法:
    from iqnew import IqnewCrawler
    crawler = IqnewCrawler()
    deals = crawler.fetch_deals()
"""

import re
import time
import random
import logging
from datetime import datetime
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

# 基础 URL
BASE_URL = 'https://www.iqnew.com'
LIST_URL = 'https://www.iqnew.com/post/new_100/'
LIST_URL_PAGE2 = 'https://www.iqnew.com/post/new_100/2'

# 正文最大长度
DESC_MAX_LEN = 500

# 分类关键词映射
CATEGORY_MAP = [
    (['银行', '工行', '建行', '农行', '中行', '交行', '招行', '浦发', '民生',
      '光大', '中信', '信用卡', '储蓄卡', '邮储', '平安银行'], '银行卡'),
    (['加油', '石化', '石油', '油卡', '加气'], '加油'),
    (['餐饮', '美食', '麦当劳', '肯德基', '星巴克', '奶茶', '外卖',
      '饿了么', '美团', '必胜客', '汉堡王', '瑞幸'], '餐饮'),
    (['出行', '滴滴', '高铁', '机票', '打车', '共享单车', '12306'], '出行'),
    (['京东', '淘宝', '拼多多', '天猫', '购物', '满减', '优惠券', '抢购'], '优惠商品'),
]

# 网站分类到我们分类的映射
SITE_CATEGORY_MAP = {
    '现金红包': '优惠商品',
    '现金活动': '优惠商品',
    'QQ活动': '其他',
    '话费流量': '其他',
    '实物活动': '优惠商品',
    '其他活动': '其他',
}


def _map_category(title: str, site_category: str = '') -> str:
    """根据标题关键词 + 网站分类匹配一级分类。"""
    # 先按标题关键词匹配
    for keywords, category in CATEGORY_MAP:
        for kw in keywords:
            if kw in title:
                return category
    # 再按网站自身分类映射
    if site_category:
        return SITE_CATEGORY_MAP.get(site_category, '其他')
    return '其他'


def _extract_discount_label(title: str) -> str:
    """从标题中提取折扣/金额标签。"""
    # 金额提取
    amount_match = re.search(r'(\d+\.?\d*)\s*元', title)
    if amount_match:
        return f'{amount_match.group(1)}元'

    # 满减
    manjian_match = re.search(r'满\s*(\d+)\s*减\s*(\d+)', title)
    if manjian_match:
        return f'满{manjian_match.group(1)}减{manjian_match.group(2)}'

    # 折扣
    discount_match = re.search(r'(\d\.?\d*)\s*折', title)
    if discount_match:
        return f'{discount_match.group(1)}折'

    # 免费
    if '免费' in title or '0元' in title:
        return '免费'

    return ''


def _clean_description(text: str) -> str:
    """清理正文文本，去除多余空白和无用内容。"""
    if not text:
        return ''
    # 去掉常见页面噪声
    noise_patterns = [
        r'上一篇.*',
        r'下一篇.*',
        r'收藏\d*',
        r'评论\d*',
        r'版权声明.*',
        r'本文链接.*',
        r'转载请注明.*',
        r'爱Q生活网.*',
    ]
    for pattern in noise_patterns:
        text = re.sub(pattern, '', text)

    # 压缩多余空白
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    return text.strip()[:DESC_MAX_LEN]


class IqnewCrawler:
    """爱Q生活网优惠活动抓取器。

    工作流程：
    1. 抓取列表页（2 页，约 100 条）
    2. 逐个进入详情页，抓取正文内容、图片、分类标签
    3. 将图片下载并上传到微信云存储（绕过防盗链）
    4. 返回完整的 deal 数据列表
    """

    def __init__(self, max_pages: int = 2, fetch_detail: bool = True, db=None):
        """
        Parameters
        ----------
        max_pages : int
            列表页最多抓取几页
        fetch_detail : bool
            是否进入详情页抓取正文和图片（True=完整抓取，False=仅列表）
        db : CloudDB | None
            传入 CloudDB 实例后，图片会自动上传到云存储；为 None 时保留原始 URL
        """
        self.max_pages = max_pages
        self.fetch_detail = fetch_detail
        self.db = db

    def fetch_deals(self, max_pages: int = None) -> list:
        """抓取优惠列表 + 详情内容，返回 deal 字典列表。"""
        max_pages = max_pages or self.max_pages
        urls = [LIST_URL]
        if max_pages >= 2:
            urls.append(LIST_URL_PAGE2)

        results = []
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                               'AppleWebKit/537.36 (KHTML, like Gecko) '
                               'Chrome/124.0.0.0 Safari/537.36',
                )
                page = context.new_page()

                # 第一步：抓取列表页
                list_items = []
                for page_url in urls[:max_pages]:
                    try:
                        page.goto(page_url, timeout=30000, wait_until='domcontentloaded')
                        time.sleep(1)
                        items = self._parse_list_page(page)
                        list_items.extend(items)
                        logger.info(f'列表页 {page_url} 获得 {len(items)} 条')
                        time.sleep(1)
                    except Exception as e:
                        logger.warning(f'抓取列表页 {page_url} 失败: {e}')
                        continue

                # 第二步：逐个进入详情页抓取内容
                if self.fetch_detail:
                    for i, item in enumerate(list_items):
                        try:
                            detail = self._fetch_detail_page(page, item['source_url'])
                            if detail:
                                item['description'] = detail.get('description', '')
                                raw_images = detail.get('images', [])
                                # 上传图片到云存储（绕过防盗链）
                                if raw_images and self.db:
                                    item['images'] = self._upload_images(
                                        raw_images, item['source_url']
                                    )
                                else:
                                    item['images'] = raw_images
                                # 用详情页的分类信息优化分类
                                if detail.get('site_category'):
                                    item['category1'] = _map_category(
                                        item['title'], detail['site_category']
                                    )
                            logger.debug(f'[{i+1}/{len(list_items)}] 详情抓取完成: {item["title"][:30]}')
                        except Exception as e:
                            logger.debug(f'详情页抓取失败 {item["source_url"]}: {e}')

                        # 随机延迟，避免被封
                        time.sleep(random.uniform(1.0, 2.5))
                else:
                    logger.info('跳过详情页抓取（fetch_detail=False）')

                results = list_items
                browser.close()
        except Exception as e:
            logger.error(f'IqnewCrawler 启动失败: {e}')

        logger.info(f'爱Q生活网共抓取 {len(results)} 条优惠')
        return results

    def _parse_list_page(self, page) -> list:
        """解析列表页，提取所有优惠条目的基本信息。"""
        items = []

        # 爱Q生活网的列表结构：<li> 下含 <a href="..." title="...">日期 标题</a>
        links = page.query_selector_all('.the_list li a, .news_list li a, .main_content li a')

        if not links:
            # fallback：匹配含特定路径的链接
            links = page.query_selector_all(
                'li a[href*="/activity/"], li a[href*="/mall/"], '
                'li a[href*="/news/"], li a[href*="/skill/"]'
            )

        for link in links:
            try:
                href = link.get_attribute('href') or ''
                title = link.get_attribute('title') or ''
                text = link.text_content() or ''

                if not href or not title:
                    continue

                # 补全 URL
                if href.startswith('/'):
                    href = BASE_URL + href

                # 只处理活动/购物/新闻类
                if not any(seg in href for seg in ['/activity/', '/mall/', '/news/', '/skill/']):
                    continue

                # 提取日期
                date_match = re.match(r'(\d{4}-\d{2}-\d{2})', text.strip())
                date_str = date_match.group(1) if date_match else ''

                # 清理标题
                clean_title = title.strip()
                if not clean_title:
                    clean_title = re.sub(r'^\d{4}-\d{2}-\d{2}\s*', '', text.strip())

                if not clean_title or len(clean_title) < 4:
                    continue

                # 构建基础 deal 数据
                category1 = _map_category(clean_title)
                discount_label = _extract_discount_label(clean_title)

                try:
                    created_at = datetime.strptime(date_str, '%Y-%m-%d').isoformat()
                except (ValueError, TypeError):
                    created_at = datetime.utcnow().isoformat()

                deal = {
                    'title': clean_title[:50],
                    'description': '',
                    'category1': category1,
                    'category2': '',
                    'discount_label': discount_label,
                    'images': [],
                    'expire_at': '',
                    'source': 'iqnew',
                    'source_url': href,
                    'author_nickname': '优惠君',
                    'author_avatar': 'cloud://cloud1-6gevfgkbd6d143ea.636c-cloud1-6gevfgkbd6d143ea-1421129188/avatars/ou4JO5a64Fz5EeKnVKjvD12NrqAE.jpeg',
                    'status': 'approved',
                    'created_by': 'system',
                    'created_at': created_at,
                    'view_count': 0,
                    'save_count': 0,
                    'is_promoted': False,
                    'promoted_rank': 0,
                }
                items.append(deal)
            except Exception as e:
                logger.debug(f'解析列表条目失败: {e}')
                continue

        return items

    def _upload_images(self, img_urls: list, page_url: str) -> list:
        """将图片列表下载并上传到云存储，返回 cloud:// fileID 列表。

        使用详情页 URL 作为 Referer，绕过爱Q生活网防盗链检测。
        上传失败的图片静默跳过，不影响整体流程。
        """
        file_ids = []
        for i, url in enumerate(img_urls):
            try:
                # 从 URL 提取扩展名，默认 jpg
                ext = url.rsplit('.', 1)[-1].lower()
                if ext not in ('jpg', 'jpeg', 'png', 'gif', 'webp'):
                    ext = 'jpg'
                # 用 URL hash 生成唯一文件名，避免重复上传
                url_hash = abs(hash(url)) % (10 ** 10)
                cloud_path = f'deals/iqnew_{url_hash}_{i}.{ext}'
                file_id = self.db.upload_image(url, cloud_path, referer=page_url)
                file_ids.append(file_id)
                logger.debug(f'图片上传成功: {url[:50]} -> {file_id}')
            except Exception as e:
                logger.warning(f'图片上传失败，跳过: {url[:50]} - {e}')
        return file_ids

    def _fetch_detail_page(self, page, url: str) -> dict:
        """进入详情页，抓取正文内容、图片、分类信息。

        Returns
        -------
        dict with keys:
            - description: str  正文摘要（最多500字）
            - images: list[str] 图片 URL 列表
            - site_category: str 网站自身的分类名（如"现金红包"）
        """
        page.goto(url, timeout=20000, wait_until='domcontentloaded')
        time.sleep(0.5)

        result = {
            'description': '',
            'images': [],
            'site_category': '',
        }

        # --- 1. 提取正文内容 ---
        # 爱Q生活网正文容器为 .content-intro.typo
        content_selectors = [
            '.content-intro',
            '.content-wrap',
            '.article_content',
            '.entry-content',
            '.post-content',
            '.the_content',
        ]

        content_el = None
        for sel in content_selectors:
            content_el = page.query_selector(sel)
            if content_el:
                break

        if content_el:
            # 提取纯文本
            raw_text = content_el.text_content() or ''
            result['description'] = _clean_description(raw_text)

            # 提取图片（正文容器内 + 全页面相关图片）
            images = content_el.query_selector_all('img')
            img_urls = []
            for img in images:
                src = img.get_attribute('src') or img.get_attribute('data-src') or ''
                if not src:
                    continue
                # 过滤表情、图标、广告等
                if any(skip in src for skip in [
                    'emoji', 'icon', 'avatar', 'logo', 'ad_',
                    'gongan.png', 'code.jpg', '/skin/', 'weixin.png',
                ]):
                    continue
                # 过滤广告位图（通常 alt 含"广告"或"联系"）
                alt = img.get_attribute('alt') or ''
                if any(skip in alt for skip in ['广告', '联系', '优惠券']):
                    continue
                # 补全相对路径
                if src.startswith('//'):
                    src = 'https:' + src
                elif src.startswith('/'):
                    src = BASE_URL + src
                if src.startswith('http'):
                    img_urls.append(src)

            # 如果正文容器内没找到图片，扩大搜索范围
            if not img_urls:
                all_imgs = page.query_selector_all('img')
                for img in all_imgs:
                    src = img.get_attribute('src') or ''
                    alt = img.get_attribute('alt') or ''
                    # 只取 img.iqnew.com 域名的内容图（排除广告）
                    if 'img.iqnew.com' in src and '广告' not in alt and '联系' not in alt and '优惠券' not in alt:
                        img_urls.append(src)

            # 最多保留 5 张图片
            result['images'] = img_urls[:5]
        else:
            # fallback：尝试从 meta 或 body 提取
            meta_desc = page.query_selector('meta[name="description"]')
            if meta_desc:
                result['description'] = (meta_desc.get_attribute('content') or '')[:DESC_MAX_LEN]

        # --- 2. 提取网站分类（面包屑导航） ---
        breadcrumb = page.query_selector('.breadcrumb, .crumbs, .place, .position, .news-comm')
        if breadcrumb:
            crumb_text = breadcrumb.text_content() or ''
            # 常见分类：现金红包、话费流量、实物活动、QQ活动等
            for cat_name in SITE_CATEGORY_MAP:
                if cat_name in crumb_text:
                    result['site_category'] = cat_name
                    break

        # --- 3. 提取标签 ---
        tags_el = page.query_selector_all('.tags a, .article_tags a, .post-tags a')
        if tags_el:
            tags = [t.text_content().strip() for t in tags_el if t.text_content()]
            # 用标签辅助分类
            tag_text = ' '.join(tags)
            if not result['site_category']:
                for keywords, category in CATEGORY_MAP:
                    for kw in keywords:
                        if kw in tag_text:
                            result['site_category'] = ''  # 不覆盖，由 _map_category 处理
                            break

        return result


# ---------------------------------------------------------------------------
# 独立运行：抓取 + 去重 + 写入数据库
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s',
    )

    parser = argparse.ArgumentParser(description='爱Q生活网爬虫 - 抓取并写入数据库')
    parser.add_argument('--pages', type=int, default=2, help='抓取列表页数（默认2）')
    parser.add_argument('--no-detail', action='store_true', help='不抓取详情页内容')
    parser.add_argument('--dry-run', action='store_true', help='仅抓取不写入数据库')
    args = parser.parse_args()

    from db import CloudDB
    from dedup import is_duplicate

    # 1. 抓取（传入 db 实例以支持图片上传）
    db = CloudDB()
    crawler = IqnewCrawler(max_pages=args.pages, fetch_detail=not args.no_detail,
                           db=None if args.dry_run else db)
    deals = crawler.fetch_deals()
    logger.info(f'抓取完成，共 {len(deals)} 条')

    if args.dry_run:
        logger.info('[DRY RUN] 不写入数据库')
        for d in deals[:5]:
            logger.info(f'  [{d["category1"]}] {d["title"]} | imgs={len(d["images"])}')
    else:
        # 2. 去重 + 写入
        existing_urls = db.get_existing_urls('iqnew')
        logger.info(f'数据库已有 {len(existing_urls)} 条 iqnew 记录')

        new_count = 0
        update_count = 0
        for deal in deals:
            if is_duplicate(deal['source_url'], existing_urls):
                # 已存在：仅更新图片（覆盖失效的外链）
                if deal['images']:
                    try:
                        db.update_deal_images(deal['source_url'], deal['images'])
                        update_count += 1
                        logger.info(f'  ~ 更新图片: {deal["title"][:30]}')
                    except Exception as e:
                        logger.warning(f'  更新图片失败: {deal["title"][:20]} - {e}')
                continue
            try:
                _id = db.insert_deal(deal)
                existing_urls.add(deal['source_url'])
                new_count += 1
                logger.info(f'  + {deal["title"][:30]} -> {_id}')
            except Exception as e:
                logger.warning(f'  写入失败: {deal["title"][:20]} - {e}')

        logger.info(f'完成！新增 {new_count} 条，更新图片 {update_count} 条')

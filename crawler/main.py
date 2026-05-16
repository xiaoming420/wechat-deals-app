import logging
import platform
from apscheduler.schedulers.blocking import BlockingScheduler
from smzdm import SmzdmCrawler
from xiaohongshu import XiaohongshuCrawler, load_config
from iqnew import IqnewCrawler
from db import CloudDB
from dedup import is_duplicate

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
)
logger = logging.getLogger(__name__)

db = CloudDB()
smzdm_crawler = SmzdmCrawler()
iqnew_crawler = IqnewCrawler(db=db)

# 从 config.yaml 读取小红书账号列表
_config = load_config()
_xhs_accounts = _config.get('xiaohongshu', {}).get('accounts', [])
_xhs_max_posts = _config.get('xiaohongshu', {}).get('max_posts_per_account', 20)
xhs_crawler = XiaohongshuCrawler(accounts=_xhs_accounts, max_posts=_xhs_max_posts)

# 小红书 UI 自动化爬虫配置
_xhs_ui_config = _config.get('xiaohongshu_ui', {})
_xhs_ui_enabled = _xhs_ui_config.get('enabled', False)
_xhs_ui_max_notes = _xhs_ui_config.get('max_notes', 20)
_xhs_ui_mode = _xhs_ui_config.get('mode', 'cv')
_xhs_ui_interval_hours = _xhs_ui_config.get('interval_hours', 4)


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


def run_iqnew():
    """抓取爱Q生活网优惠活动，新条目写入、已有条目更新图片。"""
    logger.info('开始抓取爱Q生活网...')
    try:
        deals = iqnew_crawler.fetch_deals(max_pages=2)
        existing_urls = db.get_existing_urls('iqnew')
        new_count = 0
        update_count = 0
        for deal in deals:
            if is_duplicate(deal['source_url'], existing_urls):
                if deal['images']:
                    try:
                        db.update_deal_images(deal['source_url'], deal['images'])
                        update_count += 1
                    except Exception as e:
                        logger.warning(f'更新图片失败: {deal["title"][:20]} - {e}')
                continue
            try:
                db.insert_deal(deal)
                existing_urls.add(deal['source_url'])
                new_count += 1
            except Exception as e:
                logger.warning(f'写入失败: {deal["title"][:20]} - {e}')
        logger.info(f'爱Q生活网抓取完成，新增 {new_count} 条，更新图片 {update_count} 条')
    except Exception as e:
        logger.error(f'爱Q生活网抓取任务异常: {e}')


def run_xhs_ui():
    """通过 UI 自动化（chrome_ext_clicker）采集小红书笔记。

    仅在 Windows 桌面环境下可用。通过 OpenCV 视觉检测在真实 Chrome 中
    遍历笔记卡片，触发导出插件下载 JSON，再导入数据库。
    适用于 Playwright 被反爬封禁时的备选方案。
    """
    if platform.system() != 'Windows':
        logger.info('小红书 UI 自动化仅支持 Windows 桌面环境，跳过')
        return

    logger.info(f'开始小红书 UI 自动化采集（模式={_xhs_ui_mode}，最多 {_xhs_ui_max_notes} 篇）...')
    try:
        from xhs_ui_crawler import XhsUiCrawler
        crawler = XhsUiCrawler(
            max_notes=_xhs_ui_max_notes,
            mode=_xhs_ui_mode,
            do_export=True,
            auto_import=True,
        )
        count = crawler.run()
        logger.info(f'小红书 UI 自动化完成，处理 {count} 篇笔记')
    except Exception as e:
        logger.error(f'小红书 UI 自动化任务异常: {e}')


if __name__ == '__main__':
    run_smzdm()
    run_xiaohongshu()
    run_iqnew()

    scheduler = BlockingScheduler(timezone='Asia/Shanghai')
    scheduler.add_job(run_smzdm, 'interval', hours=1, id='smzdm')
    scheduler.add_job(run_xiaohongshu, 'interval', hours=6, id='xiaohongshu')
    scheduler.add_job(run_iqnew, 'interval', hours=2, id='iqnew')

    # 小红书 UI 自动化（需手动启用）
    if _xhs_ui_enabled:
        scheduler.add_job(run_xhs_ui, 'interval', hours=_xhs_ui_interval_hours, id='xhs_ui')
        logger.info(f'小红书 UI 自动化已启用，每 {_xhs_ui_interval_hours} 小时执行一次')

    logger.info('调度器启动：什么值得买每小时，小红书每6小时，爱Q生活网每2小时')
    scheduler.start()

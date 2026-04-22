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
    scheduler.add_job(run_xiaohongshu, 'interval', hours=6, id='xiaohongshu')
    logger.info('调度器启动：什么值得买每小时，小红书每6小时')
    scheduler.start()

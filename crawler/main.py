import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from smzdm import SmzdmCrawler
from db import CloudDB
from dedup import is_duplicate

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
)
logger = logging.getLogger(__name__)

crawler = SmzdmCrawler()
db = CloudDB()


def run_smzdm():
    """抓取什么值得买好价，去重后写入云数据库。"""
    logger.info('开始抓取什么值得买...')
    try:
        deals = crawler.fetch_deals(max_pages=3)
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


if __name__ == '__main__':
    run_smzdm()
    scheduler = BlockingScheduler(timezone='Asia/Shanghai')
    scheduler.add_job(run_smzdm, 'interval', hours=1, id='smzdm')
    logger.info('调度器启动，每小时抓取一次什么值得买')
    scheduler.start()

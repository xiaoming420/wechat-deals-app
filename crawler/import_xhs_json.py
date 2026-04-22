"""
解析 ~/Downloads/xhs/ 目录下的小红书 JSON 文件，上传图片到微信云存储，写入数据库。
用法: ./venv/bin/python import_xhs_json.py
"""
import os
import sys
import json
import time
import glob
import logging
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from db import CloudDB
from dedup import is_duplicate
from xiaohongshu import _map_category

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

JSON_DIR = os.path.expanduser('~/Downloads/xhs')
TITLE_MAX_LEN = 50
DESC_MAX_LEN = 500


def parse_xhs_json(data: dict) -> dict:
    """将 xhs JSON 文件转换为 deals 集合格式。"""
    title = data.get('title', '').strip()[:TITLE_MAX_LEN]
    desc = data.get('desc', '').strip()[:DESC_MAX_LEN]

    # 用 tags 辅助分类
    tags = data.get('tags', [])
    category1 = _map_category(title) if _map_category(title) != '优惠商品' else _map_category(' '.join(tags))

    # 解析发布时间
    created_at = data.get('noteDateAbsolute') or datetime.utcnow().isoformat()

    return {
        'title': title,
        'description': desc,
        'category1': category1,
        'category2': '',
        'discount_label': '',
        'images': [],           # 后续上传后填入
        'expire_at': '',
        'source': 'xiaohongshu',
        'source_url': data.get('url', ''),
        'status': 'approved',
        'created_by': 'system',
        'created_at': created_at,
        'view_count': 0,
        'save_count': 0,
        'is_promoted': False,
        'promoted_rank': 0,
    }


def upload_images(db: CloudDB, note_id: str, image_urls: list) -> list:
    """下载并上传所有图片，返回 cloud:// file_id 列表。"""
    cloud_ids = []
    for i, url in enumerate(image_urls):
        cloud_path = f'deals/xhs_{note_id}_{i}.jpg'
        try:
            file_id = db.upload_image(url, cloud_path)
            cloud_ids.append(file_id)
            logger.info(f'  图片 {i+1}/{len(image_urls)} 上传成功')
        except Exception as e:
            logger.warning(f'  图片 {i+1} 上传失败，跳过: {e}')
        time.sleep(0.2)
    return cloud_ids


def main():
    json_files = sorted(glob.glob(os.path.join(JSON_DIR, '*.json')))
    if not json_files:
        logger.error(f'在 {JSON_DIR} 下未找到任何 JSON 文件')
        return

    logger.info(f'找到 {len(json_files)} 个 JSON 文件')
    db = CloudDB()
    existing_urls = db.get_existing_urls('xiaohongshu')
    logger.info(f'数据库已有 {len(existing_urls)} 条小红书记录')

    new_count = skip_count = fail_count = 0

    for filepath in json_files:
        filename = os.path.basename(filepath)
        logger.info(f'\n处理: {filename}')

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            logger.error(f'  读取失败: {e}')
            fail_count += 1
            continue

        source_url = data.get('url', '')
        if not source_url:
            logger.warning('  缺少 url 字段，跳过')
            fail_count += 1
            continue

        if is_duplicate(source_url, existing_urls):
            logger.info('  已存在，跳过')
            skip_count += 1
            continue

        deal = parse_xhs_json(data)
        note_id = data.get('id', source_url.split('/')[-1].split('?')[0])

        # 上传图片
        image_urls = data.get('images', [])
        if image_urls:
            logger.info(f'  上传 {len(image_urls)} 张图片...')
            cloud_ids = upload_images(db, note_id, image_urls)
            deal['images'] = cloud_ids

        # 写入数据库
        _id = db.insert_deal(deal)
        existing_urls.add(source_url)
        new_count += 1
        logger.info(f'  ✅ 写入成功: {deal["title"][:30]} -> {_id}')

    logger.info(f'\n完成！新增 {new_count} 条，跳过重复 {skip_count} 条，失败 {fail_count} 条')


if __name__ == '__main__':
    main()

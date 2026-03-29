import os
import yaml
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

TITLE_MAX_LEN = 50
DESC_MAX_LEN = 100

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

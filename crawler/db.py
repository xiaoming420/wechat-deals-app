import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

CLOUD_ENV = os.getenv('CLOUD_ENV')
CLOUD_SECRET_ID = os.getenv('CLOUD_SECRET_ID')
CLOUD_SECRET_KEY = os.getenv('CLOUD_SECRET_KEY')


class CloudDB:
    """封装微信云数据库 HTTP API 调用。"""

    BASE_URL = 'https://tcb-api.tencentcloudapi.com/web'

    def __init__(self):
        self._access_token = None
        self._token_expire = 0

    def get_existing_urls(self, source: str) -> set:
        """查询指定来源已存在的 source_url 集合，用于去重。"""
        result = self._call_cloud_function('getExistingUrls', {'source': source})
        return {item['source_url'] for item in result.get('data', [])}

    def insert_deal(self, deal: dict) -> str:
        """向云数据库 deals 集合插入一条优惠记录，返回新记录 _id。"""
        result = self._call_cloud_function('insertDeal', {'deal': deal})
        return result.get('id', '')

    def _call_cloud_function(self, name: str, data: dict) -> dict:
        """调用微信云函数 HTTP API。"""
        resp = requests.post(
            f'{self.BASE_URL}?action=functions.invokeCloudFunction',
            json={'env': CLOUD_ENV, 'name': name, 'data': data},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json().get('data', {})

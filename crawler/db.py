import os
import time
import json
import logging
import mimetypes
import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

CLOUD_ENV = os.getenv('CLOUD_ENV')
WECHAT_APP_ID = os.getenv('WECHAT_APP_ID')
WECHAT_APP_SECRET = os.getenv('WECHAT_APP_SECRET')

ACCESS_TOKEN_URL = 'https://api.weixin.qq.com/cgi-bin/token'
INVOKE_URL = 'https://api.weixin.qq.com/tcb/invokecloudfunction'
UPLOAD_URL = 'https://api.weixin.qq.com/tcb/uploadfile'
DB_UPDATE_URL = 'https://api.weixin.qq.com/tcb/databaseupdate'


class CloudDB:
    """封装微信云数据库 + 云存储调用（通过微信官方 HTTP API + access_token 鉴权）。"""

    def __init__(self):
        self._access_token = None
        self._token_expire = 0

    def _get_access_token(self) -> str:
        """获取微信 access_token，自动缓存，过期前 60 秒刷新。"""
        if self._access_token and time.time() < self._token_expire - 60:
            return self._access_token
        resp = requests.get(
            ACCESS_TOKEN_URL,
            params={
                'grant_type': 'client_credential',
                'appid': WECHAT_APP_ID,
                'secret': WECHAT_APP_SECRET,
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        if 'access_token' not in data:
            raise RuntimeError(f'获取 access_token 失败: {data}')
        self._access_token = data['access_token']
        self._token_expire = time.time() + data.get('expires_in', 7200)
        logger.debug('access_token 已刷新')
        return self._access_token

    def get_existing_urls(self, source: str) -> set:
        """查询指定来源已存在的 source_url 集合，用于去重。"""
        result = self._call_cloud_function('getExistingUrls', {'source': source})
        return {item['source_url'] for item in result.get('data', [])}

    def insert_deal(self, deal: dict) -> str:
        """向云数据库 deals 集合插入一条优惠记录，返回新记录 _id。"""
        result = self._call_cloud_function('insertDeal', {'deal': deal})
        return result.get('id', '')

    def update_deal_images(self, source_url: str, images: list) -> int:
        """根据 source_url 更新 deal 的 images 字段，返回更新条数。"""
        token = self._get_access_token()
        # 用 TCB 数据库 HTTP API 直接更新，无需云函数
        query = json.dumps({
            'collectionName': 'deals',
            'query': f'{{source_url: "{source_url}"}}',
            'data': json.dumps({'$set': {'images': images}}),
        })
        resp = requests.post(
            DB_UPDATE_URL,
            params={'access_token': token},
            data=json.dumps({
                'env': CLOUD_ENV,
                'query': f'db.collection("deals").where({{source_url: "{source_url}"}}).update({{data: {{images: {json.dumps(images)}}}}})',
            }, ensure_ascii=False).encode('utf-8'),
            headers={'Content-Type': 'application/json; charset=utf-8'},
            timeout=30,
        )
        resp.raise_for_status()
        result = resp.json()
        if result.get('errcode', 0) != 0:
            raise RuntimeError(f'更新 images 失败: {result}')
        return result.get('matched', 0)

    def upload_image(self, image_url: str, cloud_path: str, referer: str = '') -> str:
        """
        下载图片并上传到微信云存储，返回 cloud:// 文件 ID。
        cloud_path: 云存储路径，如 'deals/xhs_abc123.jpg'
        referer: 下载图片时携带的 Referer 头（用于绕过防盗链）
        """
        token = self._get_access_token()

        # 第一步：获取上传凭证
        resp = requests.post(
            UPLOAD_URL,
            params={'access_token': token},
            data=json.dumps({'env': CLOUD_ENV, 'path': cloud_path}).encode('utf-8'),
            headers={'Content-Type': 'application/json; charset=utf-8'},
            timeout=10,
        )
        resp.raise_for_status()
        upload_info = resp.json()
        if upload_info.get('errcode', 0) != 0:
            raise RuntimeError(f'获取上传凭证失败: {upload_info}')

        cos_url = upload_info['url']
        cos_token = upload_info['token']
        authorization = upload_info['authorization']
        file_id = upload_info['file_id']
        cos_file_id = upload_info.get('cos_file_id', '')

        # 第二步：下载原图（携带 Referer 绕过防盗链）
        download_headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
        }
        if referer:
            download_headers['Referer'] = referer
        img_resp = requests.get(
            image_url,
            headers=download_headers,
            timeout=20,
        )
        img_resp.raise_for_status()
        image_data = img_resp.content

        # 第三步：上传到 COS
        content_type = img_resp.headers.get('Content-Type', 'image/jpeg').split(';')[0]
        upload_resp = requests.post(
            cos_url,
            data={
                'key': cloud_path,
                'Signature': authorization,
                'x-cos-security-token': cos_token,
                'x-cos-meta-fileid': cos_file_id,
            },
            files={'file': (os.path.basename(cloud_path), image_data, content_type)},
            timeout=30,
        )
        if upload_resp.status_code not in (200, 204):
            raise RuntimeError(f'上传 COS 失败: {upload_resp.status_code} {upload_resp.text[:200]}')

        return file_id  # cloud://env.bucket/path 格式

    def _call_cloud_function(self, name: str, data: dict) -> dict:
        """调用微信云函数 HTTP API（自动处理 access_token 鉴权）。"""
        token = self._get_access_token()
        resp = requests.post(
            INVOKE_URL,
            params={
                'access_token': token,
                'env': CLOUD_ENV,
                'name': name,
            },
            data=json.dumps(data, ensure_ascii=False).encode('utf-8'),
            headers={'Content-Type': 'application/json; charset=utf-8'},
            timeout=30,
        )
        resp.raise_for_status()
        result = resp.json()
        if result.get('errcode', 0) != 0:
            raise RuntimeError(f'云函数 {name} 调用失败: {result}')
        raw = result.get('resp_data', '{}')
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning(f'云函数 {name} 返回非 JSON: {raw[:200]}')
            return {}

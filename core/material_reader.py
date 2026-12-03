"""Explicit text acquisition; no model, search, or automatic retry."""
import ipaddress
import os
from urllib.parse import urlsplit
from tavily import TavilyClient
from core.material_store import DB_PATH, get_material, save_read_result


def extract_link(url):
    host = urlsplit(url).hostname or ''
    if '.' not in host or host.lower().endswith(('.localhost', '.local', '.internal')):
        raise ValueError('仅支持公开网页链接，请改为粘贴正文')
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        raise ValueError('请使用公开网站域名，或粘贴正文')
    key = os.getenv('TAVILY_API_KEY')
    if not key:
        raise ValueError('未配置网页读取服务，可先粘贴正文')
    try:
        result = TavilyClient(api_key=key).extract(urls=[url], extract_depth='basic', format='text', timeout=20)
    except Exception:
        raise ValueError('网页读取失败，请稍后重试或粘贴正文') from None
    rows = result.get('results', [])
    text = rows[0].get('raw_content') if rows and isinstance(rows[0], dict) else None
    if not isinstance(text, str) or not text.strip():
        raise ValueError('未取得可用正文，请粘贴文本后重新读取')
    if len(text) > 100000:
        raise ValueError('网页正文过长，请粘贴需要参考的部分')
    return text.strip()


def read_material(material_id, db_path=DB_PATH):
    original = get_material(material_id, db_path)
    try:
        text = original['content'] or extract_link(original['url'])
    except ValueError as exc:
        return save_read_result(original, '', str(exc), db_path)
    return save_read_result(original, text, '', db_path)

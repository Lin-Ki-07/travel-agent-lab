"""Local reference collection. Saving never invokes external services."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit

DB_PATH = Path(__file__).resolve().parent.parent / 'data' / 'materials.db'


def _connect(db_path):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute('''CREATE TABLE IF NOT EXISTS materials (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL,
        content TEXT NOT NULL, notes TEXT NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
    return conn


def _validate(data):
    values = {}
    for name, limit in [('title', 200), ('url', 4096), ('content', 100000), ('notes', 10000)]:
        value = data.get(name, '')
        if not isinstance(value, str):
            raise ValueError(f'{name} 必须是文本')
        value = value.strip()
        if len(value) > limit:
            raise ValueError(f'{name} 最多 {limit} 个字符')
        values[name] = value
    if not values['title']:
        raise ValueError('请填写资料标题')
    if not values['url'] and not values['content']:
        raise ValueError('请填写链接或粘贴正文')
    if values['url']:
        try:
            parsed = urlsplit(values['url'])
            valid = parsed.scheme in ('http', 'https') and parsed.hostname and not parsed.username and not parsed.password
        except ValueError:
            valid = False
        if not valid:
            raise ValueError('请填写有效的 HTTP 或 HTTPS 链接')
    return values


def list_materials(db_path=DB_PATH):
    with closing(_connect(db_path)) as conn:
        return [dict(row) for row in conn.execute('SELECT * FROM materials ORDER BY updated_at DESC, id')]


def save_material(data, material_id=None, db_path=DB_PATH):
    values = _validate(data)
    now = datetime.now(timezone.utc).isoformat()
    with closing(_connect(db_path)) as conn:
        with conn:
            if material_id is None:
                material_id = str(uuid4())
                conn.execute('INSERT INTO materials VALUES (?, ?, ?, ?, ?, ?, ?)',
                             (material_id, values['title'], values['url'], values['content'], values['notes'], now, now))
            else:
                result = conn.execute('UPDATE materials SET title=?, url=?, content=?, notes=?, updated_at=? WHERE id=?',
                                      (values['title'], values['url'], values['content'], values['notes'], now, material_id))
                if result.rowcount != 1:
                    raise KeyError(material_id)
            return dict(conn.execute('SELECT * FROM materials WHERE id=?', (material_id,)).fetchone())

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
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('''CREATE TABLE IF NOT EXISTS material_folders (
        id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS materials (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL,
        content TEXT NOT NULL, notes TEXT NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
    if 'folder_id' not in {row['name'] for row in conn.execute('PRAGMA table_info(materials)')}:
        conn.execute('ALTER TABLE materials ADD COLUMN folder_id TEXT REFERENCES material_folders(id)')
    conn.commit()
    return conn


def list_folders(db_path=DB_PATH):
    with closing(_connect(db_path)) as conn:
        return [dict(row) for row in conn.execute('SELECT * FROM material_folders ORDER BY name, id')]


def create_folder(name, db_path=DB_PATH):
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 60:
        raise ValueError('文件夹名称须为1至60个字符')
    folder = {'id': str(uuid4()), 'name': name.strip()}
    with closing(_connect(db_path)) as conn:
        try:
            with conn:
                conn.execute('INSERT INTO material_folders (id, name) VALUES (?, ?)', (folder['id'], folder['name']))
        except sqlite3.IntegrityError:
            raise ValueError('已存在同名文件夹') from None
    return folder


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
            if 'folder_id' in data:
                folder_id = data['folder_id']
            elif material_id is not None:
                old = conn.execute('SELECT folder_id FROM materials WHERE id=?', (material_id,)).fetchone()
                folder_id = old['folder_id'] if old else None
            else:
                folder_id = None
            if folder_id is not None and (not isinstance(folder_id, str) or not conn.execute(
                    'SELECT 1 FROM material_folders WHERE id=?', (folder_id,)).fetchone()):
                raise ValueError('文件夹不存在，请重新选择')
            if material_id is None:
                material_id = str(uuid4())
                conn.execute('INSERT INTO materials (id,title,url,content,notes,created_at,updated_at,folder_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                             (material_id, values['title'], values['url'], values['content'], values['notes'], now, now, folder_id))
            else:
                result = conn.execute('UPDATE materials SET title=?, url=?, content=?, notes=?, updated_at=?, folder_id=? WHERE id=?',
                                      (values['title'], values['url'], values['content'], values['notes'], now, folder_id, material_id))
                if result.rowcount != 1:
                    raise KeyError(material_id)
            return dict(conn.execute('SELECT * FROM materials WHERE id=?', (material_id,)).fetchone())

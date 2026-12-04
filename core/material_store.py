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
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('''CREATE TABLE IF NOT EXISTS material_folders (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS materials (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL,
                content TEXT NOT NULL, notes TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
            if 'folder_id' not in {row['name'] for row in conn.execute('PRAGMA table_info(materials)')}:
                conn.execute('ALTER TABLE materials ADD COLUMN folder_id TEXT REFERENCES material_folders(id)')
            columns = {row['name'] for row in conn.execute('PRAGMA table_info(materials)')}
            for name, definition in [('read_status', "TEXT NOT NULL DEFAULT 'unread'"),
                                     ('read_text', "TEXT NOT NULL DEFAULT ''"),
                                     ('read_error', "TEXT NOT NULL DEFAULT ''"), ('read_at', 'TEXT')]:
                if name not in columns:
                    conn.execute(f'ALTER TABLE materials ADD COLUMN {name} {definition}')
            conn.execute('''CREATE TABLE IF NOT EXISTS material_plan_links (
                material_id TEXT NOT NULL REFERENCES materials(id), plan_id TEXT NOT NULL,
                PRIMARY KEY(material_id, plan_id))''')
    except BaseException:
        conn.close()
        raise
    return conn


def material_plan_ids(material_id, db_path=DB_PATH):
    with closing(_connect(db_path)) as conn:
        if not conn.execute('SELECT 1 FROM materials WHERE id=?', (material_id,)).fetchone():
            raise KeyError(material_id)
        return [row['plan_id'] for row in conn.execute(
            'SELECT plan_id FROM material_plan_links WHERE material_id=? ORDER BY plan_id', (material_id,))]


def set_material_plan(material_id, plan_id, linked, db_path=DB_PATH):
    with closing(_connect(db_path)) as conn:
        with conn:
            if not conn.execute('SELECT 1 FROM materials WHERE id=?', (material_id,)).fetchone():
                raise KeyError(material_id)
            if linked:
                conn.execute('INSERT OR IGNORE INTO material_plan_links VALUES (?,?)', (material_id, plan_id))
            else:
                conn.execute('DELETE FROM material_plan_links WHERE material_id=? AND plan_id=?', (material_id, plan_id))
    return material_plan_ids(material_id, db_path)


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


class DuplicateMaterialError(ValueError):
    def __init__(self, material):
        super().__init__('该链接已收藏')
        self.material = material


def save_material(data, material_id=None, db_path=DB_PATH):
    values = _validate(data)
    now = datetime.now(timezone.utc).isoformat()
    with closing(_connect(db_path)) as conn:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            if material_id is not None and not conn.execute('SELECT 1 FROM materials WHERE id=?', (material_id,)).fetchone():
                raise KeyError(material_id)
            # Unchanged links remain editable, including legacy duplicate records.
            previous_url = conn.execute('SELECT url FROM materials WHERE id=?', (material_id,)).fetchone() if material_id else None
            if values['url'] and (previous_url is None or previous_url['url'] != values['url']):
                duplicate = conn.execute('SELECT * FROM materials WHERE url=? ORDER BY created_at,id LIMIT 1', (values['url'],)).fetchone()
                if duplicate:
                    raise DuplicateMaterialError(dict(duplicate))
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
                previous = conn.execute('SELECT url,content FROM materials WHERE id=?', (material_id,)).fetchone()
                if previous and (previous['url'] != values['url'] or previous['content'] != values['content']):
                    conn.execute("UPDATE materials SET read_status='unread', read_text='', read_error='', read_at=NULL WHERE id=?", (material_id,))
                result = conn.execute('UPDATE materials SET title=?, url=?, content=?, notes=?, updated_at=?, folder_id=? WHERE id=?',
                                      (values['title'], values['url'], values['content'], values['notes'], now, folder_id, material_id))
                if result.rowcount != 1:
                    raise KeyError(material_id)
            return dict(conn.execute('SELECT * FROM materials WHERE id=?', (material_id,)).fetchone())


def get_material(material_id, db_path=DB_PATH):
    with closing(_connect(db_path)) as conn:
        row = conn.execute('SELECT * FROM materials WHERE id=?', (material_id,)).fetchone()
        if row is None:
            raise KeyError(material_id)
        return dict(row)


def save_read_result(original, text, error, db_path=DB_PATH):
    """Never attach a response to source text edited during a slow extraction."""
    with closing(_connect(db_path)) as conn:
        with conn:
            result = conn.execute('''UPDATE materials SET read_status=?,read_text=?,read_error=?,read_at=?
                WHERE id=? AND url=? AND content=?''',
                ('failed' if error else 'ready', text, error, datetime.now(timezone.utc).isoformat(),
                 original['id'], original['url'], original['content']))
            if result.rowcount != 1:
                raise ValueError('资料已修改，请重新读取')
    return get_material(original['id'], db_path)


def list_plan_materials(plan_id, db_path=DB_PATH):
    with closing(_connect(db_path)) as conn:
        return [dict(row) for row in conn.execute("""SELECT m.* FROM materials m
            JOIN material_plan_links l ON l.material_id = m.id
            WHERE l.plan_id = ? ORDER BY m.updated_at DESC, m.id""", (plan_id,))]


def list_material_candidates(plan_id=None, selected_material_ids=None, *, db_path):
    """Load permitted records, without reading them or judging relevance.

    A missing plan ID supports explicit selection before a trip is saved.
    The database path is required to keep the storage boundary explicit.
    Unknown selected IDs raise KeyError rather than silently disappearing.
    Trip existence is the caller's responsibility, as with list_plan_materials.
    """
    if plan_id is not None and (not isinstance(plan_id, str) or not plan_id.strip()):
        raise ValueError('plan_id 必须是非空文本或None')
    if selected_material_ids is None:
        selected_material_ids = []
    if not isinstance(selected_material_ids, (list, tuple)) or any(
            not isinstance(mid, str) or not mid.strip() for mid in selected_material_ids):
        raise ValueError('selected_material_ids 必须是非空资料ID的列表')
    selected_ids = set(selected_material_ids)
    with closing(_connect(db_path)) as conn:
        # Key by ID so shared links and repeated selections never multiply rows.
        candidates = {}
        if plan_id is not None:
            candidates.update((row['id'], dict(row)) for row in conn.execute(
                '''SELECT m.* FROM materials m
                JOIN material_plan_links l ON l.material_id=m.id
                WHERE l.plan_id=?''', (plan_id,)))
        for material_id in sorted(selected_ids):
            row = conn.execute('SELECT * FROM materials WHERE id=?', (material_id,)).fetchone()
            if row is None:
                raise KeyError(material_id)
            candidates[material_id] = dict(row)
        return sorted(candidates.values(), key=lambda item: (item['updated_at'], item['id']), reverse=True)

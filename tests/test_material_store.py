import tempfile
import sqlite3
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from core.material_api import router
from core.material_store import list_materials, save_material, create_folder, list_folders


class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'materials.db'

    def tearDown(self):
        self.temp.cleanup()

    def test_concurrent_first_reads_initialize_one_database(self):
        start = Barrier(8, timeout=5)

        def read(index):
            start.wait()
            return (list_materials if index % 2 else list_folders)(self.db)

        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(list(pool.map(read, range(8))), [[]] * 8)
        self.assertEqual(save_material({'title': '清单', 'content': '正文'}, db_path=self.db)['read_status'], 'unread')

    def test_save_and_update_survive_independent_connections(self):
        with patch('requests.sessions.Session.request', side_effect=AssertionError('unexpected network')):
            saved = save_material({'title': '青岛清单', 'content': '信号山\n八大关', 'notes': '晴天去'}, db_path=self.db)
            self.assertEqual(list_materials(self.db)[0]['content'], '信号山\n八大关')
            updated = save_material({'title': '改名', 'url': 'https://example.com/travel', 'notes': '备选'}, saved['id'], self.db)
            self.assertEqual(updated['created_at'], saved['created_at'])
            self.assertEqual(list_materials(self.db), [updated])
            with self.assertRaises(KeyError):
                save_material({'title': '未知', 'content': '正文'}, 'missing', self.db)

    def test_invalid_input_never_creates_record(self):
        for value in [{'title': '无内容'}, {'title': '', 'content': '正文'},
                      {'title': '错误链接', 'url': 'javascript:alert(1)'},
                      {'title': '错误类型', 'content': []},
                      {'title': '太长', 'notes': 'x' * 10001, 'content': '正文'}]:
            with self.subTest(value=str(value)[:40]), self.assertRaises(ValueError):
                save_material(value, db_path=self.db)
        self.assertEqual(list_materials(self.db), [])

    def test_legacy_database_migrates_and_folder_assignment_persists(self):
        with closing(sqlite3.connect(self.db)) as conn:
            with conn:
                conn.execute('CREATE TABLE materials (id TEXT PRIMARY KEY,title TEXT,url TEXT,content TEXT,notes TEXT,created_at TEXT,updated_at TEXT)')
                conn.execute("INSERT INTO materials VALUES ('old','旧收藏','','正文','','before','before')")
        self.assertIsNone(list_materials(self.db)[0]['folder_id'])
        folder = create_folder(' 青岛 ', self.db)
        self.assertEqual(list_folders(self.db), [folder])
        updated = save_material({'title': '旧收藏', 'content': '正文', 'folder_id': folder['id']}, 'old', self.db)
        self.assertEqual(updated['created_at'], 'before')
        self.assertEqual(list_materials(self.db)[0]['folder_id'], folder['id'])
        # Old clients editing without folder_id must not silently unfile a record.
        self.assertEqual(save_material({'title': '改名', 'content': '正文'}, 'old', self.db)['folder_id'], folder['id'])
        with self.assertRaises(ValueError):
            create_folder('青岛', self.db)
        with self.assertRaises(ValueError):
            save_material({'title': '旧收藏', 'content': '正文', 'folder_id': 'missing'}, 'old', self.db)
        self.assertIsNone(save_material({'title': '旧收藏', 'content': '正文', 'folder_id': None}, 'old', self.db)['folder_id'])

    def test_api_create_edit_list_and_errors(self):
        app = FastAPI()
        app.include_router(router)
        with patch('core.material_api.list_materials', side_effect=lambda: list_materials(self.db)), patch(
            'core.material_api.save_material', side_effect=lambda data, material_id=None: save_material(data, material_id, self.db)
        ), patch('core.material_api.list_folders', side_effect=lambda: list_folders(self.db)), patch(
            'core.material_api.create_folder', side_effect=lambda name: create_folder(name, self.db)
        ), TestClient(app) as client:
            folder_response = client.post('/api/materials/folders', json={'name': '青岛'})
            self.assertEqual(folder_response.status_code, 201)
            self.assertEqual(client.get('/api/materials/folders').json()['folders'], [folder_response.json()])
            self.assertEqual(client.post('/api/materials/folders', json={'name': '青岛'}).status_code, 422)
            self.assertEqual(client.post('/api/materials', json={'title': '空'}).status_code, 422)
            response = client.post('/api/materials', json={'title': '攻略', 'url': 'https://example.com'})
            self.assertEqual(response.status_code, 201)
            material_id = response.json()['id']
            self.assertEqual(client.put(f'/api/materials/{material_id}', json={'title': '修改', 'content': '正文'}).status_code, 200)
            self.assertEqual(client.get('/api/materials').json()['materials'][0]['title'], '修改')
            self.assertEqual(client.put('/api/materials/missing', json={'title': '未知', 'content': '正文'}).status_code, 404)

    def test_duplicate_link_conflict_preserves_record_and_concurrent_create(self):
        from concurrent.futures import ThreadPoolExecutor
        from core.material_store import DuplicateMaterialError, get_material, save_read_result, set_material_plan, material_plan_ids
        original = save_material({'title':'原资料','url':'https://example.com/a','content':'正文','notes':'备注'}, db_path=self.db)
        original = save_read_result(original, '已读取正文', '', self.db)
        set_material_plan(original['id'], 'trip', True, self.db)
        with self.assertRaises(DuplicateMaterialError):
            save_material({'title':'重复','url':' https://example.com/a ','notes':'不能覆盖'}, db_path=self.db)
        self.assertEqual(get_material(original['id'], self.db), original)
        self.assertEqual(material_plan_ids(original['id'], self.db), ['trip'])
        other = save_material({'title':'其他','content':'文字'}, db_path=self.db)
        with self.assertRaises(DuplicateMaterialError):
            save_material({'title':'其他','url':original['url']}, other['id'], self.db)
        self.assertEqual(get_material(other['id'], self.db), other)
        self.assertEqual(save_material({'title':'正常编辑','url':original['url']}, original['id'], self.db)['title'], '正常编辑')
        def create(_):
            try:
                return save_material({'title':'并发','url':'https://example.com/concurrent'}, db_path=self.db)['id']
            except DuplicateMaterialError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(value is not None for value in pool.map(create, range(2))), 1)

    def test_api_duplicate_returns_existing_material(self):
        app = FastAPI(); app.include_router(router)
        with patch('core.material_api.save_material', side_effect=lambda data, material_id=None: save_material(data, material_id, self.db)), TestClient(app) as client:
            original = client.post('/api/materials', json={'title':'原资料','url':'https://example.com/a'}).json()
            duplicate = client.post('/api/materials', json={'title':'重复','url':original['url']})
            self.assertEqual(duplicate.status_code, 409)
            self.assertEqual(duplicate.json()['detail'], {'code':'duplicate_url','material':original})
            other = client.post('/api/materials', json={'title':'其他','content':'文字'}).json()
            self.assertEqual(client.put('/api/materials/'+other['id'],json={'title':'改链接','url':original['url']}).status_code, 409)

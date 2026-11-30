import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from core.material_api import router
from core.material_store import list_materials, save_material


class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'materials.db'

    def tearDown(self):
        self.temp.cleanup()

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

    def test_api_create_edit_list_and_errors(self):
        app = FastAPI()
        app.include_router(router)
        with patch('core.material_api.list_materials', side_effect=lambda: list_materials(self.db)), patch(
            'core.material_api.save_material', side_effect=lambda data, material_id=None: save_material(data, material_id, self.db)
        ), TestClient(app) as client:
            self.assertEqual(client.post('/api/materials', json={'title': '空'}).status_code, 422)
            response = client.post('/api/materials', json={'title': '攻略', 'url': 'https://example.com'})
            self.assertEqual(response.status_code, 201)
            material_id = response.json()['id']
            self.assertEqual(client.put(f'/api/materials/{material_id}', json={'title': '修改', 'content': '正文'}).status_code, 200)
            self.assertEqual(client.get('/api/materials').json()['materials'][0]['title'], '修改')
            self.assertEqual(client.put('/api/materials/missing', json={'title': '未知', 'content': '正文'}).status_code, 404)

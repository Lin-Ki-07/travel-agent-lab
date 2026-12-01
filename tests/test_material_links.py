import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from core.material_api import router
from core.material_store import list_plan_materials, save_read_result, save_material, get_material, material_plan_ids, set_material_plan


class LinkTests(unittest.TestCase):
    def test_multiple_links_are_idempotent_and_unlink_preserves_original(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'm.db'
            item = save_material({'title': '参考', 'content': '正文'}, db_path=db)
            for plan in ['a', 'a', 'b']:
                set_material_plan(item['id'], plan, True, db)
            self.assertEqual(material_plan_ids(item['id'], db), ['a', 'b'])
            set_material_plan(item['id'], 'a', False, db)
            set_material_plan(item['id'], 'a', False, db)
            self.assertEqual(material_plan_ids(item['id'], db), ['b'])
            self.assertEqual(get_material(item['id'], db), item)

    def test_api_rejects_unknown_plan_and_hides_deleted_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'm.db'
            item = save_material({'title': '参考', 'content': '正文'}, db_path=db)
            app = FastAPI(); app.include_router(router)
            plans = [{'plan_id': 'a', 'destination': '青岛'}]
            with patch('core.material_api.list_saved_plans', side_effect=lambda: plans), patch(
                'core.material_api.material_plan_ids', side_effect=lambda mid: material_plan_ids(mid, db)
            ), patch('core.material_api.set_material_plan', side_effect=lambda mid, pid, linked: set_material_plan(mid, pid, linked, db)), TestClient(app) as client:
                url = f"/api/materials/{item['id']}/plans"
                self.assertEqual(client.put(url+'/missing', json={'linked': True}).status_code, 404)
                self.assertEqual(client.put(url+'/a', json={'linked': 'yes'}).status_code, 422)
                self.assertEqual(client.put(url+'/a', json={'linked': True}).json()['plans'], plans)
                plans.clear()
                self.assertEqual(client.get(url).json()['plans'], [])
                self.assertEqual(client.put(url+'/a', json={'linked': False}).status_code, 200)
                self.assertEqual(get_material(item['id'], db)['read_status'], 'unread')

    def test_plan_view_filters_links_and_preserves_read_state(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'm.db'
            first = save_material({'title': '共享资料', 'content': '原始正文'}, db_path=db)
            other = save_material({'title': '其他旅程', 'content': '不应出现'}, db_path=db)
            save_material({'title': '未关联', 'content': '不应出现'}, db_path=db)
            set_material_plan(first['id'], 'a', True, db)
            set_material_plan(first['id'], 'b', True, db)
            set_material_plan(other['id'], 'b', True, db)
            ready = save_read_result(first, '已读取正文', '', db)
            app = FastAPI(); app.include_router(router)
            plans = [{'plan_id': 'a'}, {'plan_id': 'b'}, {'plan_id': 'empty'}]
            with patch('core.material_api.list_saved_plans', side_effect=lambda: plans), patch(
                'core.material_api.list_plan_materials', side_effect=lambda pid: list_plan_materials(pid, db)
            ), patch('core.material_api.read_material', side_effect=AssertionError('must not read')), TestClient(app) as client:
                self.assertEqual(client.get('/api/materials/plans/a').json()['materials'], [ready])
                self.assertEqual(len(client.get('/api/materials/plans/b').json()['materials']), 2)
                self.assertEqual(client.get('/api/materials/plans/empty').json()['materials'], [])
                self.assertEqual(client.get('/api/materials/plans/missing').status_code, 404)
                set_material_plan(first['id'], 'a', False, db)
                self.assertEqual(client.get('/api/materials/plans/a').json()['materials'], [])
                self.assertEqual(get_material(first['id'], db), ready)
                plans.clear()
                self.assertEqual(client.get('/api/materials/plans/b').status_code, 404)

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from core.material_api import router
from core.material_store import save_material, get_material, material_plan_ids, set_material_plan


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

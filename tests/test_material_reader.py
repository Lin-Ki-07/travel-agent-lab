import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core.material_store import save_material, get_material, save_read_result
from core.material_reader import read_material


class ReaderTests(unittest.TestCase):
    def test_local_read_edit_invalidation_and_notes_preserve(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'm.db'
            item = save_material({'title': '清单', 'content': '八大关'}, db_path=db)
            with patch('core.material_reader.extract_link', side_effect=AssertionError('unexpected call')):
                ready = read_material(item['id'], db)
            self.assertEqual(ready['read_text'], '八大关')
            self.assertEqual(save_material({'title': '改名', 'content': '八大关', 'notes': '下午'}, item['id'], db)['read_status'], 'ready')
            self.assertEqual(save_material({'title': '清单', 'content': '信号山'}, item['id'], db)['read_status'], 'unread')
            with self.assertRaises(ValueError):
                save_read_result(item, '过期结果', '', db)

    def test_failure_persists_and_retry_succeeds_without_losing_source(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'm.db'
            item = save_material({'title': '链接', 'url': 'https://example.com/a'}, db_path=db)
            with patch('core.material_reader.extract_link', side_effect=ValueError('未取得正文')):
                self.assertEqual(read_material(item['id'], db)['read_status'], 'failed')
            self.assertEqual(get_material(item['id'], db)['url'], item['url'])
            with patch('core.material_reader.extract_link', return_value='正文'):
                ready = read_material(item['id'], db)
            self.assertEqual(ready['read_status'], 'ready')
            self.assertEqual(ready['read_error'], '')

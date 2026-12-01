import concurrent.futures
import tempfile
from pathlib import Path
import unittest
from server.store import Store,Conflict,InvalidUpdate

class StoreTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
  self.path=str(Path(self.temp.name)/'synthetic.db'); self.store=Store(self.path)
 def test_save_restart_retry_and_changed_request(self):
  base=self.store.read()['revision']; fields={'time':'10:00','description':'合成修改'}
  result=self.store.update(base,'request_000000001',fields)
  restarted=Store(self.path)
  self.assertEqual(restarted.read()['revision'],result['revision'])
  self.assertEqual(restarted.update(base,'request_000000001',fields),result)
  with self.assertRaises(InvalidUpdate): restarted.update(base,'request_000000001',{'time':'11:00','description':'其他修改'})
 def test_conflict_never_overwrites(self):
  base=self.store.read()['revision']; first={'time':'10:00','description':'电脑修改'}
  self.store.update(base,'request_000000001',first)
  with self.assertRaises(Conflict): self.store.update(base,'request_000000002',{'time':'11:00','description':'手机修改'})
  self.assertEqual(self.store.read()['fields'],first)
 def test_race_only_one_winner(self):
  base=self.store.read()['revision']
  def update(i):
   try:return self.store.update(base,f'request_{i:09}',{'time':'10:00','description':str(i)})
   except Conflict:return None
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(update,range(4)))
  self.assertEqual(sum(x is not None for x in results),1)
 def test_rejects_unapproved_fields_and_invalid_time(self):
  base=self.store.read()['revision']
  for fields in ({'time':'25:00','description':'x'},{'time':'09:00','description':'x','route':{}},{'time':'09:00','description':''}):
   with self.assertRaises(InvalidUpdate): self.store.update(base,'request_000000001',fields)
 def test_same_content_no_revision_churn(self):
  original=self.store.read()
  result=self.store.update(original['revision'],'request_000000001',original['fields'])
  self.assertEqual(result['revision'],original['revision'])

import tempfile,sqlite3,json,unittest
from pathlib import Path
from server.export_snapshot import export_selected
class SnapshotTests(unittest.TestCase):
 def test_readonly_exact_snapshot_and_routes(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory); db=root/'source.db'
   data={'request':{'destination':'test'},'places':[],'daily_plans':[{'route':{'geometry':'synthetic'}}]}
   c=sqlite3.connect(db);c.execute('CREATE TABLE saved_plans(plan_id TEXT,schema_version INTEGER,itinerary_json TEXT)');c.execute('INSERT INTO saved_plans VALUES(?,?,?)',('id',1,json.dumps(data)));c.commit();c.close()
   before=db.read_bytes();result=export_selected(db,'test',root/'snapshot.json')
   self.assertEqual(before,db.read_bytes());self.assertEqual(result['itinerary'],data);self.assertTrue(result['read_only'])
   with self.assertRaises(ValueError):export_selected(db,'missing',root/'missing.json')
   with self.assertRaises(FileExistsError):export_selected(db,'test',root/'snapshot.json')

"""Explicitly selected business snapshot export. Read-only SQLite, no app imports."""
import hashlib,json,sqlite3
from pathlib import Path

def export_selected(database, destination, output):
 uri=Path(database).resolve().as_uri()+'?mode=ro'
 connection=sqlite3.connect(uri,uri=True)
 try:
  connection.execute('PRAGMA query_only=ON')
  rows=connection.execute("SELECT plan_id,schema_version,itinerary_json FROM saved_plans WHERE json_extract(itinerary_json,'$.request.destination')=?",(destination,)).fetchall()
 finally:connection.close()
 if len(rows)!=1:raise ValueError('Selection must identify exactly one itinerary')
 plan_id,version,raw=rows[0]
 if version!=1:raise ValueError('Unsupported schema')
 data=json.loads(raw)
 allowed={'request','places','daily_plans','estimated_total_cny','generated_at','web_evidence'}
 if set(data)-allowed:raise ValueError('Unknown fields require review')
 if not isinstance(data.get('daily_plans'),list) or not isinstance(data.get('places'),list):raise ValueError('Invalid itinerary')
 payload={'protocol_version':1,'schema_version':1,'plan_id':plan_id,'itinerary':data,'read_only':True}
 payload['revision']=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 output=Path(output)
 with output.open('x',encoding='utf-8') as stream:json.dump(payload,stream,ensure_ascii=False)
 return payload

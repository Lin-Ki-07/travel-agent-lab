"""Explicitly approved LAN trial; no business routes or automatic firewall changes."""
import argparse, ipaddress, json, socket, threading, time
from pathlib import Path
import uvicorn
from starlette.responses import Response
from server.app import create_app
from server.pairing import Pairing
from server.pair_file import write_pair_file
from server.store import Store
from server.tls_identity import create_identity


def main():
 parser=argparse.ArgumentParser()
 parser.add_argument('--interface',required=True)
 parser.add_argument('--approved-personal-network',action='store_true',required=True)
 parser.add_argument('--snapshot',type=Path,help='Optional explicitly selected snapshot')
 args=parser.parse_args()
 interface=ipaddress.ip_interface(args.interface)
 approved=any(interface.ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
 if interface.version!=4 or not approved:raise SystemExit('RFC1918 interface required')
 root=Path(__file__).resolve().parents[1]
 runtime=root/'runtime'/'lan';runtime.mkdir(parents=True,exist_ok=True)
 cert,key=runtime/'server.pem',runtime/'server.key'
 if not cert.exists() and not key.exists():create_identity(runtime,(str(interface.ip),),approved_lan=True)
 from cryptography import x509
 identity=x509.load_pem_x509_certificate(cert.read_bytes())
 if interface.ip not in identity.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress):
  raise SystemExit('Existing identity does not match interface; explicit re-pairing required')
 pairing=Pairing()
 snapshot=json.loads(args.snapshot.read_text(encoding='utf-8')) if args.snapshot else None
 app=create_app(pairing,Store(str(runtime/'synthetic.db')),snapshot)
 @app.middleware('http')
 async def subnet_only(request,call_next):
  try:allowed=request.client and ipaddress.ip_address(request.client.host) in interface.network
  except ValueError:allowed=False
  if not allowed:return Response(status_code=403)
  return await call_next(request)
 listener=socket.socket();listener.bind((str(interface.ip),8443));listener.listen(16)
 server=uvicorn.Server(uvicorn.Config(app,ssl_certfile=str(cert),ssl_keyfile=str(key),proxy_headers=False,access_log=False,log_level='warning',lifespan='off'))
 thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True);thread.start()
 path=runtime/('pair-'+__import__('secrets').token_hex(4)+'.json')
 try:
  deadline=time.monotonic()+5
  while not server.started and time.monotonic()<deadline:time.sleep(.02)
  if not server.started:raise RuntimeError('LAN service did not start')
  pin=write_pair_file(path,pairing,cert,'https://'+str(interface.ip)+':8443')
  print('PAIR_FILE='+path.name,flush=True)
  print('SHA256='+' '.join(pin[i:i+4] for i in range(0,64,4)),flush=True)
  print('LAN trial ready; pairing expires in 180 seconds; service stops in 30 minutes.',flush=True)
  time.sleep(1800)
 finally:
  pairing.revoke();server.should_exit=True;thread.join(timeout=10);listener.close();path.unlink(missing_ok=True)
if __name__=='__main__':main()

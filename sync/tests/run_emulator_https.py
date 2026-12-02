"""Ephemeral emulator HTTPS integration; fixture is androidTest-only and removed afterward."""
import json, os, socket, subprocess, tempfile, threading, time
from pathlib import Path
import uvicorn
from server.app import create_app
from server.pairing import Pairing
from server.store import Store
from server.tls_identity import create_identity

root=Path(__file__).resolve().parents[2]
adb=os.environ.get('ADB','adb')
fixture=root/'mobile/android/app/src/androidTest/assets/synthetic-fixture.json'
fixture.parent.mkdir(parents=True,exist_ok=True)
if fixture.exists(): raise RuntimeError('Existing fixture must not be overwritten')
with tempfile.TemporaryDirectory() as directory:
 cert,key,pin=create_identity(directory)
 pairing=Pairing()
 listener=socket.socket(); listener.bind(('127.0.0.1',0)); listener.listen(16)
 port=listener.getsockname()[1]
 server=uvicorn.Server(uvicorn.Config(create_app(pairing,Store(str(Path(directory)/"synthetic.db"))),ssl_certfile=str(cert),ssl_keyfile=str(key),proxy_headers=False,access_log=False,log_level='critical',lifespan='off'))
 thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True); thread.start()
 try:
  deadline=time.monotonic()+5
  while not server.started and time.monotonic()<deadline: time.sleep(.01)
  if not server.started: raise RuntimeError('HTTPS startup failed')
  # Match endpoint SAN through adb reverse; host listener remains loopback only.
  subprocess.run([str(adb),'-e','reverse',f'tcp:{port}',f'tcp:{port}'],check=True,capture_output=True)
  fixture.write_text(json.dumps({'address':f'https://127.0.0.1:{port}','pem':cert.read_text(),'pin':pin,'secret':pairing.open_window()}),encoding='utf-8')
  env=os.environ.copy()
  result=subprocess.run((['cmd','/c','gradlew.bat'] if os.name=='nt' else ['./gradlew'])+[':app:assembleDebug',':app:assembleDebugAndroidTest','--offline','--console=plain'],cwd=root/'mobile/android',env=env,capture_output=True,text=True)
  if result.returncode: raise RuntimeError('Test APK build failed: '+result.stderr[-2000:])
  subprocess.run([str(adb),'-e','install','-r',str(root/'mobile/android/app/build/outputs/apk/debug/app-debug.apk')],check=True,capture_output=True)
  apk=root/'mobile/android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'
  subprocess.run([str(adb),'-e','install','-r',str(apk)],check=True,capture_output=True)
  result=subprocess.run([str(adb),'-e','shell','am','instrument','-w','-e','class','lab.travelagent.mobile.SyncClientTest','lab.travelagent.mobile.test/androidx.test.runner.AndroidJUnitRunner'],capture_output=True,text=True,timeout=60)
  print(result.stdout)
  if 'OK (1 test)' not in result.stdout: raise RuntimeError('Emulator HTTPS test failed')
 finally:
  fixture.unlink(missing_ok=True)
  pairing.revoke(); server.should_exit=True; thread.join(timeout=10); listener.close()
  subprocess.run([str(adb),'-e','reverse','--remove',f'tcp:{port}'],capture_output=True)

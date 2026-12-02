"""Synthetic browser rendering -> ZXing decode -> verified HTTPS pairing."""
from pathlib import Path
import os, socket, subprocess, tempfile, threading, time
import uvicorn
from server.app import create_app
from server.pair_portal import create_portal
from server.pairing import Pairing
from server.tls_identity import create_identity

root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as directory:
    work=Path(directory)
    cert,key,_=create_identity(work)
    pairing=Pairing()
    sockets=[];servers=[];threads=[]
    try:
        for _ in range(2):
            sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen(16);sockets.append(sock)
        api_port,ui_port=[sock.getsockname()[1] for sock in sockets]
        for i,app in enumerate([create_app(pairing),create_portal(pairing,cert,f'https://127.0.0.1:{api_port}',ui_port)]):
            tls=dict(ssl_certfile=str(cert),ssl_keyfile=str(key)) if i==0 else {}
            server=uvicorn.Server(uvicorn.Config(app,proxy_headers=False,access_log=False,log_level='critical',lifespan='off',**tls))
            thread=threading.Thread(target=server.run,kwargs={'sockets':[sockets[i]]},daemon=True)
            servers.append(server);threads.append(thread);thread.start()
        deadline=time.monotonic()+10
        while not all(s.started for s in servers) and time.monotonic()<deadline:time.sleep(.02)
        assert all(s.started for s in servers)
        jar=next((Path(os.environ.get('GRADLE_USER_HOME', Path.home()/'.gradle'))/'caches/modules-2/files-2.1/com.google.zxing/core/3.4.1').rglob('*.jar'))
        java=Path(os.environ['JAVA_HOME'])/'bin'
        suffix='.exe' if os.name=='nt' else ''
        harness=work/'QrDecode.java'
        harness.write_text("""import javax.imageio.ImageIO;
import java.nio.file.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
public class QrDecode {
 public static void main(String[] args) throws Exception {
  var image=ImageIO.read(Path.of(args[0]).toFile());
  int w=image.getWidth(),h=image.getHeight();
  var source=new RGBLuminanceSource(w,h,image.getRGB(0,0,w,h,null,0,w));
  var result=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(source)));
  Files.writeString(Path.of(args[1]),result.getText());
 }
}""",encoding='utf-8')
        subprocess.run([str(java/('javac'+suffix)),'-cp',str(jar),str(harness)],check=True,capture_output=True)
        env=os.environ.copy()
        subprocess.run(['node',str(root/'tests/qr_browser_check.cjs'),f'http://127.0.0.1:{ui_port}/',str(work),str(java/('java'+suffix)),str(jar)],env=env,check=True,timeout=90)
    finally:
        pairing.revoke()
        for server in servers:server.should_exit=True
        for thread in threads:thread.join(timeout=10)
        for sock in sockets:sock.close()

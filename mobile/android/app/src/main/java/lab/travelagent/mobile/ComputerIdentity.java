package lab.travelagent.mobile;
import android.content.Context;
import android.util.AtomicFile;
import org.json.JSONObject;
import java.io.File;
import java.nio.charset.StandardCharsets;

/** Public identity metadata only; no pairing secret or device token. */
final class ComputerIdentity {
 private final AtomicFile file;
 ComputerIdentity(Context context){file=new AtomicFile(new File(context.getNoBackupFilesDir(),"computer-identity.json"));}
 synchronized void save(String address,String pem,String pin) throws Exception {
  byte[] data=new JSONObject().put("version",1).put("address",address).put("certificatePem",pem).put("confirmedSha256",pin).toString().getBytes(StandardCharsets.UTF_8);
  var stream=file.startWrite();
  try{stream.write(data);file.finishWrite(stream);}catch(Exception error){file.failWrite(stream);throw error;}
 }
 synchronized JSONObject read() throws Exception {
  if(!file.getBaseFile().exists())return null;
  byte[] bytes=file.readFully();if(bytes.length>24000)throw new IllegalStateException();
  JSONObject data=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
  if(data.getInt("version")!=1)throw new IllegalStateException();
  return data;
 }
 synchronized void clear(){file.delete();}
}

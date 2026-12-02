package lab.travelagent.mobile;
import androidx.test.platform.app.InstrumentationRegistry;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.json.JSONObject;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class SyncClientTest {
 @Test public void realHttpsPairAndDownload() throws Exception {
  var instrumentation=InstrumentationRegistry.getInstrumentation();
  var context=instrumentation.getTargetContext();
  String raw;
  try(var input=instrumentation.getContext().getAssets().open("synthetic-fixture.json")) {
   var output=new java.io.ByteArrayOutputStream(); byte[] buffer=new byte[4096]; int n;
   while((n=input.read(buffer))!=-1) output.write(buffer,0,n);
   raw=new String(output.toByteArray(),java.nio.charset.StandardCharsets.UTF_8);
  }
  var fixture=new JSONObject(raw);
  var client=new SyncClient(context,fixture.getString("address"),fixture.getString("pem"),fixture.getString("pin"));
  client.disconnect();
  try {
   try {client.sample(); fail("Unpaired download accepted");} catch(IllegalStateException expected) {}
   client.pair(fixture.getString("secret"));
   var identityStore=new ComputerIdentity(context);
   identityStore.save(fixture.getString("address"),fixture.getString("pem"),fixture.getString("pin"));
   var restored=new ComputerIdentity(context).read();
   var restoredClient=new SyncClient(context,restored.getString("address"),restored.getString("certificatePem"),restored.getString("confirmedSha256"));
   assertTrue(restoredClient.hasCredential());
   assertEquals("合成旅行样例",restoredClient.sample().getString("title"));
   assertEquals("合成旅行样例",client.sample().getString("title"));
      var plan=client.download();
   var updated=client.upload(plan.getString("revision"),"emulator_request_0001","10:00","手机合成修改");
   assertEquals("10:00",updated.getJSONObject("fields").getString("time"));
   assertEquals(updated.toString(),client.upload(plan.getString("revision"),"emulator_request_0001","10:00","手机合成修改").toString());
   try {client.upload(plan.getString("revision"),"emulator_request_0002","11:00","冲突合成修改");fail("Conflict overwritten");}
   catch(IllegalStateException expected) {}
   assertEquals("10:00",client.download().getJSONObject("fields").getString("time"));
   var rebuilt=new SyncClient(context,fixture.getString("address"),fixture.getString("pem"),fixture.getString("pin"));
   assertEquals("合成旅行样例",rebuilt.sample().getString("title"));
   try {new SyncClient(context,fixture.getString("address"),fixture.getString("pem"),"00".repeat(32)); fail("Wrong pin accepted");}
   catch(SecurityException expected) {}
  } finally {client.disconnect();new ComputerIdentity(context).clear();}
 }
}

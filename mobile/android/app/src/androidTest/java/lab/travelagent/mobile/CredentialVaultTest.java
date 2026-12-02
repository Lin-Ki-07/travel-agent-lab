package lab.travelagent.mobile;

import androidx.test.platform.app.InstrumentationRegistry;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class CredentialVaultTest {
    @Test public void encryptedPersistenceAndIdentityBinding() throws Exception {
        var context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        var vault = new CredentialVault(context);
        // Synthetic token only; no production credentials or pairing state.
        String token = "a".repeat(43);
        String identity = "https://127.0.0.1:8443|synthetic-test";
        vault.clear();
        try {
            vault.save(token, identity);
            assertEquals(token, new CredentialVault(context).read(identity));
            byte[] bytes = java.nio.file.Files.readAllBytes(new java.io.File(context.getNoBackupFilesDir(), "sync-device.bin").toPath());
            assertFalse(new String(bytes, java.nio.charset.StandardCharsets.ISO_8859_1).contains(token));
            try { vault.read(identity + "changed"); fail("Identity change accepted"); }
            catch (javax.crypto.AEADBadTagException expected) {}
            vault.clear();
            assertNull(vault.read(identity));
        } finally { vault.clear(); }
    }
}

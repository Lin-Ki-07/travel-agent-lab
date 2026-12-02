package lab.travelagent.mobile;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import java.io.File;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import android.util.AtomicFile;

/** Native-only token vault. Never returns token values through a Capacitor method. */
final class CredentialVault {
    private static final String ALIAS = "travel_lab_sync_device_v1";
    private final AtomicFile file;

    CredentialVault(Context context) {
        file = new AtomicFile(new File(context.getNoBackupFilesDir(), "sync-device.bin"));
    }

    private SecretKey key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (!store.containsAlias(ALIAS)) {
            KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
            generator.generateKey();
        }
        return (SecretKey) store.getKey(ALIAS, null);
    }

    synchronized void save(String token, String identity) throws Exception {
        if (token == null || !token.matches("[A-Za-z0-9_-]{43}")) throw new IllegalArgumentException("Invalid token");
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key());
        cipher.updateAAD(identity.getBytes(StandardCharsets.UTF_8));
        byte[] encrypted = cipher.doFinal(token.getBytes(StandardCharsets.UTF_8));
        byte[] iv = cipher.getIV();
        byte[] payload = ByteBuffer.allocate(1 + iv.length + encrypted.length)
                .put((byte) iv.length).put(iv).put(encrypted).array();
        java.io.FileOutputStream stream = file.startWrite();
        try { stream.write(payload); file.finishWrite(stream); }
        catch (Exception error) { file.failWrite(stream); throw error; }
    }

    synchronized String read(String identity) throws Exception {
        if (!file.getBaseFile().exists()) return null;
        byte[] payload = file.readFully();
        if (payload.length < 30 || payload.length > 512 || payload[0] != 12) throw new IllegalStateException("Invalid credential storage");
        ByteBuffer buffer = ByteBuffer.wrap(payload);
        int length = buffer.get();
        byte[] iv = new byte[length]; buffer.get(iv);
        byte[] encrypted = new byte[buffer.remaining()]; buffer.get(encrypted);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, iv));
        cipher.updateAAD(identity.getBytes(StandardCharsets.UTF_8));
        String token = new String(cipher.doFinal(encrypted), StandardCharsets.UTF_8);
        if (!token.matches("[A-Za-z0-9_-]{43}")) throw new IllegalStateException("Invalid credential storage");
        return token;
    }

    synchronized void clear() { file.delete(); }
}

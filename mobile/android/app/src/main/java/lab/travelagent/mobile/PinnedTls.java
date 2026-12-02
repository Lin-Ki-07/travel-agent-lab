package lab.travelagent.mobile;

import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.SSLSocketFactory;

/** Connection-local trust. Hostname verification must remain enabled on HTTPS connections. */
final class PinnedTls {
    private PinnedTls() {}

    static SSLSocketFactory create(String certificatePem, String confirmedSha256) throws Exception {
        if (certificatePem == null || certificatePem.length() > 16384
                || confirmedSha256 == null || !confirmedSha256.matches("[0-9a-fA-F]{64}")) {
            throw new IllegalArgumentException("Invalid certificate confirmation");
        }
        CertificateFactory parser = CertificateFactory.getInstance("X.509");
        X509Certificate certificate;
        try (ByteArrayInputStream input = new ByteArrayInputStream(certificatePem.getBytes(StandardCharsets.US_ASCII))) {
            var certificates = parser.generateCertificates(input);
            if (certificates.size() != 1) throw new IllegalArgumentException("One certificate required");
            certificate = (X509Certificate) certificates.iterator().next();
        }
        certificate.checkValidity();
        certificate.verify(certificate.getPublicKey());
        byte[] actual = MessageDigest.getInstance("SHA-256").digest(certificate.getEncoded());
        byte[] expected = new byte[32];
        for (int i = 0; i < 32; i++) expected[i] = (byte) Integer.parseInt(confirmedSha256.substring(i * 2, i * 2 + 2), 16);
        if (!MessageDigest.isEqual(actual, expected)) throw new SecurityException("Certificate confirmation mismatch");
        KeyStore trust = KeyStore.getInstance(KeyStore.getDefaultType());
        trust.load(null, null);
        trust.setCertificateEntry("confirmed-computer", certificate);
        TrustManagerFactory managers = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        managers.init(trust);
        SSLContext context = SSLContext.getInstance("TLS");
        context.init(null, managers.getTrustManagers(), null);
        return context.getSocketFactory();
    }
}

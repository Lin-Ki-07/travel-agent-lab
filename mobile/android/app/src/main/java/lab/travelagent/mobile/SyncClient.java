package lab.travelagent.mobile;

import android.content.Context;
import org.json.JSONObject;
import java.net.URI;
import java.net.InetAddress;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLSocketFactory;

/** Fixed-path native client. Tokens never leave native code. */
final class SyncClient {
    private final URI origin;
    private final SSLSocketFactory tls;
    private final CredentialVault vault;
    private final String identity;

    SyncClient(Context context, String address, String certificatePem, String confirmedSha256) throws Exception {
        origin = new URI(address);
        String host = origin.getHost();
        if (!"https".equals(origin.getScheme()) || host == null || !host.matches("[0-9.]+")
                || origin.getUserInfo() != null || origin.getQuery() != null || origin.getFragment() != null
                || !(origin.getPath().isEmpty() || origin.getPath().equals("/"))
                || origin.getPort() < 1 || origin.getPort() > 65535) {
            throw new IllegalArgumentException("Invalid computer endpoint");
        }
        // Strict numeric IPv4 avoids DNS rebinding and ambiguous host names.
        String[] parts = host.split("\\.", -1);
        if (parts.length != 4) throw new IllegalArgumentException("IPv4 required");
        for (String part : parts) {
            if (!part.matches("0|[1-9][0-9]{0,2}") || Integer.parseInt(part) > 255)
                throw new IllegalArgumentException("Invalid IPv4");
        }
        InetAddress ip = InetAddress.getByName(host);
        if (!(ip.isSiteLocalAddress() || ip.isLoopbackAddress()))
            throw new IllegalArgumentException("Local endpoint required");
        tls = PinnedTls.create(certificatePem, confirmedSha256);
        identity = origin.getScheme() + "://" + host + ":" + origin.getPort() + "|" + confirmedSha256.toLowerCase(java.util.Locale.ROOT);
        vault = new CredentialVault(context);
    }

    synchronized void pair(String secret) throws Exception {
        if (secret == null || !secret.matches("[A-Za-z0-9_-]{43}"))
            throw new IllegalArgumentException("Invalid pairing secret");
        JSONObject body = new JSONObject().put("protocol_version", 1).put("secret", secret);
        JSONObject response = request("/pair", body, null, "POST");
        if (response.getInt("protocol_version") != 1) throw new IllegalStateException("Unsupported protocol");
        vault.save(response.getString("device_token"), identity);
    }

    synchronized JSONObject sample() throws Exception {
        String token = vault.read(identity);
        if (token == null) throw new IllegalStateException("Pairing required");
        JSONObject response = request("/sample", null, token, "GET");
        if (response.getInt("protocol_version") != 1) throw new IllegalStateException("Unsupported protocol");
        JSONObject sample = response.getJSONObject("sample");
        // Return only approved synthetic fields, never arbitrary response/token data.
        return new JSONObject().put("title", sample.getString("title"))
                .put("description", sample.getString("description"));
    }

    synchronized JSONObject collection() throws Exception {
        String token = vault.read(identity);
        if (token == null) throw new IllegalStateException("Pairing required");
        JSONObject result = request("/sync/collection", null, token, "GET");
        if (result.getInt("protocol_version") != 1 || result.getInt("collection_version") != 1
                || result.getJSONArray("plans").length() > 20) throw new IllegalStateException("Unsupported collection");
        return result;
    }

    synchronized JSONObject selected() throws Exception {
        String token = vault.read(identity);
        if (token == null) throw new IllegalStateException("Pairing required");
        JSONObject result = request("/sync/selected", null, token, "GET");
        if (result.getInt("protocol_version") != 1 || result.getInt("schema_version") != 1
                || !result.getBoolean("read_only") || !result.getString("revision").matches("[0-9a-f]{64}"))
            throw new IllegalStateException("Unsupported snapshot");
        result.getJSONObject("itinerary").getJSONArray("daily_plans");
        return result;
    }

    synchronized JSONObject download() throws Exception {
        String token = vault.read(identity);
        if (token == null) throw new IllegalStateException("Pairing required");
        return checkedPlan(request("/sync/sample", null, token, "GET"));
    }

    synchronized JSONObject upload(String base, String requestId, String time, String description) throws Exception {
        String token = vault.read(identity);
        if (token == null) throw new IllegalStateException("Pairing required");
        JSONObject body = new JSONObject().put("protocol_version", 1).put("base_revision", base)
            .put("request_id", requestId).put("fields", new JSONObject().put("time", time).put("description", description));
        return checkedPlan(request("/sync/sample", body, token, "PUT"));
    }

    private JSONObject checkedPlan(JSONObject response) throws Exception {
        if (response.getInt("protocol_version") != 1 || !response.getString("plan_id").equals("sample")
                || !response.getString("revision").matches("[0-9a-f]{64}"))
            throw new IllegalStateException("Unsupported plan response");
        JSONObject fields = response.getJSONObject("fields");
        String time = fields.getString("time"), description = fields.getString("description");
        if (!time.matches("(?:[01][0-9]|2[0-3]):[0-5][0-9]") || description.isEmpty() || description.length() > 1000)
            throw new IllegalStateException("Invalid synthetic fields");
        return new JSONObject().put("protocol_version", 1).put("plan_id", "sample")
            .put("revision", response.getString("revision"))
            .put("fields", new JSONObject().put("time", time).put("description", description));
    }

    synchronized boolean hasCredential() throws Exception { return vault.read(identity) != null; }

    synchronized void disconnect() { vault.clear(); }

    private JSONObject request(String path, JSONObject body, String token, String method) throws Exception {
        HttpsURLConnection connection = (HttpsURLConnection) origin.resolve(path).toURL().openConnection();
        try {
            connection.setSSLSocketFactory(tls);
            // Keep the platform default hostname verifier; never replace it.
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(10000);
            connection.setReadTimeout(10000);
            connection.setUseCaches(false);
            connection.setRequestProperty("Accept", "application/json");
            if (token != null) connection.setRequestProperty("Authorization", "Bearer " + token);
            if (body != null) {
                connection.setRequestMethod(method);
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json");
                byte[] payload = body.toString().getBytes(StandardCharsets.UTF_8);
                connection.setFixedLengthStreamingMode(payload.length);
                try (var output = connection.getOutputStream()) { output.write(payload); }
            }
            int status = connection.getResponseCode();
            if (status != 200) throw new IllegalStateException(status == 401 ? "Pairing rejected or revoked" : "Computer request rejected");
            String contentType = connection.getContentType();
            if (contentType == null || !contentType.split(";", 2)[0].trim().equalsIgnoreCase("application/json"))
                throw new IllegalStateException("Invalid response format");
            try (InputStream input = connection.getInputStream(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[4096];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    int limit = path.equals("/sync/collection") ? 8388608 : path.equals("/sync/selected") ? 2097152 : 65536;
                    if (output.size() + count > limit) throw new IllegalStateException("Response too large");
                    output.write(buffer, 0, count);
                }
                return new JSONObject(new String(output.toByteArray(), StandardCharsets.UTF_8));
            }
        } finally { connection.disconnect(); }
    }
}

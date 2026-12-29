package io.github.teprice92.pixelportal;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Finds the Pi: asks every address on the home network whether it's Pixel Portal. Never call on the main thread. */
final class Finder {
    static final int PORT = 8080;
    private static final int MOST = 1022;       // addresses to try on a bigger network

    private Finder() {}

    /** The home network: Wi-Fi if there is any, also when it has no internet and the phone prefers mobile data. */
    static Network home(Context context) {
        ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
        for (Network n : cm.getAllNetworks()) {
            NetworkCapabilities c = cm.getNetworkCapabilities(n);
            if (c != null && !c.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                    && (c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || c.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))) {
                return n;
            }
        }
        return null;
    }

    /** Is Pixel Portal at this address, e.g. "http://192.168.1.50:8080"? */
    static boolean isPortal(String base) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(base + "/api/state").openConnection();
            c.setConnectTimeout(2500);
            c.setReadTimeout(4000);
            c.setInstanceFollowRedirects(false);
            if (c.getResponseCode() != 200) return false;
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] part = new byte[8192];
                for (int n; out.size() < 500_000 && (n = in.read(part)) > 0; ) out.write(part, 0, n);
            }
            String text = out.toString("UTF-8");
            return text.contains("\"type\":\"state\"") && text.contains("\"ports\"") && text.contains("\"switch\"");
        } catch (IOException | RuntimeException e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    /** Pixel Portal's address, or null. Takes a few seconds. */
    static String search(Context context) {
        Network net = home(context);
        List<String> hosts = net == null ? new ArrayList<>() : neighbors(context, net);
        AtomicReference<String> found = new AtomicReference<>();
        // the second time slower, for a Pi with weak Wi-Fi
        for (int wait : new int[]{500, 1500}) {
            ExecutorService pool = Executors.newFixedThreadPool(64);
            for (String host : hosts) {
                pool.execute(() -> {
                    if (found.get() != null) return;
                    try (Socket s = net.getSocketFactory().createSocket()) {
                        s.connect(new InetSocketAddress(host, PORT), wait);
                    } catch (IOException | RuntimeException e) {
                        return;
                    }
                    String base = "http://" + host + ":" + PORT;
                    if (isPortal(base)) found.compareAndSet(null, base);
                });
            }
            pool.shutdown();
            try {
                while (found.get() == null && !pool.awaitTermination(100, TimeUnit.MILLISECONDS)) { /* waiting */ }
            } catch (InterruptedException e) {
                pool.shutdownNow();
                return null;
            }
            pool.shutdownNow();
            if (found.get() != null) return found.get();
        }
        return null;
    }

    private static List<String> neighbors(Context context, Network net) {
        List<String> hosts = new ArrayList<>();
        LinkProperties lp = context.getSystemService(ConnectivityManager.class).getLinkProperties(net);
        if (lp == null) return hosts;
        for (LinkAddress a : lp.getLinkAddresses()) {
            if (!(a.getAddress() instanceof Inet4Address) || a.getAddress().isLinkLocalAddress()) continue;
            hosts.addAll(around(a.getAddress().getAddress(), a.getPrefixLength()));
        }
        return hosts;
    }

    /** Every other address on the network of `ip`; just the nearest 254 if it's a huge one. */
    static List<String> around(byte[] ip, int prefix) {
        long me = 0;
        for (byte b : ip) me = me << 8 | (b & 0xff);
        int bits = 32 - prefix;
        if (bits > 16 || (1L << bits) - 2 > MOST) bits = 8;
        long first = me >> bits << bits;
        List<String> out = new ArrayList<>();
        for (long i = 1; i < (1L << bits) - 1; i++) {
            long h = first + i;
            if (h != me) out.add((h >> 24 & 255) + "." + (h >> 16 & 255) + "." + (h >> 8 & 255) + "." + (h & 255));
        }
        return out;
    }

    /** "192.168.1.50", "pixelportal.local" or a full address, as typed -> "http://192.168.1.50:8080"; null if it can't be one. */
    static String tidy(String typed) {
        String t = typed.trim().replaceFirst("(?i)^https?://", "").replaceFirst("[/#?].*$", "");
        if (!t.matches("[A-Za-z0-9.-]+(:\\d{1,5})?")) return null;
        return "http://" + (t.contains(":") ? t : t + ":" + PORT);
    }
}

package io.github.teprice92.pixelportal;

import static org.junit.Assert.*;

import org.junit.Test;

import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.List;

public class FinderTest {
    private static byte[] ip(int... p) { return new byte[]{(byte) p[0], (byte) p[1], (byte) p[2], (byte) p[3]}; }

    @Test
    public void addressesAround() {
        List<String> home = Finder.around(ip(192, 168, 1, 77), 24);
        assertEquals(253, home.size());
        assertTrue(home.contains("192.168.1.1") && home.contains("192.168.1.254") && !home.contains("192.168.1.77"));
        assertEquals(1021, Finder.around(ip(10, 0, 7, 9), 22).size());
        assertTrue(Finder.around(ip(10, 0, 7, 9), 22).contains("10.0.4.1"));
        List<String> huge = Finder.around(ip(10, 200, 3, 4), 8);
        assertTrue(huge.size() == 253 && huge.contains("10.200.3.1"));
        assertEquals(0, Finder.around(ip(10, 0, 0, 1), 32).size());
    }

    @Test
    public void typedAddresses() {
        assertEquals("http://192.168.1.50:8080", Finder.tidy(" 192.168.1.50 "));
        assertEquals("http://192.168.1.50:8080", Finder.tidy("http://192.168.1.50:8080/#get-app"));
        assertEquals("http://pixelportal.local:81", Finder.tidy("pixelportal.local:81"));
        assertNull(Finder.tidy("what is it"));
        assertNull(Finder.tidy(""));
    }

    @Test
    public void onlyPixelPortalCounts() throws Exception {
        String[] body = {"{\"type\":\"state\",\"active\":1,\"ports\":[],\"switch\":{}}"};
        ServerSocket server = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"));
        Thread t = new Thread(() -> {
            while (true) {
                try (Socket c = server.accept()) {
                    byte[] ask = new byte[4096];
                    if (c.getInputStream().read(ask) < 0) continue;
                    c.getOutputStream().write(("HTTP/1.1 200 OK\r\nContent-Length: " + body[0].length()
                            + "\r\nConnection: close\r\n\r\n" + body[0]).getBytes());
                } catch (java.io.IOException e) {
                    return;
                }
            }
        });
        t.setDaemon(true);
        t.start();
        String base = "http://127.0.0.1:" + server.getLocalPort();
        assertTrue(Finder.isPortal(base));
        body[0] = "<html>a printer</html>";
        assertFalse(Finder.isPortal(base));
        server.close();
        assertFalse(Finder.isPortal(base));
    }
}

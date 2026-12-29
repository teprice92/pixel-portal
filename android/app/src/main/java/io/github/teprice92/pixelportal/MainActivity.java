package io.github.teprice92.pixelportal;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Pixel Portal's own page, full screen, plus finding the Pi on the home network. */
public class MainActivity extends Activity {
    private static final int PICK_FILE = 1, SAVE_FILE = 2;

    private WebView web;
    private LinearLayout finder;
    private TextView message;
    private ProgressBar busy;
    private Button again, type;

    private SharedPreferences prefs;
    private String base;                    // e.g. http://192.168.1.50:8080
    private int job;                        // only the newest search may change the screen
    private boolean searching, visible;
    private ValueCallback<Uri[]> picking;
    private String saving;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("portal", MODE_PRIVATE);
        base = prefs.getString("base", null);
        FrameLayout root = new FrameLayout(this);
        web = makeWeb();
        root.addView(web);
        finder = makeFinder();
        root.addView(finder);
        setContentView(root);
        connect();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        if (visible || searching || base == null) { visible = true; return; }
        visible = true;
        // Back after a while: still there? The Pi may have a new address since.
        int mine = job;
        String was = base;
        new Thread(() -> {
            useHomeNetwork();
            boolean there = Finder.isPortal(was) || Finder.isPortal(was);
            runOnUiThread(() -> {
                if (mine != job || !visible) return;
                if (!there) connect();
                else if (finder.getVisibility() == View.VISIBLE) open(was);
            });
        }).start();
    }

    @Override
    protected void onPause() {
        visible = false;
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        job++;
        web.destroy();
        super.onDestroy();
    }

    // ---- finding the Pi ---------------------------------------------------
    private void useHomeNetwork() {
        // Without this, a phone on Wi-Fi without internet would look for the Pi over mobile data.
        Network home = Finder.home(this);
        getSystemService(ConnectivityManager.class).bindProcessToNetwork(home);
    }

    private void connect() {
        int mine = ++job;
        String last = base;
        searching = true;
        say("Looking for Pixel Portal…", true);
        new Thread(() -> {
            useHomeNetwork();
            boolean network = Finder.home(this) != null;
            String found = last != null && Finder.isPortal(last) ? last : Finder.search(this);
            runOnUiThread(() -> {
                if (mine != job) return;
                searching = false;
                if (found != null) { open(found); return; }
                keepTrying(mine);
                say(network ? "Couldn't find Pixel Portal.\n\nCheck that the Pi is on, and that this phone is on the same Wi-Fi."
                        : "This phone isn't on Wi-Fi.\n\nJoin your home Wi-Fi, then search again.", false);
            });
        }).start();
    }

    /** While the search screen says it isn't there: maybe the Pi is just restarting after an update. */
    private void keepTrying(int mine) {
        if (base == null) return;
        String last = base;
        finder.postDelayed(() -> {
            if (mine != job) return;
            if (!visible) { keepTrying(mine); return; }
            new Thread(() -> {
                useHomeNetwork();
                boolean there = Finder.isPortal(last);
                runOnUiThread(() -> {
                    if (mine != job) return;
                    if (there) open(last); else keepTrying(mine);
                });
            }).start();
        }, 5000);
    }

    private void open(String where) {
        job++;
        base = where;
        prefs.edit().putString("base", where).apply();
        web.loadUrl(where + "/");
    }

    private void askAddress() {
        EditText box = new EditText(this);
        box.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        box.setSingleLine();
        box.setHint("192.168.1.50");
        FrameLayout pad = new FrameLayout(this);
        pad.setPadding(dp(20), dp(8), dp(20), 0);
        pad.addView(box);
        new AlertDialog.Builder(this).setTitle("Pixel Portal's address")
                .setMessage("It's on the Pi's screen, under Settings → System → Open from your phone.")
                .setView(pad).setNegativeButton("Cancel", null)
                .setPositiveButton("Connect", (d, w) -> {
                    String to = Finder.tidy(box.getText().toString());
                    if (to == null) { toast("That isn't an address like 192.168.1.50."); return; }
                    int mine = ++job;
                    searching = true;
                    say("Connecting…", true);
                    new Thread(() -> {
                        useHomeNetwork();
                        boolean there = Finder.isPortal(to);
                        runOnUiThread(() -> {
                            if (mine != job) return;
                            searching = false;
                            if (there) open(to); else say("Pixel Portal doesn't answer at " + to.substring(7) + ".", false);
                        });
                    }).start();
                }).show();
    }

    // ---- the page -----------------------------------------------------------
    private WebView makeWeb() {
        WebView v = new WebView(this);
        v.setBackgroundColor(getColor(R.color.night));
        v.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = v.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setTextZoom(100);
        s.setUserAgentString(s.getUserAgentString() + " PixelPortalApp/" + BuildConfig.VERSION_NAME);
        v.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri to = request.getUrl();
                if (ours(to)) return false;
                if ("http".equals(to.getScheme()) || "https".equals(to.getScheme())) {      // e.g. the Games button
                    try { startActivity(new Intent(Intent.ACTION_VIEW, to)); }
                    catch (ActivityNotFoundException e) { toast("No browser to open that with."); }
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (!request.isForMainFrame()) return;
                view.loadUrl("about:blank");
                connect();
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                if (ours(Uri.parse(url)) && !searching) { finder.setVisibility(View.GONE); view.clearHistory(); }
            }

            @Override
            public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                recreate();         // Android stopped the page to save memory: start it again instead of closing
                return true;
            }
        });
        v.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> done, FileChooserParams params) {
                if (picking != null) picking.onReceiveValue(null);
                picking = done;
                String[] accept = params.getAcceptTypes();
                boolean picture = accept.length > 0 && accept[0].startsWith("image/");
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType(picture ? "image/*" : "*/*");
                return start(pick, PICK_FILE);
            }
        });
        v.setDownloadListener((url, agent, disposition, mime, length) -> {      // the settings backup
            if (!ours(Uri.parse(url))) return;
            saving = url;
            start(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(mime == null || mime.isEmpty() ? "application/octet-stream" : mime)
                    .putExtra(Intent.EXTRA_TITLE, URLUtil.guessFileName(url, disposition, mime)), SAVE_FILE);
        });
        return v;
    }

    private boolean ours(Uri to) {
        return base != null && Uri.parse(base).getEncodedAuthority().equals(to.getEncodedAuthority()) && "http".equals(to.getScheme());
    }

    private boolean start(Intent what, int code) {
        try {
            startActivityForResult(what, code);
            return true;
        } catch (ActivityNotFoundException e) {
            picking = null;
            toast("This phone has no app for picking files.");
            return false;
        }
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        Uri file = result == RESULT_OK && data != null ? data.getData() : null;
        if (code == PICK_FILE && picking != null) {
            picking.onReceiveValue(file == null ? null : new Uri[]{file});
            picking = null;
        } else if (code == SAVE_FILE && file != null && saving != null) {
            String from = saving;
            new Thread(() -> {
                boolean ok = download(from, file);
                runOnUiThread(() -> toast(ok ? "Saved" : "Couldn't save the file. Try again."));
            }).start();
        }
    }

    private boolean download(String from, Uri to) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(from).openConnection();
            c.setConnectTimeout(5000);
            c.setReadTimeout(20000);
            try {
                if (c.getResponseCode() != 200) return false;
                try (InputStream in = c.getInputStream(); OutputStream out = getContentResolver().openOutputStream(to)) {
                    if (out == null) return false;
                    byte[] part = new byte[8192];
                    for (int n; (n = in.read(part)) > 0; ) out.write(part, 0, n);
                }
                return true;
            } finally {
                c.disconnect();
            }
        } catch (IOException | RuntimeException e) {
            return false;
        }
    }

    /** Back closes what's open on the page first (web/js/app.js, ppBack), then puts the app away. */
    @Override
    public void onBackPressed() {
        if (finder.getVisibility() == View.VISIBLE) { moveTaskToBack(true); return; }
        web.evaluateJavascript("!!(window.ppBack && window.ppBack())", used -> {
            if (!"true".equals(used)) moveTaskToBack(true);
        });
    }

    // ---- the search screen --------------------------------------------------
    private LinearLayout makeFinder() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(dp(28), dp(28), dp(28), dp(28));
        box.setBackgroundColor(getColor(R.color.night));
        box.setClickable(true);         // nothing reaches the page behind it
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.logo);
        box.addView(logo, new LinearLayout.LayoutParams(dp(120), dp(128)));
        message = new TextView(this);
        message.setTextSize(18);
        message.setTextColor(0xffffffff);
        message.setGravity(Gravity.CENTER);
        message.setPadding(0, dp(28), 0, dp(20));
        box.addView(message);
        busy = new ProgressBar(this);
        box.addView(busy, new LinearLayout.LayoutParams(dp(48), dp(48)));
        again = button("Search again", v -> connect());
        type = button("Type the address", v -> askAddress());
        box.addView(again, new LinearLayout.LayoutParams(dp(240), dp(60)));
        box.addView(type, new LinearLayout.LayoutParams(dp(240), dp(60)));
        return box;
    }

    private Button button(String text, View.OnClickListener tap) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(17);
        b.setOnClickListener(tap);
        return b;
    }

    private void say(String text, boolean working) {
        message.setText(text);
        busy.setVisibility(working ? View.VISIBLE : View.GONE);
        again.setVisibility(working ? View.GONE : View.VISIBLE);
        type.setVisibility(working ? View.GONE : View.VISIBLE);
        finder.setVisibility(View.VISIBLE);
    }

    private void toast(String text) { Toast.makeText(this, text, Toast.LENGTH_LONG).show(); }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }
}

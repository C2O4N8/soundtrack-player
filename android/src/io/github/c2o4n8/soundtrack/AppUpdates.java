package io.github.c2o4n8.soundtrack;

import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.Settings;
import android.widget.Switch;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Locale;
import javax.net.ssl.HttpsURLConnection;

final class AppUpdates {
    private static final String REPO="C2O4N8/soundtrack-player", APK="Soundtrack-Android.apk";
    private static volatile boolean checking;
    private final MainActivity host;
    private final Sheets sheets;
    private final Skin s;
    private final Library lib;
    private final DownloadManager dm;

    AppUpdates(MainActivity host, Sheets sheets, Skin skin, Library lib) {
        this.host=host; this.sheets=sheets; this.s=skin; this.lib=lib;
        dm=(DownloadManager)host.getSystemService(Context.DOWNLOAD_SERVICE);
    }

    private void option(Sheets.Sheet sheet,String label,String key,boolean def) {
        Switch control=new Switch(host);
        control.setText(label);
        control.setTextColor(s.text);
        control.setTextSize(14);
        control.setMinHeight(s.dp(54));
        control.setChecked(lib.prefs.getBoolean(key,def));
        control.setOnCheckedChangeListener((v,checked) -> lib.prefs.edit().putBoolean(key,checked).apply());
        sheet.content.addView(control,-1,-2);
    }

    void settings() {
        Sheets.Sheet sheet=sheets.new Sheet("声轨 v0.2.0",true);
        sheet.note("通过 GitHub Releases 获取新版 APK。安装需系统确认。桌面端的 musicdl 解析组件单独更新。");
        option(sheet,"启动时自动检查并下载新版","auto",true);
        option(sheet,"使用 gh-proxy.com 加速下载","proxy",false);
        sheet.item(R.drawable.ic_import_file,"检查声轨更新",s.accent,() -> check(true));
        sheet.show();
    }

    void auto() {
        if (lib.prefs.getBoolean("auto",true) &&
                System.currentTimeMillis()-lib.prefs.getLong("lastCheck",0)>6*3600000L) check(false);
    }

    private int[] parts(String v) {
        if (!v.matches("v?[0-9]{1,6}[.][0-9]{1,6}[.][0-9]{1,6}")) throw new IllegalArgumentException();
        String[] p=v.replace("v","").split("[.]");
        return new int[]{Integer.parseInt(p[0]),Integer.parseInt(p[1]),Integer.parseInt(p[2])};
    }

    private boolean newer(String tag) throws Exception {
        int[] latest=parts(tag), current=parts(host.getPackageManager().getPackageInfo(host.getPackageName(),0).versionName);
        for(int i=0;i<3;i++) if (latest[i]!=current[i]) return latest[i]>current[i];
        return false;
    }

    private void info(String text) { lib.main.post(() -> lib.toast(text)); }

    private void check(boolean manual) {
        if (checking) { if(manual) info("正在检查更新"); return; }
        checking=true;
        if(manual) info("正在检查声轨更新…");
        new Thread(() -> {
            try {
                HttpsURLConnection con=(HttpsURLConnection)new URL("https://api.github.com/repos/"+REPO+"/releases/latest").openConnection();
                con.setConnectTimeout(6000);
                con.setReadTimeout(10000);
                con.setRequestProperty("User-Agent","Soundtrack-Android");
                StringBuilder json=new StringBuilder();
                try (BufferedReader reader=new BufferedReader(new InputStreamReader(con.getInputStream(),"UTF-8"))) {
                    String line;
                    while ((line=reader.readLine())!=null) json.append(line);
                } finally { con.disconnect(); }
                JSONObject release=new JSONObject(json.toString());
                String tag=release.getString("tag_name");
                if (!newer(tag)) {
                    lib.prefs.edit().putLong("lastCheck",System.currentTimeMillis()).apply();
                    if (manual) info("声轨已是最新版本");
                    return;
                }
                String digest="";
                JSONArray assets=release.getJSONArray("assets");
                for(int i=0;i<assets.length();i++) {
                    JSONObject a=assets.getJSONObject(i);
                    if (APK.equals(a.getString("name"))) digest=a.optString("digest");
                }
                if (!digest.matches("sha256:[a-f0-9]{64}")) throw new IOException();
                long id=lib.prefs.getLong("apkId",-1);
                if (!tag.equals(lib.prefs.getString("apkTag","")) || dm.getUriForDownloadedFile(id)==null) {
                    String url="https://github.com/"+REPO+"/releases/download/"+tag+"/"+APK;
                    if (lib.prefs.getBoolean("proxy",false)) url="https://gh-proxy.com/"+url;
                    DownloadManager.Request req=new DownloadManager.Request(Uri.parse(url));
                    req.setTitle("声轨 "+tag);
                    req.setMimeType("application/vnd.android.package-archive");
                    id=dm.enqueue(req);
                    lib.prefs.edit().putLong("apkId",id).putString("apkTag",tag).apply();
                    for (int i=0;i<120;i++) {
                        Thread.sleep(1000);
                        try (Cursor c=dm.query(new DownloadManager.Query().setFilterById(id))) {
                            if (!c.moveToFirst()) throw new IOException();
                            int state=c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
                            if (state==DownloadManager.STATUS_SUCCESSFUL) break;
                            if (state==DownloadManager.STATUS_FAILED) throw new IOException();
                        }
                    }
                }
                Uri apk=dm.getUriForDownloadedFile(id);
                if (apk==null) throw new IOException();
                MessageDigest md=MessageDigest.getInstance("SHA-256");
                try (InputStream input=host.getContentResolver().openInputStream(apk)) {
                    byte[] bytes=new byte[32768];
                    int n;
                    while ((n=input.read(bytes))>0) md.update(bytes,0,n);
                }
                StringBuilder hex=new StringBuilder("sha256:");
                for (byte b:md.digest()) hex.append(String.format(Locale.ROOT,"%02x",b & 255));
                if (!digest.equals(hex.toString())) { dm.remove(id); throw new IOException(); }
                lib.main.post(() -> {
                    if (host.isFinishing() || host.isDestroyed() || !host.hasWindowFocus()) return;
                    Sheets.Sheet sheet=sheets.new Sheet("更新声轨 "+tag,true);
                    sheet.note("安装包已校验。覆盖安装将保留曲库和歌单。");
                    sheet.item(R.drawable.ic_import_file,"安装新版",s.accent,() -> install(apk));
                    sheet.show();
                });
            } catch (Exception ex) { if(manual) info("暂时无法获取或校验更新"); }
            finally { checking=false; }
        },"release-check").start();
    }

    private void install(Uri uri) {
        try {
            if (!host.getPackageManager().canRequestPackageInstalls()) {
                info("授权后请返回设置再次检查更新");
                host.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+host.getPackageName())));
            } else host.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        } catch (RuntimeException e) { info("无法打开系统安装器"); }
    }
}

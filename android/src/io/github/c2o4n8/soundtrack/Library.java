package io.github.c2o4n8.soundtrack;

import android.app.Application;
import android.content.ContentResolver;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.media.MediaMetadataRetriever;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.provider.OpenableColumns;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Linked documents, the user's offline copies and stable IDs of online entries. */
public final class Library extends Application {
    static final class Track {
        final String id, title, artist, grant;
        final long duration;
        final Online.Origin remote;
        String offline = "";

        Track(String id, String title, String artist, long duration, String grant) {
            this(id,title,artist,duration,grant,null);
        }

        Track(String id, String title, String artist, long duration, String grant, Online.Origin remote) {
            this.id = id;
            this.title = title;
            this.artist = artist;
            this.duration = duration;
            this.grant = grant;
            this.remote = remote;
        }

        boolean local() { return remote==null || !offline.isEmpty(); }

        String subtitle() {
            String tag=remote==null?"":(local()?"已下载":remote.label())+"  ·  ";
            return tag + artist + (duration > 0 ? "  ·  " + time(duration) : "");
        }
    }

    static final class Playlist {
        final String id;
        String name;
        final ArrayList<String> ids = new ArrayList<>();

        Playlist(String id, String name) {
            this.id = id;
            this.name = name;
        }
    }

    final LinkedHashMap<String, Track> tracks = new LinkedHashMap<>();
    final ArrayList<Playlist> lists = new ArrayList<>();
    final ArrayList<Playlist> folders = new ArrayList<>();
    final ArrayList<String> recent = new ArrayList<>();
    final Downloads downloads = new Downloads(this);
    final ExecutorService resolve = Executors.newFixedThreadPool(2);
    final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    SharedPreferences prefs;
    Search search;
    Runnable listener;
    boolean importing;

    @Override public void onCreate() {
        super.onCreate();
        downloads.cleanPartial();
        prefs = getSharedPreferences("player", MODE_PRIVATE);
        search=new Search(this);
        try {
            JSONObject root = new JSONObject(prefs.getString("library", "{}"));
            JSONArray files = root.optJSONArray("tracks");
            for (int i = 0; files != null && i < files.length(); i++) {
                JSONObject obj = files.getJSONObject(i);
                String id = obj.getString("uri");
                Online.Origin remote=obj.has("origin") ? new Online.Origin(obj.getJSONObject("origin")) : null;
                Track t=new Track(id, obj.getString("title"), obj.getString("artist"),
                        obj.optLong("duration"), obj.optString("grant", id),remote);
                String file=obj.optString("offline");
                if (remote!=null && file.matches("[a-f0-9-]{36}[.][a-z0-9]{2,5}") && getFileStreamPath(file).isFile()) t.offline=file;
                tracks.put(id,t);
            }
            JSONArray history=root.optJSONArray("recent");
            for (int i=0;history!=null && i<history.length();i++)
                if (tracks.containsKey(history.optString(i))) recent.add(history.optString(i));
            JSONArray all = root.optJSONArray("lists");
            for (int i = 0; all != null && i < all.length(); i++) {
                JSONObject obj = all.getJSONObject(i);
                Playlist list = new Playlist(obj.getString("id"), obj.getString("name"));
                JSONArray ids = obj.getJSONArray("ids");
                for (int j = 0; j < ids.length(); j++) {
                    String id = ids.getString(j);
                    if (tracks.containsKey(id)) list.ids.add(id);
                }
                (obj.optBoolean("folder") ? folders : lists).add(list);
            }
        } catch (JSONException e) {
            toast("无法完整读取曲库，请重新选择音频");
        }
    }

    void save() {
        try {
            JSONArray files = new JSONArray(), all = new JSONArray();
            Set<String> saved = new HashSet<>(recent);
            for (Playlist list:lists) saved.addAll(list.ids);
            for (Track t : tracks.values()) {
                if (!t.local() && !saved.contains(t.id)) continue;
                JSONObject file=new JSONObject().put("uri", t.id).put("title", t.title)
                        .put("artist", t.artist).put("duration", t.duration).put("grant", t.grant);
                if (t.remote!=null) file.put("origin",t.remote.json()).put("offline",t.offline);
                files.put(file);
            }
            ArrayList<Playlist> groups = new ArrayList<>(lists);
            groups.addAll(folders);
            for (Playlist list : groups) {
                all.put(new JSONObject().put("id", list.id).put("name", list.name)
                        .put("folder", folders.contains(list))
                        .put("ids", new JSONArray(list.ids)));
            }
            prefs.edit().putString("library", new JSONObject().put("tracks", files).put("recent",new JSONArray(recent))
                    .put("lists", all).toString()).apply();
        } catch (JSONException e) {
            toast("保存曲库失败");
        }
        changed();
    }

    void changed() {
        if (listener != null) listener.run();
    }

    int localCount() {
        int n=0;
        for (Track t:tracks.values()) if (t.local()) n++;
        return n;
    }

    void played(String id) {
        recent.remove(id);
        recent.add(0,id);
        if (recent.size()>30) recent.remove(recent.size()-1);
        save();
    }

    void trimOnline(List<String> queue) {
        Set<String> used=new HashSet<>(recent);
        used.addAll(queue);
        used.addAll(downloads.jobs.keySet());
        used.addAll(downloads.failures.keySet());
        for (Playlist list:lists) used.addAll(list.ids);
        tracks.values().removeIf(t -> !t.local() && !used.contains(t.id));
    }

    Playlist find(String id) {
        for (Playlist list : lists) if (list.id.equals(id)) return list;
        return null;
    }

    Playlist create(String name, Track first) {
        Playlist list = new Playlist(UUID.randomUUID().toString(), name);
        if (first != null) list.ids.add(first.id);
        lists.add(list);
        save();
        return list;
    }

    void forget(Track t) {
        recent.remove(t.id);
        tracks.remove(t.id);
        for (Playlist list : lists) list.ids.remove(t.id);
        for (Playlist f : folders) f.ids.remove(t.id);
        save();
        if (!importing && t.remote==null) releaseUnused(t.grant);
    }

    private void releaseUnused(String grant) {
        for (Track t : tracks.values()) if (t.grant.equals(grant)) return;
        try {
            getContentResolver().releasePersistableUriPermission(Uri.parse(grant),
                    Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (SecurityException ignored) { /* The provider may already have revoked it. */ }
    }

    static String time(long millis) {
        long sec = Math.max(0, millis / 1000);
        return String.format(Locale.ROOT, "%d:%02d", sec / 60, sec % 60);
    }

    void toast(String text) {
        Toast.makeText(this, text, Toast.LENGTH_SHORT).show();
    }

    void importSelection(List<Uri> selection, boolean tree) {
        if (importing || selection.isEmpty()) return;
        importing = true;
        changed();
        Set<String> existing = new HashSet<>();
        for (Track t : tracks.values()) if (t.remote==null) existing.add(documentKey(Uri.parse(t.id)));
        worker.execute(() -> {
            ArrayList<Track> imported = new ArrayList<>();
            ArrayList<String> grants = new ArrayList<>();
            int failed = 0;
            for (Uri grant : selection) {
                if (!ContentResolver.SCHEME_CONTENT.equals(grant.getScheme())) { failed++; continue; }
                try {
                    getContentResolver().takePersistableUriPermission(grant, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    grants.add(grant.toString());
                    List<Uri> docs = tree ? scan(grant) : java.util.Collections.singletonList(grant);
                    for (Uri doc : docs) {
                        String key = documentKey(doc);
                        if (existing.contains(key)) continue;
                        try {
                            Track t = read(doc, grant.toString());
                            imported.add(t);
                            existing.add(key);
                        } catch (RuntimeException ex) { failed++; }
                    }
                } catch (RuntimeException ex) { failed++; }
            }
            int failures = failed;
            main.post(() -> {
                for (Track t : imported) tracks.put(t.id, t);
                importing = false;
                if (imported.isEmpty()) changed(); else save();
                for (String grant : grants) releaseUnused(grant);
                String message = imported.isEmpty() ? "没有新的音频" : "已导入 " + imported.size() + " 首";
                toast(message + (failures == 0 ? "" : "，" + failures + " 项无法读取"));
            });
        });
    }

    private String documentKey(Uri uri) {
        if (DocumentsContract.isDocumentUri(this, uri))
            return uri.getAuthority() + ":" + DocumentsContract.getDocumentId(uri);
        return uri.toString();
    }

    private List<Uri> scan(Uri tree) {
        ArrayList<Uri> files = new ArrayList<>();
        ArrayDeque<String> directories = new ArrayDeque<>();
        Set<String> seen = new HashSet<>();
        directories.add(DocumentsContract.getTreeDocumentId(tree));
        String[] cols = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_MIME_TYPE, Document.COLUMN_DISPLAY_NAME};
        while (!directories.isEmpty()) {
            String folder = directories.removeFirst();
            if (!seen.add(folder)) continue;
            Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, folder);
            try (Cursor rows = getContentResolver().query(children, cols, null, null, null)) {
                if (rows == null) continue;
                while (rows.moveToNext()) {
                    String id = rows.getString(0), type = rows.getString(1), name = rows.getString(2);
                    if (id == null) continue;
                    if (Document.MIME_TYPE_DIR.equals(type)) directories.add(id);
                    else if ((type != null && type.startsWith("audio/")) ||
                            (name != null && name.toLowerCase(Locale.ROOT).matches(".*[.](flac|ogg|opus|mp3|wav|m4a|aac)")))
                        files.add(DocumentsContract.buildDocumentUriUsingTree(tree, id));
                }
            }
        }
        return files;
    }

    private Track read(Uri uri, String grant) {
        String title = null, artist = null;
        long duration = 0;
        MediaMetadataRetriever meta = new MediaMetadataRetriever();
        try {
            meta.setDataSource(this, uri);
            title = meta.extractMetadata(MediaMetadataRetriever.METADATA_KEY_TITLE);
            artist = meta.extractMetadata(MediaMetadataRetriever.METADATA_KEY_ARTIST);
            String ms = meta.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION);
            if (ms != null) duration = Long.parseLong(ms);
        } finally {
            try { meta.release(); } catch (Exception ignored) {}
        }
        if (title == null || title.trim().isEmpty()) {
            String[] cols = {OpenableColumns.DISPLAY_NAME};
            try (Cursor c = getContentResolver().query(uri, cols, null, null, null)) {
                if (c != null && c.moveToFirst()) title = c.getString(0);
            }
            if (title == null) title = "本地音频";
            int dot = title.lastIndexOf('.');
            if (dot > 0) title = title.substring(0, dot);
            int sep = title.lastIndexOf(" - ");
            if (sep > 0 && (artist == null || artist.trim().isEmpty())) {
                artist = title.substring(sep + 3);
                title = title.substring(0, sep);
            }
        }
        if (artist == null || artist.trim().isEmpty()) artist = "本地音频";
        return new Track(uri.toString(), title.trim(), artist.trim(), duration, grant);
    }
}

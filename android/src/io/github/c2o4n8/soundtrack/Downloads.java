package io.github.c2o4n8.soundtrack;

import android.content.Context;
import android.media.MediaMetadataRetriever;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** User-initiated downloads have their own queue and never change playback order. */
final class Downloads {
    private final Library lib;
    private final ExecutorService worker=Executors.newFixedThreadPool(2);
    final LinkedHashMap<String,Job> jobs=new LinkedHashMap<>();
    final LinkedHashMap<String,String> failures=new LinkedHashMap<>();
    Downloads(Library library) { lib=library; }

    static final class Job {
        final Library.Track track;
        volatile long size=-1, bytes=0;
        volatile boolean cancelled;
        volatile String state="等待中";
        Job(Library.Track t) { track=t; }
        String progress() {
            if (cancelled) return "正在取消";
            return bytes==0 ? state : size>0 ? (bytes*100/size)+"%" : String.format(Locale.ROOT,"%.1f MB",bytes/1048576.0);
        }
    }

    void cleanPartial() {
        worker.execute(() -> {
            File[] old=lib.getFilesDir().listFiles((dir,n) -> n.matches("[a-f0-9-]{36}[.]part"));
            if (old!=null) for (File f:old) f.delete();
        });
    }

    void start(Library.Track t) {
        if (t==null || t.local() || t.remote.source.sample()) return;
        if (jobs.containsKey(t.id)) { lib.toast("已在下载队列中"); return; }
        lib.tracks.put(t.id,t);
        failures.remove(t.id);
        Job job=new Job(t);
        jobs.put(t.id,job);
        lib.changed();
        lib.toast("已加入下载任务");
        worker.execute(() -> run(job));
    }

    void removeCopy(Library.Track t) {
        if (t.offline.isEmpty()) return;
        if (lib.getFileStreamPath(t.offline).exists() && !lib.deleteFile(t.offline)) { lib.toast("未能删除离线副本"); return; }
        t.offline="";
        for (Library.Playlist f:lib.folders) f.ids.remove(t.id);
        lib.save();
        lib.toast("离线副本已删除，歌单保留在线条目");
    }

    private void run(Job job) {
        String uid=UUID.randomUUID().toString();
        File temp=lib.getFileStreamPath(uid+".part");
        String name=null, error=null;
        HttpURLConnection connection=null;
        try {
            if (job.cancelled) throw new IOException();
            job.state="正在解析";
            Online.Stream stream=Online.resolve(job.track.remote);
            if (job.cancelled) throw new IOException();
            connection=stream.connect(0);
            job.size=connection.getContentLengthLong();
            if (job.size>0 && job.size+32L*1024*1024>temp.getParentFile().getUsableSpace()) throw new IOException("设备空间不足");
            job.state="正在下载";
            try (InputStream in=connection.getInputStream(); FileOutputStream out=lib.openFileOutput(temp.getName(),Context.MODE_PRIVATE)) {
                byte[] buf=new byte[65536];
                int n;
                while (!job.cancelled && (n=in.read(buf))!=-1) {
                    out.write(buf,0,n);
                    job.bytes+=n;
                }
            }
            if (!job.cancelled) {
                if (job.bytes==0 || (job.size>0 && job.bytes!=job.size)) throw new IOException("文件不完整");
                MediaMetadataRetriever metadata=new MediaMetadataRetriever();
                try {
                    metadata.setDataSource(temp.getAbsolutePath());
                    if (!"yes".equals(metadata.extractMetadata(MediaMetadataRetriever.METADATA_KEY_HAS_AUDIO)))
                        throw new IOException("文件中没有可识别的音频");
                } catch (RuntimeException invalid) {
                    throw new IOException("音频格式不支持或文件已损坏");
                } finally { metadata.release(); }
                File dest=lib.getFileStreamPath(uid+"."+stream.ext);
                if (!temp.renameTo(dest)) throw new IOException("保存文件失败");
                name=dest.getName();
            }
        } catch (Exception ex) { error=Online.problem(ex); }
        finally {
            if (connection!=null) connection.disconnect();
            if (temp.isFile()) temp.delete();
        }
        String file=name, reason=error;
        lib.main.post(() -> {
            Library.Track t=job.track;
            jobs.remove(t.id);
            if (job.cancelled) {
                if (file!=null) lib.deleteFile(file);
                lib.changed();
            } else if (file==null) {
                failures.put(t.id,reason);
                if (failures.size()>20) failures.remove(failures.keySet().iterator().next());
                lib.toast("下载失败 · "+reason);
                lib.changed();
            } else {
                t.offline=file;
                lib.tracks.put(t.id,t);
                lib.save();
                lib.toast("已保存到本地音乐");
            }
        });
    }
}

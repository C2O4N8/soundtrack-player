package io.github.c2o4n8.soundtrack;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.drawable.Icon;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.media.MediaMetadata;
import android.media.MediaPlayer;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.net.Uri;
import android.os.Binder;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;

import java.io.IOException;
import java.io.FileInputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;

/** One player shared by the screen, the media session and the notification. */
public final class Playback extends Service {
    static final String[] MODES = {"列表循环", "单曲循环", "随机播放", "顺序播放"};
    private static final String CHANNEL = "playback";
    private static final int NOTIFICATION = 10;
    private static final int LOOP = 0, REPEAT = 1, SHUFFLE = 2, ORDER = 3;
    private static final AudioAttributes ATTR = new AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build();
    private final Random random = new Random();
    private final ArrayList<String> history = new ArrayList<>();
    final ArrayList<String> queue = new ArrayList<>();
    private Library lib;
    private MediaPlayer player;
    private MediaSession session;
    private AudioManager manager;
    private AudioFocusRequest focus;
    private boolean prepared, resumeOnFocus, focused, foreground;
    private int failures;
    private java.util.concurrent.Future<?> resolving;
    private AudioStream input;
    private boolean selectedOnline;
    String failedId, failureMessage;
    String current;
    boolean playing, loading;
    int mode;
    Runnable listener;

    final class LocalBinder extends Binder {
        Playback get() { return Playback.this; }
    }
    private final LocalBinder binder = new LocalBinder();
    @Override public IBinder onBind(Intent intent) { return binder; }

    private final BroadcastReceiver unplug = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            if (AudioManager.ACTION_AUDIO_BECOMING_NOISY.equals(intent.getAction())) pause(false);
        }
    };

    @Override public void onCreate() {
        super.onCreate();
        lib = (Library)getApplication();
        mode = lib.prefs.getInt("mode", LOOP);
        manager = getSystemService(AudioManager.class);
        focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
                .setAudioAttributes(ATTR).setOnAudioFocusChangeListener(this::audioFocus).build();
        session = new MediaSession(this, "Soundtrack");
        session.setSessionActivity(openApp());
        session.setCallback(new MediaSession.Callback() {
            @Override public void onPlay() { resume(); }
            @Override public void onPause() { pause(false); }
            @Override public void onSkipToNext() { next(false); }
            @Override public void onSkipToPrevious() { previous(); }
            @Override public void onSeekTo(long pos) { seek((int)pos); }
            @Override public void onStop() { stop(); }
        });
        NotificationManager notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(new NotificationChannel(CHANNEL, "音乐播放",
                NotificationManager.IMPORTANCE_LOW));
        IntentFilter filter = new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(unplug, filter, RECEIVER_NOT_EXPORTED);
        else registerReceiver(unplug, filter);
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String command = intent == null ? null : intent.getAction();
        if (command != null && current != null) {
            switch (command) {
                case "play": resume(); break;
                case "pause": pause(false); break;
                case "next": next(false); break;
                case "previous": previous(); break;
                case "stop": stop(); break;
            }
        }
        if (current == null) stopSelf(startId);
        return START_NOT_STICKY;
    }

    Library.Track track() { return lib.tracks.get(current); }
    int position() { return prepared ? player.getCurrentPosition() : 0; }
    int duration() { return prepared ? Math.max(0, player.getDuration()) : 0; }

    void playList(List<String> source, String start, boolean shuffle) {
        if (source.isEmpty() || !source.contains(start)) return;
        if (source != queue) {
            queue.clear();
            queue.addAll(source);
        }
        history.clear();
        if (shuffle) {
            setMode(SHUFFLE);
            start = queue.get(random.nextInt(queue.size()));
        } else if (mode == SHUFFLE && source != queue) setMode(LOOP);
        failures = 0;
        open(start, false, true);
    }

    void setMode(int value) {
        if (value < 0 || value >= MODES.length) return;
        mode = value;
        history.clear();
        lib.prefs.edit().putInt("mode", mode).apply();
        changed();
    }

    void enqueue(String id) {
        if (queue.contains(id)) { lib.toast("已在播放队列中"); return; }
        queue.add(id);
        changed();
        lib.toast("已添加到播放队列");
    }

    void playOne(String id) {
        if (!queue.contains(id)) queue.add(id);
        failures=0;
        open(id,true,true);
    }

    void insertNext(String id) {
        if (id.equals(current)) { lib.toast("这首歌正在播放"); return; }
        queue.remove(id);
        queue.add(queue.indexOf(current) + 1, id);
        if (mode == SHUFFLE || mode == REPEAT) setMode(LOOP);
        changed();
        lib.toast(current == null ? "已加入播放队列" : "将在下一首播放");
    }

    void remove(String id) {
        int at = queue.indexOf(id);
        if (at < 0) return;
        queue.remove(at);
        history.removeAll(Collections.singleton(id));
        if (!id.equals(current)) { changed(); return; }
        if (queue.isEmpty() || !(playing || loading)) stop();
        else open(queue.get(Math.min(at, queue.size() - 1)), false);
    }

    void clearQueue() {
        queue.clear();
        history.clear();
        if (current != null) queue.add(current);
        changed();
    }

    private void open(String id, boolean record) {
        open(id,record,false);
    }

    private void open(String id, boolean record, boolean selected) {
        Library.Track track = lib.tracks.get(id);
        if (track == null) { stop(); return; }
        if (record && current != null && !id.equals(current)) {
            history.add(current);
            if (history.size() > 200) history.remove(0);
        }
        releasePlayer();
        selectedOnline=selected && !track.local();
        failedId=failureMessage=null;
        current = id;
        loading = true;
        resumeOnFocus = false;
        // Promote only user-initiated playback. Browsing the library is a
        // normal bound service and creates no notification.
        if (!foreground) {
            startService(new Intent(this, Playback.class));
            startForeground(NOTIFICATION, notification());
            foreground = true;
        }
        session.setActive(true);
        notifyState();
        MediaPlayer mp = player = new MediaPlayer();
        mp.setAudioAttributes(ATTR);
        mp.setWakeMode(this, PowerManager.PARTIAL_WAKE_LOCK);
        mp.setOnErrorListener((p, what, extra) -> { failed(p); return true; });
        mp.setOnCompletionListener(p -> {
            if (player == p) next(true);
        });
        mp.setOnPreparedListener(p -> {
            if (p != player) return;
            prepared = true;
            selectedOnline=false;
            failures = 0;
            lib.played(track.id);
            boolean shouldStart = loading;
            loading = false;
            if (shouldStart) resume();
            else notifyState();
        });
        if (!track.local()) {
            resolving=lib.resolve.submit(() -> {
                try {
                    Online.Stream stream=Online.resolve(track.remote);
                    if (Thread.currentThread().isInterrupted()) return;
                    AudioStream source=new AudioStream(stream);
                    lib.main.post(() -> {
                        if (mp!=player) { source.close(); return; }
                        input=source;
                        try {
                            mp.setDataSource(source);
                            mp.prepareAsync();
                        } catch (RuntimeException error) { failed(mp); }
                    });
                } catch (Exception e) {
                    lib.main.post(() -> failed(mp,track.remote.source.name+" · "+Online.problem(e)));
                }
            });
            return;
        }
        try {
            if (!track.offline.isEmpty()) {
                try (FileInputStream fp=openFileInput(track.offline)) { mp.setDataSource(fp.getFD()); }
            } else mp.setDataSource(this, Uri.parse(track.id));
            mp.prepareAsync();
        } catch (IOException | RuntimeException e) {
            failed(mp);
        }
    }

    private void failed(MediaPlayer mp) {
        Library.Track t=track();
        String reason=input!=null && input.error!=null ? input.error : "暂时无法播放，请换一个音源";
        failed(mp,t!=null && !t.local()?t.remote.source.name+" · "+reason:"文件不可用或格式不支持，请重新导入");
    }

    private void failed(MediaPlayer mp,String reason) {
        if (mp != player) return;
        boolean skip = !selectedOnline && (playing || loading);
        failedId=current;
        failureMessage=reason;
        releasePlayer();
        lib.toast(reason);
        if (!skip || ++failures >= Math.min(3, queue.size()) || mode == REPEAT) { stop(); return; }
        // No recursion if a queue contains only unavailable files.
        String unavailable = current;
        lib.main.post(() -> {
            if (unavailable.equals(current) && player == null) next(false);
        });
    }

    void next(boolean completed) {
        if (queue.isEmpty()) { stop(); return; }
        int at = queue.indexOf(current);
        if (at < 0) { open(queue.get(0), false); return; }
        if (completed && mode == REPEAT && prepared) {
            player.seekTo(0);
            player.start();
            notifyState();
            return;
        }
        if (completed && mode == ORDER && at == queue.size() - 1) {
            pause(false);
            seek(0);
            return;
        }
        int next = (at + 1) % queue.size();
        if (mode == SHUFFLE && queue.size() > 1)
            next = (at + 1 + random.nextInt(queue.size() - 1)) % queue.size();
        open(queue.get(next), true);
    }

    void previous() {
        if (queue.isEmpty()) return;
        if (position() > 3000) { seek(0); return; }
        if (mode == SHUFFLE && !history.isEmpty()) open(history.remove(history.size() - 1), false);
        else open(queue.get((queue.indexOf(current) - 1 + queue.size()) % queue.size()), false);
    }

    void toggle() {
        if (playing || loading) pause(false);
        else resume();
    }

    private void resume() {
        if (current == null) { if (!queue.isEmpty()) open(queue.get(0), false); return; }
        resumeOnFocus = false;
        if (!prepared) { if (player != null) loading = true; notifyState(); return; }
        if (!focused) focused = manager.requestAudioFocus(focus) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
        if (!focused) { lib.toast("暂时无法获得音频焦点"); notifyState(); return; }
        player.setVolume(1f, 1f);
        player.start();
        playing = true;
        notifyState();
    }

    private void pause(boolean temporary) {
        resumeOnFocus = temporary && (playing || loading);
        if (playing && prepared) player.pause();
        playing = loading = false;
        if (!temporary) abandonFocus();
        notifyState();
    }

    void seek(int ms) {
        if (!prepared) return;
        player.seekTo(Math.max(0, Math.min(ms, duration())), MediaPlayer.SEEK_CLOSEST);
        updateSession(ms);
    }

    private void audioFocus(int event) {
        switch (event) {
            case AudioManager.AUDIOFOCUS_LOSS: pause(false); break;
            case AudioManager.AUDIOFOCUS_LOSS_TRANSIENT: pause(true); break;
            case AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK:
                if (prepared) player.setVolume(.25f, .25f);
                break;
            case AudioManager.AUDIOFOCUS_GAIN:
                if (prepared) player.setVolume(1f, 1f);
                if (resumeOnFocus) resume();
                break;
        }
    }

    private void abandonFocus() {
        if (focused) manager.abandonAudioFocusRequest(focus);
        focused = resumeOnFocus = false;
    }

    private PendingIntent openApp() {
        Intent show = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(this, 0, show, PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification.Action action(int icon, String text, String command) {
        Intent intent = new Intent(this, Playback.class).setAction(command);
        return new Notification.Action.Builder(Icon.createWithResource(this, icon), text,
                PendingIntent.getService(this, 0, intent, PendingIntent.FLAG_IMMUTABLE)).build();
    }

    private Notification notification() {
        Library.Track t = track();
        boolean active = playing || loading;
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.wave).setOnlyAlertOnce(true).setContentIntent(openApp())
                .setContentTitle(t == null ? "声轨" : t.title)
                .setContentText(t == null ? "" : t.artist).setOngoing(active)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setStyle(new Notification.MediaStyle().setMediaSession(session.getSessionToken())
                        .setShowActionsInCompactView(0, 1, 2))
                .addAction(action(android.R.drawable.ic_media_previous, "上一首", "previous"))
                .addAction(active ? action(android.R.drawable.ic_media_pause, "暂停", "pause")
                        : action(android.R.drawable.ic_media_play, "播放", "play"))
                .addAction(action(android.R.drawable.ic_media_next, "下一首", "next"))
                .addAction(action(android.R.drawable.ic_menu_close_clear_cancel, "停止", "stop")).build();
    }

    private void updateSession(int pos) {
        int state = current == null ? PlaybackState.STATE_STOPPED : loading ? PlaybackState.STATE_BUFFERING
                : playing ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED;
        session.setPlaybackState(new PlaybackState.Builder().setState(state, pos, playing ? 1f : 0f,
                SystemClock.elapsedRealtime()).setActions(PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE |
                PlaybackState.ACTION_PLAY_PAUSE | PlaybackState.ACTION_SKIP_TO_NEXT | PlaybackState.ACTION_SKIP_TO_PREVIOUS |
                PlaybackState.ACTION_SEEK_TO | PlaybackState.ACTION_STOP).build());
    }

    private void notifyState() {
        Library.Track t = track();
        if (t != null) {
            session.setMetadata(new MediaMetadata.Builder()
                    .putString(MediaMetadata.METADATA_KEY_TITLE, t.title)
                    .putString(MediaMetadata.METADATA_KEY_ARTIST, t.artist)
                    .putLong(MediaMetadata.METADATA_KEY_DURATION, prepared ? duration() : t.duration).build());
        }
        updateSession(position());
        if (foreground) getSystemService(NotificationManager.class).notify(NOTIFICATION, notification());
        changed();
    }

    private void changed() { if (listener != null) listener.run(); }

    private void releasePlayer() {
        if (resolving!=null) { resolving.cancel(true); resolving=null; }
        if (input!=null) { input.close(); input=null; }
        if (player != null) { player.release(); player = null; }
        prepared = playing = loading = false;
    }

    private void stop() {
        releasePlayer();
        abandonFocus();
        current = null;
        foreground = false;
        updateSession(0);
        session.setActive(false);
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
        changed();
    }

    @Override public void onDestroy() {
        unregisterReceiver(unplug);
        releasePlayer();
        abandonFocus();
        session.release();
        super.onDestroy();
    }
}

package io.github.c2o4n8.soundtrack;

import android.content.res.ColorStateList;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

/** The collapsed player and the expanded sheet share a single progress timer. */
final class NowPlaying {
    private static final int[] MODE_ICONS = {R.drawable.ic_repeat, R.drawable.ic_one,
            R.drawable.ic_random, R.drawable.ic_order};
    final LinearLayout bar;
    private final MainActivity host;
    private final Skin s;
    private final Sheets sheets;
    private final TextView song, artist;
    private final ImageButton toggle;
    private final ImageView badge;
    private Playback player;
    private Expanded expanded;

    NowPlaying(MainActivity host, Skin s, Sheets sheets) {
        this.host = host;
        this.s = s;
        this.sheets = sheets;
        bar = s.box(false);
        bar.setVisibility(View.GONE);
        bar.setMinimumHeight(s.dp(70));
        s.action(bar,s.round(s.raised,0),0,this::expand);
        bar.setPadding(s.dp(18),s.dp(8),s.dp(8),s.dp(8));
        badge = s.image(R.drawable.wave,s.onAccent);
        badge.setBackground(s.gradient(14));
        badge.setPadding(s.dp(10),s.dp(10),s.dp(10),s.dp(10));
        bar.addView(badge,s.dp(42),s.dp(42));
        LinearLayout info = s.box(true);
        info.setPadding(s.dp(13),0,s.dp(5),0);
        song = s.line("",15,s.text,true);
        artist = s.line("",12,s.muted,false);
        artist.setPadding(0,s.dp(4),0,0);
        info.addView(song,MATCH_PARENT,WRAP_CONTENT);
        info.addView(artist,MATCH_PARENT,WRAP_CONTENT);
        bar.addView(info,new LinearLayout.LayoutParams(0,WRAP_CONTENT,1));
        toggle = s.icon(R.drawable.ic_play,"播放",s.text,() -> { if (player != null) player.toggle(); });
        bar.addView(toggle,s.dp(50),s.dp(50));
        bar.addView(s.icon(R.drawable.ic_next,"下一首",s.text,
                () -> { if (player != null) player.next(false); }),s.dp(50),s.dp(50));
    }

    void update(Playback source) {
        player = source;
        Library.Track track = player == null ? null : player.track();
        if (track == null) {
            bar.setVisibility(View.GONE);
            if (expanded != null && player != null) expanded.sheet.dialog.dismiss();
            return;
        }
        bar.setVisibility(View.VISIBLE);
        song.setText(track.title);
        Artwork.bind(badge,track,s,12);
        artist.setText(player.loading ? (track.local()?"正在加载…":"正在解析 · "+track.remote.source.name) : track.artist);
        bar.setContentDescription("展开播放器，" + track.title);
        updateToggle(toggle);
        if (expanded != null) expanded.refresh();
    }

    void suspend() {
        if (expanded != null) expanded.seek.removeCallbacks(expanded);
        player = null;
    }

    private void updateToggle(ImageButton button) {
        boolean playing = player.playing || player.loading;
        button.setImageResource(playing ? R.drawable.ic_pause : R.drawable.ic_play);
        button.setContentDescription(playing ? "暂停" : "播放");
    }

    void expand() {
        if (player == null || player.track() == null || expanded != null) return;
        expanded = new Expanded();
        expanded.sheet.show();
        expanded.refresh();
    }

    void modes() {
        if (player == null) return;
        Sheets.Sheet mode = sheets.new Sheet("播放模式",true);
        for (int i=0;i<Playback.MODES.length;i++) {
            final int selected = i;
            boolean active = i == player.mode;
            LinearLayout item = mode.item(MODE_ICONS[i],Playback.MODES[i],active ? s.accent : s.text,
                    () -> { if (player != null) player.setMode(selected); });
            if (active) item.addView(s.image(R.drawable.ic_check,s.accent),s.dp(22),s.dp(22));
        }
        mode.show();
    }

    private final class Expanded implements Runnable {
        final Sheets.Sheet sheet = sheets.new Sheet("正在播放",true);
        final TextView title = s.label("",21,s.text,true);
        final TextView subtitle = s.line("",14,s.muted,false);
        final TextView time = s.line("0:00",12,s.muted,false);
        final ImageView cover = s.image(R.drawable.ic_music,s.accent);
        final TextView total = s.line("0:00",12,s.muted,false);
        final SeekBar seek = new SeekBar(host);
        final ImageButton play = s.icon(R.drawable.ic_play,"播放",s.onAccent,() -> { if (player != null) player.toggle(); });
        final ImageButton mode = s.icon(R.drawable.ic_repeat,"播放模式",s.accent,NowPlaying.this::modes);
        boolean dragging;

        Expanded() {
            LinearLayout content = sheet.content;
            content.setGravity(Gravity.CENTER_HORIZONTAL);
            int height = host.getResources().getConfiguration().screenHeightDp;
            if (height >= 540) {
                int size=s.dp(Math.min(242,Math.min(height/3,host.getResources().getConfiguration().screenWidthDp-100)));
                content.addView(cover,size,size);
            }
            title.setMaxLines(2);
            title.setGravity(Gravity.CENTER);
            title.setPadding(s.dp(8),s.dp(16),s.dp(8),s.dp(8));
            content.addView(title,MATCH_PARENT,WRAP_CONTENT);
            subtitle.setGravity(Gravity.CENTER);
            subtitle.setPadding(s.dp(10),0,s.dp(10),s.dp(14));
            content.addView(subtitle,MATCH_PARENT,WRAP_CONTENT);
            seek.setProgressTintList(ColorStateList.valueOf(s.accent));
            seek.setThumbTintList(ColorStateList.valueOf(s.accent));
            seek.setProgressBackgroundTintList(ColorStateList.valueOf(s.raised));
            seek.setContentDescription("播放进度");
            seek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                @Override public void onProgressChanged(SeekBar b,int v,boolean user) {
                    time.setText(Library.time(v));
                    if (user && !dragging && player != null) player.seek(v);
                }
                @Override public void onStartTrackingTouch(SeekBar b) { dragging = true; }
                @Override public void onStopTrackingTouch(SeekBar b) {
                    if (player != null) player.seek(b.getProgress());
                    dragging = false;
                }
            });
            content.addView(seek,MATCH_PARENT,s.dp(40));
            LinearLayout times = s.box(false);
            times.setPadding(s.dp(16),0,s.dp(16),s.dp(15));
            times.addView(time,new LinearLayout.LayoutParams(0,WRAP_CONTENT,1));
            times.addView(total);
            content.addView(times,MATCH_PARENT,WRAP_CONTENT);
            LinearLayout row = s.box(false);
            row.setPadding(0,s.dp(4),0,s.dp(12));
            row.addView(mode,new LinearLayout.LayoutParams(0,s.dp(48),1));
            row.addView(s.icon(R.drawable.ic_prev,"上一首",s.text,() -> { if (player != null) player.previous(); }),
                    new LinearLayout.LayoutParams(0,s.dp(48),1));
            s.action(play,s.gradient(32),32,() -> { if (player != null) player.toggle(); });
            row.addView(play,s.dp(62),s.dp(62));
            row.addView(s.icon(R.drawable.ic_next,"下一首",s.text,() -> { if (player != null) player.next(false); }),
                    new LinearLayout.LayoutParams(0,s.dp(48),1));
            row.addView(s.icon(R.drawable.ic_add,"添加至播放列表",s.accent,
                    () -> { if (player != null) sheets.addToList(player.track()); }),
                    new LinearLayout.LayoutParams(0,s.dp(48),1));
            content.addView(row,MATCH_PARENT,WRAP_CONTENT);
            LinearLayout links=s.box(false);
            links.addView(s.button("播放队列",false,() -> { sheet.dialog.dismiss(); host.go(MainActivity.QUEUE,null); }),
                    new LinearLayout.LayoutParams(0,s.dp(46),1));
            links.addView(new View(host),s.dp(12),1);
            links.addView(s.button("更多操作",false,() -> {
                if (player==null) return;
                Library.Track now=player.track(); sheet.dialog.dismiss(); host.options(now);
            }),new LinearLayout.LayoutParams(0,s.dp(46),1));
            content.addView(links,MATCH_PARENT,WRAP_CONTENT);
            sheet.dialog.setOnDismissListener(d -> {
                sheets.closed(sheet.dialog);
                seek.removeCallbacks(this);
                expanded = null;
            });
        }

        void refresh() {
            Library.Track track = player.track();
            title.setText(track.title);
            Artwork.bind(cover,track,s,24);
            subtitle.setText(track.remote==null ? track.artist : track.remote.label()+"  ·  "+track.artist);
            updateToggle(play);
            mode.setImageResource(MODE_ICONS[player.mode]);
            mode.setContentDescription("播放模式，" + Playback.MODES[player.mode]);
            int length = player.duration();
            seek.setEnabled(length > 0);
            seek.setMax(length);
            total.setText(Library.time(length));
            seek.removeCallbacks(this);
            run();
        }

        @Override public void run() {
            if (player == null || expanded != this) return;
            if (!dragging) seek.setProgress(player.position());
            if (player.playing) seek.postDelayed(this,400);
        }
    }
}

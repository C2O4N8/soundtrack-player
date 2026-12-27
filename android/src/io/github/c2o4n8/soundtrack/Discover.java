package io.github.c2o4n8.soundtrack;

import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.text.Editable;
import android.text.InputFilter;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.EnumSet;
import java.util.List;
import java.util.Map;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

/** Online and local listening share the same player, queue, library and track actions. */
final class Discover {
    final LinearLayout top;
    private final MainActivity host;
    private final Library lib;
    private final Skin s;
    private final Sheets sheets;
    private final Search find;
    private final EditText input;
    private final HorizontalScrollView strip;
    private final LinearLayout chips;
    private final TextView sourceButton;
    private boolean showHistory;

    Discover(MainActivity host,Library lib,Skin skin,Sheets sheets) {
        this.host=host; this.lib=lib; this.s=skin; this.sheets=sheets;
        find=lib.search;
        top=s.box(true);
        LinearLayout field=s.box(false);
        field.setBackground(s.round(s.panel,18));
        field.setPadding(s.dp(14),s.dp(5),s.dp(5),s.dp(5));
        field.addView(s.image(R.drawable.ic_search,s.muted),s.dp(22),s.dp(22));
        input=new EditText(host);
        input.setTextSize(15);
        input.setSingleLine();
        input.setHint("歌名、歌手或 BV 号");
        input.setHintTextColor(s.muted);
        input.setTextColor(s.text);
        input.setBackground(null);
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(180)});
        input.setPadding(s.dp(10),0,0,0);
        input.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        input.setOnEditorActionListener((v,id,e) -> {
            if (id==EditorInfo.IME_ACTION_SEARCH || (e!=null && e.getKeyCode()==KeyEvent.KEYCODE_ENTER
                    && e.getAction()==KeyEvent.ACTION_DOWN)) { search(); return true; }
            return false;
        });
        field.addView(input,new LinearLayout.LayoutParams(0,s.dp(44),1));
        ImageButton clear=s.icon(R.drawable.ic_close,"清空搜索",s.muted,this::reset);
        clear.setVisibility(View.GONE);
        input.addTextChangedListener(new TextWatcher(){
            public void afterTextChanged(Editable text) {clear.setVisibility(text.length()>0?View.VISIBLE:View.GONE);}
            public void beforeTextChanged(CharSequence text,int start,int count,int after) {}
            public void onTextChanged(CharSequence text,int start,int before,int count) {}
        });
        input.setText(find.query);
        input.setSelection(input.length());
        field.addView(clear,s.dp(40),s.dp(42));
        field.addView(s.button("搜索",true,this::search),WRAP_CONTENT,s.dp(42));
        LinearLayout.LayoutParams fieldSize=new LinearLayout.LayoutParams(MATCH_PARENT,WRAP_CONTENT);
        fieldSize.setMargins(s.dp(18),s.dp(2),s.dp(18),s.dp(9));
        top.addView(field,fieldSize);

        LinearLayout toolbar=s.box(false);
        toolbar.setPadding(s.dp(18),0,0,s.dp(5));
        sourceButton=s.line("音源",14,s.accent,true);
        sourceButton.setPadding(0,0,s.dp(10),0);
        sourceButton.setGravity(Gravity.CENTER);
        s.action(sourceButton,null,10,this::sourcePicker);
        toolbar.addView(sourceButton,WRAP_CONTENT,s.dp(44));
        strip=new HorizontalScrollView(host);
        strip.setHorizontalScrollBarEnabled(false);
        chips=s.box(false);
        chips.setPadding(s.dp(2),0,s.dp(10),0);
        strip.addView(chips);
        toolbar.addView(strip,new LinearLayout.LayoutParams(0,s.dp(44),1));
        top.addView(toolbar,MATCH_PARENT,WRAP_CONTENT);
        rebuildChips();
    }

    private TextView pill(String title,boolean on,Runnable click) {
        TextView t=s.line(title,13,on?s.onAccent:s.muted,true);
        t.setGravity(Gravity.CENTER);
        t.setPadding(s.dp(14),0,s.dp(14),0);
        t.setSelected(on);
        s.action(t,on ? s.gradient(18):s.round(s.raised,18),18,click);
        return t;
    }

    private void addChip(LinearLayout box,TextView text) {
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(WRAP_CONTENT,s.dp(35));
        lp.rightMargin=s.dp(8);
        box.addView(text,lp);
    }

    private void rebuildChips() {
        chips.removeAllViews();
        sourceButton.setText(find.selected.size()>1 ? "音源 "+find.selected.size()+" ▾" : "音源 ▾");
        sourceButton.setContentDescription("选择音源，已选 "+find.selected.size()+" 个，可多选");
        for (Online.Source src:Online.Source.values()) {
            TextView item=pill(src.name,find.selected.contains(src),() -> choose(EnumSet.of(src)));
            item.setOnLongClickListener(v -> { sourcePicker(); return true; });
            addChip(chips,item);
        }
        strip.post(() -> {
            View active=chips.getChildAt(find.selected.iterator().next().ordinal());
            if (active!=null) strip.smoothScrollTo(Math.max(0,active.getLeft()-s.dp(12)),0);
        });
    }

    void sourcePicker() {
        Sheets.Sheet menu=sheets.new Sheet("选择音源",true);
        menu.note("点搜索栏下方的标签可以切换音源。在这里勾选多个音源，可同时搜索。");
        EnumSet<Online.Source> draft=EnumSet.copyOf(find.selected);
        for (Online.Source site:Online.Source.values()) {
            LinearLayout row=s.box(false);
            row.setPadding(s.dp(10),s.dp(8),s.dp(12),s.dp(8));
            LinearLayout names=s.box(true);
            names.addView(s.line(site.name,15,s.text,true));
            TextView note=s.line(site.note,12,s.muted,false);
            note.setPadding(0,s.dp(4),0,0);
            names.addView(note);
            row.addView(names,new LinearLayout.LayoutParams(0,WRAP_CONTENT,1));
            ImageView check=s.image(R.drawable.ic_check,s.accent);
            row.addView(check,s.dp(22),s.dp(22));
            row.setContentDescription(site.name+"，"+site.note);
            Runnable paint=() -> {
                boolean on=draft.contains(site);
                row.setSelected(on);
                check.setVisibility(on?View.VISIBLE:View.INVISIBLE);
            };
            paint.run();
            s.action(row,null,12,() -> {
                if (!draft.remove(site)) draft.add(site);
                paint.run();
            });
            menu.content.addView(row,MATCH_PARENT,WRAP_CONTENT);
        }
        menu.buttons("应用",false,() -> {
            if (draft.isEmpty()) { lib.toast("至少保留一个音源"); return; }
            menu.dialog.dismiss();
            choose(draft);
        });
        menu.show();
    }

    private void choose(EnumSet<Online.Source> sources) {
        find.choose(sources);
        rebuildChips();
        if (Online.video(input.getText().toString().trim()) &&
                !sources.equals(EnumSet.of(Online.Source.BILI))) {
            reset();
            if (top.isShown()) search();
            return;
        }
        if (!find.query.isEmpty() && input.length()>0 && top.isShown()) search();
        else if (!find.query.isEmpty()) reset();
    }

    void enter(String term) {
        input.setText(term);
        input.setSelection(input.length());
        search();
    }
    void blur() {
        if (input.hasFocus()) {
            host.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(input.getWindowToken(),0);
            input.clearFocus();
        }
    }
    private List<String> queue() { return host.playback()==null ? null : host.playback().queue; }

    private void search() {
        String q=input.getText().toString().trim();
        if (q.isEmpty()) {
            input.requestFocus();
            host.getSystemService(InputMethodManager.class).showSoftInput(input,0);
            return;
        }
        blur();
        showHistory=false;
        find.start(q,queue());
        host.scrollTop();
    }
    private void reset() {
        input.setText("");
        find.reset(queue());
        showHistory=false;
        lib.changed();
        host.scrollTop();
    }
    boolean back() {
        if (input.hasFocus()) { blur(); return true; }
        if (input.length()>0 || !find.query.isEmpty() || showHistory) { reset(); return true; }
        return false;
    }
    void populate(ArrayList<String> rows) {
        if (!find.query.isEmpty()) rows.addAll(find.results);
        else if (!lib.recent.isEmpty()) rows.addAll(lib.recent.subList(0,Math.min(lib.recent.size(),showHistory?30:6)));
        else for (Library.Track t:lib.tracks.values()) {
            if (t.local()) rows.add(t.id);
            if (rows.size()>=6) break;
        }
    }

    boolean more() { return !find.query.isEmpty() && !find.pages.isEmpty() && !find.results.isEmpty(); }

    View footer() {
        TextView b=s.button(find.pending>0?"正在搜索…":"加载更多",false,find::more);
        b.setEnabled(find.pending==0);
        return b;
    }

    private LinearLayout section(String title,String label,Runnable click) {
        LinearLayout row=s.box(false);
        TextView name=s.line(title,17,s.text,true);
        row.addView(name,new LinearLayout.LayoutParams(0,s.dp(48),1));
        if (click!=null) {
            TextView action=s.line(label,13,s.accent,false);
            action.setGravity(Gravity.CENTER);
            action.setPadding(s.dp(10),0,s.dp(5),0);
            s.action(action,null,12,click);
            row.addView(action,WRAP_CONTENT,s.dp(44));
        }
        return row;
    }

    View header() {
        LinearLayout box=s.box(true);
        box.setPadding(s.dp(10),0,s.dp(10),0);
        if (!find.query.isEmpty()) {
            boolean loading=find.pending>0;
            String title=(Online.video(find.query) ? "B 站视频分 P" : "搜索结果")+"  "+find.results.size();
            if (loading) title=find.results.isEmpty()?"正在搜索…":title+"  ·  搜索中";
            box.addView(section(title,loading?"取消":"返回发现",this::reset));
            if (!find.errors.isEmpty()) {
                List<String> reasons=new ArrayList<>();
                for (Map.Entry<Online.Source,String> entry:find.errors.entrySet())
                    reasons.add(entry.getKey().name+" · "+entry.getValue());
                TextView msg=s.label(String.join("\n",reasons),13,s.muted,false);
                msg.setPadding(s.dp(6),s.dp(4),s.dp(6),s.dp(10));
                box.addView(msg);
            }
            if (!loading && find.results.isEmpty()) {
                if (find.errors.isEmpty()) box.addView(s.label("没有找到可用的结果，换个音源或关键词试试。",14,s.muted,false));
                LinearLayout more=s.box(false);
                more.setPadding(0,s.dp(20),0,0);
                more.addView(s.button("更换音源",true,this::sourcePicker),WRAP_CONTENT,s.dp(46));
                more.addView(new View(host),s.dp(12),1);
                more.addView(s.button("重新搜索",false,this::search),WRAP_CONTENT,s.dp(46));
                box.addView(more);
            }
            return box;
        }
        if (showHistory) {
            box.addView(section("最近播放","清空记录",() -> sheets.confirm("清空播放记录？","保留曲库和歌单中的歌曲。","清空",() -> {
                lib.recent.clear(); showHistory=false; lib.save();
            })));
            box.addView(s.button("返回发现",false,this::reset),MATCH_PARENT,s.dp(46));
            return box;
        }
        box.addView(feature(),MATCH_PARENT,s.dp(156));
        if (!find.history.isEmpty()) {
            box.addView(section("最近搜索","清空",find::clearHistory));
            HorizontalScrollView scroll=new HorizontalScrollView(host);
            scroll.setHorizontalScrollBarEnabled(false);
            LinearLayout words=s.box(false);
            for (String word:find.history) {
                TextView chip=pill(word,false,() -> enter(word));
                chip.setMaxWidth(s.dp(190));
                addChip(words,chip);
            }
            scroll.addView(words);
            box.addView(scroll,MATCH_PARENT,s.dp(43));
        }
        if (!lib.recent.isEmpty()) box.addView(section("最近播放","查看全部  ›",() -> {
            showHistory=true; lib.changed(); host.scrollTop();
        }));
        else if (lib.localCount()>0) box.addView(section("我的音乐","查看全部  ›",() -> host.go(MainActivity.MUSIC,null)));
        else {
            box.addView(section("试试这些搜索","",null));
            String[] picks={"自然雨声","城市漫步","海边日落","深夜电台"};
            for (int r=0;r<2;r++) {
                LinearLayout row=s.box(false);
                for (int i=0;i<2;i++) {
                    String text=picks[r*2+i];
                    TextView chip=s.button(text,false,() -> enter(text));
                    if (i==1) row.addView(new View(host),s.dp(10),1);
                    row.addView(chip,new LinearLayout.LayoutParams(0,s.dp(56),1));
                }
                box.addView(row,MATCH_PARENT,s.dp(66));
            }
            box.addView(section("从手机导入","选择音频或文件夹  ›",host::importOptions));
        }
        return box;
    }

    private FrameLayout feature() {
        FrameLayout face=new FrameLayout(host);
        int n=lib.localCount();
        boolean local=n>0;
        GradientDrawable bg=new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{s.raised,mix(s.panel,s.accent,.23f),mix(s.panel,s.second,.57f)});
        bg.setCornerRadius(s.dp(22));
        Runnable action=() -> {
            if (!local) { enter("自然雨声"); return; }
            ArrayList<String> ids=new ArrayList<>();
            for (Library.Track t:lib.tracks.values()) if (t.local()) ids.add(t.id);
            if (host.playback()!=null && !ids.isEmpty()) host.playback().playList(ids,ids.get(0),true);
        };
        s.action(face,bg,22,action);
        face.setClipToOutline(true);
        face.setOutlineProvider(android.view.ViewOutlineProvider.BACKGROUND);
        FrameLayout.LayoutParams disc=new FrameLayout.LayoutParams(s.dp(205),s.dp(180),Gravity.END | Gravity.CENTER_VERTICAL);
        disc.rightMargin=-s.dp(44);
        View vinyl=s.record();
        vinyl.setRotation(9);
        face.addView(vinyl,disc);
        LinearLayout text=s.box(true);
        text.setGravity(Gravity.CENTER_VERTICAL);
        text.setPadding(s.dp(21),0,0,0);
        TextView small=s.line(local?"本地曲库   /   "+n+" 首":"声音探索   /   自然",12,s.muted,true);
        small.setLetterSpacing(.05f);
        text.addView(small);
        TextView title=s.line(local ? "随心听" : "听见雨声",25,s.text,true);
        title.setPadding(0,s.dp(6),0,s.dp(17));
        text.addView(title);
        LinearLayout listen=s.box(false);
        listen.setBackground(s.gradient(22));
        listen.setPadding(s.dp(15),0,s.dp(18),0);
        listen.addView(s.image(local?R.drawable.ic_random:R.drawable.ic_search,s.onAccent),s.dp(18),s.dp(18));
        TextView caption=s.line(local?"随机播放":"搜索雨声",13,s.onAccent,true);
        caption.setPadding(s.dp(6),0,0,0);
        listen.addView(caption);
        text.addView(listen,WRAP_CONTENT,s.dp(38));
        face.addView(text,new FrameLayout.LayoutParams(WRAP_CONTENT,MATCH_PARENT,Gravity.START));
        return face;
    }

    private int mix(int a,int b,float ratio) {
        return Color.rgb((int)(Color.red(a)*(1-ratio)+Color.red(b)*ratio),
                (int)(Color.green(a)*(1-ratio)+Color.green(b)*ratio),
                (int)(Color.blue(a)*(1-ratio)+Color.blue(b)*ratio));
    }

    void trackActions(Sheets.Sheet menu,Library.Track t) {
        if (t.remote.source==Online.Source.BILI && !t.remote.key.contains("/")) {
            menu.item(R.drawable.ic_parts,"查看分 P",s.text,() -> {
                host.go(MainActivity.DISCOVER,null);
                enter(t.remote.key);
            });
        }
        String page=t.remote.page();
        if (!page.isEmpty()) {
            menu.item(R.drawable.ic_external,"打开"+t.remote.source.name+"官方页面",s.text,() -> {
                try {
                    host.startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(page)));
                } catch (ActivityNotFoundException | SecurityException unavailable) {
                    lib.toast("没有可打开此页面的应用");
                }
            });
        }
        if (!t.offline.isEmpty()) {
            menu.item(R.drawable.ic_remove,"删除离线副本",s.danger,() ->
                    sheets.confirm("删除离线副本？","保留歌单中的在线条目和你导入的原文件。","删除副本",() -> lib.downloads.removeCopy(t)));
        } else if (t.remote.source.sample()) {
            menu.note("此音源仅提供官方试听片段。");
        } else if (lib.downloads.jobs.containsKey(t.id)) {
            menu.item(R.drawable.ic_download,"查看下载进度",s.accent,this::downloads);
        } else {
            menu.item(R.drawable.ic_download,"下载到本地音乐",s.accent,() -> {
                if (lib.prefs.getBoolean("offlineInfo",false)) { lib.downloads.start(t); return; }
                Sheets.Sheet info=sheets.new Sheet("保存离线副本",true);
                info.note("仅保存你有权下载的音频。文件在声轨的应用目录内，可离线播放，卸载时会一同移除。");
                info.buttons("开始下载",false,() -> {
                    info.dialog.dismiss();
                    lib.prefs.edit().putBoolean("offlineInfo",true).apply();
                    lib.downloads.start(t);
                });
                info.show();
            });
        }
    }

    void downloads() {
        Sheets.Sheet menu=sheets.new Sheet("下载任务",true);
        menu.note("点下载中的曲目可取消任务，点失败的曲目可重试。下载完成后可在本地音乐中播放。");
        int base=menu.content.getChildCount();
        Runnable display=new Runnable() {
            @Override public void run() {
                if (!menu.dialog.isShowing()) return;
                int count=menu.content.getChildCount()-base;
                if (count>0) menu.content.removeViews(base,count);
                for (Downloads.Job job:new ArrayList<>(lib.downloads.jobs.values())) {
                    LinearLayout row=menu.item(R.drawable.ic_download,job.track.title,s.text,() -> {
                        job.cancelled=true; lib.toast("正在取消下载");
                    });
                    row.addView(s.line(job.progress(),13,s.accent,true));
                }
                for (Map.Entry<String,String> fail:new ArrayList<>(lib.downloads.failures.entrySet())) {
                    Library.Track t=lib.tracks.get(fail.getKey());
                    if (t!=null) menu.item(R.drawable.ic_repeat,"重试  ·  "+t.title,s.danger,() -> lib.downloads.start(t));
                    menu.note(fail.getValue());
                }
                if (lib.downloads.jobs.isEmpty() && lib.downloads.failures.isEmpty()) menu.note("当前没有等待中的任务。");
                int n=0;
                for (Library.Track t:lib.tracks.values()) if (!t.offline.isEmpty()) n++;
                menu.item(R.drawable.ic_folder,"已下载  ·  "+n+" 首",s.accent,host::offline);
                if (!lib.downloads.jobs.isEmpty()) menu.content.postDelayed(this,800);
            }
        };
        menu.show();
        display.run();
    }
}

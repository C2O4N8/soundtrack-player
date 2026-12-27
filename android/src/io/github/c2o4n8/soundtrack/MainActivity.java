package io.github.c2o4n8.soundtrack;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.IBinder;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.Locale;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

public final class MainActivity extends Activity {
    static final int DISCOVER = 0, MUSIC = 1, LISTS = 2, QUEUE = 3;
    private static final int FILE = 20, TREE = 21;
    private static final String[] TITLES = {"发现", "本地音乐", "播放列表", "播放队列"};
    private static final int[] ICONS = {R.drawable.ic_discover,R.drawable.ic_music,R.drawable.ic_lists,R.drawable.ic_queue};
    private final ArrayList<String> visible = new ArrayList<>();
    private final Rows adapter = new Rows();
    private final LinearLayout[] nav = new LinearLayout[TITLES.length];
    private final ImageView[] navIcons = new ImageView[TITLES.length];
    private final TextView[] navText = new TextView[TITLES.length];
    private Discover discover;
    private Library lib;
    private Skin s;
    private Sheets sheets;
    private NowPlaying controls;
    private ListView list;
    private ScrollView empty;
    private LinearLayout root, tools, actions;
    private TextView heading, count;
    private LinearLayout filters, searchBar;
    private TextView folderButton;
    private Library.Playlist folder;
    private final Library.Playlist unfiled = new Library.Playlist("-", "未分类");
    private final Library.Playlist downloaded = new Library.Playlist("+", "已下载");
    private AppUpdates updates;
    private EditText search;
    private int tab;
    private Library.Playlist detail;
    private Playback player;
    private boolean bound;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        lib = (Library)getApplication();
        s = new Skin(this,lib.prefs.getInt("theme",0));
        sheets = new Sheets(this,s);
        updates = new AppUpdates(this,sheets,s,lib);
        if (saved != null) {
            tab = saved.getInt("tab");
            detail = lib.find(saved.getString("list"));
            String fid = saved.getString("folder");
            if ("-".equals(fid)) folder = unfiled;
            if ("+".equals(fid)) folder = downloaded;
            for (Library.Playlist f : lib.folders) if (f.id.equals(fid)) folder = f;
        }
        root = s.box(true);
        root.setBackgroundColor(s.bg);
        systemBars();
        LinearLayout top = s.box(false);
        top.setPadding(s.dp(18),s.dp(6),s.dp(8),s.dp(6));
        heading = s.line("",22,s.text,true);
        count = s.line("",13,s.muted,false);
        count.setPadding(s.dp(8),0,0,0);
        tools = s.box(false);
        actions = s.box(false);
        top.addView(tools,WRAP_CONTENT,MATCH_PARENT);
        LinearLayout names = s.box(false);
        heading.setMaxWidth(s.dp(Math.max(85,getResources().getConfiguration().screenWidthDp-248)));
        names.addView(heading,WRAP_CONTENT,MATCH_PARENT);
        names.addView(count,WRAP_CONTENT,MATCH_PARENT);
        names.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        top.addView(names,new LinearLayout.LayoutParams(0,MATCH_PARENT,1));
        top.addView(actions,WRAP_CONTENT,MATCH_PARENT);
        root.addView(top,MATCH_PARENT,s.dp(66));
        discover=new Discover(this,lib,s,sheets);
        root.addView(discover.top,MATCH_PARENT,WRAP_CONTENT);

        filters = s.box(false);
        filters.setPadding(s.dp(18),0,s.dp(14),s.dp(8));
        folderButton = s.line("全部歌曲",14,s.accent,true);
        s.action(folderButton,null,12,() -> folders(null));
        filters.addView(folderButton,new LinearLayout.LayoutParams(0,s.dp(44),1));
        filters.addView(s.icon(R.drawable.ic_folder,"新建文件夹",s.accent,() -> createFolder(null)),s.dp(46),s.dp(44));
        root.addView(filters,MATCH_PARENT,WRAP_CONTENT);
        searchBar = s.box(false);
        search = new EditText(this);
        search.setTextSize(16);
        search.setHint("搜索歌名、艺人");
        search.setTextColor(s.text);
        search.setHintTextColor(s.muted);
        search.setSingleLine();
        search.setInputType(InputType.TYPE_CLASS_TEXT);
        search.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        search.setBackground(s.round(s.panel,15));
        search.setPadding(s.dp(16),0,s.dp(16),0);
        searchBar.setVisibility(View.GONE);
        search.setOnEditorActionListener((v, id, event) -> {
            if (id != EditorInfo.IME_ACTION_SEARCH) return false;
            hideKeyboard();
            return true;
        });
        search.addTextChangedListener(new TextWatcher() {
            @Override public void onTextChanged(CharSequence text, int start, int before, int after) {
                refreshRows();
                list.setSelection(0);
            }
            @Override public void beforeTextChanged(CharSequence t, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable e) {}
        });
        LinearLayout.LayoutParams searchParams = new LinearLayout.LayoutParams(MATCH_PARENT,s.dp(48));
        searchParams.setMargins(s.dp(18),0,s.dp(18),s.dp(8));
        searchBar.addView(search,new LinearLayout.LayoutParams(0,MATCH_PARENT,1));
        searchBar.addView(new View(this),s.dp(8),1);
        searchBar.addView(s.button("在线搜",true,() -> {
            String term=search.getText().toString().trim();
            go(DISCOVER,null);
            discover.enter(term);
        }),WRAP_CONTENT,MATCH_PARENT);
        root.addView(searchBar,searchParams);
        FrameLayout body = new FrameLayout(this);
        list = new ListView(this);
        list.setAdapter(adapter);
        list.setDivider(null);
        list.setDividerHeight(0);
        list.setVerticalScrollBarEnabled(false);
        list.setPadding(s.dp(8),s.dp(4),s.dp(8),s.dp(12));
        list.setClipToPadding(false);
        list.setSelector(android.R.color.transparent);
        body.addView(list,MATCH_PARENT,MATCH_PARENT);
        empty = new ScrollView(this);
        empty.setFillViewport(true);
        body.addView(empty,MATCH_PARENT,MATCH_PARENT);
        root.addView(body,new LinearLayout.LayoutParams(MATCH_PARENT,0,1));
        controls = new NowPlaying(this, s, sheets);
        root.addView(controls.bar,MATCH_PARENT,WRAP_CONTENT);
        root.addView(navigation(),MATCH_PARENT,s.dp(70));
        setContentView(root);
        refresh();
        updates.auto();
    }

    private void systemBars() {
        getWindow().setStatusBarColor(s.bg);
        getWindow().setNavigationBarColor(s.panel);
        if (s.light) getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((v, wi) -> {
                android.graphics.Insets in = wi.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                int side = Math.max(0,(v.getWidth() - s.dp(760)) / 2);
                v.setPadding(in.left + side,in.top,in.right + side,in.bottom);
                return wi;
            });
        }
    }

    private View navigation() {
        LinearLayout bottom = s.box(false);
        bottom.setPadding(s.dp(10),s.dp(5),s.dp(10),s.dp(5));
        bottom.setBackgroundColor(s.panel);
        for (int i=0; i<TITLES.length; i++) {
            int target = i;
            LinearLayout cell = nav[i] = s.box(true);
            cell.setGravity(Gravity.CENTER);
            navIcons[i] = s.image(ICONS[i],s.muted);
            navText[i] = s.line(TITLES[i],12,s.muted,false);
            navText[i].setPadding(0,s.dp(4),0,0);
            cell.addView(navIcons[i],s.dp(23),s.dp(23));
            cell.addView(navText[i],WRAP_CONTENT,WRAP_CONTENT);
            cell.setContentDescription(TITLES[i]);
            s.action(cell,null,18,() -> go(target,null));
            bottom.addView(cell,new LinearLayout.LayoutParams(0,MATCH_PARENT,1));
        }
        return bottom;
    }

    private final ServiceConnection service = new ServiceConnection() {
        @Override public void onServiceConnected(ComponentName name, IBinder binder) {
            player = ((Playback.LocalBinder)binder).get();
            player.listener = MainActivity.this::refresh;
            refresh();
        }
        @Override public void onServiceDisconnected(ComponentName name) {
            player = null;
            refresh();
        }
    };

    @Override protected void onStart() {
        super.onStart();
        lib.listener = this::refresh;
        bound = bindService(new Intent(this,Playback.class),service,BIND_AUTO_CREATE);
        refresh();
    }

    @Override protected void onStop() {
        lib.listener = null;
        controls.suspend();
        if (player != null) player.listener = null;
        if (bound) unbindService(service);
        bound = false;
        player = null;
        super.onStop();
    }

    @Override protected void onDestroy() {
        sheets.closeAll();
        super.onDestroy();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putInt("tab",tab);
        if (detail != null) state.putString("list",detail.id);
        if (folder != null) state.putString("folder",folder.id);
        super.onSaveInstanceState(state);
    }

    void go(int target, Library.Playlist playlist) {
        discover.blur();
        tab = target;
        detail = playlist;
        if (searchBar.getVisibility() == View.VISIBLE) toggleSearch();
        refresh();
        list.setSelection(0);
    }

    private void hideKeyboard() {
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(search.getWindowToken(),0);
    }

    private void toggleSearch() {
        if (searchBar.getVisibility() == View.VISIBLE) {
            hideKeyboard();
            searchBar.setVisibility(View.GONE);
            search.setText("");
        } else {
            searchBar.setVisibility(View.VISIBLE);
            search.requestFocus();
            search.post(() -> getSystemService(InputMethodManager.class).showSoftInput(search,0));
        }
        refreshHeader();
    }

    @Override public void onBackPressed() {
        if (searchBar.getVisibility() == View.VISIBLE) toggleSearch();
        else if (detail != null) go(LISTS,null);
        else if (tab != DISCOVER) go(DISCOVER,null);
        else if (discover.back()) return;
        else super.onBackPressed();
    }

    private void tool(int icon, String label, Runnable run) {
        actions.addView(s.icon(icon,label,s.text,run),s.dp(46),s.dp(48));
    }

    private boolean browsingLists() { return tab == LISTS && detail == null; }

    private void refreshHeader() {
        actions.removeAllViews();
        tools.removeAllViews();
        if (detail == null) {
            ImageView logo = s.image(R.drawable.logo,0);
            logo.setPadding(0,0,s.dp(11),0);
            tools.addView(logo,s.dp(45),s.dp(34));
        } else {
            tools.addView(s.icon(R.drawable.ic_back,"返回播放列表",s.text,() -> go(LISTS,null)),s.dp(40),s.dp(48));
        }
        heading.setText(tab==DISCOVER ? "声轨" : detail == null ? TITLES[tab] : detail.name);
        discover.top.setVisibility(tab==DISCOVER ? View.VISIBLE : View.GONE);
        filters.setVisibility(tab == MUSIC && (folder!=null || lib.localCount()!=0 || !lib.folders.isEmpty()) ? View.VISIBLE : View.GONE);
        folderButton.setText((folder == null ? "全部歌曲" : folder.name) + "  ▾");
        if (tab == DISCOVER) {
            tool(R.drawable.ic_download,"下载任务",discover::downloads);
            tool(R.drawable.ic_settings,"设置",this::settings);
        } else if (tab == MUSIC) {
            boolean searching = searchBar.getVisibility() == View.VISIBLE;
            tool(searching ? R.drawable.ic_close : R.drawable.ic_search,searching ? "结束搜索" : "搜索音乐",this::toggleSearch);
            if (lib.localCount()>0) tool(R.drawable.ic_plus, "导入音乐",this::importOptions);
            tool(R.drawable.ic_more,"设置",this::settings);
        } else if (browsingLists()) {
            if (!lib.lists.isEmpty()) tool(R.drawable.ic_plus,"新建播放列表",this::createList);
        } else if (detail != null) {
            tool(R.drawable.ic_more,"管理播放列表",this::manageList);
        } else if (player != null && !player.queue.isEmpty()) {
            tool(R.drawable.ic_more,"队列选项",this::queueOptions);
        }
    }

    private void refresh() {
        if (isDestroyed()) return;
        refreshHeader();
        refreshRows();
        for (int i=0;i<TITLES.length;i++) {
            boolean selected = tab == i;
            nav[i].setSelected(selected);
            navIcons[i].setColorFilter(selected ? s.accent : s.muted);
            navText[i].setTextColor(selected ? s.accent : s.muted);
        }
        controls.update(player);
    }

    private void refreshRows() {
        visible.clear();
        if (tab == DISCOVER) {
            discover.populate(visible);
        } else if (tab == MUSIC) {
            String q = search.getText().toString().trim().toLowerCase(Locale.ROOT);
            java.util.HashSet<String> ids = new java.util.HashSet<>();
            if (folder == unfiled) { for (Library.Playlist f : lib.folders) ids.addAll(f.ids); }
            else if (folder != null) ids.addAll(folder.ids);
            for (Library.Track t : lib.tracks.values()) {
                if (!t.local()) continue;
                if (folder == downloaded) { if (t.offline.isEmpty()) continue; }
                else if (folder != null && (folder == unfiled) == ids.contains(t.id)) continue;
                if (q.isEmpty() || (t.title + " " + t.artist).toLowerCase(Locale.ROOT).contains(q)) visible.add(t.id);
            }
        } else if (tab == QUEUE) {
            if (player != null) visible.addAll(player.queue);
        } else if (detail != null) visible.addAll(detail.ids);
        else for (Library.Playlist pl : lib.lists) visible.add(pl.id);
        count.setText(tab==DISCOVER ? "SOUNDTRACK" : lib.importing && tab == MUSIC ? "导入中…" : visible.isEmpty() ? "" : String.valueOf(visible.size()));
        count.setTextSize(tab==DISCOVER ? 11 : 13);
        count.setLetterSpacing(tab==DISCOVER ? .08f : 0);
        boolean showPlaceholder=visible.isEmpty() && tab!=DISCOVER;
        list.setVisibility(showPlaceholder ? View.GONE : View.VISIBLE);
        empty.setVisibility(showPlaceholder ? View.VISIBLE : View.GONE);
        if (showPlaceholder) showEmpty();
        adapter.notifyDataSetChanged();
    }

    private void showEmpty() {
        empty.removeAllViews();
        LinearLayout center = s.box(true);
        center.setGravity(Gravity.CENTER);
        center.setPadding(s.dp(24),s.dp(12),s.dp(24),s.dp(26));
        boolean wide = getResources().getConfiguration().screenHeightDp < 500;
        if (!wide) center.addView(s.record(),s.dp(194),s.dp(174));
        String title, description, primary;
        Runnable action;
        if (tab == MUSIC && lib.importing) {
            title = "正在读取音乐"; description = "导入完成后会自动显示在这里"; primary = null; action = null;
        } else if (tab==MUSIC && folder==downloaded && search.length()==0) {
            title="还没有下载"; description="在搜索结果的更多操作中选择「下载到本地音乐」。"; primary="去搜索";
            action=() -> go(DISCOVER,null);
        } else if (tab == MUSIC && folder != null && search.length()==0) {
            title = "文件夹是空的"; description = "在歌曲的更多操作里选择「移到文件夹」。"; primary = "查看全部歌曲";
            action = () -> selectFolder(null);
        } else if (tab == MUSIC && search.length()>0) {
            title = "没有匹配的歌曲"; description = "试试其他歌名或艺人"; primary = "清空搜索";
            action = () -> search.setText("");
        } else if (tab == MUSIC) {
            title = "从一首歌开始"; description = "选择手机里的音频，离线播放和整理歌单。"; primary = "选择音频";
            action = () -> choose(false);
        } else if (tab == QUEUE) {
            title = "播放队列是空的"; description = "选择一首歌，就可以开始播放。"; primary = "去本地音乐";
            action = () -> go(MUSIC,null);
        } else if (detail == null) {
            title = "还没有播放列表"; description = "把喜欢的歌放在一起，随时听。"; primary = "新建播放列表";
            action = this::createList;
        } else {
            title = "歌单里还没有歌"; description = "在本地音乐中，点曲目旁的 ＋ 加入。"; primary = "去本地音乐";
            action = () -> go(MUSIC,null);
        }
        TextView name = s.label(title,22,s.text,true);
        name.setGravity(Gravity.CENTER);
        name.setPadding(0,s.dp(wide?0:22),0,s.dp(10));
        center.addView(name);
        TextView note = s.label(description,14,s.muted,false);
        note.setGravity(Gravity.CENTER);
        note.setLineSpacing(s.dp(4),1);
        note.setPadding(0,0,0,s.dp(26));
        center.addView(note);
        if (primary != null) center.addView(s.button(primary,true,action),s.dp(168),s.dp(50));
        if (tab == MUSIC && lib.localCount()==0 && !lib.importing) {
            TextView folder = s.line("导入文件夹",14,s.accent,true);
            folder.setGravity(Gravity.CENTER);
            s.action(folder,null,16,() -> choose(true));
            center.addView(folder,s.dp(168),s.dp(52));
        }
        empty.addView(center,MATCH_PARENT,WRAP_CONTENT);
    }

    private void settings() {
        Sheets.Sheet menu = sheets.new Sheet("设置",true);
        menu.item(R.drawable.ic_palette,"外观",s.text,sheets::appearance);
        menu.item(R.drawable.ic_folder,"管理虚拟文件夹",s.text,() -> folders(null));
        menu.item(R.drawable.ic_search,"在线音源  ·  已选 "+lib.search.selected.size()+" 个",s.text,discover::sourcePicker);
        menu.item(R.drawable.ic_download,"下载任务与离线音乐",s.text,discover::downloads);
        menu.item(R.drawable.ic_import_file,"声轨软件更新  ·  v0.3.0",s.text,updates::settings);
        menu.show();
    }

    Playback playback() { return player; }
    void offline() { folder=downloaded; go(MUSIC,null); }
    void scrollTop() { list.setSelection(0); }

    private void selectFolder(Library.Playlist f) {
        folder = f;
        refresh();
        list.setSelection(0);
    }

    private void assign(Library.Track t, Library.Playlist target) {
        for (Library.Playlist f : lib.folders) f.ids.remove(t.id);
        if (target != unfiled) target.ids.add(t.id);
        lib.save();
        lib.toast("已移到「" + target.name + "」");
    }

    private void createFolder(Library.Track t) {
        sheets.editName(null,null,true,f -> {
            if (t == null) selectFolder(f);
            else assign(t,f);
        });
    }

    private void folders(Library.Track t) {
        Sheets.Sheet menu = sheets.new Sheet(t == null ? "虚拟文件夹" : "移到文件夹", true);
        menu.item(R.drawable.ic_plus,"新建文件夹",s.accent,() -> createFolder(t));
        if (t == null) menu.item(R.drawable.ic_music,"全部歌曲",s.text,() -> selectFolder(null));
        if (t == null) menu.item(R.drawable.ic_download,"已下载",s.text,this::offline);
        ArrayList<Library.Playlist> groups = new ArrayList<>(lib.folders);
        groups.add(0,unfiled);
        for (Library.Playlist f : groups) {
            boolean selected = t == null ? folder == f : f.ids.contains(t.id);
            menu.item(selected ? R.drawable.ic_check : R.drawable.ic_folder,f.name,selected ? s.accent : s.text,
                    () -> { if (t == null) selectFolder(f); else assign(t,f); });
        }
        if (t == null && folder != null && folder != unfiled && folder!=downloaded) {
            menu.item(R.drawable.ic_edit,"重命名当前文件夹",s.text,() -> sheets.editName(folder,null,true,this::selectFolder));
            menu.item(R.drawable.ic_remove,"删除当前文件夹",s.danger,() -> sheets.confirm("删除文件夹？",
                    "歌曲将回到未分类，原文件和歌单会保留。","删除",() -> {
                        lib.folders.remove(folder); folder = null; lib.save();
                    }));
        }
        menu.show();
    }

    void importOptions() {
        if (lib.importing) { lib.toast("正在导入，请稍候"); return; }
        Sheets.Sheet menu = sheets.new Sheet("导入音乐", true);
        menu.note("只读取你选择的音频或文件夹，保留原文件。");
        menu.item(R.drawable.ic_import_file,"选择音频（可多选）",s.text,() -> choose(false));
        menu.item(R.drawable.ic_folder,"导入文件夹",s.text,() -> choose(true));
        menu.show();
    }

    private void choose(boolean tree) {
        Intent intent = new Intent(tree ? Intent.ACTION_OPEN_DOCUMENT_TREE : Intent.ACTION_OPEN_DOCUMENT);
        if (!tree) {
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("audio/*");
            intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
        }
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try { startActivityForResult(intent,tree ? TREE : FILE); }
        catch (android.content.ActivityNotFoundException e) { lib.toast("当前系统未提供文件选择器"); }
    }

    @Override protected void onActivityResult(int code,int result,Intent data) {
        super.onActivityResult(code,result,data);
        if (result != RESULT_OK || data == null || (code != FILE && code != TREE)) return;
        LinkedHashSet<Uri> files = new LinkedHashSet<>();
        if (data.getData() != null) files.add(data.getData());
        if (data.getClipData() != null) for (int i=0;i<data.getClipData().getItemCount();i++) {
            Uri uri = data.getClipData().getItemAt(i).getUri();
            if (uri != null) files.add(uri);
        }
        lib.importSelection(new ArrayList<>(files), code == TREE);
    }

    private void createList() { sheets.playlistName(null,null,pl -> go(LISTS,pl)); }

    private void manageList() {
        Library.Playlist pl = detail;
        Sheets.Sheet menu = sheets.new Sheet(pl.name,true);
        menu.item(R.drawable.ic_edit,"重命名",s.text,() -> sheets.playlistName(pl,null,ignored -> refresh()));
        int pos=lib.lists.indexOf(pl);
        if (pos>0) menu.item(R.drawable.ic_up,"上移播放列表",s.text,() -> moveList(pl,-1));
        if (pos<lib.lists.size()-1) menu.item(R.drawable.ic_down,"下移播放列表",s.text,() -> moveList(pl,1));
        menu.item(R.drawable.ic_remove,"删除播放列表",s.danger,() -> sheets.confirm("删除播放列表？",
                "将删除「" + pl.name + "」及其中的记录，本地文件会保留。","删除列表",() -> {
                    lib.lists.remove(pl);
                    go(LISTS,null);
                    lib.save();
                }));
        menu.show();
    }

    private void moveList(Library.Playlist pl,int delta) {
        int index=lib.lists.indexOf(pl);
        if (index<0 || index+delta<0 || index+delta>=lib.lists.size()) return;
        java.util.Collections.swap(lib.lists,index,index+delta);
        lib.save();
        go(LISTS,null);
        list.setSelection(index+delta);
    }

    private void queueOptions() {
        Sheets.Sheet menu = sheets.new Sheet("播放队列",true);
        menu.item(R.drawable.ic_repeat,"播放模式",s.text,() -> controls.modes());
        menu.item(R.drawable.ic_remove,"清空队列",s.danger,() -> {
            if (player != null) player.clearQueue();
            lib.toast("已清空队列，保留当前播放");
        });
        menu.show();
    }

    void options(Library.Track track) {
        if (track==null) return;
        Sheets.Sheet menu = sheets.new Sheet(track.title,true);
        menu.note(track.subtitle());
        if (player != null && !player.queue.contains(track.id))
            menu.item(R.drawable.ic_queue,"添加到播放队列",s.text,() -> { if (player != null) player.enqueue(track.id); });
        if (track.local()) menu.item(R.drawable.ic_folder,"移到文件夹",s.text,() -> folders(track));
        if (player != null && !track.id.equals(player.current))
            menu.item(R.drawable.ic_next,"下一首播放",s.text,() -> { if (player != null) player.insertNext(track.id); });
        menu.item(R.drawable.ic_add,"添加至播放列表",s.text,() -> sheets.addToList(track));
        if (track.remote!=null) discover.trackActions(menu,track);
        if (detail != null && detail.ids.contains(track.id)) {
            Library.Playlist list=detail;
            menu.item(R.drawable.ic_remove,"移出播放列表",s.danger,() -> {
                list.ids.remove(track.id);
                lib.save();
            });
        } else if (tab == QUEUE) {
            menu.item(R.drawable.ic_remove,"移出队列",s.danger,() -> { if (player != null) player.remove(track.id); });
        } else if (tab==MUSIC && track.remote==null) {
            menu.item(R.drawable.ic_remove,"从曲库移除",s.danger,() -> sheets.confirm("从曲库移除？",
                    "「" + track.title + "」会从本应用的曲库、歌单和队列中移除，手机上的原文件会保留。","移除",() -> {
                        if (player != null) player.remove(track.id);
                        lib.forget(track);
                        if (lib.localCount()==0 && searchBar.getVisibility()==View.VISIBLE) toggleSearch();
                    }));
        }
        menu.show();
    }

    private void selectTrack(Library.Track t) {
        if (player == null) return;
        if (t.id.equals(player.current) && tab == QUEUE) controls.expand();
        else if (tab==DISCOVER) player.playOne(t.id);
        else player.playList(tab == QUEUE ? player.queue : visible, t.id,false);
    }

    private final class Rows extends BaseAdapter {
        private boolean header() { return tab==DISCOVER || (!browsingLists() && tab != QUEUE && !visible.isEmpty()); }
        private boolean footer() { return tab==DISCOVER && discover.more(); }
        @Override public int getCount() { return visible.size() + (header()?1:0) + (footer()?1:0); }
        @Override public Object getItem(int i) { return getItemViewType(i)!=0 ? null : visible.get(i-(header()?1:0)); }
        @Override public long getItemId(int i) { return i; }
        @Override public int getViewTypeCount() { return 4; }
        @Override public int getItemViewType(int i) {
            if (i==0 && header()) return tab==DISCOVER ? 2 : 1;
            return footer() && i==getCount()-1 ? 3 : 0;
        }
        @Override public View getView(int i,View recycled,ViewGroup group) {
            if (getItemViewType(i)==2) return discover.header();
            if (getItemViewType(i)==3) return discover.footer();
            if (i==0 && header()) return recycled == null ? playHeader() : recycled;
            TrackRow row = recycled == null ? new TrackRow() : (TrackRow)recycled;
            row.bind((String)getItem(i));
            return row;
        }
    }

    private View playHeader() {
        LinearLayout bar = s.box(false);
        bar.setPadding(s.dp(10),s.dp(4),s.dp(10),s.dp(14));
        TextView all = s.button("播放全部",true,() -> {
            if (player != null && !visible.isEmpty()) player.playList(visible,visible.get(0),false);
        });
        TextView shuffle = s.button("随机播放",false,() -> {
            if (player != null && !visible.isEmpty()) player.playList(visible,visible.get(0),true);
        });
        bar.addView(all,new LinearLayout.LayoutParams(0,s.dp(46),1));
        bar.addView(new View(this),s.dp(12),1);
        bar.addView(shuffle,new LinearLayout.LayoutParams(0,s.dp(46),1));
        return bar;
    }

    private final class TrackRow extends LinearLayout {
        final ImageView art;
        final TextView title, sub;
        final ImageButton add, more;
        String key;

        TrackRow() {
            super(MainActivity.this);
            setGravity(Gravity.CENTER_VERTICAL);
            setPadding(s.dp(10),s.dp(10),s.dp(2),s.dp(10));
            setMinimumHeight(s.dp(72));
            art = s.image(R.drawable.ic_music,s.accent);
            art.setPadding(s.dp(10),s.dp(10),s.dp(10),s.dp(10));
            art.setBackground(s.round(s.raised,13));
            addView(art,s.dp(48),s.dp(48));
            LinearLayout text = s.box(true);
            text.setPadding(s.dp(13),0,s.dp(4),0);
            title = s.line("",16,s.text,true);
            sub = s.line("",12.5f,s.muted,false);
            sub.setPadding(0,s.dp(5),0,0);
            text.addView(title,MATCH_PARENT,WRAP_CONTENT);
            text.addView(sub,MATCH_PARENT,WRAP_CONTENT);
            addView(text,new LinearLayout.LayoutParams(0,WRAP_CONTENT,1));
            add = s.icon(R.drawable.ic_plus,"添加至播放列表",s.accent,() -> sheets.addToList(lib.tracks.get(key)));
            more = s.icon(R.drawable.ic_more,"更多操作",s.muted,() -> {
                if (browsingLists()) {
                    Library.Playlist pl = lib.find(key);
                    if (pl != null && !pl.ids.isEmpty() && player != null) player.playList(pl.ids,pl.ids.get(0),false);
                } else options(lib.tracks.get(key));
            });
            addView(add,s.dp(46),s.dp(48));
            addView(more,s.dp(46),s.dp(48));
        }

        void bind(String id) {
            key = id;
            boolean playlist = browsingLists();
            boolean active = !playlist && player != null && key.equals(player.current);
            title.setTextColor(active ? s.accent : s.text);
            sub.setTextColor(s.muted);
            setOnLongClickListener(null);
            add.setVisibility(playlist ? GONE : VISIBLE);
            more.setImageResource(playlist ? R.drawable.ic_play : R.drawable.ic_more);
            more.setContentDescription(playlist ? "播放整个列表" : "更多操作");
            more.setVisibility(VISIBLE);
            if (playlist) {
                Library.Playlist pl = lib.find(key);
                if (pl == null) return;
                art.setTag(null);
                art.setImageResource(R.drawable.ic_lists);
                art.setPadding(s.dp(11),s.dp(11),s.dp(11),s.dp(11));
                art.setColorFilter(s.accent);
                art.setBackground(s.round(s.tint,13));
                if (!pl.ids.isEmpty()) Artwork.bind(art,lib.tracks.get(pl.ids.get(0)),s,13);
                title.setText(pl.name);
                sub.setText(pl.ids.size() + " 首");
                if (pl.ids.isEmpty()) more.setVisibility(GONE);
                s.action(this,null,16,() -> go(LISTS,pl));
                setOnLongClickListener(v -> { go(LISTS,pl); manageList(); return true; });
            } else {
                Library.Track t = lib.tracks.get(key);
                if (t == null) return;
                Artwork.bind(art,t,s,12);
                title.setText(t.title);
                if (player!=null && key.equals(player.failedId)) {
                    sub.setTextColor(s.danger);
                    sub.setText(player.failureMessage+" · 点按重试");
                } else sub.setText(t.subtitle());
                s.action(this,active ? s.round(s.tint,16) : null,16,() -> selectTrack(t));
                setOnLongClickListener(v -> { options(t); return true; });
            }
        }
    }
}

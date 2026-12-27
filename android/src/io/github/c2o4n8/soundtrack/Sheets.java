package io.github.c2o4n8.soundtrack;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.function.Consumer;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

/** App-themed Android dialogs and bottom sheets. */
final class Sheets {
    private final MainActivity host;
    private final Skin s;
    private final Library lib;
    private final ArrayList<Dialog> open = new ArrayList<>();

    Sheets(MainActivity activity, Skin skin) {
        host = activity;
        s = skin;
        lib = (Library)host.getApplication();
    }

    void closeAll() {
        for (Dialog d : new ArrayList<>(open)) d.dismiss();
        open.clear();
    }

    void closed(Dialog dialog) { open.remove(dialog); }

    final class Sheet {
        final Dialog dialog = new Dialog(host, android.R.style.Theme_Material_Dialog_NoActionBar);
        final LinearLayout content = s.box(true);
        final TextView title;
        final boolean bottom;

        Sheet(String name, boolean bottom) {
            this.bottom = bottom;
            dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            dialog.setCanceledOnTouchOutside(true);
            Window window = dialog.getWindow();
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            window.setDimAmount(.55f);
            window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            ScrollView scroll = new ScrollView(host);
            scroll.setBackground(s.round(s.panel, 24));
            scroll.setVerticalScrollBarEnabled(false);
            scroll.addView(content, new ScrollView.LayoutParams(MATCH_PARENT, WRAP_CONTENT));
            content.setPadding(s.dp(14),s.dp(12),s.dp(14),s.dp(18));
            LinearLayout top = s.box(false);
            title = s.label(name,19,s.text,true);
            title.setMaxLines(2);
            title.setPadding(s.dp(8),0,0,0);
            top.addView(title, new LinearLayout.LayoutParams(0,WRAP_CONTENT,1));
            top.addView(s.icon(R.drawable.ic_close,"关闭",s.muted,dialog::dismiss),s.dp(46),s.dp(46));
            content.addView(top,MATCH_PARENT,WRAP_CONTENT);
            dialog.setContentView(scroll);
            dialog.setOnDismissListener(ignored -> open.remove(dialog));
        }

        void show() {
            if (host.isFinishing() || host.isDestroyed()) return;
            open.add(dialog);
            dialog.show();
            Window window = dialog.getWindow();
            int width = host.getWindow().getDecorView().getWidth();
            if (width <= 0) width = host.getResources().getDisplayMetrics().widthPixels;
            window.setLayout(Math.min(width-s.dp(28), s.dp(bottom ? 480 : 390)), WRAP_CONTENT);
            window.setGravity(bottom ? Gravity.BOTTOM : Gravity.CENTER);
            if (bottom) {
                WindowManager.LayoutParams lp = window.getAttributes();
                lp.y = s.dp(12);
                window.setAttributes(lp);
            }
        }

        void note(String message) {
            TextView t = s.label(message,14,s.muted,false);
            t.setLineSpacing(s.dp(4),1f);
            t.setPadding(s.dp(8),s.dp(1),s.dp(8),s.dp(14));
            content.addView(t,MATCH_PARENT,WRAP_CONTENT);
        }

        LinearLayout item(int icon, String text, int color, Runnable action) {
            LinearLayout row = s.box(false);
            row.setMinimumHeight(s.dp(54));
            row.setPadding(s.dp(10),s.dp(6),s.dp(10),s.dp(6));
            ImageView i = s.image(icon, color);
            row.addView(i,s.dp(22),s.dp(22));
            TextView label = s.line(text,15,color,false);
            label.setPadding(s.dp(16),0,s.dp(6),0);
            row.addView(label,new LinearLayout.LayoutParams(0, WRAP_CONTENT,1));
            if (action != null) s.action(row,null,15,() -> { dialog.dismiss(); action.run(); });
            content.addView(row,MATCH_PARENT,WRAP_CONTENT);
            return row;
        }

        TextView buttons(String positive, boolean danger, Runnable action) {
            LinearLayout actions = s.box(false);
            actions.setPadding(s.dp(6),s.dp(14),s.dp(6),0);
            actions.setGravity(Gravity.END);
            TextView cancel = s.button("取消",false,dialog::dismiss);
            actions.addView(cancel,WRAP_CONTENT,WRAP_CONTENT);
            TextView submit = s.button(positive,true,action);
            if (danger) {
                s.action(submit,s.round(0xffb82242,15),15,action);
                submit.setTextColor(Color.WHITE);
            }
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(WRAP_CONTENT,WRAP_CONTENT);
            lp.leftMargin = s.dp(10);
            actions.addView(submit,lp);
            content.addView(actions,MATCH_PARENT,WRAP_CONTENT);
            return submit;
        }
    }

    void confirm(String title, String body, String label, Runnable action) {
        Sheet sheet = new Sheet(title,false);
        sheet.note(body);
        sheet.buttons(label,true,() -> { sheet.dialog.dismiss(); action.run(); });
        sheet.show();
    }

    void playlistName(Library.Playlist original, Library.Track first, Consumer<Library.Playlist> done) {
        editName(original,first,false,done);
    }
    void editName(Library.Playlist original, Library.Track first, boolean folder, Consumer<Library.Playlist> done) {
        String type = folder ? "文件夹" : "播放列表";
        Sheet sheet = new Sheet((original == null ? "新建" : "重命名") + type,false);
        if (folder) sheet.note("只在声轨内分类，原文件位置保持不变。");
        if (first != null) sheet.note("将加入「" + first.title + "」");
        EditText edit = new EditText(host);
        edit.setHint("输入" + type + "名称");
        edit.setTextColor(s.text);
        edit.setHintTextColor(s.muted);
        edit.setHighlightColor(s.tint);
        edit.setTextSize(16);
        edit.setSingleLine();
        edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        edit.setImeOptions(EditorInfo.IME_ACTION_DONE);
        edit.setBackground(s.round(s.bg,13));
        edit.setPadding(s.dp(14),s.dp(14),s.dp(14),s.dp(14));
        edit.setSelectAllOnFocus(true);
        edit.setText(original == null ? "" : original.name);
        sheet.content.addView(edit,MATCH_PARENT,WRAP_CONTENT);
        TextView error = s.label("",12,s.muted,false);
        error.setPadding(s.dp(8),s.dp(8),s.dp(8),0);
        sheet.content.addView(error,MATCH_PARENT,WRAP_CONTENT);
        TextView submit = sheet.buttons(original != null ? "保存" : first != null ? "新建并加入" : "新建",false,() -> {
            String name = edit.getText().toString().trim();
            sheet.dialog.dismiss();
            if (original != null) {
                original.name = name;
                lib.save();
                done.accept(original);
            } else if (folder) {
                Library.Playlist f = new Library.Playlist(java.util.UUID.randomUUID().toString(),name);
                lib.folders.add(f);
                lib.save();
                done.accept(f);
            } else done.accept(lib.create(name,first));
        });
        Runnable validate = () -> {
            String name = edit.getText().toString().trim();
            int length = name.codePointCount(0,name.length());
            boolean conflict = false;
            for (Library.Playlist list : folder ? lib.folders : lib.lists)
                if (list != original && list.name.equals(name)) conflict = true;
            if (folder && (name.equals("全部歌曲") || name.equals("未分类"))) conflict = true;
            boolean valid = length > 0 && length <= 60 && !conflict && (original == null || !original.name.equals(name));
            submit.setEnabled(valid);
            submit.setAlpha(valid ? 1f : .45f);
            error.setText(conflict ? "已有同名" + type : length > 60 ? "名称最多 60 个字" : length + " / 60");
            error.setTextColor(conflict || length > 60 ? s.danger : s.muted);
        };
        edit.addTextChangedListener(new TextWatcher() {
            @Override public void onTextChanged(CharSequence t, int start, int before, int count) { validate.run(); }
            @Override public void beforeTextChanged(CharSequence t, int start, int count, int after) {}
            @Override public void afterTextChanged(Editable t) {}
        });
        edit.setOnEditorActionListener((v, id, event) -> {
            if (id != EditorInfo.IME_ACTION_DONE) return false;
            if (submit.isEnabled()) submit.performClick();
            return true;
        });
        validate.run();
        sheet.dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE |
                WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        sheet.show();
        edit.requestFocus();
        edit.selectAll();
    }

    void addToList(Library.Track track) {
        if (track == null) return;
        Sheet sheet = new Sheet("添加至播放列表", true);
        sheet.note(track.title + "  ·  " + track.artist);
        LinearLayout create = sheet.item(R.drawable.ic_plus, "新建播放列表并加入", s.accent, null);
        s.action(create, s.round(s.tint, 14),14,() -> {
            sheet.dialog.hide();
            playlistName(null, track, list -> { sheet.dialog.dismiss(); lib.toast("已加入「" + list.name + "」"); });
            Dialog editor = open.get(open.size() - 1);
            editor.setOnDismissListener(d -> {
                open.remove(d);
                if (open.contains(sheet.dialog) && !host.isFinishing() && !host.isDestroyed()) sheet.dialog.show();
            });
        });
        for (Library.Playlist list : lib.lists) {
            boolean added = list.ids.contains(track.id);
            LinearLayout row = sheet.item(R.drawable.ic_lists,list.name,added ? s.muted : s.text,
                    added ? null : () -> {
                        if (!list.ids.contains(track.id)) list.ids.add(track.id);
                        lib.save();
                        lib.toast("已加入「" + list.name + "」");
                    });
            row.addView(s.line(added ? "✓ 已加入" : list.ids.size()+" 首",13,added ? s.accent : s.muted,false));
        }
        sheet.show();
    }

    void appearance() {
        Sheet sheet = new Sheet("外观",true);
        for (int index=0; index<Skin.NAMES.length; index++) {
            int value = index;
            Skin palette = new Skin(host,index);
            LinearLayout row = sheet.item(R.drawable.ic_palette, Skin.NAMES[index], s.text, () -> {
                if (value == s.index) return;
                lib.prefs.edit().putInt("theme",value).apply();
                host.recreate();
            });
            View sample = new View(host);
            sample.setBackground(palette.gradient(8));
            row.addView(sample,s.dp(46),s.dp(22));
            if (index == s.index) {
                row.addView(s.image(R.drawable.ic_check,s.accent),s.dp(24),s.dp(24));
                row.setBackground(s.round(s.tint,14));
            }
        }
        sheet.show();
    }
}

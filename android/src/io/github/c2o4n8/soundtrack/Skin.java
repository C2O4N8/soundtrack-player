package io.github.c2o4n8.soundtrack;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

final class Skin {
    static final String[] NAMES = {"星夜紫", "经典黑", "经典白", "深海蓝", "森野绿", "落日橙"};
    private static final int[][] COLORS = {
        {0xff151126,0xff211b36,0xff31284b,0xfff6f2ff,0xffb7adcf,0xffc8aaff,0xffecaaf3},
        {0xff0a0a0b,0xff18181a,0xff28282c,0xfff9f9fa,0xffb5b5bc,0xfff8f8ff,0xffc9c9d3},
        {0xfff6f7fb,0xffffffff,0xffe9edf8,0xff182034,0xff56617c,0xff6545cb,0xff9540ac},
        {0xff07192a,0xff0e253b,0xff17354e,0xffe7f8ff,0xffa3c5d9,0xff8bdfff,0xff78b3ff},
        {0xff081912,0xff10261c,0xff1a3529,0xffeefbf4,0xffa3c8b4,0xffa2edbb,0xff65d9b8},
        {0xff211211,0xff301c19,0xff412822,0xfffff2ea,0xffe4b9a4,0xffffc487,0xffff9188}
    };
    final Context c;
    final int index, bg, panel, raised, text, muted, accent, second, onAccent, danger, tint;
    final boolean light;
    final float density;

    Skin(Context context, int theme) {
        c = context;
        density = c.getResources().getDisplayMetrics().density;
        index = theme >= 0 && theme < COLORS.length ? theme : 0;
        int[] p = COLORS[index];
        bg=p[0]; panel=p[1]; raised=p[2]; text=p[3]; muted=p[4]; accent=p[5]; second=p[6];
        light = index == 2;
        onAccent = light ? Color.WHITE : 0xff171222;
        danger = light ? 0xffae2041 : 0xffffa1a9;
        tint = (accent & 0x00ffffff) | 0x22000000;
    }

    int dp(int v) { return Math.round(density * v); }

    GradientDrawable round(int color, int radius) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(radius));
        return bg;
    }

    GradientDrawable gradient(int radius) {
        GradientDrawable bg = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{accent, second});
        bg.setCornerRadius(dp(radius));
        return bg;
    }

    void action(View v, Drawable fill, int radius, Runnable onClick) {
        v.setBackground(new RippleDrawable(ColorStateList.valueOf(tint), fill, round(Color.WHITE, radius)));
        v.setFocusable(true);
        v.setOnClickListener(view -> onClick.run());
    }

    LinearLayout box(boolean vertical) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(vertical ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        l.setGravity(vertical ? Gravity.START : Gravity.CENTER_VERTICAL);
        return l;
    }

    TextView label(String s, float size, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextColor(color);
        t.setTextSize(size);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setIncludeFontPadding(false);
        if (bold) t.setTypeface(Typeface.create("sans-serif-medium", size >= 18 ? Typeface.BOLD : Typeface.NORMAL));
        return t;
    }

    TextView line(String s, float size, int color, boolean bold) {
        TextView t = label(s, size, color, bold);
        t.setSingleLine();
        t.setEllipsize(TextUtils.TruncateAt.END);
        return t;
    }

    TextView button(String s, boolean primary, Runnable click) {
        TextView t = line(s, 14, primary ? onAccent : text, true);
        t.setGravity(Gravity.CENTER);
        action(t, primary ? gradient(15) : round(raised, 15), 15, click);
        t.setPadding(dp(16), 0, dp(16), 0);
        t.setMinHeight(dp(46));
        return t;
    }

    ImageView image(int id, int color) {
        ImageView i = new ImageView(c);
        i.setImageResource(id);
        if (color != 0) i.setColorFilter(color);
        i.setScaleType(ImageView.ScaleType.FIT_CENTER);
        i.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return i;
    }

    ImageButton icon(int id, String desc, int color, Runnable click) {
        ImageButton i = new ImageButton(c);
        i.setImageResource(id);
        i.setContentDescription(desc);
        i.setColorFilter(color);
        action(i, null, 24, click);
        i.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        i.setPadding(dp(9),dp(9),dp(9),dp(9));
        return i;
    }

    /** The desktop vinyl motif, drawn at the device's own resolution. */
    View record() {
        return new View(c) {
            final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(Canvas canvas) {
                float scale = Math.min(getWidth()/220f, getHeight()/192f);
                canvas.save();
                canvas.translate((getWidth()-220*scale)/2f, (getHeight()-192*scale)/2f);
                canvas.scale(scale,scale);
                pen.setColor(tint);
                canvas.drawCircle(102,96,94,pen);
                pen.setColor(Color.WHITE);
                pen.setShader(new LinearGradient(25,20,169,155,new int[]{0xff312f43,0xff4b485e,
                        0xff181722,0xff37374a,0xff13121e},null, Shader.TileMode.CLAMP));
                canvas.drawCircle(102,96,82,pen);
                pen.setShader(null);
                pen.setStyle(Paint.Style.STROKE);
                pen.setStrokeWidth(1);
                pen.setColor(0x24ffffff);
                for (int r=39; r<82; r+=4) canvas.drawCircle(102,96,r,pen);
                pen.setStyle(Paint.Style.FILL);
                pen.setColor(Color.WHITE);
                pen.setShader(new LinearGradient(80,63,134,121,accent,second,Shader.TileMode.CLAMP));
                canvas.drawCircle(102,96,33,pen);
                pen.setShader(null);
                pen.setColor(0xff211b36);
                canvas.drawCircle(102,96,6,pen);
                pen.setStrokeCap(Paint.Cap.ROUND);
                pen.setColor(muted);
                pen.setStrokeWidth(5);
                canvas.drawLine(192,34,192,103,pen);
                canvas.drawLine(192,103,161,143,pen);
                pen.setStrokeWidth(13);
                canvas.drawLine(171,130,157,148,pen);
                canvas.drawCircle(192,34,12,pen);
                pen.setColor(panel);
                canvas.drawCircle(192,34,5,pen);
                canvas.restore();
            }
        };
    }
}

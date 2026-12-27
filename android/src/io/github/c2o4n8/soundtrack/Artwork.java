package io.github.c2o4n8.soundtrack;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;
import android.media.MediaMetadataRetriever;
import android.net.Uri;
import android.util.LruCache;
import android.widget.ImageView;

import java.util.Collections;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** Bounded, shared artwork cache. Imported documents are never sent to a network service. */
final class Artwork {
    private static final int[][] TONES={
            {0xff393090,0xff916be5,0xffffabb0},{0xff073650,0xff268da1,0xffffe9b0},
            {0xff482557,0xffed7165,0xffffd494},{0xff172862,0xff536cb6,0xffa8eaf3},
            {0xff284553,0xff529880,0xffd5f7a3},{0xff3a2156,0xff804e9f,0xfff196c3}
    };
    private static final LruCache<String,Bitmap> cache=new LruCache<String,Bitmap>(8192) {
        @Override protected int sizeOf(String k,Bitmap b) {return Math.max(1,b.getByteCount()/1024);}
    };
    private static final LruCache<String,Boolean> absent=new LruCache<>(240);
    private static final ThreadPoolExecutor worker=new ThreadPoolExecutor(2,2,20,TimeUnit.SECONDS,
            new ArrayBlockingQueue<>(24),new ThreadPoolExecutor.DiscardOldestPolicy());

    static void bind(ImageView v,Library.Track t,Skin skin,int radius) {
        if (t==null) return;
        String key=t.id;
        v.setPadding(0,0,0,0);
        v.clearColorFilter();
        v.setScaleType(ImageView.ScaleType.CENTER_CROP);
        v.setBackground(skin.round(skin.raised,radius));
        v.setClipToOutline(true);
        Bitmap current=cache.get(key);
        if (current!=null) { v.setTag(key); v.setImageBitmap(current); return; }
        if (key.equals(v.getTag())) return;
        v.setTag(key);
        String fallback="art:"+Math.floorMod(t.title.hashCode(),48);
        Bitmap cover=cache.get(fallback);
        if (cover==null) { cover=landscape(t.title.hashCode()); cache.put(fallback,cover); }
        v.setImageBitmap(cover);
        if (absent.get(key)!=null || (t.remote!=null && t.remote.art.isEmpty())) return;
        Library lib=(Library)v.getContext().getApplicationContext();
        worker.execute(() -> {
            if (absent.get(key)!=null) return;
            Bitmap hit=cache.get(key);
            if (hit==null) {
                try {
                    byte[] encoded;
                    if (t.remote!=null) {
                        encoded=Online.bytes(Online.open(t.remote.art,Collections.singletonMap("Accept","image/*"),false),3*1024*1024);
                    } else {
                        MediaMetadataRetriever reader=new MediaMetadataRetriever();
                        try { reader.setDataSource(lib,Uri.parse(t.id)); encoded=reader.getEmbeddedPicture(); }
                        finally { reader.release(); }
                    }
                    if (encoded!=null && encoded.length<8*1024*1024) {
                        BitmapFactory.Options opts=new BitmapFactory.Options();
                        opts.inJustDecodeBounds=true;
                        BitmapFactory.decodeByteArray(encoded,0,encoded.length,opts);
                        opts.inJustDecodeBounds=false;
                        opts.inSampleSize=1;
                        while (Math.max(opts.outHeight,opts.outWidth)/opts.inSampleSize>640) opts.inSampleSize*=2;
                        hit=BitmapFactory.decodeByteArray(encoded,0,encoded.length,opts);
                    }
                } catch(Exception ignored) { /* Keep the generated cover. */ }
                if (hit==null) { absent.put(key,true); return; }
                cache.put(key,hit);
            }
            Bitmap ready=hit;
            lib.main.post(() -> { if (key.equals(v.getTag())) v.setImageBitmap(ready); });
        });
    }

    private static Bitmap landscape(int seed) {
        int[] ink=TONES[Math.floorMod(seed,TONES.length)];
        Bitmap image=Bitmap.createBitmap(320,320,Bitmap.Config.ARGB_8888);
        Canvas canvas=new Canvas(image);
        Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setShader(new LinearGradient(0,0,200,270,ink,null,Shader.TileMode.CLAMP));
        canvas.drawRect(0,0,320,320,p);
        java.util.Random rng=new java.util.Random(seed);
        p.setShader(null);
        p.setColor(0xafffffe3);
        canvas.drawCircle(85+rng.nextInt(150),94+rng.nextInt(55),40+rng.nextInt(31),p);
        for (int i=0;i<5;i++) {
            Path layer=new Path();
            layer.moveTo(0,320);
            double phase=rng.nextDouble()*Math.PI;
            for (int x=0;x<=320;x+=4) {
                double y=165+25*i+Math.sin(x/62.0+phase+2*i)*30+Math.cos(x/23.0+phase)*5;
                layer.lineTo(x,(float)y);
            }
            layer.lineTo(320,320);
            p.setColor(ink[0]);p.setAlpha(80+i*37);
            canvas.drawPath(layer,p);
        }
        p.setColor(Color.WHITE);p.setAlpha(155);
        for(int i=0;i<22;i++) canvas.drawCircle(rng.nextInt(320),rng.nextInt(94),1+rng.nextFloat(),p);
        return image;
    }
}

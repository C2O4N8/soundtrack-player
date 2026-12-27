package io.github.c2o4n8.soundtrack;

import android.net.Uri;
import android.text.Html;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.CookieManager;
import java.net.CookiePolicy;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Native Android index and on-demand reader. Keep site sessions in memory only. */
final class Online {
    enum Source {
        BILI("B 站","视频音频 · 支持 BV 号与分 P","https://www.bilibili.com/"),
        NETEASE("网易云音乐","公开可播曲目","https://music.163.com/"),
        KUGOU("酷狗音乐","公开可播曲目","https://www.kugou.com/"),
        XIMALAYA("喜马拉雅","免费声音与节目","https://m.ximalaya.com/"),
        APPLE("Apple Music","官方试听",""),
        DEEZER("Deezer","官方试听",""),
        PODCAST("苹果播客","公开播客单集",""),
        COMMONS("维基共享","开放音频与自然录音","");
        final String name, note, referer;
        Source(String name,String note,String referer) {
            this.name=name; this.note=note; this.referer=referer;
        }
        boolean sample() { return this==APPLE || this==DEEZER; }
    }

    // Only stable IDs, artwork and public episode/file references enter the library.
    // Expiring stream links are obtained again on play, never saved in a playlist.
    static final class Origin {
        final Source source;
        final String key, art, reference;
        Origin(Source s, String key, String art, String reference) {
            this.source=s; this.key=key; this.art=secure(art); this.reference=reference;
        }
        Origin(JSONObject o) throws JSONException {
            this(Source.valueOf(o.getString("site")),o.getString("key"),o.optString("art"),o.optString("ref"));
        }
        JSONObject json() throws JSONException {
            return new JSONObject().put("site",source.name()).put("key",key).put("art",art).put("ref",reference);
        }
        String id() { return "online:" + source.name() + ":" + key; }
        String label() { return source.name + (source.sample() ? " · 试听" : ""); }
        String page() {
            String id=Uri.encode(key);
            switch (source) {
                case BILI:
                    String part=reference.matches("[0-9]+")?"?p="+reference:"";
                    return "https://www.bilibili.com/video/"+Uri.encode(key.split("/",2)[0])+"/"+part;
                case NETEASE: return "https://music.163.com/song?id="+id;
                case KUGOU: return "https://www.kugou.com/song/#hash="+id;
                case XIMALAYA: return "https://www.ximalaya.com/sound/"+id;
                case APPLE: return "https://music.apple.com/us/song/"+id;
                case DEEZER: return "https://www.deezer.com/track/"+id;
                case COMMONS: return "https://commons.wikimedia.org/?curid="+id;
                default: return "";
            }
        }
    }

    static final class Stream {
        final String url, ext;
        final Map<String,String> headers;
        Stream(Source s,String url,String fallback) throws IOException {
            this.url=secure(url);
            if (this.url.isEmpty()) throw new IOException("平台未提供公开播放地址");
            String path=Uri.parse(this.url).getLastPathSegment();
            String type=path==null?"":path.substring(path.lastIndexOf('.')+1).toLowerCase(Locale.ROOT);
            ext=type.matches("mp3|wav|flac|ogg|opus|aac|m4a") ? type : fallback;
            headers=new HashMap<>();
            headers.put("User-Agent",AGENT);
            headers.put("Accept-Encoding","identity");
            if (!s.referer.isEmpty()) headers.put("Referer",s.referer);
        }

        HttpURLConnection connect(long position) throws IOException {
            Map<String,String> request=new HashMap<>(headers);
            if (position>0) request.put("Range","bytes="+position+"-");
            HttpURLConnection c=open(url,request,false);
            String type=c.getContentType();
            if (type!=null && (type.startsWith("text/") || type.contains("json") || type.contains("html"))) {
                c.disconnect();
                throw new IOException("平台没有返回音频");
            }
            return c;
        }
    }
    private static final String AGENT="Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36";
    private static final String BAPI="https://api.bilibili.com/x/";
    private static final Pattern BV=Pattern.compile("(?:^|/)(BV[a-zA-Z0-9]{10})(?=$|[/?#\\s])");
    private static final CookieManager session=new CookieManager(null,CookiePolicy.ACCEPT_ORIGINAL_SERVER);
    private static volatile boolean started;
    private static final int LIMIT=20;

    private static String secure(String raw) {
        if (raw==null) return "";
        raw=raw.trim();
        if (raw.startsWith("//")) raw="https:"+raw;
        if (raw.startsWith("http://")) raw="https://"+raw.substring(7);
        try {
            URI u=URI.create(raw);
            if (!"https".equals(u.getScheme()) || u.getHost()==null || u.getUserInfo()!=null
                    || (u.getPort()!=-1 && u.getPort()!=443)) return "";
            String host=u.getHost().toLowerCase(Locale.ROOT);
            if (!host.contains(".") || host.matches("[\\d.]+") || host.contains(":")
                    || host.endsWith(".local") || host.endsWith(".localhost")) return "";
            return raw;
        } catch (IllegalArgumentException bad) { return ""; }
    }

    /** Limit redirects and never forward site cookies to an audio host. */
    static HttpURLConnection open(String url,Map<String,String> headers,boolean cookies) throws IOException {
        for (int i=0;i<6;i++) {
            String target=secure(url);
            if (target.isEmpty()) throw new IOException("地址不可用");
            URI uri=URI.create(target);
            HttpURLConnection c=(HttpURLConnection)new URL(target).openConnection();
            c.setConnectTimeout(6500);
            c.setReadTimeout(14000);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            for (Map.Entry<String,String> h:headers.entrySet()) c.setRequestProperty(h.getKey(),h.getValue());
            boolean site=cookies && uri.getHost().endsWith(".bilibili.com");
            if (site) for (Map.Entry<String,List<String>> h:session.get(uri,Collections.emptyMap()).entrySet())
                for (String v:h.getValue()) c.addRequestProperty(h.getKey(),v);
            try {
                int code=c.getResponseCode();
                if (site) session.put(uri,c.getHeaderFields());
                if (code>=200 && code<300) return c;
                if (code==401 || code==403) throw new IOException("平台拒绝访问（"+code+"）");
                String next=c.getHeaderField("Location");
                if (code<300 || code>=400 || next==null) throw new IOException("平台响应 "+code);
                url=uri.resolve(next).toString();
            } catch (IOException|RuntimeException e) { c.disconnect(); throw e; }
            c.disconnect();
        }
        throw new IOException("重定向次数过多");
    }

    static byte[] bytes(HttpURLConnection c, int limit) throws IOException {
        try (InputStream in=c.getInputStream(); ByteArrayOutputStream out=new ByteArrayOutputStream()) {
            byte[] buf=new byte[16384];
            int n;
            while ((n=in.read(buf))!=-1) {
                if (Thread.currentThread().isInterrupted()) throw new IOException("已取消");
                if (out.size()+n>limit) throw new IOException("响应过大");
                out.write(buf,0,n);
            }
            return out.toByteArray();
        } finally { c.disconnect(); }
    }

    private static JSONObject get(Source src,String url) throws Exception {
        if (Thread.currentThread().isInterrupted()) throw new IOException("已取消");
        Map<String,String> h=new HashMap<>();
        h.put("User-Agent",src.referer.isEmpty()?
                "Soundtrack/0.3 (https://github.com/C2O4N8/soundtrack-player)":AGENT);
        if (!src.referer.isEmpty()) h.put("Referer",src.referer);
        if (src==Source.BILI && !started) {
            synchronized (session) {
                if (!started) {
                    try { open(src.referer,h,true).disconnect(); } catch(IOException ignored) {}
                    started=true;
                }
            }
        }
        h.put("Accept","application/json");
        HttpURLConnection c=open(url,h,src==Source.BILI);
        String type=c.getContentType();
        if (type!=null && type.startsWith("audio/")) { c.disconnect(); throw new IOException("索引不可用"); }
        JSONObject result=new JSONObject(new String(bytes(c,4*1024*1024),StandardCharsets.UTF_8));
        if (src==Source.BILI && result.optInt("code",-1)!=0)
            throw new IOException("B 站返回 "+result.optInt("code"));
        if (result.has("error") && src==Source.DEEZER) throw new IOException("平台暂不可用");
        return result;
    }

    static String problem(Exception e) {
        if (e instanceof java.net.SocketTimeoutException) return "连接超时";
        if (e instanceof java.net.UnknownHostException || e instanceof java.net.ConnectException) return "无法连接，请检查网络";
        if (e instanceof javax.net.ssl.SSLException) return "安全连接失败";
        if (e.getClass()==IOException.class && e.getMessage()!=null && e.getMessage().length()<=32) return e.getMessage();
        return "平台暂时不可用";
    }

    private static String clean(String text) {
        return Html.fromHtml(text,Html.FROM_HTML_MODE_LEGACY).toString().replace('\n',' ').trim();
    }
    private static long time(String s) {
        long result=0;
        try {
            for (String part:s.split(":")) result=result*60+Long.parseLong(part);
            return result*1000;
        } catch (NumberFormatException bad) { return 0; }
    }
    private static String artist(JSONArray a) {
        ArrayList<String> people=new ArrayList<>();
        for (int i=0;a!=null && i<a.length();i++) if (a.optJSONObject(i)!=null) people.add(a.optJSONObject(i).optString("name"));
        return String.join(" / ",people);
    }
    private static void put(List<Library.Track> out,Source s,String key,String title,String artist,long ms,String art,String ref) {
        if (key.isEmpty() || key.equals("null") || title.isEmpty()) return;
        Origin from=new Origin(s,key,art,ref);
        out.add(new Library.Track(from.id(),clean(title),artist.isEmpty()?s.name:clean(artist),ms,"",from));
    }

    static boolean video(String query) { return BV.matcher(query).find(); }
    private static JSONObject view(String bv) throws Exception {
        return get(Source.BILI,BAPI+"web-interface/view?bvid="+Uri.encode(bv)).getJSONObject("data");
    }

    static List<Library.Track> parts(String key) throws Exception {
        Matcher m=BV.matcher(key);
        if (!m.find()) throw new IOException("请输入有效的 BV 号");
        String bv=m.group(1);
        JSONObject root=view(bv);
        String author=root.getJSONObject("owner").optString("name");
        JSONArray pages=root.getJSONArray("pages");
        List<Library.Track> items=new ArrayList<>();
        for (int i=0;i<pages.length();i++) {
            JSONObject p=pages.getJSONObject(i);
            String title=pages.length()==1?root.optString("title"):"P"+(i+1)+" · "+p.optString("part");
            put(items,Source.BILI,bv+"/"+p.getString("cid"),title,author,p.optLong("duration")*1000,root.optString("pic"),String.valueOf(i+1));
        }
        return items;
    }

    static List<Library.Track> search(Source s,String query,int page) throws Exception {
        List<Library.Track> out=new ArrayList<>();
        String q=Uri.encode(query);
        int offset=(page-1)*LIMIT;
        JSONObject data;
        JSONArray rows;
        switch (s) {
            case BILI:
                if (video(query)) return page==1 ? parts(query) : out;
                data=get(s,BAPI+"web-interface/search/type?search_type=video&keyword="+q+"&page="+page+"&page_size="+LIMIT)
                        .getJSONObject("data");
                rows=data.optJSONArray("result");
                for (int i=0;rows!=null && i<rows.length();i++) {
                    JSONObject x=rows.getJSONObject(i);
                    if (!"video".equals(x.optString("type"))) continue;
                    put(out,s,x.optString("bvid"),x.optString("title"),x.optString("author"),time(x.optString("duration")),x.optString("pic"),"");
                }
                break;
            case NETEASE:
                data=get(s,"https://music.163.com/api/search/get/web?s="+q+"&type=1&offset="+offset+"&limit="+LIMIT).getJSONObject("result");
                rows=data.optJSONArray("songs");
                for (int i=0;rows!=null && i<rows.length();i++) {
                    JSONObject x=rows.getJSONObject(i);
                    JSONObject album=x.optJSONObject("album");
                    put(out,s,x.optString("id"),x.optString("name"),artist(x.optJSONArray("artists")),x.optLong("duration"),
                            album==null?"":album.optString("picUrl"),"");
                }
                break;
            case KUGOU:
                data=get(s,"https://songsearch.kugou.com/song_search_v2?keyword="+q+"&page="+page+"&pagesize="+LIMIT+"&platform=WebFilter");
                rows=data.getJSONObject("data").getJSONArray("lists");
                for (int i=0;i<rows.length();i++) {
                    JSONObject x=rows.getJSONObject(i);
                    if (x.optInt("PayType")!=0 || x.optInt("Privilege")!=0) continue;
                    put(out,s,x.optString("FileHash"),x.optString("SongName"),x.optString("SingerName"),x.optLong("Duration")*1000,
                            x.optString("Image").replace("{size}","240"),"");
                }
                break;
            case XIMALAYA:
                rows=get(s,"https://www.ximalaya.com/revision/search?kw="+q+"&core=track&page="+page+"&rows="+LIMIT)
                        .getJSONObject("data").getJSONObject("result").getJSONObject("response").getJSONArray("docs");
                for (int i=0;i<rows.length();i++) {
                    JSONObject x=rows.getJSONObject(i);
                    if (x.optBoolean("is_paid") || x.optBoolean("isNoCopyright")) continue;
                    put(out,s,x.optString("id"),x.optString("title"),x.optString("nickname"),x.optLong("duration")*1000,x.optString("album_cover_path"),"");
                }
                break;
            case APPLE:
            case PODCAST:
                boolean pod=s==Source.PODCAST;
                rows=get(s,"https://itunes.apple.com/search?media="+(pod?"podcast&entity=podcastEpisode":"music&entity=song")
                        +"&term="+q+"&limit="+LIMIT+"&country=US&offset="+offset).getJSONArray("results");
                for (int i=0;i<rows.length();i++) {
                    JSONObject x=rows.getJSONObject(i);
                    if (secure(x.optString(pod?"episodeUrl":"previewUrl")).isEmpty()
                            || (pod && "video".equals(x.optString("episodeContentType")))) continue;
                    put(out,s,x.optString("trackId"),x.optString("trackName"),x.optString(pod?"collectionName":"artistName"),
                            pod?x.optLong("trackTimeMillis"):0,x.optString("artworkUrl100",x.optString("artworkUrl160")),pod?secure(x.optString("episodeUrl")):"");
                }
                break;
            case DEEZER:
                rows=get(s,"https://api.deezer.com/search/track?q="+q+"&limit="+LIMIT+"&index="+offset).getJSONArray("data");
                for (int i=0;i<rows.length();i++) {
                    JSONObject x=rows.getJSONObject(i);
                    if (secure(x.optString("preview")).isEmpty()) continue;
                    put(out,s,x.optString("id"),x.optString("title"),x.getJSONObject("artist").optString("name"),0,
                            x.getJSONObject("album").optString("cover_medium"),"");
                }
                break;
            case COMMONS:
                data=get(s,"https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrnamespace=6&gsrsearch=filetype%3Aaudio%20"
                        +q+"&gsrlimit="+LIMIT+"&gsroffset="+offset+"&prop=imageinfo&iiprop=url%7Cmime%7Csize&format=json&formatversion=2");
                rows=data.has("query")?data.getJSONObject("query").optJSONArray("pages"):null;
                for (int i=0;rows!=null && i<rows.length();i++) {
                    JSONObject x=rows.getJSONObject(i), info=x.getJSONArray("imageinfo").getJSONObject(0);
                    String url=secure(info.optString("url"));
                    if (!info.optString("mime").startsWith("audio/") || url.isEmpty()) continue;
                    put(out,s,x.optString("pageid"),x.optString("title").replaceFirst("^File:",""),"Wikimedia Commons",0,"",url);
                }
                break;
        }
        return out;
    }

    static Stream resolve(Origin from) throws Exception {
        Source s=from.source;
        String key=Uri.encode(from.key);
        JSONObject o;
        switch(s) {
            case BILI:
                String[] ids=from.key.split("/",2);
                String cid=ids.length==2 ? ids[1] : view(ids[0]).getJSONArray("pages").getJSONObject(0).getString("cid");
                JSONObject dash=get(s,BAPI+"player/playurl?fnval=16&bvid="+Uri.encode(ids[0])+"&cid="+Uri.encode(cid))
                        .getJSONObject("data").optJSONObject("dash");
                JSONArray tracks=dash==null?null:dash.optJSONArray("audio");
                String best="";
                long bandwidth=-1;
                for (int i=0;tracks!=null && i<tracks.length();i++) {
                    JSONObject track=tracks.getJSONObject(i);
                    String url=secure(track.optString("baseUrl",track.optString("base_url")));
                    if (url.isEmpty() || track.has("drm") || !track.optString("codecs","mp4a").startsWith("mp4a")) continue;
                    if (track.optLong("bandwidth")>bandwidth) { best=url; bandwidth=track.optLong("bandwidth"); }
                }
                return new Stream(s,best,"m4a");
            case NETEASE:
                o=get(s,"https://music.163.com/api/song/enhance/player/url?ids=%5B"+key+"%5D&br=128000")
                        .getJSONArray("data").getJSONObject(0);
                if (o.optInt("code")!=200 || !o.isNull("freeTrialInfo")) throw new IOException("此曲目需要平台授权");
                return new Stream(s,o.optString("url"),"mp3");
            case KUGOU:
                o=get(s,"https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash="+key);
                return new Stream(s,o.optString("url"),"mp3");
            case XIMALAYA:
                o=get(s,"https://m.ximalaya.com/tracks/"+key+".json");
                String audio=secure(o.optString("play_path_64"));
                if (audio.isEmpty()) audio=secure(o.optString("play_path"));
                if (audio.isEmpty()) audio=secure(o.optString("play_path_32"));
                return new Stream(s,audio,"m4a");
            case APPLE:
                o=get(s,"https://itunes.apple.com/lookup?id="+key+"&country=US").getJSONArray("results").getJSONObject(0);
                return new Stream(s,o.optString("previewUrl"),"m4a");
            case DEEZER:
                return new Stream(s,get(s,"https://api.deezer.com/track/"+key).optString("preview"),"mp3");
            default: return new Stream(s,from.reference,s==Source.PODCAST?"mp3":"ogg");
        }
    }
}

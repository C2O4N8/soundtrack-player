package io.github.c2o4n8.soundtrack;

import android.media.MediaDataSource;

import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;

/** Open on the resolver thread. Share one HTTPS connection across sequential decoder reads. */
final class AudioStream extends MediaDataSource {
    private final Online.Stream stream;
    private final byte[] window=new byte[128*1024];
    private volatile HttpURLConnection connection;
    private volatile boolean closed;
    volatile String error;
    private InputStream input;
    private long length=-1, start;
    private int filled;

    AudioStream(Online.Stream stream) throws IOException {
        this.stream=stream;
        try {
            connect(0);
            if (length==0) throw new IOException("平台返回空文件");
        } catch (IOException | RuntimeException e) { close(); throw e; }
    }

    private void connect(long offset) throws IOException {
        HttpURLConnection old=connection;
        if (old!=null) old.disconnect();
        HttpURLConnection c=stream.connect(offset);
        connection=c;
        if (closed || Thread.currentThread().isInterrupted()) {
            c.disconnect();
            throw new IOException("已停止播放");
        }
        if (c.getResponseCode()==206) {
            String range=c.getHeaderField("Content-Range");
            if (range==null || !range.startsWith("bytes "+offset+"-"))
                throw new IOException("平台返回的音频位置不正确");
            String size=range.substring(range.lastIndexOf('/')+1);
            if (size.matches("[0-9]+")) length=Long.parseLong(size);
        } else if (offset>0) throw new IOException("此音频不支持跳转");
        else length=c.getContentLengthLong();
        input=c.getInputStream();
        start=offset;
        filled=0;
    }

    @Override public long getSize() { return length; }

    @Override public int readAt(long pos,byte[] out,int offset,int size) throws IOException {
        if (size==0) return 0;
        if (closed || pos<0 || (length>=0 && pos>=length)) return -1;
        try {
            if (pos<start || pos>start+filled) connect(pos);
            int index=(int)(pos-start);
            int want=Math.min(size,window.length);
            if (index+want>window.length) {
                filled-=index;
                System.arraycopy(window,index,window,0,filled);
                start=pos;
                index=0;
            }
            while (filled-index<want && !closed && (length<0 || start+filled<length)) {
                int n=input.read(window,filled,window.length-filled);
                if (n<0) {
                    if (length>=0 && start+filled<length) throw new IOException("音频传输中断");
                    length=start+filled;
                    break;
                }
                filled+=n;
            }
            int count=Math.min(want,filled-index);
            if (count<=0 || closed) return -1;
            System.arraycopy(window,index,out,offset,count);
            return count;
        } catch (Exception e) {
            if (closed) return -1;
            error=Online.problem(e);
            throw new IOException(error,e);
        }
    }

    @Override public void close() {
        closed=true;
        HttpURLConnection c=connection;
        if (c!=null) c.disconnect();
    }
}

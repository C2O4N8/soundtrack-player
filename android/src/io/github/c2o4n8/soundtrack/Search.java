package io.github.c2o4n8.soundtrack;

import org.json.JSONArray;
import org.json.JSONException;

import java.util.ArrayList;
import java.util.Collection;
import java.util.EnumSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/** One search per process. A late response cannot replace newer search results. */
final class Search {
    private final Library lib;
    private final ExecutorService workers=Executors.newFixedThreadPool(4);
    private final ArrayList<Future<?>> requests=new ArrayList<>();
    final EnumSet<Online.Source> selected=EnumSet.noneOf(Online.Source.class);
    final ArrayList<String> results=new ArrayList<>(), history=new ArrayList<>();
    final Map<Online.Source,String> errors=new LinkedHashMap<>();
    final Map<Online.Source,Integer> pages=new LinkedHashMap<>();
    int pending, version;
    String query="";

    Search(Library lib) {
        this.lib=lib;
        String saved=lib.prefs.getString("sources","BILI");
        for (String name:saved.split(",")) {
            try { selected.add(Online.Source.valueOf(name)); } catch (IllegalArgumentException ignored) {}
        }
        if (selected.isEmpty()) selected.add(Online.Source.BILI);
        try {
            JSONArray words=new JSONArray(lib.prefs.getString("searches","[]"));
            for(int i=0;i<words.length();i++) history.add(words.getString(i));
        } catch (JSONException ignored) {}
    }

    void choose(EnumSet<Online.Source> next) {
        if (next.isEmpty()) return;
        selected.clear(); selected.addAll(next);
        List<String> names=new ArrayList<>();
        for(Online.Source src:selected) names.add(src.name());
        lib.prefs.edit().putString("sources",String.join(",",names)).apply();
    }

    void clearHistory() {
        history.clear();
        lib.prefs.edit().remove("searches").apply();
        lib.changed();
    }

    void reset(Collection<String> queue) {
        version++;
        for (Future<?> task:requests) task.cancel(true);
        requests.clear();
        pending=0;
        query="";
        errors.clear();
        pages.clear();
        results.clear();
        if (queue!=null) lib.trimOnline(new ArrayList<>(queue));
    }

    void start(String term,Collection<String> queue) {
        reset(queue);
        query=term;
        history.remove(query);
        history.add(0,query);
        if (history.size()>12) history.remove(history.size()-1);
        lib.prefs.edit().putString("searches",new JSONArray(history).toString()).apply();
        if (Online.video(term)) pages.put(Online.Source.BILI,1);
        else for (Online.Source src:selected) pages.put(src,1);
        more();
    }

    void more() {
        if (pending>0 || query.isEmpty() || pages.isEmpty()) return;
        requests.clear();
        String term=query;
        int token=version;
        for(Map.Entry<Online.Source,Integer> entry:new LinkedHashMap<>(pages).entrySet()) {
            Online.Source site=entry.getKey();
            int page=entry.getValue();
            errors.remove(site);
            pending++;
            requests.add(workers.submit(() -> {
                try {
                    List<Library.Track> hits=Online.search(site,term,page);
                    lib.main.post(() -> finish(token,site,page,hits,null));
                } catch (Exception ex) {
                    lib.main.post(() -> finish(token,site,page,null,Online.problem(ex)));
                }
            }));
        }
        lib.changed();
    }

    private void finish(int token,Online.Source site,int page,List<Library.Track> tracks,String error) {
        if (version!=token) return;
        pending--;
        if (error!=null) {
            errors.put(site,error);
            pages.remove(site);
        } else {
            int before=results.size();
            for (Library.Track hit:tracks) {
                if (results.contains(hit.id)) continue;
                lib.tracks.putIfAbsent(hit.id,hit);
                results.add(hit.id);
            }
            if (page>=10 || Online.video(query) || (tracks.size()<20 && site!=Online.Source.KUGOU
                    && site!=Online.Source.XIMALAYA) || before==results.size()) pages.remove(site);
            else pages.put(site,page+1);
        }
        lib.changed();
    }
}

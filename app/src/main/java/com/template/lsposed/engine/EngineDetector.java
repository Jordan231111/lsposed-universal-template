package com.template.lsposed.engine;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipFile;

/** Diagnostic evidence only. A library name never authorizes a hook or proves engine readiness. */
public final class EngineDetector {
    public enum Engine {
        UNITY, UNREAL, COCOS2DX, GODOT, FLUTTER, REACT_NATIVE, XAMARIN,
        MONO, LUA, JAVASCRIPT, JAVA, NATIVE, UNKNOWN
    }

    private static final Map<String, Engine> LIBRARIES = new LinkedHashMap<>();
    static {
        LIBRARIES.put("libil2cpp.so", Engine.UNITY);
        LIBRARIES.put("libunity.so", Engine.UNITY); // Unity can also use Mono; do not infer IL2CPP.
        LIBRARIES.put("libUE4.so", Engine.UNREAL);
        LIBRARIES.put("libUnreal.so", Engine.UNREAL);
        LIBRARIES.put("libcocos2djs.so", Engine.COCOS2DX);
        LIBRARIES.put("libcocos2dcpp.so", Engine.COCOS2DX);
        LIBRARIES.put("libgodot_android.so", Engine.GODOT);
        LIBRARIES.put("libflutter.so", Engine.FLUTTER);
        LIBRARIES.put("libreactnative.so", Engine.REACT_NATIVE);
        LIBRARIES.put("libreactnativejni.so", Engine.REACT_NATIVE);
        LIBRARIES.put("libmonodroid.so", Engine.XAMARIN);
        LIBRARIES.put("libmonosgen-2.0.so", Engine.MONO);
        LIBRARIES.put("libmonobdwgc-2.0.so", Engine.MONO);
        LIBRARIES.put("liblua.so", Engine.LUA);
        LIBRARIES.put("libluajit.so", Engine.LUA);
        // A JavaScript VM by itself does not establish React Native.
        LIBRARIES.put("libjsc.so", Engine.JAVASCRIPT);
        LIBRARIES.put("libhermes.so", Engine.JAVASCRIPT);
    }

    private EngineDetector() {}

    /** The engine and matching markers come from the same inspection. */
    public static final class Detection {
        public final Engine engine;
        public final List<String> evidence;

        private Detection(Engine engine, List<String> evidence) {
            this.engine = engine;
            this.evidence = java.util.Collections.unmodifiableList(evidence);
        }
    }

    /** Reuse for a bounded startup observation. Installed APK paths are immutable across updates. */
    public static final class Session {
        private final Map<String, Set<String>> archives = new HashMap<>();

        public synchronized Detection inspect(Context context) {
            Set<String> packaged = new HashSet<>(evidenceFromNativeLibraryDir(context));
            ApplicationInfo info = context == null ? null : context.getApplicationInfo();
            Set<String> paths = new LinkedHashSet<>();
            if (info != null) {
                if (info.sourceDir != null) paths.add(info.sourceDir);
                if (info.splitSourceDirs != null) java.util.Collections.addAll(paths, info.splitSourceDirs);
            }
            paths.remove(null);
            archives.keySet().retainAll(paths);
            boolean complete = !paths.isEmpty();
            for (String path : paths) {
                Set<String> names = archives.get(path);
                if (names == null) {
                    try {
                        names = readArchive(path);
                        archives.put(path, names);
                    } catch (IOException | SecurityException unavailable) {
                        complete = false; // Retry inaccessible or newly installed splits on the next sample.
                        continue;
                    }
                }
                packaged.addAll(names);
            }
            Set<String> matches = new HashSet<>(packaged);
            addMappedMarkers(matches);
            List<String> ordered = new ArrayList<>();
            Engine detected = null;
            for (Map.Entry<String, Engine> marker : LIBRARIES.entrySet()) {
                if (!matches.contains(marker.getKey())) continue;
                ordered.add(marker.getKey());
                if (detected == null) detected = marker.getValue();
            }
            if (detected == null) {
                if (!packaged.isEmpty()) detected = Engine.NATIVE;
                else detected = complete ? Engine.JAVA : Engine.UNKNOWN;
            }
            return new Detection(detected, ordered);
        }
    }

    public static Engine detect(Context context) {
        return new Session().inspect(context).engine;
    }

    public static List<String> evidence(Context context) {
        return new ArrayList<>(new Session().inspect(context).evidence);
    }

    public static List<String> evidenceFromNativeLibraryDir(Context context) {
        List<String> result = new ArrayList<>();
        if (context == null) return result;
        ApplicationInfo info = context.getApplicationInfo();
        String[] files = info != null && info.nativeLibraryDir != null ? new File(info.nativeLibraryDir).list() : null;
        if (files != null) for (String file : files) if (file.endsWith(".so")) result.add(file);
        return result;
    }

    private static Set<String> readArchive(String path) throws IOException {
        Set<String> names = new HashSet<>();
        try (ZipFile apk = new ZipFile(path)) {
            var entries = apk.entries();
            while (entries.hasMoreElements()) {
                String name = entries.nextElement().getName();
                if (!name.startsWith("lib/") || !name.endsWith(".so")) continue;
                int slash = name.indexOf('/', 4);
                if (slash > 4 && slash == name.lastIndexOf('/')) names.add(name.substring(slash + 1));
            }
        }
        return names;
    }

    private static void addMappedMarkers(Set<String> matches) {
        try (BufferedReader maps = new BufferedReader(new FileReader("/proc/self/maps"))) {
            String line;
            while ((line = maps.readLine()) != null) {
                int end = line.length() - (line.endsWith(" (deleted)") ? 10 : 0);
                if (!line.regionMatches(end - 3, ".so", 0, 3)) continue;
                int slash = line.lastIndexOf('/', end - 1);
                if (slash < 0) continue;
                String name = line.substring(slash + 1, end);
                if (LIBRARIES.containsKey(name)) matches.add(name);
            }
        } catch (IOException | SecurityException unavailable) { /* Packaged evidence remains usable. */ }
    }
}

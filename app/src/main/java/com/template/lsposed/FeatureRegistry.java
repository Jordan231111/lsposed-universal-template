package com.template.lsposed;

import android.content.Context;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.regex.Pattern;

/**
 * Runtime feature registry. Each feature declares a key, a human label, a type, and a default
 * value. The overlay renders features as toggle rows; feature consumers read the live value at
 * every relevant hook invocation.
 *
 * <p>Each process owns its live values. Commits merge changed keys into a shared settings file
 * under the host's {@code getFilesDir()}.</p>
 */
public final class FeatureRegistry {
    private static final String FILE_NAME = TemplateConfig.FEATURE_STATE_FILE_NAME;
    private static final int MAX_STATE_BYTES = 64 * 1024;
    private static final Pattern KEY = Pattern.compile("[A-Za-z0-9_.-]{1,96}");

    public static final String KEY_ENABLED = "enabled";
    public static final String KEY_MULTIPLIER = "multiplier";
    public static final String KEY_NATIVE_HOOKS = "native_hooks";

    public enum Type { BOOL, FLOAT }

    public static final class Feature {
        public final String key;
        public final String label;
        public final Type type;
        public final float defaultFloat;
        public final float min;
        public final float max;
        public final boolean defaultBool;
        public final float step;

        private Feature(String key, String label, Type type,
                        boolean defaultBool, float defaultFloat, float min, float max, float step) {
            if (key == null || !KEY.matcher(key).matches() || label == null || label.isBlank())
                throw new IllegalArgumentException("Feature key/label is invalid");
            if (type == Type.FLOAT && (!Float.isFinite(defaultFloat) || !Float.isFinite(min)
                    || !Float.isFinite(max) || !Float.isFinite(max - min) || min >= max
                    || defaultFloat < min || defaultFloat > max || !Float.isFinite(step) || step < 0
                    || (step > 0 && Math.ceil(((double) max - min) / step) > 10000)))
                throw new IllegalArgumentException("Invalid numeric bounds, default or step");
            this.key = key;
            this.label = label;
            this.type = type;
            this.defaultBool = defaultBool;
            this.defaultFloat = defaultFloat;
            this.min = min;
            this.max = max;
            this.step = step;
        }

        public static Feature bool(String key, String label, boolean def) {
            return new Feature(key, label, Type.BOOL, def, 0f, 0f, 0f, 0f);
        }

        public static Feature number(String key, String label, float def, float min, float max) {
            return number(key, label, def, min, max, 0f);
        }

        public static Feature number(String key, String label, float def, float min, float max, float step) {
            return new Feature(key, label, Type.FLOAT, false, def, min, max, step);
        }

        public static Feature integer(String key, String label, int def, int min, int max) {
            if (min < -16_777_216 || max > 16_777_216)
                throw new IllegalArgumentException("Integer controls must fit the exact float integer range");
            return number(key, label, def, min, max, 1f);
        }

        private float normalize(float value) {
            float bounded = Math.max(min, Math.min(max, value));
            if (step == 0 || bounded == min || bounded == max) return bounded;
            double snapped = min + Math.round(((double) bounded - min) / step) * (double) step;
            return Math.max(min, Math.min(max, (float) snapped));
        }
    }

    public interface Listener {
        void onChanged(String key);
    }

    private static final Map<String, Feature> FEATURES = new ConcurrentHashMap<>();
    private static final List<String> ORDER = new ArrayList<>();
    private static final Map<String, Boolean> BOOLS = new ConcurrentHashMap<>();
    private static final Map<String, Float> FLOATS = new ConcurrentHashMap<>();
    private static final CopyOnWriteArrayList<Listener> LISTENERS = new CopyOnWriteArrayList<>();
    private static final Map<String, String> LOADED_VALUES = new HashMap<>();
    private static final Set<String> DIRTY = new HashSet<>();
    private static long settingsRevision;
    private static volatile long catalogRevision;
    private static boolean registering;
    private static volatile File storage;
    private static volatile boolean initialized;

    private FeatureRegistry() {}

    /** Called once per process before the overlay is attached or any hook reads a value. */
    public static synchronized void initialize(Context ctx) {
        if (registering) return;
        if (!initialized) {
            register(Feature.bool(KEY_ENABLED, "Module enabled", true));
            register(Feature.bool(KEY_NATIVE_HOOKS, "Native helpers at startup",
                    TemplateConfig.ENABLE_NATIVE_SHADOWHOOK));
            register(Feature.number(KEY_MULTIPLIER, "Example multiplier", 1f, 1f, 30f, 0.1f));
            registering = true;
            try {
                ModuleFeatures.register();
            } catch (Throwable failure) {
                FeatureState.setLastMessage("Feature registration failed: " + failure.getClass().getSimpleName());
                if (TemplateConfig.VERBOSE_LOGS) Log.e(TemplateConfig.LOG_TAG, "Feature registration failed", failure);
            } finally {
                registering = false;
                initialized = true;
            }
        }
        // An early context-free lookup must not permanently prevent persistence initialization.
        if (ctx != null && storage == null) {
            try {
                storage = new File(ctx.getFilesDir(), FILE_NAME);
                load();
            } catch (Throwable t) {
                if (TemplateConfig.VERBOSE_LOGS) {
                    Log.w(TemplateConfig.LOG_TAG, "FeatureRegistry load failed", t);
                }
            }
        }
    }

    public static void register(Feature feature) {
        if (feature == null || feature.key == null) return;
        boolean renormalized = false;
        synchronized (FeatureRegistry.class) {
            Feature previous = FEATURES.get(feature.key);
            if (previous == feature) return;
            if (previous != null && previous.type != feature.type)
                throw new IllegalArgumentException("A registered feature cannot change its value type");
            FEATURES.put(feature.key, feature);
            if (previous == null) ORDER.add(feature.key);
            if (feature.type == Type.BOOL) {
                BOOLS.putIfAbsent(feature.key, feature.defaultBool);
            } else {
                Float value = FLOATS.get(feature.key);
                float normalized = feature.normalize(value == null ? feature.defaultFloat : value);
                FLOATS.put(feature.key, normalized);
                renormalized = value != null && value != normalized;
                if (renormalized) DIRTY.add(feature.key);
            }
            if (previous == null) {
                String loaded = LOADED_VALUES.get(feature.key);
                if (loaded != null) applyRaw(feature.key, loaded);
            }
            catalogRevision++;
            settingsRevision++;
        }
        if (initialized) notifyChanged(feature.key);
        if (renormalized) commit();
    }

    public static long catalogRevision() { return catalogRevision; }

    public static synchronized List<Feature> features() {
        List<Feature> out = new ArrayList<>(ORDER.size());
        for (String key : ORDER) {
            Feature f = FEATURES.get(key);
            if (f != null) out.add(f);
        }
        return out;
    }

    public static final class NativeSnapshot {
        final long revision;
        public final boolean enabled;
        public final String[] keys;
        public final double[] values;

        private NativeSnapshot(long revision, boolean enabled, String[] keys, double[] values) {
            this.revision = revision;
            this.enabled = enabled;
            this.keys = keys;
            this.values = values;
        }
    }

    /** One coherent settings update. Native adapters convert these values to their own atomics. */
    public static synchronized NativeSnapshot nativeSnapshot() {
        String[] keys = ORDER.toArray(new String[0]);
        double[] values = new double[keys.length];
        for (int i = 0; i < keys.length; i++) {
            Feature feature = FEATURES.get(keys[i]);
            values[i] = feature.type == Type.BOOL ? (getBool(keys[i]) ? 1 : 0) : getFloat(keys[i]);
        }
        return new NativeSnapshot(settingsRevision, getBool(KEY_ENABLED), keys, values);
    }

    static synchronized NativeSnapshot nativeSnapshotSince(long published) {
        return published == settingsRevision ? null : nativeSnapshot();
    }

    public static boolean getBool(String key) {
        Boolean value = BOOLS.get(key);
        if (value != null) return value;
        Feature f = FEATURES.get(key);
        return f != null && f.defaultBool;
    }

    public static void setBool(String key, boolean value) {
        boolean changed;
        synchronized (FeatureRegistry.class) {
            Feature f = FEATURES.get(key);
            if (f == null || f.type != Type.BOOL) return;
            Boolean prev = BOOLS.put(key, value);
            changed = prev == null || prev != value;
            if (changed) { DIRTY.add(key); settingsRevision++; }
        }
        if (changed) notifyChanged(key);
        commit();
    }

    public static float getFloat(String key) {
        Float value = FLOATS.get(key);
        if (value != null) return value;
        Feature f = FEATURES.get(key);
        return f != null ? f.defaultFloat : 0f;
    }

    public static void setFloat(String key, float value) {
        updateFloat(key, value, true);
    }

    /** Live slider preview; commit once when dragging ends or the panel closes. */
    public static void previewFloat(String key, float value) {
        updateFloat(key, value, false);
    }

    private static void updateFloat(String key, float value, boolean persist) {
        boolean changed;
        synchronized (FeatureRegistry.class) {
            Feature f = FEATURES.get(key);
            if (f == null || f.type != Type.FLOAT || !Float.isFinite(value)) return;
            float clamped = f.normalize(value);
            Float prev = FLOATS.put(key, clamped);
            changed = prev == null || prev != clamped;
            if (changed) { DIRTY.add(key); settingsRevision++; }
        }
        if (changed) notifyChanged(key);
        if (persist) commit();
    }

    public static void resetToDefaults() {
        List<Feature> snapshot;
        synchronized (FeatureRegistry.class) {
            snapshot = features();
            for (Feature f : snapshot) {
                if (f.type == Type.BOOL) BOOLS.put(f.key, f.defaultBool);
                else FLOATS.put(f.key, f.normalize(f.defaultFloat));
                DIRTY.add(f.key);
            }
            settingsRevision++;
        }
        commit();
        for (Feature f : snapshot) notifyChanged(f.key);
    }

    public static void addListener(Listener listener) {
        if (listener != null) LISTENERS.addIfAbsent(listener);
    }

    public static void removeListener(Listener listener) {
        if (listener != null) LISTENERS.remove(listener);
    }

    private static void notifyChanged(String key) {
        for (Listener l : LISTENERS) {
            try {
                l.onChanged(key);
            } catch (Throwable t) {
                if (TemplateConfig.VERBOSE_LOGS) {
                    Log.w(TemplateConfig.LOG_TAG, "Listener failed for " + key, t);
                }
            }
        }
    }

    public static synchronized void commit() {
        if (storage == null || DIRTY.isEmpty()) return;
        // The settings inode changes on rename. Lock a stable sibling across processes.
        File lockFile = new File(storage.getParentFile(), storage.getName() + ".lock");
        try (FileOutputStream locks = new FileOutputStream(lockFile, true);
             FileLock ignored = locks.getChannel().lock()) {
            if (save(storage)) DIRTY.clear();
        } catch (IOException | RuntimeException error) {
            if (TemplateConfig.VERBOSE_LOGS) Log.w(TemplateConfig.LOG_TAG, "Feature settings commit failed", error);
        }
    }

    private static boolean save(File file) throws IOException {
        StringBuilder sb = new StringBuilder(256);
        sb.append("{");
        boolean first = true;
        Map<String, String> values = new HashMap<>(LOADED_VALUES);
        Map<String, String> disk = parseValues(readDocument(file));
        if (disk != null) values.putAll(disk);
        for (String key : ORDER) {
            if (DIRTY.contains(key) || !values.containsKey(key)) {
                values.put(key, FEATURES.get(key).type == Type.BOOL
                        ? Boolean.toString(getBool(key)) : Float.toString(getFloat(key)));
            }
        }
        for (Map.Entry<String, String> e : values.entrySet()) {
            if (!first) sb.append(',');
            first = false;
            sb.append('"').append(e.getKey()).append("\":")
                    .append(e.getValue());
        }
        sb.append('}');

        File tmp = new File(file.getParentFile(), file.getName() + ".tmp");
        byte[] bytes = sb.toString().getBytes(StandardCharsets.UTF_8);
        if (bytes.length > MAX_STATE_BYTES) return false;
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(bytes);
            out.getFD().sync();
        }
        if (!tmp.renameTo(file)) return false;
        LOADED_VALUES.putAll(values);
        return true;
    }

    private static synchronized void load() throws IOException {
        parseAndApply(readDocument(storage));
    }

    private static String readDocument(File file) throws IOException {
        if (!file.exists()) return null;
        long size = file.length();
        if (size > MAX_STATE_BYTES) return null;
        ByteArrayOutputStream buf = new ByteArrayOutputStream((int) size);
        try (FileInputStream in = new FileInputStream(file)) {
            byte[] chunk = new byte[512];
            int n;
            while ((n = in.read(chunk)) > 0) {
                // Enforce the bound during reading too, in case another process grows the file.
                if (buf.size() + n > MAX_STATE_BYTES) return null;
                buf.write(chunk, 0, n);
            }
        }
        return new String(buf.toByteArray(), StandardCharsets.UTF_8);
    }

    private static final Pattern ENTRY = Pattern.compile(
            "\\s*\"([A-Za-z0-9_.-]{1,96})\"\\s*:\\s*"
            + "(true|false|-?(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)\\s*(,|$)");

    private static void parseAndApply(String json) {
        Map<String, String> values = parseValues(json);
        if (values == null) return;
        LOADED_VALUES.putAll(values);
        for (Map.Entry<String, String> entry : values.entrySet()) applyRaw(entry.getKey(), entry.getValue());
        settingsRevision++;
    }

    private static Map<String, String> parseValues(String json) {
        if (json == null) return null;
        String text = json.trim();
        if (text.length() < 2 || text.charAt(0) != '{' || text.charAt(text.length() - 1) != '}') return null;
        String body = text.substring(1, text.length() - 1).trim();
        Map<String, String> values = new HashMap<>();
        var matcher = ENTRY.matcher(body);
        int position = 0;
        while (position < body.length()) {
            matcher.region(position, body.length());
            if (!matcher.lookingAt() || values.putIfAbsent(matcher.group(1), matcher.group(2)) != null) return null;
            position = matcher.end();
            if (",".equals(matcher.group(3)) && position == body.length()) return null;
        }
        return values;
    }

    private static void applyRaw(String key, String raw) {
        Feature f = FEATURES.get(key);
        if (f == null) return;
        try {
            if (f.type == Type.BOOL) {
                if ("true".equals(raw)) BOOLS.put(key, true);
                else if ("false".equals(raw)) BOOLS.put(key, false);
            } else {
                float v = Float.parseFloat(raw);
                if (Float.isFinite(v)) FLOATS.put(key, f.normalize(v));
            }
        } catch (Throwable ignored) {
        }
    }

}

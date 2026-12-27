package app.her.companion;

import ai.onnxruntime.OrtException;
import android.app.Activity;
import android.app.ActivityManager;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Debug;
import android.os.SystemClock;
import io.flutter.plugin.common.BinaryMessenger;
import io.flutter.plugin.common.MethodCall;
import io.flutter.plugin.common.MethodChannel;
import java.io.File;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;

/** Serialize imports, model lifetime and inference even across Activity recreation. */
final class OfflineVoice {
    private static final int PICK = 74;
    private static final String DOWNLOAD =
            "https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.4/HER-Voice-v1.zip";
    private static final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Activity activity;
    private final MethodChannel channel;
    private final VoicePack pack;
    private final AtomicLong generation = new AtomicLong();
    private MethodChannel.Result picking;
    private HerVoice model;
    private boolean fastFailed;
    private volatile boolean closed;

    OfflineVoice(Activity activity, BinaryMessenger messenger) {
        this.activity = activity;
        pack = new VoicePack(activity.getNoBackupFilesDir());
        channel = new MethodChannel(messenger, "app.her.companion/offline");
        channel.setMethodCallHandler(this::handle);
    }

    private void handle(MethodCall call, MethodChannel.Result reply) {
        switch (call.method) {
            case "download":
                try {
                    activity.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(DOWNLOAD)));
                    reply.success(null);
                } catch (RuntimeException e) {
                    reply.error("browser", "请用浏览器在 GitHub 发布页下载 HER-Voice-v1.zip", null);
                }
                return;
            case "install":
                if (picking != null) {
                    reply.error("busy", "正在选择文件", null);
                    return;
                }
                picking = reply;
                try {
                    activity.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                                                            .addCategory(Intent.CATEGORY_OPENABLE)
                                                            .setType("*/*"),
                            PICK);
                } catch (RuntimeException e) {
                    picking = null;
                    reply.error("picker", "无法打开系统文件选择器", null);
                }
                return;
            case "cancel":
                generation.incrementAndGet();
                reply.success(null);
                return;
            case "release":
                release();
                reply.success(null);
                return;
            case "status":
            case "warm":
            case "render":
            case "benchmark":
            case "remove":
                run(call.method, call.arguments, reply);
                return;
            default:
                reply.notImplemented();
        }
    }

    boolean picked(int code, int result, Intent data) {
        if (code != PICK || picking == null)
            return false;
        MethodChannel.Result reply = picking;
        picking = null;
        if (result != Activity.RESULT_OK || data == null || data.getData() == null) {
            reply.success(false);
        } else {
            run("install", data.getData(), reply);
        }
        return true;
    }

    private void run(String action, Object input, MethodChannel.Result reply) {
        long ticket = generation.get();
        BooleanSupplier cancelled = () -> closed || generation.get() != ticket;
        worker.execute(() -> {
            try {
                Object result = execute(action, input, cancelled);
                activity.runOnUiThread(() -> {
                    if (!closed)
                        reply.success(result);
                });
            } catch (Exception | LinkageError | OutOfMemoryError error) {
                if (!(error instanceof CancellationException))
                    unload();
                String message = action.equals("install")
                        ? "导入失败，请选择完整的 HER-Voice-v1.zip"
                        : action.equals("remove") ? "无法移除音色包"
                                                  : "本机合成失败，请检查音色包或释放运行内存";
                if (error instanceof UserError)
                    message = error.getMessage();
                final String reason = message;
                activity.runOnUiThread(() -> {
                    if (!closed)
                        reply.error("offline", reason, null);
                });
            }
        });
    }

    private static final class UserError extends Exception {
        UserError(String message) {
            super(message);
        }
    }

    private ActivityManager.MemoryInfo memory() {
        ActivityManager.MemoryInfo info = new ActivityManager.MemoryInfo();
        activity.getSystemService(ActivityManager.class).getMemoryInfo(info);
        return info;
    }

    private Object execute(String action, Object input, BooleanSupplier cancelled) throws Exception {
        if (action.equals("status"))
            return pack.installed();
        if (action.equals("install")) {
            if (pack.installed())
                return true;
            if (activity.getNoBackupFilesDir().getUsableSpace() < 600L * 1024 * 1024) {
                throw new UserError("请至少留出 600 MiB 可用存储空间");
            }
            try (InputStream stream = activity.getContentResolver().openInputStream((Uri) input)) {
                if (stream == null)
                    throw new UserError("文件不可读");
                pack.install(stream);
            }
            return true;
        }
        if (action.equals("remove")) {
            unload();
            pack.remove();
            return null;
        }
        if (cancelled.getAsBoolean())
            throw new CancellationException();
        Map<?, ?> request = (Map<?, ?>) input;
        boolean benchmark = action.equals("benchmark");
        boolean wantFast = Boolean.TRUE.equals(request.get("fast"));
        if (benchmark)
            fastFailed = false;
        boolean fast = wantFast && !fastFailed;
        if (benchmark || (model != null && model.accelerated != fast))
            unload();
        long start = SystemClock.elapsedRealtime();
        if (model == null) {
            if (!pack.installed())
                throw new UserError("请先导入原版音色包");
            ActivityManager.MemoryInfo info = memory();
            if (info.lowMemory || info.availMem < info.threshold + 1024L * 1024 * 1024) {
                throw new UserError("手机可用内存偏低，请关闭其他大型应用后重试");
            }
            if (fast) {
                try (InputStream asset = activity.getAssets().open(VoicePack.GRAPH)) {
                    File graph = pack.prepareGraph(asset);
                    if (cancelled.getAsBoolean())
                        throw new CancellationException();
                    model = new HerVoice(pack.folder, graph);
                } catch (CancellationException e) {
                    throw e;
                } catch (Exception incompatible) {
                    // Preserve offline use on devices that cannot load the optimized graph.
                    fastFailed = true;
                    unload();
                }
            }
            if (model == null) {
                if (cancelled.getAsBoolean())
                    throw new CancellationException();
                model = new HerVoice(pack.folder);
            }
        }
        if (action.equals("warm"))
            return null;
        if (action.equals("render")) {
            String text = (String) request.get("text");
            try {
                return model.synthesize(text, cancelled);
            } catch (OrtException incompatible) {
                if (!model.accelerated || cancelled.getAsBoolean())
                    throw incompatible;
                fastFailed = true;
                unload();
                model = new HerVoice(pack.folder);
                return model.synthesize(text, cancelled);
            }
        }

        long loaded = SystemClock.elapsedRealtime();
        HerVoice.Benchmark timing = new HerVoice.Benchmark();
        long elapsed = 0, first = 0, audio = 0, pss = 0;
        String[] phrases = {"你好，我是小雪。", "今天过得怎么样？", "如果你愿意，可以慢慢跟我说。",
                "听到你的声音，我很开心。"};
        for (String phrase : phrases) {
            long before = SystemClock.elapsedRealtime();
            byte[] wave;
            try {
                wave = model.synthesize(phrase, cancelled, timing);
            } catch (OrtException incompatible) {
                if (!model.accelerated)
                    throw incompatible;
                fastFailed = true;
                throw new UserError("设备无法完成加速测速，请关闭加速合成后重试");
            }
            long time = SystemClock.elapsedRealtime() - before;
            if (audio == 0)
                first = time;
            audio += (wave.length - 44) / 64;
            elapsed += time;
            pss = Math.max(pss, Debug.getPss());
        }
        Map<String, Object> report = new HashMap<>();
        report.put("fast", model.accelerated);
        report.put("context", timing.contextNs / 1000000);
        report.put("semantic", timing.semanticNs / 1000000);
        report.put("vocoder", timing.vocoderNs / 1000000);
        report.put("device", Build.MODEL);
        report.put("ram", memory().totalMem / 1073741824.0);
        report.put("load", loaded - start);
        report.put("first", first);
        report.put("audio", audio);
        report.put("time", elapsed);
        report.put("pss", pss / 1024);
        return report;
    }

    private void unload() {
        if (model != null)
            model.close();
        model = null;
    }

    void release() {
        generation.incrementAndGet();
        worker.execute(this::unload);
    }

    void close() {
        closed = true;
        channel.setMethodCallHandler(null);
        picking = null;
        release();
    }
}

package app.her.companion;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.MediaDataSource;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import io.flutter.embedding.android.FlutterActivity;
import io.flutter.embedding.engine.FlutterEngine;
import io.flutter.plugin.common.MethodChannel;

public final class MainActivity extends FlutterActivity {
    private static final int MIC = 31;
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private SpeechRecognizer listener;
    private TextToSpeech tts;
    private MediaPlayer player;
    private AudioDeviceCallback routeGuard;
    private boolean initialized;
    private boolean permissionPending;
    private MethodChannel.Result recording, playing;
    private MethodChannel channel;
    private OfflineVoice offline;
    private int recordingId;
    private long sequence;
    private String utteranceId;

    @Override public void configureFlutterEngine(FlutterEngine engine) {
        super.configureFlutterEngine(engine);
        offline = new OfflineVoice(this, engine.getDartExecutor().getBinaryMessenger());
        Vault store = new Vault(getApplicationContext());
        channel = new MethodChannel(engine.getDartExecutor().getBinaryMessenger(), "app.her.companion/device");
        channel.setMethodCallHandler((call, result) -> {
                switch (call.method) {
                    case "write":
                    case "read":
                        io.execute(() -> {
                            try {
                                if (call.method.equals("write")) store.write((String) call.arguments);
                                String data = call.method.equals("read") ? store.read() : null;
                                runOnUiThread(() -> result.success(data));
                            } catch (Exception e) {
                                runOnUiThread(() -> result.error("storage", "本地存储不可用", null));
                            }
                        });
                        break;
                    case "listen":
                    case "monitor":
                        boolean monitor = call.method.equals("monitor");
                        if (monitor && !hasHeadphones()) {
                            result.error("headphones", "未连接耳机", null);
                            break;
                        }
                        if (monitor) finishListening(null, null);
                        else stopAudio();
                        recordingId = (Integer) call.arguments;
                        recording = result;
                        if (monitor) guardHeadphones();
                        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                            listen();
                        } else if (!permissionPending) {
                            permissionPending = true;
                            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MIC);
                        }
                        break;
                    case "speak":
                        stopPlayback();
                        playing = result;
                        play((String) call.arguments);
                        break;
                    case "play":
                        stopPlayback();
                        playing = result;
                        playAudio((byte[]) call.arguments);
                        break;
                    case "stopPlayback": stopPlayback(); result.success(null); break;
                    case "stop": stopAudio(); result.success(null); break;
                    default: result.notImplemented();
                }
            });
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        super.onRequestPermissionsResult(code, names, grants);
        if (code != MIC) return;
        permissionPending = false;
        if (recording == null) return;
        if (grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) listen();
        else finishListening(null, "permission");
    }

    private boolean hasHeadphones() {
        AudioManager audio = getSystemService(AudioManager.class);
        if (audio == null) return false;
        for (AudioDeviceInfo device : audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
            switch (device.getType()) {
                case AudioDeviceInfo.TYPE_WIRED_HEADSET:
                case AudioDeviceInfo.TYPE_WIRED_HEADPHONES:
                case AudioDeviceInfo.TYPE_USB_HEADSET:
                case AudioDeviceInfo.TYPE_BLE_HEADSET:
                case AudioDeviceInfo.TYPE_BLUETOOTH_A2DP:
                    return true;
            }
        }
        return false;
    }

    private void guardHeadphones() {
        routeGuard = new AudioDeviceCallback() {
            @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] devices) {
                if (routeGuard == this && !hasHeadphones()) finishListening(null, null);
            }
        };
        getSystemService(AudioManager.class).registerAudioDeviceCallback(routeGuard, null);
    }

    private void listen() {
        try {
            if (!SpeechRecognizer.isRecognitionAvailable(this)) {
                finishListening(null, "unavailable");
                return;
            }
            final SpeechRecognizer current = SpeechRecognizer.createSpeechRecognizer(this);
            listener = current;
            current.setRecognitionListener(new RecognitionListener() {
                @Override public void onResults(Bundle results) {
                    if (listener != current) return;
                    ArrayList<String> texts = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    finishListening(texts == null || texts.isEmpty() ? null : texts.get(0), null);
                }
                @Override public void onError(int error) {
                    if (listener != current) return;
                    String reason = error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS ? "permission"
                        : (error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT || error == SpeechRecognizer.ERROR_NO_MATCH)
                        ? "silence" : "recognition";
                    finishListening(null, reason);
                }
                @Override public void onReadyForSpeech(Bundle b) {}
                @Override public void onBeginningOfSpeech() {}
                @Override public void onRmsChanged(float level) {}
                @Override public void onBufferReceived(byte[] b) {}
                @Override public void onEndOfSpeech() {}
                @Override public void onPartialResults(Bundle b) {
                    if (listener != current || b == null || recording == null) return;
                    ArrayList<String> texts = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    if (texts == null || texts.isEmpty() || texts.get(0) == null) return;
                    HashMap<String, Object> partial = new HashMap<>();
                    partial.put("id", recordingId);
                    partial.put("text", texts.get(0));
                    channel.invokeMethod("partial", partial);
                }
                @Override public void onEvent(int event, Bundle b) {}
            });
            Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "zh-CN");
            intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            current.startListening(intent);
        } catch (RuntimeException e) { finishListening(null, "unavailable"); }
    }

    private void finishListening(String text, String error) {
        if (routeGuard != null) {
            getSystemService(AudioManager.class).unregisterAudioDeviceCallback(routeGuard);
            routeGuard = null;
        }
        SpeechRecognizer old = listener;
        listener = null;
        if (old != null) old.destroy();
        MethodChannel.Result cb = recording;
        recording = null;
        if (cb == null) return;
        if (error == null) cb.success(text);
        else cb.error(error, error, null);
    }

    // Keep generated speech in memory. No temporary recordings on shared storage.
    private void playAudio(byte[] bytes) {
        String id = Long.toString(++sequence);
        utteranceId = id;
        try {
            player = new MediaPlayer();
            player.setDataSource(new MediaDataSource() {
                @Override public long getSize() { return bytes.length; }
                @Override public int readAt(long position, byte[] out, int offset, int size) {
                    if (size == 0) return 0;
                    if (position < 0 || position >= bytes.length) return -1;
                    int count = Math.min(size, bytes.length - (int) position);
                    System.arraycopy(bytes, (int) position, out, offset, count);
                    return count;
                }
                @Override public void close() {}
            });
            player.setOnPreparedListener(mp -> {
                if (mp != player || !id.equals(utteranceId)) return;
                try { mp.start(); }
                catch (RuntimeException e) { finishSpeaking(id, true); }
            });
            player.setOnCompletionListener(mp -> finishSpeaking(id, false));
            player.setOnErrorListener((mp, what, extra) -> {
                finishSpeaking(id, true);
                return true;
            });
            player.prepareAsync();
        } catch (Exception e) { finishSpeaking(id, true); }
    }

    private void play(String text) {
        String id = Long.toString(++sequence);
        utteranceId = id;
        if (initialized) { speakReady(id, text); return; }
        if (tts != null) tts.shutdown();
        try {
            tts = new TextToSpeech(getApplicationContext(), status -> runOnUiThread(() -> {
                if (!id.equals(utteranceId)) return;
                if (status != TextToSpeech.SUCCESS || tts.setLanguage(Locale.SIMPLIFIED_CHINESE) < 0) {
                    finishSpeaking(id, true);
                    return;
                }
                initialized = true;
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String name) {}
                    @Override public void onDone(String name) { finishSpeaking(name, false); }
                    @Override public void onError(String name) { finishSpeaking(name, true); }
                });
                speakReady(id, text);
            }));
        } catch (RuntimeException e) { finishSpeaking(id, true); }
    }

    private void speakReady(String id, String text) {
        if (tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, id) == TextToSpeech.ERROR)
            finishSpeaking(id, true);
    }

    private void finishSpeaking(String id, boolean failed) {
        runOnUiThread(() -> {
            if (!id.equals(utteranceId) || playing == null) return;
            MethodChannel.Result cb = playing;
            playing = null;
            utteranceId = null;
            if (player != null) { player.release(); player = null; }
            if (failed) cb.error("tts", "无法朗读", null);
            else cb.success(null);
        });
    }

    private void stopAudio() {
        finishListening(null, null);
        stopPlayback();
    }

    private void stopPlayback() {
        utteranceId = null;
        if (player != null) { player.release(); player = null; }
        if (tts != null) tts.stop();
        if (playing != null) { playing.success(null); playing = null; }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (offline != null && offline.picked(code, result, data)) return;
        super.onActivityResult(code, result, data);
    }

    @Override public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        if (level >= TRIM_MEMORY_RUNNING_LOW && offline != null) offline.release();
    }

    @Override protected void onStop() {
        if (offline != null) offline.release();
        if (!permissionPending) stopAudio();
        super.onStop();
    }

    @Override protected void onDestroy() {
        if (offline != null) offline.close();
        stopAudio();
        if (tts != null) tts.shutdown();
        io.shutdown();
        super.onDestroy();
    }
}

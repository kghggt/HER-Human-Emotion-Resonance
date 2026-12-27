package app.her.companion;

import ai.onnxruntime.*;
import java.io.*;
import java.nio.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;
import java.util.concurrent.CancellationException;
import java.util.function.BooleanSupplier;

/**
 * Offline Mandarin speech, using the original HER speaker's frozen conditioning.
 * One instance per activity. All methods run on the same serial worker.
 */
final class HerVoice implements AutoCloseable {
    private static final int WIDTH = 512, EOS = 1024, RATE = 32000;
    private final OrtEnvironment env = OrtEnvironment.getEnvironment();
    private final Map<String, int[]> phones = new HashMap<>();
    private final int[] reference, prompt;
    private final float[] referenceFeatures;
    private final Random random = new Random();
    private OrtSession context, semantic, vocoder;
    final boolean accelerated;
    private static final String[] KV = new String[48];
    static {
        for (int i = 0; i < KV.length; i++) KV[i] = "kv" + i;
    }

    static final class Benchmark {
        // Keep the text sampler repeatable across modes without seeding live conversation.
        private final Random sampler = new Random(4321);
        long contextNs, semanticNs, vocoderNs;
    }

    HerVoice(File folder) throws Exception {
        this(folder, null);
    }

    HerVoice(File folder, File graph) throws Exception {
        accelerated = graph != null;
        reference = readIds(new File(folder, "reference.ids"));
        prompt = readIds(new File(folder, "prompt.bin"));
        referenceFeatures = new float[reference.length * WIDTH];
        readBuffer(new File(folder, "reference.bin")).asFloatBuffer().get(referenceFeatures);
        try (BufferedReader in = Files.newBufferedReader(
                     new File(folder, "phones.tsv").toPath(), StandardCharsets.UTF_8)) {
            for (String line; (line = in.readLine()) != null;) {
                int sep = line.indexOf('\t');
                String[] cols = line.substring(sep + 1).split(" ");
                int[] row = new int[cols.length];
                for (int n = 0; n < cols.length; n++) row[n] = Integer.parseInt(cols[n]);
                phones.put(line.substring(0, sep), row);
            }
        }
        try (OrtSession.SessionOptions options = new OrtSession.SessionOptions()) {
            options.setIntraOpNumThreads(4);
            options.setInterOpNumThreads(1);
            options.addConfigEntry("session.intra_op.allow_spinning", "0");
            options.setMemoryPatternOptimization(false);
            context = env.createSession(new File(folder, "context.onnx").getPath(), options);
            File decoder = accelerated ? graph : new File(folder, "semantic.onnx");
            semantic = env.createSession(decoder.getPath(), options);
            vocoder = env.createSession(new File(folder, "vocoder.onnx").getPath(), options);
        } catch (Exception error) {
            close();
            throw error;
        }
    }

    private static ByteBuffer readBuffer(File file) throws IOException {
        return ByteBuffer.wrap(Files.readAllBytes(file.toPath())).order(ByteOrder.LITTLE_ENDIAN);
    }
    private static int[] readIds(File file) throws IOException {
        IntBuffer values = readBuffer(file).asIntBuffer();
        int[] ids = new int[values.remaining()];
        values.get(ids);
        return ids;
    }
    private static String normalize(String input) {
        String text = input.replaceAll("（[^）]*）|\\([^)]*\\)|\\*[^*]*\\*|【[^】]*】", "");
        StringBuilder result = new StringBuilder();
        for (char ch : text.toCharArray()) {
            if (ch >= '0' && ch <= '9')
                ch = "零一二三四五六七八九".charAt(ch - '0');
            else if ("，、：；,;:".indexOf(ch) >= 0)
                ch = ',';
            else if ("。.…\n".indexOf(ch) >= 0)
                ch = '.';
            else if (ch == '！')
                ch = '!';
            else if (ch == '？')
                ch = '?';
            else if (ch == '嗯')
                ch = '恩';
            else if (ch < '一' || ch > '龥')
                continue;
            if (",.!?".indexOf(ch) >= 0) {
                if (result.length() == 0)
                    continue;
                if (",.!?".indexOf(result.charAt(result.length() - 1)) >= 0) {
                    if (ch != ',')
                        result.setCharAt(result.length() - 1, ch);
                    continue;
                }
            }
            result.append(ch);
        }
        int n = result.length();
        if (n == 0)
            throw new IllegalArgumentException("Mandarin text required");
        if (result.charAt(n - 1) == ',')
            result.setCharAt(n - 1, '.');
        if (".!?".indexOf(result.charAt(n - 1)) < 0)
            result.append('.');
        return result.toString();
    }

    private static final class Input {
        final long[] tokens, align, ids;
        Input(long[] tokens, long[] align, long[] ids) {
            this.tokens = tokens;
            this.align = align;
            this.ids = ids;
        }
    }

    private Input lex(String text) {
        long[] tokens = new long[text.length() + 2];
        long[] align = new long[2 * text.length()];
        long[] ids = new long[align.length];
        tokens[0] = 101;
        int next = 1, n = 0;
        for (int i = 0; i < text.length();) {
            int[] phrase = null;
            int length = Math.min(text.length() - i, 5);
            for (; length > 1; length--) {
                phrase = phones.get(text.substring(i, i + length));
                if (phrase != null)
                    break;
            }
            for (int j = 0; j < length; j++) {
                int[] word = phones.get(text.substring(i + j, i + j + 1));
                if (word == null)
                    continue;
                tokens[next] = word[0];
                for (int k = 0; k < word.length - 1; k++) {
                    align[n] = next;
                    ids[n++] = phrase == null ? word[k + 1] : phrase[j * 2 + k];
                }
                next++;
            }
            i += length;
        }
        tokens[next++] = 102;
        if (n < 2)
            throw new IllegalArgumentException("Unsupported text");
        return new Input(Arrays.copyOf(tokens, next), Arrays.copyOf(align, n), Arrays.copyOf(ids, n));
    }

    private OnnxTensor ints(long[] values) throws OrtException {
        return OnnxTensor.createTensor(env, LongBuffer.wrap(values), new long[] {values.length});
    }

    private OnnxTensor features(Input input) throws OrtException {
        float[] rows = new float[(1 + reference.length + input.ids.length) * WIDTH];
        System.arraycopy(referenceFeatures, 0, rows, WIDTH, referenceFeatures.length);
        try (OnnxTensor tokens = ints(input.tokens); OnnxTensor align = ints(input.align)) {
            Map<String, OnnxTensor> args = new HashMap<>();
            args.put("tokens", tokens);
            args.put("align", align);
            try (OrtSession.Result output = context.run(args)) {
                ((OnnxTensor) output.get(0))
                        .getFloatBuffer()
                        .get(rows, WIDTH + referenceFeatures.length, input.ids.length * WIDTH);
            }
        }
        return OnnxTensor.createTensor(
                env, FloatBuffer.wrap(rows), new long[] {rows.length / WIDTH, WIDTH});
    }

    private int sample(FloatBuffer logits, boolean[] used, int step, Random sampler) {
        int[] top = {-1, -1, -1, -1, -1};
        float[] scores = new float[top.length];
        Arrays.fill(scores, Float.NEGATIVE_INFINITY);
        for (int i = 0; i < (step == 0 ? EOS : EOS + 1); i++) {
            float v = logits.get(i);
            if (used[i])
                v = v < 0 ? v * 1.35f : v / 1.35f;
            if (v <= scores[4])
                continue;
            int j = 4;
            while (j > 0 && v > scores[j - 1]) {
                top[j] = top[j - 1];
                scores[j] = scores[j - 1];
                j--;
            }
            scores[j] = v;
            top[j] = i;
        }
        if (top[0] == EOS || top[0] < 0)
            return EOS;
        double sum = 0;
        for (float v : scores) sum += Math.exp(v - scores[0]);
        double val = sampler.nextDouble() * sum;
        for (int j = 0; j < top.length; j++) {
            val -= Math.exp(scores[j] - scores[0]);
            if (val <= 0)
                return top[j];
        }
        return top[0];
    }

    private static void check(BooleanSupplier cancelled) {
        if (cancelled.getAsBoolean())
            throw new CancellationException();
    }

    /**
     * Prefill the text and reference once. Pass the native KV tensor directly
     * to the next step instead of copying it across JNI for every token.
     */
    private long[] generate(Input input, BooleanSupplier cancelled, OnnxTensor projected, Random sampler)
            throws OrtException {
        int text = reference.length + input.ids.length;
        int len = text + prompt.length;
        long[] ids = new long[len], pos = new long[len], rows = new long[len];
        boolean[] used = new boolean[EOS + 1];
        for (int i = 0; i < text; i++) {
            ids[i] = i < reference.length ? reference[i] : input.ids[i - reference.length];
            pos[i] = i;
            rows[i] = i + 1;
        }
        for (int i = 0; i < prompt.length; i++) {
            used[prompt[i]] = true;
            ids[text + i] = 512 + prompt[i];
            pos[text + i] = 512 + i;
        }
        int limit = Math.min(480, Math.max(60, input.ids.length * 8 + 28));
        long[] units = new long[limit];
        OrtSession.Result prior = null;
        int blocks = accelerated ? 1 : KV.length;
        Map<String, OnnxTensor> args = new LinkedHashMap<>();
        args.put("features", projected);
        try (OnnxTensor initial = OnnxTensor.createTensor(
                     env, FloatBuffer.allocate(blocks * 512), new long[] {blocks, 16, 1, 32})) {
            for (int t = 0; t < limit; t++) {
                check(cancelled);
                int n = ids.length;
                int columns = len + t + 1;
                float[] mask = new float[n * columns];
                for (int r = 0; r < n; r++) {
                    int offset = r * columns;
                    mask[offset] = -10000;
                    if (t == 0)
                        Arrays.fill(mask, offset + 1 + Math.max(text, r + 1), offset + columns, -10000f);
                }
                try (OnnxTensor a = ints(ids); OnnxTensor b = ints(pos); OnnxTensor c = ints(rows);
                        OnnxTensor d = OnnxTensor.createTensor(
                                env, FloatBuffer.wrap(mask), new long[] {n, columns})) {
                    args.put("ids", a);
                    args.put("pos", b);
                    args.put("rows", c);
                    args.put("mask", d);
                    if (accelerated) {
                        // Return each layer's native key/value tensors to the same layer.
                        // The initial masked zero block can be shared by all 48 inputs.
                        for (int k = 0; k < KV.length; k++) {
                            args.put(KV[k], prior == null ? initial : (OnnxTensor) prior.get(k + 1));
                        }
                    } else {
                        args.put("cache", prior == null ? initial : (OnnxTensor) prior.get(1));
                    }
                    OrtSession.Result next = semantic.run(args);
                    if (prior != null)
                        prior.close();
                    prior = next;
                    int unit = sample(((OnnxTensor) next.get(0)).getFloatBuffer(), used, t, sampler);
                    if (unit == EOS) {
                        if (t < 4)
                            throw new IllegalStateException("Too few speech tokens");
                        return Arrays.copyOfRange(units, 1, t);
                    }
                    used[unit] = true;
                    units[t] = unit;
                    ids = new long[] {512 + unit};
                    pos = new long[] {512 + prompt.length + t};
                    rows = new long[] {0};
                }
            }
            throw new IllegalStateException("Speech exceeded limit");
        } finally {
            if (prior != null)
                prior.close();
        }
    }

    byte[] synthesize(String text, BooleanSupplier cancelled) throws OrtException {
        return synthesize(text, cancelled, null);
    }

    byte[] synthesize(String text, BooleanSupplier cancelled, Benchmark timing) throws OrtException {
        check(cancelled);
        long start = System.nanoTime();
        Input input = lex(normalize(text));
        long[] units;
        long encoded;
        try (OnnxTensor projected = features(input)) {
            encoded = System.nanoTime();
            units = generate(input, cancelled, projected, timing == null ? random : timing.sampler);
        }
        long decoded = System.nanoTime();
        check(cancelled);
        try (OnnxTensor codes = OnnxTensor.createTensor(
                     env, LongBuffer.wrap(units), new long[] {1, units.length});
                OnnxTensor words = OnnxTensor.createTensor(
                        env, LongBuffer.wrap(input.ids), new long[] {1, input.ids.length})) {
            Map<String, OnnxTensor> args = new HashMap<>();
            args.put("units", codes);
            args.put("phones", words);
            try (OrtSession.Result result = vocoder.run(args)) {
                check(cancelled);
                FloatBuffer pcm = ((OnnxTensor) result.get(0)).getFloatBuffer();
                byte[] wave = wav(pcm);
                if (timing != null) {
                    timing.contextNs += encoded - start;
                    timing.semanticNs += decoded - encoded;
                    timing.vocoderNs += System.nanoTime() - decoded;
                }
                return wave;
            }
        }
    }

    private static byte[] wav(FloatBuffer pcm) {
        int size = pcm.remaining() * 2;
        float peak = 0;
        for (int i = 0; i < pcm.remaining(); i++) peak = Math.max(peak, Math.abs(pcm.get(i)));
        if (!Float.isFinite(peak) || peak < 0.0001f)
            throw new IllegalStateException("Invalid output");
        ByteBuffer b = ByteBuffer.allocate(44 + size).order(ByteOrder.LITTLE_ENDIAN);
        b.putInt(0x46464952).putInt(size + 36).putInt(0x45564157).putInt(0x20746d66).putInt(16);
        b.putShort((short) 1).putShort((short) 1).putInt(RATE).putInt(RATE * 2);
        b.putShort((short) 2).putShort((short) 16).putInt(0x61746164).putInt(size);
        float scale = 30500f / Math.max(0.45f, peak);
        while (pcm.hasRemaining()) b.putShort((short) (pcm.get() * scale));
        return b.array();
    }

    @Override
    public void close() {
        for (OrtSession session : new OrtSession[] {vocoder, semantic, context}) {
            if (session != null)
                try {
                    session.close();
                } catch (OrtException ignored) {
                }
        }
        vocoder = semantic = context = null;
    }
}

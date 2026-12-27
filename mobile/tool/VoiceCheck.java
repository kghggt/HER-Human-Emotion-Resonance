package app.her.companion;

import java.io.*;
import java.nio.file.*;
import java.util.Arrays;
import java.util.concurrent.CancellationException;
import java.util.zip.*;

/** Desktop smoke test of the mobile archive reader and actual Java inference pipeline. */
public final class VoiceCheck {
    private static void expectRejected(VoicePack pack, String name, int length) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (ZipOutputStream zip = new ZipOutputStream(bytes)) {
            zip.putNextEntry(new ZipEntry(name));
            zip.write(new byte[length]);
        }
        try {
            pack.install(new ByteArrayInputStream(bytes.toByteArray()));
            throw new AssertionError("Unexpectedly accepted " + name);
        } catch (IOException expected) {
            if (pack.installed() || pack.folder.exists())
                throw new AssertionError("Partial install");
        }
    }

    public static void main(String[] args) throws Exception {
        Path root = Files.createTempDirectory("her-voice-check");
        VoicePack pack = new VoicePack(root.toFile());
        try {
            expectRejected(pack, "../unexpected", 1);
            expectRejected(pack, "prompt.bin", 485);
            expectRejected(pack, "prompt.bin", 484);
            try (InputStream data = Files.newInputStream(Paths.get(args[0]))) {
                pack.install(data);
            }
            if (!pack.installed())
                throw new AssertionError("Import failed");
            File graph = null;
            String path = System.getProperty("her.graph");
            if (path != null) {
                try {
                    pack.prepareGraph(new ByteArrayInputStream(new byte[16]));
                    throw new AssertionError("Accepted invalid graph");
                } catch (IOException expected) {
                    if (!pack.installed())
                        throw new AssertionError("Damaged v1 pack");
                }
                try (InputStream in = Files.newInputStream(Paths.get(path))) {
                    graph = pack.prepareGraph(in);
                }
            }
            long start = System.nanoTime();
            try (HerVoice engine = new HerVoice(pack.folder, graph)) {
                HerVoice.Benchmark bench = new HerVoice.Benchmark();
                System.out.printf("load %.3f s%n", (System.nanoTime() - start) / 1e9);
                double audio = 0;
                start = System.nanoTime();
                for (String text : Arrays.copyOfRange(args, 1, args.length)) {
                    long before = System.nanoTime();
                    byte[] wave = engine.synthesize(text, () -> false, bench);
                    double seconds = (wave.length - 44) / 64000.0;
                    if (seconds < 0.1 || wave[0] != 'R' || wave[8] != 'W')
                        throw new AssertionError("WAV");
                    System.out.printf("%s audio %.2f s, synthesis %.3f s%n", text, seconds,
                            (System.nanoTime() - before) / 1e9);
                    audio += seconds;
                }
                if (audio > 0)
                    System.out.printf("RTF %.3f%n", (System.nanoTime() - start) / 1e9 / audio);
                System.out.printf("Mode %s context %.3f semantic %.3f vocoder %.3f%n",
                        engine.accelerated ? "fast" : "original", bench.contextNs / 1e9,
                        bench.semanticNs / 1e9, bench.vocoderNs / 1e9);
                try {
                    int[] checks = {0};
                    engine.synthesize("我在听。", () -> ++checks[0] > 5);
                    throw new AssertionError("Cancellation ignored");
                } catch (CancellationException expected) {
                    System.out.println("Cancellation passed");
                }
            }
        } finally {
            pack.remove();
            Files.delete(root);
        }
    }
}

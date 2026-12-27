package app.her.companion;

import java.io.*;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;

/** Only named and pinned model files can reach the native inference engine. */
final class VoicePack {
    private static final String FAST_HASH =
            "21d085c4c1af8b519f1db967b768ea92b50118caaed0bd59d879bc3dd441bbc8";
    static final String GRAPH = "her-v1-fast.onnx";
    private static final class Part {
        final String name;
        final long size;
        final String hash;
        Part(String name, long size, String hash) {
            this.name = name;
            this.size = size;
            this.hash = hash;
        }
    }
    private static final Part[] CONTENTS = {
            new Part("NOTICE.txt", 14229,
                    "75025cd89b06f75334ce7d93b30ade88e12ce8be1af52430b7dd46c1ecdb5d69"),
            new Part("context.onnx", 301450513,
                    "f242cb353e146e6be0f0c95beea88b60a62b76870d432ea62671748ce19d3fca"),
            new Part("phones.tsv", 638196,
                    "c8661e1ac5e4445340fab3ac50f09b69834eb4ae61ec1922ff569d2d5714e6ab"),
            new Part("prompt.bin", 484,
                    "863780a7b863182deb29b0e5a7f343c1393b80c4172cfab5af9b2ebe80fcf488"),
            new Part("reference.bin", 63488,
                    "6acd5f83d8e5f8ebb1232ad9f161711151fd448f7e874520e23ba13552ebeca3"),
            new Part("reference.ids", 124,
                    "73e5a70f6029805e528149bd018b18ecd88f599875f78ff8507869f026df4116"),
            new Part("semantic.onnx", 83810132,
                    "d58ee3e09bc40474f87f8abba5f7f12e7b4de2565a845ff0317961c056328882"),
            new Part("vocoder.onnx", 160043044,
                    "23a6e465254e0f15ea788c024e03eb526374feeda000709f87835e6e2f9591a7")};

    final File folder;
    private final File stage;
    VoicePack(File root) {
        folder = new File(root, "voice-v1");
        stage = new File(root, "voice-v1.tmp");
    }

    boolean installed() {
        for (Part item : CONTENTS) {
            if (new File(folder, item.name).length() != item.size)
                return false;
        }
        return true;
    }

    private static void clear(File dir) throws IOException {
        // Never recurse or follow user-controlled paths.
        Files.deleteIfExists(new File(dir, GRAPH).toPath());
        Files.deleteIfExists(new File(dir, GRAPH + ".tmp").toPath());
        for (Part item : CONTENTS) Files.deleteIfExists(new File(dir, item.name).toPath());
        Files.deleteIfExists(dir.toPath());
    }

    // The APK supplies a small graph referencing byte ranges inside semantic.onnx.
    // The ZIP importer never accepts this graph from user-selected files.
    File prepareGraph(InputStream asset) throws Exception {
        File target = new File(folder, GRAPH);
        File tmp = new File(folder, GRAPH + ".tmp");
        if (validGraph(target))
            return target;
        try {
            Files.copy(asset, tmp.toPath(), StandardCopyOption.REPLACE_EXISTING);
            if (!validGraph(tmp))
                throw new IOException("Invalid fast graph");
            Files.move(tmp.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING);
            return target;
        } finally {
            Files.deleteIfExists(tmp.toPath());
        }
    }

    private static boolean validGraph(File graph) throws Exception {
        if (!graph.isFile() || graph.length() > 1024 * 1024)
            return false;
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(graph.toPath()));
        return FAST_HASH.equals(hex(digest));
    }

    void remove() throws IOException {
        clear(stage);
        clear(folder);
    }

    private static String hex(byte[] bytes) {
        StringBuilder result = new StringBuilder();
        for (byte b : bytes) result.append(String.format(Locale.ROOT, "%02x", b & 255));
        return result.toString();
    }

    void install(InputStream source) throws Exception {
        if (installed())
            return;
        clear(stage);
        Files.createDirectory(stage.toPath());
        try (ZipInputStream archive = new ZipInputStream(new BufferedInputStream(source, 65536))) {
            Map<String, Part> remaining = new HashMap<>();
            for (Part item : CONTENTS) remaining.put(item.name, item);
            byte[] buf = new byte[65536];
            for (ZipEntry entry; (entry = archive.getNextEntry()) != null;) {
                Part item = remaining.remove(entry.getName());
                if (entry.isDirectory() || item == null)
                    throw new IOException("Unknown entry");
                MessageDigest hash = MessageDigest.getInstance("SHA-256");
                long count = 0;
                try (FileOutputStream out = new FileOutputStream(new File(stage, item.name))) {
                    for (int n; (n = archive.read(buf)) != -1;) {
                        if (Thread.currentThread().isInterrupted())
                            throw new InterruptedIOException();
                        count += n;
                        if (count > item.size)
                            throw new IOException("Oversized entry");
                        hash.update(buf, 0, n);
                        out.write(buf, 0, n);
                    }
                }
                if (count != item.size || !item.hash.equals(hex(hash.digest()))) {
                    throw new IOException("Invalid model file");
                }
            }
            if (!remaining.isEmpty())
                throw new IOException("Incomplete archive");
            clear(folder);
            Files.move(stage.toPath(), folder.toPath(), StandardCopyOption.ATOMIC_MOVE);
        } finally {
            clear(stage);
        }
    }
}

package app.cancunf.dnsfilter;

import android.ext.dnsfilter.DnsFilterTable;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.io.PrintStream;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

/** The Java side of tests/dns-filter/run.sh. */
public final class Check {

    public static void main(String[] args) throws Exception {
        switch (args[0]) {
            case "selftest" -> selftest();
            case "table" -> writeTable(args[1]);
            case "parse" -> printHashes(args[1]);
            default -> throw new IllegalArgumentException(args[0]);
        }
    }

    /** What DnsFilterCoreTest.ReadsTableWrittenByJava expects. */
    private static void writeTable(String path) throws IOException {
        DnsFilterTable.Hasher hasher = new DnsFilterTable.Hasher();
        DnsFilterTable t = new DnsFilterTable();
        t.flags = DnsFilterTable.FLAG_ENABLED;
        t.created = 1234567890123L;
        // 1000 distinct names, so hashes on both sides of the sign bit; each given twice.
        t.block = new long[2000];
        t.block[0] = t.block[1000] = hasher.hash("ads.com");
        for (int i = 1; i < 1000; i++) {
            t.block[i] = t.block[1000 + i] = hasher.hash("n" + i + ".test");
        }
        t.allow = new long[] {hasher.hash("ok.ads.com")};
        t.appIds = new int[] {10200, 10150, 10200};
        try (OutputStream out = new FileOutputStream(path)) {
            t.write(out);
        }
    }

    /** One line per entry, as merge_hashes.py prints them. */
    private static void printHashes(String path) throws IOException {
        DnsFilterTable t;
        try (BufferedReader in = Files.newBufferedReader(Path.of(path), StandardCharsets.UTF_8)) {
            t = ListParser.parse(in);
        }
        try (PrintStream out = new PrintStream(System.out, false, StandardCharsets.UTF_8)) {
            for (long[] set : new long[][] {t.block, t.allow}) {
                String kind = set == t.block ? "block" : "allow";
                Arrays.stream(set).mapToObj(h -> String.format("%s %016x", kind, h))
                        .distinct().sorted().forEach(out::println);
            }
        }
    }

    private static void selftest() throws IOException {
        expect("example.com", DnsFilterTable.normalize(" Example.COM. "));
        expect("a_b.x-y.co", DnsFilterTable.normalize("a_b.x-y.co"));
        for (String bad : new String[] {"", ".", "com", "localhost", "1.2.3.4", "a..b", ".a.b",
                "-a.com", "a-.com", "a.com-", "a b.com", "a/b.com", "*.a.com", "\u00e4.com",
                "x".repeat(64) + ".com", "a.".repeat(126) + "com"}) {
            expect(null, DnsFilterTable.normalize(bad));
        }
        expect("x".repeat(63) + ".com", DnsFilterTable.normalize("x".repeat(63) + ".com"));

        DnsFilterTable t = new DnsFilterTable();
        t.flags = 1;
        t.created = 42;
        t.block = new long[] {-1, 5, 5, Long.MIN_VALUE};
        t.allow = new long[] {7};
        t.appIds = new int[] {3, 1, 3};
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        t.write(out);
        byte[] data = out.toByteArray();
        DnsFilterTable r = DnsFilterTable.read(new ByteArrayInputStream(data));
        // Unsigned order, no duplicates.
        expect("[5, " + Long.MIN_VALUE + ", -1]", Arrays.toString(r.block));
        expect("[7]", Arrays.toString(r.allow));
        expect("[1, 3]", Arrays.toString(r.appIds));
        expect("1 42", r.flags + " " + r.created);

        for (int i = 0; i < data.length; i++) {
            byte[] bad = data.clone();
            bad[i] ^= 1;
            expectRefused(bad, "byte " + i);
            expectRefused(Arrays.copyOf(data, i), "length " + i);
        }
        expectRefused(Arrays.copyOf(data, data.length + 1), "one byte more");

        String longLine = "x".repeat(10_000);
        DnsFilterTable p = ListParser.parse(new BufferedReader(new StringReader(
                "a.com\r\n" + longLine + "\nb.com\n" + longLine + ".com")));
        expect("2", String.valueOf(p.block.length));
        System.out.println("selftest ok");
    }

    private static void expectRefused(byte[] data, String what) {
        try {
            DnsFilterTable.read(new ByteArrayInputStream(data));
        } catch (IOException e) {
            return;
        }
        throw new AssertionError("accepted a damaged table: " + what);
    }

    private static void expect(String want, String got) {
        if (want == null ? got != null : !want.equals(got)) {
            throw new AssertionError("want " + want + ", got " + got);
        }
    }

    private Check() {}
}

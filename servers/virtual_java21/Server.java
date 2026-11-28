import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;

/**
 * Mecha 3: multiple virtual threads (Java 21), one virtual thread per connection.
 * The c carrier threads are the c CPU units: Thread.sleep unmounts the virtual thread during d_io,
 * burn() keeps its carrier busy. No semaphore. 
 */
public class Server {
    static volatile long sink;  // keeps the JIT from removing burn()

    static double nowMs() {
        Instant t = Instant.now();
        return t.getEpochSecond() * 1000.0 + t.getNano() / 1e6;
    }

    /** Fixed CPU work: n LCG steps, same loop as common/spec.py burn(). */
    static long burn(long n) {
        long x = 1;
        for (long i = 0; i < n; i++) x = (x * 1103515245L + 12345L) & 0x7FFFFFFFL;
        return x;
    }

    /** JIT warm-up, then n such that burn(n) takes about sCpuMs on one idle core (median of 5 timings >= 0.2 s). */
    static long calibrate(double sCpuMs) {
        for (int i = 0; i < 30; i++) sink += burn(2_000_000);
        long n = 1_000_000;
        List<Double> est = new ArrayList<>();
        while (est.size() < 5) {
            long t = System.nanoTime();
            sink += burn(n);
            double dt = (System.nanoTime() - t) / 1e9;
            if (dt < 0.2) n *= 2; else est.add(dt);
        }
        Collections.sort(est);
        return Math.max(1, (long) (n * (sCpuMs / 1000.0) / est.get(2)));
    }

    static String f(double t) { return String.format(Locale.ROOT, " %.3f", t); }

    static void handle(Socket s, double dIoMs, long nBurn) {
        try (s; BufferedReader in = new BufferedReader(new InputStreamReader(s.getInputStream(), StandardCharsets.US_ASCII))) {
            String id = in.readLine().trim();
            double tRecv = nowMs(), tIoEnd = tRecv + dIoMs;
            long ns = (long) ((tIoEnd - nowMs()) * 1e6);
            if (ns > 0) Thread.sleep(ns / 1_000_000, (int) (ns % 1_000_000));  // unmounts: no carrier held
            double tCpuStart = nowMs();
            sink += burn(nBurn);
            double tCpuEnd = nowMs();
            OutputStream out = s.getOutputStream();
            out.write((id + f(tRecv) + f(tIoEnd) + f(tCpuStart) + f(tCpuEnd) + f(nowMs()) + "\n").getBytes(StandardCharsets.US_ASCII));
            out.flush();
        } catch (Exception e) {
            System.err.println("request failed: " + e);
        }
    }

    public static void main(String[] argv) throws Exception {
        Map<String, String> o = new HashMap<>();
        for (int i = 0; i + 1 < argv.length; i += 2) o.put(argv[i], argv[i + 1]);
        int port = Integer.parseInt(o.get("--port")), c = Integer.parseInt(o.get("--c"));
        double dIo = Double.parseDouble(o.get("--d-io-ms")), sCpu = Double.parseDouble(o.get("--s-cpu-ms"));
        String par = System.getProperty("jdk.virtualThreadScheduler.parallelism");
        if (par == null || Integer.parseInt(par) != c) {
            System.err.println("carriers must equal c: add -Djdk.virtualThreadScheduler.parallelism=" + c);
            System.exit(2);
        }
        long nBurn = calibrate(sCpu);
        System.err.printf(Locale.ROOT, "java %s, calibrated burn n=%d for s_cpu=%.1f ms, carriers=%d%n",
                Runtime.version(), nBurn, sCpu, c);
        try (ServerSocket srv = new ServerSocket(); ExecutorService ex = Executors.newVirtualThreadPerTaskExecutor()) {
            srv.setReuseAddress(true);
            srv.bind(new InetSocketAddress(o.getOrDefault("--host", "127.0.0.1"), port), 4096);
            System.out.println("READY");   // System.out autoflushes on println
            while (true) {
                Socket s = srv.accept();
                ex.submit(() -> handle(s, dIo, nBurn));
            }
        }
    }
}

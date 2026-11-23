// Mechanism 3: one virtual thread per connection (Java Loom, JDK 25).
//
// Thread.sleep() for the 100 ms I/O wait unmounts the virtual thread, so its
// carrier (a kernel thread) is free to run other requests meanwhile. The CPU
// work runs on a carrier. The number of carriers is the CPU server count c:
//
//   java --enable-native-access=ALL-UNNAMED -Djdk.virtualThreadScheduler.parallelism=4 \
//        -Djdk.virtualThreadScheduler.maxPoolSize=4 real_system/servers/LoomServer.java --port 9100
//
// Plain JDK on purpose: Spring Boot with spring.threads.virtual.enabled=true
// serves requests on these same virtual threads, and leaving Spring out keeps
// framework overhead out of the numbers.
//
// Wire protocol: same as real_system/protocol.py (keep the two in sync).
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.lang.foreign.Arena;
import java.lang.foreign.FunctionDescriptor;
import java.lang.foreign.Linker;
import java.lang.foreign.SymbolLookup;
import java.lang.foreign.ValueLayout;
import java.lang.invoke.MethodHandle;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

public class LoomServer {
    static volatile long sink;  // keeps the JIT from deleting the CPU loop
    static double iterationsPerUs;
    static long ioWaitNs = 100_000_000L;
    static int maxInSystem = 200;  // K
    static final AtomicInteger inSystem = new AtomicInteger();

    static long spin(long n) {
        long x = 0;
        for (long i = 0; i < n; i++) {
            x ^= i * 0x9E3779B97F4A7C15L;
            x = Long.rotateLeft(x, 7);
        }
        return x;
    }

    static void burnUs(long us) {
        sink += spin((long) (us * iterationsPerUs));
    }

    // Same idea as CpuBurner in cpu_work.py, but only after the JIT has warmed up.
    static void calibrate() {
        for (int i = 0; i < 50; i++) sink += spin(200_000);
        double[] rates = new double[15];
        long n = 1_000_000;
        for (int i = 0; i < rates.length; i++) {
            long start = System.nanoTime();
            sink += spin(n);
            rates[i] = n / ((System.nanoTime() - start) / 1e3);
            n = Math.max(100_000, (long) (rates[i] * 20_000));  // about 20 ms per trial
        }
        Arrays.sort(rates);
        iterationsPerUs = rates[rates.length / 2];
    }

    // Without timeBeginPeriod(1), Windows rounds Thread.sleep up to 15.6 ms.
    static void use1msTimer() {
        if (!System.getProperty("os.name").startsWith("Windows")) return;
        try {
            MethodHandle timeBeginPeriod = Linker.nativeLinker().downcallHandle(
                    SymbolLookup.libraryLookup("winmm", Arena.global()).find("timeBeginPeriod").orElseThrow(),
                    FunctionDescriptor.of(ValueLayout.JAVA_INT, ValueLayout.JAVA_INT));
            int rc = (int) timeBeginPeriod.invokeExact(1);
            if (rc != 0) System.err.println("timeBeginPeriod failed: " + rc);
        } catch (Throwable t) {
            System.err.println("timeBeginPeriod unavailable: " + t);
        }
    }

    static String okLine(String reqId, long tRecv, long ioStart, long ioDone, long cpuStart, long cpuEnd, long reply) {
        return reqId + " OK " + (ioStart - tRecv) / 1000 + " " + (ioDone - tRecv) / 1000 + " "
                + (cpuStart - tRecv) / 1000 + " " + (cpuEnd - tRecv) / 1000 + " " + (reply - tRecv) / 1000 + "\n";
    }

    static void handleConnection(Socket socket) {
        try (socket;
             BufferedReader in = new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.US_ASCII));
             OutputStream out = socket.getOutputStream()) {
            String line = in.readLine();
            long tRecv = System.nanoTime();
            if (line == null) return;
            String[] parts = line.trim().split(" ");
            String reqId = parts[0];
            long cpuUs = Long.parseLong(parts[1]);

            if (inSystem.incrementAndGet() > maxInSystem) {
                inSystem.decrementAndGet();
                out.write((reqId + " REJ\n").getBytes(StandardCharsets.US_ASCII));
                return;
            }
            long ioStart = System.nanoTime();
            Thread.sleep(ioWaitNs / 1_000_000, (int) (ioWaitNs % 1_000_000));  // unmounts
            long ioDone = ioStart + ioWaitNs;  // nominal end; the gap to cpuStart is waiting for a carrier
            long cpuStart = System.nanoTime();
            burnUs(cpuUs);
            long cpuEnd = System.nanoTime();
            inSystem.decrementAndGet();
            long reply = System.nanoTime();
            out.write(okLine(reqId, tRecv, ioStart, ioDone, cpuStart, cpuEnd, reply).getBytes(StandardCharsets.US_ASCII));
        } catch (IOException | InterruptedException | RuntimeException ignored) {
            // A broken connection only loses that one request; the client counts it as an error.
        }
    }

    public static void main(String[] args) throws Exception {
        int port = 9100;
        for (int i = 0; i < args.length; i++) {
            switch (args[i]) {
                case "--port" -> port = Integer.parseInt(args[++i]);
                case "--io-wait-ms" -> ioWaitNs = (long) (Double.parseDouble(args[++i]) * 1_000_000);
                case "--max-in-system" -> maxInSystem = Integer.parseInt(args[++i]);
                default -> throw new IllegalArgumentException("unknown argument " + args[i]);
            }
        }
        use1msTimer();
        calibrate();
        try (ServerSocket listener = new ServerSocket();
             ExecutorService executor = Executors.newVirtualThreadPerTaskExecutor()) {
            listener.bind(new InetSocketAddress("127.0.0.1", port), 1024);
            System.out.printf("READY loom port=%d iterations_per_us=%.3f carriers=%s%n", port, iterationsPerUs,
                    System.getProperty("jdk.virtualThreadScheduler.parallelism", "default"));
            System.out.flush();
            while (true) {
                Socket socket = listener.accept();
                socket.setTcpNoDelay(true);
                executor.submit(() -> handleConnection(socket));
            }
        }
    }
}

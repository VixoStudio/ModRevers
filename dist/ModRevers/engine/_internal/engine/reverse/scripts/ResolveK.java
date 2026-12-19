import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.FileReader;
import java.io.FileWriter;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * ResolveK — вызывает suw.rt.K.d(name, a1, a2) для каждого сайта из TSV
 * и печатает результат как TSV: id \t escaped-строка (каждый символ как юникод-эскейп).
 * Аргументы (int-выражения) подставляются ВЕРБАТИМ — приоритеты совпадают с исходником.
 * Запуск: java -cp <SuwClient.jar>:<этот класс> ResolveK <sites.tsv> <results.tsv>
 */
public class ResolveK {
    public static void main(String[] args) throws Exception {
        Class<?> k = Class.forName("suw.rt.K");
        Method d = k.getMethod("d", String.class, int.class, int.class);
        List<String[]> rows = new ArrayList<>();
        try (BufferedReader br = new BufferedReader(new FileReader(args[0], StandardCharsets.UTF_8))) {
            String ln;
            while ((ln = br.readLine()) != null) {
                if (ln.isEmpty()) continue;
                int t1 = ln.indexOf('\t');
                int t2 = ln.indexOf('\t', t1 + 1);
                if (t2 < 0) continue;
                rows.add(new String[]{ ln.substring(0, t1), ln.substring(t1 + 1, t2), ln.substring(t2 + 1) });
            }
        }
        StringBuilder gen = new StringBuilder();
        gen.append("import suw.rt.K;\npublic class GenResolve {\n")
           .append("  static String[] out = new String[").append(rows.size()).append("];\n")
           .append("  public static void main(String[] a) {\n");
        int batches = (rows.size() + 499) / 500;
        for (int b = 0; b < batches; b++) gen.append("    m").append(b).append("();\n");
        gen.append("    report(\"").append(args[1].replace("\\", "\\\\")).append("\");\n")
           .append("  }\n");
        for (int b = 0; b < batches; b++) {
            gen.append("  static void m").append(b).append("() {\n");
            int lo = b * 500;
            int hi = Math.min(rows.size(), lo + 500);
            for (int i = lo; i < hi; i++) {
                String name = rows.get(i)[1];
                String callArgs = rows.get(i)[2];
                gen.append("    try { out[").append(i).append("] = K.d(\"").append(name)
                   .append("\", ").append(callArgs).append("); } catch (Throwable t) { out[")
                   .append(i).append("] = null; }\n");
            }
            gen.append("  }\n");
        }
        gen.append("  static void report(String path) {\n")
           .append("    StringBuilder all = new StringBuilder();\n")
           .append("    for (int i = 0; i < out.length; i++) {\n")
           .append("      String s = out[i];\n")
           .append("      StringBuilder sb = new StringBuilder();\n")
           .append("      sb.append(i).append('\\t');\n")
           .append("      if (s == null) { sb.append(\"<FAIL>\"); }\n")
           .append("      else { for (int j = 0; j < s.length(); j++) { char c = s.charAt(j);\n")
           .append("        if (c >= 32 && c <= 126 && c != '\\\\' && c != '\"') sb.append(c);\n")
           .append("        else sb.append(String.format(\"\\\\u%04x\", (int) c)); } }\n")
           .append("      all.append(sb).append('\\n');\n")
           .append("    }\n")
           .append("    try { java.nio.file.Files.writeString(java.nio.file.Path.of(path), all.toString(), java.nio.charset.StandardCharsets.UTF_8); } catch (Throwable t) { t.printStackTrace(); }\n")
           .append("  }\n}");
        try (var fw = java.nio.file.Files.newBufferedWriter(java.nio.file.Path.of("GenResolve.java"), StandardCharsets.UTF_8)) { fw.write(gen.toString()); }

        Process p = new ProcessBuilder("javac", "-encoding", "UTF-8", "-cp", System.getProperty("java.class.path"), "GenResolve.java")
                .inheritIO().start();
        if (p.waitFor() != 0) { System.err.println("javac GenResolve FAILED"); System.exit(2); }
        new java.io.File(args[1]).delete();
        p = new ProcessBuilder("java", "-cp", System.getProperty("java.class.path") + ";.", "GenResolve")
                .inheritIO().start();
        int code = p.waitFor();
        System.out.println("resolve exit: " + code);
    }
}

import org.objectweb.asm.ClassReader;
import org.objectweb.asm.ClassWriter;
import org.objectweb.asm.ClassVisitor;
import org.objectweb.asm.FieldVisitor;
import org.objectweb.asm.MethodVisitor;
import org.objectweb.asm.Opcodes;

import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipOutputStream;

/**
 * Awiden — делает копию jar'а, где все private/protected поля и методы
 * стали public (флаги ACC_PUBLIC, сняты ACC_PRIVATE/ACC_PROTECTED).
 * Нужен для компиляции декомпилятов, которые лезут в private-члены MC
 * (оригинальные клиенты собирались против патченого MC-jar).
 * Использование: java Awiden <in.jar> <out.jar>
 */
public class Awiden {
    public static void main(String[] args) throws Exception {
        if (args.length != 2) { System.err.println("usage: Awiden <in.jar> <out.jar>"); System.exit(2); }
        Path in = Paths.get(args[0]);
        Path out = Paths.get(args[1]);
        int changed = 0, total = 0;
        try (ZipFile zf = new ZipFile(in.toFile());
             ZipOutputStream zo = new ZipOutputStream(Files.newOutputStream(out))) {
            var it = zf.entries();
            while (it.hasMoreElements()) {
                ZipEntry e = it.nextElement();
                ZipEntry ne = new ZipEntry(e.getName());
                ne.setTime(e.getTime());
                zo.putNextEntry(ne);
                if (e.getName().endsWith(".class")) {
                    total++;
                    byte[] bytes = zf.getInputStream(e).readAllBytes();
                    ClassReader cr = new ClassReader(bytes);
                    ClassWriter cw = new ClassWriter(0);
                    ClassVisitor cv = new ClassVisitor(Opcodes.ASM9, cw) {
                        @Override
                        public void visit(int version, int access, String name, String signature,
                                          String superName, String[] interfaces) {
                            super.visit(version, pub(access), name, signature, superName, interfaces);
                        }
                        @Override
                        public FieldVisitor visitField(int access, String name, String descriptor,
                                                       String signature, Object value) {
                            return super.visitField(pub(access), name, descriptor, signature, value);
                        }
                        @Override
                        public MethodVisitor visitMethod(int access, String name, String descriptor,
                                                         String signature, String[] exceptions) {
                            return super.visitMethod(pub(access), name, descriptor, signature, exceptions);
                        }
                    };
                    cr.accept(cv, 0);
                    zo.write(cw.toByteArray());
                    changed++;
                } else {
                    try (InputStream is = zf.getInputStream(e)) { is.transferTo(zo); }
                }
            }
        }
        System.out.println("Awiden: classes=" + total + ", rewritten=" + changed + " -> " + out);
    }

    static int pub(int access) {
        // сбросить private/protected, поставить public
        int a = (access & ~(Opcodes.ACC_PRIVATE | Opcodes.ACC_PROTECTED)) | Opcodes.ACC_PUBLIC;
        return a;
    }
}

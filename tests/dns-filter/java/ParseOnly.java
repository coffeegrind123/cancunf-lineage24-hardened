import com.sun.source.util.JavacTask;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.StandardJavaFileManager;
import javax.tools.ToolProvider;

/** Reports syntax errors in files that need the whole framework to typecheck. */
public final class ParseOnly {
    public static void main(String[] args) throws Exception {
        List<Path> paths = new ArrayList<>();
        for (String arg : args) {
            paths.add(Path.of(arg));
        }
        JavaCompiler javac = ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> found = new DiagnosticCollector<>();
        try (StandardJavaFileManager files = javac.getStandardFileManager(found, null, null)) {
            JavacTask task = (JavacTask) javac.getTask(null, files, found, null, null,
                    files.getJavaFileObjectsFromPaths(paths));
            task.parse();
        }
        boolean failed = false;
        for (Diagnostic<?> d : found.getDiagnostics()) {
            System.err.println(d);
            failed |= d.getKind() == Diagnostic.Kind.ERROR;
        }
        if (failed) {
            System.exit(1);
        }
        System.out.println("parsed " + paths.size() + " file(s)");
    }
}

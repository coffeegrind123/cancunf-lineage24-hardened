package android.os;

/** Hidden in the public SDK; for the CI typecheck. */
public final class ServiceManager {
    public static IBinder getService(String name) {
        throw new UnsupportedOperationException(name);
    }

    private ServiceManager() {}
}

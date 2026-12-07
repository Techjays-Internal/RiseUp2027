import "server-only";

export function createKeyedLock() {
    const busy = new Set<string>();
    return {
        isLocked: (key: string) => busy.has(key),
        async run<T>(key: string, fn: () => Promise<T>): Promise<T> {
            busy.add(key);
            try {
                return await fn();
            } finally {
                busy.delete(key);
            }
        },
    };
}

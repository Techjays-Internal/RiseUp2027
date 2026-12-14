export async function register() {
    if (process.env.NEXT_RUNTIME === "nodejs") {
        const { registerTelemetry } = await import(
            "./server/telemetry/register"
        );
        registerTelemetry();
        const { recoverInterrupted } = await import(
            "./server/services/marketplace.service"
        );
        await recoverInterrupted().catch((error) =>
            console.error("[procurement] recovery failed:", error),
        );
    }
}

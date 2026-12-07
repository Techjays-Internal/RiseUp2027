import "server-only";
import { EventEmitter } from "node:events";
import type { LiveEvent } from "@/lib/api-types";

const globalBus = globalThis as typeof globalThis & {
    __nextdayLiveBus?: EventEmitter;
};

function bus() {
    if (!globalBus.__nextdayLiveBus) {
        globalBus.__nextdayLiveBus = new EventEmitter();
        globalBus.__nextdayLiveBus.setMaxListeners(0);
    }
    return globalBus.__nextdayLiveBus;
}

export function publishLive(userId: string, event: LiveEvent) {
    bus().emit(userId, event);
}

export function subscribeLive(
    userId: string,
    listener: (event: LiveEvent) => void,
) {
    bus().on(userId, listener);
    return () => {
        bus().off(userId, listener);
    };
}

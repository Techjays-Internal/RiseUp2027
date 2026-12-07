"use client";

import { useEffect, useRef } from "react";
import type { LiveEvent } from "./api-types";

type Listener = (event: LiveEvent) => void;

const listeners = new Set<Listener>();
let source: EventSource | null = null;

const TYPES: LiveEvent["type"][] = [
    "campaign_event",
    "campaign_updated",
    "post_updated",
    "notification",
    "procurement_event",
];

function connect() {
    if (source || typeof window === "undefined") return;
    source = new EventSource("/api/live");
    for (const type of TYPES) {
        source.addEventListener(type, (message) => {
            const event = JSON.parse(
                (message as MessageEvent<string>).data,
            ) as LiveEvent;
            for (const listener of listeners) listener(event);
        });
    }
}

function disconnectIfIdle() {
    if (listeners.size || !source) return;
    source.close();
    source = null;
}

export function useLive(onEvent: Listener) {
    const handler = useRef(onEvent);
    handler.current = onEvent;

    useEffect(() => {
        const listener: Listener = (event) => handler.current(event);
        listeners.add(listener);
        connect();
        return () => {
            listeners.delete(listener);
            disconnectIfIdle();
        };
    }, []);
}

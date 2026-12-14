"use client";

import { usePathname } from "next/navigation";
import { type RefObject, useEffect, useState } from "react";

export function useDismiss(
    ref: RefObject<HTMLElement | null>,
    open: boolean,
    onDismiss: () => void,
) {
    useEffect(() => {
        if (!open) return;
        const onPointer = (e: PointerEvent) => {
            if (ref.current && !ref.current.contains(e.target as Node))
                onDismiss();
        };
        const onKey = (e: KeyboardEvent) => {
            if (e.key === "Escape") onDismiss();
        };
        document.addEventListener("pointerdown", onPointer);
        document.addEventListener("keydown", onKey);
        return () => {
            document.removeEventListener("pointerdown", onPointer);
            document.removeEventListener("keydown", onKey);
        };
    }, [ref, open, onDismiss]);
}

export function useCloseOnNavigate(close: () => void) {
    const pathname = usePathname();
    const [lastPath, setLastPath] = useState(pathname);
    if (pathname !== lastPath) {
        setLastPath(pathname);
        close();
    }
}

"use client";

import { ArrowUp } from "lucide-react";
import type { KeyboardEvent, ReactNode, Ref } from "react";
import { cn } from "@/lib/cn";

export function Composer({
    id,
    label,
    value,
    onChange,
    onSubmit,
    placeholder,
    disabled,
    busy,
    inputRef,
    toolbar,
    above,
    hint = "Enter to send · Shift + Enter for a new line",
}: {
    id: string;
    label: string;
    value: string;
    onChange: (value: string) => void;
    onSubmit: () => void;
    placeholder: string;
    disabled?: boolean;
    busy?: boolean;
    inputRef?: Ref<HTMLTextAreaElement>;
    toolbar?: ReactNode;
    above?: ReactNode;
    hint?: string;
}) {
    const canSend = Boolean(value.trim()) && !busy && !disabled;
    const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
        if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            if (canSend) onSubmit();
        }
    };

    return (
        <form
            onSubmit={(e) => {
                e.preventDefault();
                if (canSend) onSubmit();
            }}
            className="border-t border-line p-3"
        >
            {above}
            <div className="flex items-end gap-2 rounded-2xl border border-line bg-white px-3 py-2 transition-colors focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/10">
                {toolbar}
                <label htmlFor={id} className="sr-only">
                    {label}
                </label>
                <textarea
                    id={id}
                    ref={inputRef}
                    value={value}
                    onChange={(e) => onChange(e.target.value)}
                    onKeyDown={onKeyDown}
                    rows={1}
                    maxLength={2000}
                    placeholder={placeholder}
                    disabled={disabled}
                    className="field-sizing-content max-h-40 min-h-9 flex-1 resize-none bg-transparent py-1.5 text-sm outline-none placeholder:text-faint"
                />
                <button
                    type="submit"
                    disabled={!canSend}
                    aria-label="Send"
                    className={cn(
                        "grid size-9 shrink-0 place-items-center rounded-xl transition-colors",
                        canSend
                            ? "bg-primary text-gold hover:bg-primary-strong"
                            : "bg-surface-muted text-faint",
                    )}
                >
                    <ArrowUp className="size-4" aria-hidden />
                </button>
            </div>
            <p className="mt-1.5 px-1 text-[11px] text-faint">{hint}</p>
        </form>
    );
}

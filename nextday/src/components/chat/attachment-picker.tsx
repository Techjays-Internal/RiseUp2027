"use client";

import {
    Check,
    FileSpreadsheet,
    Loader2,
    Paperclip,
    Upload,
    X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { uploadFile } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import type { DatasetView } from "@/lib/datasets";
import { errorToast } from "@/lib/error-toast";

export const MAX_ATTACHED = 4;

const range = (d: DatasetView) =>
    `${d.profile.start_date} → ${d.profile.end_date} · ${d.profile.item_count} products`;

export function AttachmentPicker({
    datasets,
    selected,
    onChange,
    onUploaded,
    disabled,
}: {
    datasets: DatasetView[];
    selected: string[];
    onChange: (ids: string[]) => void;
    onUploaded: (dataset: DatasetView) => void;
    disabled?: boolean;
}) {
    const [open, setOpen] = useState(false);
    const [uploading, setUploading] = useState(false);
    const root = useRef<HTMLDivElement>(null);
    const input = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (!open) return;
        const close = (e: MouseEvent | KeyboardEvent) => {
            if (
                e instanceof KeyboardEvent
                    ? e.key === "Escape"
                    : !root.current?.contains(e.target as Node)
            ) {
                setOpen(false);
            }
        };
        document.addEventListener("mousedown", close);
        document.addEventListener("keydown", close);
        return () => {
            document.removeEventListener("mousedown", close);
            document.removeEventListener("keydown", close);
        };
    }, [open]);

    const toggle = (id: string) => {
        if (selected.includes(id)) onChange(selected.filter((x) => x !== id));
        else if (selected.length >= MAX_ATTACHED)
            toast.error(`Attach up to ${MAX_ATTACHED} files to a chat.`);
        else onChange([...selected, id]);
    };

    const upload = async (file: File | undefined) => {
        if (!file) return;
        setUploading(true);
        try {
            const { dataset } = await uploadFile<{ dataset: DatasetView }>(
                "/api/datasets",
                file,
            );
            onUploaded(dataset);
            if (selected.length < MAX_ATTACHED)
                onChange([...selected, dataset.id]);
            toast.success(`${dataset.filename} uploaded and attached`);
            setOpen(false);
        } catch (error) {
            errorToast(error, "Couldn't upload the file");
        } finally {
            setUploading(false);
            if (input.current) input.current.value = "";
        }
    };

    return (
        <div ref={root} className="relative">
            <input
                ref={input}
                type="file"
                accept=".csv,.tsv,.txt,text/csv"
                className="sr-only"
                tabIndex={-1}
                onChange={(e) => upload(e.target.files?.[0])}
            />
            <button
                type="button"
                onClick={() => setOpen((v) => !v)}
                disabled={disabled}
                aria-label="Attach sales files"
                aria-expanded={open}
                className={cn(
                    "grid size-9 shrink-0 place-items-center rounded-xl text-muted transition-colors hover:bg-surface-muted hover:text-ink disabled:opacity-50",
                    selected.length > 0 && "text-primary",
                )}
            >
                <Paperclip className="size-4" aria-hidden />
            </button>
            {open && (
                <div className="absolute bottom-11 left-0 z-20 w-80 rounded-2xl border border-line bg-surface p-2 shadow-lg shadow-primary/10">
                    <p className="px-2 pt-1 pb-2 text-xs font-medium text-muted">
                        Attach sales files to this chat
                    </p>
                    <ul className="max-h-64 space-y-0.5 overflow-y-auto">
                        {datasets.length === 0 && (
                            <li className="px-2 py-3 text-sm text-muted">
                                No sales files yet. Upload a CSV with date, item
                                and quantity columns.
                            </li>
                        )}
                        {datasets.map((d) => {
                            const on = selected.includes(d.id);
                            return (
                                <li key={d.id}>
                                    <button
                                        type="button"
                                        onClick={() => toggle(d.id)}
                                        className={cn(
                                            "flex w-full items-start gap-2.5 rounded-xl px-2 py-2 text-left transition-colors hover:bg-surface-muted",
                                            on &&
                                                "bg-primary-soft hover:bg-primary-soft",
                                        )}
                                    >
                                        <span
                                            className={cn(
                                                "mt-0.5 grid size-4 shrink-0 place-items-center rounded border",
                                                on
                                                    ? "border-primary bg-primary text-gold"
                                                    : "border-line-strong",
                                            )}
                                        >
                                            {on && (
                                                <Check
                                                    className="size-3"
                                                    aria-hidden
                                                />
                                            )}
                                        </span>
                                        <span className="min-w-0">
                                            <span className="block truncate text-sm font-medium text-ink">
                                                {d.filename}
                                            </span>
                                            <span className="block text-xs text-muted">
                                                {range(d)}
                                            </span>
                                        </span>
                                    </button>
                                </li>
                            );
                        })}
                    </ul>
                    <button
                        type="button"
                        onClick={() => input.current?.click()}
                        disabled={uploading}
                        className="mt-1 flex w-full items-center gap-2 rounded-xl border-t border-line px-2 pt-2.5 pb-1.5 text-sm font-medium text-primary hover:text-primary-strong disabled:opacity-60"
                    >
                        {uploading ? (
                            <Loader2
                                className="size-4 animate-spin"
                                aria-hidden
                            />
                        ) : (
                            <Upload className="size-4" aria-hidden />
                        )}
                        Upload a sales file (CSV)
                    </button>
                </div>
            )}
        </div>
    );
}

export function AttachedFiles({
    datasets,
    selected,
    onRemove,
}: {
    datasets: DatasetView[];
    selected: string[];
    onRemove?: (id: string) => void;
}) {
    if (!selected.length) return null;
    const byId = new Map(datasets.map((d) => [d.id, d]));
    return (
        <div className="flex flex-wrap gap-1.5 px-1 pb-2">
            {selected.map((id) => (
                <span
                    key={id}
                    className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-line bg-surface-muted py-1 pr-1.5 pl-2.5 text-xs text-ink-soft"
                >
                    <FileSpreadsheet
                        className="size-3.5 shrink-0 text-primary"
                        aria-hidden
                    />
                    <span className="truncate">
                        {byId.get(id)?.filename ?? "Sales file"}
                    </span>
                    {onRemove && (
                        <button
                            type="button"
                            onClick={() => onRemove(id)}
                            aria-label={`Detach ${byId.get(id)?.filename ?? "file"}`}
                            className="grid size-4 place-items-center rounded-full text-muted hover:bg-line hover:text-ink"
                        >
                            <X className="size-3" aria-hidden />
                        </button>
                    )}
                </span>
            ))}
        </div>
    );
}

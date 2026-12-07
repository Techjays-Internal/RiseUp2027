"use client";

import { Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { uploadFile } from "@/lib/api-client";
import { errorToast } from "@/lib/error-toast";

export function UploadButton<T>({
    path,
    label,
    onUploaded,
    variant = "primary",
}: {
    path: string;
    label: string;
    onUploaded: (result: T) => void;
    variant?: "primary" | "secondary";
}) {
    const input = useRef<HTMLInputElement>(null);
    const [busy, setBusy] = useState(false);

    const upload = async (file: File | undefined) => {
        if (!file) return;
        setBusy(true);
        try {
            onUploaded(await uploadFile<T>(path, file));
        } catch (error) {
            errorToast(error, "Couldn't upload the file");
        } finally {
            setBusy(false);
            if (input.current) input.current.value = "";
        }
    };

    return (
        <>
            <input
                ref={input}
                type="file"
                accept=".csv,.tsv,.txt,text/csv"
                className="sr-only"
                tabIndex={-1}
                onChange={(e) => upload(e.target.files?.[0])}
            />
            <Button
                variant={variant}
                size="sm"
                loading={busy}
                onClick={() => input.current?.click()}
            >
                <Upload className="size-4" aria-hidden />
                {label}
            </Button>
        </>
    );
}

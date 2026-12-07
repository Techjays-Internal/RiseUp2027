import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/cn";

interface FieldProps {
    id: string;
    label: string;
    hint?: string;
    error?: string;
    children: ReactNode;
}

export function Field({ id, label, hint, error, children }: FieldProps) {
    return (
        <div className="space-y-1.5">
            <label
                htmlFor={id}
                className="block text-sm font-medium text-ink-soft"
            >
                {label}
            </label>
            {children}
            {error ? (
                <p
                    id={`${id}-error`}
                    role="alert"
                    className="text-xs font-medium text-rose-600"
                >
                    {error}
                </p>
            ) : hint ? (
                <p id={`${id}-hint`} className="text-xs text-muted">
                    {hint}
                </p>
            ) : null}
        </div>
    );
}

interface InputProps extends ComponentProps<"input"> {
    icon?: ReactNode;
    trailing?: ReactNode;
    invalid?: boolean;
}

export function Input({
    icon,
    trailing,
    invalid,
    className,
    ...rest
}: InputProps) {
    return (
        <div
            className={cn(
                "flex h-12 items-center gap-2.5 rounded-2xl border bg-white px-3.5 transition-colors focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/15",
                invalid ? "border-rose-400" : "border-line",
                className,
            )}
        >
            {icon && <span className="text-faint">{icon}</span>}
            <input
                className="h-full min-w-0 flex-1 bg-transparent text-[15px] text-ink outline-none placeholder:text-faint"
                aria-invalid={invalid || undefined}
                {...rest}
            />
            {trailing}
        </div>
    );
}

import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/cn";

type Variant = "primary" | "dark" | "secondary" | "ghost";
type Size = "sm" | "md" | "lg";

const VARIANTS: Record<Variant, string> = {
    primary:
        "bg-primary text-gold shadow-[0_6px_16px_-6px_rgb(91_70_50/0.45)] hover:bg-primary-strong",
    dark: "bg-ink text-white hover:bg-ink-soft",
    secondary: "glass-strong text-ink hover:bg-white",
    ghost: "text-ink-soft hover:bg-white/70",
};

const SIZES: Record<Size, string> = {
    sm: "h-9 gap-1.5 rounded-xl px-3.5 text-sm",
    md: "h-10 gap-2 rounded-xl px-4 text-sm",
    lg: "h-12 gap-2 rounded-2xl px-5 text-[15px]",
};

const BASE =
    "inline-flex shrink-0 items-center justify-center font-medium transition-colors duration-150 disabled:pointer-events-none disabled:opacity-50";

interface StyleProps {
    variant?: Variant;
    size?: Size;
    className?: string;
}

export function buttonClass({
    variant = "primary",
    size = "md",
    className,
}: StyleProps = {}): string {
    return cn(BASE, VARIANTS[variant], SIZES[size], className);
}

interface ButtonProps extends ComponentProps<"button">, StyleProps {
    loading?: boolean;
    icon?: ReactNode;
}

export function Button({
    variant,
    size,
    className,
    loading,
    icon,
    children,
    disabled,
    ...rest
}: ButtonProps) {
    return (
        <button
            type="button"
            className={buttonClass({ variant, size, className })}
            disabled={disabled || loading}
            aria-busy={loading || undefined}
            {...rest}
        >
            {loading ? (
                <span className="size-4 animate-spin rounded-full border-2 border-current border-r-transparent" />
            ) : (
                icon
            )}
            {children}
        </button>
    );
}

interface LinkButtonProps extends ComponentProps<typeof Link>, StyleProps {
    icon?: ReactNode;
}

export function LinkButton({
    variant,
    size,
    className,
    icon,
    children,
    ...rest
}: LinkButtonProps) {
    return (
        <Link className={buttonClass({ variant, size, className })} {...rest}>
            {icon}
            {children}
        </Link>
    );
}

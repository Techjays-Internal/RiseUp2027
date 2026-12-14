import { Bot } from "lucide-react";

export function AssistantAvatar() {
    return (
        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-primary-soft text-primary-strong">
            <Bot className="size-4" aria-hidden />
        </span>
    );
}

export function TypingIndicator({ step }: { step?: string }) {
    return (
        <div
            className="flex items-center gap-2.5"
            role="status"
            aria-label={step ?? "Assistant is typing"}
        >
            <AssistantAvatar />
            <span className="flex gap-1 rounded-2xl rounded-tl-md bg-white/85 px-4 py-3.5 shadow-sm">
                {[0, 150, 300].map((d) => (
                    <span
                        key={d}
                        className="size-1.5 rounded-full bg-faint motion-safe:animate-bounce"
                        style={{ animationDelay: `${d}ms` }}
                    />
                ))}
            </span>
            {step ? (
                <span className="min-w-0 truncate text-xs text-muted motion-safe:animate-[nd-fade_200ms_ease-out_both]">
                    {step}
                </span>
            ) : null}
        </div>
    );
}

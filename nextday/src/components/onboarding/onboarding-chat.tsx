"use client";

import { ArrowRight, RotateCcw, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ChatMessageBubble } from "@/components/chat/chat-message";
import { Composer } from "@/components/chat/composer";
import { TypingIndicator } from "@/components/chat/typing-indicator";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import type {
    ChatMessage,
    OnboardingState,
    OnboardingTurnResponse,
} from "@/lib/api-types";
import { errorToast } from "@/lib/error-toast";
import { ROUTES } from "@/lib/routes";
import { ProfilePanel } from "./profile-panel";

export function OnboardingChat() {
    const router = useRouter();
    const [state, setState] = useState<OnboardingState | null>(null);
    const [loadFailed, setLoadFailed] = useState(false);
    const [input, setInput] = useState("");
    const [sending, setSending] = useState(false);
    const scrollRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLTextAreaElement>(null);

    const load = useCallback(async (restart = false) => {
        setLoadFailed(false);
        try {
            setState(
                await api<OnboardingState>("/api/onboarding/session", {
                    body: { restart },
                }),
            );
        } catch (error) {
            setLoadFailed(true);
            errorToast(error, "Couldn't start the conversation");
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    const messageCount = state?.session.messages.length ?? 0;
    useEffect(() => {
        if (messageCount || sending) {
            scrollRef.current?.scrollTo({
                top: scrollRef.current.scrollHeight,
                behavior: "smooth",
            });
        }
    }, [messageCount, sending]);

    const send = async () => {
        const content = input.trim();
        if (!state || !content || sending) return;
        const optimistic: ChatMessage = {
            role: "user",
            content,
            at: new Date().toISOString(),
        };
        setState({
            ...state,
            session: {
                ...state.session,
                messages: [...state.session.messages, optimistic],
            },
        });
        setInput("");
        setSending(true);
        try {
            const turn = await api<OnboardingTurnResponse>(
                `/api/onboarding/session/${state.session.id}/messages`,
                {
                    body: { content },
                },
            );
            setState((s) =>
                s
                    ? {
                          profile: turn.profile,
                          session: {
                              ...s.session,
                              complete: turn.complete,
                              messages: [...s.session.messages, turn.reply],
                          },
                      }
                    : s,
            );
        } catch (error) {
            setState((s) =>
                s
                    ? {
                          ...s,
                          session: {
                              ...s.session,
                              messages: s.session.messages.filter(
                                  (m) => m !== optimistic,
                              ),
                          },
                      }
                    : s,
            );
            setInput(content);
            errorToast(error, "Message not sent");
        } finally {
            setSending(false);
            requestAnimationFrame(() => inputRef.current?.focus());
        }
    };

    const complete = state?.session.complete;

    return (
        <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[1fr_320px]">
            <Card
                strong
                className="flex min-h-[560px] flex-col overflow-hidden p-0 lg:min-h-0"
            >
                <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
                    <div className="flex items-center gap-3">
                        <span className="grid size-9 place-items-center rounded-xl bg-gold-soft text-gold-ink">
                            <Sparkles className="size-4" aria-hidden />
                        </span>
                        <div>
                            <p className="font-medium">Set up your business</p>
                            <p className="text-xs text-muted">
                                About a minute · you can skip optional questions
                            </p>
                        </div>
                    </div>
                    <button
                        type="button"
                        onClick={() => load(true)}
                        disabled={!state || sending}
                        className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs text-muted transition-colors hover:bg-surface-muted hover:text-ink disabled:opacity-50"
                    >
                        <RotateCcw className="size-3.5" aria-hidden /> Start
                        over
                    </button>
                </div>

                <div
                    ref={scrollRef}
                    className="flex-1 space-y-4 overflow-y-auto px-5 py-6"
                    aria-live="polite"
                >
                    {!state && !loadFailed && (
                        <div className="space-y-3">
                            <div className="h-16 w-3/4 animate-pulse rounded-2xl bg-white/60" />
                            <div className="h-10 w-1/2 animate-pulse rounded-2xl bg-white/50" />
                        </div>
                    )}
                    {loadFailed && (
                        <div className="flex flex-col items-center gap-3 py-10 text-center">
                            <p className="text-sm text-muted">
                                We couldn't load the conversation.
                            </p>
                            <Button
                                variant="secondary"
                                size="sm"
                                onClick={() => load()}
                            >
                                Try again
                            </Button>
                        </div>
                    )}
                    {state?.session.messages.map((m) => (
                        <ChatMessageBubble
                            key={`${m.role}-${m.at}`}
                            message={m}
                        />
                    ))}
                    {sending && <TypingIndicator />}
                </div>

                {complete ? (
                    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-success-soft/60 px-5 py-4">
                        <div>
                            <p className="font-medium text-success-ink">
                                You're all set
                            </p>
                            <p className="text-xs text-success-ink/80">
                                Your business profile is saved.
                            </p>
                        </div>
                        <Button
                            onClick={() => {
                                router.replace(ROUTES.dashboard);
                                router.refresh();
                            }}
                        >
                            Go to dashboard{" "}
                            <ArrowRight className="size-4" aria-hidden />
                        </Button>
                    </div>
                ) : (
                    <Composer
                        id="onboarding-input"
                        label="Your answer"
                        value={input}
                        onChange={setInput}
                        onSubmit={send}
                        placeholder={state ? "Type your answer…" : "Loading…"}
                        disabled={!state}
                        busy={sending}
                        inputRef={inputRef}
                    />
                )}
            </Card>

            <Card className="p-5">
                <ProfilePanel profile={state?.profile ?? null} />
            </Card>
        </div>
    );
}

"use client";

import { History, Sparkles } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import type {
    ChatDetail,
    ChatMessage,
    ChatSummary,
    ChatTurnResponse,
    MarketingPostView,
} from "@/lib/api-types";
import { cn } from "@/lib/cn";
import type { DatasetView } from "@/lib/datasets";
import { errorToast } from "@/lib/error-toast";
import { ROUTES } from "@/lib/routes";
import { useLive } from "@/lib/use-live";
import { AttachedFiles, AttachmentPicker } from "./attachment-picker";
import { ChatMessageBubble } from "./chat-message";
import { Composer } from "./composer";
import { SessionList } from "./session-list";
import { TypingIndicator } from "./typing-indicator";

interface ChatView {
    id: string | null;
    title: string;
    messages: ChatMessage[];
    posts: Record<string, MarketingPostView>;
}

const DRAFT: ChatView = {
    id: null,
    title: "New chat",
    messages: [],
    posts: {},
};

const DATA_SUGGESTIONS = [
    "What are my best sellers?",
    "How much will I sell tomorrow?",
    "Which weekday is busiest?",
    "Where am I wasting the most?",
    "Chart weekly sales for the last two months",
];
const LAYOUT = "flex h-[calc(100dvh-8.5rem)] min-h-[480px] gap-3";

function goTo(id: string | null, replace = false) {
    const url = id ? `${ROUTES.chat}?c=${encodeURIComponent(id)}` : ROUTES.chat;
    if (replace) window.history.replaceState(null, "", url);
    else window.history.pushState(null, "", url);
}

export function ChatSkeleton() {
    return (
        <div className={LAYOUT}>
            <Card className="hidden w-72 shrink-0 flex-col gap-2 p-3 md:flex">
                <div className="h-10 animate-pulse rounded-xl bg-white/60" />
                {[0, 1, 2, 3].map((n) => (
                    <div
                        key={n}
                        className="h-12 animate-pulse rounded-xl bg-white/40"
                    />
                ))}
            </Card>
            <Card strong className="flex-1 p-6">
                <div className="h-6 w-48 animate-pulse rounded-lg bg-white/60" />
            </Card>
        </div>
    );
}

export function ChatWorkspace({
    initialSessions,
    initialDatasets,
    suggestions,
    firstName,
    businessName,
}: {
    initialSessions: ChatSummary[];
    initialDatasets: DatasetView[];
    suggestions: string[];
    firstName?: string;
    businessName?: string;
}) {
    const activeId = useSearchParams().get("c");
    const [sessions, setSessions] = useState(initialSessions);
    const [chat, setChat] = useState<ChatView>(DRAFT);
    const [loading, setLoading] = useState(false);
    const [sending, setSending] = useState(false);
    const [input, setInput] = useState("");
    const [showList, setShowList] = useState(false);
    const [liveStep, setLiveStep] = useState<string | undefined>();
    const [datasets, setDatasets] = useState(initialDatasets);
    const [attached, setAttached] = useState<string[]>([]);
    const shownId = useRef<string | null>(null);
    const scrollRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLTextAreaElement>(null);

    useEffect(() => {
        if (activeId === shownId.current) return;
        shownId.current = activeId;
        if (!activeId) {
            setChat(DRAFT);
            setAttached([]);
            return;
        }
        let ignore = false;
        let done = false;
        setLoading(true);
        setChat({ ...DRAFT, id: activeId, title: "" });
        api<ChatDetail>(`/api/chats/${activeId}`)
            .then((detail) => {
                if (ignore) return;
                setChat(detail);
                setAttached(detail.datasetIds ?? []);
            })
            .catch((error) => {
                if (ignore) return;
                errorToast(error, "Couldn't open this chat");
                shownId.current = null;
                setChat(DRAFT);
                goTo(null, true);
            })
            .finally(() => {
                done = true;
                if (!ignore) setLoading(false);
            });
        return () => {
            ignore = true;
            if (!done && shownId.current === activeId) shownId.current = null;
        };
    }, [activeId]);

    useLive((event) => {
        if (
            event.type === "campaign_event" &&
            event.chatSessionId &&
            event.chatSessionId === shownId.current
        ) {
            setLiveStep(event.event.summary);
        }
    });

    const messageCount = chat.messages.length;
    useEffect(() => {
        if (messageCount || sending) {
            scrollRef.current?.scrollTo({
                top: scrollRef.current.scrollHeight,
                behavior: "smooth",
            });
        }
    }, [messageCount, sending]);

    const newChat = (replace = false) => {
        shownId.current = null;
        setChat(DRAFT);
        setAttached([]);
        setInput("");
        setShowList(false);
        goTo(null, replace);
        requestAnimationFrame(() => inputRef.current?.focus());
    };

    const openChat = (id: string) => {
        setShowList(false);
        if (id !== activeId) goTo(id);
    };

    const deleteChat = async (id: string) => {
        try {
            await api(`/api/chats/${id}`, { method: "DELETE" });
            setSessions((list) => list.filter((s) => s.id !== id));
            if (id === activeId) newChat(true);
            toast.success("Chat deleted");
        } catch (error) {
            errorToast(error, "Couldn't delete the chat");
        }
    };

    const send = async (text?: string) => {
        const content = (text ?? input).trim();
        if (!content || sending || loading) return;
        const question: ChatMessage = {
            role: "user",
            content,
            at: new Date().toISOString(),
            ...(attached.length ? { datasetIds: attached } : {}),
        };
        setChat((c) => ({ ...c, messages: [...c.messages, question] }));
        setInput("");
        setLiveStep(undefined);
        setSending(true);

        let id = chat.id;
        try {
            if (!id) {
                const created = await api<ChatDetail>("/api/chats", {
                    method: "POST",
                });
                id = created.id;
                shownId.current = id;
                setChat((c) => ({
                    ...c,
                    id: created.id,
                    title: created.title,
                }));
                setSessions((list) => [
                    {
                        id: created.id,
                        title: created.title,
                        createdAt: created.createdAt,
                        updatedAt: created.updatedAt,
                        messageCount: 0,
                    },
                    ...list,
                ]);
                goTo(id, true);
            }
            const sessionId = id;
            const turn = await api<ChatTurnResponse>(
                `/api/chats/${sessionId}/messages`,
                {
                    body: { content, datasetIds: attached },
                },
            );
            if (shownId.current === sessionId) {
                setChat((c) => ({
                    ...c,
                    title: turn.title,
                    messages: [...c.messages, turn.reply],
                    posts: { ...c.posts, ...turn.posts },
                }));
            }
            setSessions((list) => {
                const existing = list.find((s) => s.id === sessionId);
                if (!existing) return list;
                const updated = {
                    ...existing,
                    title: turn.title,
                    updatedAt: turn.updatedAt,
                    messageCount: existing.messageCount + 2,
                };
                return [updated, ...list.filter((s) => s.id !== sessionId)];
            });
        } catch (error) {
            if (shownId.current === id) {
                setChat((c) => ({
                    ...c,
                    messages: c.messages.filter((m) => m !== question),
                }));
                setInput(content);
            }
            errorToast(error, "Message not sent");
        } finally {
            setSending(false);
            setLiveStep(undefined);
            requestAnimationFrame(() => inputRef.current?.focus());
        }
    };

    const rate = async (
        message: ChatMessage,
        rating: "up" | "down" | null,
        note?: string,
    ) => {
        if (!chat.id) return;
        try {
            await api(`/api/chats/${chat.id}/feedback`, {
                body: { at: message.at, rating, note },
            });
            const feedback = rating
                ? { rating, ...(note ? { note } : {}) }
                : undefined;
            setChat((c) => ({
                ...c,
                messages: c.messages.map((m) =>
                    m.at === message.at && m.role === "assistant"
                        ? { ...m, feedback }
                        : m,
                ),
            }));
            if (rating)
                toast.success(
                    "Thanks, the assistant will take this into account.",
                );
        } catch (error) {
            errorToast(error, "Couldn't save your feedback");
        }
    };

    const empty = !loading && chat.messages.length === 0;
    const shownSuggestions = attached.length ? DATA_SUGGESTIONS : suggestions;

    return (
        <div className={LAYOUT}>
            <Card
                className={cn(
                    "w-full shrink-0 flex-col overflow-hidden p-0 md:w-72",
                    showList ? "flex" : "hidden md:flex",
                )}
            >
                <SessionList
                    sessions={sessions}
                    activeId={activeId}
                    onNew={() => newChat()}
                    onOpen={openChat}
                    onDelete={deleteChat}
                />
            </Card>

            <Card
                strong
                className={cn(
                    "min-w-0 flex-1 flex-col overflow-hidden p-0",
                    showList ? "hidden md:flex" : "flex",
                )}
            >
                <div className="flex items-center gap-3 border-b border-line px-5 py-3.5">
                    <button
                        type="button"
                        onClick={() => setShowList(true)}
                        className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium text-muted hover:bg-surface-muted hover:text-ink md:hidden"
                    >
                        <History className="size-4" aria-hidden /> All chats
                    </button>
                    <h1 className="min-w-0 truncate font-medium">
                        {loading ? (
                            <span className="inline-block h-5 w-40 animate-pulse rounded bg-white/70" />
                        ) : (
                            chat.title
                        )}
                    </h1>
                </div>

                <div
                    ref={scrollRef}
                    className="flex-1 overflow-y-auto px-5 py-6"
                    aria-live="polite"
                >
                    {loading && (
                        <div className="mx-auto max-w-3xl space-y-3">
                            <div className="ml-auto h-10 w-1/3 animate-pulse rounded-2xl bg-white/60" />
                            <div className="h-20 w-2/3 animate-pulse rounded-2xl bg-white/50" />
                        </div>
                    )}
                    {empty && !sending && (
                        <div className="mx-auto flex h-full max-w-lg flex-col items-center justify-center text-center">
                            <span className="grid size-12 place-items-center rounded-2xl bg-gold-soft text-gold-ink">
                                <Sparkles className="size-6" aria-hidden />
                            </span>
                            <h2 className="mt-4 text-lg font-semibold">
                                {firstName
                                    ? `How can I help, ${firstName}?`
                                    : "How can I help?"}
                            </h2>
                            <p className="mt-1 mb-6 text-sm text-muted">
                                {attached.length
                                    ? "Ask about your sales, forecast demand or ask for a chart."
                                    : `Ask about stock planning, Instagram posts or anything about running ${businessName ?? "your business"}. Attach a sales file with the paperclip to ask about your numbers.`}
                            </p>
                            <div className="flex flex-wrap justify-center gap-2">
                                {shownSuggestions.map((s) => (
                                    <button
                                        key={s}
                                        type="button"
                                        onClick={() => send(s)}
                                        className="rounded-full border border-line bg-white/80 px-3.5 py-1.5 text-sm text-ink-soft transition-colors hover:border-primary/40 hover:bg-white hover:text-ink"
                                    >
                                        {s}
                                    </button>
                                ))}
                            </div>
                        </div>
                    )}
                    {!loading && chat.messages.length > 0 && (
                        <div className="mx-auto max-w-3xl space-y-5">
                            {chat.messages.map((m) => (
                                <ChatMessageBubble
                                    key={`${m.role}-${m.at}`}
                                    message={m}
                                    posts={chat.posts}
                                    datasets={datasets}
                                    onRate={
                                        m.role === "assistant"
                                            ? (rating, note) =>
                                                  rate(m, rating, note)
                                            : undefined
                                    }
                                />
                            ))}
                            {sending && <TypingIndicator step={liveStep} />}
                        </div>
                    )}
                </div>

                <div className="mx-auto w-full max-w-3xl">
                    <Composer
                        id="chat-input"
                        label="Message"
                        value={input}
                        onChange={setInput}
                        onSubmit={() => send()}
                        placeholder="Message the assistant…"
                        disabled={loading}
                        busy={sending}
                        inputRef={inputRef}
                        toolbar={
                            <AttachmentPicker
                                datasets={datasets}
                                selected={attached}
                                onChange={setAttached}
                                onUploaded={(d) =>
                                    setDatasets((list) => [d, ...list])
                                }
                                disabled={loading || sending}
                            />
                        }
                        above={
                            <AttachedFiles
                                datasets={datasets}
                                selected={attached}
                                onRemove={(id) =>
                                    setAttached((ids) =>
                                        ids.filter((x) => x !== id),
                                    )
                                }
                            />
                        }
                    />
                </div>
            </Card>
        </div>
    );
}

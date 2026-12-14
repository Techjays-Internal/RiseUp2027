import { requireUser } from "@server/services/auth.service";
import { CHAT_SUGGESTIONS, listChats } from "@server/services/chat.service";
import { listDatasets } from "@server/services/dataset.service";
import { getProfile } from "@server/services/profile.service";
import type { Metadata } from "next";
import { Suspense } from "react";
import { ChatSkeleton, ChatWorkspace } from "@/components/chat/chat-workspace";

export const metadata: Metadata = { title: "Chat" };

async function Chat() {
    const user = await requireUser();
    const [sessions, profile, datasets] = await Promise.all([
        listChats(user.id),
        getProfile(user.id),
        listDatasets(user.id),
    ]);
    return (
        <ChatWorkspace
            initialSessions={sessions}
            initialDatasets={datasets}
            suggestions={CHAT_SUGGESTIONS}
            firstName={profile?.owner_name?.split(" ")[0]}
            businessName={profile?.business_name}
        />
    );
}

export default function ChatPage() {
    return (
        <Suspense fallback={<ChatSkeleton />}>
            <Chat />
        </Suspense>
    );
}

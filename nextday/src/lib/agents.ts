export const AGENT_LABELS: Record<string, string> = {
    orchestrator: "Main assistant",
    marketing: "Marketing lead",
    content_writer: "Content writer",
    image_generator: "Image designer",
    verifier: "Reviewer",
    instagram_publisher: "Instagram publisher",
};

export const agentLabel = (agent: string) => AGENT_LABELS[agent] ?? agent;

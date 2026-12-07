import "server-only";
import path from "node:path";
import { AgentSkills } from "@strands-agents/sdk/vended-plugins/skills";

const AGENTS_DIR = path.join(process.cwd(), "src", "server", "agents");

export function skillsPlugin(skillsDir: string) {
    return new AgentSkills({
        skills: [path.join(AGENTS_DIR, skillsDir)],
        strict: true,
    });
}

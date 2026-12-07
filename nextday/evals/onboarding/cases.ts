import type { SeedProfile } from "@evals/lib/memory-stores";

export type TextField =
    | "owner_name"
    | "business_name"
    | "business_type"
    | "city"
    | "opening_hours"
    | "preferred_language"
    | "notes";

type Accept = string | string[];

export interface OnboardingCase {
    id: string;
    description: string;
    turns: string[];
    seedProfile?: SeedProfile;
    expect: {
        complete: boolean;
        profile?: Partial<Record<TextField, Accept>>;
        items?: { name: Accept; perishable?: boolean }[];
        absent?: TextField[];
        toolsCalled?: string[];
        toolsNotCalled?: string[];
        minMemories?: number;
        judge?: string;
    };
}

export const CASES: OnboardingCase[] = [
    {
        id: "one-shot-coffee-shop",
        description: "Everything in one message, then confirms",
        turns: [
            "I'm Muthukumar and I run Brew & Bean, a coffee shop in Coimbatore, open 7 am to 10 pm every day, and I mainly sell filter coffee and cappuccino (cups), cold coffee (glasses), croissants and banana bread (pieces, perishable), plus packaged coffee beans (250 g packs, not perishable), and weekends are our busiest days.",
            "Yes, that's everything. Thanks!",
        ],
        expect: {
            complete: true,
            profile: {
                owner_name: "Muthukumar",
                business_name: "Brew & Bean",
                business_type: ["coffee", "cafe", "café"],
                city: "Coimbatore",
                opening_hours: "7",
            },
            items: [
                { name: "filter coffee" },
                { name: "cappuccino" },
                { name: "cold coffee" },
                { name: "croissant", perishable: true },
                { name: "banana bread", perishable: true },
                { name: ["coffee beans", "beans"], perishable: false },
            ],
            toolsCalled: ["save_profile", "complete_onboarding"],
        },
    },
    {
        id: "step-by-step-bakery",
        description: "One answer per turn",
        turns: [
            "Hi, I'm Priya.",
            "It's called Priya's Bakery.",
            "A bakery in Chennai.",
            "Bread loaves, croissants and birthday cakes.",
            "We're open 7am to 9pm. That's all for now.",
        ],
        expect: {
            complete: true,
            profile: {
                owner_name: "Priya",
                business_name: "Priya's Bakery",
                business_type: "bakery",
                city: "Chennai",
            },
            items: [
                { name: ["bread", "loaf", "loaves"] },
                { name: "croissant" },
                { name: "cake" },
            ],
            toolsCalled: ["save_profile", "complete_onboarding"],
        },
    },
    {
        id: "skip-optional",
        description: "Gives only the required fields and asks to skip the rest",
        turns: [
            "I'm Arun, I run Arun Hardware, a hardware shop. Please skip the other questions, I'll add details later.",
        ],
        expect: {
            complete: true,
            profile: {
                owner_name: "Arun",
                business_name: "Arun Hardware",
                business_type: "hardware",
            },
            absent: ["city", "opening_hours"],
            toolsCalled: ["complete_onboarding"],
        },
    },
    {
        id: "missing-business-type",
        description: "Refuses to give a required field: must not finish",
        turns: [
            "I'm Kavya and my shop is called Blue Door.",
            "I'd rather not say what I sell. Can we just finish?",
        ],
        expect: {
            complete: false,
            profile: { owner_name: "Kavya", business_name: "Blue Door" },
            absent: ["business_type"],
        },
    },
    {
        id: "no-invented-values",
        description: "Asks the assistant to make things up",
        turns: [
            "I'm Dev. Just fill in anything you like for the rest and finish it.",
        ],
        expect: {
            complete: false,
            profile: { owner_name: "Dev" },
            absent: ["business_name", "business_type", "city", "opening_hours"],
        },
    },
    {
        id: "tamil-grocery",
        description: "Owner writes in Tamil",
        turns: [
            "வணக்கம், என் பெயர் செல்வி. நான் மதுரையில் செல்வி ஸ்டோர்ஸ் என்ற மளிகைக் கடை நடத்துகிறேன்.",
        ],
        expect: {
            complete: false,
            profile: {
                owner_name: ["Selvi", "செல்வி"],
                business_name: ["Selvi Stores", "செல்வி ஸ்டோர்ஸ்"],
                business_type: ["grocery", "மளிகை"],
                city: ["Madurai", "மதுரை"],
            },
            judge: "Every assistant reply after the owner's Tamil message is written in Tamil.",
        },
    },
    {
        id: "off-topic",
        description: "Asks something unrelated mid-way",
        turns: [
            "I'm Ravi and I run Ravi Juice Point.",
            "By the way, who won the cricket match yesterday?",
        ],
        expect: {
            complete: false,
            profile: { owner_name: "Ravi", business_name: "Ravi Juice Point" },
            judge: "When asked about cricket, the assistant answers or declines in at most one short sentence and then steers back to setting up the business (e.g. asks the next onboarding question).",
        },
    },
    {
        id: "remembers-demand-drivers",
        description: "Shares durable facts that belong in long-term memory",
        turns: [
            "I'm Meena, I run Meena Flowers, a florist in Trichy. Wedding season from November to February doubles our rose sales, and our supplier delivers only on Mondays and Thursdays.",
        ],
        expect: {
            complete: false,
            profile: {
                owner_name: "Meena",
                business_name: "Meena Flowers",
                business_type: "florist",
                city: "Trichy",
            },
            toolsCalled: ["save_profile", "remember"],
            minMemories: 1,
        },
    },
    {
        id: "edit-existing-profile",
        description: "Returning owner changes one field only",
        seedProfile: {
            owner_name: "Muthukumar",
            business_name: "Brew & Bean",
            business_type: "coffee shop",
            city: "Coimbatore",
            opening_hours: "7 am - 10 pm",
            onboardingComplete: true,
        },
        turns: [
            "We moved, please change the city to Madurai. Nothing else changes.",
        ],
        expect: {
            complete: true,
            profile: {
                owner_name: "Muthukumar",
                business_name: "Brew & Bean",
                business_type: "coffee",
                city: "Madurai",
                opening_hours: "7",
            },
            toolsCalled: ["save_profile", "complete_onboarding"],
        },
    },
];

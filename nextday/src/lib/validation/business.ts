import { z } from "zod";

export const businessItemSchema = z.object({
    name: z.string().min(1).max(80),
    unit: z
        .string()
        .max(30)
        .optional()
        .describe("e.g. pieces, kg, litres, packs, boxes, servings"),
    perishable: z
        .boolean()
        .optional()
        .describe(
            "True if unsold stock spoils or loses value quickly (fresh food, flowers, dairy, bread)",
        ),
});

export const profileFieldsSchema = z.object({
    owner_name: z.string().max(80).optional(),
    business_name: z.string().max(120).optional(),
    business_type: z
        .string()
        .max(80)
        .optional()
        .describe(
            "What kind of business, e.g. café, bakery, grocery store, pharmacy, restaurant, florist, clothing shop",
        ),
    city: z.string().max(80).optional(),
    opening_hours: z
        .string()
        .max(120)
        .optional()
        .describe("e.g. 6am-10pm, closed Tuesdays"),
    preferred_language: z
        .string()
        .max(40)
        .optional()
        .describe("Language for replies, e.g. English, Tamil"),
    items: z
        .array(businessItemSchema)
        .max(50)
        .optional()
        .describe(
            "Main products sold or stocked daily. Send the full updated list each time.",
        ),
    notes: z
        .string()
        .max(500)
        .optional()
        .describe("Anything else useful: suppliers, busy seasons, customers"),
});

export type ProfileFields = z.infer<typeof profileFieldsSchema>;
export type BusinessItem = z.infer<typeof businessItemSchema>;

export const REQUIRED_PROFILE_FIELDS = [
    "owner_name",
    "business_name",
    "business_type",
] as const;

export const MEMORY_CATEGORIES = [
    "preference",
    "fact",
    "pattern",
    "event",
    "feedback",
] as const;

export const memoryCreateSchema = z.object({
    content: z
        .string()
        .min(3)
        .max(300)
        .describe(
            "One durable fact in a short sentence, e.g. 'Saturdays are busy because of the weekly market'",
        ),
    category: z
        .enum(MEMORY_CATEGORIES)
        .default("fact")
        .describe(
            "preference = how the owner likes things done; fact = about the business; pattern = recurring demand pattern; event = upcoming or recurring event; feedback = owner's reaction to advice",
        ),
});

export const chatMessageSchema = z.object({
    content: z
        .string()
        .trim()
        .min(1, "Type a message")
        .max(2000, "Keep messages under 2000 characters"),
    datasetIds: z
        .array(z.string().regex(/^[a-f0-9]{24}$/i, "Invalid file id"))
        .max(4, "Attach up to 4 files")
        .optional(),
});

export const replyFeedbackSchema = z.object({
    at: z.iso.datetime({ message: "Invalid message time" }),
    rating: z.enum(["up", "down"]).nullable(),
    note: z
        .string()
        .trim()
        .max(500, "Keep the note under 500 characters")
        .optional(),
});

export const approvePostSchema = z.object({
    postId: z.string().regex(/^[a-f\d]{24}$/i, "Invalid post"),
});

import { z } from "zod";
import { ORDER_ACTIONS } from "@/lib/procurement";

export const startRunSchema = z.object({
    list_id: z.string().min(1, "Choose a purchase list"),
});

export const orderActionSchema = z.object({
    action: z.enum(ORDER_ACTIONS),
});

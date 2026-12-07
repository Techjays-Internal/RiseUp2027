import { z } from "zod";

export const MIN_PASSWORD_LENGTH = 8;
export const MAX_PASSWORD_LENGTH = 128;

const email = z
    .email("Enter a valid email address")
    .trim()
    .toLowerCase()
    .max(254);

export const signInSchema = z.object({
    email,
    password: z.string().min(1, "Enter your password").max(MAX_PASSWORD_LENGTH),
});

export const signUpSchema = z.object({
    email,
    password: z
        .string()
        .min(
            MIN_PASSWORD_LENGTH,
            `Use at least ${MIN_PASSWORD_LENGTH} characters`,
        )
        .max(
            MAX_PASSWORD_LENGTH,
            `Use at most ${MAX_PASSWORD_LENGTH} characters`,
        ),
});

export type SignInInput = z.infer<typeof signInSchema>;
export type SignUpInput = z.infer<typeof signUpSchema>;

"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Eye, EyeOff, Lock, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ApiClientError, api } from "@/lib/api-client";
import type { AuthResponse } from "@/lib/api-types";
import { ROUTES } from "@/lib/routes";
import {
    MIN_PASSWORD_LENGTH,
    type SignInInput,
    signInSchema,
    signUpSchema,
} from "@/lib/validation/auth";

export type AuthMode = "sign-in" | "sign-up";

const COPY = {
    "sign-in": {
        endpoint: "/api/auth/sign-in",
        submit: "Sign in",
        passwordAutocomplete: "current-password",
        passwordPlaceholder: "Your password",
    },
    "sign-up": {
        endpoint: "/api/auth/sign-up",
        submit: "Create account",
        passwordAutocomplete: "new-password",
        passwordPlaceholder: `At least ${MIN_PASSWORD_LENGTH} characters`,
    },
} as const;

export function AuthForm({
    mode,
    onSwitchMode,
}: {
    mode: AuthMode;
    onSwitchMode: (mode: AuthMode) => void;
}) {
    const router = useRouter();
    const copy = COPY[mode];
    const [showPassword, setShowPassword] = useState(false);
    const {
        register,
        handleSubmit,
        setError,
        resetField,
        formState: { errors, isSubmitting },
    } = useForm<SignInInput>({
        resolver: zodResolver(mode === "sign-in" ? signInSchema : signUpSchema),
        mode: "onTouched",
    });

    const onSubmit = async (values: SignInInput) => {
        try {
            await api<AuthResponse>(copy.endpoint, { body: values });
            router.replace(
                mode === "sign-up" ? ROUTES.onboarding : ROUTES.dashboard,
            );
            router.refresh();
        } catch (error) {
            if (!(error instanceof ApiClientError)) {
                toast.error("Something went wrong", {
                    description: "Please try again.",
                });
                return;
            }
            if (error.fields?.email || error.fields?.password) {
                if (error.fields.email)
                    setError(
                        "email",
                        { message: error.fields.email },
                        { shouldFocus: true },
                    );
                if (error.fields.password)
                    setError("password", { message: error.fields.password });
                if (error.code === "email_taken") {
                    toast.error("Email already registered", {
                        description: "Sign in with this email instead.",
                        action: {
                            label: "Sign in",
                            onClick: () => onSwitchMode("sign-in"),
                        },
                    });
                }
                return;
            }
            if (error.code === "invalid_credentials") {
                resetField("password");
                toast.error("Couldn't sign you in", {
                    description: error.message,
                });
                return;
            }
            const title =
                error.code === "rate_limited"
                    ? "Too many attempts"
                    : error.code === "network_error"
                      ? "You're offline"
                      : error.status >= 500
                        ? "Server error"
                        : "Request failed";
            toast.error(title, { description: error.message });
        }
    };

    return (
        <form
            onSubmit={handleSubmit(onSubmit)}
            noValidate
            className="space-y-5"
        >
            <Field id="email" label="Email" error={errors.email?.message}>
                <Input
                    id="email"
                    type="email"
                    autoComplete="email"
                    placeholder="you@yourbusiness.com"
                    icon={<Mail className="size-4" aria-hidden />}
                    invalid={!!errors.email}
                    aria-describedby={errors.email ? "email-error" : undefined}
                    {...register("email")}
                />
            </Field>

            <Field
                id="password"
                label="Password"
                error={errors.password?.message}
            >
                <Input
                    id="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete={copy.passwordAutocomplete}
                    placeholder={copy.passwordPlaceholder}
                    icon={<Lock className="size-4" aria-hidden />}
                    invalid={!!errors.password}
                    aria-describedby={
                        errors.password ? "password-error" : undefined
                    }
                    trailing={
                        <button
                            type="button"
                            onClick={() => setShowPassword((v) => !v)}
                            className="rounded-lg p-1 text-faint transition-colors hover:text-ink"
                            aria-label={
                                showPassword ? "Hide password" : "Show password"
                            }
                        >
                            {showPassword ? (
                                <EyeOff className="size-4" />
                            ) : (
                                <Eye className="size-4" />
                            )}
                        </button>
                    }
                    {...register("password")}
                />
            </Field>

            <Button
                type="submit"
                size="lg"
                className="w-full"
                loading={isSubmitting}
            >
                {copy.submit} <ArrowRight className="size-4" aria-hidden />
            </Button>

            <p className="text-center text-sm text-muted">
                {mode === "sign-in"
                    ? "Don't have an account? "
                    : "Already have an account? "}
                <button
                    type="button"
                    onClick={() =>
                        onSwitchMode(mode === "sign-in" ? "sign-up" : "sign-in")
                    }
                    className="font-medium text-primary underline-offset-4 hover:underline"
                >
                    {mode === "sign-in" ? "Create one" : "Sign in"}
                </button>
            </p>
        </form>
    );
}

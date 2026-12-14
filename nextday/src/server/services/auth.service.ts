import "server-only";
import { isDuplicateKeyError } from "@server/db/errors";
import { HttpError } from "@server/http/errors";
import { toAuthUser } from "@server/mappers/user.mapper";
import { userRepository } from "@server/repositories/user.repository";
import {
    burnPasswordCheck,
    hashPassword,
    verifyPassword,
} from "@server/security/password";
import { readSession } from "@server/security/session";
import { redirect } from "next/navigation";
import type { AuthUser } from "@/lib/api-types";
import { ROUTES } from "@/lib/routes";
import type { SignInInput, SignUpInput } from "@/lib/validation/auth";

const invalidCredentials = () =>
    new HttpError(401, "invalid_credentials", "Incorrect email or password.");

export async function signIn({
    email,
    password,
}: SignInInput): Promise<AuthUser> {
    const user = await userRepository.findByEmailWithPassword(email);
    if (!user?.passwordHash) {
        await burnPasswordCheck(password);
        throw invalidCredentials();
    }
    if (!(await verifyPassword(user.passwordHash, password)))
        throw invalidCredentials();

    await userRepository.touchLastLogin(String(user._id));
    return toAuthUser(user);
}

export async function signUp({
    email,
    password,
}: SignUpInput): Promise<AuthUser> {
    try {
        return toAuthUser(
            await userRepository.create({
                email,
                passwordHash: await hashPassword(password),
            }),
        );
    } catch (error) {
        if (isDuplicateKeyError(error)) {
            const message = "An account with this email already exists.";
            throw new HttpError(409, "email_taken", message, {
                email: message,
            });
        }
        throw error;
    }
}

export async function getCurrentUser(): Promise<AuthUser | null> {
    const session = await readSession();
    if (!session) return null;
    const user = await userRepository.findById(session.userId);
    return user ? toAuthUser(user) : null;
}

export async function requireUser(): Promise<AuthUser> {
    const user = await getCurrentUser();
    if (!user) redirect(ROUTES.login);
    return user;
}

export async function requireApiUser(): Promise<AuthUser> {
    const user = await getCurrentUser();
    if (!user)
        throw new HttpError(
            401,
            "unauthenticated",
            "Please sign in to continue.",
        );
    return user;
}

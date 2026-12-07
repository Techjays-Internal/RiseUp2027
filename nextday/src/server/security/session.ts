import "server-only";
import { env } from "@server/config/env";
import { jwtVerify, SignJWT } from "jose";
import { cookies } from "next/headers";

export const SESSION_COOKIE = "nd_session";

const key = () => new TextEncoder().encode(env().SESSION_SECRET);

export async function signSession(userId: string) {
    const ttl = env().SESSION_TTL_HOURS;
    const expiresAt = new Date(Date.now() + ttl * 3_600_000);
    const token = await new SignJWT({})
        .setProtectedHeader({ alg: "HS256" })
        .setSubject(userId)
        .setIssuedAt()
        .setExpirationTime(expiresAt)
        .sign(key());
    return { token, expiresAt };
}

export async function verifySession(token: string | undefined) {
    if (!token) return null;
    try {
        const { payload } = await jwtVerify(token, key(), {
            algorithms: ["HS256"],
        });
        return payload.sub ? { userId: payload.sub } : null;
    } catch {
        return null;
    }
}

export async function setSessionCookie(userId: string) {
    const { token, expiresAt } = await signSession(userId);
    (await cookies()).set(SESSION_COOKIE, token, {
        httpOnly: true,
        secure: env().NODE_ENV === "production",
        sameSite: "lax",
        path: "/",
        expires: expiresAt,
    });
}

export async function clearSessionCookie() {
    (await cookies()).delete(SESSION_COOKIE);
}

export async function readSession() {
    return verifySession((await cookies()).get(SESSION_COOKIE)?.value);
}

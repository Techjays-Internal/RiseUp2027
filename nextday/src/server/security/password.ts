import "server-only";
import { hash, verify } from "@node-rs/argon2";

const OPTIONS = { memoryCost: 19_456, timeCost: 2, parallelism: 1 };

export function hashPassword(password: string) {
    return hash(password, OPTIONS);
}

export async function verifyPassword(passwordHash: string, password: string) {
    try {
        return await verify(passwordHash, password);
    } catch {
        return false;
    }
}

let dummyHash: Promise<string> | undefined;
export function burnPasswordCheck(password: string) {
    dummyHash ??= hashPassword("nextday-timing-equaliser");
    return dummyHash.then((h) => verifyPassword(h, password));
}

import { readFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { catalogRepository } from "@server/repositories/catalog.repository";
import { profileRepository } from "@server/repositories/profile.repository";
import { userRepository } from "@server/repositories/user.repository";
import { hashPassword } from "@server/security/password";
import { parseCatalog } from "@server/utils/marketplace-parse";
import mongoose from "mongoose";

const DATA = resolve(import.meta.dirname, "..", "sample_data", "marketplace");
const PASSWORD = "demo1234";

const SELLERS = [
    [
        "freshmart@example.com",
        "Fresh Mart",
        "Grocery store",
        "seller_fresh_mart.csv",
    ],
    [
        "citywholesale@example.com",
        "City Wholesale",
        "Wholesale distributor",
        "seller_city_wholesale.csv",
    ],
    [
        "dailyneeds@example.com",
        "Daily Needs Store",
        "Convenience store",
        "seller_daily_needs.csv",
    ],
] as const;

async function main() {
    for (const [email, name, kind, file] of SELLERS) {
        const user =
            (await userRepository.findByEmailWithPassword(email)) ??
            (await userRepository.create({
                email,
                passwordHash: await hashPassword(PASSWORD),
            }));
        const userId = String(user._id);
        await profileRepository.upsertFields(userId, {
            owner_name: name.split(" ")[0],
            business_name: name,
            business_type: kind,
            city: "Chennai",
        });
        await profileRepository.markOnboarded(userId);
        const { rows, warnings } = parseCatalog(
            file,
            await readFile(join(DATA, file), "utf8"),
        );
        const result = await catalogRepository.replaceCatalog(userId, rows);
        const notes = [...warnings, ...result.warnings];
        console.log(
            `${name.padEnd(20)} ${email.padEnd(28)} catalog: +${result.added} ~${result.updated} -${result.removed}${notes.length ? `  warnings: ${notes.join("; ")}` : ""}`,
        );
    }
    console.log(
        `\nSeller logins use password '${PASSWORD}'. Buyer test list: sample_data/marketplace/purchase_list_cafe.csv`,
    );
}

try {
    await main();
} finally {
    await mongoose.disconnect();
}

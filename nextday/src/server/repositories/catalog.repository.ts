import "server-only";
import { connectDb } from "@server/db/connection";
import {
    CatalogItem,
    type CatalogItemDoc,
} from "@server/models/catalog-item.model";
import type { CatalogRow } from "@server/utils/marketplace-parse";
import { isObjectId, toObjectId } from "@server/utils/object-id";

const availableExpr = { $gt: [{ $subtract: ["$stock", "$reserved"] }, 0] };

export const catalogRepository = {
    async listForSeller(sellerId: string) {
        await connectDb();
        return CatalogItem.find({ sellerId: toObjectId(sellerId) })
            .sort({ product: 1 })
            .lean<CatalogItemDoc[]>();
    },

    async replaceCatalog(sellerId: string, rows: CatalogRow[]) {
        await connectDb();
        const existing = new Map(
            (await this.listForSeller(sellerId)).map((i) => [i.productKey, i]),
        );
        let added = 0;
        let updated = 0;
        let removed = 0;
        const warnings: string[] = [];
        for (const row of rows) {
            const current = existing.get(row.product_key);
            existing.delete(row.product_key);
            const fields = {
                product: row.product,
                productKey: row.product_key,
                unit: row.unit,
                price: row.price,
                stock: row.stock,
            };
            if (!current) {
                await CatalogItem.create({
                    ...fields,
                    sellerId: toObjectId(sellerId),
                });
                added++;
                continue;
            }
            if (row.stock < current.reserved) {
                warnings.push(
                    `${row.product}: new stock ${row.stock} is below ${current.reserved} reserved by orders; kept at ${current.reserved}.`,
                );
                fields.stock = current.reserved;
            }
            await CatalogItem.updateOne({ _id: current._id }, { $set: fields });
            updated++;
        }
        for (const leftover of existing.values()) {
            if (leftover.reserved > 0) {
                warnings.push(
                    `${leftover.product}: not in the new file but has reserved orders - kept with no extra stock.`,
                );
                await CatalogItem.updateOne(
                    { _id: leftover._id },
                    { $set: { stock: leftover.reserved } },
                );
            } else {
                await CatalogItem.deleteOne({ _id: leftover._id });
                removed++;
            }
        }
        return { added, updated, removed, warnings };
    },

    async sellerIdsWithStock(excludeUserId: string) {
        await connectDb();
        const ids: unknown[] = await CatalogItem.distinct("sellerId", {
            sellerId: { $ne: toObjectId(excludeUserId) },
            $expr: availableExpr,
        });
        return ids.map(String);
    },

    async availableForSeller(sellerId: string) {
        await connectDb();
        return CatalogItem.find({
            sellerId: toObjectId(sellerId),
            $expr: availableExpr,
        })
            .sort({ product: 1 })
            .lean<CatalogItemDoc[]>();
    },

    async reserve(itemId: string, quantity: number) {
        if (!isObjectId(itemId)) return false;
        await connectDb();
        const result = await CatalogItem.updateOne(
            {
                _id: toObjectId(itemId),
                $expr: {
                    $gte: [{ $subtract: ["$stock", "$reserved"] }, quantity],
                },
            },
            { $inc: { reserved: quantity } },
        );
        return result.modifiedCount === 1;
    },

    async release(itemId: string, quantity: number) {
        await connectDb();
        await CatalogItem.updateOne(
            { _id: toObjectId(itemId) },
            { $inc: { reserved: -quantity } },
        );
    },

    async ship(itemId: string, quantity: number) {
        await connectDb();
        await CatalogItem.updateOne(
            { _id: toObjectId(itemId) },
            { $inc: { reserved: -quantity, stock: -quantity } },
        );
    },
};

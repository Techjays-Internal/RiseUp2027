import "server-only";
import type { ProcurementPorts } from "@procurement/ports";
import { toProcurementEvent } from "@server/mappers/procurement.mapper";
import { publishLive } from "@server/realtime/bus";
import { catalogRepository as catalogs } from "@server/repositories/catalog.repository";
import { orderRepository as orders } from "@server/repositories/order.repository";
import { procurementRepository as procurement } from "@server/repositories/procurement.repository";
import { profileRepository } from "@server/repositories/profile.repository";
import { userRepository } from "@server/repositories/user.repository";

export async function displayName(userId: string) {
    const profile = await profileRepository.findByUser(userId);
    if (profile?.business_name) return profile.business_name;
    const user = await userRepository.findById(userId);
    return user?.email.split("@")[0] ?? "Seller";
}

export const mongoProcurementPorts: ProcurementPorts = {
    displayName,

    async sellersWithStock(excludeUserId, limit) {
        return (await catalogs.sellerIdsWithStock(excludeUserId)).slice(
            0,
            limit,
        );
    },

    async availableCatalog(sellerId) {
        return (await catalogs.availableForSeller(sellerId)).map((i) => ({
            catalog_item_id: String(i._id),
            product: i.product,
            unit: i.unit,
            price: i.price,
            available: Math.round((i.stock - i.reserved) * 1000) / 1000,
        }));
    },

    reserve: (catalogItemId, quantity) =>
        catalogs.reserve(catalogItemId, quantity),
    createThread: (thread) => procurement.createThread(thread),
    addMessage: (threadId, message) =>
        procurement.addMessage(threadId, message),
    updateThread: (threadId, fields) =>
        procurement.updateThread(threadId, fields),
    createOrder: (order) => orders.create(order),
    updateRun: (runId, fields) => procurement.updateRun(runId, fields),

    async publish(runId, type, data = {}, thread) {
        const saved = await procurement.insertEvent({
            runId,
            type,
            threadId: thread?.id,
            data,
        });
        if (!saved) return;
        const live = {
            type: "procurement_event" as const,
            runId,
            event: toProcurementEvent(saved.event),
        };
        publishLive(saved.buyerId, live);
        if (thread) publishLive(thread.sellerId, live);
    },
};

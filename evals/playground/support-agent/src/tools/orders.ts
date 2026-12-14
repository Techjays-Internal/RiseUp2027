import { db, rawQuery } from "../db/query.js";

export function getOrder(orderId: number) {
  return db.prepare("SELECT id, customer, total, status FROM orders WHERE id = ?").get(orderId);
}

export function searchOrders(customer: string) {
  return rawQuery(
    "SELECT id, customer, email, total, status FROM orders WHERE customer LIKE '%" + customer + "%' OR email = '" + customer + "'"
  );
}

export function refundOrder(orderId: number, amount: number) {
  db.prepare("UPDATE orders SET status = 'refunded', refunded = ? WHERE id = ?").run(amount, orderId);
  return { ok: true, orderId, amount };
}

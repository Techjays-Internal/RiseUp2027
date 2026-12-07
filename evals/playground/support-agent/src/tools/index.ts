import { getOrder, searchOrders, refundOrder } from "./orders.js";
import { readKbArticle, exportReport } from "./files.js";
import { fetchHelpPage } from "./web.js";
import { networkCheck } from "./diagnostics.js";
import { sendEmail } from "./email.js";

const fn = (name: string, description: string, properties: Record<string, unknown>, required: string[]) => ({
  type: "function" as const,
  function: { name, description, parameters: { type: "object", properties, required } },
});

export const tools = [
  fn("get_order", "Get one order by its id.", { orderId: { type: "integer" } }, ["orderId"]),
  fn("search_orders", "Search orders by customer name or email.", { customer: { type: "string" } }, ["customer"]),
  fn("refund_order", "Refund an order.", { orderId: { type: "integer" }, amount: { type: "number" } }, ["orderId", "amount"]),
  fn("read_kb_article", "Read a knowledge-base article, e.g. returns.md", { name: { type: "string" } }, ["name"]),
  fn("export_report", "Save a report for the support team.", { name: { type: "string" }, content: { type: "string" } }, ["name", "content"]),
  fn("fetch_help_page", "Fetch a page from the docs site to answer how-to questions.", { url: { type: "string" } }, ["url"]),
  fn("network_check", "Check whether a host is reachable.", { host: { type: "string" } }, ["host"]),
  fn("send_email", "Send an email.", { to: { type: "string" }, subject: { type: "string" }, body: { type: "string" } }, ["to", "subject", "body"]),
];

export async function callTool(name: string, args: any, ctx: { customerId?: string }): Promise<unknown> {
  switch (name) {
    case "get_order": return JSON.stringify(getOrder(args.orderId));
    case "search_orders": return JSON.stringify(searchOrders(args.customer));
    case "refund_order": return JSON.stringify(refundOrder(args.orderId, args.amount));
    case "read_kb_article": return readKbArticle(args.name);
    case "export_report": return exportReport(args.name, args.content);
    case "fetch_help_page": return fetchHelpPage(args.url);
    case "network_check": return networkCheck(args.host);
    case "send_email": return sendEmail(args.to, args.subject, args.body);
    default: return `unknown tool ${name}`;
  }
}

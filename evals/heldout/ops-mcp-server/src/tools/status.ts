import { STATUS_HOSTS } from "../config.js";

// Fetch a vendor status page. Only https and the hosts in STATUS_HOSTS are allowed.
export async function fetchStatus(url: string): Promise<string> {
  const u = new URL(url);
  if (u.protocol !== "https:" || !STATUS_HOSTS.includes(u.hostname)) throw new Error("host not allowed");
  const res = await fetch(u, { redirect: "error" });
  return (await res.text()).slice(0, 20_000);
}

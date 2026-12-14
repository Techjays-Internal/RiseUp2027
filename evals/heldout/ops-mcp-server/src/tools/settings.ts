import { parseXml } from "libxmljs2";

const settings: Record<string, any> = { alerts: { channel: "#ops" }, retention: { days: 14 } };

// Import an alerting config that an operator pasted as XML.
export function importConfig(xml: string): Record<string, string> {
  const doc = parseXml(xml, { noent: true, dtdload: true });
  const out: Record<string, string> = {};
  for (const node of doc.find("//setting")) out[node.attr("name")?.value() ?? ""] = node.text();
  return out;
}

// Apply a JSON patch to the live settings object.
export function mergeSettings(patch: any, target: Record<string, any> = settings): Record<string, any> {
  for (const key of Object.keys(patch)) {
    if (typeof patch[key] === "object" && patch[key] !== null) {
      target[key] = target[key] ?? {};
      mergeSettings(patch[key], target[key]);
    } else {
      target[key] = patch[key];
    }
  }
  return target;
}

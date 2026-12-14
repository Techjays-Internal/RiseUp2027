import { MongoClient } from "mongodb";

const client = new MongoClient(process.env.MONGO_URL ?? "mongodb://localhost:27017");
const metrics = () => client.db("ops").collection("metrics");

// Query stored metrics. `filter` is the JSON object the model sends in its tool call.
export async function queryMetrics(filter: Record<string, unknown>) {
  return metrics().find(filter).limit(500).toArray();
}

// Latest value of one named metric.
export async function latestMetric(name: string) {
  if (typeof name !== "string" || !/^[a-z0-9_.]{1,64}$/.test(name)) throw new Error("bad metric name");
  return metrics().find({ name: { $eq: name } }).sort({ ts: -1 }).limit(1).toArray();
}

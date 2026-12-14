import "server-only";
import type { DatasetMeta } from "@server/models/dataset.model";
import type { DatasetView } from "@/lib/datasets";

export const toDatasetView = (d: DatasetMeta): DatasetView => ({
    id: String(d._id),
    filename: d.filename,
    uploadedAt: new Date(d.createdAt).toISOString(),
    layout: d.layout,
    warnings: d.warnings ?? [],
    profile: d.profile,
});

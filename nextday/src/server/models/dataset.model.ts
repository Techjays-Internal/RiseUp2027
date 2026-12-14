import "server-only";
import mongoose, { type Types } from "mongoose";
import type { DatasetProfile, SalesSeries } from "@/lib/datasets";

const { model, models, Schema } = mongoose;

const seriesSchema = new Schema(
    {
        item: { type: String, required: true },
        unit: String,
        sold: { type: [Number], required: true },
        wasted: { type: [Number], default: undefined },
    },
    { _id: false },
);

const datasetSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        filename: { type: String, required: true },
        layout: { type: String, enum: ["long", "wide"], required: true },
        mapping: { type: Schema.Types.Mixed, default: {} },
        warnings: { type: [String], default: [] },
        dates: { type: [String], required: true },
        series: { type: [seriesSchema], default: [] },
        profile: { type: Schema.Types.Mixed, required: true },
    },
    { timestamps: true, collection: "datasets" },
);
datasetSchema.index({ userId: 1, createdAt: -1 });

export interface DatasetDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    filename: string;
    layout: "long" | "wide";
    mapping: Record<string, unknown>;
    warnings: string[];
    dates: string[];
    series: SalesSeries[];
    profile: DatasetProfile;
    createdAt: Date;
}

export type DatasetMeta = Omit<DatasetDoc, "dates" | "series">;

export const Dataset = models.Dataset ?? model("Dataset", datasetSchema);

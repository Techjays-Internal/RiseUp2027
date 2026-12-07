import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

const forecastRecordSchema = new Schema(
    {
        userId: { type: Schema.Types.ObjectId, required: true },
        itemKey: { type: String, required: true },
        item: { type: String, required: true },
        date: { type: String, required: true },
        expected: { type: Number, required: true },
        low: { type: Number, required: true },
        high: { type: Number, required: true },
        p70: { type: Number, required: true },
        model: { type: String, required: true },
        source: {
            type: String,
            enum: ["chat", "forecasts_page"],
            required: true,
        },
        datasetId: { type: String, required: true },
    },
    { timestamps: true, collection: "forecast_records" },
);
forecastRecordSchema.index(
    { userId: 1, itemKey: 1, date: 1 },
    { unique: true },
);

export interface ForecastRecordDoc {
    _id: Types.ObjectId;
    userId: Types.ObjectId;
    itemKey: string;
    item: string;
    date: string;
    expected: number;
    low: number;
    high: number;
    p70: number;
    model: string;
    source: "chat" | "forecasts_page";
    datasetId: string;
    updatedAt: Date;
}

export const ForecastRecord =
    models.ForecastRecord ?? model("ForecastRecord", forecastRecordSchema);

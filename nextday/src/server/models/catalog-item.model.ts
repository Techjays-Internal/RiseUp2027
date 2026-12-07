import "server-only";
import mongoose, { type Types } from "mongoose";

const { model, models, Schema } = mongoose;

const catalogItemSchema = new Schema(
    {
        sellerId: { type: Schema.Types.ObjectId, required: true },
        product: { type: String, required: true },
        productKey: { type: String, required: true },
        unit: String,
        price: { type: Number, required: true },
        stock: { type: Number, required: true },
        reserved: { type: Number, default: 0 },
    },
    { timestamps: true, collection: "catalog_items" },
);
catalogItemSchema.index({ sellerId: 1, productKey: 1 }, { unique: true });

export interface CatalogItemDoc {
    _id: Types.ObjectId;
    sellerId: Types.ObjectId;
    product: string;
    productKey: string;
    unit?: string;
    price: number;
    stock: number;
    reserved: number;
    updatedAt: Date;
}

export const CatalogItem =
    models.CatalogItem ?? model("CatalogItem", catalogItemSchema);

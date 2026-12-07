import "server-only";
import mongoose from "mongoose";

export const isObjectId = (id: string) => mongoose.isValidObjectId(id);

export const toObjectId = (id: string) => new mongoose.Types.ObjectId(id);

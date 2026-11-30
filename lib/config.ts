// The reality base and categories are the same files the Python engine uses.
import realityBase from "config/reality_base.json";
import categories from "config/categories.json";

export const reality = realityBase;
export const categoryConfig = categories;
export const realityVersion: string = realityBase.version;

export interface SalesSeries {
    item: string;
    unit?: string;
    sold: number[];
    wasted?: number[];
}

export interface SalesFrame {
    dates: string[];
    series: SalesSeries[];
}

export interface DatasetItemProfile {
    item: string;
    unit?: string;
    total: number;
    daily_mean: number;
    daily_min: number;
    daily_max: number;
    zero_days: number;
}

export interface DatasetProfile {
    start_date: string;
    end_date: string;
    days: number;
    item_count: number;
    has_waste_data: boolean;
    items: DatasetItemProfile[];
}

export interface DatasetView {
    id: string;
    filename: string;
    uploadedAt: string;
    layout: "long" | "wide";
    warnings: string[];
    profile: DatasetProfile;
}

export interface ForecastDay {
    date: string;
    expected: number;
    low: number;
    high: number;
    p70: number;
}

export interface ItemForecastView extends ForecastDay {
    item: string;
    unit?: string;
    last_7_day_avg: number;
}

export interface DatasetForecastView {
    datasetId: string;
    filename: string;
    model: string;
    fallbackReason: string | null;
    targetDate: string;
    lastDateInData: string;
    stale: boolean;
    items: ItemForecastView[];
}

export interface ItemAccuracyView {
    item: string;
    days: number;
    error_pct: number | null;
    within_range_pct: number;
    enough_at_p70_pct: number;
    bias: number;
    direction: "over" | "under" | "on target";
}

export interface AccuracyView {
    compared_days: number;
    pending: number;
    overall: Omit<ItemAccuracyView, "item"> | null;
    items: ItemAccuracyView[];
}

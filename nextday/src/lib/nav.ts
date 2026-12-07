import {
    ChartLine,
    LayoutDashboard,
    type LucideIcon,
    Megaphone,
    ShoppingCart,
    Store,
} from "lucide-react";

export interface NavItem {
    href: string;
    label: string;
    icon: LucideIcon;
}

export const APP_NAV: NavItem[] = [
    { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
    { href: "/dashboard/forecasts", label: "Forecasts", icon: ChartLine },
    {
        href: "/dashboard/procurement",
        label: "Procurement",
        icon: ShoppingCart,
    },
    { href: "/dashboard/seller", label: "Seller", icon: Store },
    { href: "/dashboard/marketing", label: "Marketing", icon: Megaphone },
];

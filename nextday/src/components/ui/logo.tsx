import wordmark from "@public/logo-wordmark.png";
import Image from "next/image";
import Link from "next/link";
import { cn } from "@/lib/cn";
import { APP_NAME, ROUTES } from "@/lib/routes";

export function Logo({
    className,
    href = ROUTES.home,
}: {
    className?: string;
    href?: string;
}) {
    return (
        <Link
            href={href}
            className={cn("inline-flex items-center", className)}
            aria-label={`${APP_NAME} home`}
        >
            <Image src={wordmark} alt={APP_NAME} className="h-8 w-auto" />
        </Link>
    );
}

export function Backdrop() {
    return (
        <div
            aria-hidden
            className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
        >
            <div className="absolute -top-48 -right-40 size-[44rem] rounded-full bg-gold/80 blur-[120px]" />
            <div className="absolute top-1/3 -left-56 size-[36rem] rounded-full bg-accent/30 blur-[120px]" />
            <div className="absolute -bottom-56 left-1/3 size-[40rem] rounded-full bg-primary-tint/45 blur-[120px]" />
            <div className="absolute top-1/4 left-1/2 size-[22rem] rounded-full bg-gold-soft blur-[90px]" />
        </div>
    );
}

import { EmptyState } from "../components/States";

/** Pages that land in later build steps (M10-T04..T06, M13). */
export function Placeholder({ title, what }: { title: string; what: string }) {
  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-6 text-2xl font-semibold tracking-tight">
        {title}
      </h1>
      <EmptyState title={`${title} is not available in this build yet`}>{what}</EmptyState>
    </section>
  );
}

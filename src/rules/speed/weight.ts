import { defineRule } from "../define.ts";
import { mediaRefs } from "../../metrics.ts";

const MB = 1024 * 1024;

export default [
  defineRule({
    id: "speed.page-weight", name: "Page weight", category: "speed", scope: "page", kind: "code", severity: "warning", needsNetwork: true,
    params: { warnMB: 25, errorMB: 60 },
    description: "Total size of a page's uploaded photo and video files stays reasonable (warn > 25 MB, error > 60 MB)",
    check: ({ metrics, params }) => {
      const mb = metrics!.pageWeightMB;
      if (mb === null) return null;
      if (mb > params.errorMB) return { target: "page", message: `page files total ${mb} MB`, severity: "error" };
      if (mb > params.warnMB) return { target: "page", message: `page files total ${mb} MB` };
      return null;
    },
  }),
  defineRule({
    id: "speed.first-screen", name: "First-screen weight", category: "speed", scope: "page", kind: "code", severity: "warning", needsNetwork: true,
    params: { warnMB: 3 },
    description: "The first two visuals (what loads before the visitor scrolls) are light (≤ 3 MB together)",
    check: ({ page, snap, params }) => {
      const first = mediaRefs(page!).filter((r) => r.uploaded).slice(0, 2);
      const bytes = first.map((r) => snap.measurements?.[r.item.url]?.bytes ?? 0).reduce((a, b) => a + b, 0);
      return bytes > params.warnMB * MB ? { target: "first screen", message: `first two visuals weigh ${(bytes / MB).toFixed(1)} MB` } : null;
    },
  }),
];

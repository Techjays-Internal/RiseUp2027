import { rupees, savings } from "./savings";
import type { Medicine } from "./types";

describe("savings", () => {
  it("adds up only medicines that have a generic", () => {
    const meds: Medicine[] = [
      { input_name: "Telma 40", identified: true, generic_available: true, brand_monthly_inr: 270, generic_monthly_inr: 72 },
      { input_name: "Montair 10", identified: true, generic_available: false, brand_monthly_inr: 540 },
      { input_name: "Zyxolin 20", identified: false },
    ];
    expect(savings(meds)).toEqual({ brand: 270, generic: 72, saved: 198, count: 1 });
  });

  it("is zero for an empty list", () => {
    expect(savings([])).toEqual({ brand: 0, generic: 0, saved: 0, count: 0 });
  });

  it("formats rupees in the Indian style and shows a dash for missing values", () => {
    expect(rupees(125000)).toBe("₹1,25,000");
    expect(rupees(null)).toBe("–");
  });
});

import { describe, expect, it } from "vitest";

import { dateText, dateTimeText, humanise, money } from "./format";

describe("money", () => {
  it("renders a currency symbol and keeps the pence", () => {
    expect(money("39.06", "GBP")).toBe("£39.06");
    expect(money("1234.5", "GBP")).toBe("£1,234.50");
    expect(money("10.00", "USD")).toBe("$10.00");
  });

  it("falls back to the code for an unknown currency", () => {
    expect(money("5.00", "XYZ")).toBe("XYZ 5.00");
  });

  it("does not invent a number when the amount is not one", () => {
    expect(money("not-a-number", "GBP")).toBe("GBP not-a-number");
  });
});

describe("dateText", () => {
  it("renders a fixed format rather than the browser locale", () => {
    expect(dateText("2026-12-20T09:30:00+00:00")).toBe("20 Dec 2026");
    expect(dateTimeText("2026-12-20T09:30:00+00:00")).toBe("20 Dec 2026 09:30");
  });

  it("returns the raw value when it cannot parse it", () => {
    expect(dateText("bad")).toBe("bad");
  });
});

describe("humanise", () => {
  // A raw enum reached the agent queue once; every screen must go through this.
  it("turns an enum into words", () => {
    expect(humanise("UNDER_REVIEW")).toBe("Under Review");
    expect(humanise("POSTED")).toBe("Posted");
    expect(humanise("UNRECOGNISED_TRANSACTION")).toBe("Unrecognised Transaction");
  });
});

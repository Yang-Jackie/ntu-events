import { describe, expect, it } from "vitest";

import { buildWeek, mondayOf } from "./calendar-layout";
import { EVENTS } from "./data";
import { buildRows } from "./time";

const clock = { date: "2026-10-13", minutes: 15 * 60 + 40 };
const week = buildWeek(
  buildRows(EVENTS, { from: "2026-10-12", to: "2026-10-18" }, clock),
  "2026-10-12",
);
const band = (id: string) =>
  week.bands.find((item) => item.row.event.id === id);

describe("buildWeek", () => {
  it("starts weeks on Monday", () => {
    expect(mondayOf("2026-10-18")).toBe("2026-10-12");
    expect(mondayOf("2026-10-12")).toBe("2026-10-12");
  });

  it("puts long, multi-day and untimed events in the band", () => {
    expect(band("print")).toMatchObject({
      from: 0,
      to: 4,
      label: "10 am to 6 pm daily",
    });
    expect(band("build")).toMatchObject({
      from: 5,
      to: 6,
      label: "Sat 10 am to Sun 10 am",
    });
    expect(band("photo")).toMatchObject({
      from: 4,
      to: 4,
      label: "Time not announced",
    });
  });

  it("marks an unannounced end instead of inventing one", () => {
    const jam = week.days[1]!.find((block) => block.row.event.id === "jam");
    expect(jam).toMatchObject({ openEnd: true, start: 14 * 60 });
  });

  it("splits overlapping events into columns", () => {
    const tuesday = week.days[1]!;
    const coffee = tuesday.find((block) => block.row.event.id === "coffee");
    const badminton = tuesday.find(
      (block) => block.row.event.id === "badminton",
    );
    expect(coffee?.columns).toBe(2);
    expect(badminton?.column).not.toBe(coffee?.column);
  });
});

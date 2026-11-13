import { describe, expect, it } from "vitest";

import { EVENTS } from "./data";
import { inPart, partCounts } from "./day-parts";
import { buildRows } from "./time";

const day = "2026-10-13";
const clock = { date: day, minutes: 15 * 60 + 40 };
const rows = buildRows(EVENTS, { from: day, to: day }, clock);
const ids = (part: Parameters<typeof inPart>[1]) =>
  rows.filter((row) => inPart(row, part, day, clock)).map((r) => r.event.id);

describe("inPart", () => {
  it("treats now as on now or starting within two hours", () => {
    expect(ids("now")).toEqual(["print", "coffee", "badminton", "clay"]);
  });

  it("only counts an event with no end if it starts in what's left", () => {
    // At 3:40 pm the jam has started with no announced end: it might be
    // over, so it isn't offered for the rest of the afternoon or as "now".
    expect(ids("afternoon")).not.toContain("jam");
    expect(ids("now")).not.toContain("jam");
    const lunch = { date: day, minutes: 13 * 60 };
    const earlier = buildRows(EVENTS, { from: day, to: day }, lunch);
    expect(
      earlier
        .filter((row) => inPart(row, "afternoon", day, lunch))
        .map((row) => row.event.id),
    ).toContain("jam");
  });

  it("offers only the part of today that is still ahead", () => {
    expect(ids("morning")).toEqual([]);
    expect(ids("afternoon")).toEqual(["print", "coffee", "badminton"]);
  });
});

describe("partCounts", () => {
  it("counts distinct events per part and none for now on other days", () => {
    expect(partCounts(rows, day, clock)).toMatchObject({
      all: 7,
      morning: 0,
      evening: 4,
    });
    const tomorrow = buildRows(
      EVENTS,
      { from: "2026-10-14", to: "2026-10-14" },
      clock,
    );
    expect(partCounts(tomorrow, "2026-10-14", clock).now).toBe(0);
  });
});

import { describe, expect, it } from "vitest";

import type { Occurrence } from "./data";
import {
  buildRows,
  groupRows,
  registrationCue,
  timeState,
  windowRange,
} from "./time";
import { EVENTS } from "./data";

const afternoon = { date: "2026-10-13", minutes: 15 * 60 + 40 };
const occurrence = (patch: Partial<Occurrence>): Occurrence => ({
  id: "sample",
  startDate: "2026-10-13",
  mode: "IN_PERSON",
  rawLocation: "Somewhere",
  ...patch,
});

describe("timeState", () => {
  it("only reports on now when the end time is known", () => {
    expect(
      timeState(
        occurrence({ startTime: "15:00", endTime: "17:00" }),
        afternoon,
      ),
    ).toBe("on-now");
    expect(timeState(occurrence({ startTime: "14:00" }), afternoon)).toBe(
      "started",
    );
  });

  it("separates soon, later, ended and unannounced times", () => {
    expect(
      timeState(
        occurrence({ startTime: "16:00", endTime: "18:00" }),
        afternoon,
      ),
    ).toBe("soon");
    expect(
      timeState(
        occurrence({ startTime: "21:00", endTime: "23:00" }),
        afternoon,
      ),
    ).toBe("later-today");
    expect(
      timeState(
        occurrence({ startTime: "09:00", endTime: "10:00" }),
        afternoon,
      ),
    ).toBe("ended");
    expect(timeState(occurrence({}), afternoon)).toBe("tba-today");
  });

  it("treats an end before the start as the next day", () => {
    const late = occurrence({ startTime: "22:00", endTime: "01:00" });
    expect(timeState(late, { date: "2026-10-14", minutes: 30 })).toBe("on-now");
  });
});

describe("windows and grouping", () => {
  it("finds the coming weekend from a weekday", () => {
    expect(windowRange({ id: "weekend" }, "2026-10-13")).toEqual({
      from: "2026-10-17",
      to: "2026-10-18",
    });
  });

  it("groups today by what is happening now", () => {
    const range = windowRange({ id: "today" }, afternoon.date);
    const groups = groupRows(
      buildRows(EVENTS, range, afternoon),
      range,
      afternoon,
    );
    const titles = Object.fromEntries(
      groups.map((group) => [group.id, group.rows.map((row) => row.event.id)]),
    );
    expect(titles.now).toEqual(["print", "coffee"]);
    expect(titles.started).toEqual(["jam"]);
    expect(titles.soon).toEqual(["badminton", "clay"]);
    expect(titles.earlier).toContain("grants");
  });
});

describe("registrationCue", () => {
  it("highlights a deadline within two days and reports a passed one", () => {
    const open = {
      kind: "required" as const,
      status: "OPEN" as const,
      closesDate: "2026-10-13",
      closesTime: "18:00",
    };
    expect(registrationCue(open, afternoon)).toEqual({
      text: "Sign up by 6 pm today",
      tone: "ember",
    });
    expect(
      registrationCue(open, { date: "2026-10-13", minutes: 19 * 60 }).text,
    ).toBe("Sign-up deadline passed");
  });
});

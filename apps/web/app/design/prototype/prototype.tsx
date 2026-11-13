"use client";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
} from "react";

import {
  EVENTS,
  PLACE_BY_CODE,
  SAMPLE_TIMES,
  SAMPLE_TODAY,
  type AttendanceMode,
  type ProtoEvent,
  type SampleTimeId,
} from "./data";
import { CalendarDay, CalendarToolbar, CalendarWeek } from "./calendar";
import { mondayOf } from "./calendar-layout";
import { EventDetail } from "./event-detail";
import {
  isPart,
  PART_LABELS,
  partCounts,
  inPart,
  type Part,
} from "./day-parts";
import { EventGroups, ListMessage, LoadingRows, PlaceCard } from "./event-list";
import {
  FilterDialog,
  MODE_LABELS,
  NO_FILTERS,
  type FilterState,
} from "./filters";
import { Icon, type IconName } from "./icons";
import { NightMap, type MarkerTone, type PlaceMarker } from "./night-map";
import { BASEMAPS, resolveBasemap, type Basemap, type Theme } from "./basemap";
import styles from "./prototype.module.css";
import { ThemeContext } from "./theme";
import {
  addDays,
  buildRows,
  clockText,
  dayHeading,
  dayNumber,
  dayParts,
  groupRows,
  isLive,
  longDate,
  shortDate,
  timeState,
  type Group,
  type Row,
} from "./time";

type DataState = "sample" | "loading" | "error" | "none";
type Sheet = "peek" | "half" | "full";
type Mode = "map" | "list" | "calendar";
type View = {
  palette: Theme;
  basemap: Basemap;
  mode: Mode;
  day: string | null;
  part: Part;
  week: string | null;
  q: string;
  filters: FilterState;
  place: string | null;
  event: string | null;
};
type Facet = keyof FilterState;

const PICKER_START = "2026-10-05";
const MODES: { id: Mode; label: string; icon: IconName }[] = [
  { id: "map", label: "Map", icon: "pin" },
  { id: "list", label: "List", icon: "list" },
  { id: "calendar", label: "Calendar", icon: "calendar" },
];

function parseView(search: string): View {
  const params = new URLSearchParams(search);
  const list = (key: string) =>
    params.get(key)?.split(",").filter(Boolean) ?? [];
  const place = params.get("place");
  const mode = MODES.find((item) => item.id === params.get("view"))?.id;
  const week = params.get("week");
  const palette = params.get("palette");
  const basemap = BASEMAPS.find((item) => item.id === params.get("map"))?.id;
  return {
    palette: palette === "ink" || palette === "dusk" ? palette : "teal",
    basemap: basemap ?? "campus",
    mode: mode ?? "map",
    week: week && /^\d{4}-\d{2}-\d{2}$/.test(week) ? mondayOf(week) : null,
    day: /^\d{4}-\d{2}-\d{2}$/.test(params.get("day") ?? "")
      ? params.get("day")
      : null,
    part: isPart(params.get("part")) ? (params.get("part") as Part) : "all",
    q: params.get("q") ?? "",
    filters: {
      formats: list("kind"),
      topics: list("topic"),
      modes: list("attend") as AttendanceMode[],
    },
    place: place && PLACE_BY_CODE.has(place) ? place : null,
    event: params.get("event"),
  };
}

function serialize(view: View) {
  const params = new URLSearchParams();
  if (view.mode !== "map") params.set("view", view.mode);
  if (view.palette !== "teal") params.set("palette", view.palette);
  if (view.basemap !== "campus") params.set("map", view.basemap);
  if (view.mode === "calendar" && view.week) params.set("week", view.week);
  if (view.day) params.set("day", view.day);
  if (view.part !== "all") params.set("part", view.part);
  if (view.q) params.set("q", view.q);
  if (view.filters.formats.length)
    params.set("kind", view.filters.formats.join(","));
  if (view.filters.topics.length)
    params.set("topic", view.filters.topics.join(","));
  if (view.filters.modes.length)
    params.set("attend", view.filters.modes.join(","));
  if (view.place) params.set("place", view.place);
  if (view.event) params.set("event", view.event);
  const query = params.toString();
  return query ? `?${query}` : "";
}

function matchesQuery(event: ProtoEvent, query: string) {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!terms.length) return true;
  const text = [
    event.title,
    event.organizer,
    event.format,
    event.topic,
    ...event.occurrences.flatMap((occurrence) => [
      occurrence.rawLocation,
      occurrence.placeCode
        ? (PLACE_BY_CODE.get(occurrence.placeCode)?.name ?? "")
        : "",
      occurrence.mode === "ONLINE" ? "online" : "",
    ]),
  ]
    .join(" ")
    .toLowerCase();
  return terms.every((term) => text.includes(term));
}

const distinct = (rows: Row[]) => new Set(rows.map((row) => row.event.id)).size;

function useMediaQuery(query: string) {
  return useSyncExternalStore(
    (notify) => {
      const media = window.matchMedia(query);
      media.addEventListener("change", notify);
      return () => media.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}

function useViewportHeight() {
  return useSyncExternalStore(
    (notify) => {
      window.addEventListener("resize", notify);
      return () => window.removeEventListener("resize", notify);
    },
    () => window.innerHeight,
    () => 800,
  );
}

function DatePicker({
  day,
  today,
  eventDays,
  onPick,
}: {
  day: string;
  today: string;
  eventDays: Set<string>;
  onPick: (day: string) => void;
}) {
  const days = Array.from({ length: 21 }, (_, index) =>
    addDays(PICKER_START, index),
  );
  return (
    <div className={styles.picker}>
      <p id="picker-hint">Pick a day. Past days show what already happened.</p>
      <div
        className={styles.pickerGrid}
        role="group"
        aria-describedby="picker-hint"
      >
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((name) => (
          <span key={name} aria-hidden="true">
            {name.slice(0, 2)}
          </span>
        ))}
        {days.map((date) => (
          <button
            key={date}
            type="button"
            aria-pressed={date === day}
            aria-label={`${longDate(date)}${eventDays.has(date) ? ", has events" : ""}`}
            data-today={date === today || undefined}
            data-past={dayNumber(date) < dayNumber(today) || undefined}
            onClick={() => onPick(date)}
          >
            {dayParts(date).day}
            {eventDays.has(date) && <i aria-hidden="true" />}
          </button>
        ))}
      </div>
    </div>
  );
}

function ReviewControls({
  theme,
  basemap,
  time,
  data,
  mapDown,
  onTheme,
  onBasemap,
  onTime,
  onData,
  onMap,
}: {
  theme: Theme;
  basemap: Basemap;
  time: SampleTimeId;
  data: DataState;
  mapDown: boolean;
  onTheme: (theme: Theme) => void;
  onBasemap: (basemap: Basemap) => void;
  onTime: (time: SampleTimeId) => void;
  onData: (data: DataState) => void;
  onMap: (down: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const choice = <T extends string | boolean>(
    legend: string,
    options: [T, string][],
    value: T,
    onChange: (value: T) => void,
  ) => (
    <fieldset>
      <legend>{legend}</legend>
      <div>
        {options.map(([option, label]) => (
          <button
            key={String(option)}
            type="button"
            aria-pressed={option === value}
            onClick={() => onChange(option)}
          >
            {label}
          </button>
        ))}
      </div>
    </fieldset>
  );
  return (
    <aside className={styles.review} aria-label="Prototype controls">
      <button
        type="button"
        className={styles.reviewToggle}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <Icon name="flask" size={18} />
        <span>Prototype</span>
      </button>
      {open && (
        <div className={styles.reviewPanel}>
          <p>
            Fictional events placed at real campus buildings. Links don&apos;t
            open real pages.
          </p>
          {choice(
            "Map style",
            BASEMAPS.map((item) => [item.id, item.label]),
            basemap,
            onBasemap,
          )}
          {choice(
            "Interface palette",
            [
              ["teal", "Teal"],
              ["ink", "Ink"],
              ["dusk", "Dusk"],
            ],
            theme,
            onTheme,
          )}
          {choice(
            "Time on Tuesday 13 October",
            SAMPLE_TIMES.map((item) => [item.id, item.label]),
            time,
            onTime,
          )}
          {choice(
            "Event data",
            [
              ["sample", "Sample events"],
              ["loading", "Loading"],
              ["error", "Can't load"],
              ["none", "No events"],
            ],
            data,
            onData,
          )}
          {choice(
            "Map",
            [
              [false, "Available"],
              [true, "Unavailable"],
            ],
            mapDown,
            onMap,
          )}
        </div>
      )}
    </aside>
  );
}

export function Prototype({ initialSearch }: { initialSearch: string }) {
  const [view, setView] = useState(() => parseView(initialSearch));
  const [time, setTime] = useState<SampleTimeId>("afternoon");
  const [data, setData] = useState<DataState>("sample");
  const [mapDown, setMapDown] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ code: string | null; nonce: number }>(
    () => ({ code: view.place, nonce: 0 }),
  );
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [showEarlier, setShowEarlier] = useState(false);
  const [notice, setNotice] = useState("");
  const [sheet, setSheet] = useState<Sheet>("half");
  const [drag, setDrag] = useState<number | null>(null);
  const [mapBox, setMapBox] = useState({ bottom: 0, height: 0 });
  const [calendarDay, setCalendarDay] = useState<string | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const mapAreaRef = useRef<HTMLElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const lastUrl = useRef("");
  const pushNext = useRef(false);
  const pushedEvent = useRef(false);
  const returnKey = useRef<string | null>(null);
  const dragStart = useRef<{ y: number; offset: number; time: number } | null>(
    null,
  );
  const suppressClick = useRef(false);
  const mobile = useMediaQuery("(max-width: 899px)");
  const viewportHeight = useViewportHeight();

  const clock = useMemo(
    () => ({
      date: SAMPLE_TODAY,
      minutes:
        SAMPLE_TIMES.find((item) => item.id === time)?.minutes ?? 15 * 60 + 40,
    }),
    [time],
  );
  const day = view.day ?? clock.date;
  const range = { from: day, to: day };
  const isToday = day === clock.date;
  const part: Part = view.part === "now" && !isToday ? "all" : view.part;
  const dayPhrase = isToday
    ? "today"
    : dayNumber(day) - dayNumber(clock.date) === 1
      ? "tomorrow"
      : `on ${longDate(day)}`;
  const dataset = data === "none" ? [] : EVENTS;
  const filterCount =
    view.filters.formats.length +
    view.filters.topics.length +
    view.filters.modes.length;

  const rowsWithout = (facet?: Facet, windowRangeOverride = range) => {
    const { formats, topics, modes } = view.filters;
    const events = dataset.filter(
      (event) =>
        matchesQuery(event, view.q) &&
        (facet === "formats" ||
          !formats.length ||
          formats.includes(event.format)) &&
        (facet === "topics" || !topics.length || topics.includes(event.topic)),
    );
    return buildRows(events, windowRangeOverride, clock).filter(
      (row) =>
        (facet === "modes" ||
          !modes.length ||
          modes.includes(row.occurrence.mode)) &&
        (windowRangeOverride !== range || inPart(row, part, day, clock)),
    );
  };
  const atPlace = (row: Row) =>
    !view.place || row.occurrence.placeCode === view.place;
  const allRows = rowsWithout();
  const rows = allRows.filter(atPlace);
  const groups: Group[] =
    part !== "all" && !isToday
      ? [{ id: part, title: PART_LABELS[part], rows }].filter(
          (group) => group.rows.length,
        )
      : groupRows(rows, range, clock);
  const eventCount = distinct(rows);
  // The whole day, before a part of it is chosen: counts for the part chips,
  // the day row, and the next day worth showing.
  const rowsOn = (date: string) =>
    rowsWithout(undefined, { from: date, to: date }).filter(atPlace);
  const counts = partCounts(rowsOn(day), day, clock);
  const stripDays = Array.from({ length: 7 }, (_, index) =>
    addDays(clock.date, index),
  );
  const stripCounts = stripDays.map((date) => distinct(rowsOn(date)));
  const nextDay = (() => {
    for (let offset = 1; offset <= 14; offset++) {
      const date = addDays(day, offset);
      const count = distinct(rowsOn(date));
      if (count) return { date, count };
    }
    return null;
  })();
  const unmapped = distinct(
    allRows.filter(
      (row) => !row.occurrence.placeCode || row.occurrence.mode === "ONLINE",
    ),
  );

  // The calendar always shows a whole week, starting on Monday.
  const weekStart = view.week ?? mondayOf(day);
  const weekEnd = addDays(weekStart, 6);
  const weekRows =
    view.mode === "calendar"
      ? rowsWithout(undefined, { from: weekStart, to: weekEnd }).filter(atPlace)
      : [];
  const inWeek = (date: string) =>
    dayNumber(date) >= dayNumber(weekStart) &&
    dayNumber(date) <= dayNumber(weekEnd);
  const shownDay =
    calendarDay && inWeek(calendarDay)
      ? calendarDay
      : inWeek(clock.date)
        ? clock.date
        : weekStart;
  const dayCounts = Array.from({ length: 7 }, (_, index) => {
    const day = dayNumber(addDays(weekStart, index));
    return distinct(
      weekRows.filter((row) => {
        const start = dayNumber(row.occurrence.startDate);
        const end = row.occurrence.endDate
          ? dayNumber(row.occurrence.endDate)
          : start;
        return start <= day && end >= day;
      }),
    );
  });

  const facetOptions = (facet: Facet, values: string[]) => {
    const scoped = rowsWithout(
      facet,
      view.mode === "calendar" ? { from: weekStart, to: weekEnd } : range,
    );
    return values.map((value) => ({
      value,
      count: distinct(
        scoped.filter((row) =>
          facet === "formats"
            ? row.event.format === value
            : facet === "topics"
              ? row.event.topic === value
              : row.occurrence.mode === value,
        ),
      ),
    }));
  };
  const unique = (values: string[]) => [...new Set(values)].sort();
  const options = {
    formats: facetOptions(
      "formats",
      unique(EVENTS.map((event) => event.format)),
    ),
    topics: facetOptions("topics", unique(EVENTS.map((event) => event.topic))),
    modes: facetOptions("modes", Object.keys(MODE_LABELS)),
  };

  const markers: PlaceMarker[] = useMemo(() => {
    const byPlace = new Map<string, Row[]>();
    for (const row of allRows) {
      const code = row.occurrence.placeCode;
      if (!code || row.occurrence.mode === "ONLINE") continue;
      byPlace.set(code, [...(byPlace.get(code) ?? []), row]);
    }
    return [...byPlace].map(([code, list]) => {
      const active = list.filter((row) => !row.occurrence.status);
      const live = distinct(active.filter((row) => isLive(row.state)));
      const tone: MarkerTone = live
        ? "lamp"
        : active.some((row) => row.state === "soon")
          ? "soon"
          : active.some((row) => !["ended", "past"].includes(row.state))
            ? "moon"
            : "past";
      return {
        place: PLACE_BY_CODE.get(code)!,
        count: distinct(list),
        live,
        tone,
      };
    });
    // allRows is rebuilt each render; its inputs are the real dependencies.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view.q, view.filters, day, part, clock, data]);

  const detailRow: Row | null = useMemo(() => {
    if (!view.event) return null;
    const inWindow = allRows.find((row) => row.key === view.event);
    if (inWindow) return inWindow;
    for (const event of EVENTS)
      for (const occurrence of event.occurrences)
        if (occurrence.id === view.event)
          return {
            key: occurrence.id,
            event,
            occurrence,
            day: occurrence.startDate,
            continues: false,
            state: timeState(occurrence, clock),
          };
    return null;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view.event, view.q, view.filters, day, part, clock, data]);

  // Keep the URL shareable. Opening an event over the list, or changing
  // views, adds a history entry so the browser's Back button undoes it.
  useEffect(() => {
    const url = `${window.location.pathname}${serialize(view)}`;
    if (url === lastUrl.current) return;
    if (pushNext.current) window.history.pushState(null, "", url);
    else window.history.replaceState(null, "", url);
    pushNext.current = false;
    lastUrl.current = url;
  }, [view]);

  useEffect(() => {
    const onPop = () => {
      lastUrl.current = `${window.location.pathname}${window.location.search}`;
      pushedEvent.current = false;
      setView(parseView(window.location.search));
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    if (view.event || !returnKey.current) return;
    const key = returnKey.current;
    returnKey.current = null;
    requestAnimationFrame(() =>
      document
        .querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`)
        ?.focus(),
    );
  }, [view.event]);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(""), 4000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  // The phone sheet covers the map area, between the controls and tab bar.
  useEffect(() => {
    const element = mapAreaRef.current;
    if (!element) return;
    const measure = () => {
      const box = element.getBoundingClientRect();
      setMapBox({
        bottom: window.innerHeight - box.bottom,
        height: box.height,
      });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [view.mode]);

  function update(patch: Partial<View>) {
    setView((current) => ({ ...current, ...patch }));
  }

  const inspecting = view.mode !== "map" && !mobile;

  function firstRow() {
    return (
      groups.flatMap((group) =>
        group.collapsed && !showEarlier ? [] : group.rows,
      )[0] ?? null
    );
  }

  function switchMode(mode: Mode) {
    if (mode === view.mode) return;
    pushedEvent.current = false;
    pushNext.current = true;
    let event = mobile ? null : view.event;
    if (mode === "list" && !mobile && !event) event = firstRow()?.key ?? null;
    update({ mode, event });
  }

  function openEvent(row: Row) {
    if (inspecting) {
      pushedEvent.current = false;
      update({ event: row.key });
      return;
    }
    returnKey.current = row.key;
    pushNext.current = true;
    pushedEvent.current = true;
    update({ event: row.key });
    if (view.mode === "map" && row.occurrence.placeCode)
      setFocus((current) => ({
        code: row.occurrence.placeCode!,
        nonce: current.nonce + 1,
      }));
    if (sheet === "peek") setSheet("half");
  }

  function closeEvent() {
    if (pushedEvent.current) window.history.back();
    else update({ event: null });
  }

  function showInMap(code: string) {
    pushedEvent.current = false;
    pushNext.current = true;
    update({ mode: "map" });
    setFocus((current) => ({ code, nonce: current.nonce + 1 }));
    if (mobile) setSheet("peek");
  }

  function selectPlace(code: string | null) {
    pushedEvent.current = false;
    const next = code === view.place ? null : code;
    update({ place: next, event: null });
    if (next) setFocus((current) => ({ code: next, nonce: current.nonce + 1 }));
    if (mobile && sheet === "peek") setSheet("half");
    listRef.current?.scrollTo({ top: 0 });
  }

  function chooseDay(date: string) {
    pushedEvent.current = false;
    setShowEarlier(false);
    setPickerOpen(false);
    update({
      day: date === clock.date ? null : date,
      week: null,
      event: inspecting ? view.event : null,
    });
    listRef.current?.scrollTo({ top: 0 });
  }

  function choosePart(next: Part) {
    update({ part: next, event: inspecting ? view.event : null });
    listRef.current?.scrollTo({ top: 0 });
  }

  useEffect(() => {
    const onKey = (key: KeyboardEvent) => {
      if (key.key === "Escape" && view.event && !filtersOpen) closeEvent();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // Phone sheet snap points, measured within the map area.
  const sheetHeight = Math.max(200, mapBox.height || viewportHeight * 0.6);
  const snaps: Record<Sheet, number> = {
    full: 0,
    half: Math.round(sheetHeight * 0.45),
    peek: Math.max(0, sheetHeight - 120),
  };
  const offset = drag ?? snaps[sheet];
  const padding = useMemo(
    () =>
      mobile
        ? { top: 16, right: 16, left: 16, bottom: sheetHeight - snaps[sheet] }
        : { top: 24, right: 24, left: 24, bottom: 24 },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [mobile, sheet, sheetHeight],
  );

  function startDrag(pointer: ReactPointerEvent<HTMLButtonElement>) {
    if (!mobile) return;
    dragStart.current = {
      y: pointer.clientY,
      offset: snaps[sheet],
      time: performance.now(),
    };
    suppressClick.current = false;
    pointer.currentTarget.setPointerCapture(pointer.pointerId);
  }
  function moveDrag(pointer: ReactPointerEvent<HTMLButtonElement>) {
    const start = dragStart.current;
    if (!start) return;
    const delta = pointer.clientY - start.y;
    if (Math.abs(delta) > 4) suppressClick.current = true;
    if (suppressClick.current)
      setDrag(Math.min(snaps.peek, Math.max(0, start.offset + delta)));
  }
  function endDrag(pointer: ReactPointerEvent<HTMLButtonElement>) {
    const start = dragStart.current;
    dragStart.current = null;
    if (!start || !suppressClick.current) return;
    const current = Math.min(
      snaps.peek,
      Math.max(0, start.offset + pointer.clientY - start.y),
    );
    const velocity =
      (pointer.clientY - start.y) / Math.max(1, performance.now() - start.time);
    const projected = current + velocity * 180;
    const nearest = (Object.keys(snaps) as Sheet[]).reduce((best, key) =>
      Math.abs(snaps[key] - projected) < Math.abs(snaps[best] - projected)
        ? key
        : best,
    );
    setSheet(nearest);
    setDrag(null);
  }

  const windowTitle = dayHeading(day, clock.date);
  const windowSubtitle = isToday
    ? `${longDate(clock.date)}, ${clockText(clock.minutes)}`
    : dayNumber(day) < dayNumber(clock.date)
      ? `${longDate(day)}, already past`
      : ["Tomorrow", "Yesterday"].includes(windowTitle)
        ? longDate(day)
        : "";
  const backLabel = view.place
    ? `Back to ${PLACE_BY_CODE.get(view.place)?.shortName}`
    : `Back to ${["Today", "Tomorrow"].includes(windowTitle) ? windowTitle.toLowerCase() : shortDate(day)}`;
  const selectedPlace = view.place ? PLACE_BY_CODE.get(view.place) : undefined;
  const eventDays = new Set(
    dataset.flatMap((event) =>
      event.occurrences.map((occurrence) => occurrence.startDate),
    ),
  );

  const errorMessage = (
    <ListMessage
      title="Events couldn't load"
      body="The event list didn't respond. Check your connection, then try again."
    >
      <button type="button" data-primary onClick={() => setData("sample")}>
        Try again
      </button>
    </ListMessage>
  );

  let listBody;
  if (data === "loading") listBody = <LoadingRows />;
  else if (data === "error") listBody = errorMessage;
  else if (!rows.length) {
    const narrowed = !!view.q || filterCount > 0 || !!view.place;
    const partPhrase =
      part === "now"
        ? "right now"
        : part === "all"
          ? dayPhrase
          : `${dayPhrase === "today" ? "this" : "in the"} ${PART_LABELS[part].toLowerCase()}${dayPhrase === "today" ? "" : ` ${dayPhrase}`}`;
    listBody = (
      <ListMessage
        title={
          view.q
            ? `No events match “${view.q}” ${partPhrase}`
            : narrowed
              ? `Nothing matches ${partPhrase}`
              : part === "all"
                ? `Nothing on ${partPhrase}`
                : `Nothing ${partPhrase}`
        }
        body={
          part !== "all" && counts.all
            ? `There ${counts.all === 1 ? "is 1 event" : `are ${counts.all} events`} at other times ${dayPhrase}.`
            : nextDay
              ? `The next day with events is ${dayHeading(nextDay.date, clock.date).toLowerCase() === "tomorrow" ? "tomorrow" : longDate(nextDay.date)}.`
              : narrowed
                ? "Try removing a filter or searching for something broader."
                : "New events appear here as announcements are published."
        }
      >
        {part !== "all" && counts.all > 0 ? (
          <button type="button" data-primary onClick={() => choosePart("all")}>
            Show all day ({counts.all})
          </button>
        ) : (
          nextDay && (
            <button
              type="button"
              data-primary
              onClick={() => chooseDay(nextDay.date)}
            >
              Show {dayHeading(nextDay.date, clock.date)} ({nextDay.count})
            </button>
          )
        )}
        {(!!view.q || filterCount > 0) && (
          <button
            type="button"
            onClick={() => update({ q: "", filters: NO_FILTERS })}
          >
            Clear search and filters
          </button>
        )}
        {view.place && (
          <button type="button" onClick={() => selectPlace(null)}>
            Show all places
          </button>
        )}
      </ListMessage>
    );
  } else
    listBody = (
      <>
        <EventGroups
          groups={groups}
          clock={clock}
          hoveredPlace={view.mode === "map" ? hovered : null}
          showEarlier={showEarlier}
          dense={false}
          selectedKey={inspecting ? view.event : null}
          onToggleEarlier={() => setShowEarlier(!showEarlier)}
          onOpen={openEvent}
          onHover={setHovered}
          onStep={inspecting ? openEvent : undefined}
        />
        {unmapped > 0 && !view.place && view.mode === "map" && (
          <p className={styles.unmappedNote}>
            {unmapped} {unmapped === 1 ? "event is" : "events are"} online or
            {unmapped === 1 ? " has" : " have"} no confirmed place, so{" "}
            {unmapped === 1 ? "it's" : "they're"} only in this list.
          </p>
        )}
        {nextDay && (
          <button
            type="button"
            className={styles.nextDay}
            onClick={() => chooseDay(nextDay.date)}
          >
            <span>Next</span>
            <strong>{dayHeading(nextDay.date, clock.date)}</strong>
            <span>
              {nextDay.count} {nextDay.count === 1 ? "event" : "events"}
            </span>
            <Icon name="back" size={18} />
          </button>
        )}
      </>
    );

  const listContent = (
    <>
      <div className={styles.listHeader}>
        <h1>{windowTitle}</h1>
        {windowSubtitle && <p>{windowSubtitle}</p>}
      </div>
      {(data === "sample" || data === "none") && counts.all > 0 && (
        <div className={styles.parts} role="group" aria-label="Time of day">
          {(["all", "now", "morning", "afternoon", "evening"] as const)
            .filter(
              (option) =>
                option === "all" || option === part || counts[option] > 0,
            )
            .map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={part === option}
                data-now={option === "now" || undefined}
                onClick={() => choosePart(option)}
              >
                {PART_LABELS[option]}
                <span>{counts[option]}</span>
              </button>
            ))}
        </div>
      )}
      {selectedPlace && (
        <PlaceCard
          place={selectedPlace}
          count={eventCount}
          windowLabel={dayPhrase}
          onClear={() => selectPlace(null)}
        />
      )}
      {listBody}
    </>
  );

  const chips = [
    ...view.filters.formats.map((value) => ({
      facet: "formats" as const,
      value,
      label: value,
    })),
    ...view.filters.topics.map((value) => ({
      facet: "topics" as const,
      value,
      label: value,
    })),
    ...view.filters.modes.map((value) => ({
      facet: "modes" as const,
      value,
      label: MODE_LABELS[value],
    })),
  ];
  const chipRow = (chips.length > 0 ||
    (view.mode === "calendar" && selectedPlace)) && (
    <div className={styles.chips}>
      {view.mode === "calendar" && selectedPlace && (
        <button
          type="button"
          aria-label={`Show all places, not only ${selectedPlace.shortName}`}
          onClick={() => selectPlace(null)}
        >
          {selectedPlace.shortName}
          <Icon name="close" size={14} />
        </button>
      )}
      {chips.map((chip) => (
        <button
          key={`${chip.facet}-${chip.value}`}
          type="button"
          aria-label={`Remove filter: ${chip.label}`}
          onClick={() =>
            update({
              filters: {
                ...view.filters,
                [chip.facet]: (view.filters[chip.facet] as string[]).filter(
                  (item) => item !== chip.value,
                ),
              },
            })
          }
        >
          {chip.label}
          <Icon name="close" size={14} />
        </button>
      ))}
    </div>
  );

  const modeNav = (className: string | undefined) => (
    <nav className={className} aria-label="Views">
      {MODES.map((mode) => (
        <button
          key={mode.id}
          type="button"
          aria-pressed={view.mode === mode.id}
          onClick={() => switchMode(mode.id)}
        >
          <Icon name={mode.icon} size={19} />
          <span>{mode.label}</span>
        </button>
      ))}
    </nav>
  );

  const inspectorDetail = detailRow && (
    <EventDetail
      row={detailRow}
      clock={clock}
      onClose={view.mode === "calendar" ? closeEvent : undefined}
      placeAction={{ label: "Show in map view", onClick: showInMap }}
      showMiniMap
      takeFocus={false}
      onNotice={setNotice}
    />
  );

  return (
    <ThemeContext
      value={{
        theme: view.palette,
        basemap: resolveBasemap(view.basemap, clock.minutes),
      }}
    >
      <div
        className={styles.app}
        data-theme={view.palette}
        data-view={view.mode}
        data-selected={!!detailRow || undefined}
      >
        <header className={styles.topbar}>
          <div className={styles.brand}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="4" />
              <circle cx="12" cy="12" r="9" />
            </svg>
            <span>NTU Events</span>
          </div>
          {modeNav(styles.viewTabs)}
          <div className={styles.searchRow}>
            <label className={styles.search}>
              <Icon name="search" />
              <span className="sr-only">Search events</span>
              <input
                type="search"
                value={view.q}
                placeholder="Search events or places"
                onChange={(input) =>
                  update({
                    q: input.target.value,
                    event: inspecting ? view.event : null,
                  })
                }
              />
            </label>
            <button
              type="button"
              className={styles.filterButton}
              data-active={filterCount > 0 || undefined}
              aria-label={
                filterCount ? `Filters, ${filterCount} on` : "Filters"
              }
              onClick={() => setFiltersOpen(true)}
            >
              <Icon name="sliders" />
              <span className={styles.filterLabel}>Filters</span>
              {filterCount > 0 && (
                <span className={styles.badge}>{filterCount}</span>
              )}
            </button>
            <ReviewControls
              theme={view.palette}
              basemap={view.basemap}
              onTheme={(palette) => update({ palette })}
              onBasemap={(basemap) => update({ basemap })}
              time={time}
              data={data}
              mapDown={mapDown}
              onTime={setTime}
              onData={setData}
              onMap={setMapDown}
            />
          </div>
        </header>

        <div className={styles.controls}>
          {view.mode === "calendar" ? (
            <CalendarToolbar
              weekStart={weekStart}
              today={clock.date}
              day={shownDay}
              counts={dayCounts}
              onWeek={(week) => {
                pushedEvent.current = false;
                update({ week, event: null });
              }}
              onDay={setCalendarDay}
            />
          ) : (
            <>
              <nav className={styles.rail} aria-label="Day">
                {stripDays.map((date, index) => (
                  <button
                    key={date}
                    type="button"
                    aria-pressed={date === day}
                    data-empty={!stripCounts[index] || undefined}
                    aria-label={`${longDate(date)}: ${stripCounts[index]} ${stripCounts[index] === 1 ? "event" : "events"}`}
                    onClick={() => chooseDay(date)}
                  >
                    <span>
                      {index === 0 ? "Today" : dayParts(date).weekday}
                    </span>
                    <strong>{dayParts(date).day}</strong>
                  </button>
                ))}
                <button
                  type="button"
                  aria-pressed={!stripDays.includes(day)}
                  aria-expanded={pickerOpen}
                  aria-label="Other dates"
                  title="Other dates"
                  onClick={() => setPickerOpen(!pickerOpen)}
                >
                  <Icon name="calendar" size={18} />
                  {!stripDays.includes(day) && (
                    <strong>{dayParts(day).day}</strong>
                  )}
                </button>
              </nav>
              {pickerOpen && (
                <DatePicker
                  day={day}
                  today={clock.date}
                  eventDays={eventDays}
                  onPick={chooseDay}
                />
              )}
            </>
          )}
          {chipRow}
        </div>

        {view.mode === "map" && (
          <>
            <main
              className={styles.panel}
              aria-label="Events"
              data-sheet={sheet}
              data-dragging={drag !== null || undefined}
              style={
                {
                  "--sheet-height": `${sheetHeight}px`,
                  "--sheet-offset": `${offset}px`,
                  "--sheet-bottom": `${mapBox.bottom}px`,
                } as CSSProperties
              }
            >
              <button
                type="button"
                className={styles.handle}
                aria-label={
                  sheet === "full" ? "Show the map" : "Show more of the list"
                }
                onPointerDown={startDrag}
                onPointerMove={moveDrag}
                onPointerUp={endDrag}
                onPointerCancel={() => {
                  dragStart.current = null;
                  setDrag(null);
                }}
                onClick={() => {
                  if (suppressClick.current) {
                    suppressClick.current = false;
                    return;
                  }
                  setSheet(
                    sheet === "full"
                      ? "half"
                      : sheet === "half"
                        ? "full"
                        : "half",
                  );
                }}
              >
                <span />
              </button>
              <div className={styles.views}>
                <div
                  ref={listRef}
                  className={styles.view}
                  data-hidden={!!detailRow || undefined}
                  inert={!!detailRow}
                >
                  {listContent}
                </div>
                {detailRow && (
                  <div className={styles.view}>
                    <EventDetail
                      row={detailRow}
                      clock={clock}
                      back={{ label: backLabel, onClick: closeEvent }}
                      placeAction={{
                        label: "Show on the map",
                        onClick: (code) => {
                          setFocus((current) => ({
                            code,
                            nonce: current.nonce + 1,
                          }));
                          if (mobile) setSheet("peek");
                        },
                      }}
                      onNotice={setNotice}
                    />
                  </div>
                )}
              </div>
            </main>
            <section
              ref={mapAreaRef}
              className={styles.mapArea}
              aria-label="Map"
            >
              <NightMap
                markers={data === "sample" || data === "none" ? markers : []}
                selected={view.place}
                hovered={detailRow?.occurrence.placeCode ?? hovered}
                focus={focus}
                padding={padding}
                forceUnavailable={mapDown}
                onSelect={selectPlace}
                onHover={setHovered}
              />
              <div className={styles.legend}>
                <span data-tone="lamp">On now</span>
                <span data-tone="soon">Starting soon</span>
                <span data-tone="moon">Later</span>
              </div>
            </section>
          </>
        )}

        {view.mode === "list" && (
          <>
            <main className={styles.panel} aria-label="Events">
              <div className={styles.views}>
                <div ref={listRef} className={styles.view}>
                  {listContent}
                </div>
              </div>
            </main>
            {!mobile && (
              <aside className={styles.inspector} aria-label="Event details">
                {inspectorDetail ?? (
                  <div className={styles.inspectorEmpty}>
                    <p>Select an event to see its details here.</p>
                    <p>Use the ↑ and ↓ keys to move through the list.</p>
                  </div>
                )}
              </aside>
            )}
          </>
        )}

        {view.mode === "calendar" && (
          <>
            <main className={styles.panel} aria-label="Calendar">
              {data === "loading" ? (
                <LoadingRows />
              ) : data === "error" ? (
                errorMessage
              ) : mobile ? (
                <CalendarDay
                  rows={weekRows}
                  weekStart={weekStart}
                  day={shownDay}
                  clock={clock}
                  selectedKey={view.event}
                  onSelect={openEvent}
                />
              ) : (
                <CalendarWeek
                  rows={weekRows}
                  weekStart={weekStart}
                  clock={clock}
                  selectedKey={view.event}
                  onSelect={openEvent}
                />
              )}
            </main>
            {!mobile && detailRow && (
              <aside className={styles.inspector} aria-label="Event details">
                {inspectorDetail}
              </aside>
            )}
          </>
        )}

        {mobile && view.mode !== "map" && detailRow && (
          <div
            className={styles.overlay}
            role="region"
            aria-label="Event details"
          >
            <EventDetail
              row={detailRow}
              clock={clock}
              back={{ label: "Back", onClick: closeEvent }}
              placeAction={{ label: "Show in map view", onClick: showInMap }}
              showMiniMap
              onNotice={setNotice}
            />
          </div>
        )}

        {modeNav(styles.tabbar)}

        <p className={styles.notice} role="status">
          {notice}
        </p>

        <FilterDialog
          open={filtersOpen}
          filters={view.filters}
          options={options}
          resultCount={distinct(view.mode === "calendar" ? weekRows : allRows)}
          onChange={(filters) =>
            update({ filters, event: inspecting ? view.event : null })
          }
          onClose={() => setFiltersOpen(false)}
        />
      </div>
    </ThemeContext>
  );
}

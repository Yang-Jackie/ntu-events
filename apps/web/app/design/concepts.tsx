"use client";

import { useEffect, useRef, useState } from "react";

import { CampusMap } from "./campus-map";
import { DarkDiscovery, type ConceptFilters } from "./dark-discovery";
import darkStyles from "./dark.module.css";
import {
  DEMO_TODAY,
  EVENTS,
  sampleDate,
  eventOnDay,
  bySchedule,
  type SampleEvent,
} from "./sample-events";
import styles from "./concepts.module.css";

export type Concept = "explore" | "pulse" | "week";
export type DateFilter = "week" | "today" | number;

const DIRECTIONS = {
  explore: {
    name: "Campus explorer",
    short: "A · Explorer",
    idea: "A map and a compact list, side by side. Places lead; events are one step away.",
    tradeoff:
      "Strong place discovery. The list needs enough room to scan comfortably on a phone.",
  },
  pulse: {
    name: "Campus pulse",
    short: "B · Pulse",
    idea: "A welcoming event feed with a map alongside it. Start with what catches your interest.",
    tradeoff:
      "Easy to browse casually. The map plays a supporting role and the feed asks for more scrolling.",
  },
  week: {
    name: "Week at a glance",
    short: "C · Week",
    idea: "An agenda connected to campus places. Time gives the overview, without needing a dense calendar grid.",
    tradeoff:
      "Clear timing and planning. It feels more structured than open-ended campus exploration.",
  },
};

function Icon({
  name,
}: {
  name: "search" | "pin" | "arrow" | "calendar" | "close" | "compass";
}) {
  const paths = {
    search: (
      <>
        <circle cx="10" cy="10" r="6" />
        <path d="m15 15 5 5" />
      </>
    ),
    pin: (
      <>
        <path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" />
        <circle cx="12" cy="10" r="2.5" />
      </>
    ),
    arrow: (
      <>
        <path d="M4 12h16m-6-6 6 6-6 6" />
      </>
    ),
    calendar: (
      <>
        <rect x="4" y="5" width="16" height="15" rx="3" />
        <path d="M8 3v4m8-4v4M4 10h16m-11 4h2m3 0h2m-7 3h2" />
      </>
    ),
    close: <path d="m6 6 12 12M6 18 18 6" />,
    compass: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="m15.5 8.5-2 5-5 2 2-5Z" />
      </>
    ),
  };
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}

function EventRow({
  event,
  onSelect,
  roomy = false,
}: {
  event: SampleEvent;
  onSelect: () => void;
  roomy?: boolean;
}) {
  return (
    <button
      className={styles.eventCard}
      aria-label={`View details: ${event.title}`}
      onClick={onSelect}
    >
      <span
        className={`${styles.eventArt} ${styles[event.tone]}`}
        aria-hidden="true"
      >
        {event.symbol}
      </span>
      <span className={styles.eventContent}>
        <span className={styles.eventKicker}>
          {event.category}
          <span>{sampleDate(event.date)}</span>
        </span>
        <strong className={styles.eventTitle}>{event.title}</strong>
        <span className={styles.eventTime}>
          {event.time}
          {event.extraSession && (
            <span className={styles.sessionTag}>2 sessions</span>
          )}
        </span>
        <span className={styles.eventLocation}>
          <Icon name="pin" />
          {event.location}
        </span>
        {roomy && <span className={styles.eventHost}>By {event.host}</span>}
      </span>
      <span className={styles.cardArrow}>
        <Icon name="arrow" />
      </span>
    </button>
  );
}

export function ConceptExplorer({
  initialConcept,
}: {
  initialConcept: Concept;
}) {
  const [concept, setConcept] = useState(initialConcept);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [area, setArea] = useState("all");
  const [date, setDate] = useState<DateFilter>("week");
  const [selected, setSelected] = useState<SampleEvent | null>(null);
  const [notice, setNotice] = useState("");
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (selected && !dialog.open) dialog.showModal();
    if (!selected && dialog.open) dialog.close();
  }, [selected]);

  const selectedDay =
    date === "today" ? DEMO_TODAY : typeof date === "number" ? date : null;
  const dateEvents =
    selectedDay === null
      ? EVENTS
      : EVENTS.flatMap((event) => {
          const session = eventOnDay(event, selectedDay);
          return session ? [session] : [];
        });
  const filtered = dateEvents
    .filter((event) => {
      const haystack =
        `${event.title} ${event.category} ${event.host} ${event.location}`.toLowerCase();
      return (
        haystack.includes(query.trim().toLowerCase()) &&
        (category === "all" || event.category === category)
      );
    })
    .sort(bySchedule);
  const visible = filtered.filter(
    (event) => area === "all" || event.place === area,
  );
  const direction = DIRECTIONS[concept];

  function changeConcept(next: Concept) {
    setConcept(next);
    window.history.replaceState(null, "", `/design?concept=${next}`);
  }

  function openEvent(event: SampleEvent) {
    setNotice("");
    setSelected(EVENTS.find((sample) => sample.id === event.id) ?? event);
  }

  function reset() {
    setQuery("");
    setCategory("all");
    setArea("all");
    setDate("week");
  }

  const results = (
    <>
      <div className={styles.resultsHeading}>
        <h2>
          {area === "all"
            ? date === "today"
              ? "On today"
              : typeof date === "number"
                ? sampleDate(date)
                : "This week"
            : area}
        </h2>
        <span>
          {visible.length} {visible.length === 1 ? "event" : "events"}
        </span>
      </div>
      {area !== "all" && (
        <p className={styles.filterNote}>
          Showing this place. Online and unconfirmed places are outside this
          filter.{" "}
          <button onClick={() => setArea("all")}>Show all places</button>
        </p>
      )}
      {visible.length ? (
        <div className={styles.eventList}>
          {visible.map((event) => (
            <EventRow
              key={event.id}
              event={event}
              roomy={concept === "pulse"}
              onSelect={() => openEvent(event)}
            />
          ))}
        </div>
      ) : (
        <div className={styles.empty} role="status">
          <Icon name="search" />
          <h3>No events match just yet.</h3>
          <p>Try another date, a different place, or a broader search.</p>
          <button onClick={reset}>Clear filters</button>
        </div>
      )}
    </>
  );

  const dialog = (
    <dialog
      ref={dialogRef}
      className={`${styles.detail} ${concept === "pulse" ? "" : darkStyles.darkDetail} ${concept === "explore" ? darkStyles.mapDetail : ""}`}
      aria-labelledby="sample-event-title"
      onClose={() => setSelected(null)}
      onClick={(e) => {
        if (e.target === e.currentTarget) dialogRef.current?.close();
      }}
    >
      {selected && (
        <div className={styles.detailInner}>
          <button
            className={styles.closeDetail}
            aria-label="Close event details"
            onClick={() => dialogRef.current?.close()}
          >
            <Icon name="close" />
          </button>
          <span
            className={`${styles.detailArt} ${styles[selected.tone]}`}
            aria-hidden="true"
          >
            {selected.symbol}
          </span>
          <p className={styles.detailCategory}>
            {selected.category} · sample event
          </p>
          <h2 id="sample-event-title">{selected.title}</h2>
          <p className={styles.detailHost}>By {selected.host}</p>
          <div className={styles.detailFacts}>
            <div>
              <Icon name="calendar" />
              <span>
                <strong>{sampleDate(selected.date)}</strong>
                {selected.time}
              </span>
            </div>
            <div>
              <Icon name="pin" />
              <span>
                <strong>
                  {selected.place ??
                    (selected.id === "cv" ? "Online" : "Place to be announced")}
                </strong>
                {selected.location}
              </span>
            </div>
          </div>
          {selected.extraSession && (
            <p className={styles.extraSession}>
              Another session: {sampleDate(selected.extraSession.date)},{" "}
              {selected.extraSession.time}
            </p>
          )}
          <p className={styles.detailDescription}>{selected.description}</p>
          <div className={styles.registration}>
            <strong>Before you go</strong>
            <p>{selected.registration}</p>
            <button
              onClick={() =>
                setNotice(
                  "This is a sample event. In the live app, this would open the organizer's registration page.",
                )
              }
            >
              Registration information
              <Icon name="arrow" />
            </button>
            <button
              className={styles.sourceButton}
              onClick={() =>
                setNotice(
                  "This is fictional content. In the live app, this would open the original announcement.",
                )
              }
            >
              View original announcement
            </button>
            <p className={styles.actionNotice} role="status">
              {notice}
            </p>
          </div>
          <p className={styles.detailSampleNote}>
            Fictional content for design review. No registration is submitted.
          </p>
        </div>
      )}
    </dialog>
  );

  function updateFilters(patch: Partial<ConceptFilters>) {
    if (patch.query !== undefined) setQuery(patch.query);
    if (patch.category !== undefined) setCategory(patch.category);
    if (patch.area !== undefined) setArea(patch.area);
    if (patch.date !== undefined) setDate(patch.date);
  }

  if (concept !== "pulse") {
    return (
      <div className={darkStyles.shell}>
        <DarkDiscovery
          concept={concept}
          filters={{ query, category, area, date }}
          events={visible}
          mapEvents={filtered}
          onConceptChange={changeConcept}
          onFilterChange={updateFilters}
          onEventSelect={openEvent}
          onReset={reset}
        />
        {dialog}
      </div>
    );
  }

  return (
    <div className={`${styles.lab} ${styles[concept]}`}>
      <aside
        className={styles.reviewBar}
        aria-label="Design comparison controls"
      >
        <span className={styles.reviewLabel}>
          Design exploration <span>Sample events · Tue 13 Oct 2026</span>
        </span>
        <nav
          className={styles.conceptTabs}
          aria-label="Choose a design concept"
        >
          {(Object.keys(DIRECTIONS) as Concept[]).map((key) => (
            <button
              key={key}
              aria-pressed={concept === key}
              onClick={() => changeConcept(key)}
            >
              {DIRECTIONS[key].short}
            </button>
          ))}
        </nav>
      </aside>
      <div className={styles.directionNote}>
        <strong>{direction.name}</strong>
        <span>{direction.idea}</span>
      </div>

      <main className={styles.product}>
        <header className={styles.productHeader}>
          <a
            href={`/design?concept=${concept}`}
            className={styles.brand}
            aria-label="NTU Events concept home"
          >
            <span className={styles.brandMark}>
              <Icon name="compass" />
            </span>
            ntu<span>events</span>
          </a>
          <span className={styles.headerContext}>
            A little more campus in your week.
          </span>
          <span className={styles.campusTag}>
            <span />
            NTU, Singapore
          </span>
        </header>

        <div className={styles.intro}>
          <div>
            <p className={styles.introLabel}>Good things happen around here</p>
            <h1>What&apos;s on at NTU?</h1>
            <p>A new skill, a familiar face, something unexpected.</p>
          </div>
          <span className={styles.introDecoration} aria-hidden="true">
            ✳
          </span>
        </div>

        <div className={styles.controls}>
          <label className={styles.search}>
            <Icon name="search" />
            <span className={styles.srOnly}>Search sample events</span>
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="An event, an interest, a place…"
            />
          </label>
          <label className={styles.select}>
            <Icon name="calendar" />
            <span className={styles.srOnly}>Choose dates</span>
            <select
              value={date}
              onChange={(e) =>
                setDate(
                  e.target.value === "week" || e.target.value === "today"
                    ? e.target.value
                    : Number(e.target.value),
                )
              }
            >
              <option value="week">This week</option>
              <option value="today">Today</option>
              {typeof date === "number" && (
                <option value={date}>{sampleDate(date)}</option>
              )}
            </select>
          </label>
          <label className={styles.select}>
            <Icon name="pin" />
            <span className={styles.srOnly}>Choose a campus place</span>
            <select value={area} onChange={(e) => setArea(e.target.value)}>
              <option value="all">All places</option>
              {["North Spine", "The Hive", "South Spine", "Sports Centre"].map(
                (place) => (
                  <option key={place}>{place}</option>
                ),
              )}
            </select>
          </label>
        </div>

        <div className={styles.categoryBar} aria-label="Filter event interests">
          {["all", "Social", "Sports", "Creative", "Learning", "Community"].map(
            (item) => (
              <button
                key={item}
                aria-pressed={category === item}
                onClick={() => setCategory(item)}
              >
                {item === "all" ? "Everything" : item}
              </button>
            ),
          )}
          {(query ||
            area !== "all" ||
            category !== "all" ||
            date !== "week") && (
            <button className={styles.clearFilters} onClick={reset}>
              Clear filters
            </button>
          )}
        </div>

        <div className={styles.discovery}>
          <section className={styles.results} aria-label="Sample event results">
            {results}
          </section>
          <div className={styles.mapPanel}>
            <CampusMap events={filtered} area={area} onAreaChange={setArea} />
            <p className={styles.mapHint}>
              Pick a place to see what&apos;s happening there.
            </p>
          </div>
        </div>

        <footer className={styles.productFooter}>
          <span>Made for the days between classes.</span>
          <span>Sample content · Singapore time</span>
        </footer>
      </main>

      <aside className={styles.comparisonNote}>
        <strong>Consider this direction</strong>
        <p>{direction.tradeoff}</p>
        <span>
          Try searching, choosing a date or place, opening an event, and
          switching concepts. Your filters stay with you.
        </span>
      </aside>

      {dialog}
    </div>
  );
}

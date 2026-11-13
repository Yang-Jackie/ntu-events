"use client";

import { useState } from "react";

import type { Concept, DateFilter } from "./concepts";
import { DarkCampusMap } from "./dark-map";
import {
  DAYS,
  DEMO_TODAY,
  WEEK,
  bySchedule,
  eventOnDay,
  sampleDate,
  type SampleEvent,
} from "./sample-events";
import styles from "./dark.module.css";

export type ConceptFilters = {
  query: string;
  date: DateFilter;
  category: string;
  area: string;
};
type Props = {
  concept: "explore" | "week";
  filters: ConceptFilters;
  events: SampleEvent[];
  mapEvents: SampleEvent[];
  onConceptChange: (concept: Concept) => void;
  onFilterChange: (filters: Partial<ConceptFilters>) => void;
  onEventSelect: (event: SampleEvent) => void;
  onReset: () => void;
};

function SearchIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
    >
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m16 16 4 4" />
    </svg>
  );
}

function registrationCue(event: SampleEvent) {
  if (event.registration.startsWith("Register by"))
    return event.registration.split(" · ")[0];
  if (event.registration.startsWith("No registration"))
    return "No sign-up needed";
  if (event.registration.startsWith("Sign-up requested"))
    return "Sign-up requested";
  return "Registration not confirmed";
}

function EventSummary({
  event,
  agenda,
  onSelect,
}: {
  event: SampleEvent;
  agenda: boolean;
  onSelect: () => void;
}) {
  const deadline = event.registration.startsWith("Register by");
  return (
    <button
      className={`${styles.eventRow} ${agenda ? styles.agendaRow : ""}`}
      aria-label={`View details: ${event.title}`}
      onClick={onSelect}
    >
      {agenda && (
        <span className={styles.agendaTime}>
          {event.startMinutes === undefined ? "Time TBA" : event.time}
        </span>
      )}
      <span className={styles.eventBody}>
        <strong>{event.title}</strong>
        {!agenda && (
          <span className={styles.eventWhen}>
            {sampleDate(event.date)} <span>{event.time}</span>
          </span>
        )}
        <span className={styles.eventPlace}>{event.location}</span>
        <span
          className={`${styles.eventCue} ${deadline ? styles.deadline : ""}`}
        >
          {registrationCue(event)}
          {event.extraSession ? " · 2 sessions" : ""}
        </span>
      </span>
      <svg
        className={styles.rowChevron}
        viewBox="0 0 16 16"
        aria-hidden="true"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
      >
        <path d="m6 4 4 4-4 4" />
      </svg>
    </button>
  );
}

export function DarkDiscovery({
  concept,
  filters,
  events,
  mapEvents,
  onConceptChange,
  onFilterChange,
  onEventSelect,
  onReset,
}: Props) {
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [listVisible, setListVisible] = useState(true);
  const [mapOpen, setMapOpen] = useState(false);
  const [activePlace, setActivePlace] = useState<string | null>(null);
  const agenda = concept === "week";
  const activeFilters =
    Number(filters.category !== "all") + Number(filters.area !== "all");
  const hasFilters =
    !!filters.query || activeFilters > 0 || filters.date !== "week";
  const unmapped = events.filter((event) => !event.place).length;

  function selectEvent(event: SampleEvent) {
    setActivePlace(event.place);
    onEventSelect(event);
  }
  function selectPlace(place: string) {
    const next = filters.area === place ? "all" : place;
    setActivePlace(next === "all" ? null : next);
    onFilterChange({ area: next });
    setListVisible(true);
    setExpanded(true);
  }
  function reset() {
    setActivePlace(null);
    onReset();
  }

  const search = (
    <label className={styles.search}>
      <SearchIcon />
      <span className={styles.srOnly}>Search sample events</span>
      <input
        type="search"
        value={filters.query}
        placeholder="Search events, interests, places"
        onChange={(event) => onFilterChange({ query: event.target.value })}
      />
    </label>
  );
  const filterButton = (
    <button
      className={`${styles.filterButton} ${activeFilters ? styles.filterActive : ""}`}
      aria-expanded={filtersOpen}
      onClick={() => setFiltersOpen(!filtersOpen)}
    >
      <svg
        viewBox="0 0 20 20"
        aria-hidden="true"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
      >
        <path d="M3 5h14M3 10h14M3 15h14" />
        <circle cx="7" cy="5" r="2" fill="currentColor" />
        <circle cx="13" cy="10" r="2" fill="currentColor" />
        <circle cx="8" cy="15" r="2" fill="currentColor" />
      </svg>
      Filters{activeFilters > 0 && <span>{activeFilters}</span>}
    </button>
  );
  const dateSelect = (
    <label className={styles.dateSelect}>
      <span className={styles.srOnly}>Choose dates</span>
      <select
        value={filters.date}
        onChange={(event) =>
          onFilterChange({
            date:
              event.target.value === "week" || event.target.value === "today"
                ? event.target.value
                : Number(event.target.value),
          })
        }
      >
        <option value="week">This week</option>
        <option value="today">Today</option>
        {WEEK.map((day) => (
          <option key={day} value={day}>
            {sampleDate(day)}
          </option>
        ))}
      </select>
    </label>
  );
  const filterFields = filtersOpen && (
    <div className={styles.filterFields}>
      <label>
        Interest
        <select
          aria-label="Choose an interest"
          value={filters.category}
          onChange={(event) => onFilterChange({ category: event.target.value })}
        >
          {["all", "Social", "Sports", "Creative", "Learning", "Community"].map(
            (category) => (
              <option key={category} value={category}>
                {category === "all" ? "Everything" : category}
              </option>
            ),
          )}
        </select>
      </label>
      <label>
        Place
        <select
          aria-label="Choose a campus place"
          value={filters.area}
          onChange={(event) => {
            onFilterChange({ area: event.target.value });
            setActivePlace(
              event.target.value === "all" ? null : event.target.value,
            );
          }}
        >
          {[
            "all",
            "North Spine",
            "The Hive",
            "South Spine",
            "Sports Centre",
          ].map((place) => (
            <option key={place} value={place}>
              {place === "all" ? "All places" : place}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
  const resultsLabel = (
    <div className={styles.resultsLabel}>
      <span>
        {filters.area !== "all"
          ? filters.area
          : filters.date === "today"
            ? "Today"
            : typeof filters.date === "number"
              ? sampleDate(filters.date)
              : "This week"}
        <strong>
          {events.length} {events.length === 1 ? "event" : "events"}
        </strong>
      </span>
      {hasFilters && <button onClick={reset}>Clear filters</button>}
    </div>
  );
  const placeNotice = filters.area !== "all" && (
    <p className={styles.placeNotice}>
      Showing this place; online and unconfirmed places are outside this filter.{" "}
      <button
        onClick={() => {
          onFilterChange({ area: "all" });
          setActivePlace(null);
        }}
      >
        Show all places
      </button>
    </p>
  );
  const empty = (
    <div className={styles.empty} role="status">
      <h2>No matching events</h2>
      <p>Try a different date or place, or clear your filters.</p>
      <button onClick={reset}>Clear filters</button>
    </div>
  );
  const eventRows = events.map((event) => (
    <EventSummary
      key={event.id}
      event={event}
      agenda={agenda}
      onSelect={() => selectEvent(event)}
    />
  ));
  const map = (
    <DarkCampusMap
      events={mapEvents}
      area={filters.area}
      activePlace={activePlace}
      presentation={concept}
      expanded={expanded}
      onPlaceSelect={selectPlace}
    />
  );

  return (
    <>
      <aside
        className={styles.reviewBar}
        aria-label="Design comparison controls"
      >
        <span>
          Design exploration{" "}
          <small>
            Sample events
            <span className={styles.demoDate}> · Tue 13 Oct 2026</span>
          </small>
        </span>
        <nav aria-label="Choose a design concept">
          {(
            [
              ["explore", "A · Explorer"],
              ["pulse", "B · Pulse"],
              ["week", "C · Week"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              aria-pressed={concept === key}
              onClick={() => onConceptChange(key)}
            >
              {label}
            </button>
          ))}
        </nav>
      </aside>
      <header className={styles.header}>
        <a
          href={`/design?concept=${concept}`}
          className={styles.brand}
          aria-label="NTU Events concept home"
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="9" />
            <path d="m15.5 8.5-2 5-5 2 2-5Z" />
          </svg>
          <strong>
            ntu <span>events</span>
          </strong>
        </a>
        <nav aria-label="Discovery view">
          <button
            aria-pressed={!agenda}
            onClick={() => onConceptChange("explore")}
          >
            Map
          </button>
          <button aria-pressed={agenda} onClick={() => onConceptChange("week")}>
            Agenda
          </button>
        </nav>
        <span className={styles.headerPlace}>NTU, Singapore</span>
      </header>

      {agenda ? (
        <main className={styles.agendaPage}>
          <div className={styles.agendaHeading}>
            <div>
              <h1>Events at NTU</h1>
              <p>12–18 October 2026</p>
            </div>
            <div className={styles.agendaSearch}>
              {search}
              {filterButton}
            </div>
          </div>
          {filterFields}
          <nav
            className={styles.days}
            aria-label="Choose a day in the sample week"
          >
            <button
              className={styles.wholeWeek}
              aria-pressed={filters.date === "week"}
              onClick={() => onFilterChange({ date: "week" })}
            >
              Whole week
            </button>
            {WEEK.map((day, index) => (
              <button
                key={day}
                aria-label={sampleDate(day)}
                aria-pressed={
                  filters.date === day ||
                  (filters.date === "today" && day === DEMO_TODAY)
                }
                onClick={() => onFilterChange({ date: day })}
              >
                <span>{DAYS[index]}</span>
                <strong>{day}</strong>
                {day === DEMO_TODAY && <i aria-label="Sample today" />}
              </button>
            ))}
          </nav>
          <div className={styles.agendaLayout}>
            <section
              className={styles.agendaResults}
              aria-label="Sample event results"
            >
              {resultsLabel}
              {placeNotice}
              {!events.length ? (
                empty
              ) : filters.date === "week" ? (
                WEEK.map((day) => {
                  const dayEvents = events
                    .flatMap((event) => {
                      const session = eventOnDay(event, day);
                      return session ? [session] : [];
                    })
                    .sort(bySchedule);
                  return (
                    dayEvents.length > 0 && (
                      <section key={day} className={styles.dayGroup}>
                        <h2>
                          {day === DEMO_TODAY ? "Today" : DAYS[day - 12]}
                          <span>{day} October</span>
                        </h2>
                        <div>
                          {dayEvents.map((event) => (
                            <EventSummary
                              key={event.id}
                              event={event}
                              agenda
                              onSelect={() => selectEvent(event)}
                            />
                          ))}
                        </div>
                      </section>
                    )
                  );
                })
              ) : (
                <div className={styles.singleDay}>{eventRows}</div>
              )}
            </section>
            <aside
              className={`${styles.agendaMap} ${mapOpen ? styles.mapOpen : ""}`}
            >
              <h2>Campus map</h2>
              <button
                className={styles.mapDisclosure}
                aria-expanded={mapOpen}
                aria-controls="agenda-campus-map"
                onClick={() => setMapOpen(!mapOpen)}
              >
                {mapOpen ? "Hide campus map" : "Show campus map"}
                <span aria-hidden="true">{mapOpen ? "−" : "+"}</span>
              </button>
              <div className={styles.agendaMapBody} id="agenda-campus-map">
                {map}
                <p>Select a place to narrow the events.</p>
                {filters.area !== "all" && (
                  <button
                    className={styles.clearPlace}
                    onClick={() => {
                      onFilterChange({ area: "all" });
                      setActivePlace(null);
                    }}
                  >
                    Clear place filter
                  </button>
                )}
              </div>
            </aside>
          </div>
        </main>
      ) : (
        <main className={styles.explorer}>
          {map}
          <div className={styles.mapLocation}>
            Nanyang Technological University
          </div>
          <div className={styles.mobileSearch}>
            {search}
            {filterButton}
            {filterFields}
            {dateSelect}
          </div>
          {listVisible ? (
            <section
              className={`${styles.explorerPanel} ${expanded ? styles.expandedPanel : ""}`}
              aria-label="Sample event results"
            >
              <div className={styles.panelHeading}>
                <h1>Explore campus</h1>
                <button
                  className={styles.hideList}
                  aria-label="Hide event list"
                  onClick={() => setListVisible(false)}
                >
                  ‹
                </button>
                <button
                  className={styles.expandList}
                  aria-expanded={expanded}
                  aria-label={
                    expanded ? "Collapse event list" : "Expand event list"
                  }
                  onClick={() => setExpanded(!expanded)}
                >
                  {expanded ? "−" : "+"}
                </button>
              </div>
              <div className={styles.desktopSearch}>
                {search}
                <div className={styles.quickFilters}>
                  {dateSelect}
                  {filterButton}
                </div>
                {filterFields}
              </div>
              {resultsLabel}
              {placeNotice}
              <div className={styles.explorerEvents}>
                {events.length ? eventRows : empty}
              </div>
              {unmapped > 0 && (
                <p className={styles.unmappedNote}>
                  {unmapped} {unmapped === 1 ? "event has" : "events have"} no
                  map pin. Included in this list.
                </p>
              )}
            </section>
          ) : (
            <button
              className={styles.showList}
              onClick={() => setListVisible(true)}
            >
              Show events <span>{events.length}</span>
            </button>
          )}
        </main>
      )}
    </>
  );
}

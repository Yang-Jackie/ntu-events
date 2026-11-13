"use client";

import { useEffect, useRef } from "react";

import type { AttendanceMode } from "./data";
import { Icon } from "./icons";
import styles from "./prototype.module.css";

export type FilterState = {
  formats: string[];
  topics: string[];
  modes: AttendanceMode[];
};

export const NO_FILTERS: FilterState = { formats: [], topics: [], modes: [] };

export const MODE_LABELS: Record<AttendanceMode, string> = {
  IN_PERSON: "In person",
  ONLINE: "Online",
  HYBRID: "In person and online",
};

type Option = { value: string; count: number };

function toggle<T>(list: T[], value: T) {
  return list.includes(value)
    ? list.filter((item) => item !== value)
    : [...list, value];
}

function ChoiceGroup({
  legend,
  options,
  selected,
  label = (value) => value,
  onToggle,
}: {
  legend: string;
  options: Option[];
  selected: string[];
  label?: (value: string) => string;
  onToggle: (value: string) => void;
}) {
  return (
    <fieldset className={styles.choiceGroup}>
      <legend>{legend}</legend>
      <div>
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={selected.includes(option.value)}
            disabled={!option.count && !selected.includes(option.value)}
            onClick={() => onToggle(option.value)}
          >
            {label(option.value)}
            <span>{option.count}</span>
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export function FilterDialog({
  open,
  filters,
  options,
  resultCount,
  onChange,
  onClose,
}: {
  open: boolean;
  filters: FilterState;
  options: { formats: Option[]; topics: Option[]; modes: Option[] };
  resultCount: number;
  onChange: (filters: FilterState) => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (open && !dialog?.open) dialog?.showModal();
    if (!open && dialog?.open) dialog.close();
  }, [open]);

  const active =
    filters.formats.length + filters.topics.length + filters.modes.length;
  return (
    <dialog
      ref={ref}
      className={styles.filterDialog}
      aria-labelledby="filter-title"
      onClose={onClose}
      onClick={(click) => {
        if (click.target === click.currentTarget) onClose();
      }}
    >
      <div className={styles.filterInner}>
        <header>
          <h2 id="filter-title">Filters</h2>
          <button type="button" aria-label="Close filters" onClick={onClose}>
            <Icon name="close" />
          </button>
        </header>
        <ChoiceGroup
          legend="Kind of event"
          options={options.formats}
          selected={filters.formats}
          onToggle={(value) =>
            onChange({ ...filters, formats: toggle(filters.formats, value) })
          }
        />
        <ChoiceGroup
          legend="Topic"
          options={options.topics}
          selected={filters.topics}
          onToggle={(value) =>
            onChange({ ...filters, topics: toggle(filters.topics, value) })
          }
        />
        <ChoiceGroup
          legend="How to attend"
          options={options.modes}
          selected={filters.modes}
          label={(value) => MODE_LABELS[value as AttendanceMode]}
          onToggle={(value) =>
            onChange({
              ...filters,
              modes: toggle(filters.modes, value as AttendanceMode),
            })
          }
        />
        {filters.modes.length > 0 && !filters.modes.includes("ONLINE") && (
          <p className={styles.filterNote}>
            Online-only events are hidden while this is selected.
          </p>
        )}
        <footer>
          <button
            type="button"
            disabled={!active}
            onClick={() => onChange(NO_FILTERS)}
          >
            Clear filters
          </button>
          <button type="button" data-primary onClick={onClose}>
            Show {resultCount} {resultCount === 1 ? "event" : "events"}
          </button>
        </footer>
      </div>
    </dialog>
  );
}

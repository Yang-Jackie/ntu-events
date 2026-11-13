"use client";

import { createContext, useContext } from "react";

import type { Basemap, Theme } from "./basemap";

// The prototype compares night palettes; both maps restyle with the page.
export const ThemeContext = createContext<{ theme: Theme; basemap: Basemap }>({
  theme: "teal",
  basemap: "campus",
});

export const useTheme = () => useContext(ThemeContext);

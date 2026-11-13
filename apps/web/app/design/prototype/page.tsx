import type { Metadata } from "next";
import { Archivo } from "next/font/google";

import { Prototype } from "./prototype";

// One family; its width axis gives times a condensed, timetable voice.
const archivo = Archivo({
  subsets: ["latin"],
  axes: ["wdth"],
  variable: "--font-archivo",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Discovery prototype",
  robots: { index: false, follow: false },
};

export default async function PrototypePage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(await searchParams))
    if (typeof value === "string") params.set(key, value);
  return (
    <div className={archivo.variable}>
      <Prototype initialSearch={params.toString()} />
    </div>
  );
}

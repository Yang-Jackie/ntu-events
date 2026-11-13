import type { Metadata } from "next";

import { ConceptExplorer, type Concept } from "./concepts";

export const metadata: Metadata = {
  title: "Design concepts",
  robots: { index: false, follow: false },
};

export default async function DesignPage({
  searchParams,
}: {
  searchParams: Promise<{ concept?: string }>;
}) {
  const { concept } = await searchParams;
  const initialConcept: Concept =
    concept === "pulse" || concept === "week" ? concept : "explore";

  return <ConceptExplorer initialConcept={initialConcept} />;
}

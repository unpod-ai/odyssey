import type { Metadata } from "next";
import "./globals.css";
import "./curation.css";

export const metadata: Metadata = {
  title: "odyssey",
  description: "Curate captured agent conversations into training data",
};

// Every page here reads live data from services/api, so render the whole
// app dynamically by default rather than opting each page in individually.
// Route segment config inherits down from a layout unless a page overrides
// it, so this covers current and future pages under app/.
export const dynamic = "force-dynamic";

/** The bare document. The sidebar shell lives in `(dashboard)/layout.tsx`,
 * so `/login` renders without it. */
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

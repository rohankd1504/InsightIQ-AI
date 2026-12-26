import type { Metadata, Viewport } from "next";
import "./globals.css";
import { DatasetProvider } from "@/components/DatasetProvider";
import { AppShell } from "@/components/AppShell";

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000";
const DEFAULT_TITLE = "InsightIQ AI — Integrated Data Analytics & ML Platform";
const DEFAULT_DESCRIPTION =
  "Unified cloud-based data analytics, automated EDA, preprocessing, ML Studio, SHAP explainable AI, and natural-language AI Analyst.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: DEFAULT_TITLE,
    template: "%s | InsightIQ AI",
  },
  description: DEFAULT_DESCRIPTION,
  applicationName: "InsightIQ AI",
  authors: [{ name: "Rohan Dagade", url: "https://github.com/rohankd1504" }],
  creator: "Rohan Dagade",
  keywords: [
    "InsightIQ AI",
    "data analytics",
    "automated EDA",
    "data preprocessing",
    "machine learning",
    "ML Studio",
    "explainable AI",
    "SHAP",
    "AI Analyst",
  ],
  openGraph: {
    type: "website",
    siteName: "InsightIQ AI",
    title: DEFAULT_TITLE,
    description: DEFAULT_DESCRIPTION,
    locale: "en_US",
  },
  twitter: {
    card: "summary_large_image",
    title: DEFAULT_TITLE,
    description: DEFAULT_DESCRIPTION,
  },
  robots: {
    index: true,
    follow: true,
  },
};

export const viewport: Viewport = {
  themeColor: "#0b0f19",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body suppressHydrationWarning>
        <DatasetProvider>
          <AppShell>{children}</AppShell>
        </DatasetProvider>
      </body>
    </html>
  );
}

"use client";

import { ExternalLink } from "lucide-react";
import { Button } from "@/components/ui/button";

const BROWSER_URL =
  process.env.NEXT_PUBLIC_BROWSER_URL || "https://browser.trendgen.pro";

export default function TrendBrowserPage() {
  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold">Trend Browser</h1>
          <p className="text-sm text-muted-foreground">
            Удалённый Chromium на сервере — Instagram, TikTok, Reels, OAuth Meta.
            Трафик идёт с IP сервера, не из РФ.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() =>
            window.open(BROWSER_URL, "trendgen_browser", "noopener,noreferrer")
          }
        >
          <ExternalLink className="h-4 w-4 mr-1.5" />
          Открыть в новой вкладке
        </Button>
      </div>

      <div className="relative min-h-0 flex-1 overflow-hidden rounded-xl border bg-muted/30">
        {/* Basic Auth: браузер спросит логин/пароль контейнера */}
        <iframe
          title="Trend Browser"
          src={BROWSER_URL}
          className="h-full w-full min-h-[70vh] border-0"
          allow="clipboard-read; clipboard-write; fullscreen"
          referrerPolicy="no-referrer"
        />
      </div>
    </div>
  );
}

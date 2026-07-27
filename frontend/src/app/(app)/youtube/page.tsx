import { Suspense } from "react";
import { YoutubePageClient } from "./youtube-page-client";

export default function YoutubePage() {
  return (
    <Suspense
      fallback={
        <div className="p-6 text-sm text-muted-foreground">
          Загрузка YouTube…
        </div>
      }
    >
      <YoutubePageClient />
    </Suspense>
  );
}

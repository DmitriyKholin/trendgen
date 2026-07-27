import { Suspense } from "react";
import { InstagramPageClient } from "./instagram-page-client";

export default function InstagramPage() {
  return (
    <Suspense
      fallback={
        <div className="p-6 text-sm text-muted-foreground">
          Загрузка Instagram…
        </div>
      }
    >
      <InstagramPageClient />
    </Suspense>
  );
}

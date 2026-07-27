"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import { useState } from "react";

export function QueryProvider({ children }: { children: React.ReactNode }) {
  // Используем useState, чтобы QueryClient создавался один раз за жизненный цикл компонента,
  // избегая проблем с пересозданием при ререндарах в Next.js
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60 * 1000, // Данные считаются свежими 1 минуту
            retry: 1, // Повторять упавший запрос 1 раз
            refetchOnWindowFocus: false, // Не делать запрос каждый раз при переключении вкладок браузера
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      {children}
      <ReactQueryDevtools initialIsOpen={false} />
    </QueryClientProvider>
  );
}
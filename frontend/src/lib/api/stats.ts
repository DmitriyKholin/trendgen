import { z } from "zod";

// 1. Zod-схема: описываем структуру ответа от сервера
export const statsSchema = z.object({
  activeTrends: z.number(),
  generatedScripts: z.number(),
  monthlyViews: z.string(),
});

// Автоматически выводим TypeScript-тип из схемы Zod
export type Stats = z.infer<typeof statsSchema>;

// 2. Функция запроса к API
export async function fetchStats(): Promise<Stats> {
  const response = await fetch("/api/stats");
  
  if (!response.ok) {
    throw new Error("Ошибка при загрузке статистики");
  }
  
  const data = await response.json();
  
  // ПРОЦЕСС ВАЛИДАЦИИ: Zod проверит, что data строго соответствует statsSchema.
  // Если бэкенд пришлет ерунду, приложение не сломается тихо, а выдаст понятную ошибку.
  return statsSchema.parse(data);
}
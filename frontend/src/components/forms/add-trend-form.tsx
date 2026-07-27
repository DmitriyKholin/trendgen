"use client";

import { apiClient } from "@/lib/api";
import { getWorkspaceId } from "@/lib/workspace";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useForm, type Resolver } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Loader2 } from "lucide-react";

const trendSchema = z.object({
  url: z.string().url({ message: "Введите корректную ссылку" }),
  platform: z.enum(["instagram", "youtube", "tiktok", "telegram"]),
  notes: z.string().optional(),
});

type TrendFormValues = z.output<typeof trendSchema>;

export function AddTrendForm() {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [loadingText, setLoadingText] = useState("");
  const queryClient = useQueryClient();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<TrendFormValues>({
    resolver: zodResolver(trendSchema) as Resolver<TrendFormValues>,
    defaultValues: { platform: "instagram" },
  });

  async function onSubmit(values: z.infer<typeof trendSchema>) {
    setIsSubmitting(true);
    setLoadingText("Собираем данные видео...");

    try {
      let author = "неизвестно";
      let captionText = values.notes || "";
      let mediaUrl = "";
      let metrics = { views: 0, likes: 0, comments: 0, shares: 0, saves: 0, author_followers_count: 0 };

      if (values.platform === "instagram") {
        try {
          const res = await apiClient.post("/instagram/download-info", { url: values.url });
          const apiData = res.data?.data?.data || res.data?.data;

          if (apiData) {
            const post = apiData.items ? apiData.items[0] : apiData;
            author = post?.user?.username || post?.owner?.username || "неизвестно";
            const originalCaption = post?.caption?.text || post?.edge_media_to_caption?.edges?.[0]?.node?.text || "";

            if (values.notes && originalCaption) {
              captionText = `${values.notes}\n\nОригинал: ${originalCaption}`;
            } else if (originalCaption) {
              captionText = originalCaption;
            }

            const videoVersions = post?.video_versions || [];
            if (videoVersions.length > 0) {
              mediaUrl = videoVersions[0].url;
            } else if (post?.video_url) {
              mediaUrl = post.video_url;
            }

            metrics.views = post?.view_count || post?.play_count || 0;
            metrics.likes = post?.like_count || post?.edge_media_preview_like?.count || 0;
            metrics.comments = post?.comment_count || post?.edge_media_to_comment?.count || 0;
          }
        } catch (apiErr) {
          console.warn("Не удалось получить детали из IG", apiErr);
        }
      }

      setLoadingText("Сохраняем тренд...");

      const payload = {
        workspace_id: getWorkspaceId(),
        url: values.url,
        platform: values.platform,
        author: author,
        caption: captionText,
        media_url: mediaUrl,
        metrics: metrics,
      };

      await apiClient.post("/trends/manual", payload);
      await queryClient.invalidateQueries({ queryKey: ["trends"] });
      reset();
    } catch (error: any) {
      console.error("Ошибка при сохранении:", error);
      alert("Ошибка при сохранении. Проверьте консоль.");
    } finally {
      setIsSubmitting(false);
      setLoadingText("");
    }
  }

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      className="flex flex-col space-y-6 bg-card p-6 rounded-xl border shadow-sm h-full"
    >
      <div className="space-y-1">
        <h3 className="text-lg font-medium">Добавить ролик</h3>
        <p className="text-sm text-muted-foreground">
          Вставьте ссылку и заметки. Робот сам соберет статистику.
        </p>
      </div>
      <div className="flex-1 grid grid-cols-1 gap-4">
        <div className="space-y-2">
          <label className="text-sm font-medium">Ссылка на видео *</label>
          <Input placeholder="https://instagram.com/reel/..." {...register("url")} />
          {errors.url && <p className="text-xs text-destructive">{errors.url.message}</p>}
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">Платформа *</label>
          <select
            {...register("platform")}
            className="flex h-9 w-full rounded-lg border border-input bg-transparent px-3 py-1 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <option value="instagram">Instagram</option>
            <option value="youtube">YouTube Shorts</option>
            <option value="tiktok">TikTok</option>
            <option value="telegram">Telegram</option>
          </select>
        </div>
        <div className="space-y-2 flex flex-col flex-1">
          <label className="text-sm font-medium">Мои заметки</label>
          <textarea
            {...register("notes")}
            className="flex flex-1 min-h-[100px] w-full rounded-lg border border-input bg-transparent px-3 py-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50 resize-none"
            placeholder="Какой тут хук?..."
          />
        </div>
      </div>
      <div className="flex justify-end pt-2">
        <Button type="submit" disabled={isSubmitting} className="w-full sm:w-auto">
          {isSubmitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          {isSubmitting ? loadingText : "Сохранить тренд"}
        </Button>
      </div>
    </form>
  );
}
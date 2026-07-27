'use client';

import React from 'react';
import { useForm } from 'react-hook-form';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { contentPlanApi, ContentPlanItemCreate } from '@/lib/api/content-plan';
import { getWorkspaceId } from '@/lib/workspace';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';

interface AddContentPlanFormProps {
  onSuccess: () => void;
  selectedDate?: Date | null;
}

export function AddContentPlanForm({ onSuccess, selectedDate }: AddContentPlanFormProps) {
  const queryClient = useQueryClient();
  
  const { register, handleSubmit, formState: { errors } } = useForm<ContentPlanItemCreate>({
    defaultValues: {
      workspace_id: getWorkspaceId(),
      platform: 'instagram',
      status: 'idea',
      planned_date: selectedDate ? selectedDate.toISOString().split('T')[0] : undefined,
    }
  });

  const mutation = useMutation({
    mutationFn: contentPlanApi.createItem,
    onSuccess: () => {
      // Инвалидируем кэш, чтобы календарь мгновенно обновился
      queryClient.invalidateQueries({ queryKey: ['contentPlan'] });
      onSuccess();
    },
  });

  const onSubmit = (data: ContentPlanItemCreate) => {
    mutation.mutate(data);
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-4 mt-6">
      <div>
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Название идеи / ролика</label>
        <Input 
          {...register('title', { required: true })} 
          placeholder="Например: 5 ошибок в маркетинге..." 
        />
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Платформа</label>
          <select 
            {...register('platform')} 
            className="flex h-10 w-full rounded-md border border-gray-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 px-3 py-2 text-sm ring-offset-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600"
          >
            <option value="instagram">Instagram</option>
            <option value="youtube">YouTube</option>
            <option value="telegram">Telegram</option>
            <option value="tiktok">TikTok</option>
          </select>
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Статус</label>
          <select 
            {...register('status')} 
            className="flex h-10 w-full rounded-md border border-gray-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 px-3 py-2 text-sm ring-offset-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600"
          >
            <option value="idea">Идея</option>
            <option value="selected">Отобрано</option>
            <option value="script_ready">Сценарий готов</option>
            <option value="recording">Съемка</option>
            <option value="editing">Монтаж</option>
            <option value="ready_to_publish">Готово к публ.</option>
            <option value="published">Опубликовано</option>
          </select>
        </div>
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Дата публикации</label>
        <Input type="date" {...register('planned_date')} />
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Заметки / Хук</label>
        <Textarea 
          {...register('notes')} 
          placeholder="Опишите кратко, о чем ролик..." 
          className="resize-none h-24" 
        />
      </div>

      <div className="pt-4">
        <Button 
          type="submit" 
          className="w-full bg-indigo-600 hover:bg-indigo-700 text-white"
          disabled={mutation.isPending}
        >
          {mutation.isPending ? 'Сохранение...' : 'Сохранить публикацию'}
        </Button>
      </div>
    </form>
  );
}
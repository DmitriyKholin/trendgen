'use client';

import React, { useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { 
  format, addMonths, subMonths, startOfMonth, endOfMonth, 
  startOfWeek, endOfWeek, isSameMonth, isSameDay, addDays, parseISO
} from 'date-fns';
import { ru } from 'date-fns/locale';
import { ChevronLeft, ChevronRight, Plus, Camera, Play, Send, Video, ExternalLink } from 'lucide-react';
import { contentPlanApi, ContentPlanStatus, ContentPlanItem } from '@/lib/api/content-plan';

// Импорт UI и формы
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { AddContentPlanForm } from '@/components/forms/add-content-plan-form';
import { getWorkspaceId } from '@/lib/workspace';
import { PublishActionSheet } from '@/components/publish/publish-action-sheet';

const statusColors: Record<ContentPlanStatus, string> = {
  idea: 'bg-gray-100 text-gray-700',
  selected: 'bg-blue-100 text-blue-700',
  script_ready: 'bg-yellow-100 text-yellow-800',
  recording: 'bg-orange-100 text-orange-800',
  editing: 'bg-purple-100 text-purple-800',
  ready_to_publish: 'bg-cyan-100 text-cyan-800',
  published: 'bg-green-100 text-green-800',
  analyzed: 'bg-emerald-100 text-emerald-800',
  scheduled: 'bg-indigo-100 text-indigo-800 ring-1 ring-indigo-300',
  publishing: 'bg-fuchsia-100 text-fuchsia-800 animate-pulse ring-1 ring-fuchsia-300',
  publish_failed: 'bg-red-100 text-red-800 ring-1 ring-red-300',
};

const PlatformIcon = ({ platform, className = "w-3 h-3" }: { platform: string, className?: string }) => {
  switch (platform.toLowerCase()) {
    case 'instagram': return <Camera className={className} />;
    case 'youtube': return <Play className={className} />;
    case 'telegram': return <Send className={className} />;
    default: return <Video className={className} />;
  }
};

export default function ContentPlanPage() {
  const WORKSPACE_ID = getWorkspaceId();
  const [currentDate, setCurrentDate] = useState(new Date());
  const [view, setView] = useState<'month' | 'week' | 'day'>('month');
  
  // Состояние модалки создания
  const [isAddSheetOpen, setIsAddSheetOpen] = useState(false);
  const [selectedDateForNew, setSelectedDateForNew] = useState<Date | null>(null);

  // Состояние модалки публикации
  const [selectedItemForPublish, setSelectedItemForPublish] = useState<ContentPlanItem | null>(null);

  const monthStart = startOfMonth(currentDate);
  const monthEnd = endOfMonth(monthStart);
  const startDate = startOfWeek(monthStart, { weekStartsOn: 1 });
  const endDate = endOfWeek(monthEnd, { weekStartsOn: 1 });

  const { data: items = [], isLoading } = useQuery({
    queryKey: ['contentPlan', WORKSPACE_ID, format(startDate, 'yyyy-MM-dd'), format(endDate, 'yyyy-MM-dd')],
    queryFn: () => contentPlanApi.getItems({
      workspace_id: WORKSPACE_ID,
      date_from: format(startDate, 'yyyy-MM-dd'),
      date_to: format(endDate, 'yyyy-MM-dd'),
    })
  });

  const nextMonth = () => setCurrentDate(addMonths(currentDate, 1));
  const prevMonth = () => setCurrentDate(subMonths(currentDate, 1));

  const days = useMemo(() => {
    const result = [];
    let day = startDate;
    while (day <= endDate) {
      result.push(day);
      day = addDays(day, 1);
    }
    return result;
  }, [startDate, endDate]);

  const handleOpenAddForm = (date?: Date) => {
    setSelectedDateForNew(date || new Date());
    setIsAddSheetOpen(true);
  };

  return (
    <div className="flex flex-col h-full p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-gray-900 dark:text-white tracking-tight">Контент-план</h1>
          <p className="text-gray-500 mt-1">Управление расписанием и публикациями</p>
        </div>
        <button 
          onClick={() => handleOpenAddForm()}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg flex items-center shadow-sm hover:bg-indigo-700 transition"
        >
          <Plus className="w-4 h-4 mr-2" />
          Добавить
        </button>
      </div>

      {/* Controls */}
      <div className="flex items-center justify-between bg-white dark:bg-zinc-900 p-4 rounded-xl shadow-sm border border-gray-100 dark:border-zinc-800">
        <div className="flex items-center space-x-4">
          <div className="flex items-center bg-gray-100 dark:bg-zinc-800 rounded-lg p-1">
            <button onClick={prevMonth} className="p-1 hover:bg-white dark:hover:bg-zinc-700 rounded-md transition"><ChevronLeft className="w-5 h-5" /></button>
            <span className="px-4 font-semibold w-40 text-center capitalize">
              {format(currentDate, 'LLLL yyyy', { locale: ru })}
            </span>
            <button onClick={nextMonth} className="p-1 hover:bg-white dark:hover:bg-zinc-700 rounded-md transition"><ChevronRight className="w-5 h-5" /></button>
          </div>
        </div>

        <div className="flex items-center bg-gray-100 dark:bg-zinc-800 rounded-lg p-1 space-x-1">
          {['month', 'week', 'day'].map((v) => (
            <button 
              key={v} 
              onClick={() => setView(v as any)}
              className={`px-4 py-1.5 rounded-md text-sm font-medium transition capitalize ${
                view === v ? 'bg-white dark:bg-zinc-700 shadow-sm text-indigo-600 dark:text-indigo-400' : 'text-gray-600 dark:text-gray-400 hover:text-gray-900'
              }`}
            >
              {v === 'month' ? 'Месяц' : v === 'week' ? 'Неделя' : 'День'}
            </button>
          ))}
        </div>
      </div>

      {/* Calendar Grid */}
      <div className="flex-1 bg-white dark:bg-zinc-900 border border-gray-200 dark:border-zinc-800 rounded-xl overflow-hidden shadow-sm flex flex-col">
        <div className="grid grid-cols-7 border-b border-gray-200 dark:border-zinc-800 bg-gray-50 dark:bg-zinc-900/50">
          {['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'].map(day => (
            <div key={day} className="py-3 text-center text-xs font-medium text-gray-500 uppercase tracking-wider">{day}</div>
          ))}
        </div>

        <div className="grid grid-cols-7 flex-1 auto-rows-fr">
          {days.map((day, idx) => {
            const dayItems = items.filter(item => item.planned_date && isSameDay(parseISO(item.planned_date), day));
            const isCurrentMonth = isSameMonth(day, monthStart);
            const isToday = isSameDay(day, new Date());

            return (
              <div 
                key={day.toString()} 
                onClick={() => handleOpenAddForm(day)}
                className={`min-h-[120px] p-2 border-b border-r border-gray-100 dark:border-zinc-800 relative transition-colors cursor-pointer hover:bg-gray-50 dark:hover:bg-zinc-800/50 group
                  ${!isCurrentMonth ? 'bg-gray-50/50 dark:bg-zinc-900/30 text-gray-400' : ''}
                  ${idx % 7 === 6 ? 'border-r-0' : ''}
                `}
              >
                <div className="flex justify-between items-start mb-2">
                  <span className={`text-sm font-medium w-7 h-7 flex items-center justify-center rounded-full ${isToday ? 'bg-indigo-600 text-white' : ''}`}>
                    {format(day, 'd')}
                  </span>
                  <Plus className="w-4 h-4 text-gray-400 opacity-0 group-hover:opacity-100 transition-opacity" />
                </div>
                
                {isLoading && isToday && <div className="animate-pulse w-full h-6 bg-gray-200 dark:bg-zinc-800 rounded-md mb-1"></div>}

                <div className="space-y-1.5 overflow-y-auto max-h-[80px] no-scrollbar">
                  {dayItems.map(item => (
                    <div 
                      key={item.id} 
                      onClick={(e) => {
                        e.stopPropagation();
                        // ОТКРЫВАЕМ ПАНЕЛЬ ПУБЛИКАЦИИ
                        setSelectedItemForPublish(item);
                      }}
                      className={`text-xs px-2 py-1.5 rounded-md flex flex-col gap-1 hover:opacity-80 transition-opacity ${statusColors[item.status] || 'bg-gray-100 text-gray-700'}`}
                      title={item.title}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold truncate pr-2">{item.title}</span>
                        <PlatformIcon platform={item.platform} className="w-3 h-3 shrink-0 opacity-70" />
                      </div>
                      {/* Если пост запланирован, выводим время */}
                      {item.scheduled_at && (
                        <div className="text-[10px] font-mono opacity-80 mt-0.5">
                          {format(parseISO(item.scheduled_at), 'HH:mm')}
                        </div>
                      )}
                      {/* Ф6.4: permalink опубликованного поста */}
                      {item.status === 'published' && item.published_url && (
                        <a
                          href={item.published_url}
                          target="_blank"
                          rel="noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center gap-0.5 text-[10px] font-medium underline mt-0.5 hover:opacity-70"
                        >
                          <ExternalLink className="w-2.5 h-2.5" /> открыть
                        </a>
                      )}
                      {/* Ф6.4: причина ошибки публикации */}
                      {item.status === 'publish_failed' && item.publish_error && (
                        <div
                          className="text-[10px] mt-0.5 truncate"
                          title={item.publish_error}
                        >
                          ⚠ {item.publish_error}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Side Panel for Adding Content */}
      <Sheet open={isAddSheetOpen} onOpenChange={setIsAddSheetOpen}>
        <SheetContent className="sm:max-w-md w-full">
          <SheetHeader>
            <SheetTitle>Новая публикация</SheetTitle>
          </SheetHeader>
          <AddContentPlanForm 
            onSuccess={() => setIsAddSheetOpen(false)} 
            selectedDate={selectedDateForNew}
          />
        </SheetContent>
      </Sheet>

      {/* Side Panel for Scheduling/Publishing */}
      <PublishActionSheet 
        item={selectedItemForPublish}
        isOpen={!!selectedItemForPublish}
        onClose={() => setSelectedItemForPublish(null)}
      />
    </div>
  );
}

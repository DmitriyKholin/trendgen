import axios from 'axios';

export type ContentPlanStatus = 
  | "idea" | "selected" | "script_ready" | "recording" 
  | "editing" | "ready_to_publish" | "published" | "analyzed";

export interface ContentPlanItem {
  id: number;
  workspace_id: number;
  generated_script_id?: number | null;
  title: string;
  platform: string;
  planned_date?: string | null;
  status: ContentPlanStatus;
  responsible_user_id?: number | null;
  notes?: string | null;
  published_url?: string | null;
  published_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface FetchPlanParams {
  workspace_id: number;
  date_from?: string; 
  date_to?: string;   
  status?: ContentPlanStatus;
  platform?: string;
}

export interface ContentPlanItemCreate {
  workspace_id: number;
  title: string;
  platform: string;
  planned_date?: string;
  status: ContentPlanStatus;
  notes?: string;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export const contentPlanApi = {
  async getItems(params: FetchPlanParams): Promise<ContentPlanItem[]> {
    const { data } = await axios.get(`${API_URL}/content-plan`, { params });
    return data.items;
  },

  async createItem(payload: ContentPlanItemCreate): Promise<ContentPlanItem> {
    const { data } = await axios.post(`${API_URL}/content-plan`, payload);
    return data;
  }
};
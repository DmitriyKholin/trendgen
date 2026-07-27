import axios from 'axios';

// Типы данных
export interface Brand {
  id: number;
  workspace_id: number;
  name: string;
  description?: string | null;
  industry?: string | null;
  tone_of_voice?: string | null;
  created_at: string;
  updated_at: string;
}

export interface BrandCreate {
  workspace_id: number;
  name: string;
  description?: string;
  industry?: string;
  tone_of_voice?: string;
}

export interface BrandUpdate {
  name?: string;
  description?: string;
  industry?: string;
  tone_of_voice?: string;
}

// Базовый URL
const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

// API-клиент для брендов
export const brandsApi = {
  // Получить список всех брендов
  async getBrands(workspace_id?: number): Promise<Brand[]> {
    const params = workspace_id ? { workspace_id } : {};
    const { data } = await axios.get(`${API_URL}/brands`, { params });
    // Если бэкенд возвращает список внутри поля items, используем data.items, иначе просто data
    return data.items || data;
  },

  // Получить один бренд по ID
  async getBrand(brand_id: number): Promise<Brand> {
    const { data } = await axios.get(`${API_URL}/brands/${brand_id}`);
    return data;
  },

  // Создать новый бренд
  async createBrand(payload: BrandCreate): Promise<Brand> {
    const { data } = await axios.post(`${API_URL}/brands`, payload);
    return data;
  },

  // Обновить существующий бренд
  async updateBrand(brand_id: number, payload: BrandUpdate): Promise<Brand> {
    const { data } = await axios.patch(`${API_URL}/brands/${brand_id}`, payload);
    return data;
  },

  // Удалить бренд
  async deleteBrand(brand_id: number): Promise<void> {
    await axios.delete(`${API_URL}/brands/${brand_id}`);
  }
};

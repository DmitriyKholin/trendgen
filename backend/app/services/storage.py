import os
import aiofiles
import shutil
from abc import ABC, abstractmethod
from fastapi import UploadFile
from pathlib import Path
import uuid

class StorageBackend(ABC):
    """
    Абстрактный класс (интерфейс) для всех хранилищ.
    Все будущие хранилища (S3, R2) должны реализовывать эти методы.
    """
    
    @abstractmethod
    async def upload(self, file: UploadFile, directory: str = "general") -> str:
        """Загружает файл и возвращает относительный путь для сохранения в БД"""
        pass

    @abstractmethod
    async def upload_local_file(self, local_path: str, directory: str = "general") -> str:
        """Загружает файл с локального диска и возвращает путь для БД"""
        pass

    @abstractmethod
    async def download(self, file_path: str, destination_path: str) -> bool:
        """Скачивает файл из хранилища (актуально для S3) на локальный диск воркера"""
        pass

    @abstractmethod
    async def delete(self, file_path: str) -> bool:
        """Удаляет файл по его пути/ключу"""
        pass

    @abstractmethod
    async def get_url(self, file_path: str) -> str:
        """Возвращает публичный URL для скачивания/просмотра файла"""
        pass

class LocalStorageBackend(StorageBackend):
    """
    Локальное хранилище (для старта разработки).
    """
    def __init__(self, base_dir: str = "uploads"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _generate_unique_filename(self, original_filename: str) -> str:
        ext = original_filename.split('.')[-1] if '.' in original_filename else 'bin'
        unique_name = f"{uuid.uuid4().hex}.{ext}"
        return unique_name

    async def upload(self, file: UploadFile, directory: str = "general") -> str:
        target_dir = self.base_dir / directory
        target_dir.mkdir(parents=True, exist_ok=True)

        safe_filename = self._generate_unique_filename(file.filename or "file")
        file_path = target_dir / safe_filename

        async with aiofiles.open(file_path, 'wb') as out_file:
            while content := await file.read(1024 * 1024):
                await out_file.write(content)

        return f"{directory}/{safe_filename}"

    async def upload_local_file(self, local_path: str, directory: str = "general") -> str:
        target_dir = self.base_dir / directory
        target_dir.mkdir(parents=True, exist_ok=True)

        original_filename = Path(local_path).name
        safe_filename = self._generate_unique_filename(original_filename)
        file_path = target_dir / safe_filename

        # Копируем скачанный файл в локальное хранилище
        shutil.copy2(local_path, file_path)

        return f"{directory}/{safe_filename}"

    async def download(self, file_path: str, destination_path: str) -> bool:
        full_source_path = self.base_dir / file_path
        if full_source_path.exists():
            shutil.copy2(full_source_path, destination_path)
            return True
        return False

    async def delete(self, file_path: str) -> bool:
        full_path = self.base_dir / file_path
        if full_path.exists():
            os.remove(full_path)
            return True
        return False

    async def get_url(self, file_path: str) -> str:
        return f"/files/{file_path}"

    def get_public_url(self, file_path: str) -> str:
        """Ф3.1: абсолютный HTTPS-URL медиа для ВНЕШНИХ потребителей (IG Graph API).

        file_path — относительный storage_path, напр. 'renders/1/xxx.mp4'.
        Отдаётся через nginx location /media/ (alias на uploads/, read-only, только renders/).
        База берётся из PUBLIC_MEDIA_BASE_URL, иначе PUBLIC_BASE_URL + '/media'.
        """
        base = os.getenv("PUBLIC_MEDIA_BASE_URL")
        if not base:
            root = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
            base = f"{root}/media"
        return f"{base.rstrip('/')}/{file_path.lstrip('/')}"

storage_service: StorageBackend = LocalStorageBackend(base_dir="uploads")

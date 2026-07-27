import asyncio
import os
import uuid
from pathlib import Path

class MediaProcessorService:
    """
    Сервис для обработки медиафайлов (конвертация, извлечение аудио и т.д.)
    с использованием системного ffmpeg.
    """
    
    async def extract_audio(self, video_path: str, output_dir: str = "uploads/temp") -> str:
        """
        Извлекает аудио из видеофайла и сохраняет в формате .mp3.
        Возвращает путь к сгенерированному аудиофайлу.
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Файл не найден: {video_path}")
            
        # Создаем временную папку, если ее нет
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        
        # Генерируем уникальное имя для аудиофайла
        audio_filename = f"{uuid.uuid4().hex}.mp3"
        audio_path = os.path.join(output_dir, audio_filename)
        
        # Команда ffmpeg:
        # -i video_path : входной файл
        # -vn : отключить обработку видео (video no)
        # -acodec libmp3lame : использовать кодек mp3
        # -q:a 2 : качество аудио (VBR, примерно 190 kbps)
        # -y : перезаписать файл, если существует
        cmd = [
            "ffmpeg",
            "-i", video_path,
            "-vn",
            "-acodec", "libmp3lame",
            "-q:a", "2",
            "-y",
            audio_path
        ]
        
        # Запускаем процесс асинхронно
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        # Ждем завершения
        stdout, stderr = await process.communicate()
        
        if process.returncode != 0:
            error_msg = stderr.decode()
            raise RuntimeError(f"Ошибка ffmpeg при извлечении аудио: {error_msg}")
            
        return audio_path

media_processor = MediaProcessorService()

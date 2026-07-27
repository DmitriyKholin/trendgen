import asyncio
from faster_whisper import WhisperModel

class TranscriptionService:
    def __init__(self, model_size="small", compute_type="int8"):
        self.model_size = model_size
        self.compute_type = compute_type
        self._model = None

    @property
    def model(self) -> WhisperModel:
        if self._model is None:
            print(f"⏳ Загрузка модели Whisper ({self.model_size}, {self.compute_type})...")
            self._model = WhisperModel(self.model_size, device="auto", compute_type=self.compute_type)
            print("✅ Модель Whisper загружена!")
        return self._model

    def _transcribe_sync(self, audio_path: str) -> dict:
        # Автоопределение языка, НО строгий запрет на галлюцинации от музыки
        segments, info = self.model.transcribe(
            audio_path, 
            beam_size=5,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
            condition_on_previous_text=False,
            no_speech_threshold=0.62,
        )
        
        segments_data = []
        full_text = []
        
        for s in segments:
            segments_data.append({
                "start": round(s.start, 2),
                "end": round(s.end, 2),
                "text": s.text.strip()
            })
            full_text.append(s.text.strip())
            
        return {
            "language": info.language,
            "duration_seconds": round(info.duration, 2),
            "text": " ".join(full_text),
            "segments": segments_data
        }

    async def transcribe(self, audio_path: str) -> dict:
        return await asyncio.to_thread(self._transcribe_sync, audio_path)

transcription_service = TranscriptionService()

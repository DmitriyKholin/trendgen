import sys
sys.path.append('/opt/trendgen/backend')
from app.db.session import SessionLocal
from app.models.trend_item import TrendItem

db = SessionLocal()
trend = db.query(TrendItem).filter(TrendItem.id == 13).first()
if trend:
    print("="*40)
    print(f"Данные из Базы Данных для тренда #13:")
    print(f"URL: {trend.url}")
    print(f"Просмотры: {trend.views}")
    print(f"Лайки: {trend.likes}")
    print(f"Комменты: {trend.comments}")
    print("="*40)
else:
    print("Тренд не найден в БД")

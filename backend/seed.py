import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import async_session_maker
from app.models.user import User
from app.models.workspace import Organization, Workspace, WorkspaceMember, RoleEnum
from app.core.security import get_password_hash

async def seed_db():
    async with async_session_maker() as db:
        # 1. Проверяем, есть ли уже такой юзер, чтобы не плодить дубли
        result = await db.execute(select(User).where(User.email == "admin@trendgen.app"))
        user = result.scalars().first()
        
        if user:
            print("База уже инициализирована!")
            return

        # 2. Создаем пользователя
        print("Создаем пользователя...")
        user = User(
            email="admin@trendgen.app", 
            hashed_password=get_password_hash("admin123"),
            is_active=True
        )
        db.add(user)
        await db.flush() # flush отправляет в БД, но не коммитит, чтобы получить ID

        # 3. Создаем организацию
        print("Создаем организацию...")
        org = Organization(name="Trendgen Pro")
        db.add(org)
        await db.flush()

        # 4. Создаем воркспейс
        print("Создаем воркспейс...")
        workspace = Workspace(name="Main Workspace", organization_id=org.id)
        db.add(workspace)
        await db.flush()

        # 5. Связываем пользователя и воркспейс (даем права owner)
        print("Назначаем права...")
        member = WorkspaceMember(
            user_id=user.id, 
            workspace_id=workspace.id, 
            role=RoleEnum.owner
        )
        db.add(member)
        
        # Сохраняем всё разом
        await db.commit()
        
        print("\n=== УСПЕХ! ===")
        print(f"Email: admin@trendgen.app")
        print(f"Password: admin123")
        print(f"Workspace ID: {workspace.id}")
        print("================\n")

if __name__ == "__main__":
    asyncio.run(seed_db())
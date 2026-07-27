from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.user import User
from app.models.workspace import Organization, Workspace, WorkspaceMember, RoleEnum
from app.schemas.user import UserCreate
from app.core.security import get_password_hash


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalars().first()


async def create_user(db: AsyncSession, user: UserCreate) -> User:
    """
    Создаёт пользователя и его личное пространство одной транзакцией:
    Organization -> Workspace -> WorkspaceMember(owner).
    Если что-то падает — не остаётся 'битого' юзера без workspace.
    """
    hashed_password = get_password_hash(user.password)

    # 1. Пользователь
    db_user = User(email=user.email, hashed_password=hashed_password)
    db.add(db_user)
    await db.flush()  # получаем db_user.id без коммита

    # 2. Личная организация
    org = Organization(name=f"{user.email} org")
    db.add(org)
    await db.flush()  # получаем org.id

    # 3. Личный workspace
    ws = Workspace(name="Личное пространство", organization_id=org.id)
    db.add(ws)
    await db.flush()  # получаем ws.id

    # 4. Владелец workspace
    member = WorkspaceMember(
        workspace_id=ws.id,
        user_id=db_user.id,
        role=RoleEnum.owner,
    )
    db.add(member)

    # 5. Коммитим всё разом
    await db.commit()
    await db.refresh(db_user)
    # прикрепляем id только что созданного workspace для ответа регистрации
    db_user.workspace_id = ws.id
    return db_user

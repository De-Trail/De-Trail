import asyncio
from sqlalchemy import select, delete
from app.core.database import AsyncSessionLocal
from app.models.models import User, Route, RoutePoi

TARGET_EMAIL = "user3@gmail.com"

MODE = "all"


async def clean_routes():
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.email == TARGET_EMAIL))
        user = result.scalar_one_or_none()

        if not user:
            print(f"[ERROR] User with email '{TARGET_EMAIL}' not found.")
            return

        print(f"[INFO] Found target user: {user.email}")

        query = select(Route.id).where(Route.user_id == user.id)

        if MODE == "planned":
            query = query.where(Route.path == None)
        elif MODE == "completed":
            query = query.where(Route.path != None)
        elif MODE == "all":
            pass
        else:
            print(
                f"[ERROR] Invalid MODE: '{MODE}'. Please use 'planned', 'completed', or 'all'."
            )
            return

        result = await db.execute(query)
        route_ids = result.scalars().all()

        if not route_ids:
            print(f"[INFO] No '{MODE}' routes found for this user. Nothing to delete.")
            return

        print(
            f"[INFO] Found {len(route_ids)} route(s) matching mode '{MODE}'. Starting deletion..."
        )

        await db.execute(delete(RoutePoi).where(RoutePoi.route_id.in_(route_ids)))

        await db.execute(delete(Route).where(Route.id.in_(route_ids)))

        await db.commit()

        print(
            f"[SUCCESS] Successfully deleted {len(route_ids)} route(s) and their associated POIs!"
        )


if __name__ == "__main__":
    asyncio.run(clean_routes())

import asyncio
import json
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.db import AsyncSessionLocal, init_db
from app.models import Dish, Restaurant

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


async def seed() -> None:
    await init_db()

    restaurants_data = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes_data = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))

    async with AsyncSessionLocal() as session:
        for r in restaurants_data:
            await session.merge(
                Restaurant(
                    id=r["id"],
                    name=r["name"],
                    city=r["city"],
                    cuisine=r["cuisine"],
                    description=r["description"],
                    lat=r["lat"],
                    lng=r["lng"],
                    rating=r["rating"],
                    open_hours=r["open_hours"],
                    is_open=r["is_open"],
                    price_band=r["price_band"],
                )
            )

        for d in dishes_data:
            await session.merge(
                Dish(
                    id=d["id"],
                    restaurant_id=d["restaurant_id"],
                    name=d["name"],
                    veg_type=d["veg_type"],
                    jain_friendly=d["jain_friendly"],
                    spice_level=d["spice_level"],
                    allergens=[a.strip().lower() for a in d.get("allergens", [])],
                    price=d["price"],
                    prep_minutes=d["prep_minutes"],
                    rating=d["rating"],
                )
            )

        await session.commit()

    print(f"Seeded {len(restaurants_data)} restaurants and {len(dishes_data)} dishes.")


if __name__ == "__main__":
    asyncio.run(seed())

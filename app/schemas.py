"""Схеми Pydantic: перевірка даних, що надходять від браузера.

Обмеження тут повторюють CHECK-обмеження з db/schema.sql, щоб користувач отримав
зрозуміле повідомлення ще до звернення до бази.
"""

from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def age(birth_date: date, today: date | None = None) -> int:
    """Повних років на сьогодні."""
    today = today or date.today()
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


class Form(BaseModel):
    # Пробіли на початку й у кінці рядків прибираються; зайві поля заборонені.
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ProfileFields(Form):
    name: str = Field(min_length=2, max_length=60)
    birth_date: date
    district_id: int | None = None

    @field_validator("birth_date")
    @classmethod
    def check_age(cls, value: date) -> date:
        if not 16 <= age(value) <= 100:
            raise ValueError("Вік має бути від 16 до 100 років")
        return value


class RegisterIn(ProfileFields):
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=128)
    # FR-01: під час реєстрації район обов'язковий. У БД стовпець nullable, бо район можна
    # видалити (ON DELETE SET NULL), а в профілі його можна не вказувати.
    district_id: int
    # Потрібен, лише якщо на сервері задано LINKUP_INVITE_CODE (демонстраційна версія).
    invite_code: str = Field(default="", max_length=100)


class LoginIn(Form):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class ProfileIn(ProfileFields):
    bio: str = Field(default="", max_length=500)
    interest_ids: list[int] = Field(default=[], max_length=20)


class PasswordIn(Form):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ActivityIn(Form):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=2000)
    category_id: int
    district_id: int
    location: str = Field(min_length=2, max_length=200)
    latitude: float | None = Field(default=None, ge=49.70, le=49.95)
    longitude: float | None = Field(default=None, ge=23.85, le=24.20)
    starts_at: datetime
    max_participants: int = Field(ge=2, le=50)

    @field_validator("starts_at")
    @classmethod
    def check_future(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Вкажи часовий пояс")
        if value <= datetime.now(timezone.utc):
            raise ValueError("Час має бути в майбутньому")
        return value


class JoinIn(Form):
    message: str = Field(default="", max_length=300)


class DecisionIn(Form):
    status: Literal["accepted", "rejected"]


class FriendIn(Form):
    user_id: int


class MessageIn(Form):
    body: str = Field(min_length=1, max_length=2000)


class ReadUpToIn(Form):
    # id останнього вхідного повідомлення, яке користувач справді побачив на екрані.
    up_to_id: int = Field(ge=1)


class CatalogIn(Form):
    name: str = Field(min_length=2, max_length=60)


class BlockIn(Form):
    is_blocked: bool

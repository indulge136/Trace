from fastapi import APIRouter

from . import accounts, library, meal_plans, messaging, relationships
from .models import (
    ContactRequest,
    Conversation,
    FriendRequest,
    Group,
    GroupMember,
    Message,
    Report,
)

router = APIRouter(tags=["账号与互动"])
for module in (accounts, relationships, messaging, meal_plans, library):
    router.include_router(module.router)

__all__ = [
    "router",
    "ContactRequest",
    "Conversation",
    "FriendRequest",
    "Group",
    "GroupMember",
    "Message",
    "Report",
]

"""Shared SQL policies for profile and activity reads."""
from sqlalchemy import and_, or_, select

from .models import Activity, JoinRequest, user_profiles
from .participation import active_participation
from .social_schema import activity_invitations, blocked_users, friendships


def without_block(viewer_id, other_id):
    blocks = blocked_users.c
    outgoing = select(1).where(blocks.blocker_id == viewer_id, blocks.blocked_id == other_id)
    incoming = select(1).where(blocks.blocked_id == viewer_id, blocks.blocker_id == other_id)
    return and_(~outgoing.exists(), ~incoming.exists())


def visible_profile_ids(viewer_id: int):
    profile = user_profiles.c
    return select(profile.user_id).where(
        profile.onboarding_completed.is_(True), without_block(viewer_id, profile.user_id),
    )


def direct_contact_allowed(viewer_id: int, other_id: int):
    low_id, high_id = sorted((viewer_id, other_id))
    friendship = friendships.c
    accepted = select(1).where(
        friendship.low_id == low_id, friendship.high_id == high_id, friendship.status == "accepted",
    ).exists()
    return and_(accepted, without_block(viewer_id, other_id))


def activity_participant(viewer_id: int):
    return select(1).where(
        JoinRequest.activity_id == Activity.id, JoinRequest.user_id == viewer_id,
        active_participation(),
    ).correlate(Activity).exists()


def visible_activity(viewer_id: int | None):
    if viewer_id is None:
        return and_(Activity.visibility == "public", Activity.moderation_hidden.is_(False))
    invite = activity_invitations.c
    invited = select(1).where(
        invite.activity_id == Activity.id, invite.invitee_id == viewer_id, invite.revoked_at.is_(None),
    ).exists()
    return and_(
        Activity.moderation_hidden.is_(False),
        without_block(viewer_id, Activity.host_id),
        or_(Activity.visibility == "public", Activity.host_id == viewer_id,
            activity_participant(viewer_id), invited),
    )


def group_chat_allowed(viewer_id: int):
    return or_(Activity.host_id == viewer_id, activity_participant(viewer_id))


def exact_location_allowed(viewer_id: int):
    return and_(
        Activity.moderation_hidden.is_(False),
        without_block(viewer_id, Activity.host_id),
        group_chat_allowed(viewer_id),
    )

from sqlalchemy import select, case

from fastapi import HTTPException

from database import SessionLocal

from models import ChatSession, ChatMessage


def load_conversation(user_id, session_id=None):

    with SessionLocal() as db:

        if session_id:

            session = db.scalar(
                select(ChatSession).where(
                    ChatSession.id == session_id,
                    ChatSession.user_id == user_id
                )
            )

            if session is None:

                raise HTTPException(
                    status_code=404,
                    detail="Chat session not found"
                )

        else:

            session = ChatSession(
                user_id=user_id,
                title="New conversation",
                state={}
            )

            db.add(session)
            db.commit()
            db.refresh(session)

        records = db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.session_id == session.id
            )
            .order_by(
                ChatMessage.created_at.desc(),
                case((ChatMessage.role == "assistant", 0), else_=1)
            )
            .limit(20)
        ).all()

        history = [
            {
                "role": item.role,
                "content": item.content
            }
            for item in reversed(records)
        ]

        return {
            "session_id": session.id,
            "state": dict(session.state or {}),
            "history": history
        }


def save_conversation(
    user_id,
    session_id,
    user_message,
    assistant_message,
    state,
    tool_calls
):

    with SessionLocal.begin() as db:

        session = db.scalar(
            select(ChatSession)
            .where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id
            )
            .with_for_update()
        )

        if session is None:

            raise HTTPException(
                status_code=404,
                detail="Chat session not found"
            )

        session.state = state

        if session.title == "New conversation":

            session.title = user_message[:70]

        db.add(
            ChatMessage(
                session_id=session_id,
                role="user",
                content=user_message,
                tool_calls=[]
            )
        )

        db.add(
            ChatMessage(
                session_id=session_id,
                role="assistant",
                content=assistant_message,
                tool_calls=tool_calls
            )
        )


def consume_pending_confirmation(
    user_id,
    session_id,
    confirmation_id
):

    with SessionLocal.begin() as db:

        session = db.scalar(
            select(ChatSession)
            .where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id
            )
            .with_for_update()
        )

        if session is None:

            return False

        state = dict(session.state or {})

        pending = state.get(
            "pending_confirmation"
        )

        if pending != confirmation_id:

            return False

        state.pop(
            "pending_confirmation",
            None
        )

        session.state = state

        return True
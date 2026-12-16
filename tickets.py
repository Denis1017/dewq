from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from .db import connection, utc_now
from .models import CommentCreate, Status, StatusUpdate, TicketCreate, TicketUpdate
from .security import Session, changing_session, current_session, require_role

router = APIRouter(prefix="/api/tickets")
TicketId = Annotated[int, Path(gt=0, le=9223372036854775807)]
TICKET_SELECT = (
    "SELECT t.id, t.owner_id, u.display_name AS owner_name, t.title, t.description, "
    "t.status, t.created_at, t.updated_at FROM tickets t JOIN users u ON u.id = t.owner_id"
)
COMMENT_SELECT = (
    "SELECT c.id, c.ticket_id, c.author_id, u.display_name AS author_name, c.body, c.created_at "
    "FROM comments c JOIN users u ON u.id = c.author_id"
)


def load_ticket(db, ticket_id):
    row = db.execute(TICKET_SELECT + " WHERE t.id = ?", (ticket_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Ticket not found")
    return dict(row)


def accessible_ticket(db, ticket_id, user):
    ticket = load_ticket(db, ticket_id)
    if user["role"] != "support" and ticket["owner_id"] != user["id"]:
        raise HTTPException(404, "Ticket not found")
    return ticket


@router.get("")
def list_tickets(q: str = Query(default="", max_length=512), status: Status | None = Query(default=None),
                 session: Session = Depends(current_session)):
    clauses = []
    params = []
    if session.user["role"] != "support":
        clauses.append("t.owner_id = ?")
        params.append(session.user["id"])
    if status is not None:
        clauses.append("t.status = ?")
        params.append(status)
    if q:
        clauses.append("(instr(t.title, ?) > 0 OR instr(t.description, ?) > 0)")
        params.extend((q, q))
    sql = TICKET_SELECT
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY t.created_at DESC, t.id DESC"
    with connection() as db:
        return [dict(row) for row in db.execute(sql, params).fetchall()]


@router.post("", status_code=201)
def create_ticket(payload: TicketCreate, session: Session = Depends(changing_session)):
    require_role(session.user, "requester")
    now = utc_now()
    with connection() as db:
        result = db.execute(
            "INSERT INTO tickets(owner_id,title,description,status,created_at,updated_at) VALUES (?,?,?,?,?,?)",
            (session.user["id"], payload.title, payload.description, "open", now, now),
        )
        return load_ticket(db, result.lastrowid)


@router.get("/{ticket_id}")
def get_ticket(ticket_id: TicketId, session: Session = Depends(current_session)):
    with connection() as db:
        ticket = accessible_ticket(db, ticket_id, session.user)
        ticket["comments"] = [dict(row) for row in db.execute(
            COMMENT_SELECT + " WHERE c.ticket_id = ? ORDER BY c.created_at, c.id", (ticket_id,)
        ).fetchall()]
        return ticket


@router.patch("/{ticket_id}")
def update_ticket(ticket_id: TicketId, payload: TicketUpdate, session: Session = Depends(changing_session)):
    require_role(session.user, "requester")
    with connection() as db:
        accessible_ticket(db, ticket_id, session.user)
        changes = payload.model_dump(exclude_unset=True)
        changes["updated_at"] = utc_now()
        assignments = ", ".join(f"{key} = ?" for key in changes)
        db.execute(f"UPDATE tickets SET {assignments} WHERE id = ?", (*changes.values(), ticket_id))
        return load_ticket(db, ticket_id)


@router.post("/{ticket_id}/comments", status_code=201)
def create_comment(ticket_id: TicketId, payload: CommentCreate, session: Session = Depends(changing_session)):
    with connection() as db:
        accessible_ticket(db, ticket_id, session.user)
        now = utc_now()
        result = db.execute("INSERT INTO comments(ticket_id,author_id,body,created_at) VALUES (?,?,?,?)",
                            (ticket_id, session.user["id"], payload.body, now))
        db.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (now, ticket_id))
        return dict(db.execute(COMMENT_SELECT + " WHERE c.id = ?", (result.lastrowid,)).fetchone())


@router.patch("/{ticket_id}/status")
def update_status(ticket_id: TicketId, payload: StatusUpdate, session: Session = Depends(changing_session)):
    require_role(session.user, "support")
    with connection() as db:
        accessible_ticket(db, ticket_id, session.user)
        db.execute("UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                   (payload.status, utc_now(), ticket_id))
        return load_ticket(db, ticket_id)

"""REST addresses for signing in and for the signed-in devices (ACCESS.md §Session).

`request.state` is filled by server/api/guard.py: the session, and the origin and the cookie of the
address in the browser.
"""

from datetime import datetime

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from server.errors import ApiError
from server.services.devices import device_name
from server.services.sessions import Sessions
from server.services.sign_in import SignIn, TooManyAttempts, WrongPassword
from server.tiro.queue import Connection, ConnectionState


class LoginRequest(BaseModel):
    password: str = Field(max_length=1000)


class SessionResponse(BaseModel):
    valid: bool
    tiro: ConnectionState


class DeviceResponse(BaseModel):
    id: int
    device_name: str
    created_at: datetime
    last_used_at: datetime
    current: bool


def session_router(sign_in: SignIn, sessions: Sessions, connection: Connection) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/login", status_code=204)
    def login(body: LoginRequest, request: Request, response: Response) -> None:
        address = request.client.host if request.client else "unknown"
        try:
            sign_in.check(address, body.password)
        except TooManyAttempts as error:
            raise ApiError(429, "too_many_attempts", retry_after=error.retry_after) from None
        except WrongPassword:
            raise ApiError(401, "wrong_password") from None
        name = device_name(request.headers.get("user-agent", ""))
        token = sessions.create(name, request.state.origin)
        request.state.cookie.set(response, token)

    @router.post("/logout", status_code=204)
    def logout(request: Request, response: Response) -> None:
        sessions.end(request.state.session_id)
        request.state.cookie.clear(response)

    @router.post("/logout-all", status_code=204)
    def logout_all(request: Request, response: Response) -> None:
        sessions.end_all()
        request.state.cookie.clear(response)

    @router.get("/session")
    def current_session() -> SessionResponse:
        return SessionResponse(valid=True, tiro=connection.state)

    @router.get("/sessions")
    def list_sessions(request: Request) -> list[DeviceResponse]:
        current = request.state.session_id
        return [
            DeviceResponse(
                id=device.id,
                device_name=device.device_name,
                created_at=device.created_at,
                last_used_at=device.last_used_at,
                current=device.id == current,
            )
            for device in sessions.list()
        ]

    @router.delete("/sessions/{session_id}", status_code=204)
    def end_session(session_id: int, request: Request, response: Response) -> None:
        if not sessions.end(session_id):
            raise ApiError(404, "not_found")
        if session_id == request.state.session_id:
            request.state.cookie.clear(response)

    return router

"""The MCP endpoint: registers the read tools and owns the request boundary.

Thin on purpose. Everything that decides *what* the tools return lives in
`tools.py` and `queries.py`, which have no MCP dependency; this module is the
layer that turns them into protocol handlers and enforces what has to be true
at the edge.

**The SDK owns the protocol pedantry**, which is the main reason it is used
rather than a hand-rolled JSON-RPC dispatcher: POST-only with 405s on GET and
DELETE, sessionless under revision 2026-07-28 (no `Mcp-Session-Id` is minted or
honoured), the `MCP-Protocol-Version` / `Mcp-Method` / `Mcp-Name` header
mirroring and its `-32020` HeaderMismatch, `=?base64?...?=` decoding, `404` +
`-32601` for unknown methods, `UnsupportedProtocolVersionError`, and JSON-Schema
generation from type hints. Hand-writing that is ~400 lines and a spec re-read
every revision.

**The SDK's auth middleware runs before dispatch**, so an unauthenticated
request is refused at the door: nothing is parsed and no tool body executes.
"""

from __future__ import annotations

import inspect
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

import anyio
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError as SDKToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import AnyHttpUrl
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route

from app.database import SessionLocal
from mcp_server import oauth
from mcp_server import tools as T
from mcp_server.authz import may_write
from mcp_server.config import MCPConfig
from mcp_server.ratelimit import mcp_writes

logger = logging.getLogger("askesis.mcp")


# ── The identity boundary ────────────────────────────────────────────────────


def _current_user_id() -> int:
    """The account this request is acting for. The ONLY source of identity.

    No tool takes a `user_id` argument, so there is nowhere else a caller could
    influence which rows it sees. Coerced to `int` here rather than trusted:
    a JWT `sub` is conventionally a string, and `owned()`'s type guard is meant
    to be a backstop, not the thing that catches it every time.
    """
    token = get_access_token()
    if token is None:
        # Unreachable while the SDK's auth middleware is installed; treated as
        # a failure rather than a default, because "no identity" must never
        # resolve to "some identity".
        raise PermissionError("No authenticated subject on this request.")
    try:
        return int(token.subject)
    except (TypeError, ValueError) as exc:
        raise PermissionError(f"Malformed subject: {token.subject!r}") from exc


# ── The request boundary ─────────────────────────────────────────────────────


def _grant_id() -> str:
    """The grant this request's token was minted from, for rate-limit keying.

    Falls back to the subject: a token that somehow reached a tool without a
    `gid` is still attributable to an account, and one bucket per account is a
    better failure than one bucket for everybody.
    """
    token = get_access_token()
    claims = getattr(token, "claims", None) or {}
    return str(claims.get("gid") or getattr(token, "subject", "unknown"))


def _register(
    mcp: MCPServer,
    fn: Callable[..., dict[str, Any]],
    description: str,
    *,
    writes: bool = False,
    write_scope: str = "",
) -> None:
    """Expose one `tools.py` function as an MCP tool.

    Owns three things the tool functions deliberately do not:

    1. **Identity.** Resolved here and passed in; never an argument.
    2. **The session.** One per call, always closed. These are sync SQLAlchemy
       calls, so they run in a worker thread — on the event loop a slow query
       would stall every other in-flight MCP request.
    3. **Error containment.** Only `ToolError` text crosses the wire. Anything
       else is logged in full and reported generically, because SQLAlchemy's
       exception messages embed the failing SELECT *and* its bound parameters:
       one out-of-range id is enough to hand a caller a table's entire column
       list. That is a schema disclosure to whoever holds a token.
    """

    async def handler(**kwargs: Any) -> dict[str, Any]:
        user_id = _current_user_id()

        if writes:
            # The scope gate. `required_scopes` on the server cannot express
            # this: the SDK reads that list as "must carry ALL of these", so
            # naming the write scope there would lock read-only tokens out of
            # the read tools. There is no per-tool hook, so the check lives here.
            token = get_access_token()
            # The decision itself lives in authz.py so it can be imported and
            # tested without the MCP SDK, which CI never installs.
            if not may_write(getattr(token, "scopes", None), write_scope):
                raise SDKToolError(
                    "This connection is read-only. Reconnect the Askesis "
                    "connector in your settings and allow it to make changes."
                )
            allowed, retry_after = mcp_writes.check(_grant_id())
            if not allowed:
                raise SDKToolError(
                    f"Too many changes at once. Try again in {retry_after} seconds."
                )

        def run() -> dict[str, Any]:
            db = SessionLocal()
            try:
                result = fn(db, user_id, **kwargs)
                # Commit here rather than in each tool, and inside the worker
                # thread. SessionLocal is autocommit=False, so a tool that
                # forgot would lose its write SILENTLY when close() returns the
                # connection to the pool -- no error, no log. And the outer
                # `except` blocks below run after this function's `finally`, so
                # a rollback attempted there would be on an already-closed
                # session.
                if writes:
                    db.commit()
                return result
            except BaseException:
                if writes:
                    db.rollback()
                raise
            finally:
                db.close()

        try:
            result = await anyio.to_thread.run_sync(lambda: run())
        except T.ToolError as exc:
            # A caller error whose text is written to be read by a model
            # ("Range is 365 days; the maximum is 180"). The SDK's ToolError is
            # the one exception type whose message it forwards; everything else
            # it deliberately replaces with a generic string. So the boundary
            # between "tell the model" and "withhold" is this raise.
            raise SDKToolError(str(exc)) from None
        except PermissionError:
            raise
        except Exception:
            # Logged in full here for the audit trail, then re-raised so the SDK
            # wraps it as UnexpectedToolError and withholds the text. That
            # matters: SQLAlchemy embeds the failing SELECT and its bound
            # parameters in the message, so one bad id would otherwise hand the
            # caller a table's entire column list.
            logger.exception(
                "tool %s failed for subject %s (arg keys=%s)",
                fn.__name__,
                user_id,
                sorted(kwargs),  # keys only — values can be free text
            )
            raise
        if writes:
            mcp_writes.record(_grant_id())
            # Field names, never values -- the audit trail should record what
            # was touched without copying free text into the log.
            logger.info(
                "WRITE %s by subject %s (args=%s)", fn.__name__, user_id, sorted(kwargs)
            )
        else:
            logger.info("tool %s ok for subject %s", fn.__name__, user_id)
        return result

    handler.__name__ = fn.__name__
    handler.__doc__ = description
    # Signature drives the generated JSON Schema, minus the two the SDK must
    # never see.
    sig = inspect.signature(fn)
    handler.__signature__ = sig.replace(  # type: ignore[attr-defined]
        parameters=[p for n, p in sig.parameters.items() if n not in ("db", "user_id")]
    )
    handler.__annotations__ = {
        n: p.annotation
        for n, p in sig.parameters.items()
        if n not in ("db", "user_id") and p.annotation is not inspect.Parameter.empty
    }
    # Hints, not enforcement: the scope gate above is what actually stops a
    # read-only token from writing. These tell a client that a read may be
    # retried or batched without asking, and which one reaches the open web.
    # Write tools carry none -- the SDK's defaults (destructive, non-idempotent)
    # are the honest ones for them, and `log_workout` really does add a row
    # per call.
    annotations = None
    if not writes:
        annotations = ToolAnnotations(
            read_only_hint=True,
            idempotent_hint=True,
            open_world_hint=fn.__name__ in T.OPEN_WORLD_TOOLS,
        )
    mcp.tool(name=fn.__name__, annotations=annotations)(handler)


#: One sentence per tool telling the model the unit rule, because a tool
#: description is the only place it will read it.
_UNITS = "All numbers are metric and every field names its unit (weight_kg, distance_km, waist_cm)."

#: Said on every tool that touches the exercise library, because the library is
#: household-wide and a model would otherwise reasonably assume it is personal.
_WRITE_SHARED = (
    "The library is shared with everyone on this install, so this changes what "
    "they see too."
)

TOOL_DESCRIPTIONS: dict[str, str] = {
    "get_profile": (
        "Who this account belongs to, their targets (calories, protein, weekly "
        "run/bike distance, planned disciplines), their display-unit preferences, "
        f"and what date ranges of data exist. Call this first to orient. {_UNITS}"
    ),
    "get_daily_summary": (
        "One row per day joining the daily log, nutrition, meal calories and an "
        "activity roll-up, over a date range (max 180 days). The main tool for "
        "trends and 'how was <period>' questions. Days with no data are returned "
        f"as explicit nulls rather than omitted. {_UNITS}"
    ),
    "get_weekly_review": (
        "A Monday-Sunday review: distance per discipline against the weekly "
        "targets, which planned disciplines were done and which missed, calories "
        "and protein against target, mean sleep and steps, and the weight change "
        f"over the week. Defaults to the current week. {_UNITS}"
    ),
    "list_activities": (
        "Workouts in a date range, each with a server-resolved discipline (run, "
        "bike, swim, hike, strength, calisthenics, stretch), duration, distance "
        f"and whether it came from a device or was entered by hand. {_UNITS}"
    ),
    "get_activity": (
        f"One workout in full, including its individual exercise sets. {_UNITS}"
    ),
    "get_exercise_history": (
        "How a single movement has progressed over time, most recent session "
        "first. What each session reports follows the movement's tracking_type: "
        "weight_reps gives the heaviest working set, total volume and an "
        "estimated one-rep max (best and total reps if every set was "
        "bodyweight); reps gives best and total reps; time gives the longest "
        "hold and total seconds; distance_time gives the longest distance and "
        "the totals. Match by name, e.g. 'squat' or 'plank'. Warm-up sets are "
        "excluded. The 1RM is an Epley estimate and is a trend line, not a "
        f"number to load a bar with. {_UNITS}"
    ),
    "get_measurements": (
        "Body measurements with the change since the previous entry. Pass "
        f"latest_only=true for just the most recent. {_UNITS}"
    ),
    "get_meals": (
        "Meals in a date range with their calories and constituent foods. "
        "Calories are the logged figure, or computed from the food items when "
        f"the meal has none. {_UNITS}"
    ),
    "get_training_plan": (
        "The active race training plan: race date and distance, planned versus "
        f"completed workouts per week, and the next 7 days. {_UNITS}"
    ),
    "get_challenge": (
        "This account's day-by-day challenge (e.g. a 30-day calisthenics "
        "challenge): today's day number and targets, and for every day its "
        "targets, what was logged against them and a status (done, partial, "
        "missed, rest, today, upcoming). Targets are day totals -- 40 squats "
        "is met by 2x20. Progress comes from logged sessions; to record "
        "today's work, call log_workout with the challenge's movement names "
        "(one set per round, reps or duration_seconds). Each day also has "
        "session_notes: what the person wrote that day, per movement "
        "(exercise) or for the whole session (exercise null) -- pain, "
        "soreness, too easy. Read them before suggesting changes to the "
        "coming days, and change the plan with save_challenge only when "
        "asked. Without a name, returns the challenge running today."
    ),
    "list_exercises": (
        "The exercise library: every movement available to log, with its muscle "
        "group, video link and form notes. The library is shared by everyone on "
        "this install. Call this before saving a routine, so the movement names "
        "match what exists."
    ),
    "list_routines": (
        "This account's saved workouts, with the movements in each and their "
        "target sets, reps and weight. Routines are per-account, unlike the "
        "exercise library. Read this before changing one -- saving a routine "
        "with a movement list replaces the whole list."
    ),
    # ── Write tools ──
    #
    # Each says plainly what it changes and who else sees it, because a model
    # reading only the description is the normal case. `WRITE_SHARED` is
    # repeated rather than implied: the exercise library is household-wide, so
    # an edit is not a private act.
    "create_exercise": (
        "Add a movement to the exercise library so it can be logged or put in a "
        "routine. " + _WRITE_SHARED + " Adding a name that already exists is an "
        "error, not a second copy; if it was archived it comes back."
    ),
    "update_exercise": (
        "Change a movement in the exercise library -- its name, muscle group, "
        "video link or form notes. Only the fields you pass change. "
        + _WRITE_SHARED
        + " Past workouts keep the name they were logged with, so renaming does "
        "not rewrite history."
    ),
    "archive_exercise": (
        "Hide a movement from the exercise picker. Nothing is deleted: past "
        "workouts that used it are untouched, and adding it again brings it "
        "back. " + _WRITE_SHARED
    ),
    "save_routine": (
        "Create a saved workout, or update the one with this name. Omit "
        "`exercises` to leave the movements alone and change only the name or "
        "length; pass a list to replace every movement, so include the ones you "
        "are keeping. Routines are yours alone. Targets in a routine are "
        "intentions and are never written into a logged set."
    ),
    "save_challenge": (
        "Create a day-by-day challenge for THIS account, or update the one "
        "with this name. Each person has their own plan, scaled to them; one "
        "account cannot write another's. `days` is [{day: 1, targets: [{name, "
        "reps} or {name, seconds}]}] -- day totals, using exercise-library "
        "names (list_exercises; add missing ones with create_exercise, "
        "tracking_type 'reps' or 'time'). Rest days go in rest_days and get no "
        "targets. Passing `days` replaces every target, so send the whole "
        "plan; omit it to change only the name, dates or notes. Show the user "
        "the plan (a compact table is fine) and get a yes before saving. "
        "Completion is never stored: the app counts the sessions logged on "
        "each date."
    ),
    "set_targets": (
        "Set the daily step, calorie or protein targets shown on the dashboard. "
        "Only the ones you pass change. To remove a target, name it in `clear` "
        "-- passing null does nothing, because an omitted argument and a null "
        f"one are indistinguishable here. {_UNITS}"
    ),
    "set_weekly_plan": (
        "Set the weekly training plan: run and bike distance goals and which "
        "disciplines you intend to touch this week. Only what you pass changes; "
        f"name a field in `clear` to remove it. {_UNITS}"
    ),
    "log_day_nutrition": (
        "Log one day's food intake: calories for Breakfast, Lunch, Dinner and "
        "Snack, and the day's protein/carbs/fat in grams. For a whole day at "
        "once (a screenshot of the day). To log ONE meal with its macros -- "
        "'log my lunch' -- use log_meal instead: here, macros in replace mode "
        "set the whole day's total and would erase the other meals'. This and "
        "log_meal are the tools that write logged history, so: BEFORE calling it, read the day "
        "(get_meals for each meal's calories, get_daily_summary for the "
        "macros), then show the user the numbers you will write and any "
        "existing values they replace, and get a yes. When reading a "
        "screenshot (e.g. MyFitnessPal), take each meal's calorie total, not "
        "single food lines; fold extra meal sections into Snack; take macros "
        "from the day's totals; resolve 'Today'/'Yesterday' against the "
        "profile's date; and if the meals don't add up to the screenshot's own "
        "daily total, say so instead of guessing. Omitted fields are left "
        "unchanged and nothing is deleted. mode='replace' (default) sets each "
        "total -- right for a screenshot of the whole day. mode='add' adds the "
        "given amounts to what is already logged -- right for 'I also had a "
        "banana': pass only the new food's numbers, never a sum you worked out "
        "yourself. When the user describes food rather than showing totals, "
        "look each item up with search_foods first and scale it to the amount "
        "eaten; say what you assumed (portion, brand) if you had to estimate."
    ),
    "log_meal": (
        "Log one meal -- Breakfast, Lunch, Dinner or Snack -- with its "
        "calories and protein/carbs/fat in grams. The macros are stored on that "
        "meal, and the day's totals move by exactly this meal's change, so "
        "other meals are never touched and logging lunch again replaces lunch "
        "instead of adding a second one. mode='replace' (default) sets the "
        "meal's numbers; mode='add' adds to them ('I also had a banana at "
        "lunch') -- pass only the new food's numbers. Omitted fields are left "
        "as they are. Creating a meal needs its calories. Before calling it, "
        "read the meal with get_meals, show the user what you will write, and "
        "get a yes. When the user describes food rather than giving numbers, "
        "look each item up with search_foods and scale it to the amount eaten; "
        "say what you assumed."
    ),
    "log_weight": (
        "Set one day's body weight. Give weight_kg or weight_lb -- whichever "
        "unit the user said, never both; it is stored in kilograms. Replaces "
        "any weight already on that day, so read it with get_daily_summary "
        "first and say what you are replacing. Only the weight changes; the "
        "rest of the day's log is untouched. It counts as entered by the user, "
        "so a watch sync will not overwrite it."
    ),
    "log_workout": (
        "Log one finished session -- a stretching routine, a gym workout, a "
        "run -- with what was done in it. ADDS a new session; it cannot edit "
        "or delete one (that is done in the app), so show the user the full "
        "session and get a yes before calling. activity_type is 'strength' "
        "(also for stretching, yoga, mobility) or 'cardio'. Put the kind in "
        "the name ('Morning stretch', 'Upper body') -- that is how the app "
        "counts it toward weekly targets. Each exercise is {name, notes?, "
        "sets?: [...]}, and each set gives what applies: duration_seconds for "
        "a held stretch or plank, reps and a weight for lifting, distance_m "
        "for distance; set_type is warmup|working|drop|failure|cooldown. The "
        "weight is weight_kg OR weight_lb, whichever unit the user said (do "
        "not convert; the server does). A set with reps and no weight is "
        "bodyweight. If the user does not remember the numbers, leave `sets` "
        "out and the movement is still recorded as done. One "
        "set per side or per hold. Use the library's exercise names "
        "(list_exercises) so progress is tracked; names not in it are still "
        "logged and listed back in not_in_library -- offer to add them with "
        "create_exercise (tracking_type 'time' for holds). Refuses a second "
        "session with the same name that day unless allow_duplicate=true. " + _UNITS
    ),
    "search_foods": (
        "Look a food up before estimating it. Returns the user's saved foods "
        "first (their own labels and home recipes, each with its own serving "
        "size), then USDA FoodData Central and Open Food Facts results, which "
        "are per 100 g. Prefer a saved food when one matches. Read-only."
    ),
    "save_food": (
        "Save a food to the library so it can be looked up next time: a "
        "nutrition label read from a screenshot, or a home recipe. Numbers are "
        "PER SERVING as defined by serving_size + serving_unit (a label's "
        "'3 tbsp (46 g)' is serving_size=46, serving_unit='g'). For a recipe: "
        "look up each ingredient, total them, divide by the number of servings, "
        "use category='Recipe', and put the ingredient list with amounts in "
        "`notes`. Show the user the numbers before saving. Saving the same name "
        "and brand again updates the user's own entry and replaces every "
        "field, so pass them all. Foods are shared with the household unless "
        "private=true."
    ),
}


def build_server(config: MCPConfig, verifier: TokenVerifier) -> MCPServer:
    """Assemble the MCP server with its tools and auth settings."""
    mcp = MCPServer(
        name="askesis",
        title="Askesis",
        description=(
            "Personal health and training history: daily logs, nutrition, "
            "activities, measurements and training plans. Reads everything; "
            "writes plans — the shared exercise library, routines, challenges and "
            "daily/weekly targets — plus the food library, food intake "
            "(meal calories and macros, per meal or per day), body weight, and "
            "new workout sessions. Existing workouts and the rest of the daily "
            "log are read-only."
        ),
        version="0.1.0",
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(config.public_origin),
            resource_server_url=AnyHttpUrl(config.resource_url),
            required_scopes=[config.scope],
        ),
    )
    for name, fn in T.TOOLS.items():
        _register(
            mcp,
            fn,
            TOOL_DESCRIPTIONS[name],
            writes=name in T.WRITE_TOOLS,
            write_scope=config.write_scope,
        )
    return mcp


def build_app(config: MCPConfig, verifier: TokenVerifier) -> Starlette:
    """The ASGI app to serve.

    The mounted sub-application's lifespan never runs, so the session manager
    has to be entered by the host app: without this the first request to /mcp
    dies with `RuntimeError: Task group is not initialized`.
    """
    mcp = build_server(config, verifier)

    transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=config.allowed_hosts,
        allowed_origins=config.allowed_origins,
    )

    inner = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        # Plain JSON rather than SSE: every tool here is a bounded, indexed read
        # that returns in milliseconds, so a stream buys nothing and costs a
        # connection held open through Funnel.
        json_response=True,
        transport_security=transport_security,
        # 4 MB default is far more than any request here needs; a tools/call
        # body is a few hundred bytes.
        max_request_body_size=64 * 1024,
    )

    @asynccontextmanager
    async def lifespan(app: Starlette):
        # Exits the process if Postgres stays unreachable, so Docker restarts
        # it. Same module and settings as the app; see app/watchdog.py.
        from app.watchdog import start_from_settings

        start_from_settings()
        async with mcp.session_manager.run():
            yield

    # Mount("/") matches everything, so every real route must be listed before
    # it. The protected-resource discovery document is served by the SDK from
    # AuthSettings and lives inside the mount.
    routes = [
        Route("/mcp", _reject_legacy, methods=["GET", "DELETE"]),
        Route("/healthz", oauth.healthz, methods=["GET"]),
        # Before Mount("/"), so this shadows the SDK's own copy of the same
        # document -- see protected_resource_metadata for why we must.
        Route(
            "/.well-known/oauth-protected-resource/mcp",
            oauth.protected_resource_metadata(config),
            methods=["GET"],
        ),
        Route(
            "/.well-known/oauth-authorization-server",
            oauth.authorization_server_metadata(config),
            methods=["GET"],
        ),
        # An alias some clients probe before the RFC 8414 path.
        Route(
            "/.well-known/openid-configuration",
            oauth.authorization_server_metadata(config),
            methods=["GET"],
        ),
        Route("/register", oauth.register(config), methods=["POST"]),
        Route("/authorize", oauth.authorize(config), methods=["GET", "POST"]),
        Route("/token", oauth.token(config), methods=["POST"]),
        Route("/revoke", oauth.revoke(config), methods=["POST"]),
        Mount("/", app=inner),
    ]

    # The SDK's Host allowlist covers the mounted MCP app only; the OAuth routes
    # sit outside that mount, so the outer app needs its own. The main app has
    # neither today — fine while it is tailnet-only, not fine once this is
    # public.
    middleware = [
        # Order matters: the forwarded-host check is the one with teeth, so it
        # runs first and rejects before anything else parses the request.
        Middleware(ForwardedHostMiddleware, expected_host=config.expected_host),
        Middleware(
            TrustedHostMiddleware,
            allowed_hosts=[*config.allowed_hosts, "testserver"],
        ),
    ]
    return Starlette(routes=routes, middleware=middleware, lifespan=lifespan)


class ForwardedHostMiddleware:
    """Reject requests whose *client-facing* hostname is not ours.

    This is where DNS-rebinding protection actually lives, and it is not where
    you would look for it. `TrustedHostMiddleware` and the SDK's
    `TransportSecuritySettings` both inspect the Host header — but Tailscale
    Serve overwrites Host with the proxy target's host whenever the backend is a
    unix socket, so both of them only ever see `localhost`. Their allowlists are
    inert in this deployment.

    Serve does preserve the caller's hostname in `X-Forwarded-Host`, and it
    `Set()`s that header rather than appending, so a client cannot forge one.
    That header is the only place the real hostname survives, hence this check.

    A request with no `X-Forwarded-Host` is allowed through: that is the TCP
    fallback and the test client, neither of which is reachable from the
    internet. Every request that has been through Serve carries one.
    """

    def __init__(self, app, expected_host: str) -> None:
        self.app = app
        host = expected_host.lower()
        self.expected = {host, f"{host}:443"}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            forwarded = ""
            for key, value in scope.get("headers", []):
                if key == b"x-forwarded-host":
                    forwarded = value.decode("latin-1").strip().lower()
                    break
            if forwarded and forwarded not in self.expected:
                logger.warning(
                    "rejected X-Forwarded-Host %r (expected one of %r)",
                    forwarded,
                    sorted(self.expected),
                )
                response = Response(
                    "Invalid host\n", status_code=421, media_type="text/plain"
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


async def _reject_legacy(request: Request) -> Response:
    """Refuse the deprecated GET stream and DELETE session-termination.

    Revision 2026-07-28 removed both: there is no GET stream and there are no
    protocol-level sessions. The SDK still serves the older revisions, so a GET
    with no `MCP-Protocol-Version` header is treated as a legacy client and
    **mints a session** — observed doing exactly that. For a publicly reachable
    endpoint that is deprecated surface nobody needs: Claude speaks the modern
    revision, which never issues either verb.

    The spec's own guidance for a server that supports only this revision is to
    answer both with 405, which is what this does.
    """
    return Response(
        status_code=405,
        headers={"Allow": "POST"},
        media_type="application/json",
        content='{"jsonrpc":"2.0","id":null,"error":{"code":-32601,'
        '"message":"This server implements MCP 2026-07-28 only: the GET stream '
        'and DELETE session termination were removed in that revision. Use POST."}}',
    )


class AskesisTokenVerifier(TokenVerifier):
    """Validates an access token against the signature, the audience, and the grant.

    Three checks, and the last two are the point:

    1. **JWT**: signature, issuer, audience and expiry (`decode_access_token`).
       Audience is RFC 8707 — a token minted for a different resource is refused
       even though we signed it.
    2. **Grant row**: the `gid` claim is looked up and must be live. This is one
       indexed read per request, and it is what makes revocation take effect
       *now* rather than whenever the hour runs out.
    3. **Password epoch**: the `pwd_at` claim is compared to the account's
       current `password_changed_at`. Changing your Askesis password therefore
       kills Claude's access exactly as it kills a browser session — no separate
       "disconnect" step to remember.
    """

    def __init__(self, config: MCPConfig) -> None:
        self._config = config

    async def verify_token(self, token: str) -> AccessToken | None:
        return await anyio.to_thread.run_sync(self._verify, token)

    def _verify(self, token: str) -> AccessToken | None:
        from app.models import MCPGrant, User
        from mcp_server.tokens import (
            PWD_EPOCH_CLAIM,
            decode_access_token,
            password_epoch,
        )

        claims = decode_access_token(
            token,
            secret=self._config.token_secret,
            issuer=self._config.public_origin,
            audience=self._config.resource_url,
        )
        if claims is None:
            return None

        db = SessionLocal()
        try:
            grant = (
                db.query(MCPGrant)
                .filter(MCPGrant.id == claims.get("gid"))
                .one_or_none()
            )
            if grant is None or grant.revoked_at is not None:
                logger.info(
                    "token refused: grant %s missing or revoked", claims.get("gid")
                )
                return None
            try:
                subject = int(claims["sub"])
            except (KeyError, TypeError, ValueError):
                return None
            if grant.user_id != subject:
                # The token says one account and the grant says another; treat
                # it as forged rather than reconciling.
                logger.warning(
                    "token subject %s != grant user %s", subject, grant.user_id
                )
                return None

            user = db.query(User).filter(User.id == subject).one_or_none()
            if user is None:
                return None
            if not self._config.user_allowed(user):
                logger.info("token refused: user %s not in MCP_ALLOWED_USERS", subject)
                return None
            current = password_epoch(user.password_changed_at)
            if current is not None:
                stamped = claims.get(PWD_EPOCH_CLAIM)
                if (
                    not isinstance(stamped, int)
                    or isinstance(stamped, bool)
                    or stamped < current
                ):
                    logger.info("token refused: predates the last password change")
                    return None

            grant.last_used_at = datetime.utcnow()
            db.commit()
            return AccessToken(
                token=token,
                client_id=grant.client_id,
                scopes=grant.scope.split(),
                expires_at=claims.get("exp"),
                resource=grant.resource,
                subject=str(subject),
                claims=claims,
            )
        finally:
            db.close()


class StaticTokenVerifier(TokenVerifier):
    """Stage-2 stand-in for OAuth: one hard-coded token mapped to one account.

    Exists so the wire contract can be exercised before the OAuth layer is
    built. It is never reachable in a deployed configuration — `main.py`
    refuses to install it unless MCP_DEV_TOKEN is explicitly set, which
    production never does.
    """

    def __init__(self, token: str, user_id: int, config: MCPConfig) -> None:
        self._token = token
        self._user_id = user_id
        self._config = config

    async def verify_token(self, token: str) -> AccessToken | None:
        import secrets

        if not secrets.compare_digest(token, self._token):
            return None
        return AccessToken(
            token=token,
            client_id="stage2-dev",
            scopes=[self._config.scope],
            expires_at=None,
            resource=self._config.resource_url,
            subject=str(self._user_id),
            claims={},
        )

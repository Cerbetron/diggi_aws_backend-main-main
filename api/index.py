import os
from typing import Union

import bcrypt
import psycopg2
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from config import check_groq_api, get_last_llm_error
from main import apply_credibility_scores, get_diggi_report, get_refined_suggestions, get_top_news_with_content
from serializers import build_response_payload

load_dotenv()

app = FastAPI(title="Diggi API", version="1.0.0")

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://thediggi.com,http://www.thediggi.com,http://localhost:5173,"
        "http://localhost:3000,https://diggi-app.vercel.app",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error_message(detail: Union[str, list, dict]) -> str:
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        parts = []
        for item in detail:
            if isinstance(item, dict):
                loc = ".".join(str(x) for x in item.get("loc", []))
                msg = item.get("msg", "")
                parts.append(f"{loc}: {msg}" if loc else msg)
            else:
                parts.append(str(item))
        return "; ".join(parts) or "Validation error"
    if isinstance(detail, dict):
        return detail.get("message", str(detail))
    return str(detail)


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"status": "error", "message": _error_message(exc.detail), "detail": exc.detail},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"status": "error", "message": _error_message(exc.errors())},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    print(f"Unhandled error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"status": "error", "message": "An internal server error occurred."},
    )


def create_connection():
    password = os.getenv("DB_PASSWORD")
    if not password:
        print("DB_PASSWORD is not set")
        return None
    try:
        return psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=os.getenv("DB_PORT", "5432"),
            database=os.getenv("DB_NAME", "diggi_login_db"),
            user=os.getenv("DB_USER", "postgres"),
            password=password,
        )
    except Exception as e:
        print(f"Error connecting to database: {e}")
        return None


def insert_user(data):
    conn = create_connection()
    if conn is None:
        raise RuntimeError("Database connection failed")
    cur = conn.cursor()
    hashed_password = bcrypt.hashpw(data["password"].encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    sql = """
    INSERT INTO users (full_name, phone, country, gender, date_of_birth, profile_pic, email, password)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    values = (
        data["full_name"],
        data["phone"],
        data["country"],
        data["gender"],
        data["date_of_birth"],
        data["profile_pic"],
        data["email"],
        hashed_password,
    )
    try:
        cur.execute(sql, values)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


class UserRegister(BaseModel):
    full_name: str
    phone: str
    country: str
    gender: str
    date_of_birth: str
    profile_pic: str = ""
    email: str
    password: str
    confirm_password: str


class UserLogin(BaseModel):
    email: str
    password: str


class UserProfileRequest(BaseModel):
    email: str
    full_name: str | None = None
    phone: str | None = None
    country: str | None = None
    gender: str | None = None
    date_of_birth: str | None = None
    profile_pic: str | None = None


class QueryRequest(BaseModel):
    query: str


def _profile_row_to_dict(row):
    return {
        "email": row[0],
        "full_name": row[1] or "",
        "phone": row[2] or "",
        "country": row[3] or "",
        "gender": row[4] or "",
        "date_of_birth": row[5].isoformat() if row[5] else "",
        "profile_pic": row[6] or "",
    }


@app.get("/health")
async def health():
    groq_ok, groq_message = check_groq_api()
    return {
        "status": "ok" if groq_ok else "degraded",
        "service": "diggi-api",
        "groq": "ok" if groq_ok else groq_message,
    }


@app.post("/register")
async def register(user: UserRegister):
    if user.password != user.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    try:
        insert_user(user.model_dump(exclude={"confirm_password"}))
        return {"status": "success", "message": "User created"}
    except Exception as e:
        err = str(e).lower()
        if "duplicate" in err or "unique" in err:
            raise HTTPException(status_code=400, detail="Email already registered")
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/login")
async def login(user: UserLogin):
    conn = create_connection()
    if conn is None:
        raise HTTPException(status_code=500, detail="Database connection failed")

    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT email, password, full_name FROM users WHERE email=%s",
            (user.email,),
        )
        db_user = cur.fetchone()
        if not db_user:
            raise HTTPException(status_code=404, detail="User not found")

        if not bcrypt.checkpw(user.password.encode(), db_user[1].encode()):
            raise HTTPException(status_code=401, detail="Invalid password")

        return {
            "status": "success",
            "message": "Login success",
            "data": {
                "email": db_user[0],
                "full_name": db_user[2] or "",
            },
        }
    finally:
        cur.close()
        conn.close()


@app.get("/profile")
async def get_profile(email: str):
    conn = create_connection()
    if conn is None:
        raise HTTPException(status_code=500, detail="Database connection failed")

    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT email, full_name, phone, country, gender, date_of_birth, profile_pic
            FROM users WHERE email = %s
            """,
            (email,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User profile not found")
        return {"status": "success", "data": _profile_row_to_dict(row)}
    finally:
        cur.close()
        conn.close()


@app.put("/profile")
async def update_profile(user: UserProfileRequest):
    conn = create_connection()
    if conn is None:
        raise HTTPException(status_code=500, detail="Database connection failed")

    cur = conn.cursor()
    try:
        cur.execute("SELECT email FROM users WHERE email = %s", (user.email,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="User profile not found")

        fields = []
        values = []
        for col, val in [
            ("full_name", user.full_name),
            ("phone", user.phone),
            ("country", user.country),
            ("gender", user.gender),
            ("date_of_birth", user.date_of_birth),
            ("profile_pic", user.profile_pic),
        ]:
            if val is not None:
                fields.append(f"{col} = %s")
                values.append(val)

        if not fields:
            raise HTTPException(status_code=400, detail="No profile fields provided")

        values.append(user.email)
        cur.execute(f"UPDATE users SET {', '.join(fields)} WHERE email = %s", tuple(values))
        conn.commit()

        cur.execute(
            """
            SELECT email, full_name, phone, country, gender, date_of_birth, profile_pic
            FROM users WHERE email = %s
            """,
            (user.email,),
        )
        row = cur.fetchone()
        return {
            "status": "success",
            "message": "Profile updated successfully",
            "data": _profile_row_to_dict(row),
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        cur.close()
        conn.close()


@app.post("/summary")
async def summary(req: QueryRequest):
    query = req.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    words = query.split()
    if len(words) < 3:
        suggestions = get_refined_suggestions(query)
        return {
            "status": "vague",
            "message": (
                f"'{query}' is too vague. Try one of the suggested specific topics "
                "for richer Diggi context analysis."
            ),
            "suggestions": suggestions,
        }

    groq_ok, groq_message = check_groq_api()
    if not groq_ok:
        return {"status": "error", "message": groq_message}

    articles = get_top_news_with_content(query)
    if not articles:
        return {
            "status": "error",
            "message": "No articles found for this query. Try a more specific search.",
        }

    report = get_diggi_report(articles, query=query)
    if not report or not report.articles:
        llm_err = get_last_llm_error() or ""
        if "401" in llm_err or "invalid_api_key" in llm_err.lower():
            return {"status": "error", "message": groq_message}
        return {
            "status": "error",
            "message": (
                "Failed to generate Diggi context analysis. "
                "Check server logs, verify GROQ_API_KEY, and try again in a minute."
            ),
            "detail": llm_err[:500] if llm_err else None,
        }

    apply_credibility_scores(report.articles, articles)
    data = build_response_payload(report, articles, query)

    return {
        "status": "success",
        "query": query,
        "article_count": len(articles),
        "data": data,
    }

import os
from functools import wraps

import requests
from flask import (
    Flask, request, jsonify, redirect,
    session, url_for, g, render_template
)
from flask_cors import CORS
from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv

# =====================================
# 1. Flask initialization
# =====================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"), override=True)

import os
from flask import send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "..", "frontend")

app = Flask(
    __name__,
    static_folder=FRONTEND_DIR,
    static_url_path=""
)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing in .env")

app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=3600
)

CORS(app, supports_credentials=True)

oauth = OAuth(app)

# =====================================
# 2. Google OAuth configuration
# =====================================

GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")

oauth.register(
    name="google",
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url=(
        "https://accounts.google.com/.well-known/openid-configuration"
    ),
    client_kwargs={
        "scope": "openid email profile https://www.googleapis.com/auth/calendar.events.readonly"
    }
)

# =====================================
# 3. GitHub OAuth configuration
# =====================================

GITHUB_REDIRECT_URI = os.getenv("GITHUB_REDIRECT_URI")

oauth.register(
    name="github",
    client_id=os.getenv("GITHUB_CLIENT_ID"),
    client_secret=os.getenv("GITHUB_CLIENT_SECRET"),
    authorize_url="https://github.com/login/oauth/authorize",
    access_token_url="https://github.com/login/oauth/access_token",
    api_base_url="https://api.github.com/",
    client_kwargs={
        "scope": "read:user user:email repo"
    }
)

# =====================================
# 4. Original external API settings
# =====================================

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

WIKIPEDIA_URL = "https://en.wikipedia.org/w/api.php"

# REST Countries API v5
COUNTRY_URL = "https://api.restcountries.com/countries/v5/codes.alpha_2/"

REST_COUNTRIES_API_KEY = os.getenv("REST_COUNTRIES_API_KEY")

HEADERS = {
    "User-Agent": "CityAttractionProject/1.0 (educational project)"
}

# REST Countries専用ヘッダー
COUNTRY_HEADERS = {
    "Authorization": f"Bearer {REST_COUNTRIES_API_KEY}",
    "User-Agent": "CityAttractionProject/1.0 (educational project)"
}

TIMEOUT = 20



# =====================================
# 5. Login protection decorator
# =====================================

def get_provider_token(provider):
    """
    Support both Postman Bearer Token and Flask Session.
    """

    # 1. Get Bearer Token from Postman
    auth_header = request.headers.get("Authorization", "")

    if auth_header.startswith("Bearer "):
        access_token = auth_header[7:].strip()

        if access_token:
            return access_token

    # 2. Get token from Flask Session
    session_token = session.get(f"{provider}_token")

    if isinstance(session_token, dict):
        return session_token.get("access_token")

    if isinstance(session_token, str):
        return session_token

    return None


def login_required(provider):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):

            access_token = get_provider_token(provider)

            if not access_token:
                return jsonify({
                    "error": "Unauthorized",
                    "message": f"Please login with {provider} first"
                }), 401

            # Pass the access token to the protected API
            g.oauth_access_token = access_token

            return func(*args, **kwargs)

        return wrapper
    return decorator



# =====================================
# 6. Home API
# =====================================

@app.route("/")
def home():
    return send_from_directory(FRONTEND_DIR, "index.html")


# =====================================
# 7. Original City API
# =====================================


@app.route("/api/city", methods=["GET"])
def get_city():

    city_name = request.args.get("name", "").strip()

    if not city_name:
        return jsonify({
            "error": "City name is required"
        }), 400

    try:
        geo_response = requests.get(
            NOMINATIM_URL,
            params={
                "q": city_name,
                "format": "jsonv2",
                "addressdetails": 1,
                "limit": 1
            },
            headers=HEADERS,
            timeout=TIMEOUT
        )

        geo_response.raise_for_status()
        geo_results = geo_response.json()

        if not geo_results:
            return jsonify({
                "error": "City not found"
            }), 404

        place = geo_results[0]
        address = place.get("address") or {}

        latitude = float(place["lat"])
        longitude = float(place["lon"])

        country_name = address.get("country", "Unknown")
        country_code = address.get("country_code", "").upper()

    except requests.exceptions.Timeout:
        return jsonify({
            "error": "External API request timed out"
        }), 504

    except requests.exceptions.RequestException as e:
        return jsonify({
            "error": "Nominatim API error",
            "details": str(e)
        }), 502

    except (ValueError, KeyError, TypeError) as e:
        return jsonify({
            "error": "Location data error",
            "details": str(e)
        }), 502

    # Initialize result variables before API requests
    attractions = []
    wikipedia_status = "success"
    country_data = None
    country_status = "success"

    # Wikipedia API
    try:
        wiki_response = requests.get(
            WIKIPEDIA_URL,
            params={
                "action": "query",
                "generator": "geosearch",
                "ggscoord": f"{latitude}|{longitude}",
                "ggsradius": 10000,
                "ggslimit": 10,
                "prop": "extracts|pageimages|info",
                "exintro": 1,
                "explaintext": 1,
                "inprop": "url",
                "pithumbsize": 320,
                "format": "json"
            },
            headers=HEADERS,
            timeout=TIMEOUT
        )

        wiki_response.raise_for_status()
        wiki_data = wiki_response.json()

        pages = wiki_data.get("query", {}).get("pages", {})

        for page in pages.values():
            attractions.append({
                "title": page.get("title", ""),
                "description": page.get("extract", ""),
                "thumbnail": page.get("thumbnail", {}).get("source", ""),
                "wikipedia_url": page.get("fullurl", "")
            })

    except requests.exceptions.Timeout:
        wikipedia_status = "timeout"

    except (
        requests.exceptions.RequestException,
        ValueError,
        TypeError
    ) as e:
        wikipedia_status = str(e)

    # REST Countries API
    if country_code:
        try:
            if not REST_COUNTRIES_API_KEY:
                country_status = "API key not configured"

            else:
                country_response = requests.get(
                    COUNTRY_URL + country_code,
                    headers=COUNTRY_HEADERS,
                    timeout=TIMEOUT
                )

                country_response.raise_for_status()
                country_results = country_response.json()

                country_objects = (
                    country_results.get("data", {}).get("objects", [])
                )

                country = (
                    country_objects[0]
                    if country_objects
                    else {}
                )

                if country:
                    names = country.get("names") or {}
                    capitals = country.get("capitals") or []
                    flag = country.get("flag") or {}

                    country_data = {
                        "name": names.get(
                            "common", country_name
                        ),
                        "official_name": names.get(
                            "official", ""
                        ),
                        "capital": [
                            item.get("name", "")
                            for item in capitals
                            if isinstance(item, dict)
                        ],
                        "region": country.get("region", ""),
                        "population": country.get("population"),
                        "flag_png": flag.get("url_png", ""),
                        "currencies": country.get("currencies", {})
                    }

                else:
                    country_status = "Country data unavailable"

        except requests.exceptions.Timeout:
            country_status = "timeout"

        except requests.exceptions.RequestException as e:
            country_status = str(e)

        except (ValueError, TypeError, KeyError, IndexError) as e:
            country_status = str(e)

    return jsonify({
        "city": {
            "name": place.get("name", city_name),
            "display_name": place.get("display_name", ""),
            "country": country_name,
            "country_code": country_code,
            "latitude": latitude,
            "longitude": longitude
        },
        "attractions": attractions,
        "country": country_data,
        "data_sources": [
            "OpenStreetMap Nominatim",
            "Wikipedia MediaWiki API",
            "REST Countries"
        ],
        "api_status": {
            "nominatim": "success",
            "wikipedia": wikipedia_status,
            "rest_countries": country_status
        }
    }), 200


# =====================================
# 8. Google OAuth login
# =====================================

@app.route("/auth/google")
def google_login():
    return oauth.google.authorize_redirect(
        redirect_uri=GOOGLE_REDIRECT_URI
    )




@app.route("/auth/google/callback")
def google_callback():
    try:
        token = oauth.google.authorize_access_token()

        user_response = oauth.google.get(
            "https://openidconnect.googleapis.com/v1/userinfo"
        )
        user_response.raise_for_status()
        user_info = user_response.json()

        session["google_token"] = {
            "access_token": token["access_token"],
            "refresh_token": token.get("refresh_token"),
            "expires_at": token.get("expires_at")
        }

        session["google_user"] = {
            "email": user_info.get("email"),
            "name": user_info.get("name")
        }

        session.permanent = True

        return jsonify({
            "message": "Google OAuth login successful",
            "user": session["google_user"]
        })

    except Exception as e:
        return jsonify({
            "error": "Google OAuth failed",
            "details": str(e)
        }), 400


# =====================================
# Protected Google Calendar API
# =====================================


# =====================================
# Protected Google Calendar API
# =====================================

@app.route("/api/calendar", methods=["GET"])
@login_required("google")
def get_calendar():

    access_token = g.oauth_access_token

    try:
        response = requests.get(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers={
                "Authorization": "Bearer " + access_token
            },
            params={
                "maxResults": 10,
                "orderBy": "startTime",
                "singleEvents": "true"
            },
            timeout=TIMEOUT
        )

        if response.status_code == 401:
            return jsonify({
                "error": "Google access token is invalid or expired",
                "message": "Please obtain a new Google OAuth token"
            }), 401

        response.raise_for_status()

        return jsonify({
            "service": "Google Calendar API",
            "count": len(response.json().get("items", [])),
            "events": response.json().get("items", [])
        }), 200

    except requests.exceptions.RequestException as e:
        return jsonify({
            "error": "Google Calendar API error",
            "details": str(e)
        }), 502


# =====================================
# 10. GitHub OAuth login
# =====================================

@app.route("/auth/github")
def github_login():
    return oauth.github.authorize_redirect(
        redirect_uri=GITHUB_REDIRECT_URI
    )


@app.route("/auth/github/callback")
def github_callback():

    try:
        token = oauth.github.authorize_access_token()

        user_response = oauth.github.get("user")
        user_response.raise_for_status()

        user_info = user_response.json()

        session["github_token"] = token["access_token"]

        session["github_user"] = {
            "login": user_info.get("login"),
            "name": user_info.get("name")
        }

        session.permanent = True

        return jsonify({
            "message": "GitHub OAuth login successful",
            "user": session["github_user"]
        })

    except Exception as e:
        return jsonify({
            "error": "GitHub OAuth failed",
            "details": str(e)
        }), 400



# =====================================
# 11. Protected GitHub Repositories API
# =====================================

@app.route("/api/github/repos", methods=["GET"])
@login_required("github")
def get_github_repositories():

    access_token = g.oauth_access_token

    try:
        response = requests.get(
            "https://api.github.com/user/repos",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"
            },
            params={
                "sort": "updated",
                "per_page": 20
            },
            timeout=TIMEOUT
        )

        if response.status_code == 401:
            return jsonify({
                "error": "GitHub access token is invalid or expired",
                "message": "Please obtain a new GitHub OAuth token"
            }), 401

        response.raise_for_status()

        repositories = response.json()

        return jsonify({
            "service": "GitHub Repositories API",
            "count": len(repositories),
            "repositories": [
                {
                    "name": repo.get("name"),
                    "full_name": repo.get("full_name"),
                    "private": repo.get("private"),
                    "html_url": repo.get("html_url"),
                    "description": repo.get("description")
                }
                for repo in repositories
            ]
        }), 200

    except requests.exceptions.RequestException as e:
        return jsonify({
            "error": "GitHub API error",
            "details": str(e)
        }), 502



# =====================================
# 12. Logout
# =====================================

@app.route("/auth/logout")
def logout():
    session.clear()

    return jsonify({
        "message": "Logged out successfully"
    })


# =====================================
# 13. Application startup
# =====================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )

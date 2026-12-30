# Copyright (C) 2023 Sebastien Rousseau.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
# implied.
#
# See the License for the specific language governing permissions and
# limitations under the License.

import csv
import html
import io
import json
import os
import sys
from datetime import UTC, datetime

# Run as a script (`python talkwave`, `python talkwave/frontend.py`), Python
# puts talkwave/ itself on sys.path, not the project root; add the root so
# the package imports below resolve the same way they do for an install.
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import flask
from flask import Response, jsonify, render_template, request

from talkwave.core import main

# Initialize a Flask app instance
app = flask.Flask(__name__)

# Set the data directory
app.config["DEBUG"] = True
# app.config["PROPAGATE_EXCEPTIONS"] = True

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "page_title": "TalkWave - An OpenAI Virtual Developer Bot",
        "skip_to_content": "Skip to main content",
        "nav_label": "Primary navigation",
        "language_label": "Language",
        "home": "Home",
        "hero_heading": "Get the help you need.",
        "hero_subtitle": "Ask TalkWave anything about software development.",
        "hero_body": (
            "TalkWave is an artificial intelligence virtual developer bot that "
            "assists you in your software development process."
        ),
        "start_chat": "Start chat",
        "new_chat": "New Chat",
        "chat_history": "Chat messages",
        "empty_history": "No messages yet. Submit a prompt to start the conversation.",
        "prompt_label": "Enter your prompt:",
        "prompt_placeholder": "Enter a prompt here",
        "model_label": "Select a model:",
        "max_tokens_label": "Maximum tokens:",
        "temperature_label": "Temperature:",
        "user_id_label": "User ID:",
        "stop_label": "Stop sequence:",
        "output_format_label": "Output format:",
        "submit_button": "Generate response",
        "sending_button": "Generating...",
        "download_button": "Download",
        "assistant_name": "TalkWave",
        "error_no_response": "Unable to get a response from the API.",
        "error_request_failed": "Request failed. Please try again.",
        "footer_text": "Copyright \u00a9 TalkWave 2023. All rights reserved.",
    },
    "fr": {
        "page_title": "TalkWave - Assistant virtuel OpenAI pour d\u00e9veloppeurs",
        "skip_to_content": "Aller au contenu principal",
        "nav_label": "Navigation principale",
        "language_label": "Langue",
        "home": "Accueil",
        "hero_heading": "Obtenez l'aide dont vous avez besoin.",
        "hero_subtitle": "Posez vos questions de d\u00e9veloppement logiciel \u00e0 TalkWave.",
        "hero_body": (
            "TalkWave est un assistant virtuel bas\u00e9 sur l'intelligence "
            "artificielle pour accompagner votre d\u00e9veloppement logiciel."
        ),
        "start_chat": "D\u00e9marrer le chat",
        "new_chat": "Nouvelle discussion",
        "chat_history": "Messages du chat",
        "empty_history": "Aucun message pour le moment. Envoyez un prompt pour commencer.",
        "prompt_label": "Votre prompt :",
        "prompt_placeholder": "Saisissez votre prompt ici",
        "model_label": "Mod\u00e8le :",
        "max_tokens_label": "Nombre maximal de jetons :",
        "temperature_label": "Temp\u00e9rature :",
        "user_id_label": "Identifiant utilisateur :",
        "stop_label": "S\u00e9quence d'arr\u00eat :",
        "output_format_label": "Format de sortie :",
        "submit_button": "G\u00e9n\u00e9rer la r\u00e9ponse",
        "sending_button": "G\u00e9n\u00e9ration...",
        "download_button": "T\u00e9l\u00e9charger",
        "assistant_name": "TalkWave",
        "error_no_response": "Impossible d'obtenir une r\u00e9ponse de l'API.",
        "error_request_failed": "La requ\u00eate a \u00e9chou\u00e9. Veuillez r\u00e9essayer.",
        "footer_text": "Copyright \u00a9 TalkWave 2023. Tous droits r\u00e9serv\u00e9s.",
    },
}

_DOWNLOAD_FORMATS: dict[str, tuple[str, str]] = {
    "json": ("json", "application/json"),
    "txt": ("txt", "text/plain"),
    "text": ("txt", "text/plain"),
    "md": ("md", "text/markdown"),
    "markdown": ("md", "text/markdown"),
    "csv": ("csv", "text/csv"),
    "html": ("html", "text/html"),
    "yaml": ("yaml", "application/x-yaml"),
    "yml": ("yaml", "application/x-yaml"),
}


def get_locale() -> str:
    """Return the active UI language code, defaulting to English."""
    requested = (
        (request.args.get("lang") or request.form.get("lang") or "en").strip().lower()
    )
    return requested if requested in TRANSLATIONS else "en"


def _wants_json() -> bool:
    """Return True when the caller prefers an AJAX JSON response."""
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return True
    accept = request.headers.get("Accept", "")
    return "application/json" in accept and "text/html" not in accept


def format_download_content(
    prompt: str,
    response: str,
    user_id: str,
    timestamp: str,
    output_format: str,
) -> tuple[str, str, str]:
    """Serialize a chat exchange into the requested downloadable format."""
    fmt_key = output_format.strip().lower()
    if fmt_key not in _DOWNLOAD_FORMATS:
        raise ValueError(f"Unsupported output format: {output_format}")

    ext, mimetype = _DOWNLOAD_FORMATS[fmt_key]
    filename = f"talkwave_response.{ext}"

    if ext == "json":
        content = json.dumps(
            {
                "timestamp": timestamp,
                "user_id": user_id,
                "prompt": prompt,
                "response": response,
            },
            indent=2,
        )
    elif ext == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["timestamp", "user_id", "prompt", "response"])
        writer.writerow([timestamp, user_id, prompt, response])
        content = buf.getvalue()
    elif ext == "md":
        content = (
            f"# TalkWave Response\n\n"
            f"- **Timestamp:** {timestamp}\n"
            f"- **User:** {user_id}\n\n"
            f"## Prompt\n\n{prompt}\n\n"
            f"## Response\n\n{response}\n"
        )
    elif ext == "html":
        content = (
            "<!DOCTYPE html>\n"
            '<html lang="en">\n'
            '<head><meta charset="utf-8" /><title>TalkWave Response</title></head>\n'
            "<body>\n"
            f'  <p><time datetime="{html.escape(timestamp)}">{html.escape(timestamp)}</time> '
            f"&mdash; <strong>{html.escape(user_id)}</strong></p>\n"
            f"  <h2>Prompt</h2>\n  <pre>{html.escape(prompt)}</pre>\n"
            f"  <h2>Response</h2>\n  <pre>{html.escape(response)}</pre>\n"
            "</body>\n"
            "</html>\n"
        )
    elif ext == "yaml":
        content = (
            f"timestamp: {json.dumps(timestamp)}\n"
            f"user_id: {json.dumps(user_id)}\n"
            f"prompt: {json.dumps(prompt)}\n"
            f"response: {json.dumps(response)}\n"
        )
    else:
        content = (
            f"Timestamp: {timestamp}\n"
            f"User: {user_id}\n"
            f"Prompt: {prompt}\n"
            f"Response:\n{response}\n"
        )

    return content, mimetype, filename


@app.route("/", methods=["GET", "POST"])
def index() -> str | Response | tuple[Response, int]:
    """
    Handle GET and POST requests for the single-page chat frontend.

    Supports both full-page form submissions and in-page AJAX JSON requests.
    """
    lang = get_locale()
    t = TRANSLATIONS[lang]

    if request.method == "POST":
        model = int(request.form.get("model", 1))
        prompt = request.form["prompt"]
        max_tokens = int(request.form.get("max_tokens", 50))
        temperature = float(request.form.get("temperature", 0.5))
        user_id = str(request.form.get("user_id", "example_user"))
        rate_limit_seconds = int(request.form.get("rate_limit_seconds", 5))
        stop = str(request.form.get("stop", None))
        output_format = str(request.form.get("output_format", "json"))
        timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        response = main(
            model,
            prompt,
            max_tokens,
            temperature,
            user_id,
            rate_limit_seconds,
            stop,
            output_format,
        )

        if _wants_json():
            payload = {
                "prompt": prompt,
                "response": response,
                "user_id": user_id,
                "timestamp": timestamp,
                "output_format": output_format,
            }
            if response is None:
                return jsonify({**payload, "error": t["error_no_response"]}), 502
            return jsonify(payload)

        return render_template(
            "index.html",
            response=response,
            prompt=prompt,
            user_id=user_id,
            timestamp=timestamp,
            output_format=output_format,
            lang=lang,
            t=t,
            supported_languages=list(TRANSLATIONS),
        )

    return render_template(
        "index.html",
        user_id="example_user",
        output_format="json",
        lang=lang,
        t=t,
        supported_languages=list(TRANSLATIONS),
    )


@app.route("/download", methods=["POST"])
def download() -> Response | tuple[str, int]:
    """Download a chat response formatted in the user's preferred format."""
    data = request.get_json(silent=True) or request.form
    prompt = str(data.get("prompt", ""))
    response = str(data.get("response", ""))
    user_id = str(data.get("user_id", "example_user"))
    timestamp = str(
        data.get("timestamp") or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    output_format = str(data.get("output_format", "json"))

    try:
        content, mimetype, filename = format_download_content(
            prompt, response, user_id, timestamp, output_format
        )
    except ValueError:
        return ("Unsupported output format", 400)

    return Response(
        content,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


if __name__ == "__main__":
    """
    This block of code starts the Flask app if the script is run as the
    main module.

    Returns:
        None.
    """
    app.run()

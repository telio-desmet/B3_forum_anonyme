import os

import requests
from flask import Flask, render_template, request

app = Flask(__name__)

API_URL = os.getenv("API_URL", "http://api:8000")


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    success = None
    author = ""
    content = ""

    if request.method == "POST":
        author = request.form.get("author", "").strip()
        content = request.form.get("content", "").strip()

        if not author or not content:
            error = "Le pseudo et le message sont obligatoires."
        else:
            try:
                response = requests.post(
                    f"{API_URL}/messages",
                    json={"author": author, "content": content},
                    timeout=5,
                )
                if response.status_code == 201:
                    success = "Message envoyé avec succès."
                    author = ""
                    content = ""
                else:
                    detail = response.json().get("detail", response.text)
                    error = f"Erreur API ({response.status_code}) : {detail}"
            except requests.RequestException as exc:
                error = f"Impossible de contacter l'API : {exc}"

    return render_template(
        "index.html",
        error=error,
        success=success,
        author=author,
        content=content,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)

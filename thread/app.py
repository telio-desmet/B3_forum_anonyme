import os

import requests
from flask import Flask, render_template

app = Flask(__name__)

API_URL = os.getenv("API_URL", "http://api:8000")


@app.get("/")
def index():
    messages = []
    error = None

    try:
        response = requests.get(f"{API_URL}/messages", timeout=5)
        response.raise_for_status()
        messages = response.json()
    except requests.RequestException as exc:
        error = f"Impossible de récupérer les messages: {exc}"

    return render_template("index.html", messages=messages, error=error)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=80)

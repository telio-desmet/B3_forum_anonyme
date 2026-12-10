FROM python:3.12-slim

# Dossier de travail dans le conteneur
WORKDIR /app

# On installe les dépendances d'abord pour profiter du cache Docker
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# On copie le code de l'API
COPY main.py .

# Port d'écoute interne de l'API (non publié sur l'hôte dans docker-compose)
EXPOSE 8000

# Démarrage du serveur FastAPI
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

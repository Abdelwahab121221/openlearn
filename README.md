# OpenLearn

OpenLearn is a web application that helps developers learn source code with AI explanations adapted to beginner, intermediate, or professional levels.

## Features in this MVP

- Analyze uploaded repository archives
- Load public GitHub repositories by URL
- Browse detected source files
- Generate explanations for a selected file
- Ask follow-up questions with a selected learning level

## Run the web app

```powershell
npm install
npm run dev
```

Open `http://localhost:3000`.

## Run the API

```powershell
cd api
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Set `OPENAI_API_KEY` in `api/.env` to enable AI-generated explanations. Without a key, the API provides a useful local fallback.

For production, deploy the Next.js frontend and FastAPI API separately and set `NEXT_PUBLIC_API_URL` to the API origin.

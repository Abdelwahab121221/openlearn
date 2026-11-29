from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="OpenLearn API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SOURCE_EXTENSIONS = {
    ".js", ".jsx", ".ts", ".tsx", ".py", ".java", ".c", ".cpp", ".h",
    ".cs", ".go", ".rs", ".php", ".rb", ".swift", ".kt", ".html", ".css",
    ".json", ".md", ".yml", ".yaml",
}
SKIPPED_PARTS = {"node_modules", ".git", ".next", "dist", "build", "__pycache__", "venv", ".venv"}


class RepoRequest(BaseModel):
    url: str


class ExplainRequest(BaseModel):
    code: str
    file_name: str
    level: Literal["beginner", "intermediate", "professional"] = "beginner"
    question: str | None = None


def repo_from_zip(upload: UploadFile) -> tuple[dict, list[dict]]:
    temp_dir = Path(tempfile.mkdtemp(prefix="openlearn-"))
    archive = temp_dir / "repo.zip"
    with archive.open("wb") as target:
        shutil.copyfileobj(upload.file, target)
    try:
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(temp_dir)
    except zipfile.BadZipFile as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid ZIP archive.") from exc
    return scan_repository(temp_dir)


def scan_repository(root: Path) -> tuple[dict, list[dict]]:
    files: list[dict] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or any(part in SKIPPED_PARTS for part in path.parts):
            continue
        if path.suffix.lower() not in SOURCE_EXTENSIONS:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        relative = path.relative_to(root).as_posix()
        files.append({"path": relative, "content": content[:100_000], "lines": content.count("\n") + 1})
        if len(files) >= 300:
            break
    repo_name = root.name
    return {"name": repo_name, "fileCount": len(files)}, files


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/repositories/upload")
async def upload_repository(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a ZIP archive.")
    metadata, files = repo_from_zip(file)
    if not files:
        raise HTTPException(status_code=400, detail="No supported source files found in the archive.")
    return {"repository": metadata, "files": files}


@app.post("/repositories/github")
async def load_github(request: RepoRequest):
    url = request.url.strip()
    if "github.com" not in url:
        raise HTTPException(status_code=400, detail="Please provide a public GitHub repository URL.")
    parts = [part for part in url.rstrip("/").split("/") if part]
    try:
        owner, repo = parts[-2], parts[-1]
    except IndexError as exc:
        raise HTTPException(status_code=400, detail="Invalid GitHub repository URL.") from exc
    if repo.endswith(".git"):
        repo = repo[:-4]
    archive_url = f"https://github.com/{owner}/{repo}/archive/refs/heads/main.zip"
    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        response = await client.get(archive_url)
    if response.status_code == 404:
        archive_url = f"https://github.com/{owner}/{repo}/archive/refs/heads/master.zip"
        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            response = await client.get(archive_url)
    if response.status_code != 200:
        raise HTTPException(status_code=400, detail="Repository not found or is not public.")
    temp_dir = Path(tempfile.mkdtemp(prefix="openlearn-"))
    archive = temp_dir / "repo.zip"
    archive.write_bytes(response.content)
    try:
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(temp_dir)
    except zipfile.BadZipFile as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="Could not download a repository archive.") from exc
    extracted = next((path for path in temp_dir.iterdir() if path.is_dir()), temp_dir)
    metadata, files = scan_repository(extracted)
    if not files:
        raise HTTPException(status_code=400, detail="No supported source files found in the repository.")
    return {"repository": metadata, "files": files}


def fallback_explanation(payload: ExplainRequest) -> str:
    level = payload.level
    code = payload.code.strip()
    first_line = code.splitlines()[0] if code else "No code provided"
    if level == "beginner":
        return (
            f"This file, {payload.file_name}, is a good place to start with the file's first declaration: "
            f"`{first_line[:160]}`. Read it from top to bottom. Identify imports, variables, functions, "
            "and calls. For each symbol, ask: 'What value or behavior does this give me?' "
            "Try changing one small value or function argument and observe the result."
        )
    if level == "intermediate":
        return (
            f"{payload.file_name} should be understood by mapping its responsibilities and data flow. "
            f"Start with `{first_line[:160]}`. Trace inputs into functions, identify side effects, and "
            "find the returned values or state mutations that connect this file to the wider system."
        )
    return (
        f"For a professional review of {payload.file_name}, evaluate responsibility boundaries, "
        "coupling, error handling, testability, and edge cases. Trace the major data flow, inspect "
        "performance-sensitive operations, and verify that names and module boundaries communicate intent."
    )


@app.post("/explain")
async def explain(payload: ExplainRequest):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        answer = fallback_explanation(payload)
        if payload.question:
            answer += f"\n\nRegarding your question: \"{payload.question}\" — inspect the relevant symbol "
            answer += "and trace what data it receives, what it changes, and what it returns."
        return {"answer": answer, "provider": "local-fallback"}

    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    level_prompts = {
        "beginner": "Explain clearly for a beginner. Define unfamiliar terms and use a small example.",
        "intermediate": "Explain for an intermediate developer. Cover data flow, responsibilities, and tradeoffs.",
        "professional": "Explain for a professional engineer. Cover architecture, edge cases, complexity, testing, and risks.",
    }
    question = f"\n\nUser question: {payload.question}" if payload.question else ""
    prompt = (
        f"{level_prompts[payload.level]} Analyze the source file {payload.file_name}.\n\n"
        f"Source:\n```text\n{payload.code[:50_000]}\n```{question}"
    )
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are an expert source-code tutor. Be accurate, practical, and concise."},
                    {"role": "user", "content": prompt},
                ],
            },
        )
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail="The AI provider could not process the request.")
    answer = response.json()["choices"][0]["message"]["content"]
    return {"answer": answer, "provider": model}

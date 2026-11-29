"use client";

import { FormEvent, useEffect, useState } from "react";

type Level = "beginner" | "intermediate" | "professional";

type SourceFile = {
  path: string;
  content: string;
  lines: number;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function Home() {
  const [files, setFiles] = useState<SourceFile[]>([]);
  const [selectedPath, setSelectedPath] = useState("");
  const [repositoryName, setRepositoryName] = useState("");
  const [githubUrl, setGithubUrl] = useState("");
  const [level, setLevel] = useState<Level>("beginner");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [loading, setLoading] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`${API_URL}/health`).catch(() => undefined);
  }, []);

  const selectedFile = files.find((file) => file.path === selectedPath);

  async function loadFiles(result: { repository: { name: string }; files: SourceFile[] }) {
    setFiles(result.files);
    setRepositoryName(result.repository.name);
    setSelectedPath(result.files[0]?.path ?? "");
    setAnswer("");
  }

  async function uploadRepository(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = event.currentTarget.elements.namedItem("archive") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) {
      setError("Choose a repository ZIP file.");
      return;
    }
    setLoading("upload");
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      const response = await fetch(`${API_URL}/repositories/upload`, { method: "POST", body: form });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail ?? "Could not analyze the archive.");
      await loadFiles(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not upload the repository.");
    } finally {
      setLoading("");
    }
  }

  async function loadGitHubRepository(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!githubUrl.trim()) {
      setError("Enter a public GitHub repository URL.");
      return;
    }
    setLoading("github");
    setError("");
    try {
      const response = await fetch(`${API_URL}/repositories/github`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: githubUrl }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail ?? "Could not load the repository.");
      await loadFiles(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load the repository.");
    } finally {
      setLoading("");
    }
  }

  async function explainCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile) {
      setError("Select a source file first.");
      return;
    }
    setLoading("explain");
    setError("");
    try {
      const response = await fetch(`${API_URL}/explain`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code: selectedFile.content,
          file_name: selectedFile.path,
          level,
          question: question.trim() || null,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail ?? "Could not explain this file.");
      setAnswer(result.answer);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not explain this file.");
    } finally {
      setLoading("");
    }
  }

  return (
    <main>
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">O</span>
          <span>OpenLearn</span>
        </div>
        <span className="status"><i /> API ready</span>
      </header>

      <section className="shell">
        <aside className="sidebar">
          <div className="panel-section">
            <p className="eyebrow">Repository</p>
            <form onSubmit={uploadRepository} className="stack">
              <label className="upload">
                <input name="archive" type="file" accept=".zip,application/zip" />
                <span>Choose ZIP</span>
              </label>
              <button className="secondary" type="submit" disabled={loading === "upload"}>
                {loading === "upload" ? "Loading..." : "Upload repository"}
              </button>
            </form>
          </div>

          <div className="panel-section">
            <p className="eyebrow">GitHub</p>
            <form onSubmit={loadGitHubRepository} className="stack">
              <input
                className="text-input"
                value={githubUrl}
                onChange={(event) => setGithubUrl(event.target.value)}
                placeholder="github.com/user/repository"
              />
              <button className="secondary" type="submit" disabled={loading === "github"}>
                {loading === "github" ? "Loading..." : "Load public repository"}
              </button>
            </form>
          </div>

          <div className="file-heading">
            <p className="eyebrow">Explorer</p>
            {repositoryName && <span>{repositoryName}</span>}
          </div>
          <nav className="file-list" aria-label="Source files">
            {files.map((file) => (
              <button
                key={file.path}
                className={file.path === selectedPath ? "file active" : "file"}
                onClick={() => {
                  setSelectedPath(file.path);
                  setAnswer("");
                  setError("");
                }}
              >
                <span>{file.path.split("/").pop()}</span>
                <small>{file.lines} lines</small>
              </button>
            ))}
            {!files.length && <p className="empty">Load a repository to explore source files.</p>}
          </nav>
        </aside>

        <div className="workspace">
          {selectedFile ? (
            <>
              <div className="workspace-header">
                <div>
                  <p className="eyebrow">Current file</p>
                  <h1>{selectedFile.path}</h1>
                </div>
                <label className="level-control">
                  Learning level
                  <select value={level} onChange={(event) => setLevel(event.target.value as Level)}>
                    <option value="beginner">Beginner</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="professional">Professional</option>
                  </select>
                </label>
              </div>

              <div className="content-grid">
                <article className="code-panel">
                  <div className="code-toolbar"><span>Source</span><small>{selectedFile.lines} lines</small></div>
                  <pre><code>{selectedFile.content}</code></pre>
                </article>

                <aside className="assistant">
                  <div className="assistant-heading">
                    <div>
                      <p className="eyebrow">AI tutor</p>
                      <h2>Understand this code</h2>
                    </div>
                  </div>
                  {answer ? (
                    <div className="answer">{answer}</div>
                  ) : (
                    <div className="answer-placeholder">
                      Ask for a walkthrough or request a focused explanation.
                    </div>
                  )}
                  <form onSubmit={explainCode} className="question-form">
                    <input
                      value={question}
                      onChange={(event) => setQuestion(event.target.value)}
                      placeholder="Ask a question about this file..."
                      aria-label="Question"
                    />
                    <button type="submit" disabled={loading === "explain"}>
                      {loading === "explain" ? "Thinking..." : "Explain"}
                    </button>
                  </form>
                </aside>
              </div>
            </>
          ) : (
            <div className="welcome">
              <span className="welcome-mark">O</span>
              <h1>Learn code from real projects</h1>
              <p>Upload a ZIP or load a public GitHub repository. OpenLearn will guide you through the source at your level.</p>
            </div>
          )}
        </div>
      </section>
      {error && <div className="error" role="alert">{error}</div>}
    </main>
  );
}

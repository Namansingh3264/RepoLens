import os
import posixpath
from typing import List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.repository import Repository, RepoFile
from app.services.llm_provider import LLMProvider
from app.config import settings

class GraphService:
    @staticmethod
    async def build_dependency_graph(repo_id: str, db: AsyncSession) -> Dict[str, Any]:
        """Builds interactive node-edge dependency graph from stored file metadata"""
        result = await db.execute(select(RepoFile).where(RepoFile.repo_id == repo_id))
        files = result.scalars().all()

        nodes: List[Dict[str, Any]] = []
        edges: List[Dict[str, Any]] = []

        file_paths = {f.file_path for f in files}

        for f in files:
            nodes.append({
                "id": f.file_path,
                "label": os.path.basename(f.file_path),
                "language": f.language or "text",
                "line_count": f.line_count,
                "type": "file"
            })

            # Check imports
            for imp in (f.imports or []):
                parent = posixpath.dirname(f.file_path)
                if f.language in ("javascript", "typescript"):
                    if not imp.startswith("."):
                        continue
                    base = posixpath.normpath(posixpath.join(parent, imp))
                    candidates = [base, *(base + ext for ext in (".js", ".jsx", ".ts", ".tsx")),
                                  *(base + "/index" + ext for ext in (".js", ".jsx", ".ts", ".tsx"))]
                else:
                    dots = len(imp) - len(imp.lstrip("."))
                    module = imp.lstrip(".").replace(".", "/")
                    base = posixpath.normpath(posixpath.join(parent, "../" * max(0, dots - 1), module)) if dots else module
                    candidates = [base + ".py", base + "/__init__.py"]
                    if not dots and not any(path in file_paths for path in candidates):
                        matches = [path for path in file_paths if any(path.endswith("/" + name) for name in candidates)]
                        candidates = matches if len(matches) == 1 else []
                matched_target = next((path for path in candidates if path in file_paths), None)
                if matched_target and matched_target != f.file_path:
                    edges.append({
                        "source": f.file_path,
                        "target": matched_target,
                        "type": "imports"
                    })

        return {"nodes": nodes, "edges": edges}

    @staticmethod
    async def generate_readme_and_onboarding(repo: Repository, db: AsyncSession) -> Dict[str, str]:
        """Auto-generates a comprehensive, production-grade technical README & architecture guide"""
        result = await db.execute(select(RepoFile).where(RepoFile.repo_id == repo.id).order_by(RepoFile.line_count.desc()))
        files = result.scalars().all()

        # Categorize files by extension/type
        categories: Dict[str, List[RepoFile]] = {}
        for f in files:
            ext = os.path.splitext(f.file_path)[1].lower() or "other"
            categories.setdefault(ext, []).append(f)

        # File summary table
        file_table_rows = []
        for f in files[:25]:
            imports_summary = ", ".join(f.imports[:3]) if f.imports else "None"
            file_table_rows.append(f"| `{f.file_path}` | {f.language or 'text'} | {f.line_count} | {imports_summary} |")

        file_table = (
            "| File Path | Language | Lines | Key Imports |\n"
            "| :--- | :--- | :--- | :--- |\n" +
            "\n".join(file_table_rows)
        )

        prompt = (
            f"Generate a rigorous, professional, enterprise-grade software architecture document and README for the repository '{repo.name}'.\n\n"
            f"Repository Summary:\n"
            f"- Total Files: {repo.total_files}\n"
            f"- Total Chunks: {repo.total_chunks}\n"
            f"- Source: {repo.source_type}\n\n"
            f"Key Code Files:\n{file_table}\n\n"
            f"RULES:\n"
            f"1. Absolutely DO NOT include any emojis.\n"
            f"2. Structure with:\n"
            f"   - 1. Executive Project Summary\n"
            f"   - 2. System Architecture & Component Design\n"
            f"   - 3. Module & Directory Breakdown\n"
            f"   - 4. Data Flow & Execution Path\n"
            f"   - 5. Prerequisites & Local Setup Guide\n"
            f"   - 6. Security, Testing & Maintenance"
        )

        full_readme = ""
        if settings.LLM_PROVIDER in {"gemini", "groq", "ollama"}:
            try:
                async for token in LLMProvider.stream_completion(prompt=prompt, system_prompt="You are a Principal Software Architect writing comprehensive engineering documentation without emojis."):
                    full_readme += token
            except Exception:
                full_readme = ""

        # Comprehensive fallback template if LLM is not active
        if not full_readme.strip():
            lang_breakdown = ", ".join([f"{k} ({len(v)} files)" for k, v in categories.items()])

            full_readme = f"""# {repo.name}

## Repository inventory

{repo.total_files} indexed files and {repo.total_chunks} searchable chunks.
File formats: {lang_breakdown}.

{file_table}

## Exploring the code

Open a file in the source viewer to inspect its implementation. The Architecture
tab shows import relationships that could be resolved inside this repository.
"""

        return {
            "readme_markdown": full_readme,
            "onboarding_guide": "Refer to the generated technical document above for architecture and setup details."
        }

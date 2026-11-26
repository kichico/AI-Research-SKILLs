#!/usr/bin/env python3
"""AI-Research-SKILLs の fork を router skill 1 つにまとめて各エージェントへ配る。

常に context に載るのは `ai-research-router` の説明文だけにして、
個々の skill は router からカテゴリ → skill の順に必要な分だけ開かせる。

配置先（いずれも `<root>/ai-research-router/`）:

- Claude Code: ~/.claude/skills/
- Codex:       ~/.agents/skills/
- Antigravity: ~/.gemini/config/skills/（App と CLI の両方が読む）

router の中身:

    ai-research-router/
      SKILL.md                 # 入口（カテゴリ一覧と手順）
      categories/<cat>.md      # カテゴリごとの skill 一覧と説明
      library/<repo のパス>/   # skill 本体（fork と同じ相対パス。SKILL.md は _SKILL.md に改名）

library を fork と同じ構成にしているのは、autoresearch などが
`21-research-ideation/` のようにリポジトリ内のパスで他の skill を参照するため。

使い方:
    sync-ai-research-skills            # fork を pull して同期
    sync-ai-research-skills --no-pull  # pull せずに同期

管理対象は各ディレクトリの .ai-research-skills-manifest.json に記録し、
以前このスクリプトが置いたものだけを入れ替える（他の skill には触らない）。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

REPO_URL = "https://github.com/kichico/AI-Research-SKILLs.git"
REPO_DIR = Path.home() / ".local/share/ai-research-skills/repo"
ROUTER = "ai-research-router"

# None なら marketplace.json の全カテゴリ。絞るときは plugin 名のリストにする
CATEGORIES: list[str] | None = None

TARGETS = {
    "claude": Path.home() / ".claude/skills",
    "codex": Path.home() / ".agents/skills",
    "antigravity": Path.home() / ".gemini/config/skills",
}

MANIFEST = ".ai-research-skills-manifest.json"
INNER_SKILL_FILE = "_SKILL.md"
IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "node_modules", ".ipynb_checkpoints", ".DS_Store"
)

ROUTER_DESCRIPTION = (
    "Router for the AI-Research-SKILLs library (23 categories). "
    "Use it whenever a task involves LLM or deep-learning engineering or research: "
    "fine-tuning (LoRA/QLoRA, PEFT, Unsloth, Axolotl), quantization (bitsandbytes, GPTQ, AWQ, GGUF), "
    "FlashAttention and training recipes, inference serving (vLLM, SGLang, llama.cpp, TensorRT-LLM), "
    "tokenizers, distillation, model merging, long context, post-training and RL (TRL, GRPO, DPO), "
    "distributed training (DeepSpeed, FSDP, Accelerate), interpretability, LLM evaluation, "
    "RAG and embeddings, agents, structured output, multimodal models, MLOps tracking, "
    "research ideation, autonomous research loops, and ML paper writing. "
    "Open this router first, then load only the one or two skills it points to."
)


def update_repo(pull: bool) -> None:
    """fork を clone（初回）または pull する。"""
    if not REPO_DIR.exists():
        REPO_DIR.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth", "1", "-q", REPO_URL, str(REPO_DIR)], check=True
        )
    elif pull:
        subprocess.run(["git", "-C", str(REPO_DIR), "pull", "--ff-only", "-q"], check=True)


def frontmatter(skill_dir: Path) -> dict:
    """SKILL.md の YAML frontmatter を読む。"""
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"frontmatter がない: {skill_dir}")
    return yaml.safe_load(text.split("---", 2)[1])


def load_plugins() -> list[dict]:
    """対象カテゴリの plugin 定義を marketplace.json の順で返す。"""
    data = json.loads((REPO_DIR / ".claude-plugin/marketplace.json").read_text())
    plugins = data["plugins"]
    if CATEGORIES is not None:
        names = {p["name"] for p in plugins}
        missing = set(CATEGORIES) - names
        if missing:
            raise ValueError(f"marketplace.json にないカテゴリ: {sorted(missing)}")
        plugins = [p for p in plugins if p["name"] in CATEGORIES]

    # marketplace.json に載り漏れた skill（例: 13-mlops/swanlab）を、
    # 同じカテゴリフォルダを使う plugin に足す
    by_top = {}
    for p in plugins:
        p["skills"] = [Path(r).as_posix().removeprefix("./") for r in p["skills"]]
        for rel in p["skills"]:
            by_top.setdefault(rel.split("/")[0], p)
    listed = {rel for p in plugins for rel in p["skills"]}
    for md in sorted(REPO_DIR.glob("*/*/SKILL.md")):
        rel = md.parent.relative_to(REPO_DIR).as_posix()
        top = rel.split("/")[0]
        if rel not in listed and top in by_top:
            by_top[top]["skills"].append(rel)
            print(f"marketplace.json に未掲載の skill を追加: {rel}")
    return plugins


def build_router(dest: Path) -> int:
    """router skill を dest に組み立て、収録した skill 数を返す。"""
    plugins = load_plugins()
    (dest / "categories").mkdir(parents=True)
    seen: set[str] = set()
    rows: list[str] = []

    for plugin in plugins:
        cat = plugin["name"]
        lines = [
            f"# {cat}",
            "",
            plugin.get("description", "").strip(),
            "",
            f"Open the `{INNER_SKILL_FILE}` of the skill that matches the task, then follow it.",
            "",
            "| Skill | Path | When to use |",
            "| --- | --- | --- |",
        ]
        for rel in plugin["skills"]:
            rel_path = Path(rel)
            src = REPO_DIR / rel_path
            meta = frontmatter(src)
            name = str(meta["name"])
            if name in seen:
                raise ValueError(f"skill 名が重複: {name}")
            seen.add(name)
            lib_dir = dest / "library" / rel_path
            shutil.copytree(src, lib_dir, ignore=IGNORE)
            # Codex は skill ディレクトリを再帰的に走査して SKILL.md を全部登録するため、
            # 中の SKILL.md は別名にして個別の skill として見えないようにする
            for md in lib_dir.rglob("SKILL.md"):
                md.rename(md.with_name(INNER_SKILL_FILE))
            desc = " ".join(str(meta.get("description", "")).split()).replace("|", "/")
            lines.append(
                f"| `{name}` | `../library/{rel_path.as_posix()}/{INNER_SKILL_FILE}` | {desc} |"
            )
        (dest / "categories" / f"{cat}.md").write_text("\n".join(lines) + "\n")
        first = plugin.get("description", "").strip().split(". ")[0].rstrip(".")
        rows.append(
            f"| [{cat}](categories/{cat}.md) | {len(plugin['skills'])} | {first.replace('|', '/')} |"
        )

    body = [
        "---",
        f"name: {ROUTER}",
        f"description: {json.dumps(ROUTER_DESCRIPTION)}",
        "---",
        "",
        "# AI-Research-SKILLs router",
        "",
        f"This router indexes {len(seen)} skills from the AI-Research-SKILLs library "
        "(fork: kichico/AI-Research-SKILLs). The skills themselves live under `library/` "
        "and are not registered individually, so open them through this router.",
        "",
        "## Procedure",
        "",
        "1. Pick the one or two categories below that match the task.",
        "2. Read `categories/<category>.md` and choose the skill whose description fits.",
        f"3. Open that skill's `{INNER_SKILL_FILE}` (path is relative to the category file) and follow it.",
        f"   Each skill's `SKILL.md` was renamed to `{INNER_SKILL_FILE}` so that agents do not register",
        f"   it as a separate skill; when a skill's text says `SKILL.md`, read `{INNER_SKILL_FILE}`.",
        "   Paths inside a skill (`references/...`, `scripts/...`) are relative to that skill's folder.",
        "   When a skill mentions another one by repository path (for example `21-research-ideation/`),",
        "   look for it under `library/`.",
        "4. Load only what the task needs. Do not open every skill in a category.",
        "",
        "## Precedence",
        "",
        "Project instructions (CLAUDE.md, AGENTS.md, and the user's rules) override these skills. "
        "In particular, keep the project's package manager (for example `uv` instead of `pip`), "
        "evaluation protocol, and compute or submission constraints, and do not adopt a skill's "
        "\"never stop / run autonomously\" style unless the user asks for it.",
        "",
        "## Categories",
        "",
        "| Category | Skills | Covers |",
        "| --- | ---: | --- |",
        *rows,
        "",
    ]
    (dest / "SKILL.md").write_text("\n".join(body))
    return len(seen)


def sync_target(label: str, root: Path, built: Path) -> None:
    """1 つの skill ディレクトリへ router を配置し、旧形式の skill を片付ける。"""
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / MANIFEST
    previous: set[str] = set()
    if manifest_path.exists():
        previous = set(json.loads(manifest_path.read_text()))

    dst = root / ROUTER
    if (dst.exists() or dst.is_symlink()) and ROUTER not in previous:
        print(f"[{label}] skip（既存の別 skill と同名）: {dst}", file=sys.stderr)
        return
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(built, dst)

    for stale in previous - {ROUTER}:
        target = root / stale
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
            print(f"[{label}] 削除（旧形式）: {target}")

    manifest_path.write_text(json.dumps([ROUTER], indent=2) + "\n")
    print(f"[{label}] {dst}")


def main() -> None:
    update_repo(pull="--no-pull" not in sys.argv)
    with tempfile.TemporaryDirectory() as tmp:
        built = Path(tmp) / ROUTER
        n = build_router(built)
        print(f"router を作成: {n} skill")
        for label, root in TARGETS.items():
            sync_target(label, root, built)


if __name__ == "__main__":
    main()

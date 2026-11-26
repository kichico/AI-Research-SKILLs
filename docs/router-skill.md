# Router skill（fork 独自）

この fork では、全 skill を 1 つの router skill `ai-research-router` にまとめて
Claude Code・Codex・Antigravity へ配る。常に context に載るのは router の説明文だけで、
個々の skill は router → カテゴリ表 → skill の順に必要な分だけ開く。

## 使い方

```bash
python3 scripts/sync-router-skill.py            # fork を pull してから同期
python3 scripts/sync-router-skill.py --no-pull  # pull せずに同期
```

fork を `~/.local/share/ai-research-skills/repo` に clone し、次の場所へ
`ai-research-router/` を置く（PyYAML が必要）。

| エージェント | 置き場所 |
| --- | --- |
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.agents/skills/` |
| Antigravity（App・CLI） | `~/.gemini/config/skills/` |

## 生成されるもの

```
ai-research-router/
  SKILL.md                            # 入口（カテゴリ一覧と手順）
  categories/<cat>.md                 # カテゴリごとの skill 一覧と説明
  library/<NN-cat>/<skill>/_SKILL.md  # skill 本体（このリポジトリと同じ相対パス）
```

- カテゴリは `.claude-plugin/marketplace.json` の plugin 定義を使う。そこに載っていない
  skill（例: `13-mlops/swanlab`）も、同じカテゴリフォルダにあれば拾う
- 中の `SKILL.md` は `_SKILL.md` に改名する。Codex は skill フォルダの中を再帰的に走査して
  `SKILL.md` をすべて個別の skill として登録するため
- `library/` をリポジトリと同じ構成にするのは、autoresearch などが `21-research-ideation/`
  のようなリポジトリ内パスで他の skill を参照するため
- 各配置先の `.ai-research-skills-manifest.json` に管理対象を記録し、このスクリプトが
  置いたものだけを入れ替える
- カテゴリを絞るときはスクリプトの `CATEGORIES` を変える

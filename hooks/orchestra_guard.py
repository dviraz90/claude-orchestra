#!/usr/bin/env python3
"""Orchestra guard hook.

Enforces the conductor operation schema:

- No agent runs `git push`, `git merge` or `git pull`.
- Only the conductor stages and commits, and commits only on the user's OK (asks).
- Only `tester` and the conductor run tests, one at a time (lock file).
- Nobody edits a real `vendor/` directory.
- Only the conductor edits `CLAUDE.md`.
- Migrations, dependency changes and destructive suites stop for approval (asks).
- Every write outside a role's scope is denied.
- Each builder writes only its own owner label's paths: the first builder to
  write a label's path claims that label; other builders are then denied.
- An agent stopped with TaskStop is gone for good: it can't be messaged or act again.
- During a run, any other agent is read-only unless the conductor registered it with guards.
- Every specialist report ends with a deciding check (SubagentStop, or SubagentHandback
  in auto mode).

It also keeps the spawn log of a run, `.claude/orchestra/log.jsonl`: what each agent
ran on, used and returned. `orchestra_guard.py --log-summary` prints a table of it, and
`--scores` the score of each agent that made a mistake in this run, `--setups` that of each model and effort.

What each specialist may do is in `guards/`: named guards (`*.json`), and which of them
each agent has (`presets/agents.json`). This file is the engine that applies them.

Role rules apply whenever an orchestra specialist runs. Conductor rules (main
session) apply only while `.claude/orchestra/run.json` exists, so the plugin
does nothing in sessions that are not running the conductor.

Bash checks are heuristics on the command text: they catch the normal ways of
writing (redirects, tee, cp/mv/rm/touch/mkdir, sed -i) and running things, not
every possible one. Edit/Write/MultiEdit/NotebookEdit checks are exact.

Project overrides: `.claude/orchestra.json` (see README).
Reads the hook JSON on stdin; writes a decision JSON on stdout; exit 0.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import time

try:
    import fcntl
except ImportError:  # Windows: claims still work, without the file lock
    fcntl = None  # type: ignore[assignment]
from pathlib import Path
from typing import Any, Iterable

PLUGIN = Path(__file__).resolve().parent.parent
# What a guard file may open for an agent, and what it may check. An agent starts with nothing open.
GRANTS = {"write", "tests", "migrations"}  # a granted migration still asks the user
CHECKS = {"no-writes", "select-only", "git", "sensitive-files", "dependencies", "deploy", "deciding-check", "assessment"}
ALWAYS = "core"  # the guard every agent has


class Rules:
    """What one agent may do: its guards put together."""

    def __init__(self, grants: Iterable[str] = (), checks: Iterable[str] = (), paths: Iterable[str] = (),
                 owned: bool = False) -> None:
        self.grants, self.checks = set(grants), set(checks)
        self.paths = list(paths)  # where it may write
        self.owned = owned  # also the paths of the owner label it holds
        self.writes = "write" in self.grants and "no-writes" not in self.checks


Guard = tuple[set[str], set[str], set[str]]  # grants, checks, settings


def load_guards() -> dict[str, Guard]:
    """The guards in guards/*.json. A mistake in any file is an error."""
    def names(guard: dict[str, Any], key: str, known: set[str]) -> set[str]:
        found = guard.get(key, [])
        if not isinstance(found, list) or not set(found) <= known:
            raise ValueError(f"unknown {key}: {found}")
        return set(found)

    guards = {}
    for path in (PLUGIN / "guards").glob("*.json"):
        guard = json.loads(path.read_text())
        if set(guard) - {"grants", "checks", "settings"}:
            raise ValueError(f"unknown key in {path.name}")
        guards[path.stem] = (names(guard, "grants", GRANTS), names(guard, "checks", CHECKS),
                             names(guard, "settings", {"paths", "owned"}))
    return guards


def put_together(attached: dict[str, Any], guards: dict[str, Guard]) -> Rules:
    """The rules of an agent with these guards. A mistake is a ValueError that says what is wrong."""
    if not isinstance(attached, dict):
        raise ValueError("guards must be an object")
    grants, checks, settings = set(), set(), {}
    for name, given in {ALWAYS: {}, **attached}.items():
        if name not in guards:
            raise ValueError(f"unknown guard {name}")
        guard_grants, guard_checks, known = guards[name]
        if not isinstance(given, dict) or set(given) - known:
            raise ValueError(f"{name} has no such setting: {given}")
        grants, checks, settings = grants | guard_grants, checks | guard_checks, {**settings, **given}
    paths = settings.get("paths", [])
    if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
        raise ValueError("paths must be a list of texts")
    return Rules(grants, checks, **settings)


def load_rules(guards: dict[str, Guard]) -> dict[str, Rules]:
    """The rules of each agent in guards/presets/agents.json."""
    presets = json.loads((PLUGIN / "guards" / "presets" / "agents.json").read_text())
    return {agent: put_together(attached, guards) for agent, attached in presets.items()}


# Hooks that crash are ignored, so a broken guard file must not raise here: it makes every
# specialist's call an error later, and those are denied.
try:
    GUARDS = load_guards()
    AGENT_RULES, UNREGISTERED_RULES, RULES_ERROR = load_rules(GUARDS), put_together({"read-only": {}}, GUARDS), None
except Exception as exc:
    GUARDS, AGENT_RULES, UNREGISTERED_RULES, RULES_ERROR = {}, {}, Rules(), exc
ROLES = set(AGENT_RULES)
# Orchestra's agents without guards of their own: read-only until the conductor registers them.
GENERAL = {p.stem for p in (PLUGIN / "agents").glob("*.md")} - ROLES - {"conductor"}
READ_ONLY = {role for role, rules in AGENT_RULES.items() if not rules.writes}
TEST_RUNNERS = " and ".join(sorted(role for role, rules in AGENT_RULES.items() if "tests" in rules.grants))
# During a run, every agent without a preset that the conductor didn't register.
UNREGISTERED = "unregistered agent"
AGENT_RULES[UNREGISTERED] = UNREGISTERED_RULES

_PHP = r"^(\S*/)?php[0-9.]*\s+(-[cdz]\s+\S+\s+|-(?![cdz]\s)\S+\s+)*"  # with its options: php -d memory_limit=-1
_COMPOSER = r"^composer\s+((-d|--working-dir)\s+\S+\s+|-(?!(d|-working-dir)\s)\S+\s+)*"
DEFAULT_TEST_PATTERNS = [
    r"^(\S*/)?pytest\b", r"^python[0-9.]*\s+-m\s+(pytest|unittest)\b",
    r"^(uv|poetry|pipenv|hatch|pdm)\s+run\s+(python[0-9.]*\s+-m\s+)?pytest\b",
    r"^(tox|nox)\b",
    r"^(\S*/)?(phpunit|pest|paratest|codecept|behat)\b", _PHP + r"(\S*/)?artisan\s+(test|dusk)\b",
    _PHP + r"(\S*/)?(phpunit|pest|paratest|codecept|behat)(\.phar)?(\s|$)",
    _COMPOSER + r"(run(-script)?\s+)?test\b",
    r"^(npm|pnpm|yarn|bun)\s+(run\s+)?(test|e2e|test:\S+)\b",
    r"^npx\s+(jest|vitest|mocha|cypress\s+run|playwright\s+test)\b",
    r"^(\S*/)?(jest|vitest|mocha)\b", r"^(\S*/)?playwright\s+test\b",
    r"^go\s+test\b", r"^cargo\s+(test|nextest)\b",
    r"^(bundle\s+exec\s+)?(rspec|rails\s+test|rake\s+(test|spec))\b",
    r"^dotnet\s+test\b", r"^(mvn|\S*mvnw)\b.*\b(test|verify)\b",
    r"^(gradle|\S*gradlew)\b.*\btest\b",
    r"^make\s+(\S+\s+)*(test|tests|check-tests|e2e|at|acceptance)\S*\b",
]
DEFAULT_MIGRATION_COMMANDS = [
    r"\balembic\s+(upgrade|downgrade|stamp)\b", r"\bartisan\s+migrate\b",
    r"\bmanage\.py\s+migrate\b", r"\bdoctrine:migrations:(migrate|execute)\b",
    r"\bprisma\s+(migrate|db\s+push)\b", r"\b(rails|rake)\s+db:(migrate|rollback|schema:load)\b",
    r"\bknex\s+migrate\b", r"\bsequelize\s+db:migrate\b", r"\bflyway\s+migrate\b",
    r"\bmake\s+(\S+\s+)*migrate\S*\b", r"\byii\s+migrate\b",
]
DEFAULT_MIGRATION_PATHS = [
    "**/migrations/**", "**/alembic/versions/**", "database/migrations/**",
    "db/migrate/**",
]
DEPENDENCY_FILES = [
    "composer.json", "composer.lock",
    "package.json", "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "pnpm-workspace.yaml",
    "yarn.lock", "bun.lock", "bun.lockb",
    "requirements*.txt", "requirements/*.txt", "pyproject.toml", "setup.py", "Pipfile", "Pipfile.lock",
    "poetry.lock", "uv.lock",
    "Cargo.toml", "Cargo.lock",
]
DEFAULT_APPROVAL_PATHS = DEPENDENCY_FILES + ["**/" + f for f in DEPENDENCY_FILES]
# Run control and settings: only the conductor writes them (CLAUDE.md, dependency and
# migration files are conductor-only too, see conductor_only()).
DEFAULT_CONDUCTOR_ONLY_PATHS = [
    ".claude/orchestra-owners", ".claude/orchestra/**", ".claude/orchestra.json", ".claude/orchestra-flows/**",
    ".claude/settings.json", ".claude/settings.local.json", ".git/**",
]
DEFAULT_COMPOSER_COMMANDS = [
    _COMPOSER + r"(require|update|upgrade|remove|install|bump|config|dump-autoload\s+--)\b",
]
# Options before the subcommand, with or without a value: npm --prefix app install
_OPTS = r"\s+(?:-\S+\s+(?:[^-\s]\S*\s+)?)*?"
DEFAULT_DEPENDENCY_COMMANDS = [
    r"^npm" + _OPTS + r"(install|i|in|add|install-test|it|uninstall|un|unlink|remove|rm|r|update|up|upgrade|"
    r"dedupe|link|ln|shrinkwrap|audit\s+fix|pkg\s+(set|delete))(\s|$)",
    r"^(pnpm|bun)" + _OPTS + r"(add|install|i|remove|rm|uninstall|un|update|up|upgrade|dedupe|link|unlink|import)(\s|$)",
    r"^yarn(\s+-\S+)*$",  # bare "yarn" installs
    r"^yarn" + _OPTS + r"(workspace\s+\S+\s+)?(add|install|remove|up|upgrade|upgrade-interactive|dedupe|link|unlink)(\s|$)",
    r"^(\S*/)?(python[0-9.]*\s+-m\s+)?pip[0-9.]*" + _OPTS + r"(install|uninstall)(\s|$)",
    r"^uv" + _OPTS + r"(add|remove|sync|lock|pip\s+(install|uninstall|sync))(\s|$)",
    r"^poetry" + _OPTS + r"(add|remove|update|lock)(\s|$)",
    r"^cargo(\s+\+\S+)?" + _OPTS + r"(add|remove|rm|update|install|uninstall|generate-lockfile)(\s|$)",
]
# Of those, the ones that change no manifest or lock file: dry runs, and installing what is locked.
LOCKED_INSTALL = [re.compile(p) for p in (
    r"^(npm|bun|uv|poetry|cargo|(\S*/)?(python[0-9.]*\s+-m\s+)?pip[0-9.]*)\s(.*\s)?--dry-run(?!\s+false)(\s|$)",
    r"^(pnpm|bun)(\s+-\S+)*\s+(install|i)(\s+-\S+)*\s+--frozen-lockfile(\s+-\S+)*$",
    r"^yarn(\s+install)?(\s+-\S+)*\s+--(frozen-lockfile|immutable)(\s+-\S+)*$",
    r"^yarn\s+(--version|-v|--help|-h)$",
    r"^uv\s+(sync|lock)\s(.*\s)?--(frozen|locked|check)(\s|$)",
)]
# Commands that change a server or a cloud account, or publish a package or a release. Reading is no deployment.
_RUN = r"^(?:(?:npx|bunx|pnpx|yarn|(?:npm|pnpm|yarn)\s+(?:dlx|exec)|bundle\s+exec)\s+(?:-\S+\s+)*)?(?:\S*/)?"
DEFAULT_DEPLOY_COMMANDS = [
    _RUN + r"(kubectl|oc)" + _OPTS + r"(apply|create|delete|edit|patch|replace|scale|autoscale|set|run|expose|exec|cp|"
    r"drain|cordon|uncordon|taint|label|annotate|rollout\s+(restart|undo|pause|resume))(\s|$)",
    _RUN + r"helm" + _OPTS + r"(install|upgrade|uninstall|delete|rollback|push)(\s|$)",
    _RUN + r"(terraform|tofu|terragrunt)" + _OPTS + r"(run-all\s+)?(apply|destroy|import|taint|untaint|force-unlock|"
    r"state\s+(rm|mv|push))(\s|$)",
    _RUN + r"pulumi" + _OPTS + r"(up|update|destroy|import|refresh)(\s|$)",
    _RUN + r"ansible-playbook\s(?!(.*\s)?--(check|syntax-check|list-\S+)(\s|$))",
    _RUN + r"(docker|podman)(-compose)?" + _OPTS + r"(compose\s+(-\S+\s+)*|image\s+)?push(\s|$)",
    _RUN + r"(docker|podman)\s(.*\s)?--push(\s|$)",
    _RUN + r"docker" + _OPTS + r"(stack\s+(deploy|up|rm)|service\s+(create|update|scale|rollback|rm))(\s|$)",
    _RUN + r"aws" + _OPTS + r"(s3\s+(cp|mv|rm|sync|mb|rb)|\S+\s+(create|update|delete|put|deploy|register|run|start|stop|"
    r"terminate|reboot|modify|publish|invoke)(-\S+)?)(\s|$)",
    _RUN + r"(gcloud|az)\s(.*\s)?(deploy|create|delete|update|submit|up|start|stop|restart|resize|rollback)(\s|$)",
    _RUN + r"(cdk|cdktf|sam|serverless|sls|copilot|eb|vercel|netlify|wrangler|firebase|fly|flyctl|kamal|dep|fab|cap|mina)"
    r"(@\S+)?\s(.*\s)?(deploy|redeploy|rollback|promote|destroy|publish)(\s|$)",
    _RUN + r"vercel(@\S+)?(\s+(?!--(version|help)\b|-[vh]\b)-\S+)*$",  # bare "vercel" deploys
    _RUN + r"railway\s+(up|redeploy|down)(\s|$)",
    _RUN + r"heroku\s+(container:(push|release)|releases:rollback|pipelines:promote|ps:\S+|config:(set|unset))(\s|$)",
    r"^(make|just)\s+(\S+\s+)*(deploy|publish)\S*",
    r"^(npm|pnpm|yarn|bun|composer)\s+(-\S+\s+)*(run(-script)?\s+)?deploy\S*",
    r"^((ba|z|da)?sh\s+(-\S+\s+)*)?(\S*/)?deploy[\w.-]*(\s|$)",
    r"^(\S*/)?(scp|rsync)\s.*\s[^\s/]+:\S*$",  # copies to another machine
    _RUN + r"(npm|pnpm|yarn|bun)" + _OPTS + r"(npm\s+)?(publish|unpublish)(\s|$)",
    _RUN + r"(cargo|poetry|uv)" + _OPTS + r"publish(\s|$)",
    r"^(\S*/)?(python[0-9.]*\s+-m\s+)?twine\s+upload(\s|$)", _RUN + r"gem\s+push(\s|$)",
    r"^(\S*/)?gh\s+(release\s+(create|edit|delete|upload)|workflow\s+run)(\s|$)",
]
DRY_RUN = re.compile(r"\s--dry-run(?!(=|\s+)(false|none)\b)(=|\s|$)")
DEFAULT_DESTRUCTIVE = [
    r"\bmigrate:(fresh|refresh|reset|rollback)\b", r"\bdb:(wipe|drop|reset|seed)\b",
    r"\balembic\s+downgrade\b", r"\bdropdb\b", r"\bdrop\s+(database|schema|table)\b",
    r"\btruncate\s+table\b", r"\bdocker(-compose|\s+compose)\s+down\b.*\s-v\b",
    r"\bflushall\b", r"\bflushdb\b",
]
DB_CLIENT = re.compile(r"\b(psql|mysql|mariadb|sqlite3|pgcli|mycli|clickhouse-client|mongosh|redis-cli)\b")
SQL_WRITE = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|create|grant|revoke|replace(?!\s*\()|into\s+(outfile|dumpfile)|merge|copy|"
    r"vacuum|call|do|set\s+role|reindex|cluster|comment\s+on|lock|upsert)\b",
    re.IGNORECASE,
)
SQL_READS = re.compile(r"\s*(select|show|with|explain|desc|describe|use)\b|\s*$", re.IGNORECASE)
# Where a quote may not be what it seems, or where a text is run as SQL.
SQL_UNSURE = re.compile(r"[\\`$#\[]|--|/\*|\b(delimiter|execute|exec)\b", re.IGNORECASE)
# A function may run a text as SQL. These don't; the first ones are no functions.
SQL_CALLS = re.compile(r"(in|and|or|not|where|as|on|from|join|exists|any|all|select|by|values|over|when|then|else|using|having|union|like|"
                       r"count|sum|min|max|avg|lower|upper|trim|length|substr|substring|replace|coalesce|ifnull|nullif|isnull|if|concat|"
                       r"group_concat|string_agg|date|now|year|month|day|cast|round|abs|distinct|left|right|find_in_set|row_number)",
                       re.IGNORECASE)
SHOW_CREATE = re.compile(r"(^|;)\s*show\s+create\s+(?=(table|view|database|schema|procedure|function|trigger|event)\b)", re.IGNORECASE)
DENY_GIT_ALL = {"push", "merge", "pull"}
GIT_MUTATING = {
    "add", "stage", "commit", "rm", "mv", "reset", "checkout", "restore", "switch",
    "stash", "rebase", "cherry-pick", "revert", "tag", "clean", "am", "apply",
    "worktree", "update-index", "update-ref", "notes", "submodule", "fetch", "gc",
    "prune", "filter-branch", "replace", "init", "clone", "config",
}
WRAPPERS = {"sudo", "env", "time", "nohup", "nice", "ionice", "command", "builtin", "exec", "setsid", "stdbuf"}
WRITE_CMDS = {"rm", "rmdir", "mv", "cp", "touch", "mkdir", "ln", "chmod", "chown",
              "truncate", "dd", "install", "patch", "rsync", "unlink", "shred"}
# The options that make these edit a file in place, alone or in a cluster (sed -Ei, perl -pi).
IN_PLACE = {"sed": re.compile(r"-[nErsuz]*i|--in-place"), "perl": re.compile(r"-[pnlaw0-7]*i")}
# Heredoc text given to one of these is only copied, never run.
HEREDOC_COPIERS = {"cat", "tee", "git commit"}
SHELL_RUNNERS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "source", ".", "eval", "xargs", "ssh", "parallel"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
# Shell words that come before a command without being one.
BLOCK_OPEN = {"if", "while", "until", "for", "case", "select", "{"}
BLOCK_CLOSE = {"fi", "done", "esac", "}"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "{", "!", "coproc"}
SUBST = "$SUBST"  # stands for a command substitution whose command is checked on its own
MAX_NESTING = 5
XARGS = "$FILES_FROM_XARGS"  # stands for arguments that xargs reads and the guard can't see
XARGS_TAKES_VALUE = re.compile(r"-[0rtpxo]*[aEILnPsd]|--(arg-file|delimiter|max-args|max-procs|max-chars|process-slot-var)")
SSH_TAKES_VALUE = re.compile(r"-[46AaCfGgKkMNnqsTtVvXxYy]*[BbcDEeFIiJLlmOoPpQRSWw]")
# docker exec, docker compose run and the like. An option that isn't in these lists takes a value.
CONTAINER_TOOLS = {"docker", "podman", "docker-compose", "podman-compose"}
CONTAINER_FLAGS = {
    "--all-resources", "--build", "--compatibility", "--debug", "--detach", "--disable-content-trust", "--dry-run",
    "--env-host", "--init", "--interactive", "--no-TTY", "--no-ansi", "--no-deps", "--no-healthcheck", "--no-hosts", "--no-tty",
    "--oom-kill-disable", "--privileged", "--publish-all", "--quiet", "--quiet-build", "--quiet-pull", "--read-only",
    "--remote", "--remove-orphans", "--replace", "--rm", "--rmi", "--service-ports", "--sig-proxy", "--tls",
    "--tlsverify", "--tty", "--use-aliases", "--use-api-socket", "--verbose"}
CONTAINER_TAKES_VALUE = re.compile(r"-[DPTdiqt]*[^-DPTdiqt]")
# Images and services that are often the tool itself: docker run composer require x
TOOL_IMAGES = {"composer", "npm", "pnpm", "yarn", "git", "phpunit", "pest", "pytest"}
# Commands that write no file, so they may share a command line with one that needs approval.
BESIDE_ASK = BLOCK_OPEN | BLOCK_CLOSE | {
    ":", "[", "cat", "cd", "date", "echo", "exit", "export", "false", "grep", "head", "id", "ls",
    "printf", "pwd", "set", "tail", "test", "true", "wc"}
BESIDE_ASK_GIT = {"add", "branch", "checkout", "diff", "log", "ls-files", "reset", "rev-parse", "show", "stage", "status", "switch"}
LOCK_STALE_SECONDS = 30 * 60

# ---------------------------------------------------------------- helpers


def project_root(data: dict[str, Any]) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()).resolve()


def is_specialist(name: str) -> bool:
    if RULES_ERROR is not None:
        return name != "conductor" and name in {p.stem for p in (PLUGIN / "agents").glob("*.md")}
    return name in ROLES


def rules_for(role: str | None) -> Rules | None:
    """The rules of a role; None for the conductor, whose rules are the questions to the user, and
    for other agents outside a run."""
    if role in (None, "other"):
        return None
    if RULES_ERROR is not None:
        raise RuntimeError(f"guard files: {RULES_ERROR}")
    return AGENT_RULES[role]


CONDUCTOR = ("orchestra:conductor", "conductor")


def preset_of(agent_type: str) -> str | None:
    """The orchestra role of an agent type, or None if it isn't one of orchestra's specialists."""
    prefix, name = agent_type.split(":", 1) if ":" in agent_type else ("orchestra", agent_type)
    return name if prefix == "orchestra" and is_specialist(name) else None


def role_of(data: dict[str, Any]) -> str | None:
    """Role of the caller: None for the main session, an orchestra role, or for another agent "other"
    outside a run, and during one what it is registered as, or UNREGISTERED. An agent in GENERAL is
    never "other"."""
    raw = str(data.get("agent_type") or os.environ.get("ORCHESTRA_ROLE") or "")
    if not raw and data.get("agent_id") and data.get("hook_event_name") == "PreToolUse":
        raw = "an agent without a type"
    # A session started with `--agent conductor` is the main session. A subagent always
    # has an agent_id, so one spawned as orchestra:conductor isn't the conductor.
    if not raw or (raw in CONDUCTOR and not data.get("agent_id")):
        return None
    if preset := preset_of(raw):
        return preset
    if run_active(project_root(data)):
        return registered_role(data) or UNREGISTERED
    return UNREGISTERED if raw.removeprefix("orchestra:") in GENERAL else "other"


def load_config(root: Path) -> dict[str, Any]:
    p = root / ".claude" / "orchestra.json"
    try:
        cfg = json.loads(p.read_text())
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}


def cfg_list(cfg: dict[str, Any], key: str, default: list[str]) -> list[str]:
    """`key` replaces the default; `extra_<key>` extends it."""
    base = cfg.get(key, default)
    extra = cfg.get("extra_" + key, [])
    return [str(x) for x in list(base) + list(extra)]


def glob_to_regex(glob: str) -> re.Pattern[str]:
    i, out = 0, []
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append(r"(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(r".*")
            i += 2
        elif glob[i] == "*":
            out.append(r"[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append(r"[^/]")
            i += 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return re.compile("^" + "".join(out) + "$")


def matches(rel: str, globs: Iterable[str]) -> bool:
    """True if rel fits one of the globs, and none that starts with "!"."""
    globs = [g.strip() for g in globs]
    if any(g.startswith("!") and glob_to_regex(g[1:].lower()).match(rel.lower()) for g in globs):
        return False
    for g in globs:
        if g.startswith("./"):
            g = g[2:]
        if not g:
            continue
        if g.endswith("/"):
            g += "**"
        if glob_to_regex(g).match(rel):
            return True
    return False


def rel_path(root: Path, path: str, cwd: Path) -> str | None:
    """Project-relative POSIX path, or None if outside the project."""
    p = Path(os.path.expanduser(path))
    if not p.is_absolute():
        p = cwd / p
    p = Path(os.path.normpath(str(p)))
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        try:
            return p.resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            return None


def owners(root: Path) -> list[tuple[str, str]]:
    p = root / ".claude" / "orchestra-owners"
    out: list[tuple[str, str]] = []
    try:
        for line in p.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            out.append((parts[0], parts[1] if len(parts) > 1 else ""))
    except OSError:
        pass
    return out


def scope_for(role: str, root: Path, cfg: dict[str, Any]) -> list[str]:
    rules = AGENT_RULES[role]
    paths = list((cfg.get("scopes") or {}).get(role, rules.paths))
    return [g for g, _ in owners(root)] + paths if rules.owned else paths


def dir_in_scope(rel: str, scope: Iterable[str]) -> bool:
    """True if a file under directory `rel` could be in scope, so creating it is fine."""
    for g in scope:
        g = g.strip().removeprefix("./")
        if g.endswith("/"):
            g += "**"
        if re.split(r"[*?]", g, maxsplit=1)[0].startswith(rel + "/"):
            return True  # an ancestor of a path in scope
        folder = g if g.endswith("/**") else g.rpartition("/")[0]
        if folder.endswith("**") and matches(rel + "/", [folder]):
            return True
    return False


def is_real_vendor(root: Path, rel: str) -> bool:
    parts = rel.split("/")
    for i, part in enumerate(parts[:-1]):
        if part == "vendor":
            d = root.joinpath(*parts[: i + 1])
            return not d.is_symlink()
    return False


# Test and docs files about migrations are not migrations.
NOT_MIGRATIONS = ["tests/**", "**/tests/**", "docs/**"]
CASE_INSENSITIVE_FS = sys.platform in ("darwin", "win32")


def conductor_only(rel: str, cfg: dict[str, Any]) -> str | None:
    """What makes rel a file only the conductor may write, or None."""
    def hit(globs: list[str]) -> bool:
        if CASE_INSENSITIVE_FS:  # .GIT/config is .git/config on macOS and Windows
            return matches(rel.casefold(), [g.casefold() for g in globs])
        return matches(rel, globs)
    if hit(["CLAUDE.md", "**/CLAUDE.md", "CLAUDE.local.md", "**/CLAUDE.local.md"]):
        return "CLAUDE.md"
    if hit(cfg_list(cfg, "conductor_only_paths", DEFAULT_CONDUCTOR_ONLY_PATHS)):
        return "run control and settings files"
    if hit(cfg_list(cfg, "approval_paths", DEFAULT_APPROVAL_PATHS)):
        return "dependency files"
    if hit(cfg_list(cfg, "migration_paths", DEFAULT_MIGRATION_PATHS)) and not hit(NOT_MIGRATIONS):
        return "migration files"
    return None


def deny_conductor_only(root: Path, rel: str, cfg: dict[str, Any]) -> Decision | None:
    """Deny a write to a conductor-only file, by its path or where a symlink leads."""
    paths = [rel]
    try:
        real = (root / rel).resolve().relative_to(root.resolve()).as_posix()
        if real != rel:
            paths.append(real)
    except (ValueError, OSError):
        pass
    for p in paths:
        why = conductor_only(p, cfg)
        if why is not None:
            return "deny", (f"orchestra guard: only the conductor writes {why} ({p}). "
                            "Report it to the conductor as blocked.")
    return None


def run_active(root: Path) -> bool:
    return (root / ".claude" / "orchestra" / "run.json").is_file()


# ---------------------------------------------------------------- builder claims


def claims_path(root: Path) -> Path:
    return root / ".claude" / "orchestra" / "claims.json"


def labels_for(root: Path, rel: str) -> set[str]:
    """Owner labels in .claude/orchestra-owners whose glob matches rel."""
    return {owner for glob, owner in owners(root) if owner and matches(rel, [glob])}


STOPPED = " (stopped)"  # after the holder's id: a replacement builder may take the label over


def release_claims(root: Path, agent: str) -> None:
    """Mark the labels of a builder that stopped, so a replacement can take them over."""
    cp = claims_path(root)
    if not cp.is_file():
        return
    with open(cp, "r+") as fh:
        if fcntl is not None:
            fcntl.flock(fh, fcntl.LOCK_EX)
        text = fh.read()
        fh.seek(0)
        fh.truncate()
        fh.write(text.replace(json.dumps(agent), json.dumps(agent + STOPPED)))


def check_claim(root: Path, rel: str, agent: str) -> Decision:
    """A builder may write a label's path only if it holds that label.

    The first builder that writes a path of an unclaimed label claims it, and
    each builder holds one label. Claims live in .claude/orchestra/claims.json
    ({"builder-1": "<agent_id>"}); the conductor clears the file per run. The label of
    a builder that stopped goes to the next one that writes: itself, or a new builder.
    """
    labels = labels_for(root, rel)
    if not labels:
        return "allow", ""  # in scope through config, not through an owner label
    cp = claims_path(root)
    try:
        cp.parent.mkdir(parents=True, exist_ok=True)
        with open(cp, "a+") as fh:
            if fcntl is not None:
                fcntl.flock(fh, fcntl.LOCK_EX)
            fh.seek(0)
            try:
                claims = json.loads(fh.read() or "{}")
                if not isinstance(claims, dict):
                    claims = {}
            except ValueError:
                claims = {}
            mine = {label for label, holder in claims.items() if holder in (agent, agent + STOPPED)}
            if mine & labels:
                labels = mine & labels
            elif mine:
                return "deny", (f"orchestra guard: {rel} belongs to {', '.join(sorted(labels))}; "
                                f"you hold {', '.join(sorted(mine))}. Report it to the conductor as blocked.")
            elif len(labels) > 1:
                return "deny", (f"orchestra guard: {rel} matches two owner labels "
                                f"({', '.join(sorted(labels))}); fix .claude/orchestra-owners. "
                                "Report it to the conductor as blocked.")
            elif any(label in claims and not str(claims[label]).endswith(STOPPED) for label in labels):
                return "deny", (f"orchestra guard: {rel} belongs to {', '.join(labels)}, which another builder holds. "
                                "Report it to the conductor as blocked.")
            claims.update(dict.fromkeys(labels, agent))
            fh.seek(0)
            fh.truncate()
            fh.write(json.dumps(claims, indent=1, sort_keys=True))
    except OSError as exc:
        return "deny", f"orchestra guard: could not read builder claims ({exc}); denied to be safe."
    return "allow", ""


# ---------------------------------------------------------------- registration
#
# The conductor may give an agent that isn't orchestra's its own guards. It registers the agent in
# agents.json and names the entry in the first line of the brief. The guards are checked when it
# calls the Agent tool, and kept in registered.jsonl under the id of that call. Claude Code writes
# the same id beside the agent's transcript, before the agent's first tool call: that ties the two
# together. An order of starting would not, since agents start in any order.

Decision = tuple[str, str]  # ("allow"|"ask"|"deny", reason)
REGISTRATION = re.compile(r"\s*Registration:[ \t]*(\S+)[ \t]*(\r?\n|$)")
LIKE_REGISTRATION = re.compile(r"\W*registration\W*:", re.IGNORECASE)


def registered_path(root: Path) -> Path:
    return root / ".claude" / "orchestra" / "registered.jsonl"


def started_by(data: dict[str, Any]) -> str | None:
    """Id of the Agent call that started this agent, or None if Claude Code doesn't tell."""
    try:
        beside = Path(os.path.expanduser(data["transcript_path"])).with_suffix("") / "subagents"
        agent = re.sub(r"[^\w-]", "_", str(data["agent_id"]))
        return str(json.loads((beside / f"agent-{agent}.meta.json").read_text())["toolUseId"] or "") or None
    except Exception:  # not there, or not as expected
        return None


def registered_role(data: dict[str, Any]) -> str | None:
    """Role of a registered agent, with its rules in AGENT_RULES; None if anything is missing."""
    try:
        call = started_by(data)
        for line in registered_path(project_root(data)).read_text().splitlines():
            entry = json_dict(line)
            if call and entry.get("call") == call:
                role = f"{entry['role']} {entry['name']}"  # with a space, so it is never a preset or a config key
                AGENT_RULES[role] = put_together(entry["guards"], GUARDS)
                return role
    except Exception:  # no registration, so read-only
        pass
    return None


def overlap(a: str, b: str) -> bool:
    """True if a path could match both globs. When unsure, true."""
    stars = ("*", "**", "**/")

    def parts(glob: str) -> list[str]:
        glob = glob.strip().removeprefix("./")
        return re.findall(r"\*\*/|\*\*|.", glob + "**" if glob.endswith("/") else glob, re.S)

    def star_moves(p: list[str], i: int, q: list[str], j: int) -> Iterable[tuple[int, int]]:
        if i < len(p) and p[i] in stars:
            yield i + 1, j  # it matches nothing more
            if j < len(q) and q[j] not in stars and (p[i] != "*" or q[j] != "/"):
                yield i, j + 1

    x, y = parts(a), parts(b)
    todo, seen = [(0, 0)], set()
    while todo:
        i, j = todo.pop()
        if (i, j) in seen:
            continue
        seen.add((i, j))
        if i == len(x) and j == len(y):
            return True
        todo += star_moves(x, i, y, j)
        todo += [(m, n) for n, m in star_moves(y, j, x, i)]
        if i < len(x) and j < len(y) and x[i] not in stars and y[j] not in stars:
            if x[i] == y[j] or ("?" in (x[i], y[j]) and "/" not in (x[i], y[j])):
                todo.append((i + 1, j + 1))
    return False


def check_registration(root: Path, cfg: dict[str, Any], name: str, agents: dict[str, Any]) -> dict[str, Any]:
    """The entry `name`, if it can be used. Otherwise a ValueError that says what is wrong."""
    entry = agents.get(name)
    if not isinstance(entry, dict):
        raise ValueError(f"agents.json has no entry {name}")
    role = entry.get("role")
    if not isinstance(role, str) or not re.fullmatch(r"[\w-]+", role) or role in ROLES | {"conductor"}:
        raise ValueError("role must be one word, and not one of orchestra's own roles")
    if not entry.get("guards"):
        raise ValueError("it has no guards")
    rules = put_together(entry["guards"], GUARDS)
    if rules.owned:
        raise ValueError("owned is only for builders; give it paths")
    if "assessment" in rules.checks:
        raise ValueError("judge is only for the assessor")
    if "write" in rules.grants and "no-writes" in rules.checks:
        raise ValueError("its guards conflict: one lets it write and another forbids it")
    if "write" in rules.grants and not rules.paths:
        raise ValueError("it may write, so it needs paths")
    for path in rules.paths:
        if path.startswith(("/", "~")) or ".." in Path(path).parts:
            raise ValueError(f"{path} is not a path inside the project")
        if deny_conductor_only(root, path, cfg) or is_real_vendor(root, path):
            raise ValueError(f"{path} is only for the conductor, or for nobody")
        for glob, label in owners(root):
            if overlap(path, glob):
                raise ValueError(f"{path} belongs to {label} in .claude/orchestra-owners")
        for other, its in agents.items():
            try:
                shared = other != name and any(overlap(path, p) for p in put_together(its["guards"], GUARDS).paths)
            except (KeyError, TypeError, ValueError):
                continue  # an entry with a mistake is denied when it is used
            if shared:
                raise ValueError(f"{path} is also given to {other}; remove that entry if its agent is done")
    return {"name": name, "role": role, "guards": entry["guards"]}


def start_agent(data: dict[str, Any]) -> Decision:
    """The Agent tool is called. An agent without a registration may start: it will be read-only."""
    root, ti = project_root(data), data.get("tool_input") or {}
    if not run_active(root):
        return "allow", ""
    # Claude Code ignores case and separators in the type: "Test Author" starts test-author.
    kind = re.sub(r"[\W_]", "", str(ti.get("subagent_type") or "").lower()).removeprefix("orchestra")
    preset = next((p.stem for p in (PLUGIN / "agents").glob("*.md")
                   if is_specialist(p.stem) and p.stem.replace("-", "") == kind), None)
    brief = str(ti.get("prompt") or "")
    found = REGISTRATION.match(brief)
    if (preset or found) and role_of(data) is not None:
        return "deny", "orchestra guard: only the conductor starts orchestra's agents and registered ones."
    if not found:
        if LIKE_REGISTRATION.match(brief):
            return "deny", ("orchestra guard: write the first line of the brief exactly as 'Registration: <name>', "
                            "or start it with another word if the agent isn't registered.")
        return "allow", ""
    name = found.group(1)
    if preset:
        return "deny", f"orchestra guard: {preset} already has its guards; leave out the Registration line."
    try:
        if RULES_ERROR is not None:
            raise ValueError(f"guard files: {RULES_ERROR}")
        try:
            agents = json.loads((root / ".claude" / "orchestra" / "agents.json").read_text())
        except (OSError, ValueError) as exc:
            raise ValueError(f"can't read .claude/orchestra/agents.json ({exc})")
        if not isinstance(agents, dict):
            raise ValueError("agents.json must be an object")
        entry = check_registration(root, load_config(root), name, agents)
        with open(registered_path(root), "a") as fh:
            fh.write(json.dumps({"call": data["tool_use_id"], **entry}) + "\n")
    except Exception as exc:
        return "deny", f"orchestra guard: {name} can't start: {exc}."
    return "allow", ""


# ---------------------------------------------------------------- decisions


def combine(decisions: list[Decision]) -> Decision:
    for want in ("deny", "ask"):
        reasons = [r for d, r in decisions if d == want]
        if reasons:
            return want, " ".join(dict.fromkeys(reasons))
    return "allow", ""


def check_path_write(role: str | None, root: Path, rel: str | None, cfg: dict[str, Any],
                     shown: str, agent: str = "") -> Decision:
    """Decision for writing one path. role None = conductor."""
    who, rules = role or "conductor", rules_for(role)
    if rel is None:
        if role is None:
            return "allow", ""
        return "deny", f"orchestra guard: {who} may not write outside the project ({shown})."
    if is_real_vendor(root, rel):
        return "deny", f"orchestra guard: nobody edits a vendor/ directory ({rel})."
    if rules is not None and "sensitive-files" in rules.checks and (denied := deny_conductor_only(root, rel, cfg)):
        return denied
    if role is not None and rules is not None:
        if not rules.writes:
            return "deny", f"orchestra guard: {role} is read-only and may write nothing ({rel})."
        scope = scope_for(role, root, cfg)
        if not matches(rel, scope):
            where = ", ".join(scope) if scope else "nothing (no paths assigned)"
            return "deny", (f"orchestra guard: {rel} is outside {role}'s write scope ({where}). "
                            "Report it to the conductor as blocked.")
        if rules.owned:
            claim = check_claim(root, rel, agent)
            if claim[0] == "deny":
                return claim
    if matches(rel, cfg_list(cfg, "approval_paths", DEFAULT_APPROVAL_PATHS)):
        return "ask", f"orchestra guard: dependency change ({rel}) needs the user's approval."
    if (matches(rel, cfg_list(cfg, "migration_paths", DEFAULT_MIGRATION_PATHS))
            and not matches(rel, NOT_MIGRATIONS)):
        return "ask", f"orchestra guard: migration change ({rel}) needs the user's approval."
    if rel in (".claude/orchestra.json", ".claude/orchestra/log.jsonl"):  # the bar, and the record of the scores
        return "ask", f"orchestra guard: changing {rel} needs the user's approval."
    return "allow", ""


# ---------------------------------------------------------------- bash parsing

SEPARATORS = {";", "&&", "||", "|", "&", "|&", "\n", "(", ")"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>", "<", "<<", "<<<", "<>"}


PUNCT = re.compile(r"&&|\|\||\|&|&>>|&>|>>|>\||>&|<<<|<<|<>|<&|[;&|()<>]")


QUOTED_OR_NEWLINE = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"|\\.|\n", re.S)


def tokenize(cmd: str) -> list[str]:
    def newline(m: re.Match[str]) -> str:
        # A newline ends a command, but not in quotes, and "\\" before it continues the line.
        # An escaped parenthesis is a word (find \\( -name a \\)), so it keeps its backslash.
        return {"\n": " ; ", "\\\n": "", "\\(": r'"\("', "\\)": r'"\)"'}.get(m.group(0), m.group(0))
    lex = shlex.shlex(QUOTED_OR_NEWLINE.sub(newline, cmd), posix=True, punctuation_chars=";&|<>()")
    lex.whitespace_split = True
    lex.commenters = ""
    out: list[str] = []
    for t in lex:
        # shlex glues adjacent operators: ");" would hide the command after it
        out += PUNCT.findall(t) if re.fullmatch(r"[;&|<>()]+", t) else [t]
    return out


class TooDeep(Exception):
    """A command nested deeper than the guard looks."""


class Unsure(Exception):
    """The scanner does not follow this shell syntax; the caller must not trust it."""


class Found:
    """What a scan sets aside: substituted commands and heredoc texts."""

    def __init__(self) -> None:
        self.commands: list[str] = []
        self.heredocs: list[str] = []


# $(( 1 + (2) )): no command inside. "$((a) b)" is a subshell in a substitution instead.
ARITHMETIC = re.compile(r"\$\(\((?:(?!\$\()[^()`\n;]|\((?:(?!\$\()[^()`\n;])*\))*\)\)")
SIMPLE_VARIABLE = re.compile(r"\$\{\w+(:?[-+=?][\w./:-]*)?\}")  # ${x} or ${x:-a}, with nothing to run in it
HEREDOC = re.compile(r"<<(-?)[ \t]*(\\?[A-Za-z_][\w.-]*|'[\w.-]+'|\"[\w.-]+\")(?=[\s;&|<>()]|$)")


def scan_backticks(cmd: str, i: int, found: Found) -> int:
    """`i` is at a backtick: collect the command and return the index after it."""
    m = re.compile(r"`((?:[^`\\]|\\.)*)`", re.S).match(cmd, i)
    if not m:
        raise Unsure
    found.commands.append(re.sub(r"\\([`$\\])", r"\1", m.group(1)))
    return m.end()


def scan_expanded(cmd: str, i: int, end: str, found: Found, depth: int) -> tuple[str, int]:
    """Scan text the shell expands (double quotes, an unquoted heredoc) up to `end` ("" = all)."""
    out: list[str] = []
    while i < len(cmd):
        c = cmd[i]
        if c == end:
            return "".join(out), i + 1
        if c == "\\":
            out.append(cmd[i:i + 2])
            i += 2
        elif c == "`":
            i = scan_backticks(cmd, i, found)
            out.append(SUBST)
        elif re.compile(r"\$\{[^}]*[\"'`$]").match(cmd, i):
            raise Unsure
        elif ARITHMETIC.match(cmd, i):
            out.append(SUBST)
            i = ARITHMETIC.match(cmd, i).end()  # type: ignore[union-attr]
        elif cmd.startswith("$(", i):
            _, after = scan(cmd, i + 2, True, Found(), depth + 1)
            found.commands.append(cmd[i + 2:after - 1])
            out.append(SUBST)
            i = after
        else:
            out.append(c)
            i += 1
    if end:
        raise Unsure
    return "".join(out), i


def scan(cmd: str, i: int, nested: bool, found: Found, depth: int = 0) -> tuple[str, int]:
    """Scan shell code, setting aside heredoc texts and substituted commands in `found`.

    Returns the code and the index after it. `nested`: stop after the `)` that closes it.
    A substitution leaves SUBST in its place, so the command around it stays one command.
    """
    if depth > MAX_NESTING:
        raise Unsure
    out: list[str] = []
    pending: list[tuple[str, bool, bool]] = []  # (delimiter, quoted, "<<-")
    n, parens, maybe_arithmetic = len(cmd), 0, False
    while i < n:
        c = cmd[i]
        if c == "\\":
            out.append(cmd[i:i + 2])
            i += 2
        elif ARITHMETIC.match(cmd, i):
            out.append(SUBST)
            i = ARITHMETIC.match(cmd, i).end()  # type: ignore[union-attr]
        elif cmd.startswith(("((", "$(("), i):  # nested subshells, or arithmetic with a command in it
            maybe_arithmetic = True
            parens += 2
            out.append(cmd[i:cmd.index("((", i) + 2])
            i = cmd.index("((", i) + 2
        elif m := SIMPLE_VARIABLE.match(cmd, i):
            out.append(m.group(0))
            i = m.end()
        elif cmd.startswith("$(", i) and not maybe_arithmetic:
            _, after = scan(cmd, i + 2, True, Found(), depth + 1)
            found.commands.append(cmd[i + 2:after - 1])
            out.append(SUBST)
            i = after
        elif cmd.startswith(("$'", "${", "$["), i):
            raise Unsure  # quoting or arithmetic this scanner does not follow
        elif c == "`":
            i = scan_backticks(cmd, i, found)
            out.append(SUBST)
        elif c == "'":
            end = cmd.find("'", i + 1)
            if end < 0:
                raise Unsure
            out.append(cmd[i:end + 1])
            i = end + 1
        elif c == '"':
            text, i = scan_expanded(cmd, i + 1, '"', found, depth)
            out.append(f'"{text}"')
        elif c == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|()"):
            end = cmd.find("\n", i)
            i = n if end < 0 else end  # drop the comment: a quote in it would confuse the tokenizer
        elif c in "()":
            i += 1
            if c == ")" and nested and parens == 0:
                if pending:
                    raise Unsure
                return "".join(out), i
            parens += 1 if c == "(" else -1
            out.append(c)
        elif c == "<":
            run = len(cmd[i:]) - len(cmd[i:].lstrip("<"))
            if run != 2:
                out.append("<" * run)
                i += run
                continue
            m = HEREDOC.match(cmd, i)
            if not m or maybe_arithmetic:  # "<<" may be a shift
                raise Unsure
            word = m.group(2)
            pending.append((word.strip("'\"\\"), word[0] in "'\"\\", bool(m.group(1))))
            out.append(m.group(0))
            i = m.end()
        elif c == "\n" and pending:
            i += 1
            for delim, quoted, dash in pending:
                body: list[str] = []
                while True:
                    if i >= n:
                        raise Unsure  # no closing delimiter
                    end = cmd.find("\n", i)
                    end = n if end < 0 else end
                    line, i = cmd[i:end], end + 1
                    if (line.lstrip("\t") if dash else line) == delim:
                        break
                    body.append(line)
                found.heredocs.append("\n".join(body))
                if not quoted:  # the shell runs substitutions while it expands the body
                    scan_expanded("\n".join(body), 0, "", found, depth)
            pending = []
            out.append("\n")
        else:
            out.append(c)
            i += 1
    if nested or pending:
        raise Unsure
    return "".join(out), i


Segment = tuple[str, list[str], str]  # (separator before, tokens, separator after)


class InContainer(list[Segment]):
    """Segments that run inside a container, so their paths aren't project paths."""


def split_segments(toks: list[str]) -> list[Segment]:
    """Split on separators. Parentheses stay as segments of their own."""
    out: list[Segment] = []
    before, cur = "", []
    for t in toks:
        if t not in SEPARATORS:
            cur.append(t)
            continue
        if cur:
            out.append((before, cur, t))
            before, cur = t, []
        elif t not in (";", "\n") or before in ("", ";", "\n", "(", ")"):
            before = t  # "a &&\n b" is still "&&"
        if t in ("(", ")"):
            out.append((before, [t], ""))
    if cur:
        out.append((before, cur, ""))
    return out


def rough_segments(cmd: str) -> list[Segment]:
    """The commands in text that can't be parsed, split at every separator, quoted or not."""
    return [("", part.split(), "") for part in re.split(r"&&|\|\||[;|\n]|(?<![<>])&(?!>)", cmd) if part.strip()]


def heredocs_only_copied(segs: list[Segment]) -> bool:
    """True if every heredoc feeds cat, tee or git commit and nothing in the command could run its text."""
    cmds = []
    for _, seg, after in segs:
        words, redirs = split_redirects(seg)
        words = strip_wrappers(words)
        name = os.path.basename(words[0]) if words else ""
        if name == "git" and git_sub(words) == "commit" and "-c" not in words:
            name = "git commit"  # "-F -": the heredoc is the commit message
        cmds.append((name, words, redirs, after))
    written = {os.path.basename(t) for _, w, r, _ in cmds for t in write_targets(w, r)}
    for i, (name, _, redirs, _) in enumerate(cmds):
        if name in SHELL_RUNNERS or name in written or name.startswith("$"):
            return False
        if any(op == "<<" for op, _ in redirs):
            j = i
            while True:  # the whole pipeline it feeds
                if j >= len(cmds) or cmds[j][0] not in HEREDOC_COPIERS:
                    return False
                if cmds[j][3] not in ("|", "|&"):
                    break
                j += 1
    return True


def container_commands(words: list[str]) -> list[list[str]]:
    """What `docker exec`, `docker compose run` and the like may run in a container: more than one
    command if the image or service can be a tool itself, none if this is no such call."""
    if not words or os.path.basename(words[0]) not in CONTAINER_TOOLS:
        return []
    rest, action, entrypoint, named = words[1:], "", [], False
    while rest:
        word = rest.pop(0)
        if word.startswith("-") and len(word) > 1:
            name, _, value = word.partition("=")
            if action == "exec" and name in ("-l", "--latest"):  # podman: no container is named
                named = True
                continue
            takes = name not in CONTAINER_FLAGS if word.startswith("--") else CONTAINER_TAKES_VALUE.fullmatch(word)
            if takes and "=" not in word and word != "--":
                value = rest.pop(0) if rest else ""
            if name == "--entrypoint" and value:
                entrypoint = [value]
        elif named:
            return [[word] + rest]
        elif action:  # the container, service or image
            tool = re.split("[:@]", os.path.basename(word))[0]
            if action == "run" and not entrypoint and tool in TOOL_IMAGES:
                # "npm install x" is not the program install, which writes files
                return [[tool] + rest] + ([rest] if rest[:1] not in ([], ["install"]) else [])
            return [entrypoint + rest] if entrypoint + rest else []
        elif word in ("exec", "run"):
            action = word
        elif word not in ("compose", "container"):
            return []
    return []


def container_scripts(seg: list[str]) -> list[str]:
    """The commands a segment may run in a container, as text to check."""
    words, redirs = split_redirects(seg)
    here = "".join(f" <<< {shlex.quote(text)}" for op, text in redirs if op == "<<<")
    return [shlex.join(command) + here for command in container_commands(strip_wrappers(words))]


def shell_script(seg: list[str]) -> str | None:
    """The script this segment gives to a shell to run (`bash -c '...'`, `eval '...'`, `ssh host ...`), or None."""
    return shell_call(seg)[0]


def shell_call(seg: list[str]) -> tuple[str | None, bool]:
    """The script a segment gives to a shell, and whether that shell reads its script from its input."""
    words, redirs = split_redirects(seg)
    stripped = strip_wrappers(words)
    if not stripped:
        return None, False
    if inside := container_commands(stripped):
        return shell_call(inside[-1] + [t for redir in redirs for t in redir])
    here = next((text for op, text in redirs if op == "<<<"), None)
    first = os.path.basename(stripped[0])
    if first == "eval":
        return " ".join(w for w in stripped[1:] if w != "--"), False
    if first in ("source", "."):
        return None, len(stripped) == 1  # source <(...): the file is a process substitution
    if first == "su":
        for n, w in enumerate(stripped):
            if w.startswith("--command="):
                return w.split("=", 1)[1], False
            if w == "--command" or re.fullmatch(r"-[a-z]*c", w):
                return " ".join(stripped[n + 1:n + 2]), False
        return here, here is None
    if first == "ssh":
        rest = stripped[1:]
        while rest and rest[0].startswith("-"):
            rest = rest[2 if SSH_TAKES_VALUE.fullmatch(rest[0]) else 1:]
        script = " ".join(w for w in rest[1:] if w != "--") or here
        return script, script is None
    starts = [0]
    if first in {"xargs", "find"} or WRAPPERS & {os.path.basename(w) for w in words}:
        starts = list(range(len(stripped)))  # the shell comes after options: sudo -u x bash -c
    for start in starts:
        if os.path.basename(stripped[start]) not in SHELLS:
            continue
        rest, is_script, from_input = stripped[start + 1:], False, False
        while rest and rest[0][:1] in ("-", "+") and len(rest[0]) > 1:
            opt = rest.pop(0)
            if opt == "--":
                break
            if not opt.startswith("--"):
                is_script = is_script or (opt[0] == "-" and "c" in opt)
                from_input = from_input or (opt[0] == "-" and "s" in opt)
            if opt in ("--rcfile", "--init-file") or (not opt.startswith("--") and re.search("[oO]", opt)):
                rest = rest[1:]  # this option takes a value
        if is_script and rest:
            return rest[0], False
        if not rest or from_input or rest[0] in ("-", "/dev/stdin"):
            return here, here is None
    return None, False


def printed(seg: list[str]) -> list[str]:
    """The texts an `echo` or `printf` in this segment prints, as far as they are written out."""
    words = strip_wrappers(split_redirects(seg)[0])
    if words[:1] == ["echo"]:
        while len(words) > 1 and re.fullmatch(r"-[neE]+", words[1]):
            del words[1]
        texts = [" ".join(words[1:])]
    elif words[:1] == ["printf"] and len(words) > 1:
        text, args = words[1], words[2:]
        for arg in args:
            text = re.sub(r"%[bqs]", lambda _: arg, text, count=1)
        texts = [text, *args]  # a format is used again for the arguments it has no room for
    else:
        return []
    return [text.replace("\\n", "\n") for text in texts]


def xargs_command(segs: list[Segment], i: int) -> str | None:
    """The command `xargs` runs in segment i, with the arguments it reads, or None."""
    words = strip_wrappers(split_redirects(segs[i][1])[0])
    if not words or os.path.basename(words[0]) != "xargs":
        return None
    rest, marker = words[1:], ""
    while rest and rest[0].startswith("-") and len(rest[0]) > 1:
        opt = rest.pop(0)
        if opt == "--":
            break
        value = rest.pop(0) if rest and XARGS_TAKES_VALUE.fullmatch(opt) else ""
        if m := re.fullmatch(r"(?:-[0rtpxo]*[Ii]|--replace=?)(.*)", opt, re.S):
            marker = m.group(1) or value or "{}"
    if not rest:
        return None
    before = printed(segs[i - 1][1]) if i and segs[i][0] in ("|", "|&") and segs[i - 1][0] not in ("|", "|&") else []
    args = " ".join(before[:1]).split() or [XARGS]
    if marker:
        return "\n".join(shlex.join(w.replace(marker, a) for w in rest) for a in args)
    return shlex.join(rest + args)


def runs_output(segs: list[Segment]) -> bool:
    """True if something in this command runs text that another command prints."""
    for before, seg, after in segs:
        script, from_input = shell_call(seg)
        words, _ = split_redirects(seg)
        if from_input and (before in ("|", "|&") or (after == "(" and seg[-1] == "<")):
            return True
        if script is not None and (SUBST in script or (after == "(" and seg[-1] == "$")):
            return True
        if strip_wrappers(words)[:1] in ([SUBST], ["$"]):
            return True  # $(echo git push)
    return False


def segments(cmd: str, runs: bool = False, depth: int = 0, strict: bool = True,
             printed_runs: bool = False, contained: bool = False) -> list[list[Segment]] | None:
    """The command's segments, then those of each command nested in quotes, backticks or a heredoc.

    Scripts given to a shell as an argument (`bash -c '...'`) count as nested commands too.
    `runs`: the output of this command may itself be run, so heredoc text is code, not data.
    `printed_runs`: it certainly is, so what `echo` and `printf` print is code too.
    `contained`: it runs inside a container; what it nests does too.
    None when a part cannot be parsed. Not `strict`: only when the outer command cannot.
    """
    if depth > MAX_NESTING:
        raise TooDeep
    found = Found()
    try:
        code, _ = scan(cmd, 0, False, found)
        sure = True
    except Unsure:
        code, sure = re.sub(r"\$\([^()]*\)", SUBST, cmd), False  # heredoc text stays in and is checked as commands
        found = Found()  # best effort: innermost substitutions, wherever they are
        found.commands = [a or b for a, b in re.findall(r"`([^`]*)`|\$\(+([^()]*)\)", cmd)]
    try:
        segs = split_segments(tokenize(code))
    except ValueError:
        return None
    if not sure:
        segs.insert(0, ("", ["{"], ""))  # as in an open block: no cd here is certain
    runs = runs or not heredocs_only_copied(segs)
    out = [InContainer(segs) if contained else segs]
    variables = Variables()
    for _, seg, _ in segs:
        variables.learn(seg)
    boxed = [script for _, seg, _ in segs for script in container_scripts(seg)]
    scripts = [script for _, seg, _ in segs if not container_scripts(seg) and (script := shell_script(seg))]
    scripts += [script for i in range(len(segs)) if (script := xargs_command(segs, i))]
    for _, seg, _ in segs:  # $(true) git push: if the first word turns out empty, the rest is the command
        words = strip_wrappers(split_redirects(seg)[0])
        if words[:1] == [SUBST] and len(words) > 1:
            scripts.append(shlex.join(words[1:]))
    printed_runs = printed_runs or runs_output(segs)
    # A shell in a container that reads its script from a pipe or heredoc: those texts run in there.
    reads = contained or any(container_scripts(seg) and shell_call(seg)[1] for _, seg, _ in segs)
    if printed_runs:
        (boxed if reads else scripts).extend(text for _, seg, _ in segs for text in printed(seg))
    nested = [(sub, contained) for sub in found.commands]
    nested += [(s, contained) for script in scripts for s in variables.expand(script)]
    nested += [(s, True) for script in boxed for s in variables.expand(script)]
    nested += [(text, reads) for text in found.heredocs if runs]
    for sub, inside in nested:
        parts = segments(sub, runs, depth + 1, strict, printed_runs and sub in found.commands, inside)
        if parts is None:
            if sure and strict:
                return None
            parts = [InContainer(rough_segments(sub)) if inside else rough_segments(sub)]
        out += parts
    return out


class Variables:
    """Literal values of shell variables, so `for f in a b; do rm $f; done` is checked as a and b."""

    def __init__(self) -> None:
        self.values: dict[str, list[str]] = {}

    def learn(self, seg: list[str]) -> None:
        while seg and seg[0] in KEYWORDS | {"export", "local", "declare", "readonly", "typeset"}:
            seg = seg[1:]
        if len(seg) > 2 and seg[0] == "for" and seg[2] == "in":
            self.values.setdefault(seg[1], []).extend(seg[3:])
        if seg and seg[0] in {"read", "mapfile", "readarray", "printf", "select", "getopts"}:
            for name in seg[1:]:  # set to something unknown
                self.values.setdefault(name, []).append("$")
        for t in seg:
            m = re.fullmatch(r"([A-Za-z_]\w*)(\+?)=(.*)", t, re.S)
            if m:
                self.values.setdefault(m.group(1), []).append("$" if m.group(2) else m.group(3))
            elif not t.startswith("-"):
                break

    def expand(self, target: str) -> list[str]:
        """Every path `target` may stand for; unknown variables stay as they are."""
        out = [target]
        for m in re.finditer(r"\$(?:(\w+)|\{(\w+)\})", target):
            values = self.values.get(m.group(1) or m.group(2), [])
            if values and len(out) * len(values) <= 200 and not any(re.search(r"[$`]", v) for v in values):
                out = [o.replace(m.group(0), v) for o in out for v in values]
        return out


class Cwd:
    """The folders a command may be running in, following `cd` through the command line.

    A write must be allowed from every folder it may run in, so a `cd` that might
    fail or be skipped keeps the old folder as a possibility too.
    """

    def __init__(self, start: Path) -> None:
        self.dirs = [start]
        self.stack: list[tuple[list[Path], list[Path]]] = []
        self.made: set[Path] = set()
        self.certain = True  # nothing before in this && chain is likely to fail
        self.fallback: list[Path] = []  # folders to add back when the && chain ends
        self.blocks = 0  # open if/loop/{ } blocks: a cd in one may not happen
        self.seen = [start]

    def enter(self, before: str, seg: list[str], words: list[str]) -> None:
        """Call before looking at a command. `seg` is `words` with keywords still in front."""
        for t in seg:
            if t in BLOCK_OPEN:
                self.blocks += 1
            elif t in BLOCK_CLOSE:
                self.blocks -= 1
            elif t not in KEYWORDS:
                break
        if words == ["("]:
            self.stack.append((list(self.dirs), list(self.fallback)))
        elif words == [")"]:
            if self.stack:
                self.dirs, self.fallback = self.stack.pop()
        elif before != "&&":
            leaving = before == "||" and words[:1] in (["exit"], ["return"])
            if not leaving:  # after "cd x || exit", only x is left
                self.dirs = list(dict.fromkeys(self.dirs + self.fallback))
            self.fallback = []
            self.certain = before != "||"

    def leave(self, before: str, words: list[str], after: str) -> None:
        """Call after looking at a command: apply its cd or mkdir."""
        name = words[0] if words else ""
        args = [a for a in words[1:] if not a.startswith("-")]
        if name == "mkdir":
            self.made |= {self.join(d, a) for d in self.dirs for a in args}
        elif name == "cd":
            in_subshell = before in ("|", "|&") or after in ("|", "|&", "&")
            if len(args) != 1 or re.search(r"[$`*?{]", args[0]) or in_subshell:
                return  # unknown folder, or no effect on what follows
            new = [self.join(d, args[0]) for d in self.dirs]
            sure = self.certain and after != "||" and before != "||" and all(
                d.is_dir() or any(m == d or d in m.parents for m in self.made) for d in new)
            if not sure:
                self.fallback += self.dirs
            # "a || cd x && b" runs b in the old folder when a succeeds
            either = before == "||" or self.blocks > 0
            self.dirs = list(dict.fromkeys(self.dirs + new)) if either else new
            self.seen = list(dict.fromkeys(self.seen + new))
        else:
            self.certain = False

    @staticmethod
    def join(base: Path, path: str) -> Path:
        return Path(os.path.normpath(base / os.path.expanduser(path)))


def split_redirects(seg: list[str]) -> tuple[list[str], list[tuple[str, str]]]:
    words: list[str] = []
    redirs: list[tuple[str, str]] = []
    i = 0
    while i < len(seg):
        t = seg[i]
        if t in REDIRECTS or re.fullmatch(r"[<>&|]+", t):
            target = seg[i + 1] if i + 1 < len(seg) else ""
            # "2>&1" tokenises as "2", ">&", "1"
            if words and re.fullmatch(r"\d", words[-1]) and t.startswith(">"):
                words.pop()
            redirs.append((t, target))
            i += 2
            continue
        words.append(t)
        i += 1
    return words, redirs


def strip_wrappers(words: list[str]) -> list[str]:
    w = list(words)
    while w:
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", w[0]):
            w.pop(0)
        elif w[0] in KEYWORDS:
            w.pop(0)
        elif w[0] == "function" and len(w) > 1:
            del w[:2]
        elif os.path.basename(w[0]) in WRAPPERS:
            wrapper = os.path.basename(w.pop(0))
            while w and w[0].startswith("-"):
                if w.pop(0) in ("-i", "-o", "-e") and wrapper == "stdbuf":
                    w = w[1:]  # stdbuf -o 0: this option takes a value
        elif w[0] == "timeout":
            w.pop(0)
            while w and (w[0].startswith("-") or re.fullmatch(r"[\d.]+[smhd]?", w[0])):
                w.pop(0)
        else:
            break
    return w


def git_sub(words: list[str]) -> str | None:
    i = 1
    while i < len(words):
        t = words[i]
        if t in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        return t
    return None


def discards_work(words: list[str], dirs: list[Path]) -> bool:
    """git commands that throw away changes that aren't committed, or a branch that may not be merged."""
    sub = git_sub(words)
    if sub is None:
        return False
    args = words[words.index(sub, 1) + 1:]
    options = args[:args.index("--")] if "--" in args else args

    def has(short: str, *long: str) -> bool:
        return any(o in long or re.match(rf"-[A-Za-z]*[{short}]", o) for o in options)
    if sub == "reset":
        return "--hard" in options or "--merge" in options
    if sub == "clean":
        options = [o for before, o in zip(["", *options], options) if not re.fullmatch(r"-[a-zA-Z]*e|--exclude", before)]
        return not any(o == "--dry-run" or re.match(r"-[a-df-zA-Z]*n", o) for o in options)
    if sub == "switch":
        return has("f", "--force", "--discard-changes")
    if sub == "restore":
        return not has("S", "--staged") or has("W", "--worktree")
    if sub == "branch":
        return has("D") or has("d", "--delete") and has("f", "--force")
    if sub == "checkout":
        names = [o for o in options if not o.startswith("-")]
        files = len(names) > 1 or any(re.search(r"^:|[*?\[]", o) or o == XARGS or (d / o).exists() for o in names for d in dirs)
        return "--" in args or has("f", "--force") or files and not has("bB")
    return False


NO_FILE = re.compile(r"&?\d|-|/dev/(null|stdout|stderr|tty)")
ANY_FILE = "any-file"  # stands for the files in a folder when the command doesn't name them


def option_values(words: list[str], flags: str | None, short: str | None, long: str | None) -> list[str]:
    """The values of an option: -o x, -ox, --output x, --output=x, and -sLo x with other `flags` before it."""
    out: list[str] = []
    for i, word in enumerate(words):
        value = None
        if short and (m := re.fullmatch(rf"-[{flags}]*{short}(.*)", word, re.S)):
            value = m.group(1)
        elif long and word.partition("=")[0] == long:
            value = word.partition("=")[2]
        if value is not None:
            out += [value] if value else words[i + 1:i + 2]
    return out


def output_targets(name: str, words: list[str]) -> list[str]:
    """What curl, sort, git, find, tar and unzip write, when their options make them write."""
    args = [a for a in words[1:] if not a.startswith("-")]
    if name == "git":
        return option_values(words, None, None, "--output")
    if name == "sort":
        return option_values(words, "bdfghiMnRrVcCmsuz", "o", "--output")
    if name == "curl":
        flags = "0-46aBfgGiIjJklLMnNOpqRsSvZ#"
        folder = (option_values(words, None, None, "--output-dir") or [""])[-1]
        targets = [t if NO_FILE.fullmatch(t) else os.path.join(folder, t) for t in option_values(words, flags, "o", "--output")]
        if any(re.match(rf"-[{flags}]*O|--remote-name", w) for w in words):
            names = [os.path.basename(a.split("?")[0]) for a in args if "/" in a and " " not in a and a != folder]
            targets += [os.path.join(folder, n or ANY_FILE) for n in names or [""]]
        return targets
    folders: list[str] = []
    if name == "find" and "-delete" in words:
        rest = words[1:]
        while rest and re.fullmatch(r"-[HLP]|-O\d", rest[0]):
            rest = rest[1:]
        end = next((i for i, w in enumerate(rest) if re.match(r"-|\\?\(|!", w)), len(rest))
        folders = rest[:end] or ["."]
    elif name == "tar" and len(words) > 1:
        flags = "^-fCbTXIgKNVHLF"  # all but those that take a value
        first = words[1] if not words[1].startswith("-") else ""  # tar xzf
        extracts = "x" in first or any(re.match(rf"-[{flags}]*x|--(extract|get)$", w) for w in words)
        prints = "O" in first or any(re.match(rf"-[{flags}]*O|--to-stdout$", w) for w in words)
        if extracts and not prints:
            folders = option_values(words, flags, "C", "--directory")[-1:] or ["."]
    elif name == "unzip" and args and not any(re.match(r"-[^-dxP]*[clptvzZ]", w) for w in words):
        folders = option_values(words, "^-dxP", "d", None)[-1:] or ["."]
    return [os.path.join(f, ANY_FILE) for f in folders]


def opens_pull_request(words: list[str]) -> bool:
    rest = [w for before, w in zip(words, words[1:]) if before not in ("-R", "--repo") and not re.match(r"-R|--repo", w)]
    dry = any(w == "--dry-run" and (before in ("--fill", "--draft", "-f", "-d") or not before.startswith("-"))
              for before, w in zip(rest, rest[1:]))
    return rest[:2] in (["pr", "create"], ["pr", "new"]) and not dry


# Specialists may make new files in the scratch folder, for long output. Nothing may run from there:
# the guard can't see what is in a file.
SCRATCH = Path("/tmp")
SCRATCH_CMDS = {"tee", "mkdir", "touch"}
INTERPRETERS = re.compile(r"(python|php|node|ruby|perl|make|deno|tsx|ts-node|lua|tclsh|Rscript)[\d.]*")
SCRATCH_PATH = re.compile(rf"(^|[^\w./]|^-\w)/*{SCRATCH}(/|$)")
SCRATCH_READERS = SCRATCH_CMDS | {"cat", "head", "tail", "grep", "egrep", "fgrep", "rg", "wc", "sort", "uniq", "cut", "tr", "jq", "diff", "cmp",
                                  "comm", "column", "ls", "find", "stat", "file", "du", "cd", "echo", "printf", "test", "[", "date", "true"}
RUNS_LATER = {"for", "while", "until", "select", "trap", "alias", "function", "coproc", "hash", "enable"}
SCRIPT_OPTION = {"awk", "gawk", "mawk", "sed"}
LAUNCHERS = {"timeout", "find", "xargs", "watch", "flock", "parallel", "script"}  # they run the shell named after them
TASK_RUNNERS = {"make", "npm", "pnpm", "yarn", "bun", "composer", "just", "rake"}  # they run what a file in the folder says


def in_scratch(root: Path, path: str, folder: Path) -> bool:
    """True for a path in the scratch folder that isn't in the project."""
    full = Path(re.sub("^//+", "/", os.path.normpath(folder / path)))
    return SCRATCH in (full, *full.parents) and rel_path(root, path, folder) is None


def scratch_file(root: Path, target: str) -> bool:
    """True for a plain path in the scratch folder that leads nowhere else: no link, repository or hidden file."""
    if not re.fullmatch(r"/[\w/.+@%:,=-]+", target) or re.search(r"/\.|^/tmp/*$", target) or not in_scratch(root, target, root):
        return False
    inside = [p for p in Path(target).parents if SCRATCH in p.parents]
    return SCRATCH.resolve() in Path(target).resolve().parents and not any((p / ".git").exists() for p in inside)


def plain_reader(seg: list[str]) -> bool:
    """True if a segment only reads: it can't run the file that the command before it wrote."""
    words, _ = split_redirects(seg)
    while words and words[0] in KEYWORDS:
        words = words[1:]
    if not words or words[0] in SCRATCH_READERS or words[0] in BLOCK_CLOSE | {"(", ")", "for"}:
        return not any(re.match(r"-(exec|ok|delete|f[lp])|--(pre|hostname-bin|compress-program)", w) for w in words)
    if words[0] == "sed":
        return len(words) > 2 and words[1] == "-n" and bool(re.fullmatch(r"[\d,$]+p", words[2])) and not any(
            w.startswith("-") for w in words[3:])
    return words[0] == "git" and words[1:2] in (["status"], ["log"], ["diff"], ["show"])


def only_reads_scratch(root: Path, parts: list[list[Segment]]) -> bool:
    """False if a command that writes a file in the scratch folder does more afterwards than read.

    There are too many ways to run a file, so this lists what may follow and not what may not.
    """
    def writes(seg: list[str]) -> bool:
        words, redirs = split_redirects(seg)
        words = strip_wrappers(words)
        return any(scratch_file(root, t) for t in write_targets(words if words[:1] == ["tee"] else [], redirs))
    writing = [any(writes(seg) for _, seg, _ in segs) for segs in parts]
    if not any(writing):
        return True
    # In a loop, in the background or in a function, what stands before the write may run after it.
    any_order = sum(writing) > 1 or any(
        after == "&" or after == "(" and seg != ["("] or RUNS_LATER & set(seg) or any(re.match(r"(PATH|LD_\w+)=", w) for w in seg)
        for segs in parts for _, seg, after in segs)
    for segs, own in zip(parts, writing):
        written = any_order or not own
        for _, seg, _ in segs:
            script = shell_script(seg)
            if script is not None and "$" not in script and len(parts) > 1 and "=" not in seg[0]:
                continue  # what it runs is checked as commands of its own
            if not plain_reader(seg):
                words, redirs = split_redirects(seg)
                used = [w.replace(str(root), "") for w in words + [t for op, t in redirs if "<" in op]]
                if written or any("tmp" in w or re.search(r"(^|[=:])/\S*[*?\[{]", w) for w in used):
                    return False
            written = written or writes(seg)
    return True


def runs_scratch(root: Path, words: list[str], redirs: list[tuple[str, str]], dirs: list[Path], reads: bool,
                 variables: Variables) -> bool:
    """True if a command runs a file from the scratch folder. `reads`: something in the same command names one."""
    def hit(path: str) -> bool:
        return any(in_scratch(root, p, d) for p in variables.expand(path) for d in dirs)
    name = os.path.basename(words[0])
    if name in LAUNCHERS:
        start = next((i for i, w in enumerate(words) if os.path.basename(w) in SHELLS), None)
        if start is None:
            return False
        if name in {"xargs", "parallel"}:
            return reads
        words, name = words[start:], os.path.basename(words[start])
    if name in TASK_RUNNERS and (any(in_scratch(root, ".", d) for d in dirs) or any(
            hit(p) for p in option_values(words, "", "[Cd]", "--prefix") + option_values(words, None, None, "--working-dir"))):
        return True
    if "/" in words[0] and hit(words[0]):
        return True
    if name in SCRIPT_OPTION:
        return any(hit(p) for p in option_values(words, "nErsuz", "f", "--file"))
    if name not in SHELLS | {"source", ".", "eval"} and not INTERPRETERS.fullmatch(name):
        return False
    if len(words) == 2 and words[1] in ("-v", "-V", "--version"):
        return False
    for before, word in zip(words, words[1:]):
        if hit(word):
            return True
        if SUBST in word or XARGS in word or word.startswith("<("):
            return reads
        if word in ("-c", "-m") and any(SUBST in w for w in words):
            return reads
        if word in ("-c", "-m") or not word.startswith("-") and re.search(r"[./]", word) and "=" not in word:
            return False  # its code, or a script from elsewhere: what follows are arguments
        if name not in SHELLS | {"source", ".", "eval"} and re.fullmatch(r"\w+", word) and not before.startswith("-"):
            return False  # a script without a dot, such as artisan, or a make target
    return reads or any(op == "<" and hit(t) for op, t in redirs)


def write_targets(words: list[str], redirs: list[tuple[str, str]]) -> list[str]:
    targets = [tgt for op, tgt in redirs
               if op.startswith(">") or op in ("&>", "&>>", "<>")]
    name = os.path.basename(words[0]) if words else ""
    targets = [t for t in targets + output_targets(name, words) if t and not NO_FILE.fullmatch(t)]
    if not words:
        return targets
    args = [a for a in words[1:] if not a.startswith("-")]
    if name == "tee":
        targets += args
    elif name in {"cp", "mv", "install", "ln", "rsync"} and args:
        targets.append(args[-1])
        if name == "mv":
            targets += args[:-1]
    elif name in WRITE_CMDS:
        if name in {"chmod", "chown"}:
            args = args[1:]
        targets += args
    elif name in IN_PLACE and any(IN_PLACE[name].match(a) for a in words[1:]):
        # the first plain argument is the script, unless the script is part of an option
        in_option = any(re.match(r"--(expression|file)=|-[ef].", a) for a in words[1:])
        targets += args if in_option else args[1:]
    return targets


def without_values(cmd: str, words: list[str]) -> str:
    """cmd without the texts and the SHOW CREATE in the SQL that a database client is given.

    A word such as 'update' in a text is no write. If the SQL isn't plainly a read, it stays as it is.
    """
    client = next((i for i, w in enumerate(words) if DB_CLIENT.fullmatch(os.path.basename(w))), len(words))
    args = words[client + 1:]
    given = option_values(args, "A-Za-z", "[ec]", "--execute") + option_values(args, None, None, "--command")
    if "sqlite3" in words[client:client + 1]:
        given += [w for w in args if " " in w]
    for sql in given:
        plain = re.sub(r"\\[gG]\s*$", "", sql)
        if cmd.count(sql) != 1 or SQL_UNSURE.search(plain) or ("'" in plain and '"' in plain):
            continue
        plain = re.sub(r"'[^']*'|\"[^\"]*\"", "''", plain)
        calls = re.findall(r"([\w.'\"]*)\s*\(", plain)
        if all(c == "" or SQL_CALLS.fullmatch(c) for c in calls) and all(SQL_READS.match(statement) for statement in plain.split(";")):
            cmd = cmd.replace(sql, SHOW_CREATE.sub(r"\1 show ", plain))
    return cmd


def approval_for_write(root: Path, name: str, words: list[str], target: str, folder: Path,
                       cfg: dict[str, Any], contained: bool = False) -> Decision:
    """Decision for a path the conductor's shell command writes: the same as for Edit and Write.

    `contained`: a path in a container. The project may be mounted anywhere in it, so the path
    counts as every project file it could be: /app/composer.json also as composer.json.
    """
    if name == "mkdir":
        return "allow", ""  # an empty folder changes nothing
    path = folder / os.path.expanduser(target)
    paths = [target]
    if target.endswith("/") or contained or path.is_dir():
        paths.append(os.path.join(target, "_"))  # anything in it
        if name in {"cp", "mv", "install", "ln", "rsync"}:
            paths += [os.path.join(target, os.path.basename(w)) for w in words[1:-1] if not w.startswith("-")]
    if contained:
        parts = [Path(os.path.normpath(folder / p)).parts[1:] for p in paths]
        return combine([check_path_write(None, root, "/".join(p[i:]), cfg, "/".join(p)) for p in parts for i in range(len(p))])
    return combine([check_path_write(None, root, rel_path(root, p, folder), cfg, p) for p in paths])


# ---------------------------------------------------------------- test lock


def lock_path(root: Path) -> Path:
    return root / ".claude" / "orchestra" / "test.lock"


def holder_id(data: dict[str, Any]) -> str:
    return str(data.get("agent_id") or f"main:{data.get('session_id', '')}")


def acquire_lock(root: Path, data: dict[str, Any], cmd: str) -> Decision:
    lp = lock_path(root)
    me = holder_id(data)
    try:
        cur = json.loads(lp.read_text())
        if cur.get("holder") != me and time.time() - float(cur.get("at", 0)) < LOCK_STALE_SECONDS:
            return "deny", ("orchestra guard: tests run one at a time; another run holds the lock "
                            f"({cur.get('role', '?')}: {str(cur.get('cmd', ''))[:80]}). Wait and retry.")
    except (OSError, ValueError):
        pass
    try:
        lp.parent.mkdir(parents=True, exist_ok=True)
        lp.write_text(json.dumps({"holder": me, "role": role_of(data) or "conductor",
                                  "cmd": cmd[:200], "at": time.time()}))
    except OSError:
        pass
    return "allow", ""


def release_lock(root: Path, data: dict[str, Any]) -> None:
    lp = lock_path(root)
    try:
        cur = json.loads(lp.read_text())
        if cur.get("holder") == holder_id(data):
            lp.unlink()
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------- bash check


def check_bash(role: str | None, root: Path, data: dict[str, Any], cfg: dict[str, Any]) -> Decision:
    cmd = str((data.get("tool_input") or {}).get("command", ""))
    cwd = Path(data.get("cwd") or root)
    active, rules = run_active(root), rules_for(role)
    where, variables = Cwd(cwd), Variables()
    try:
        parts = segments(cmd)
    except TooDeep:
        return "deny", "orchestra guard: this command is nested too deep to check; split it into simpler commands."
    if parts is None:
        if role is not None:
            return "deny", "orchestra guard: could not parse this command; split it into simpler commands."
        parts = segments(cmd, strict=False) or [rough_segments(cmd)]
        beside = ["has a part that could not be parsed"]
    else:
        beside = []  # what else the command does that may write a file

    test_res = [re.compile(p) for p in cfg_list(cfg, "test_patterns", DEFAULT_TEST_PATTERNS)]
    mig_res = [re.compile(p, re.I) for p in cfg_list(cfg, "migration_commands", DEFAULT_MIGRATION_COMMANDS)]
    comp_res = [re.compile(p) for p in cfg_list(cfg, "composer_commands", DEFAULT_COMPOSER_COMMANDS)]
    dep_res = [re.compile(p) for p in cfg_list(cfg, "dependency_commands", DEFAULT_DEPENDENCY_COMMANDS)]
    deploy_res = [re.compile(p) for p in cfg_list(cfg, "deploy_commands", DEFAULT_DEPLOY_COMMANDS)]
    dest_res = [re.compile(p, re.I) for p in cfg_list(cfg, "destructive_patterns", DEFAULT_DESTRUCTIVE)]

    decisions: list[Decision] = []
    is_test = False
    scratch = role is not None and role != UNREGISTERED
    reads = False  # something here names a file in the scratch folder, other than to redirect into it
    for segs in parts:
        for _, seg, _ in segs:
            variables.learn(seg)
            words, redirs = split_redirects(seg)
            reads = reads or any(SCRATCH_PATH.search(w.replace(str(root), ""))
                                 for w in words + [t for op, t in redirs if op == "<"])
    may_write_scratch = scratch and only_reads_scratch(root, parts)
    inner, inner_part, contained, seen = where, 0, False, []
    for part, (before, seg, after) in ((n, seg) for n, segs in enumerate(parts) for seg in segs):
        words, redirs = split_redirects(seg)
        words = strip_wrappers(words)
        if part != inner_part:  # a nested command may run from any folder used so far
            if not contained:
                seen = list(dict.fromkeys(seen + inner.seen))
            contained, inner_part = isinstance(parts[part], InContainer), part
            inner = Cwd(Path("/") if contained else cwd)
            if not contained:
                inner.dirs, inner.seen = list(seen), seen
        inner.enter(before, seg, words)
        dirs = list(inner.dirs)
        inner.leave(before, words, after)
        if not words and not redirs:
            continue
        if not words:
            words = [":"]  # "> file" alone still empties the file
        name = os.path.basename(words[0])
        line = " ".join(words)
        targets = write_targets(words, redirs)
        if scratch and not contained:
            if may_write_scratch:
                made, sent = write_targets(words, []), write_targets([], redirs)
                if name in SCRATCH_CMDS:
                    made = [t for t in made if not scratch_file(root, t)]
                targets = made + [t for t in sent if not scratch_file(root, t)]
            if runs_scratch(root, words, redirs, dirs, reads, variables):
                decisions.append(("deny", f"orchestra guard: {role} may not run a file from {SCRATCH}, because the guard "
                                          "can't see what is in it. Run its commands directly."))
        earlier = len(decisions)

        # git
        if name == "git":
            sub = git_sub(words)
            if sub in DENY_GIT_ALL:
                decisions.append(("deny", f"orchestra guard: no agent runs git {sub}; the user does that."))
            elif rules is not None and "git" in rules.checks and sub in GIT_MUTATING:
                decisions.append(("deny", f"orchestra guard: only the conductor changes git state (git {sub})."))
            elif role is None and sub == "commit":
                decisions.append(("ask", "orchestra guard: git commit needs the user's commit OK."))
            elif discards_work(words, dirs):
                decisions.append(("ask", f"orchestra guard: this git {sub} can throw work away and needs the user's approval.")
                                 if role is None else
                                 ("deny", f"orchestra guard: only the conductor changes git state (git {sub})."))
        if name == "gh" and len(words) > 2 and words[1] == "pr" and words[2] == "merge":
            decisions.append(("deny", "orchestra guard: no agent merges."))
        if name == "gh" and opens_pull_request(words):
            decisions.append(("ask", "orchestra guard: opening a pull request needs the user's approval.") if role is None else
                             ("deny", "orchestra guard: only the conductor opens a pull request."))

        # tests
        if any(r.search(line) for r in test_res):
            is_test = True
            if rules is not None and "tests" not in rules.grants:
                decisions.append(("deny", f"orchestra guard: only {TEST_RUNNERS} and the conductor run tests "
                                          f"({role} asked to run: {line[:80]}). Hand over to the {TEST_RUNNERS}."))

        # approval gates
        if any(r.search(line) for r in mig_res):
            if rules is not None and "migrations" not in rules.grants:
                decisions.append(("deny", f"orchestra guard: {role} may not run migrations."))
            else:
                decisions.append(("ask", "orchestra guard: running a migration needs the user's approval."))
        if any(r.search(line) for r in comp_res):
            if rules is not None and "dependencies" in rules.checks:
                decisions.append(("deny", "orchestra guard: only the conductor changes composer files."))
            else:
                decisions.append(("ask", "orchestra guard: composer changes need the user's approval."))
        before_args = line.split(" -- ")[0]  # what follows is no option: npm install x -- --dry-run
        if any(r.search(line) for r in dep_res) and not any(r.search(before_args) for r in LOCKED_INSTALL):
            if rules is not None and "dependencies" in rules.checks:
                decisions.append(("deny", "orchestra guard: only the conductor changes dependencies."))
            else:
                decisions.append(("ask", "orchestra guard: dependency changes need the user's approval."))
        if (rules is not None and "deploy" in rules.checks and any(r.search(line) for r in deploy_res)
                and not DRY_RUN.search(before_args)):
            decisions.append(("deny", "orchestra guard: no agent deploys or publishes; report the command, and the user runs it."))
        if any(r.search(line) for r in dest_res):
            decisions.append(("ask", "orchestra guard: destructive command or suite needs the user's approval."))

        if targets:
            if role is None:
                written = [(t, combine([approval_for_write(root, name, words, v, d, cfg, contained)
                                        for v in variables.expand(t) for d in dirs])) for t in targets]
                decisions += [d for _, d in written]
                rest = [t for t, d in written if d[0] != "ask"]
                if len(rest) < len(written):
                    # This write is what needs approval. Its other files (mv has two) only matter
                    # if they can make Claude Code drop the question: see the end of this function.
                    rest = [t for t in rest if re.search(r"(^|/)\.(?!\.?(/|$))", t)]
                beside += [f"writes {t}" for t in rest]
        elif name == "xargs" or contained or container_commands(words) or ((script := shell_script(seg)) is not None and "$" not in script):
            pass  # what it runs is checked as commands of its own
        elif not any(d[0] == "ask" for d in decisions[earlier:]):
            harmless = git_sub(words) in BESIDE_ASK_GIT if name == "git" else name in BESIDE_ASK
            if not harmless or any(w.startswith("--output") for w in words):
                beside.append(f"runs {name}")

        if rules is None:
            continue
        if "select-only" in rules.checks and DB_CLIENT.search(line):
            if SQL_WRITE.search(without_values(cmd, words)):
                decisions.append(("deny", f"orchestra guard: {role} may run SELECT queries only."))
            if re.search(r"(^|\s)(-f|--file)(\s|=|$)", line) or any(op == "<" for op, _ in redirs):
                decisions.append(("deny", "orchestra guard: put the SELECT inline (-c / -e) so it can be checked."))

        # read-only roles: no writing commands at all
        if not rules.writes:
            if (name in WRITE_CMDS and (targets or name not in SCRATCH_CMDS)) or (name in {"sed", "perl"} and re.search(r"\s(-i\S*|--in-place)\b", line)):
                decisions.append(("deny", f"orchestra guard: {role} is read-only ({name})."))
            elif targets:
                decisions.append(("deny", f"orchestra guard: {role} is read-only (writes a file)."))
            continue

        if contained:
            if targets:
                decisions.append(("deny", f"orchestra guard: {role} may not write files inside a container, because the "
                                          "guard can't tell which project files they are. Write them outside it."))
            continue

        # scoped roles: each written path must be in scope
        scope = scope_for(role, root, cfg)
        # A test file that may be anywhere (**/*_test.go) doesn't make every folder one for tests.
        folders = [g for g in scope if not (g.startswith("**/*") and g in rules.paths)]
        for t, rel in ((t, rel_path(root, t, d)) for w in targets
                       for t in variables.expand(w) for d in dirs):
            if (name == "mkdir" and rel is not None and not matches(rel, scope)
                    and not is_real_vendor(root, rel) and dir_in_scope(rel, folders)):
                continue  # a folder for files this role may write
            decisions.append(check_path_write(role, root, rel, cfg, t, holder_id(data)))
            if decisions[-1][0] != "ask":
                beside.append(f"writes {t}")

    if not active and role is None:
        return "allow", ""  # no run: the plugin stays out of the way
    result = combine(decisions)
    if result[0] == "ask" and beside:
        # In bypassPermissions mode Claude Code drops an "ask" when the same command also writes
        # a file it treats as sensitive (.claude/, .git/, .vscode/, ...). A "deny" always holds.
        return "deny", (f"{result[1]} The same command also {beside[0]}, which can skip that approval. "
                        "Run the command that needs approval in a call of its own.")
    if result[0] != "deny" and is_test and (rules is None or "tests" in rules.grants):
        lock = acquire_lock(root, data, cmd)
        if lock[0] == "deny":
            return lock
    return result


# ---------------------------------------------------------------- events


# An agent the conductor stops with TaskStop is gone for good, though Claude Code would wake it
# up for a message. SubagentStop doesn't fire for it, so what it holds is released here. The
# conductor lists an agent that had already finished itself: TaskStop fails for it, without a hook.
GONE = "This agent was stopped for good and replaced. Do nothing more and end now."


def stopped_path(root: Path) -> Path:
    return root / ".claude" / "orchestra" / "stopped.txt"


def is_stopped(root: Path, agent: Any) -> bool:
    try:
        return run_active(root) and str(agent) in stopped_path(root).read_text().splitlines()
    except OSError:
        return False


def agent_stopped(data: dict[str, Any]) -> None:
    """After TaskStop: free the agent's files and test lock, and remember it for the run."""
    task = data.get("tool_response")
    if not isinstance(task, dict) or task.get("task_type") == "local_bash" or not task.get("task_id"):
        return
    root, agent = project_root(data), str(task["task_id"])
    if run_active(root):
        with open(stopped_path(root), "a") as fh:
            fh.write(agent + "\n")
    release_claims(root, agent)
    release_lock(root, {"agent_id": agent})


def pre_tool_use(data: dict[str, Any]) -> Decision:
    if is_stopped(project_root(data), data.get("agent_id")):
        return "deny", f"orchestra guard: {GONE}"
    if data.get("tool_name") == "SendMessage":
        ti = data.get("tool_input") or {}
        if any(is_stopped(project_root(data), ti.get(k)) for k in ("to", "recipient")):
            return "deny", ("orchestra guard: that agent was stopped for good. Start a new one and put "
                            "what it needs to know in its brief.")
        root = project_root(data)
        bar = score_bar(load_config(root))[0]
        to = (ti.get("to"), ti.get("recipient"))
        if run_active(root) and any(a["score"] < bar for agent, a in scores(root).items() if agent in to):
            return "deny", f"orchestra guard: that agent's score is under the bar ({bar}). Stop it and start a new one."
        return "allow", ""
    if data.get("tool_name") == HANDBACK:
        return hand_over(data)
    if data.get("tool_name") == "Agent":
        return start_agent(data)
    root = project_root(data)
    role = role_of(data)
    if role in (None, "other") and not run_active(root):
        return "allow", ""  # outside a run only orchestra specialists are guarded
    cfg = load_config(root)
    tool = str(data.get("tool_name", ""))
    ti = data.get("tool_input") or {}
    cwd = Path(data.get("cwd") or root)

    if tool == "Bash":
        return check_bash(role, root, data, cfg)
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = ti.get("file_path") or ti.get("notebook_path") or ""
        if not path:
            return "allow", ""
        return check_path_write(role, root, rel_path(root, path, cwd), cfg, path, holder_id(data))
    return "allow", ""


DECIDING = re.compile(r"^\W*deciding\s+check\W*:", re.IGNORECASE | re.MULTILINE)


# In auto mode an agent hands its report over with this tool, and its closing text is not the
# report. What the check and the log need of the report is kept until the agent stops.
HANDBACK = "SubagentHandback"
NEEDS_CHECK = (
    "orchestra guard: end your report with the deciding check the conductor will re-run, "
    "as the last line: 'Deciding check: <one command> → <expected result>'.")


ASSESSMENT = {key: re.compile(rf"^\W*{key}\W*:[^\w<]*{value}", re.IGNORECASE | re.MULTILINE) for key, value in
              {"assessed": r"([\w-]+)", "fault": r"(agent|brief|plan)\b(?!.*\|)", "weight": r"(?<!-)(\d+)\b"}.items()}
NEEDS_ASSESSMENT = (
    "orchestra guard: your report needs these three lines: 'Assessed: <agent id from your brief>', "
    "'Fault: agent | brief | plan' and 'Weight: <a number from 1 to 100>'.")


def assessment(report: str, root: Path) -> dict[str, Any] | None:
    """The mistake an assessor weighed, or None if the report doesn't say it completely."""
    found = {key: m.group(1) for key, pattern in ASSESSMENT.items() if (m := pattern.search(report))}
    if len(found) < 3 or not 1 <= int(found["weight"]) <= 100:
        return None
    known = {e.get("agent_id") for e in log_lines(root) if e.get("event") == "start"}
    return {**found, "fault": found["fault"].lower(), "weight": int(found["weight"])} if found["assessed"] in known else None


def assesses(role: str | None) -> bool:
    rules = rules_for(role)
    return rules is not None and "assessment" in rules.checks


def report_facts(report: str) -> dict[str, Any]:
    found = RESULT.search(report)
    return {"result": found.group(1).lower() if found else None,
            "deciding_check": bool(DECIDING.search(report))}


def needs_check(role: str | None) -> bool:
    rules = rules_for(role)
    return rules is not None and "deciding-check" in rules.checks


def handback_path(data: dict[str, Any]) -> Path:
    agent = re.sub(r"[^\w-]", "_", holder_id(data))
    return project_root(data) / ".claude" / "orchestra" / f"handback-{agent}.json"


def handed_over(data: dict[str, Any]) -> dict[str, Any] | None:
    """Facts of the report this agent handed over, or None if it handed none over."""
    try:
        return json_dict(handback_path(data).read_text()) or None
    except OSError:
        return None


def hand_over(data: dict[str, Any]) -> Decision:
    """Send a report without a deciding check back once. A guard problem never loses a report."""
    role = role_of(data)
    if role in (None, "other"):
        return "allow", ""
    try:
        report = str((data.get("tool_input") or {}).get("message") or "")
        facts = report_facts(report)
        if assesses(role):
            facts["assessment"] = assessment(report, project_root(data))
        first = handed_over(data) is None
        path = handback_path(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(facts))
        if first and needs_check(role) and not facts["deciding_check"]:
            return "deny", NEEDS_CHECK
        if first and facts.get("assessment", True) is None:
            return "deny", NEEDS_ASSESSMENT
    except Exception as exc:
        print(f"orchestra guard: report not checked ({exc})", file=sys.stderr)
    return "allow", ""


def subagent_stop(data: dict[str, Any]) -> dict[str, Any] | None:
    role = role_of(data)
    rules = rules_for(role)
    if rules is not None and rules.owned:
        release_claims(project_root(data), holder_id(data))
    if data.get("agent_type") in CONDUCTOR and not started_by(data):
        return None  # Claude Code's own, such as a prompt suggestion: it carries the name of the session's agent
    if (not needs_check(role) or data.get("stop_hook_active") or handed_over(data)
            or is_stopped(project_root(data), data.get("agent_id"))):
        return None
    msg = data.get("last_assistant_message")
    if not isinstance(msg, str):
        return None  # field not provided by this Claude Code version
    if not DECIDING.search(msg):
        return {"decision": "block", "reason": NEEDS_CHECK}
    if assesses(role) and assessment(msg, project_root(data)) is None:
        return {"decision": "block", "reason": NEEDS_ASSESSMENT}
    return None


# ---------------------------------------------------------------- spawn log
#
# One JSON line per event, joined by agent_id. It holds no prompts, code, commands or
# paths, and a problem with it never changes a guard decision.

RESULT = re.compile(r"^\W*result\W*:\W*(done|blocked|needs decision)\b", re.IGNORECASE | re.MULTILINE)
TOKENS = {"input": "input_tokens", "output": "output_tokens",
          "cache_read": "cache_read_input_tokens", "cache_write": "cache_creation_input_tokens"}


def spawn_log_path(root: Path) -> Path:
    return root / ".claude" / "orchestra" / "log.jsonl"


def json_dict(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def log_lines(root: Path) -> list[dict[str, Any]]:
    """The spawn log, without lines that can't be read."""
    try:
        lines = spawn_log_path(root).read_text(encoding="utf-8").splitlines()
        return [e for e in map(json_dict, lines) if isinstance(e.get("agent_id"), str)]
    except OSError:
        return []


def transcript_usage(path: Any) -> tuple[str | None, dict[str, int] | None]:
    """Model and total tokens of an agent, from its transcript; None for what can't be read.

    A message can span several lines that repeat its usage, so only the last line of each
    message id counts.
    """
    if not isinstance(path, str):
        return None, None
    model: str | None = None
    usage: dict[str, dict[str, Any]] = {}
    try:
        with open(os.path.expanduser(path), encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh):
                entry = json_dict(line)
                msg = entry.get("message")
                if entry.get("type") != "assistant" or not isinstance(msg, dict):
                    continue
                if not isinstance(msg.get("usage"), dict) or msg.get("model") == "<synthetic>":
                    continue
                usage[str(msg.get("id") or f"line {n}")] = msg["usage"]
                model = str(msg["model"]) if msg.get("model") else model
    except OSError:
        return None, None
    if not usage:
        return model, None
    return model, {name: sum(u[key] for u in usage.values() if isinstance(u.get(key), int))
                   for name, key in TOKENS.items()}


def text_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def log_event(event: str, data: dict[str, Any]) -> None:
    """Add one event to the spawn log of the active run. Never raises."""
    try:
        role = role_of(data)
        root = project_root(data)
        if role is None or not run_active(root):
            return
        if role == UNREGISTERED:
            role = f"other:{data.get('agent_type')}"
        role = role.split()[0]  # a registered agent's role, without its name
        entry: dict[str, Any] = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "event": event, "agent_id": holder_id(data), "role": role}
        if event == "start":
            run = json_dict((root / ".claude" / "orchestra" / "run.json").read_text())
            entry.update({k: run.get(k) for k in ("ticket", "workflow", "mode")}, run=run.get("started"))
        elif event == "deny":
            entry["tool"] = data.get("tool_name")
        elif event == "stop":
            report = str(data.get("last_assistant_message") or "")
            facts = report_facts(report)
            if assesses(role_of(data)):
                facts = handed_over(data) or {**facts, "assessment": assessment(report, root)}
            elif not facts["deciding_check"]:
                facts = handed_over(data) or facts
            model, entry["tokens"] = transcript_usage(data.get("agent_transcript_path"))
            effort = data.get("effort")
            entry["model"] = model or text_or_none(data.get("model"))
            entry["effort"] = text_or_none(effort.get("level")) if isinstance(effort, dict) else None
            entry.update(facts)
        with open(spawn_log_path(root), "a", encoding="utf-8") as fh:
            if fcntl is not None:
                fcntl.flock(fh, fcntl.LOCK_EX)
            fh.write(json.dumps(entry) + "\n")
    except Exception as exc:  # the log is a record, not a rule
        print(f"orchestra guard: spawn log not written ({exc})", file=sys.stderr)


def log_summary(root: Path) -> str:
    """Table of the spawn log per role, model and effort."""
    try:
        lines = spawn_log_path(root).read_text(encoding="utf-8").splitlines()
    except OSError:
        return f"No spawn log in {root}."
    agents: dict[str, dict[str, Any]] = {}
    for e in map(json_dict, lines):
        if not e.get("agent_id"):
            continue
        a = agents.setdefault(e["agent_id"], {"model": None, "effort": None, "tokens": None,
                                              "denials": 0, "result": "no stop"})
        a["role"] = e.get("role")
        if e.get("event") == "deny":
            a["denials"] += 1
        elif e.get("event") == "start":
            a["result"] = "no stop"  # started again: its last stop no longer says how it ended
        elif e.get("event") == "stop":
            # An agent sent back keeps its transcript, so its last stop holds the whole total.
            a.update(model=e.get("model"), effort=e.get("effort"), tokens=e.get("tokens"),
                     result=e.get("result") or "no result")
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for a in agents.values():
        model = str(a["model"] or "?") + (f" ({a['effort']})" if a["effort"] else "")
        groups.setdefault((str(a["role"]), model), []).append(a)
    rows = [["role", "model", "agents", *TOKENS, "denials", "results"]]
    for (role, model), group in sorted(groups.items()):
        results = [a["result"] for a in group]
        rows.append([role, model, str(len(group)),
                     *(str(sum((a["tokens"] or {}).get(t, 0) for a in group)) for t in TOKENS),
                     str(sum(a["denials"] for a in group)),
                     ", ".join(f"{r}:{results.count(r)}" for r in sorted(set(results)))])
    return as_table(rows)


# ---------------------------------------------------------------- scores
#
# An assessor weighs each mistake from 1 to 100. An agent starts at 100 and loses the weight of
# its own mistakes; under the bar it is replaced.

DEFAULT_BAR = 75


# Model and effort, weakest first: the table in the conductor skill.
SETUPS = [("sonnet", "low"), ("sonnet", "medium"), ("opus", "medium"), ("opus", "high")]
SETUP_RUNS, MIN_SETUP_RUNS = 20, 10  # how many runs of a setup count, and how many it needs


def score_bar(cfg: dict[str, Any]) -> tuple[float, str]:
    """The bar, and what is wrong with the project's setting, if anything."""
    bar = cfg.get("score_bar", DEFAULT_BAR)
    if isinstance(bar, (int, float)) and not isinstance(bar, bool) and 0 <= bar <= 100:
        return bar, ""
    return DEFAULT_BAR, f"score_bar in .claude/orchestra.json must be a number from 0 to 100; {DEFAULT_BAR} is used."


def scores(root: Path) -> dict[str, dict[str, Any]]:
    """Role, score and number of mistakes of each agent that made one in this run."""
    try:
        started = str(json_dict((root / ".claude" / "orchestra" / "run.json").read_text()).get("started") or "")
    except OSError:
        started = ""
    return agent_scores([e for e in log_lines(root) if str(e.get("time")) >= started])


def agent_scores(lines: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    roles = {e.get("agent_id"): e.get("role") for e in lines if e.get("event") == "start"}
    # The last one of each assessor counts; an answer without an assessment takes nothing back.
    last = {e["agent_id"]: e["assessment"] for e in lines if e.get("event") == "stop" and e.get("assessment")}
    found: dict[str, dict[str, Any]] = {}
    for a in last.values():
        if not (isinstance(a, dict) and isinstance(a.get("assessed"), str) and isinstance(a.get("weight"), int)):
            continue  # not written by the guard
        if a.get("fault") == "agent":
            agent = found.setdefault(a["assessed"], {"role": roles.get(a["assessed"]), "score": 100, "mistakes": 0})
            agent["score"] = max(0, agent["score"] - a["weight"])
            agent["mistakes"] += 1
    return found


def score_table(root: Path) -> str:
    bar, problem = score_bar(load_config(root))
    rows = [["agent", "role", "score", "mistakes", "verdict"]]
    for agent, a in scores(root).items():
        verdict = "stopped" if is_stopped(root, agent) else "replace" if a["score"] < bar else "keep"
        rows.append([agent, str(a["role"]), str(a["score"]), str(a["mistakes"]), verdict])
    table = as_table(rows) if len(rows) > 1 else "No mistakes of an agent in this run."
    return "\n".join(filter(None, [table, f"The bar is {bar}: an agent under it is replaced.", problem]))


def setup_table(root: Path) -> str:
    """Score of each setup (role, model and effort) over its last runs, and what to use from now on."""
    bar, problem = score_bar(load_config(root))
    lines = log_lines(root)
    lost = {agent: a["score"] for agent, a in agent_scores(lines).items()}
    runs = {e["agent_id"]: e["run"] for e in lines if e.get("event") == "start" and text_or_none(e.get("run"))}
    stops = {e["agent_id"]: e for e in lines if e.get("event") == "stop" and text_or_none(e.get("model"))}
    setups: dict[tuple[str, str, str], dict[str, list[int]]] = {}  # the scores of its agents, per run
    for agent, run in runs.items():
        if agent in stops:
            e = stops[agent]
            model = next((m for m, _ in SETUPS if m in e["model"]), e["model"])
            setup = setups.setdefault((str(e.get("role")), model, str(e.get("effort") or "?")), {})
            setup.setdefault(run, []).append(lost.get(agent, 100))
    recent = {key: list(by_run.values())[-SETUP_RUNS:] for key, by_run in setups.items()}
    score = {key: sum(map(sum, r)) / sum(map(len, r)) for key, r in recent.items()}
    weak = {key for key, r in recent.items() if len(r) >= MIN_SETUP_RUNS and score[key] < bar}
    rows = [["role", "model", "effort", "runs", "agents", "score", "verdict"]]
    for key, r in sorted(recent.items()):
        verdict = "keep"
        if key in weak and key[1:] not in SETUPS:
            verdict = "not in the table"
        elif key in weak:
            stronger = SETUPS[SETUPS.index((key[1], key[2])) + 1:]
            use = next((s for s in stronger if (key[0], *s) not in weak), None)
            parts = [f"use {' '.join(use or stronger[-1])}"] if stronger else []
            verdict = ", ".join(parts + ([] if use else ["instructions need work"]))
        rows.append([*key, str(len(r)), str(sum(map(len, r))), f"{score[key]:.1f}", verdict])
    table = as_table(rows) if len(rows) > 1 else "No setup in the log yet."
    return "\n".join(filter(None, [table, f"The bar is {bar}, from {MIN_SETUP_RUNS} runs on.", problem]))


def as_table(rows: list[list[str]]) -> str:
    widths = [max(map(len, column)) for column in zip(*rows)]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in rows)


def main() -> int:
    if sys.argv[1:] == ["--log-summary"]:
        print(log_summary(project_root({})))
        return 0
    if sys.argv[1:] == ["--scores"]:
        print(score_table(project_root({})))
        return 0
    if sys.argv[1:] == ["--setups"]:
        print(setup_table(project_root({})))
        return 0
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0
    event = data.get("hook_event_name", "")
    log = os.environ.get("ORCHESTRA_GUARD_LOG")
    if log:  # opt-in debug trace: identifiers only, never tool content
        try:
            with open(log, "a") as fh:
                fh.write(json.dumps({k: data.get(k) for k in
                                     ("hook_event_name", "tool_name", "agent_type", "agent_id")}) + "\n")
        except OSError:
            pass
    try:
        if event == "PreToolUse":
            decision, reason = pre_tool_use(data)
            if decision != "allow":
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": reason,
                }}))
            if decision == "deny" and data.get("tool_name") != HANDBACK:
                log_event("deny", data)
        elif event in ("PostToolUse", "PostToolUseFailure"):
            if data.get("tool_name") == "Bash":
                release_lock(project_root(data), data)
            elif data.get("tool_name") == "TaskStop":
                agent_stopped(data)
        elif event == "SubagentStart":
            if is_stopped(project_root(data), data.get("agent_id")):
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "SubagentStart", "additionalContext": GONE}}))
            log_event("start", data)
        elif event == "SubagentStop":
            out = subagent_stop(data)
            if out:
                print(json.dumps(out))
            else:
                log_event("stop", data)
                if handed_over(data):
                    handback_path(data).unlink(missing_ok=True)
    except Exception as exc:  # fail closed for specialists, and for every agent during a run
        role = role_of(data)
        if event == "PreToolUse" and role not in (None, "other"):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": f"orchestra guard error ({type(exc).__name__}); denied to be safe.",
            }}))
            log_event("deny", data)
        else:
            print(f"orchestra guard error: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

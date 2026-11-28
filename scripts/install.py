"""Install SciSkills packs into a research project, or keep the repo's router in sync.

    python3 scripts/install.py list
    python3 scripts/install.py install --into ~/my-project --profile general
    python3 scripts/install.py install --into ~/my-project --packs core,compute-env --link
    python3 scripts/install.py install --into ~/my-project --profile math --hooks
    python3 scripts/install.py uninstall --into ~/my-project
    python3 scripts/install.py sync-router

Skills are copied (or symlinked with --link) into <project>/.claude/skills by default.
The router is always installed, and always written fresh, with a routing table listing
only the installed skills. A .sciskills.json manifest records what was installed so a
reinstall or uninstall touches nothing else. With --hooks, packs that ship Claude Code
hooks (the Lean pack does) also get them merged into <project>/.claude/settings.json;
uninstall removes exactly those entries. Standard library only.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import packs as P  # noqa: E402

MANIFEST = ".sciskills.json"
DEFAULT_SKILLS_DIR = ".claude/skills"


def plan(root, selected, packs):
    """Return [(skill name, source dir)] for the router plus every selected skill."""
    items = [(P.ROUTER, P.skill_path(packs[P.ROUTER_PACK], P.ROUTER))]
    for name in selected:
        for entry in packs[name]["skills"]:
            if entry["name"] != P.ROUTER:
                items.append((entry["name"], P.skill_path(packs[name], entry["name"])))
    for skill, source in items:
        if not (source / "SKILL.md").is_file():
            raise ValueError(f"{source.relative_to(root)}: missing SKILL.md")
    return items


def read_manifest(target):
    path = target / MANIFEST
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    # Only ever touch plain directory names recorded by a previous install.
    data["skills"] = [s for s in data.get("skills", []) if isinstance(s, str) and Path(s).name == s and s not in {"", ".", ".."}]
    return data


def remove_installed(target, manifest):
    for skill in manifest["skills"]:
        path = target / skill
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
    (target / MANIFEST).unlink(missing_ok=True)


CLAUDE_MD = Path("CLAUDE.md")
POINTER_START = "<!-- sciskills:start (added by SciSkills install --claude-md; uninstall removes it) -->"
POINTER_END = "<!-- sciskills:end -->"
POINTER_TEXT = ("This project uses SciSkills. Before reviewing, checking, fixing or extending scientific code here, "
                "load the `sciskills-start-here` skill and follow the skills it routes to.")
HOOKS_DIR = Path(".claude") / "sciskills-hooks"


def remove_pointer(project):
    path = project / CLAUDE_MD
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    start, end = text.find(POINTER_START), text.find(POINTER_END)
    if start < 0 or end < start:
        return
    text = (text[:start].rstrip("\n") + "\n" + text[end + len(POINTER_END):].lstrip("\n")).strip("\n")
    if text:
        path.write_text(text + "\n", encoding="utf-8")
    else:
        path.unlink()


def add_pointer(project):
    remove_pointer(project)
    path = project / CLAUDE_MD
    existing = path.read_text(encoding="utf-8").rstrip("\n") + "\n\n" if path.is_file() else ""
    path.write_text(f"{existing}{POINTER_START}\n{POINTER_TEXT}\n{POINTER_END}\n", encoding="utf-8")
SETTINGS = Path(".claude") / "settings.json"
AGENTS_DIR = Path(".claude") / "agents"


def hook_entries(packs, selected):
    """[(pack, event, matcher, script path, command)] for the selected packs' hooks."""
    entries = []
    for name in selected:
        for hook in packs[name].get("hooks", []):
            script = packs[name]["dir"] / hook["script"]
            command = f'python3 "$CLAUDE_PROJECT_DIR/{(HOOKS_DIR / name / script.name).as_posix()}"'
            entries.append((name, hook["event"], hook.get("matcher"), script, command))
    return entries


def read_settings(project):
    path = project / SETTINGS
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON ({exc}); fix it before installing hooks") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    return data


def remove_hooks(project, commands):
    """Delete settings entries whose command is one we installed, and our hook folder."""
    settings = read_settings(project)
    hooks = settings.get("hooks", {})
    for event in list(hooks):
        kept = []
        for group in hooks[event]:
            group = dict(group)
            group["hooks"] = [h for h in group.get("hooks", []) if h.get("command") not in commands]
            if group["hooks"]:
                kept.append(group)
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if "hooks" in settings and not hooks:
        del settings["hooks"]
    if (project / SETTINGS).is_file():
        (project / SETTINGS).write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    shutil.rmtree(project / HOOKS_DIR, ignore_errors=True)


def add_hooks(project, entries):
    settings = read_settings(project)
    hooks = settings.setdefault("hooks", {})
    for pack, event, matcher, script, command in entries:
        dest = project / HOOKS_DIR / pack
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(script, dest / script.name)
        group = {"hooks": [{"type": "command", "command": command}]}
        if matcher:
            group = {"matcher": matcher, **group}
        existing = [h.get("command") for g in hooks.get(event, []) for h in g.get("hooks", [])]
        if command not in existing:
            hooks.setdefault(event, []).append(group)
    (project / SETTINGS).parent.mkdir(parents=True, exist_ok=True)
    (project / SETTINGS).write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def agent_files(packs, selected):
    return [packs[name]["dir"] / rel for name in selected for rel in packs[name].get("agents", [])]


def install(root, project, selected, skills_dir=DEFAULT_SKILLS_DIR, link=False, dry_run=False, hooks=False,
            claude_md=False, agents=False):
    root, project = Path(root).resolve(), Path(project).expanduser().resolve()
    if not project.is_dir():
        raise ValueError(f"{project} is not a directory")
    if project == root or root in project.parents:
        raise ValueError("install into a research project, not into the SciSkills repo itself")
    packs = P.load_packs(root)
    items = plan(root, selected, packs)
    target = project / skills_dir
    previous = read_manifest(target) if target.is_dir() else None
    owned = set(previous["skills"]) if previous else set()
    clashes = [s for s, _ in items if (target / s).exists() and s not in owned]
    if clashes:
        raise ValueError(f"{target} already has skills not installed by SciSkills: {', '.join(clashes)}")
    router_text = P.with_routes((items[0][1] / "SKILL.md").read_text(encoding="utf-8"), P.render_routes(packs, selected))
    entries = hook_entries(packs, selected) if hooks else []
    if hooks and Path(skills_dir) != Path(DEFAULT_SKILLS_DIR):
        raise ValueError("hooks are a Claude Code feature; install them with the default .claude/skills folder")
    if hooks:
        read_settings(project)  # fail early on an unreadable settings file
    agent_paths = agent_files(packs, selected) if agents else []
    previous_agents = set(previous.get("agents", [])) if previous else set()
    clashing = [a.name for a in agent_paths if (project / AGENTS_DIR / a.name).exists() and a.name not in previous_agents]
    if clashing:
        raise ValueError(f"{project / AGENTS_DIR} already has agents not installed by SciSkills: {', '.join(clashing)}")
    if dry_run:
        return target, items
    if previous:
        remove_installed(target, previous)
        if previous.get("claude_md"):
            remove_pointer(project)
        for name in previous.get("agents", []):
            if Path(name).name == name:
                (project / AGENTS_DIR / name).unlink(missing_ok=True)
        if previous.get("hooks"):
            remove_hooks(project, set(previous["hooks"]))
    target.mkdir(parents=True, exist_ok=True)
    for skill, source in items:
        dest = target / skill
        if skill == P.ROUTER:
            # Written, never linked: its routing table depends on this install.
            shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__"))
            (dest / "SKILL.md").write_text(router_text, encoding="utf-8")
        elif link:
            os.symlink(source, dest, target_is_directory=True)
        else:
            shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__"))
    if entries:
        add_hooks(project, entries)
    if claude_md:
        add_pointer(project)
    for path in agent_paths:
        (project / AGENTS_DIR).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, project / AGENTS_DIR / path.name)
    manifest = {"source": str(root), "packs": selected, "skills": [s for s, _ in items], "mode": "link" if link else "copy",
                "hooks": [command for *_, command in entries], "claude_md": bool(claude_md),
                "agents": [p.name for p in agent_paths]}
    (target / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return target, items


def uninstall(project, skills_dir=DEFAULT_SKILLS_DIR):
    target = Path(project).expanduser().resolve() / skills_dir
    manifest = read_manifest(target) if target.is_dir() else None
    if not manifest:
        raise ValueError(f"no SciSkills install found in {target}")
    remove_installed(target, manifest)
    if manifest.get("hooks"):
        remove_hooks(Path(project).expanduser().resolve(), set(manifest["hooks"]))
    if manifest.get("claude_md"):
        remove_pointer(Path(project).expanduser().resolve())
    for name in manifest.get("agents", []):
        if Path(name).name == name:
            (Path(project).expanduser().resolve() / AGENTS_DIR / name).unlink(missing_ok=True)
    return target, manifest["skills"]


def sync_router(root):
    """Rewrite the repo's router to route to every pack. Returns True if it changed."""
    packs = P.load_packs(root)
    path = P.skill_path(packs[P.ROUTER_PACK], P.ROUTER) / "SKILL.md"
    old = path.read_text(encoding="utf-8")
    new = P.with_routes(old, P.render_routes(packs, list(P.resolve(packs, {}, everything=True))))
    if new != old:
        path.write_text(new, encoding="utf-8")
    return new != old


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="show packs and profiles")
    p = sub.add_parser("install", help="install packs into a project")
    p.add_argument("--into", type=Path, required=True, help="research project directory")
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--profile")
    choice.add_argument("--packs", help="comma-separated pack names")
    choice.add_argument("--all", action="store_true", help="every pack")
    p.add_argument("--skills-dir", default=DEFAULT_SKILLS_DIR, help=f"relative to the project (default {DEFAULT_SKILLS_DIR})")
    p.add_argument("--link", action="store_true", help="symlink skills so repo edits show up immediately")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--agents", action="store_true",
                   help="also install the packs' Claude Code subagents (such as science-reviewer) into .claude/agents")
    p.add_argument("--claude-md", action="store_true",
                   help="add a short marked block to the project's CLAUDE.md pointing the agent at the router")
    p.add_argument("--hooks", action="store_true",
                   help="also install the packs' Claude Code hooks into .claude/settings.json")
    u = sub.add_parser("uninstall", help="remove what a previous install added")
    u.add_argument("--into", type=Path, required=True)
    u.add_argument("--skills-dir", default=DEFAULT_SKILLS_DIR)
    sub.add_parser("sync-router", help="regenerate the repo router's routing table from pack.json files")
    args = parser.parse_args()
    root = P.REPO
    try:
        if args.command == "list":
            packs, profiles = P.load_packs(root), P.load_profiles(root)
            print("Packs:")
            for name, pack in packs.items():
                skills = ", ".join(s["name"] for s in pack["skills"])
                print(f"  {name:<14} {pack['description']}\n  {'':<14} skills: {skills}")
            print("Profiles:")
            for name, profile in profiles.items():
                print(f"  {name:<14} {', '.join(profile['packs'])}: {profile.get('description', '')}")
        elif args.command == "install":
            packs, profiles = P.load_packs(root), P.load_profiles(root)
            names = [n.strip() for n in args.packs.split(",") if n.strip()] if args.packs else None
            selected = P.resolve(packs, profiles, profile=args.profile, names=names, everything=args.all)
            target, items = install(root, args.into, selected, args.skills_dir, args.link, args.dry_run, args.hooks,
                                    args.claude_md, args.agents)
            verb = "Would install" if args.dry_run else "Installed"
            print(f"{verb} {len(items)} skills from {', '.join(selected)} into {target}:")
            for skill, _ in items:
                print(f"  {skill}")
            if args.hooks:
                entries = hook_entries(packs, selected)
                print(f"{verb} {len(entries)} hook(s) in {Path(args.into).expanduser() / SETTINGS}:" if entries
                      else "The selected packs have no hooks.")
                for pack, event, matcher, script, _ in entries:
                    print(f"  {event}{f' ({matcher})' if matcher else ''}: {pack}/{script.name}")
        elif args.command == "uninstall":
            target, skills = uninstall(args.into, args.skills_dir)
            print(f"Removed {len(skills)} skills from {target}")
        else:
            print("Router updated." if sync_router(root) else "Router already up to date.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

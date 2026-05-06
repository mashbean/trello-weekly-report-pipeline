#!/usr/bin/env python3
"""Extract a factual Trello weekly delta packet.

The script compares two Trello board JSON exports from the same board. It
prepares facts for a later PM/LLM synthesis step; it does not write final
meeting minutes.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


TZ = ZoneInfo("UTC")


def aliases(value: str) -> set[str]:
    return {item.strip().casefold() for item in value.split(",") if item.strip()}


def parse_z(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def fmt_dt(value: str | datetime | None) -> str:
    if isinstance(value, str):
        value = parse_z(value)
    if not value:
        return "-"
    return value.astimezone(TZ).strftime("%Y-%m-%d %H:%M")


def fmt_due(value: str | None) -> str:
    parsed = parse_z(value)
    if not parsed:
        return "-"
    return parsed.astimezone(TZ).strftime("%Y-%m-%d")


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def maps(data: dict) -> tuple[dict[str, str], set[str], dict[str, str]]:
    lists = {item["id"]: item.get("name", item["id"]) for item in data.get("lists", [])}
    closed_lists = {item["id"] for item in data.get("lists", []) if item.get("closed")}
    members = {
        item["id"]: item.get("fullName") or item.get("username") or item["id"]
        for item in data.get("members", [])
    }
    return lists, closed_lists, members


def labels(card: dict) -> list[str]:
    return [item.get("name") or item.get("color") or item.get("id", "") for item in card.get("labels", [])]


def member_names(card: dict, members: dict[str, str]) -> list[str]:
    return [members.get(member_id, member_id) for member_id in card.get("idMembers", [])] or ["Unassigned"]


def list_name(card: dict, list_map: dict[str, str]) -> str:
    return list_map.get(card.get("idList"), "?")


def card_name(card: dict) -> str:
    return (card.get("name") or "").replace("\n", " ").strip()


def list_matches(card: dict, list_map: dict[str, str], names: set[str]) -> bool:
    return list_name(card, list_map).casefold() in names


def is_real_card(card: dict, list_map: dict[str, str], closed_lists: set[str], ignore_lists: set[str]) -> bool:
    return (
        not card.get("closed")
        and card.get("idList") not in closed_lists
        and list_name(card, list_map).casefold() not in ignore_lists
    )


def action_card_id(action: dict) -> str | None:
    return ((action.get("data") or {}).get("card") or {}).get("id")


def one_line(card: dict, list_map: dict[str, str], members: dict[str, str]) -> str:
    member_text = ", ".join(member_names(card, members))
    label_values = labels(card)
    label_text = f"; labels: {', '.join(label_values)}" if label_values else ""
    due = fmt_due(card.get("due"))
    due_part = f"; due: {due}" if due != "-" else ""
    return f"{list_name(card, list_map)} | {card_name(card)} | members: {member_text}{label_text}{due_part}"


def action_summary(action: dict) -> str | None:
    data = action.get("data") or {}
    actor = (action.get("memberCreator") or {}).get("fullName") or "-"
    card = (data.get("card") or {}).get("name") or "-"
    typ = action.get("type")
    if typ == "commentCard":
        text = (data.get("text") or "").replace("\n", " ").strip()
        return f"{fmt_dt(action.get('date'))} | {actor} | comment | {card} | {text}"
    if typ == "createCard":
        return f"{fmt_dt(action.get('date'))} | {actor} | created card | {card}"
    if typ == "addAttachmentToCard":
        attachment = (data.get("attachment") or {}).get("name") or "attachment"
        return f"{fmt_dt(action.get('date'))} | {actor} | added attachment | {card} | {attachment}"
    if typ in {"addMemberToCard", "removeMemberFromCard"}:
        member = (data.get("member") or {}).get("name") or "-"
        verb = "added member" if typ == "addMemberToCard" else "removed member"
        return f"{fmt_dt(action.get('date'))} | {actor} | {verb} | {card} | {member}"
    if typ == "updateCard":
        old = data.get("old") or {}
        keys = set(old)
        interesting = keys & {"desc", "name", "due", "dueComplete", "idList", "idLabels"}
        if not interesting:
            return None
        if "idList" in interesting:
            before = (data.get("listBefore") or {}).get("name") or "?"
            after = (data.get("listAfter") or {}).get("name") or "?"
            return f"{fmt_dt(action.get('date'))} | {actor} | moved card | {card} | {before} -> {after}"
        return f"{fmt_dt(action.get('date'))} | {actor} | updated {','.join(sorted(interesting))} | {card}"
    return None


def build_delta(old: dict, new: dict, cfg: argparse.Namespace) -> dict:
    old_lists, old_closed_lists, old_members = maps(old)
    new_lists, new_closed_lists, new_members = maps(new)
    old_cards = {item["id"]: item for item in old.get("cards", [])}
    new_cards = {item["id"]: item for item in new.get("cards", [])}
    old_ids = set(old_cards)
    new_ids = set(new_cards)
    common = old_ids & new_ids

    focus_lists = aliases(cfg.focus_list)
    operation_lists = aliases(cfg.operation_list)
    todo_lists = aliases(cfg.todo_list)
    done_lists = aliases(cfg.done_list)
    archive_lists = aliases(cfg.archive_list)
    ignore_lists = aliases(cfg.ignore_list)
    active_lists = focus_lists | operation_lists

    old_action_ids = {item["id"] for item in old.get("actions", [])}
    new_actions = [item for item in new.get("actions", []) if item["id"] not in old_action_ids]
    actions_by_card: dict[str, list[dict]] = defaultdict(list)
    for action in new_actions:
        cid = action_card_id(action)
        if cid:
            actions_by_card[cid].append(action)

    added = [
        new_cards[cid]
        for cid in new_ids - old_ids
        if is_real_card(new_cards[cid], new_lists, new_closed_lists, ignore_lists)
    ]
    removed = [
        old_cards[cid]
        for cid in old_ids - new_ids
        if is_real_card(old_cards[cid], old_lists, old_closed_lists, ignore_lists)
    ]

    moved = []
    changed = []
    for cid in common:
        old_card = old_cards[cid]
        new_card = new_cards[cid]
        if not is_real_card(new_card, new_lists, new_closed_lists, ignore_lists):
            continue
        old_list = list_name(old_card, old_lists)
        new_list = list_name(new_card, new_lists)
        if old_card.get("idList") != new_card.get("idList"):
            moved.append((old_card, new_card, old_list, new_list))
        changes = []
        for key in ("name", "desc", "due", "dueComplete"):
            if old_card.get(key) != new_card.get(key):
                changes.append(key)
        if set(old_card.get("idMembers", [])) != set(new_card.get("idMembers", [])):
            changes.append("members")
        if set(item.get("id") for item in old_card.get("labels", [])) != set(
            item.get("id") for item in new_card.get("labels", [])
        ):
            changes.append("labels")
        if changes or actions_by_card.get(cid):
            changed.append((new_card, changes))

    focus = [
        card
        for card in new.get("cards", [])
        if is_real_card(card, new_lists, new_closed_lists, ignore_lists)
        and list_matches(card, new_lists, focus_lists)
    ]
    focus.sort(key=lambda card: card.get("pos", 0))

    completed = [new_card for _, new_card, _, new_list in moved if new_list.casefold() in done_lists]
    archived = [new_card for _, new_card, _, new_list in moved if new_list.casefold() in archive_lists]
    backlog = [
        card
        for card in added
        if list_matches(card, new_lists, todo_lists)
    ]

    now = parse_z(new.get("dateLastView")) or datetime.now(timezone.utc)
    old_cutoff = parse_z(old.get("dateLastActivity"))
    overdue = []
    stale = []
    for card in new.get("cards", []):
        if not is_real_card(card, new_lists, new_closed_lists, ignore_lists):
            continue
        if list_name(card, new_lists).casefold() not in active_lists:
            continue
        due = parse_z(card.get("due"))
        if due and due.astimezone(TZ) < now.astimezone(TZ) and not card.get("dueComplete"):
            overdue.append(card)
        last = parse_z(card.get("dateLastActivity"))
        if old_cutoff and last and last <= old_cutoff:
            stale.append(card)

    return {
        "new_lists": new_lists,
        "new_members": new_members,
        "new_actions": new_actions,
        "actions_by_card": actions_by_card,
        "added": added,
        "removed": removed,
        "moved": moved,
        "changed": changed,
        "focus": focus,
        "completed": completed,
        "archived": archived,
        "backlog": backlog,
        "overdue": overdue,
        "stale": stale,
    }


def render_markdown(old_path: Path, new_path: Path, old: dict, new: dict, delta: dict) -> str:
    new_lists = delta["new_lists"]
    new_members = delta["new_members"]
    lines: list[str] = []
    lines.append("# Trello Weekly Delta Packet")
    lines.append("")
    lines.append(f"- Older file: `{old_path}`")
    lines.append(f"- Newer file: `{new_path}`")
    lines.append(f"- Old last activity: {fmt_dt(old.get('dateLastActivity'))}")
    lines.append(f"- New last view: {fmt_dt(new.get('dateLastView'))}")
    lines.append("")

    lines.append("## Focus Order")
    lines.append("Focus cards are listed by Trello position; top means higher priority.")
    for idx, card in enumerate(delta["focus"], 1):
        lines.append(f"{idx}. {one_line(card, new_lists, new_members)}")
        if card.get("desc"):
            desc = card["desc"].replace("\n", " / ").strip()
            lines.append(f"   - desc: {desc[:280]}")
    if not delta["focus"]:
        lines.append("- None")
    lines.append("")

    lines.append("## Counts")
    lines.append(f"- Added active cards: {len(delta['added'])}")
    lines.append(f"- Removed active cards: {len(delta['removed'])}")
    lines.append(f"- Moved cards: {len(delta['moved'])}")
    lines.append(f"- Completed cards: {len(delta['completed'])}")
    lines.append(f"- Archived cards: {len(delta['archived'])}")
    lines.append(f"- Changed/commented cards: {len(delta['changed'])}")
    lines.append(f"- New actions: {len(delta['new_actions'])} / {dict(Counter(a.get('type') for a in delta['new_actions']))}")
    lines.append("")

    for title, cards in (
        ("Added Cards", delta["added"]),
        ("Completed Cards", delta["completed"]),
        ("Archived Cards", delta["archived"]),
        ("New Backlog/Todo Cards", delta["backlog"]),
    ):
        lines.append(f"## {title}")
        for card in cards:
            lines.append(f"- {one_line(card, new_lists, new_members)}")
            if card.get("desc"):
                lines.append(f"  - desc: {card['desc'].replace(chr(10), ' / ')[:300]}")
        if not cards:
            lines.append("- None")
        lines.append("")

    lines.append("## Moved Cards")
    for _, new_card, old_list, new_list in delta["moved"]:
        lines.append(f"- {card_name(new_card)} | {old_list} -> {new_list}")
    if not delta["moved"]:
        lines.append("- None")
    lines.append("")

    lines.append("## Changed / Commented Cards")
    for card, changes in delta["changed"]:
        lines.append(f"### {one_line(card, new_lists, new_members)}")
        if changes:
            lines.append(f"- changed fields: {', '.join(changes)}")
        for action in sorted(delta["actions_by_card"].get(card["id"], []), key=lambda item: item.get("date", "")):
            summary = action_summary(action)
            if summary:
                lines.append(f"- {summary}")
        if card.get("desc"):
            lines.append(f"- current desc: {card['desc'].replace(chr(10), ' / ')[:500]}")
    if not delta["changed"]:
        lines.append("- None")
    lines.append("")

    lines.append("## Alert Candidates")
    lines.append("### Overdue")
    for card in delta["overdue"]:
        lines.append(f"- {one_line(card, new_lists, new_members)}")
    if not delta["overdue"]:
        lines.append("- None")
    lines.append("")
    lines.append("### Stale During Period")
    for card in delta["stale"]:
        lines.append(f"- {one_line(card, new_lists, new_members)}")
    if not delta["stale"]:
        lines.append("- None")
    lines.append("")

    lines.append("## PM Synthesis Reminder")
    lines.append("- Do not paste this packet directly into the final report.")
    lines.append("- Use `prompts/pm-synthesis.md` to turn facts into meeting minutes.")
    lines.append("- Focus order must remain unchanged.")
    lines.append("- Translate any sprint-size estimates into calendar time for your team.")
    return "\n".join(lines) + "\n"


def main() -> None:
    global TZ
    parser = argparse.ArgumentParser(description="Extract Trello weekly delta packet.")
    parser.add_argument("--old", required=True, type=Path, help="Older Trello JSON export")
    parser.add_argument("--new", required=True, type=Path, help="Newer Trello JSON export")
    parser.add_argument("--out", required=True, type=Path, help="Output Markdown path")
    parser.add_argument("--timezone", default="UTC", help="IANA timezone for displayed dates")
    parser.add_argument("--focus-list", default="Sprint,This Week,Focus")
    parser.add_argument("--operation-list", default="Operation,Operations,Ops,operation")
    parser.add_argument("--todo-list", default="To-do,Todo,Backlog,Later")
    parser.add_argument("--done-list", default="Done,Complete,Completed")
    parser.add_argument("--archive-list", default="Archive,Archived")
    parser.add_argument("--ignore-list", default="Getting Started")
    args = parser.parse_args()

    TZ = ZoneInfo(args.timezone)
    old = load(args.old)
    new = load(args.new)
    delta = build_delta(old, new, args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_markdown(args.old, args.new, old, new, delta), encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()

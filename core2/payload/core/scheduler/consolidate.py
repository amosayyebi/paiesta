"""Paiesta Mind consolidation (Stage 2): Chronicle episodes -> QAD memories.

Offline, deterministic and bounded. No LLM is called here; the optional model
extractor is a later upgrade. Memories, evidence and the Chronicle watermark
are committed to QAD in one transaction, so a rerun after an interruption is
idempotent.
"""
import datetime
import json
import os
import pathlib
import sqlite3
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp"
if str(MCP) not in sys.path:
    sys.path.insert(0, str(MCP))

import mind_core  # noqa: E402
import qad  # noqa: E402
import skill_engine  # noqa: E402

ROUTER = "http://127.0.0.1:" + os.environ.get("PAIESTA_INFERENCE_PORT", "9931")
WATERMARK_KEY = "chronicle_watermark"


def router_busy(base=ROUTER, timeout=2):
    """Check active inference slots; a loaded idle model is not busy."""
    try:
        with urllib.request.urlopen(base + "/slots", timeout=timeout) as response:
            slots = json.loads(response.read().decode("utf-8"))
        if any(slot.get("is_processing") for slot in slots):
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _slug(text):
    tokens = mind_core.content_tokens(text)
    return "-".join(tokens[:2])[:48] or "general"


def extract(episodes):
    """Deterministic candidate memories from episodes."""
    out = []
    for episode in episodes:
        content = (episode.get("content") or "").strip()
        if not content:
            continue
        kind, outcome = episode.get("kind", ""), episode.get("outcome", "")
        topic = episode.get("tool") or _slug(content)
        try:
            portable = json.loads(episode.get("portable_json") or "{}")
        except (ValueError, TypeError):
            portable = {}
        if not isinstance(portable, dict):
            portable = {}
        verified = kind in ("outcome", "task") or (kind in ("tool_result", "task_completed") and portable.get("verified") is True)
        if outcome == "success" and verified:
            out.append({"subject": "outcome/" + topic, "content": content[:500], "confidence": 0.8,
                        "importance": 0.6, "episode": episode["id"]})
        elif outcome in ("failed", "uncertain") and kind in ("outcome", "task", "tool_result", "task_failed"):
            out.append({"subject": "mistake/" + topic, "content": ("درس: " + content)[:500],
                        "confidence": 0.5, "importance": 0.7, "episode": episode["id"]})
    return out


def digests(episodes):
    """Daily and weekly digest memories for the consumed episodes."""
    out = []
    by_day = {}
    for episode in episodes:
        day = (episode.get("ts") or "")[:10]
        if len(day) == 10:
            by_day.setdefault(day, []).append(episode)

    def summary(day, eps):
        ok = sum(1 for e in eps if e.get("outcome") == "success")
        bad = sum(1 for e in eps if e.get("outcome") in ("failed", "uncertain"))
        learned = [e["content"][:120] for e in eps if e.get("outcome") == "success"][:3]
        failed = [e["content"][:120] for e in eps if e.get("outcome") in ("failed", "uncertain")][:3]
        text = f"روز {day}: {len(eps)} رویداد، {ok} موفق، {bad} ناموفق."
        if learned:
            text += " یاد گرفتم: " + " | ".join(learned)
        if failed:
            text += " شکست: " + " | ".join(failed)
        return text[:600]

    weeks = {}
    for day, eps in sorted(by_day.items()):
        out.append({"subject": f"digest/{day}", "content": summary(day, eps), "confidence": 0.7,
                    "importance": 0.4, "episode": eps[-1]["id"]})
        try:
            iso = datetime.date.fromisoformat(day).isocalendar()
            key = f"{iso[0]}-W{iso[1]:02d}"
        except ValueError:
            continue
        weeks.setdefault(key, []).extend(eps)
    for key, eps in sorted(weeks.items()):
        ok = sum(1 for e in eps if e.get("outcome") == "success")
        bad = sum(1 for e in eps if e.get("outcome") in ("failed", "uncertain"))
        out.append({"subject": f"digest/{key}", "content": f"هفتهٔ {key}: {len(eps)} رویداد، {ok} موفق، {bad} ناموفق."[:300],
                    "confidence": 0.7, "importance": 0.4, "episode": eps[-1]["id"]})
    return out


def _cross_subject_duplicate(conn, content):
    terms = mind_core.query_terms(content)[:6]
    if not terms:
        return None
    match = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
    rows = conn.execute(
        "SELECT m.id, m.content FROM memories_fts JOIN memories m ON m.id = memories_fts.rowid "
        "WHERE memories_fts MATCH ? AND m.status='active' LIMIT 10", (match,)).fetchall()
    for memory_id, old in rows:
        if mind_core.same_fact(old, content):
            return memory_id
    return None


def _apply(conn, candidate, now):
    """ADD / UPDATE / SUPERSEDE / NOOP decision, applied inside the open transaction."""
    subject, content = candidate["subject"], candidate["content"]
    rows = conn.execute("SELECT id, content FROM memories WHERE subject=? AND status='active' ORDER BY id",
                        (subject,)).fetchall()
    for memory_id, old in rows:
        if mind_core.norm(old) == mind_core.norm(content):
            conn.execute("INSERT INTO memory_evidence(memory_id, episode_id, relation, created_utc) VALUES (?,?,?,?)",
                         (memory_id, candidate["episode"], "noop", now))
            return "noop", memory_id
    duplicate = _cross_subject_duplicate(conn, content)
    if duplicate and not rows:
        conn.execute("INSERT INTO memory_evidence(memory_id, episode_id, relation, created_utc) VALUES (?,?,?,?)",
                     (duplicate, candidate["episode"], "duplicate", now))
        return "noop", duplicate
    superseded = [memory_id for memory_id, old in rows if mind_core.same_fact(old, content)]
    cur = conn.execute(
        "INSERT INTO memories(subject,content,source,created_utc,updated_utc,confidence,status,importance,source_episode) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (subject, content, "consolidate", now, now, candidate.get("confidence", 0.8), "active",
         candidate.get("importance", 0.5), candidate["episode"]))
    new_id = cur.lastrowid
    for memory_id in superseded:
        conn.execute("UPDATE memories SET status='superseded', superseded_by=?, updated_utc=? WHERE id=?",
                     (new_id, now, memory_id))
    conn.execute("INSERT INTO memories_fts(rowid, subject_norm, content_norm) VALUES (?,?,?)",
                 (new_id, mind_core.norm(subject), mind_core.norm(content)))
    qad.enforce_subject_cap(conn, subject)
    conn.execute("INSERT INTO memory_evidence(memory_id, episode_id, relation, created_utc) VALUES (?,?,?,?)",
                 (new_id, candidate["episode"], "supersede" if superseded else "supports", now))
    return ("supersede" if superseded else "add"), new_id


def consolidate(max_episodes=20, now=None):
    max_episodes = max(1, min(int(max_episodes), 100))
    if not mind_core.consolidation_enabled():
        return {"ok": False, "disabled": True}
    if router_busy():
        return {"ok": True, "postponed": True, "reason": "chat model active"}
    now = now or mind_core.now_utc()

    conn = sqlite3.connect(str(mind_core.qad_db()), timeout=15)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        qad.ensure_schema(conn)
        row = conn.execute("SELECT value FROM mind_state WHERE key=?", (WATERMARK_KEY,)).fetchone()
        watermark = int(row[0]) if row else 0
        episodes = mind_core.chronicle_episodes(after_id=watermark, limit=max_episodes)
        if not episodes:
            return {"ok": True, "episodes": 0, "added": 0, "superseded": 0, "noop": 0, "digests": 0}
        candidates = extract(episodes) + digests(episodes)
        counts = {"add": 0, "supersede": 0, "noop": 0}
        conn.execute("BEGIN IMMEDIATE")
        for candidate in candidates:
            decision, _ = _apply(conn, candidate, now)
            counts[decision] += 1
        archived = qad.archive_low_scores(conn, now=datetime.datetime.fromisoformat(now))
        last_id = episodes[-1]["id"]
        conn.execute("INSERT INTO mind_state(key, value, updated_utc) VALUES (?,?,?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_utc=excluded.updated_utc",
                     (WATERMARK_KEY, str(last_id), now))
        conn.commit()
        result = {"ok": True, "episodes": len(episodes), "watermark": last_id,
                  "added": counts["add"], "superseded": counts["supersede"], "noop": counts["noop"],
                  "digests": sum(1 for c in candidates if c["subject"].startswith("digest/")),
                  "archived": len(archived)}
        try:
            proposals = skill_engine.compile_proposals()
            result["skill_proposals"] = proposals.get("count", 0)
        except Exception as exc:  # noqa: BLE001 - a skillbook error must not undo QAD consolidation
            result["skill_proposals"] = 0
            result["skill_error"] = str(exc)[:200]
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

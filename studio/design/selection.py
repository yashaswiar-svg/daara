"""Interactive selection sessions and offline edit previews for creative versions."""

import base64
import io
import json

from PIL import Image

from studio.design import db, editing, masks, versions as v


def _encode(raw):
    return base64.b64encode(raw).decode("ascii")


def _entry(raw_png, region=None, hint=""):
    return {"mask": _encode(raw_png), "region": region, "hint": hint or ""}


def _load(conn, pid, vid):
    owner = v.owner_id()
    project = db.project(conn, v._id(pid), owner)
    version = db.version(conn, v._id(vid, "version"), owner)
    if version["project_id"] != project["id"]:
        raise ValueError("The version belongs to another project.")
    return owner, project, version


def _size(version):
    return (version["width"], version["height"])


def _initial_mask(version, owner):
    if version["mask_rel"]:
        raw = (v.design_root(owner) / version["project_id"] / version["mask_rel"]).read_bytes()
        return masks.from_png(raw, _size(version)), json.loads(version["selected_region_json"] or "null")
    return masks.blank(_size(version)), None


def _session(conn, vid, owner):
    return conn.execute(
        "SELECT * FROM selection_sessions WHERE id = ? AND owner_id = ?", (vid, owner)
    ).fetchone()


def _history(row):
    if not row:
        return [], 0, None, ""
    try:
        entries = json.loads(row["history_json"])
    except (TypeError, ValueError):
        entries = []
    if not isinstance(entries, list) or not entries:
        return [], 0, None, ""
    cursor = max(0, min(int(row["cursor"]), len(entries) - 1))
    region = json.loads(row["region_json"]) if row["region_json"] else None
    return entries, cursor, region, ""


def _state(pid, vid, mask, region=None, hint=""):
    selected = int(mask.sum())
    return {
        "version_id": vid,
        "mask_url": f"/api/design/projects/{pid}/selection/mask?version_id={vid}",
        "mask_base64": _encode(masks.to_png(mask)),
        "region": region,
        "hint": hint,
        "stats": {
            "width": mask.shape[1],
            "height": mask.shape[0],
            "selected_pixels": selected,
            "fraction": round(selected / max(1, mask.size), 4),
        },
        "can_undo": False,
        "can_redo": False,
        "history_depth": 1,
        "cursor": 0,
    }


def _persist(conn, owner, pid, vid, entries, cursor, region, hint):
    raw = base64.b64decode(entries[cursor]["mask"])
    rel = f"selections/{vid}.png"
    v.check_quota(owner, len(raw))
    v._write(v._path(pid, rel), raw)
    stamp = db.now()
    conn.execute(
        "INSERT INTO selection_sessions "
        "(id, project_id, version_id, owner_id, mask_rel, history_json, cursor, region_json, created, updated) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET mask_rel = excluded.mask_rel, "
        "history_json = excluded.history_json, cursor = excluded.cursor, "
        "region_json = excluded.region_json, updated = excluded.updated",
        (
            vid, pid, vid, owner, rel, json.dumps(entries, ensure_ascii=False),
            cursor, v._json(region), stamp, stamp,
        ),
    )


def get_session(pid, vid):
    with db.connect() as conn:
        owner, _, version = _load(conn, pid, vid)
        row = _session(conn, vid, owner)
        entries, cursor, region, _ = _history(row)
        if entries:
            mask = masks.from_png(base64.b64decode(entries[cursor]["mask"]), _size(version))
            hint = entries[cursor].get("hint", "")
        else:
            mask, region = _initial_mask(version, owner)
            hint = ""
        state = _state(pid, vid, mask, region, hint)
        state["can_undo"] = cursor > 0
        state["can_redo"] = cursor < len(entries) - 1
        state["history_depth"] = max(1, len(entries))
        state["cursor"] = cursor
        return state


def session_mask_png(pid, vid):
    with db.connect() as conn:
        owner, _, version = _load(conn, pid, vid)
        row = _session(conn, vid, owner)
        entries, cursor, _, _ = _history(row)
        if entries:
            return base64.b64decode(entries[cursor]["mask"])
        mask, _ = _initial_mask(version, owner)
        return masks.to_png(mask)


def apply_selection(pid, vid, tool, geometry=None, feather=0):
    if tool not in masks.TOOLS:
        raise ValueError("Choose a supported selection tool.")
    feather = masks._number(feather, "feather", 0, masks.MAX_FEATHER, 0)
    with db.connect() as conn:
        owner, project, version = _load(conn, pid, vid)
        row = _session(conn, vid, owner)
        entries, cursor, region, _ = _history(row)
        if not entries:
            mask, region = _initial_mask(version, owner)
            entries = [_entry(masks.to_png(mask), region)]
            cursor = 0
        else:
            mask = masks.from_png(base64.b64decode(entries[cursor]["mask"]), _size(version))
            region = entries[cursor].get("region")
        if tool in ("undo", "redo"):
            target = cursor - 1 if tool == "undo" else cursor + 1
            if target < 0 or target >= len(entries):
                raise ValueError("Nothing to " + tool + ".")
            cursor = target
            chosen = entries[cursor]
            mask = masks.from_png(base64.b64decode(chosen["mask"]), _size(version))
            region = chosen.get("region")
            hint = chosen.get("hint", "")
            _persist(conn, owner, pid, vid, entries, cursor, region, hint)
        else:
            geometry = geometry if isinstance(geometry, dict) else {}
            if tool == "component":
                geometry["feather"] = feather
            mask, tool_region, hint = masks.apply_tool(
                mask, tool, geometry, project["origin_photo_id"], _size(version)
            )
            if tool_region:
                region = tool_region
            entries = entries[: cursor + 1]
            entries.append(_entry(masks.to_png(mask), region, hint))
            if len(entries) > masks.HISTORY_LIMIT:
                entries = entries[-masks.HISTORY_LIMIT :]
            cursor = len(entries) - 1
            _persist(conn, owner, pid, vid, entries, cursor, region, hint)
        state = _state(pid, vid, mask, region, hint)
        state["can_undo"] = cursor > 0
        state["can_redo"] = cursor < len(entries) - 1
        state["history_depth"] = len(entries)
        state["cursor"] = cursor
        return state


def preview(pid, vid, operation, params=None, feather=0, mask_base64=None):
    with db.connect() as conn:
        owner, _, version = _load(conn, pid, vid)
        im, _ = v._decode(v._version_bytes(version))
        if mask_base64:
            raw = v.decode_base64(mask_base64)
            mask = masks.from_png(raw, _size(version))
        else:
            row = _session(conn, vid, owner)
            entries, cursor, _, _ = _history(row)
            if entries:
                mask = masks.from_png(base64.b64decode(entries[cursor]["mask"]), _size(version))
            else:
                mask, _ = _initial_mask(version, owner)
        result, used, changed = editing.edit_rgb(im, mask, operation, params, feather)
        buf = io.BytesIO()
        Image.fromarray(result, "RGB").save(buf, "PNG", compress_level=3)
        region = {"selected_region": {"operation": operation, "params": used}}
        return {
            "image_base64": _encode(buf.getvalue()),
            "mask_base64": _encode(masks.to_png(mask)),
            "editing_params": used,
            "selected_region": region,
            "stats": {
                "width": im.width,
                "height": im.height,
                "selected_pixels": int(mask.sum()),
                "fraction": round(float(mask.mean()), 4),
                "changed_pixels": changed,
            },
        }


def save_preview(pid, parent_version_id, label, image_base64, mask_base64, editing_params=None, selected_region=None):
    with db.connect() as conn:
        _, _, version = _load(conn, pid, parent_version_id)
    image = v.decode_base64(image_base64) if image_base64 else None
    mask = v.decode_base64(mask_base64) if mask_base64 else None
    if not image or not mask:
        raise ValueError("Provide a preview image and selection mask.")
    mask_array = masks.from_png(mask, _size(version))
    if not mask_array.any():
        raise ValueError("Select a region before saving an edit.")
    return v.add_version(
        pid,
        parent_version_id=parent_version_id,
        label=label,
        image_bytes=image,
        mask_bytes=mask,
        selected_region=selected_region,
        editing_params=editing_params,
        ai_model="offline-edit",
    )


def clear_session(pid, vid):
    with db.connect() as conn:
        owner, _, _ = _load(conn, pid, vid)
        row = _session(conn, vid, owner)
        if row:
            conn.execute("DELETE FROM selection_sessions WHERE id = ?", (vid,))
    v._path(pid, f"selections/{vid}.png").unlink(missing_ok=True)
    return {"cleared": vid}

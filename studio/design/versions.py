"""Immutable, owner-scoped version management for creative saree designs."""

import base64
import binascii
import hashlib
import io
import json
import os
import re
import shutil
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

from studio import store, vision as cv
from studio.design import db, editing, masks

ID_RE = re.compile(r"^[a-f0-9]{32}$")
OWNER_RE = re.compile(r"^(?:[a-f0-9]{16}|local-owner)$")
FOLDER = "designs"
DEFAULT_MAX_BYTES = 1024 * 1024 * 1024
DEFAULT_MAX_VERSIONS = 200
JSON_IMAGE_LIMIT = 10 * 1024 * 1024


def _env_int(name, default, low, high):
    try:
        value = int(os.getenv(name, "").strip() or default)
    except ValueError:
        value = default
    return max(low, min(high, value))


def max_bytes():
    return _env_int("DHAAGA_DESIGN_MAX_BYTES", DEFAULT_MAX_BYTES, 1024 * 1024, 64 * 1024**3)


def max_versions():
    return _env_int("DHAAGA_DESIGN_MAX_VERSIONS", DEFAULT_MAX_VERSIONS, 1, 10000)


def owner_id():
    owner = store.OWNER.get() or os.getenv("DHAAGA_OWNER") or "local-owner"
    if not OWNER_RE.fullmatch(owner):
        raise PermissionError("Invalid design owner.")
    return owner


def design_root(owner=None):
    root = Path(store.DATA) / FOLDER / (owner or owner_id())
    if not OWNER_RE.fullmatch(root.name):
        raise PermissionError("Invalid design owner.")
    return root


def check_quota(owner=None, extra=0):
    root = design_root(owner)
    used = 0
    if root.exists():
        used = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    limit = max_bytes()
    if used + extra > limit:
        raise PermissionError(
            "Design storage limit reached. Delete unwanted versions or contact the administrator."
        )
    return used


def _id(value, label="Identifier"):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise FileNotFoundError(f"That {label} is unavailable.")
    return value


def _path(pid, rel):
    _id(pid, "design project")
    if not isinstance(rel, str) or not rel or rel.startswith("/") or ".." in Path(rel).parts:
        raise FileNotFoundError("That design file is unavailable.")
    root = design_root().resolve()
    target = (root / pid / rel).resolve()
    if not target.is_relative_to(root):
        raise FileNotFoundError("That design file is unavailable.")
    return target


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        tmp.write_bytes(data)
        if os.name != "nt":
            os.chmod(tmp, 0o600)
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return len(data)


def _decode(raw):
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise ValueError("Provide an image file.")
    raw = bytes(raw)
    if len(raw) > cv.LIMIT:
        raise ValueError("Image exceeds the 16 MB limit.")
    try:
        return cv.decode(raw)
    except Exception as exc:
        raise ValueError("Unsupported or invalid image.") from exc


def decode_base64(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Provide image data.")
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 image data.") from exc
    if len(raw) > JSON_IMAGE_LIMIT:
        raise ValueError("Use the multipart upload for images over 10 MB.")
    return raw


def _png(im):
    out = io.BytesIO()
    im.save(out, "PNG", compress_level=2)
    return out.getvalue()


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True) if value is not None else None


def _serialize_project(row, conn, owner):
    count = conn.execute(
        "SELECT COUNT(*) FROM design_versions WHERE project_id = ? AND owner_id = ?",
        (row["id"], owner),
    ).fetchone()[0]
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "origin_photo_id": row["origin_photo_id"],
        "mode": row["mode"],
        "name": row["name"],
        "created": row["created"],
        "updated": row["updated"],
        "current_version_id": row["current_version_id"],
        "favourite": bool(row["favourite"]),
        "version_count": count,
    }


def _serialize(row):
    data = dict(row)
    vid = data.pop("id")
    data.pop("image_rel", None)
    mask_rel = data.pop("mask_rel", None)
    data.pop("owner_id", None)
    data["id"] = vid
    data["favourite"] = bool(data["favourite"])
    data["user_prompt"] = data.get("user_prompt")
    data["selected_region"] = json.loads(data.pop("selected_region_json")) if data.get("selected_region_json") else None
    data["editing_params"] = json.loads(data.pop("editing_params_json") or "{}")
    data["generation_cost"] = data.get("generation_cost")
    data["image_url"] = f"/api/design/versions/{vid}/image"
    data["mask_url"] = f"/api/design/versions/{vid}/mask" if mask_rel else None
    return data


def create_project(origin_photo_id, name=None):
    owner = owner_id()
    origin_dir = store.directory(_id(origin_photo_id, "photo"))
    doc = store.read(origin_photo_id)
    originals = sorted(origin_dir.glob("original.*"))
    if len(originals) != 1:
        raise FileNotFoundError("Original image is unavailable.")
    raw = originals[0].read_bytes()
    im, ext = _decode(raw)
    if (im.width, im.height) != (doc["width"], doc["height"]):
        raise ValueError("Original image dimensions do not match its record.")
    pid, vid = uuid.uuid4().hex, uuid.uuid4().hex
    rel = f"versions/{vid}.{ext}"
    check_quota(owner, len(raw))
    _write(_path(pid, rel), raw)
    digest = hashlib.sha256(raw).hexdigest()
    stamp = db.now()
    label = (name or doc.get("name") or "Original saree").strip()[:96] or "Original saree"
    try:
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO design_projects "
                "(id, owner_id, origin_photo_id, mode, name, created, updated, current_version_id, favourite) "
                "VALUES (?, ?, ?, 'creative', ?, ?, ?, ?, 0)",
                (pid, owner, origin_photo_id, label, stamp, stamp, vid),
            )
            conn.execute(
                "INSERT INTO design_versions "
                "(id, project_id, parent_version_id, root_version_id, branch_id, depth, owner_id, "
                "original_image_id, image_rel, image_hash, mask_rel, label, user_prompt, "
                "selected_region_json, ai_model, editing_params_json, width, height, bytes, "
                "created, updated, user_id, approval_status, generation_cost, favourite) "
                "VALUES (?, ?, NULL, ?, ?, 0, ?, ?, ?, ?, NULL, 'V1 — Original saree', NULL, "
                "NULL, 'offline-copy', '{}', ?, ?, ?, ?, ?, ?, 'draft', NULL, 0)",
                (
                    vid, pid, vid, vid, owner, origin_photo_id, rel, digest,
                    im.width, im.height, len(raw), stamp, stamp, owner,
                ),
            )
            project_row = db.project(conn, pid, owner)
            version_row = db.version(conn, vid, owner)
            return {
                "project": _serialize_project(project_row, conn, owner),
                "version": _serialize(version_row),
            }
    except BaseException:
        shutil.rmtree(design_root(owner) / pid, ignore_errors=True)
        raise


def list_projects():
    owner = owner_id()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM design_projects WHERE owner_id = ? ORDER BY updated DESC, created DESC",
            (owner,),
        ).fetchall()
        return [_serialize_project(row, conn, owner) for row in rows]


def get_project(pid, owner=None):
    owner = owner or owner_id()
    with db.connect() as conn:
        row = db.project(conn, _id(pid), owner)
        versions = db.versions_for(conn, row["id"], owner)
        return {
            "project": _serialize_project(row, conn, owner),
            "versions": [_serialize(item) for item in versions],
            "edges": [
                {"parent": item["parent_version_id"], "child": item["id"]}
                for item in versions
                if item["parent_version_id"]
            ],
        }


def patch_project(pid, name=None, favourite=None):
    owner = owner_id()
    with db.connect() as conn:
        row = db.project(conn, _id(pid), owner)
        conn.execute(
            "UPDATE design_projects SET name = ?, favourite = ?, updated = ? WHERE id = ?",
            (
                name.strip() if name is not None else row["name"],
                int(favourite) if favourite is not None else row["favourite"],
                db.now(),
                row["id"],
            ),
        )
        return _serialize_project(db.project(conn, row["id"], owner), conn, owner)


def delete_project(pid, confirm=False):
    if confirm is not True:
        raise ValueError("Confirm permanent deletion before removing a design project.")
    owner = owner_id()
    with db.connect() as conn:
        row = db.project(conn, _id(pid), owner)
        conn.execute("DELETE FROM selection_sessions WHERE project_id = ?", (row["id"],))
        conn.execute("DELETE FROM selection_masks WHERE project_id = ?", (row["id"],))
        conn.execute(
            "UPDATE design_versions SET parent_version_id = NULL WHERE project_id = ?",
            (row["id"],),
        )
        conn.execute("DELETE FROM design_versions WHERE project_id = ?", (row["id"],))
        conn.execute("DELETE FROM design_projects WHERE id = ?", (row["id"],))
    shutil.rmtree(design_root(owner) / row["id"], ignore_errors=True)


def get_version(vid, owner=None):
    owner = owner or owner_id()
    with db.connect() as conn:
        return _serialize(db.version(conn, _id(vid, "version"), owner))


def _version_bytes(row):
    target = _path(row["project_id"], row["image_rel"])
    if not target.is_file():
        raise FileNotFoundError("That design image is unavailable.")
    return target.read_bytes()


def version_image(vid):
    owner = owner_id()
    with db.connect() as conn:
        row = db.version(conn, _id(vid, "version"), owner)
        raw = _version_bytes(row)
    _, ext = _decode(raw)
    return raw, "image/" + ("jpeg" if ext == "jpg" else ext)


def version_mask(vid):
    owner = owner_id()
    with db.connect() as conn:
        row = db.version(conn, _id(vid, "version"), owner)
        if not row["mask_rel"]:
            raise FileNotFoundError("That version has no selection mask.")
        target = _path(row["project_id"], row["mask_rel"])
        if not target.is_file():
            raise FileNotFoundError("That selection mask is unavailable.")
        return target.read_bytes()


def add_version(
    pid,
    *,
    parent_version_id,
    label,
    image_bytes=None,
    mask_bytes=None,
    copy_from_version_id=None,
    user_prompt=None,
    selected_region=None,
    editing_params=None,
    ai_model="offline-copy",
    approval_status="draft",
    branch=False,
):
    owner = owner_id()
    pid = _id(pid)
    parent_version_id = _id(parent_version_id, "parent version")
    if bool(image_bytes) == bool(copy_from_version_id):
        raise ValueError("Provide either an image or a version to copy.")
    label = (label or "").strip()
    if not label or len(label) > 96:
        raise ValueError("Give this version a name of up to 96 characters.")
    if approval_status not in ("draft", "approved", "rejected"):
        raise ValueError("Invalid approval status.")
    parameters = editing_params if isinstance(editing_params, dict) else {}
    region = selected_region if isinstance(selected_region, dict) else None
    stamp = db.now()
    vid = uuid.uuid4().hex
    root = design_root(owner)
    written = []
    try:
        with db.connect() as conn:
            project_row = db.project(conn, pid, owner)
            origin = store.read(project_row["origin_photo_id"])
            expected = (origin["width"], origin["height"])
            parent = db.version(conn, parent_version_id, owner)
            if parent["project_id"] != pid:
                raise ValueError("The parent version belongs to another project.")
            count = conn.execute(
                "SELECT COUNT(*) FROM design_versions WHERE project_id = ?", (pid,)
            ).fetchone()[0]
            if count >= max_versions():
                raise PermissionError("Version limit reached for this project.")
            if copy_from_version_id:
                source = db.version(conn, _id(copy_from_version_id, "source version"), owner)
                if source["project_id"] != pid:
                    raise ValueError("The copied version belongs to another project.")
                raw = _version_bytes(source)
                im, ext = _decode(raw)
                digest = source["image_hash"]
                ai_model = "offline-copy"
            else:
                raw = bytes(image_bytes)
                im, ext = _decode(raw)
                digest = hashlib.sha256(raw).hexdigest()
            if (im.width, im.height) != expected:
                raise ValueError("Edited image dimensions must match the original photo.")
            mask_rel = None
            mask_bytes_out = None
            if mask_bytes:
                mask_im, _ = _decode(bytes(mask_bytes))
                if (mask_im.width, mask_im.height) != expected:
                    raise ValueError("Mask dimensions must match the original photo.")
                mask_bytes_out = _png(mask_im.convert("L"))
                mask_rel = f"masks/{vid}.png"
            check_quota(owner, len(raw) + (len(mask_bytes_out) if mask_bytes_out else 0))
            rel = f"versions/{vid}.{ext}"
            _write(_path(pid, rel), raw)
            written.append(_path(pid, rel))
            if mask_bytes_out:
                _write(_path(pid, mask_rel), mask_bytes_out)
                written.append(_path(pid, mask_rel))
            branch_id = vid if branch else parent["branch_id"]
            root_version_id = parent["id"] if branch else parent["root_version_id"]
            conn.execute(
                "INSERT INTO design_versions "
                "(id, project_id, parent_version_id, root_version_id, branch_id, depth, owner_id, "
                "original_image_id, image_rel, image_hash, mask_rel, label, user_prompt, "
                "selected_region_json, ai_model, editing_params_json, width, height, bytes, "
                "created, updated, user_id, approval_status, generation_cost, favourite) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 0)",
                (
                    vid, pid, parent["id"], root_version_id, branch_id, parent["depth"] + 1,
                    owner, project_row["origin_photo_id"], rel, digest, mask_rel, label,
                    user_prompt, _json(region), ai_model, _json(parameters),
                    im.width, im.height, len(raw), stamp, stamp, owner, approval_status,
                ),
            )
            if mask_rel:
                conn.execute(
                    "INSERT INTO selection_masks "
                    "(id, version_id, project_id, owner_id, rel, width, height, region_json, created) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        uuid.uuid4().hex, vid, pid, owner, mask_rel,
                        im.width, im.height, _json(region), stamp,
                    ),
                )
            conn.execute(
                "UPDATE design_projects SET current_version_id = ?, updated = ? WHERE id = ?",
                (vid, stamp, pid),
            )
            return _serialize(db.version(conn, vid, owner))
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise


def _copy(vid, prefix, meta_key, branch=False):
    source = get_version(vid)
    label = f"{prefix} {source['label']}"[:96]
    return add_version(
        source["project_id"],
        parent_version_id=vid,
        label=label,
        copy_from_version_id=vid,
        editing_params={meta_key: vid},
        branch=branch,
    )


def restore_version(vid):
    return _copy(vid, "Restored from", "restored_from")


def duplicate_version(vid):
    return _copy(vid, "Copy of", "duplicated_from")


def branch_version(vid):
    return _copy(vid, "Branch from", "branched_from", branch=True)


def patch_version(vid, label=None, favourite=None, approval_status=None):
    owner = owner_id()
    with db.connect() as conn:
        row = db.version(conn, _id(vid, "version"), owner)
        conn.execute(
            "UPDATE design_versions SET label = ?, favourite = ?, approval_status = ?, updated = ? "
            "WHERE id = ?",
            (
                label.strip() if label is not None else row["label"],
                int(favourite) if favourite is not None else row["favourite"],
                approval_status or row["approval_status"],
                db.now(),
                row["id"],
            ),
        )
        return _serialize(db.version(conn, row["id"], owner))


def delete_version(vid, confirm=False):
    if confirm is not True:
        raise ValueError("Confirm permanent deletion before removing a version.")
    owner = owner_id()
    with db.connect() as conn:
        row = db.version(conn, _id(vid, "version"), owner)
        if row["depth"] == 0:
            raise ValueError("The original version cannot be deleted.")
        children = conn.execute(
            "SELECT COUNT(*) FROM design_versions WHERE parent_version_id = ?", (row["id"],)
        ).fetchone()[0]
        if children:
            raise ValueError("Delete child versions before removing this version.")
        image_path = _path(row["project_id"], row["image_rel"])
        mask_path = _path(row["project_id"], row["mask_rel"]) if row["mask_rel"] else None
        conn.execute("DELETE FROM selection_sessions WHERE version_id = ?", (row["id"],))
        conn.execute("DELETE FROM selection_masks WHERE version_id = ?", (row["id"],))
        conn.execute("DELETE FROM design_versions WHERE id = ?", (row["id"],))
        conn.execute(
            "UPDATE design_projects SET current_version_id = ?, updated = ? "
            "WHERE id = ? AND current_version_id = ?",
            (row["parent_version_id"], db.now(), row["project_id"], row["id"]),
        )
    image_path.unlink(missing_ok=True)
    if mask_path:
        mask_path.unlink(missing_ok=True)


def compare_versions(pid, left, right):
    owner = owner_id()
    pid = _id(pid)
    left_id, right_id = _id(left, "version"), _id(right, "version")
    with db.connect() as conn:
        db.project(conn, pid, owner)
        a = db.version(conn, left_id, owner)
        b = db.version(conn, right_id, owner)
        if a["project_id"] != pid or b["project_id"] != pid:
            raise ValueError("Both versions must belong to this project.")
        left_im, _ = _decode(_version_bytes(a))
        right_im, _ = _decode(_version_bytes(b))
        x = np.asarray(left_im.convert("RGB"), dtype=np.int16)
        y = np.asarray(right_im.convert("RGB"), dtype=np.int16)
        if x.shape != y.shape:
            raise ValueError("Versions have different dimensions and cannot be compared.")
        changed = int(np.any(x != y, axis=2).sum())
        mean = round(float(np.mean(np.abs(x - y))), 4)
        return {
            "left": _serialize(a),
            "right": _serialize(b),
            "diff": {
                "width": left_im.width,
                "height": left_im.height,
                "sha_equal": a["image_hash"] == b["image_hash"],
                "changed_pixels": changed,
                "mean_absolute_difference": mean,
            },
        }


def status():
    owner = owner_id()
    path = db.db_path()
    projects = versions = 0
    if path.exists():
        with db.connect() as conn:
            projects = conn.execute(
                "SELECT COUNT(*) FROM design_projects WHERE owner_id = ?", (owner,)
            ).fetchone()[0]
            versions = conn.execute(
                "SELECT COUNT(*) FROM design_versions WHERE owner_id = ?", (owner,)
            ).fetchone()[0]
    return {
        "mode_default": "original",
        "design_storage": str(design_root(owner)),
        "max_bytes": max_bytes(),
        "max_versions": max_versions(),
        "projects": projects,
        "versions": versions,
        "selection_tools": sorted(masks.TOOLS),
        "offline_operations": sorted(editing.OPERATIONS),
    }

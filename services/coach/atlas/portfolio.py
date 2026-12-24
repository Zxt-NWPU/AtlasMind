"""Versioned project API. Project assessment never advances ordinary lessons."""

import time
from base64 import b64encode
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException

from . import api, evidence, model, projects, receipts
from .domain import Key, Upload

router = APIRouter(prefix="/api/coaches/{cid}/projects")


def project_for(state, key):
    project = state.get("_projects", {}).get(key)
    if not project:
        raise HTTPException(404, "实战不存在")
    return project


def snapshot(cid, user):
    with api.db() as con:
        return api.read(con, user, cid)


def save(con, cid, user, state):
    state["revision"] += 1
    con.execute(
        "UPDATE coaches SET state=?,updated=? WHERE id=? AND owner=?",
        (api.packed(state), time.time(), cid, user),
    )


def materials_for(cid, state, references):
    if not references:
        return []
    records = {row["id"]: row for row in state["history"] if row.get("media")}
    hidden = evidence.unavailable_sources(state)
    found = []
    with api.db() as con:
        for ref in references:
            row = records.get(ref.turn)
            if not row or ref.turn in hidden:
                raise HTTPException(404, "所选材料不存在")
            items = row.get("materials", [row["media"]])
            if ref.index >= len(items) or any(
                item["ref"] == ref.model_dump() for item in found
            ):
                raise HTTPException(422, "请选择不同的原材料")
            item = items[ref.index]
            observed = item.get("observations") or ""
            text = observed or item.get("transcript") or ""
            kind = "observed" if observed else "transcript"
            if not text and item.get("mime", "").startswith(
                ("text/", "application/pdf")
            ):
                raw = con.execute(
                    "SELECT content FROM assets WHERE coach=? AND turn=?",
                    (cid, api.asset_id(ref.turn, ref.index)),
                ).fetchone()
                if raw:
                    try:
                        info, _ = api.files.inspect(
                            Upload(
                                name=item["name"],
                                data=b64encode(raw[0]).decode("ascii"),
                            )
                        )
                        text, kind = info.get("excerpt", ""), "document"
                    except (ValueError, OSError):
                        raise HTTPException(422, "所选材料无法重新读取") from None
            found.append(
                dict(
                    ref=ref.model_dump(),
                    name=item["name"],
                    kind=kind,
                    evidence=(text if isinstance(text, str) else api.packed(text))[
                        :6000
                    ],
                )
            )
    return found


def result(state, project, *, full=True):
    return {
        "revision": state["revision"],
        "project": projects.view(state, project, full=full),
    }


@router.get("")
def list_projects(cid: str, user=Depends(api.owner)):
    state = snapshot(cid, user)
    return dict(
        revision=state["revision"],
        offers=[
            dict(
                id=row["id"],
                **offer["spec"],
                eligible=projects.valid(state, offer)
                and not projects.blockers(state, offer["spec"]),
                scope_valid=projects.valid(state, offer),
                prerequisites=projects.blockers(state, offer["spec"]),
            )
            for row in state["history"]
            if (offer := row.get("project_offer"))
        ],
        projects=[
            projects.view(state, item) for item in state.get("_projects", {}).values()
        ],
    )


@router.post("")
def start_project(cid: str, data: projects.Start, user=Depends(api.owner)):
    with api.db() as con:
        con.execute("BEGIN IMMEDIATE")
        state = api.read(con, user, cid)
        records = state.setdefault("_projects", {})
        for item in records.values():
            if item["_start"] == data.request_id and item["offer"] != data.offer:
                raise HTTPException(409, "请求编号冲突")
            if item["offer"] == data.offer and item["_start"] == data.request_id:
                return result(state, item)
        if state["revision"] != data.revision:
            raise HTTPException(409, "私教已更新，请刷新")
        row = next((r for r in state["history"] if r["id"] == data.offer), {})
        offer = row.get("project_offer")
        if not offer or not projects.valid(state, offer):
            raise HTTPException(409, "实战依据已变化，请重新提议")
        if steps := projects.blockers(state, offer["spec"]):
            raise HTTPException(
                409,
                detail={
                    "code": "prerequisites_required",
                    "message": "先补必要练习",
                    "prerequisites": steps,
                },
            )
        if any(item["offer"] == data.offer for item in records.values()):
            raise HTTPException(409, "这项实战已开始")
        item = dict(
            **offer,
            id=uuid4().hex,
            offer=data.offer,
            _start=data.request_id,
            status="active",
            version=0,
            submissions=[],
            draft=None,
            _requests={},
        )
        records[item["id"]] = item
        save(con, cid, user, state)
    return result(state, item)


@router.get("/{project}")
def get_project(cid: str, project: Key, user=Depends(api.owner)):
    state = snapshot(cid, user)
    return result(state, project_for(state, project))


@router.get("/{project}/compare")
def compare_projects(
    cid: str, project: Key, left: Key, right: Key, user=Depends(api.owner)
):
    state = snapshot(cid, user)
    item = project_for(state, project)
    common = projects.compare(item, left, right)
    if common is None:
        raise HTTPException(404, "稿件不存在")
    return dict(
        left=left, right=right, valid=projects.valid(state, item), common=common
    )


@router.post("/{project}/submissions/{submission}/correction")
def correct_submission(
    cid: str,
    project: Key,
    submission: Key,
    data: projects.Correction,
    user=Depends(api.owner),
):
    with api.db() as con:
        con.execute("BEGIN IMMEDIATE")
        state = api.read(con, user, cid)
        item = project_for(state, project)
        if data.revision != state["revision"] or data.version != item["version"]:
            raise HTTPException(409, "实战已变化，请刷新")
        if item["status"] == "archived" or not projects.valid(state, item):
            raise HTTPException(409, "这项实战已失效")
        row = next((r for r in item["submissions"] if r["id"] == submission), None)
        if not row:
            raise HTTPException(404, "这份作答不存在")
        if not any(m["criterion"] == data.criterion for m in row["feedback"]["marks"]):
            raise HTTPException(422, "请选择本稿的一项标准")
        row.setdefault("corrections", {})[str(data.criterion)] = data.note
        if row is projects.latest_draft(item):
            item.update(status="revise", transfer=None, next_review=None)
        elif row is item["submissions"][-1] and row["kind"] == "transfer":
            item.update(status="revise", next_review=None)
        item["version"] += 1
        api.appointments.expire(con, cid, state)
        save(con, cid, user, state)
        return result(state, item)


@router.get("/{project}/requests/{request}")
def project_receipt(cid: str, project: Key, request: Key, user=Depends(api.owner)):
    with api.db() as con:
        con.execute("BEGIN")
        state = api.read(con, user, cid)
        item = project_for(state, project)
        if request in item["_requests"]:
            status = "completed"
        else:
            ticket = receipts.get(con, cid, f"project:{project}:{request}", time.time())
            status = ticket["status"] if ticket else "absent"
    return {"status": status, "revision": state["revision"], "version": item["version"]}


@router.post("/{project}")
def update_project(
    cid: str, project: Key, data: projects.Write, user=Depends(api.owner)
):
    lock = api.locks[hash(user) % len(api.locks)]
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "请等待当前操作完成")
    reserved = False
    receipt = f"project:{project}:{data.request_id}"
    try:
        fingerprint = api.digest(data.model_dump_json())
        state = snapshot(cid, user)
        item = project_for(state, project)
        if replay := item["_requests"].get(data.request_id):
            if replay != fingerprint:
                raise HTTPException(409, "请求编号冲突")
            return result(state, item)
        if state["revision"] != data.revision or item["version"] != data.version:
            raise HTTPException(409, "实战已更新，请刷新")
        try:
            expected = projects.prepare(state, item, data)
        except ValueError as exc:
            code = "project_state_changed"
            if (
                data.action == "transfer"
                and projects.transfer_state(state, item) == "needs_question"
            ):
                code = "transfer_question_required"
            raise HTTPException(409, {"code": code, "message": str(exc)}) from None
        preparing = data.action == "prepare_transfer"
        if preparing and projects.transfer_state(state, item) == "ready":
            return result(state, item)
        candidate = projects.prepared_question(state, item) if preparing else None
        original = projects.qualifying(state, item) if preparing else None
        if candidate and not projects.valid_question(item, original, candidate):
            candidate = None
        grading = None
        materials = (
            materials_for(cid, state, data.materials)
            if data.action != "archive"
            else []
        )
        if data.action in ("submit", "transfer") or (preparing and candidate is None):
            with api.db() as con:
                con.execute("BEGIN IMMEDIATE")
                if api.read(con, user, cid)["revision"] != data.revision:
                    raise HTTPException(409, "实战已更新，请刷新")
                if not receipts.claim(con, cid, receipt, fingerprint, time.time()):
                    raise HTTPException(409, "请先读取原提交状态")
                reserved = True
            try:
                if preparing:
                    candidate = model.project_question(item, original)
                else:
                    grading = model.grade_project(item, data, expected, materials)
            except (
                OSError,
                httpx.HTTPError,
                ValueError,
                KeyError,
                TypeError,
                IndexError,
            ) as exc:
                raise HTTPException(502, "私教未能点评这份作品，请保留原稿") from exc
        try:
            if preparing:
                question = projects.valid_question(item, original, candidate)
                if not question:
                    raise ValueError("复验题需要更换情境并保留原标准")
                item["transfer"] = question
                item["next_review"] = projects.day(time.time()).isoformat()
            elif data.action == "archive":
                item["status"] = "archived"
            elif data.action == "draft":
                item["draft"] = dict(
                    text=data.text,
                    parent=data.parent,
                    helped=data.helped,
                    materials=[m["ref"] for m in materials],
                )
            else:
                projects.assessed(item, data, grading, expected, time.time(), materials)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        item["version"] += 1
        item["_requests"][data.request_id] = fingerprint
        with api.db() as con:
            con.execute("BEGIN IMMEDIATE")
            prior = api.read(con, user, cid)
            previous = project_for(prior, project)
            if (
                prior["revision"] != data.revision
                or previous["version"] != data.version
            ):
                raise HTTPException(409, "实战或路线已更新，请刷新")
            save(con, cid, user, state)
            if reserved:
                receipts.finish(con, cid, receipt)
        return result(state, item)
    except Exception as exc:
        if reserved:
            with api.db() as con:
                con.execute("BEGIN IMMEDIATE")
                receipts.failed(con, cid, receipt, exc)
        raise
    finally:
        lock.release()

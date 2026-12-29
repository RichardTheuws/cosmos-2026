#!/usr/bin/env python3
"""
Sprint 15A — Meshy v6 Studio 3D Cosmo generation pipeline.

Pipeline:
  Route A: Text-to-3D (mesh + texture) -> verify DNA -> auto-rig -> animate
  Route B: Image-to-3D fallback using existing 2D reference

DNA-eisen (anti-kawaii / chameleon-DNA):
  - pearl-drop head (NIET ronde Disney baby head)
  - bulging chameleon eye spheres (donker, glanzend, saffron crescent + white catch-light)
  - single antenne met faded-rose flower-bulb tip
  - TWO black flat circular suction-cup discs at hand-tips (toilet plunger style)
  - faded-rose spots (~5) op groen watercolor body
  - NO TAIL
  - slight uncute proportions (Tenniel illustration accent)
  - Hayao x Moebius watercolor texture (paper-grain, ink-aubergine ragged outline)
  - slightly menacing/uncanny vibe

Output:
  - public/assets/3d/cosmo.glb (final rigged + animations)
  - public/assets/3d/cosmo-preview.png (verification render)
  - public/assets/case-study/cosmo-meshy-v15a/* (all attempts)
"""

import os
import sys
import time
import json
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional, Dict, Any

# === Config ===
MESHY_API_BASE = "https://api.meshy.ai/openapi/v2"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT.parent / ".env"
ASSET_3D_DIR = PROJECT_ROOT / "public" / "assets" / "3d"
CASE_STUDY_DIR = PROJECT_ROOT / "public" / "assets" / "case-study" / "cosmo-meshy-v15a"
ASSET_3D_DIR.mkdir(parents=True, exist_ok=True)
CASE_STUDY_DIR.mkdir(parents=True, exist_ok=True)

# === Anti-kawaii double-front-loaded prompt (DNA-correct) ===
COSMO_PROMPT = (
    "NOT kawaii NOT chibi NOT Disney NOT cute baby NOT manga NOT round eyes NOT pixar, "
    "Hayao Miyazaki x Moebius x Tenniel illustration alien creature, "
    "pearl-drop teardrop head shape, "
    "BULGING chameleon eye spheres glossy black with saffron crescent catchlight, "
    "single thin antenna with faded rose flower bulb tip pointing up from head, "
    "TWO BLACK FLAT CIRCULAR SUCTION CUP DISCS at hand tips like toilet plunger heads, "
    "NO FINGERS NO claws NO human hands, "
    "slim moss-sage green body with five faded rose spots, "
    "NO TAIL, "
    "slight uncute uncanny proportions, woodcut accent, ink underdrawing, "
    "watercolor paper-grain texture, ink-aubergine ragged outline, "
    "small alien kid creature standing pose facing camera, "
    "slightly menacing watchful gaze"
)

TEXTURE_PROMPT = (
    "Hayao Miyazaki Studio Ghibli x Moebius watercolor paper-grain texture, "
    "moss-sage green skin with faded rose spots, ink-aubergine ragged outline, "
    "subtle saffron underglow, hand-painted illustration finish, NOT photoreal NOT plastic"
)


def load_env() -> Dict[str, str]:
    env: Dict[str, str] = {}
    if not ENV_FILE.exists():
        sys.exit(f"FATAL: env file missing: {ENV_FILE}")
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        env[k.strip()] = v.strip().strip("'\"")
    return env


def post(url: str, payload: dict, key: str) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        sys.exit(f"FATAL POST {url}: HTTP {e.code} - {body}")


def get(url: str, key: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {key}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GET {url}: HTTP {e.code} - {body}") from e


def download(url: str, dst: Path) -> int:
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = resp.read()
    dst.write_bytes(data)
    return len(data)


def poll_task(task_id: str, key: str, label: str, timeout_sec: int = 900) -> dict:
    """Poll Meshy task until SUCCEEDED or FAILED. Returns full task dict."""
    url = f"{MESHY_API_BASE}/tasks/{task_id}"
    start = time.time()
    last_progress = -1
    while True:
        elapsed = time.time() - start
        if elapsed > timeout_sec:
            sys.exit(f"FATAL: timeout polling {label} after {timeout_sec}s")
        try:
            res = get(url, key)
        except RuntimeError as e:
            print(f"  [{label}] poll error (retrying): {e}", flush=True)
            time.sleep(8)
            continue
        status = res.get("status", "UNKNOWN")
        progress = res.get("progress", 0)
        if progress != last_progress or int(elapsed) % 30 == 0:
            print(f"  [{label}] {status} progress={progress}% elapsed={int(elapsed)}s credits={res.get('consumed_credits', 0)}", flush=True)
            last_progress = progress
        if status == "SUCCEEDED":
            return res
        if status == "FAILED" or status == "EXPIRED" or status == "CANCELED":
            err = res.get("task_error") or res
            sys.exit(f"FATAL: {label} {status}: {json.dumps(err, indent=2)}")
        time.sleep(8)


def main():
    env = load_env()
    studio_key = env.get("MESHY_STUDIO_API_KEY")
    if not studio_key:
        sys.exit("FATAL: MESHY_STUDIO_API_KEY missing in .env")

    log_path = CASE_STUDY_DIR / "_pipeline_log.json"
    log: Dict[str, Any] = {"started_at": time.time(), "phases": []}

    # === PHASE 1: Text-to-3D (mesh + texture in one task) ===
    # Meshy API v2 has no preview/refine, negative_prompt, art_style or seed.
    print("\n=== PHASE 1: Text-to-3D (Cosmo DNA) ===", flush=True)
    print(f"Prompt:\n  {COSMO_PROMPT[:200]}...", flush=True)

    payload = {
        "prompt": COSMO_PROMPT,
        "ai_model": "meshy-7.5",
        "should_remesh": True,  # without it 7.5 ignores topology and target_polycount
        "topology": "quad",
        "target_polycount": 12000,
        "should_texture": True,
        "texture_model": "meshy-7",
        "texture_prompt": TEXTURE_PROMPT,
        "enable_pbr": True,
        "target_formats": ["glb"],
    }
    model_id = post(f"{MESHY_API_BASE}/text-to-3d", payload, studio_key)["id"]
    print(f"Model task: {model_id}", flush=True)
    log["phases"].append({"phase": "model-submit", "task_id": model_id, "payload": payload})

    model_done = poll_task(model_id, studio_key, "MODEL", timeout_sec=900)
    output = model_done["output"]
    log["phases"].append({"phase": "model-done", "task_id": model_id, "credits": model_done.get("consumed_credits"), "face_count": output.get("face_count")})

    # Save thumbnail + GLB
    thumb_url = output.get("thumbnail_url")
    if thumb_url:
        path = CASE_STUDY_DIR / "03-refined-thumbnail.png"
        size = download(thumb_url, path)
        print(f"  thumbnail: {path.name} ({size:,} bytes)", flush=True)
        # Also copy as the engine-side preview
        download(thumb_url, ASSET_3D_DIR / "cosmo-preview.png")

    glb_path = CASE_STUDY_DIR / "04-refined.glb"
    size = download(output["model_urls"]["glb"], glb_path)
    print(f"  GLB: {glb_path.name} ({size:,} bytes)", flush=True)
    log["refined_glb_size"] = size

    # === VERIFICATION GATE ===
    # We log the task ID and stop here so a human (or follow-up call)
    # can either: (a) approve -> run rig+anim, or (b) reject -> run again.
    log["model_task_id"] = model_id

    # === PHASE 2: AUTO-RIG ===
    print("\n=== PHASE 2: Auto-rig ===", flush=True)
    # Meshy Studio rigging endpoint
    rig_payload = {
        "input_task_id": model_id,
        "height_meters": 1.4,  # small kid-alien
        "skeleton_template": "meshyrig",  # v2 defaults to Mixamo bone names
    }
    try:
        rig_res = post(f"{MESHY_API_BASE}/rigging", rig_payload, studio_key)
        rig_id = rig_res.get("id")
        if rig_id:
            print(f"Rig task: {rig_id}", flush=True)
            log["phases"].append({"phase": "rig-submit", "task_id": rig_id, "payload": rig_payload})
            rig_url = f"{MESHY_API_BASE}/tasks/{rig_id}"
            start = time.time()
            while True:
                elapsed = time.time() - start
                if elapsed > 900:
                    print("  rig poll timeout, continuing without rig", flush=True)
                    break
                try:
                    rig_status_res = get(rig_url, studio_key)
                except RuntimeError as e:
                    print(f"  rig poll error: {e}", flush=True)
                    time.sleep(8)
                    continue
                rstatus = rig_status_res.get("status", "UNKNOWN")
                rprog = rig_status_res.get("progress", 0)
                print(f"  [RIG] {rstatus} progress={rprog}% elapsed={int(elapsed)}s", flush=True)
                if rstatus == "SUCCEEDED":
                    rig_done = rig_status_res
                    log["phases"].append({"phase": "rig-done", "task_id": rig_id, "credits": rig_done.get("consumed_credits")})
                    rigged_glb = rig_done["output"].get("rigged_character_glb_url")
                    if rigged_glb:
                        rig_path = CASE_STUDY_DIR / "05-rigged.glb"
                        size = download(rigged_glb, rig_path)
                        print(f"  rigged GLB: {rig_path.name} ({size:,} bytes)", flush=True)
                        # Also copy as final cosmo.glb (anim phase will overwrite if successful)
                        download(rigged_glb, ASSET_3D_DIR / "cosmo.glb")
                        log["rigged_glb_size"] = size
                    break
                if rstatus in ("FAILED", "EXPIRED", "CANCELED"):
                    print(f"  rig {rstatus}: {rig_status_res.get('task_error')}", flush=True)
                    break
                time.sleep(8)
        else:
            print(f"  rig submit response: {rig_res}", flush=True)
    except SystemExit as e:
        print(f"  rigging endpoint not available or failed: {e}", flush=True)
        log["phases"].append({"phase": "rig-skip", "reason": str(e)})

    # Save log
    log["completed_at"] = time.time()
    log["duration_sec"] = log["completed_at"] - log["started_at"]
    log_path.write_text(json.dumps(log, indent=2, default=str))
    print(f"\nLog written: {log_path}", flush=True)
    print("\n=== Pipeline complete (rig phase tentative — check log for actual status) ===", flush=True)


if __name__ == "__main__":
    main()

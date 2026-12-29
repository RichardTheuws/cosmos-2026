"""Sprint 16B p2 — submit two Meshy image-to-3D tasks in parallel.

Two polygon targets to compare mesh cleanliness (15A used 22.5k, mobile 60fps
still feasible). Meshy API v2 has no art styles; the labels keep their old names
because later steps use them in file names.
"""
from __future__ import annotations
import json
import time
from pathlib import Path
from _lib import submit_image_to_3d, LOG_DIR

UPLOAD_LOG = LOG_DIR / 'p1_uploaded.json'
ATTEMPTS = [('A_realistic', 22000), ('B_sculpture', 25000)]

if __name__ == '__main__':
    upload = json.loads(UPLOAD_LOG.read_text())
    hero_url = upload['hero_url']
    print(f'[p2] using hero {hero_url}')

    submissions = []

    for label, polycount in ATTEMPTS:
        print(f'[p2] submitting {label} (polycount={polycount})...')
        task_id = submit_image_to_3d(image_url=hero_url, target_polycount=polycount)
        print(f'[p2] {label} = {task_id}')
        submissions.append({'label': label, 'task_id': task_id, 'target_polycount': polycount})
        time.sleep(2)

    out = LOG_DIR / 'p2_submitted.json'
    out.write_text(json.dumps({'hero_url': hero_url, 'submissions': submissions}, indent=2))
    print(f'[p2] saved -> {out}')

import hashlib
from pathlib import Path
from PIL import Image

from visual_forensics import generate_regional_forensic_map


def test_visual_forensics_3x3_and_4x4_preserves_original_hash(tmp_path: Path):
    p = tmp_path / "img.png"
    Image.new("RGB", (180, 180), color=(90, 110, 130)).save(p)
    orig_sha = hashlib.sha256(p.read_bytes()).hexdigest()

    r3 = generate_regional_forensic_map(p, grid="3x3", include_preview=True)
    assert r3["executed"] is True
    assert len(r3["regions"]) == 9
    assert r3["preview_b64"] is not None
    assert len(r3["top_regions"]) >= 1
    assert hashlib.sha256(p.read_bytes()).hexdigest() == orig_sha

    r4 = generate_regional_forensic_map(p, grid="4x4", include_preview=False)
    assert r4["executed"] is True
    assert len(r4["regions"]) == 16
    assert hashlib.sha256(p.read_bytes()).hexdigest() == orig_sha

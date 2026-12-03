"""Check that production services share persistent private file storage."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("docker"), reason="Docker Compose CLI is unavailable")
def test_production_services_share_private_upload_volume():
    project = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        ["docker", "compose", "-f", str(project / "infra" / "docker-compose.prod.yml"), "config", "--no-interpolate", "--no-env-resolution", "--format", "json"],
        cwd=project, check=True, capture_output=True, text=True,
    )
    config = json.loads(result.stdout)
    assert "private_uploads" in config["volumes"]
    for service in ("api", "worker", "beat"):
        mounts = [mount for mount in config["services"][service]["volumes"] if mount["target"] == "/home/school/.mudhotech"]
        assert len(mounts) == 1
        assert mounts[0]["source"] == "private_uploads"
        assert not mounts[0].get("read_only", False)
